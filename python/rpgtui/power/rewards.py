"""Reward proportionality, A0 (docs/features/reward-proportionality.md). The mirror of the LOOT-01 cap: a FLOOR.

Code sizes a deed from facts it already has (quest rank, a boss beaten, an arc climax, dungeon / tower depth, days
invested) into a tier: minor / major / epic / legendary. Each tier has a reward floor (least DP, least headline item
rarity or skill envelope step, a title at epic+; DP x the difficulty dial's dp_pct). The AI still invents WHAT the
reward is; code checks SIZE only. A deed paid under its floor is OWED: the referee nudges the AI once (next turn's
prep) and the CODE FACTS show it; the next commit still short -> code lifts the numbers itself (DP, the headline
item's rarity, a fallback title). Never a cap, only a floor. Every deed gets a REWARDS.md row (the audit trail).

API:  deed_tier(facts) -> tier         floors(tier, level) -> {dp, rarity, skill, title}
      skill_floor(tier) -> least skillfx envelope index (0-7) for a skill reward of that deed ('' tier -> 0)
      current_tier(root) -> the highest tier owed or earned in this commit so far ('' = none): the skillfx hook
      note(root, op, req, result) -> collects this commit's deeds + payments (engine._fx calls it per accepted op)
      deed(root, p) -> the AI's {op: deed} request validated       review(...) -> pure (the parity vectors)
      audit(root, changes, level) -> {findings, nudges, ops, notes} at commit (after phase3_ops)
Tuning + text: data/rewards.json. Twin: rust/src/power/rewards.rs (data/rewards_vectors.json). Self-check:
`python -m rpgtui.power.rewards` (--regen rewrites the expected values).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from ..core import clock, records
from ..world import explore, quests
from ..items import loot
from ..core.store import P

D = json.loads((Path(__file__).parent.parent / "data" / "rewards.json").read_text(encoding="utf-8"))
VEC = Path(__file__).parent.parent / "data" / "rewards_vectors.json"
TIERS, T, RAR = D["tiers"], D["text"], loot.RAR
# this commit's deeds ({deed, what, tier}) + payments ({rarity, item} | {title} | {skill}); the engine clears it at the
# start of each commit. ponytail: process memory like engine.SKILL_EVENTS (one campaign per process).
EVENTS: list[dict] = []


def _fill(s: str, v: dict) -> str:
    for k, x in v.items():
        s = s.replace("{" + k + "}", str(x))
    return s


def _int(v) -> int:
    m = re.fullmatch(r"\s*(\d+)\s*", str(v if v is not None else ""))
    return int(m.group(1)) if m else 0


def _step(n: int, table: list) -> int:
    return max([s for at, s in table if n >= at], default=0)


def _rar(r: str) -> int:
    return RAR.index(r) if r in RAR else -1


def _ti(tier: str) -> int:
    return TIERS.index(tier) if tier in TIERS else -1


# ---------------------------------------------------------------- tiers + floors

def deed_tier(f: dict) -> str:
    """{quest_rank?, boss?, climax?, depth?, days?} -> the highest tier any fact reaches (minor at least)."""
    qr = _int(f.get("quest_rank"))
    s = max(D["quest_rank"][min(qr, len(D["quest_rank"])) - 1] if qr else 0,
            D["boss"] if f.get("boss") is True else 0, D["climax"] if f.get("climax") is True else 0,
            _step(_int(f.get("depth")), D["depth"]), _step(_int(f.get("days")), D["days"]))
    return TIERS[min(s, len(TIERS) - 1)]


def floors(tier: str, level: str = "fair") -> dict:
    """The tier's reward floor; dp x the dial's dp_pct / 100 (brutal pays danger money, the dial never cuts)."""
    f = dict(D["floors"][tier])
    f["dp"] = f["dp"] * D["dp_pct"].get(level, 100) // 100
    return f


def skill_floor(tier: str) -> int:
    """THE SKILLFX HOOK: the least envelope index (skillfx.envelope idx = rank + flaw steps, 0-7) a skill reward for a
    deed of `tier` must reach; 0 = no floor. Legendary = 5 (Master: signature grade)."""
    return D["floors"][tier]["skill"] if tier in TIERS else 0


def _rows(root) -> list[dict]:
    p = P(root) / D["file"]
    text = p.read_text(encoding="utf-8").replace("\r\n", "\n") if p.is_file() else ""
    lines, out = text.split("\n"), []
    for t in records.tables(text):
        if {"deed", "tier", "state"} <= set(t["head"]):
            out += [dict(zip(t["head"], records._cells(lines[i]))) for i in t["rows"]]
    return out


def owed(root) -> list[dict]:
    """REWARDS.md rows still owed (the latest row per deed decides)."""
    last = {}
    for r in _rows(root):
        last[r["deed"]] = r
    return [r for r in last.values() if r.get("state") == "owed" and r.get("tier") in TIERS]


def current_tier(root) -> str:
    """The highest tier among the owed deeds + this commit's deeds so far ('' = none): skillfx lifts a skill reward
    defined now to skill_floor(current_tier(root))."""
    ts = [_ti(r["tier"]) for r in owed(root)] + [_ti(e["tier"]) for e in EVENTS if "tier" in e]
    return TIERS[max(ts)] if ts else ""


# ---------------------------------------------------------------- the review (pure)

def _floor_text(f: dict) -> str:
    parts = [_fill(T["floor_dp"], {"n": f["dp"]})]
    if f["rarity"]:
        parts.append(_fill(T["floor_head"], {"rarity": f["rarity"], "skill": f["skill"]}))
    if f["title"]:
        parts.append(T["floor_title"])
    return ", ".join(parts)


def _total(row: dict, paid: dict) -> dict:
    """A deed's payments so far (its row) + this commit's."""
    r0, r1 = _rar(row.get("rarity", "")), _rar(paid["rarity"])
    sk0 = _int(row.get("skill")) if str(row.get("skill", "-")).strip().isdigit() else -1
    return {"dp": _int(row.get("dp")) + paid["dp"], "rarity": RAR[max(r0, r1)] if max(r0, r1) >= 0 else "",
            "item": (paid["item"] if r1 > r0 else row.get("item", "")) if max(r0, r1) >= 0 else "",
            "title": row.get("title") == "yes" or paid["title"], "skill": max(sk0, paid["skill"])}


def _meets(f: dict, t: dict) -> bool:
    head = not f["rarity"] or _rar(t["rarity"]) >= _rar(f["rarity"]) or t["skill"] >= f["skill"]
    return t["dp"] >= f["dp"] and head and (t["title"] or not f["title"])


def _vals(d: dict, t: dict, state: str) -> dict:
    return {"deed": d["deed"], "what": d["what"], "tier": d["tier"], "state": state, "dp": str(t["dp"]),
            "rarity": t["rarity"] or "-", "item": t["item"] or "-", "title": "yes" if t["title"] else "no",
            "skill": str(t["skill"]) if t["skill"] >= 0 else "-"}


def review(new: list, owed_rows: list, paid: dict, level: str = "fair") -> dict:
    """Pure. new = this commit's deeds [{deed, what, tier}], owed_rows = REWARDS.md rows still owed, paid = this
    commit's payments {dp, rarity, item, title, skill (-1 none)} (they count toward every open deed: ponytail, one
    pot per commit). -> {rows [(values, update?)], findings, nudges, lift [{deed, what, tier, dp, item, rarity,
    title}], notes}. A new deed under its floor -> owed + a nudge (asked once); an owed deed still short -> lifted."""
    rows, finds, nudges, lift = [], [], [], []
    for d in owed_rows:
        f, t = floors(d["tier"], level), _total(d, paid)
        if _meets(f, t):
            rows.append([_vals(d, t, "paid"), True])
            continue
        fix = {"deed": d["deed"], "what": d["what"], "tier": d["tier"], "dp": max(0, f["dp"] - t["dp"]),
               "item": "", "rarity": "", "title": bool(f["title"] and not t["title"])}
        if f["rarity"] and _rar(t["rarity"]) < _rar(f["rarity"]) and t["skill"] < f["skill"]:
            if t["item"]:
                fix["item"], fix["rarity"] = t["item"], f["rarity"]
            else:   # no item to lift (a skill under the floor, or nothing): the floor's DP again
                fix["dp"] += f["dp"]
        lift.append(fix)
        finds.append({"kind": "underpaid", "detail": f"{d['what']} ({d['tier']}): lifted by code"})
        rows.append([_vals(d, dict(t, dp=t["dp"] + fix["dp"], rarity=fix["rarity"] or t["rarity"],
                                   title=t["title"] or fix["title"]), "lifted"), True])
    for d in new:
        f, t = floors(d["tier"], level), _total({}, paid)
        ok = _meets(f, t)
        rows.append([_vals(d, t, "paid" if ok else "owed"), False])
        if not ok:
            finds.append({"kind": "underpaid", "detail": f"{d['what']} ({d['tier']}): under the floor, asked once"})
            nudges.append(_fill(T["nudge"], {"what": d["what"], "tier": d["tier"], "floor": _floor_text(f)}))
    return {"rows": rows, "findings": finds, "nudges": nudges, "lift": lift}


# ---------------------------------------------------------------- the engine glue

def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:40] or "deed"


def _new(what: str, facts: dict) -> dict:
    what = records._clean(what)[:D["what_max"]]
    return {"deed": "deed:" + _slug(what), "what": what, "tier": deed_tier(facts)}


def deed(root, p: dict) -> dict:
    """The AI's {op: deed, what, depth?, boss?, climax?, days?} (a story deed outside the quest log / dungeons).
    -> {note, deed} or {error}. Stores nothing: audit writes the REWARDS.md row at commit."""
    what = records._clean(str(p.get("what") or ""))
    if not what:
        return {"error": T["no_what"]}
    for k in ("depth", "days"):
        v = p.get(k)
        if v is not None and (isinstance(v, bool) or not isinstance(v, int) or v < 0):
            return {"error": _fill(T["bad_num"], {"k": k})}
    d = _new(what, {"depth": min(p.get("depth") or 0, D["depth_max"]), "days": min(p.get("days") or 0, D["days_max"]),
                    "boss": p.get("boss") is True, "climax": p.get("climax") is True})
    return {"deed": d, "note": _fill(T["deed_note"], {"what": d["what"], "tier": d["tier"],
                                                      "floor": _floor_text(floors(d["tier"]))})}


def _days(root, since) -> int:
    """Whole in-game days since `since` (a clock minute), on the campaign calendar's own day length."""
    return max(0, clock.now(root) - since) // max(1, clock.day_minutes(clock.calendar(root))) if isinstance(since, int) else 0


def note(root, op: str, c: dict, r: dict) -> None:
    """One accepted Phase 3 request -> this commit's deeds / payments (called from engine._fx)."""
    if op == "quest" and str(c.get("to")) == "done":
        q = quests.get(root, str(c.get("id") or ""))
        if q:
            EVENTS.append(_new(q["title"], {"quest_rank": q["rank"], "days": _days(root, q["since"])}))
    elif op == "clear" and r.get("dungeon_cleared"):
        dg = explore.dungeon(root, (explore.room(root, r["id"]) or {}).get("dungeon", ""))
        if dg:
            EVENTS.append(_new(dg["name"], {"depth": len(dg["floors"]), "boss": True, "days": _days(root, dg["since"])}))
    elif op == "deed" and r.get("deed"):
        EVENTS.append(r["deed"])
    elif op == "loot" and r.get("item"):   # power-system.md §6: a consumable pays at half its rarity (single use)
        EVENTS.append({"rarity": r["item"]["rarity"], "item": r["item"]["item"],
                       **({"consumable": True} if str(c.get("kind") or "").strip().lower() == "consumable" else {})})
    elif op == "forage" and r.get("deed"):   # forage-finds.md: a completed set of half-finds
        EVENTS.append(r["deed"])
    elif op == "title":
        EVENTS.append({"title": True})
    elif op in ("skill_effect", "skill_upgrade") and isinstance(r.get("effect"), dict):
        EVENTS.append({"skill": r["effect"]["envelope"]["idx"]})


def paid_of(events: list, changes: list) -> dict:
    """This commit's payments: the best item, a title, the best skill step, the DP the requests add. A consumable counts
    at half its rarity (index // 2: legendary -> rare) and is never the liftable headline item, so an epic+ deed paid
    only in consumables stays owed (power-system.md §6, REWARD-02)."""
    p = {"dp": 0, "rarity": "", "item": "", "title": False, "skill": -1}
    for e in events:
        if "rarity" not in e:
            pass
        elif e.get("consumable"):
            if _rar(e["rarity"]) // 2 > _rar(p["rarity"]):
                p["rarity"], p["item"] = RAR[_rar(e["rarity"]) // 2], ""
        elif _rar(e["rarity"]) > _rar(p["rarity"]) or (_rar(e["rarity"]) == _rar(p["rarity"]) and not p["item"]):
            p["rarity"], p["item"] = e["rarity"], e["item"]
        p["title"] = p["title"] or e.get("title") is True
        p["skill"] = max(p["skill"], e.get("skill", -1))
    for o in changes:
        if isinstance(o, dict) and o.get("op") == "stat" and str(o.get("key")).lower() == "dp":
            n = o.get("delta")
            p["dp"] += int(n) if isinstance(n, (int, float)) and not isinstance(n, bool) and n > 0 else 0
    return p


def lifted(root, item: str, rarity: str) -> dict:
    """The LOOT.md values of a headline item lifted to `rarity`: its stats re-derived at the new tier (its own stat
    names in order, else the kind's stat; each up to stat_max inside stat_total) and its durability max raised to the
    tier's (the current value gains the same). Unknown item -> the rarity only."""
    row = loot.loot_rows(root).get(item.lower())
    vals = {"rarity": rarity}
    if not row or rarity not in RAR:
        return vals
    t = loot.D["tiers"][rarity]
    kind = next((it["kind"] for it in loot._carried(root) if it["item"].lower() == item.lower()), "")
    names = [s for s, _n in row["stats"]] or [x for x in [loot.D["kind_stat"].get(kind, "")] if x]
    stats, left = [], t["stat_total"]
    for s in names[:loot.D["max_stats"]]:
        n = max(min(t["stat_max"], left), dict(row["stats"]).get(s, 0))
        if n > 0:
            stats.append([s, n])
            left -= n
    vals["stats"] = loot.stats_cell(stats)
    if row["durability"]:
        cur, mx = row["durability"]
        nm = max(mx, t["durability"])
        vals["durability"] = f"{cur + nm - mx}/{nm}"
    return vals


def audit(root, changes: list, level: str = "fair") -> dict:
    """At commit (after phase3_ops): review this commit's deeds + the owed ones against this commit's payments.
    -> {findings, nudges, ops (REWARDS.md rows + the lifts), notes (for the next CODE FACTS)}. Clears EVENTS."""
    new = [e for e in EVENTS if "tier" in e]
    old = owed(root)
    out = {"findings": [], "nudges": [], "ops": [], "notes": []}
    if new or old:
        got = review(new, old, paid_of(EVENTS, changes), level)
        out.update(findings=got["findings"], nudges=got["nudges"])
        for vals, upd in got["rows"]:
            op = {"op": "row", "file": D["file"], "values": vals, "create": D["head"], "why": "rewards (code)"}
            if upd:
                op["match"] = {"deed": vals["deed"]}
            out["ops"].append(op)
        for fx in got["lift"]:
            fixes, why = [], f"reward floor: {fx['what']} (rewards, code)"
            if fx["dp"]:
                out["ops"].append({"op": "stat", "key": "dp", "delta": fx["dp"], "why": why})
                fixes.append(_fill(T["fix_dp"], {"n": fx["dp"]}))
            if fx["item"]:
                out["ops"].append({"op": "row", "file": loot.FILES["loot"], "match": {"item": fx["item"]},
                                   "values": lifted(root, fx["item"], fx["rarity"]), "why": why})
                fixes.append(_fill(T["fix_rarity"], {"item": fx["item"], "rarity": fx["rarity"]}))
            if fx["title"]:
                title = _fill(D["title_fallback"], {"what": fx["what"]})[:loot.D["name_max"]]
                t = loot.add_title(root, {"title": title, "reason": fx["what"]})
                if "ops" in t:
                    out["ops"] += t["ops"]
                    fixes.append(_fill(T["fix_title"], {"title": title}))
            if fixes:
                out["notes"].append(_fill(T["lifted"], {"what": fx["what"], "tier": fx["tier"],
                                                        "fixes": ", ".join(fixes)}))
    EVENTS.clear()
    return out


def facts_lines(root) -> str:
    """clock.FACTS provider: the deed-op hint + each owed deed with its floor."""
    return "\n".join([T["fact"]] + [_fill(T["owed_fact"], {"what": r["what"], "tier": r["tier"],
                                                           "floor": _floor_text(floors(r["tier"]))}) for r in owed(root)])


# ---------------------------------------------------------------- vectors + self-check

def vectors() -> dict:
    v = json.loads(VEC.read_text(encoding="utf-8")) if VEC.is_file() else {}
    cases = v.get("cases") or {}
    cases.setdefault("paid", [   # consumables at half (forage-finds.md / power-system.md §6)
        [{"rarity": "legendary", "item": "Phoenix Pill", "consumable": True}],
        [{"rarity": "rare", "item": "Stim", "consumable": True}, {"rarity": "uncommon", "item": "Knife"}],
        [{"rarity": "epic", "item": "Elixir", "consumable": True}, {"rarity": "uncommon", "item": "Ring"}],
        [{"rarity": "uncommon", "item": "Herb", "consumable": True}],
        [{"rarity": "epic", "item": "Sword"}, {"rarity": "legendary", "item": "Pill", "consumable": True}]])
    cases = cases if "tier" in cases else {**cases, **{
        "tier": [{}, {"quest_rank": 1}, {"quest_rank": 3}, {"quest_rank": 5}, {"boss": True}, {"climax": True},
                 {"depth": 5, "boss": True}, {"depth": 100}, {"depth": 49}, {"days": 30}, {"days": 365},
                 {"quest_rank": 2, "days": 8}, {"boss": "yes"}, {"depth": "100"}],
        "floors": [[t, lv] for t in TIERS for lv in ("gentle", "fair", "brutal")],
        "review": [
            {"new": [{"deed": "deed:tower", "what": "the 100-floor Tower", "tier": "legendary"}], "owed": [],
             "paid": {"dp": 0, "rarity": "", "item": "", "title": False, "skill": 1}, "level": "fair"},
            {"new": [{"deed": "deed:tower", "what": "the 100-floor Tower", "tier": "legendary"}], "owed": [],
             "paid": {"dp": 30, "rarity": "legendary", "item": "Crown", "title": True, "skill": -1}, "level": "fair"},
            {"new": [], "owed": [{"deed": "deed:tower", "what": "the 100-floor Tower", "tier": "legendary", "dp": "5",
                                  "rarity": "rare", "item": "Ring", "title": "no", "skill": "1"}],
             "paid": {"dp": 2, "rarity": "", "item": "", "title": False, "skill": -1}, "level": "brutal"},
            {"new": [], "owed": [{"deed": "deed:wolf", "what": "the wolf den", "tier": "major", "dp": "0",
                                  "rarity": "-", "item": "-", "title": "no", "skill": "-"}],
             "paid": {"dp": 1, "rarity": "", "item": "", "title": False, "skill": -1}, "level": "fair"},
            {"new": [], "owed": [{"deed": "deed:wolf", "what": "the wolf den", "tier": "major", "dp": "3",
                                  "rarity": "-", "item": "-", "title": "no", "skill": "-"}],
             "paid": {"dp": 1, "rarity": "", "item": "", "title": False, "skill": 2}, "level": "fair"},
            {"new": [{"deed": "deed:rats", "what": "rats", "tier": "minor"}], "owed": [],
             "paid": {"dp": 1, "rarity": "", "item": "", "title": False, "skill": -1}, "level": "gentle"}]}}
    return {"cases": cases, "want": {
        "tier": [deed_tier(f) for f in cases["tier"]],
        "floors": [floors(t, lv) for t, lv in cases["floors"]],
        "skill_floor": {t: skill_floor(t) for t in TIERS + [""]},
        "review": [review(c["new"], c["owed"], c["paid"], c["level"]) for c in cases["review"]],
        "paid": [paid_of(e, []) for e in cases["paid"]]}}


def _scenario() -> None:
    """The glue on a plain folder: a legendary deed underpaid -> owed + nudge; the next commit lifts it."""
    import tempfile
    EVENTS.clear()
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        r = deed(root, {"what": "cleared the 100-floor Tower", "depth": 100, "boss": True})
        assert r["deed"]["tier"] == "legendary", r
        assert "error" in deed(root, {"what": "x", "depth": -3}) and "error" in deed(root, {"depth": 2})
        note(root, "deed", {}, r)
        note(root, "loot", {}, {"item": {"item": "Wet-step Boots", "rarity": "common"}})
        assert current_tier(root) == "legendary"
        a = audit(root, [{"op": "stat", "key": "dp", "delta": 2}])
        assert a["nudges"] and a["findings"][0]["kind"] == "underpaid" and not EVENTS
        assert a["ops"][0]["values"]["state"] == "owed" and a["ops"][0]["values"]["item"] == "Wet-step Boots"
        records.apply(root, a["ops"], {})
        assert [x["deed"] for x in owed(root)] == ["deed:cleared-the-100-floor-tower"]
        assert "Reward owed" in facts_lines(root) and current_tier(root) == "legendary"
        b = audit(root, [])   # the AI ignored the nudge: code lifts
        kinds = [o["op"] for o in b["ops"]]
        assert kinds.count("stat") == 1 and b["ops"][1]["delta"] == 23, b["ops"]
        assert any(o.get("file") == "LOOT.md" and o["values"]["rarity"] == "legendary" for o in b["ops"])
        assert any(o.get("file") == "TITLES.md" for o in b["ops"]) and b["notes"]
        assert b["ops"][0]["values"]["state"] == "lifted" and b["ops"][0]["match"]
        records.apply(root, [o for o in b["ops"] if o.get("file") != "LOOT.md"], {})
        assert owed(root) == [] and current_tier(root) == ""
        # a lifted headline item is re-derived at its new rarity (stats + durability), not just re-labelled
        (root / "CHARACTER.md").write_text("# CHARACTER\n\n## Equipment\n| item | kind | slot | qty | note |\n"
                                           "|---|---|---|---|---|\n| Wet-step Boots | armor | feet | 1 | |\n"
                                           "| Old Blade | weapon | hand | 1 | |\n", encoding="utf-8")
        (root / "LOOT.md").write_text("# LOOT\n| item | rarity | stats | durability | upgrade | set | identified | lore |\n"
                                      "|---|---|---|---|---|---|---|---|\n| Wet-step Boots | common |  | 15/20 | 0 |  | yes |  |\n"
                                      "| Old Blade | uncommon | attack+1, speed+1 | 30/30 | 0 |  | yes |  |\n", encoding="utf-8")
        assert lifted(root, "Wet-step Boots", "legendary") == {"rarity": "legendary", "stats": "defense+2",
                                                               "durability": "75/80"}
        assert lifted(root, "old blade", "epic") == {"rarity": "epic", "stats": "attack+2, speed+1", "durability": "60/60"}
        assert lifted(root, "Nothing", "epic") == {"rarity": "epic"}


def check(regen: bool = False) -> None:
    got = vectors()
    if regen:
        VEC.write_text(json.dumps(got, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print("rewards vectors regenerated")
        return
    want = json.loads(VEC.read_text(encoding="utf-8"))["want"]
    for k, w in want.items():
        assert json.loads(json.dumps(got["want"][k])) == w, (k, got["want"][k], w)
    w = got["want"]
    assert w["tier"][7] == "legendary" and w["tier"][0] == "minor" and w["skill_floor"]["legendary"] == 5
    assert w["review"][0]["nudges"] and not w["review"][1]["findings"] and w["review"][2]["lift"]
    # REWARD-02: an epic deed paid only in consumables (even a legendary one, + its DP + a title) stays owed
    pc = dict(paid_of([{"rarity": "legendary", "item": "Pill", "consumable": True}], [{"op": "stat", "key": "dp",
                                                                                       "delta": 10}]), title=True)
    assert review([{"deed": "d", "what": "w", "tier": "epic"}], [], pc)["nudges"]
    assert not review([{"deed": "d", "what": "w", "tier": "major"}], [], dict(pc, dp=4))["nudges"]
    EVENTS.clear()
    note(Path("."), "loot", {"kind": "Consumable"}, {"item": {"item": "Pill", "rarity": "epic"}})
    assert EVENTS.pop() == {"rarity": "epic", "item": "Pill", "consumable": True}
    _scenario()
    print("rewards check ok")


if __name__ == "__main__":
    check("--regen" in sys.argv)
