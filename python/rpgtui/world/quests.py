"""Quests + bounty boards (docs/features/quests-bounties.md, Phase 3 wave 1). The AI invents quests (giver, plot,
objectives, a proposed reward) as JSON; code validates them, clamps the reward into a band (era day-keep x rank x
settlement size x difficulty dial, never below the band: no reward famine), keeps the quest log (state, objectives,
deadlines on the code clock) and runs a bounty board per settlement (era-flavoured: guild / sect / police / station,
rank-gated by the hero's board rank = quests done). Completion returns Records change ops (coins + items) for the
turn's commit: Records pays.

Truth = the `quest` table in game.db (ensure_schema creates it); QUESTS.md is its .md copy (export / import round
trip, like clock's TIMED_EVENTS.md). Tuning + text: data/quests.json. Twin: rust/src/world/quests.rs (parity:
data/quests_vectors.json). Self-check: `python -m rpgtui.world.quests` (--regen rewrites the expected values).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from ..core import clock
from . import difficulty, world
from ..power import skillfx
from ..core.store import is_save

D = json.loads((Path(__file__).parent.parent / "data" / "quests.json").read_text(encoding="utf-8"))
DOC = "QUESTS.md"
COLS = ("id", "kind", "state", "rank", "title", "giver", "place", "board", "deadline", "reward", "items",
        "objectives", "proposed", "plot", "since")
SQL = ("CREATE TABLE IF NOT EXISTS quest (id TEXT PRIMARY KEY, ord INTEGER, kind TEXT, state TEXT, rank INTEGER, "
       "title TEXT, giver TEXT, place TEXT, board TEXT, deadline INTEGER, reward INTEGER, items TEXT, "
       "objectives TEXT, proposed INTEGER, plot TEXT, since INTEGER)")
OPEN = ("offered", "accepted")


# ---------------------------------------------------------------- small helpers

def _txt(v) -> str:
    """One clean line: whitespace collapsed, '|' -> '/', at most text_max characters."""
    s = " ".join(str(v).split()).replace("|", "/") if isinstance(v, (str, int)) and not isinstance(v, bool) else ""
    return s[:D["text_max"]].strip()


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def _int(v) -> int | None:
    return v if isinstance(v, int) and not isinstance(v, bool) else None


def _js(v) -> str:
    return json.dumps(v, separators=(",", ":"), ensure_ascii=False)


def _fill(s: str, v: dict) -> str:
    for k, x in v.items():
        s = s.replace("{" + k + "}", str(x))
    return s


# ---------------------------------------------------------------- the table + its .md copy

def _parse_doc(text: str) -> list[tuple]:
    out = []
    for line in text.split("\n"):
        c = [x.strip() for x in line.strip().strip("|").split("|")]
        if len(c) == len(COLS) and c[3].isdigit() and c[9].lstrip("-").isdigit():
            n = lambda x: int(x) if x.lstrip("-").isdigit() else None   # noqa: E731
            out.append((c[0], c[1], c[2], int(c[3]), c[4], c[5], c[6], c[7], n(c[8]), int(c[9]), c[10], c[11],
                        n(c[12]), c[13], n(c[14]) or 0))
    return out


def ensure_schema(con) -> None:
    """Create the quest table; a save without it (new, or just imported from .md) fills it from QUESTS.md."""
    if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='quest'").fetchone():
        return
    con.execute(SQL)
    r = con.execute("SELECT body FROM doc WHERE path=?", (DOC,)).fetchone()
    for i, row in enumerate(_parse_doc(bytes(r[0]).decode("utf-8", errors="replace") if r else "")):
        con.execute(f"INSERT OR REPLACE INTO quest(ord, {', '.join(COLS)}) VALUES ({', '.join('?' * 16)})", (i, *row))


def _q(r) -> dict:
    q = dict(zip(COLS, r))
    q["items"], q["objectives"] = json.loads(q["items"] or "[]"), json.loads(q["objectives"] or "[]")
    return q


def _rows(root, where: str = "", args=()) -> list[dict]:
    if not is_save(root):
        return []
    with root.save.tx():
        ensure_schema(root.save.con)
        return [_q(r) for r in root.save.con.execute(
            f"SELECT {', '.join(COLS)} FROM quest {where} ORDER BY ord", args).fetchall()]


def _save_doc(root) -> None:
    """Rewrite QUESTS.md from the table (inside the caller's transaction)."""
    rows = root.save.con.execute(f"SELECT {', '.join(COLS)} FROM quest ORDER BY ord").fetchall()
    cell = lambda x: "" if x is None else str(x)   # noqa: E731
    root.save.put(DOC, D["doc_head"] + "".join("| " + " | ".join(cell(x) for x in r) + " |\n" for r in rows))


def log(root) -> list[dict]:
    """Every quest (all states), in the order they were offered."""
    return _rows(root)


def get(root, qid: str) -> dict | None:
    r = _rows(root, "WHERE id=?", (qid,))
    return r[0] if r else None


# ---------------------------------------------------------------- era, place, band

def _tmpl(root) -> dict:
    era = (root.save.meta("world_era") if is_save(root) else None) or world.D["default"]
    try:
        return world.template(era)
    except KeyError:
        return world.template(world.D["default"])


def day_keep(t: dict) -> int:
    """The era's cheapest lodging + cheapest meal: one day's keep, the reward unit."""
    return max(1, t["services"]["lodging"]["tiers"][0][1] + t["services"]["meal"]["tiers"][0][1])


def band(keep: int, rank: int, size_pct: int = 100, level: str = "fair", root=None) -> list[int]:
    """[lo, hi] reward band in the era coin. The dial never cuts (gentle = fair); brutal pays danger money."""
    lo, hi = D["band"][rank - 1]
    k = keep * size_pct * skillfx.val(root, "quests.dial_pct." + difficulty.level_of(level), D["dial_pct"][difficulty.level_of(level)])
    return [max(1, lo * k // 10000), max(1, hi * k // 10000)]


def clamp_reward(proposed, lo: int, hi: int) -> int:
    """The AI's proposal into [lo, hi]; none = the middle. lo is the fairness floor."""
    return (lo + hi) // 2 if proposed is None else max(lo, min(hi, proposed))


def _state(root) -> dict:
    from ..core.engine_native import state_map
    return state_map(root) if (root / "STATE.md").is_file() else {}


def _here(root) -> str:
    return world.here(_state(root).get("position", ""))


def _settle(root, place: str) -> tuple[str, str, str, str]:
    """(place id or the text as given, settlement id, its size, its name); '' where the world tree has none."""
    if not is_save(root) or not place:
        return place, "", "", ""
    pid = world.find(root.save, place)
    if not pid:
        return place, "", "", ""
    s = next((r for r in world._chain_rows(root.save, pid) if r["level"] == "settlement"), None)
    return (pid, s["id"], s["size"], s["name"]) if s else (pid, "", "", "")


def _board_kind(t: dict) -> str:
    return D["era_board"].get(t["key"].split("+")[0], "guild")


def hero_rank(root) -> int:
    """1 + thresholds of rank_at reached by the count of done quests (rank_at[0] = 0: always rank 1)."""
    n = len(_rows(root, "WHERE state='done'"))
    return max(1, sum(n >= t for t in D["rank_at"]))


# ---------------------------------------------------------------- the AI's proposal

def validate(root, p) -> dict:
    """An AI quest proposal -> {quest (or None), band, errors, notes}. Structure errors reject it; numbers are
    clamped (reward into the band, items to the rank's count, a bounty's rank to its settlement's cap) with a note.
    Proposal: {id?, kind: quest|bounty, title, giver, place?, rank 1-5, objectives [text], deadline? ('3 days'),
    reward? (int), items? [names], plot?}."""
    errs, notes = [], []
    if not isinstance(p, dict):
        return {"quest": None, "band": [0, 0], "errors": ["quest: needs a JSON object"], "notes": []}
    kind = p.get("kind") or "quest"
    if kind not in D["kinds"]:
        errs.append(f"kind: '{kind}' is not one of {', '.join(D['kinds'])}")
    title = _txt(p.get("title"))
    if not title:
        errs.append("title: required")
    objs = p.get("objectives")
    objs = [_txt(o) for o in objs] if isinstance(objs, list) else None
    if not objs or not all(objs) or len(objs) > D["max_objectives"]:
        errs.append(f"objectives: 1-{D['max_objectives']} non-empty texts")
    rank = _int(p.get("rank"))
    if rank is None or not 1 <= rank <= D["ranks"]:
        errs.append(f"rank: a whole number 1-{D['ranks']}")
        rank = 1
    cal, now = clock.calendar(root), clock.now(root)
    deadline, dl = None, p.get("deadline")
    if dl not in (None, ""):
        m = clock.parse_duration(dl if _int(dl) is not None else str(dl), cal)
        if not m:
            errs.append(f"deadline: can't read '{dl}' (try: 3 days, a week)")
        else:
            deadline = now + m
    items = p.get("items") or []
    if not isinstance(items, list) or not all(_txt(x) for x in items):
        errs.append("items: a list of item names")
        items = []
    items = [_txt(x) for x in items]
    proposed = p.get("reward")
    if proposed is not None and (_int(proposed) is None or proposed < 0):
        errs.append("reward: a whole number of coins (or leave it out)")
        proposed = None
    pid, sid, size, _name = _settle(root, _txt(p.get("place")) or _here(root))
    if kind == "bounty" and not sid:
        errs.append(f"place: a bounty is posted on a settlement's board; '{pid}' is in none")
    t = _tmpl(root)
    if kind == "bounty" and sid:
        cap = D["size_cap"].get(size, D["size_cap_default"])
        if rank > cap:
            notes.append(f"rank {rank} -> {cap}: the highest posting this settlement's board takes")
            rank = cap
    if len(items) > D["items_max"][rank - 1]:
        notes.append(f"items cut to {D['items_max'][rank - 1]} for rank {rank}")
        items = items[:D["items_max"][rank - 1]]
    size_pct = next((s[1] for s in t["sizes"] if s[0] == size), 100)
    b = band(day_keep(t), rank, size_pct, difficulty.read(root), root)
    reward = clamp_reward(proposed, *b)
    if proposed is None:
        notes.append(f"reward set to {reward} {t['coin']} (band {b[0]}-{b[1]})")
    elif reward != proposed:
        notes.append(f"reward {proposed} -> {reward} {t['coin']} (band {b[0]}-{b[1]})")
    if errs:
        return {"quest": None, "band": b, "errors": errs, "notes": notes}
    raw = _txt(p.get("id")).rsplit(":", 1)[-1]
    q = {"id": "quest:" + (_slug(raw) or _slug(title) or "q"), "kind": kind, "state": "offered", "rank": rank,
         "title": title, "giver": _txt(p.get("giver")), "place": pid, "board": sid if kind == "bounty" else "",
         "deadline": deadline, "reward": reward, "items": items, "objectives": [[o, False] for o in objs],
         "proposed": proposed, "plot": _txt(p.get("plot")), "since": now}
    return {"quest": q, "band": b, "errors": [], "notes": notes}


def offer(root, p) -> dict:
    """Validate + store a proposal as an offered quest (a bounty = a posting on its settlement's board). -> the
    validate dict (quest id made unique); with errors nothing is stored."""
    v = validate(root, p)
    if v["errors"]:
        return v
    if not is_save(root):
        return {**v, "quest": None, "errors": ["quests need the app's game.db"]}
    q = v["quest"]
    with root.save.tx():
        con = root.save.con
        ensure_schema(con)
        base, n = q["id"], 2
        while con.execute("SELECT 1 FROM quest WHERE id=?", (q["id"],)).fetchone():
            q["id"], n = f"{base}-{n}", n + 1
        o = con.execute("SELECT COALESCE(MAX(ord), -1) + 1 FROM quest").fetchone()[0]
        row = [q[k] for k in COLS]
        row[COLS.index("items")], row[COLS.index("objectives")] = _js(q["items"]), _js(q["objectives"])
        con.execute(f"INSERT INTO quest(ord, {', '.join(COLS)}) VALUES ({', '.join('?' * 16)})", (o, *row))
        _save_doc(root)
    return v


# ---------------------------------------------------------------- state

def _set(root, qid: str, **kv) -> None:
    with root.save.tx():
        for k, x in kv.items():
            root.save.con.execute(f"UPDATE quest SET {k}=? WHERE id=?", (x, qid))
        _save_doc(root)


def expire(root, now: int | None = None) -> dict:
    """Open quests whose deadline has come (deadline <= now) -> expired. Call after the turn's clock advance.
    -> {ids, note}."""
    now = clock.now(root) if now is None else now
    gone = _rows(root, "WHERE state IN ('offered', 'accepted') AND deadline IS NOT NULL AND deadline <= ?", (now,))
    if gone:
        with root.save.tx():
            for q in gone:
                _set(root, q["id"], state="expired")
    return {"ids": [q["id"] for q in gone],
            "note": "\n".join(_fill(D["fact_expired"], {"id": q["id"], "title": q["title"]}) for q in gone)}


def move(root, qid: str, to: str) -> dict:
    """offered -> accepted / failed / expired; accepted -> done / failed / expired (data/quests.json moves).
    Accepting is rank-gated (hero rank + reach). Done -> Records ops paying the stored reward.
    -> {id, from, to, ops} or {error}: nothing changed."""
    expire(root)
    q = get(root, qid)
    if q is None:
        return {"error": f"{qid}: no such quest"}
    if to not in D["moves"].get(q["state"], []):
        return {"error": f"{qid}: can't go {q['state']} -> {to}"}
    if to == "accepted":
        r = hero_rank(root)
        if q["rank"] > r + D["reach"]:
            return {"error": f"{qid}: rank {q['rank']} is beyond the hero's reach (rank {r})"}
    ops = reward_ops(root, q) if to == "done" else []
    _set(root, qid, state=to)
    return {"id": qid, "from": q["state"], "to": to, "ops": ops}


def progress(root, qid: str, n: int) -> dict:
    """Mark objective n (1-based) of an accepted quest done. -> {id, objectives, all_done} or {error}."""
    q = get(root, qid)
    if q is None or q["state"] != "accepted":
        return {"error": f"{qid}: no accepted quest by that id"}
    if _int(n) is None or not 1 <= n <= len(q["objectives"]):
        return {"error": f"{qid}: objective {n} out of 1-{len(q['objectives'])}"}
    q["objectives"][n - 1][1] = True
    _set(root, qid, objectives=_js(q["objectives"]))
    return {"id": qid, "objectives": q["objectives"], "all_done": all(d for _, d in q["objectives"])}


def _coin_key(root) -> str:
    from . import needs
    return needs._coins(_state(root))[0]


def reward_ops(root, q: dict) -> list[dict]:
    """Records change requests paying a quest: coins into the hero's money resource (the era coin, added, when the
    sheet has none) + each reward item."""
    key = _coin_key(root)
    why = f"quest reward: {q['title']} (quests, code)"
    ops = [{"op": "stat", "key": key or _tmpl(root)["coin"], "delta": q["reward"], "why": why}]
    if not key:
        ops[0]["new"] = True
    return ops + [{"op": "item", "name": n, "qty": 1, "new": True, "kind": "loot", "why": why} for n in q["items"]]


# ---------------------------------------------------------------- the board + CODE FACTS

def board(root, place: str | None = None) -> dict:
    """The bounty board of the place's settlement (default: where the hero is): {settlement, name, kind, label, rank,
    rank_name, postings [quest + open (the hero may take it)]}."""
    expire(root)
    _pid, sid, _size, name = _settle(root, place or _here(root))
    t = _tmpl(root)
    kind, r = _board_kind(t), hero_rank(root)
    posts = sorted(_rows(root, "WHERE kind='bounty' AND state='offered' AND board=?", (sid,)) if sid else [],
                   key=lambda q: q["rank"])
    return {"settlement": sid, "name": name, "kind": kind, "label": D["boards"][kind]["label"], "rank": r,
            "rank_name": D["boards"][kind]["ranks"][r - 1],
            "postings": [{**q, "open": q["rank"] <= r + D["reach"]} for q in posts]}


def facts_lines(root) -> str:
    """clock.register(quests.facts_lines): the open quests (deadlines on the code clock) + the board here."""
    if not is_save(root):
        return ""
    expire(root)
    cal, now, coin = clock.calendar(root), clock.now(root), _tmpl(root)["coin"]
    lines = []
    for q in _rows(root, "WHERE state='accepted' OR (state='offered' AND kind='quest')")[:D["max_facts"]]:
        nxt = next((o for o, d in q["objectives"] if not d), D["fact_all_done"])
        due = _fill(D["fact_due"], {"date": clock.render(q["deadline"], cal),
                                    "span": clock.span_text(q["deadline"] - now, cal)}) if q["deadline"] is not None else ""
        lines.append(_fill(D["fact_quest"], {
            "id": q["id"], "title": q["title"], "kind": q["kind"], "rank": q["rank"], "state": q["state"], "due": due,
            "reward": q["reward"], "coin": coin, "items": "; items: " + ", ".join(q["items"]) if q["items"] else "",
            "giver": q["giver"] or "-", "place": q["place"] or "-", "done": sum(d for _, d in q["objectives"]),
            "total": len(q["objectives"]), "next": nxt}))
    b = board(root)
    if b["postings"]:
        lines.append(_fill(D["fact_board"], {"label": b["label"], "where": b["name"], "n": len(b["postings"]),
                                             "open": sum(p["open"] for p in b["postings"]), "rank": b["rank"],
                                             "rank_name": b["rank_name"]}))
    return "\n".join(lines) or D["fact_none"]


def propose_prompt(root) -> str:
    """The quest giver's instructions (prompts/quests/propose.md) with this world's era, coin, board and bands.
    Needs make_promptpack.py to have sealed the prompt (integration)."""
    from ..ai import prompts
    t = _tmpl(root)
    kind = _board_kind(t)
    lv = difficulty.read(root)
    bands = "; ".join(f"rank {i + 1}: {'-'.join(map(str, band(day_keep(t), i + 1, 100, lv)))}" for i in range(D["ranks"]))
    return _fill(prompts.get("quests/propose"), {
        "era": t["key"], "coin": t["coin"], "board": D["boards"][kind]["label"],
        "ranks": ", ".join(D["boards"][kind]["ranks"]), "bands": bands, "max_objectives": D["max_objectives"],
        "here": _here(root) or "-", "hero_rank": hero_rank(root)})


# ---------------------------------------------------------------- self-check (parity vectors)

VEC = Path(__file__).parent.parent / "data" / "quests_vectors.json"


def _scenario(v: dict) -> dict:
    """Run the vectors' save scenario; returns what the Rust twin must reproduce."""
    from ..core import store
    sc, got = v["scenario"], {}
    with store.tempdir() as d:
        save = store.Save.open(Path(d) / "vale")
        root = save.root
        assert world.store_world(save, v["world"]) == []
        for name, text in sc["files"].items():
            (root / name).write_text(text, encoding="utf-8")
        got["offers"] = [offer(root, p) for p in sc["proposals"]]
        got["rank0"] = hero_rank(root)
        got["board"] = board(root)
        got["facts"] = facts_lines(root)
        got["moves"] = [move(root, qid, to) if n is None else progress(root, qid, n) for qid, to, n in sc["moves"]]
        clock.set_now(root, clock.now(root) + sc["skip"])
        got["expire"] = expire(root)
        got["facts2"] = facts_lines(root)
        got["log"] = log(root)
        got["doc"] = save.get(DOC).decode("utf-8")
        # the .md copy alone rebuilds the table (import from a .md save)
        with save.tx():
            save.con.execute("DROP TABLE quest")
        got["reimport"] = log(root) == got["log"]
    return json.loads(json.dumps(got))


def check(regen: bool = False) -> None:
    v = json.loads(VEC.read_text(encoding="utf-8"))
    for keep, rank, pct, lv, want in v["band"]:
        assert band(keep, rank, pct, lv) == want, (keep, rank, pct, lv, band(keep, rank, pct, lv))
    for prop, lo, hi, want in v["clamp"]:
        assert clamp_reward(prop, lo, hi) == want, (prop, lo, hi)
    for era, want in v["day_keep"].items():
        assert day_keep(world.template(era)) == want, era
    got = _scenario(v)
    if regen:
        v["want"] = got
        VEC.write_text(json.dumps(v, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print("quests vectors regenerated")
        return
    for k, w in v["want"].items():
        assert got[k] == w, (k, got[k], w)
    # invariants: the floor holds, bad proposals store nothing, rewards are paid only on done
    for o in got["offers"]:
        assert o["errors"] or o["band"][0] <= o["quest"]["reward"] <= o["band"][1], o
    assert any(o["errors"] for o in got["offers"]) and got["reimport"]
    assert all(m.get("ops") == [] for m in got["moves"] if m.get("to") not in (None, "done"))
    assert any(m.get("to") == "done" and m["ops"] for m in got["moves"])
    assert got["expire"]["ids"], "a deadline passed in the scenario"
    print("quests check ok")


if __name__ == "__main__":
    check("--regen" in sys.argv)
