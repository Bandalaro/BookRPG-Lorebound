"""ascend.py — the LADDER past Master + BREAKTHROUGHS (docs/features/ladder-breakthroughs-trials.md; power-system.md §4).
Twin: rust/src/power/ascend.rs; both read data/ascend.json and are pinned by data/ascend_vectors.json.

Ranks 0-5 repeat inside a realm; realm names come from the power profile `ladder` (none = no breakthroughs, mastery
titles instead). A breakthrough is a code-run closed-door seclusion, reachable alone: time passes on the code clock
(the /timeskip path: needs tick, a timed event interrupts), offered resources + help items are spent, an insight check
(mind/spirit) and a tribulation (vigor/spirit) are rolled on the dice stream (-> dice ledger), both scaled by realm x
the difficulty dial. Success = realm + 1 + a deed (epic; the first realm past Master legendary). Failure = a priced
setback (wounds, the power bar emptied, a retry date), never death. The AI must show the risk first: without
"confirm": true the op only weighs the odds.

  realm(root) / status(root)                       the hero's realm + gate / odds (the CODE FACTS reads it)
  breakthrough(root, plan, cursor, seed, level)    {ops, note, rolls [(before, outcome, after)], cursor, deed?, fx} | {error}
  guard(changes)                                   AI requests that would write the realm mirror themselves
  facts_lines(root)                                the CODE FACTS lines (ready + risk / realm / cooldown / mastery)
  after(root, op, c, r)                            engine._fx hook: deeds + titles -> rewards, fx events, notes
                                                   (+ the evolution map's "reached a predicted node" moment)
Check: python -m rpgtui.power.ascend   (--regen rewrites the vectors' expected values)
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

from ..items import charsheet
from ..core import clock, pipeline, records
from ..world import difficulty, needs
from ..games import diceledger
from . import ladder, power, practice, rewards
from . import skillatoms
from ..core.engine_native import state_map
from ..core.store import P

DATA = Path(__file__).parent.parent / "data"
D = json.loads((DATA / "ascend.json").read_text(encoding="utf-8"))
T = D["text"]
VECTORS = DATA / "ascend_vectors.json"
_DONE: list[str] = []   # "<root>|<turn>" that already ran a breakthrough / trial op (one per turn; ops land at commit)


def _fill(s: str, **v) -> str:
    for k, x in v.items():
        s = s.replace("{" + k + "}", str(x))
    return s


def _sg(n: int) -> str:
    return f"{n:+d}"


def _read(root, rel: str) -> str:
    p = P(root) / rel
    return p.read_text(encoding="utf-8").replace("\r\n", "\n") if p.is_file() else ""


def _n(s) -> int:
    s = str(s or "").strip()
    return int(s) if s.isascii() and s.isdigit() and len(s) <= 12 else 0


def table_rows(text: str, need: set) -> list[dict]:
    """Rows of every table whose header has the `need` columns (shared by trials)."""
    lines, out = text.split("\n"), []
    for t in records.tables(text):
        if need <= set(t["head"]):
            out += [dict(zip(t["head"], records._cells(lines[i]))) for i in t["rows"]]
    return out


def once(root, what: str = "") -> str:
    """'' and marks this turn, or the refusal when a breakthrough / trial op already ran this turn."""
    k = f"{P(root)}|{state_map(P(root)).get('last_turn', '')}"
    if k in _DONE:
        return T["once"]
    _DONE.append(k)
    del _DONE[:-16]
    return ""


def seed_cursor(root, seed, cursor) -> tuple[int, int]:
    if seed is None:
        seed = diceledger.seed_of(P(root))
    if cursor is None:
        c = str(state_map(P(root)).get("rng_cursor") or "").strip()
        cursor = int(c) if c.isascii() and c.isdigit() and len(c) <= 9 else 0
    return seed, cursor


def roll(what: str, cap: int, sit: int, target: int, seed: int, cursor: int) -> dict:
    return pipeline.roll_checks({"checks": [{"actor": "hero", "action": what, "stakes": "breakthrough", "capability": cap,
                                             "situational": sit, "target": target, "opposed_by": "",
                                             "opp_capability": 0, "opp_situational": 0}]}, seed, cursor)[0]


def roll_text(what: str, o: dict) -> str:
    return _fill(T["roll"], what=what, total=o["total"], target=o["target"], degree=o["degree"])


# ---------------------------------------------------------------- the hero

def attrs(root, profile: dict | None = None) -> dict:
    """{role: best attribute rating feeding it} from CHARACTER.md attributes (power.role_of)."""
    root = P(root)
    if not (root / "CHARACTER.md").is_file():
        return {}
    at = charsheet.parse(root)["attributes"]
    names, out = [a["name"] for a in at], {}
    for a in at:
        for r in power.role_of(a["name"], names, profile):
            out[r] = max(out.get(r, 0), int(a["rating"]))
    return out


def cap(a: dict, r1: str, r2: str) -> int:
    """capability from two roles: the better one leads (skillatoms.capability)."""
    x, y = int(a.get(r1, 0)), int(a.get(r2, 0))
    return skillatoms.capability(max(x, y), min(x, y))


def sessions(root, sid: str) -> int:
    hero = practice.hero_id(P(root))
    return sum(r["sessions"] for r in practice.ledger_text(_read(root, practice.LEDGER))
               if r["actor"] == hero and r["skill"] == sid)


def signature(root) -> dict | None:
    """The hero's signature skill: top rank, then practice sessions (first on a tie)."""
    best = None
    for s in ladder.skills(P(root)):
        n = sessions(root, s["skill"])
        if best is None or (s["rank"], n) > (best["rank"], best["sessions"]):
            best = {"skill": s["skill"], "name": s["name"], "rank": s["rank"], "sessions": n}
    return best


def rows(root) -> list[dict]:
    return table_rows(_read(root, D["file"]), {"hero", "to", "result"})


def realm(root) -> int:
    """The hero's realm: the latest success row's `to` in ASCEND.md (0 = not yet past Master; old saves 0)."""
    hero = practice.hero_id(P(root))
    ok = [r for r in rows(root) if r["hero"] == hero and r["result"] in ("success", "wounded")]
    return _n(ok[-1]["to"]) if ok else 0


def deviation_open(root) -> bool:
    """body-mutations.md: the hero's latest breakthrough was a tribulation setback written this turn or the last, so a
    qi deviation may mark the body (mutations.add source 'deviation'; mutations.facts_lines offers it)."""
    hero = practice.hero_id(P(root))
    mine = [r for r in rows(root) if r["hero"] == hero]
    now = _n("".join(ch for ch in str(state_map(P(root)).get("last_turn") or "") if ch.isdigit()))
    return bool(mine) and mine[-1]["result"] == "setback" and \
        _n("".join(ch for ch in str(mine[-1].get("turn") or "") if ch.isdigit())) >= now


def realm_name(profile: dict, r: int) -> str:
    lad = profile.get("ladder") or []
    return T["mortal"] if r <= 0 or not lad else lad[min(r, len(lad)) - 1]


def targets(r: int, level: str) -> dict:
    """{insight, tribulation} targets at realm r under the dial (pure; vectors)."""
    up = r * D["per_realm"]
    return {"insight": difficulty.adjust_target(D["insight_t"] + up, level),
            "tribulation": difficulty.adjust_target(D["trib_t"] + up, level)}


def cooldown_days(r: int) -> int:
    return D["cooldown_days"] + r * D["cooldown_per_realm"]


def _ktilt(root) -> int:
    """karma.md: the band tilts the tribulation (+-1); preview, CODE FACTS and the roll all add the same number."""
    from ..social import karma   # lazy: karma imports ascend
    return karma.tilt(root, "tribulation")


def status(root, level: str | None = None) -> dict:
    """{ladder, realm, top, name, next, sig, ready, why, more, retry_after, targets, icap, tcap, days} for the hero."""
    root = P(root)
    pf = power.profile_of(root)
    lad, r = pf.get("ladder") or [], realm(root)
    lv = difficulty.read(root) if level is None else level
    a, sig = attrs(root, pf), signature(root)
    st = {"ladder": bool(lad), "realm": r, "top": len(lad), "name": realm_name(pf, r),
          "next": realm_name(pf, r + 1) if r < len(lad) else "", "sig": sig, "ready": False, "why": "", "more": 0,
          "retry_after": 0, "targets": targets(r, lv), "icap": cap(a, "mind", "spirit"), "tcap": cap(a, "vigor", "spirit"),
          "days": D["min_days"] * (r + 1), "power": pf["pools"].get("power") or "power"}
    hero = practice.hero_id(root)
    mine = [x for x in rows(root) if x["hero"] == hero]
    if mine:
        st["retry_after"] = _n(mine[-1].get("retry_after"))
    if not lad:
        st["why"] = "no_ladder"
    elif r >= len(lad):
        st["why"] = "peak"
    elif not sig:
        st["why"] = "no_skill"
    elif sig["rank"] < D["gate_rank"]:
        st["why"] = "not_master"
    else:
        ok = [x for x in mine if x["result"] in ("success", "wounded")]
        st["more"] = max(0, D["realm_sessions"] - (sig["sessions"] - _n(ok[-1]["sessions"]))) if r >= 1 and ok else 0
        if st["more"]:
            st["why"] = "more"
        elif st["retry_after"] > clock.now(root):
            st["why"] = "cooldown"
    st["ready"] = st["why"] == ""
    return st


def _why(st: dict, root) -> str:
    s = st["sig"] or {}
    return _fill(T[st["why"]], name=st["name"], skill=s.get("name", ""), rank=practice.rank_name(s.get("rank", 0)),
                 n=st["more"], date=clock.render(st["retry_after"], clock.calendar(P(root))))


# ---------------------------------------------------------------- the breakthrough

def _carried(root) -> dict:
    """{lower name: (name, qty, 'item'|'res')}: CHARACTER items + STATE resources."""
    root = P(root)
    out = {}
    if (root / "CHARACTER.md").is_file():
        sh = charsheet.parse(root)
        for it in sh["items"]:
            out.setdefault(it["item"].lower(), (it["item"], int(it.get("qty") or 1), "item"))
        for rs in sh["resources"]:
            q = _n(str(rs.get("amount", "")).split("/")[0].strip())
            out.setdefault(str(rs["name"]).lower(), (rs["name"], q, "res"))
    return out


def _plan(root, plan: dict, r: int) -> dict:
    """The plan's spend + bonuses, validated against what the hero carries. -> {spend [(name, qty, kind)], ib, tb} or
    {error}."""
    have, need = _carried(root), {}
    units = 0
    for x in plan.get("resources") or [] if isinstance(plan.get("resources"), list) else []:
        if not isinstance(x, (str, dict)):
            continue
        nm, q = (x, 1) if isinstance(x, str) else (str(x.get("name") or ""), x.get("qty", 1))
        q = q if isinstance(q, int) and not isinstance(q, bool) and q > 0 else 1
        if nm.strip():
            need[nm.strip().lower()] = need.get(nm.strip().lower(), 0) + q
            units += q
    ib = tb = 0
    kinds = set()
    items = 0
    for h in plan.get("help") or [] if isinstance(plan.get("help"), list) else []:
        k = str(h.get("kind") or "").strip().lower() if isinstance(h, dict) else ""
        nm = str(h.get("name") or "").strip() if isinstance(h, dict) else h.strip() if isinstance(h, str) else ""
        if k not in D["help"] or not nm:
            return {"error": _fill(T["bad_help"], name=nm or k or "?")}
        if D["help"][k] == "insight":
            if k not in kinds:
                kinds.add(k)
                ib += 1
        elif items < D["help_item_max"]:
            items += 1
            tb += 1
            need[nm.lower()] = need.get(nm.lower(), 0) + 1
    spend = []
    for nm, q in need.items():
        got = have.get(nm)
        if not got or got[1] < q:
            return {"error": _fill(T["bad_res"], name=got[0] if got else nm, qty=q)}
        spend.append((got[0], q, got[2]))
    if units and units >= (r + 1) * D["supply_units"]:
        ib += 1
    return {"spend": spend, "ib": ib, "tb": tb}


def _tracks(root, profile: dict) -> dict:
    """{pool role: (name, value, max)} of the hero's STATE tracks (first per role)."""
    from ..ui.hud import parse_tracks
    root = P(root)
    out = {}
    for t in parse_tracks(state_map(root).get("tracks", ""), power._campaign(root).get("tracks", "")):
        role = power.pool_role(t.name, profile)
        if role and role not in out and t.value is not None:
            out[role] = (t.name, int(t.value), int(t.max) if t.max else int(t.value))
    return out


def _hurt(tr: dict, pct: int) -> tuple[list, str, int]:
    """A vital loss of pct of max (rounded up), never below 1 left. -> (ops, track, loss)."""
    v = tr.get("vital")
    if not v:
        return [], "health", 0
    loss = max(0, min(v[1] - 1, (v[2] * pct + 99) // 100))
    return ([{"op": "stat", "key": v[0], "delta": -loss, "why": "tribulation (ascend, code)"}] if loss else []), v[0], loss


def outcome(ins: str, trib: str | None) -> str:
    """no_insight | success | wounded | setback (pure; vectors)."""
    if ins == "failure":
        return "no_insight"
    return {"exceptional success": "success", "full success": "success", "partial success": "wounded"}.get(trib or "",
                                                                                                         "setback")


def breakthrough(root, plan, cursor: int | None = None, seed: int | None = None, level: str | None = None) -> dict:
    """The AI's {op: breakthrough, duration, resources?, help?, confirm?} (the player chose a seclusion)."""
    root = P(root)
    plan = plan if isinstance(plan, dict) else {}
    lv = difficulty.read(root) if level is None else level
    st = status(root, lv)
    if not st["ready"]:
        return {"error": _why(st, root)}
    cal = clock.calendar(root)
    dur = str(plan.get("duration") or "").strip()
    want = clock.parse_duration(dur, cal) if dur else None
    if want is None:
        return {"error": T["no_duration"]}
    r = st["realm"]
    if want < st["days"] * 1440:
        return {"error": _fill(T["short"], realm=r, days=st["days"])}
    pl = _plan(root, plan, r)
    if "error" in pl:
        return pl
    ib = pl["ib"] + (1 if want >= st["days"] * D["long_x"] * 1440 else 0)
    tb, tg, sig = pl["tb"] + _ktilt(root), st["targets"], st["sig"]
    if plan.get("confirm") is not True:
        return {"note": _fill(T["preview"], skill=sig["name"], next=st["next"], it=tg["insight"], ib=_sg(st["icap"] + ib),
                              tt=tg["tribulation"], tb=_sg(st["tcap"] + tb), power=st["power"], cd=cooldown_days(r))}
    o1 = once(root)
    if o1:
        return {"error": o1}
    t0 = clock.now(root)
    res = clock.pass_time(root, dur, "timeskip")
    if "error" in res:
        return {"error": res["error"]}
    t1 = t0 + res["minutes"]
    fz = D["fasting"]   # the fasting cultivator: slowed needs past realm 0 or on consumed supplies; no starving secluded
    fast = r >= fz["min_realm"] or (bool(pl["spend"]) and not res["stopped"])
    needs.tick(root, t0, t1, fz["pct"] if fast else 100)
    ops = list(needs.effects(root, lv, t0, t1)["ops"]) if fz["starve_harm"] else []
    head = _fill(T["seclusion"], spent=clock.span_text(res["minutes"], cal), clock=res["note"]) + (
        _fill(T["fasting"], pct=fz["pct"]) if fast else "")
    seed, cursor = seed_cursor(root, seed, cursor)
    if res["stopped"]:
        why = "; ".join(w for *_x, w in res["due"]) or "a timed event"
        return {"ops": ops, "note": head + " " + _fill(T["interrupted"], spent=clock.span_text(res["minutes"], cal), why=why),
                "rolls": [], "cursor": cursor, "fx": []}
    for nm, q, kind in pl["spend"]:
        ops.append({"op": "item", "name": nm, "qty": -q, "why": "breakthrough (ascend, code)"} if kind == "item" else
                   {"op": "stat", "key": nm, "delta": -q, "why": "breakthrough (ascend, code)"})
    rolls, c = [], cursor
    oi = roll("insight", st["icap"], ib, tg["insight"], seed, c)
    rolls.append((c, oi, c + 2))
    c += 2
    ot = None
    if oi["degree"] != "failure":
        ot = roll("tribulation", st["tcap"], tb - (1 if oi["degree"] == "partial success" else 0), tg["tribulation"], seed, c)
        rolls.append((c, ot, c + 2))
        c += 2
    out = outcome(oi["degree"], ot["degree"] if ot else None)
    pf = power.profile_of(root)
    tr = _tracks(root, pf)
    hero, to, retry, deed = practice.hero_id(root), r, 0, None
    ins_t, trib_t = roll_text("insight", oi), roll_text("tribulation", ot) if ot else "-"
    if out == "no_insight":
        retry = t1 + D["insight_cooldown_days"] * 1440
        note = _fill(T["no_insight"], roll=ins_t, date=clock.render(retry, cal))
    elif out == "setback":
        retry = t1 + cooldown_days(r) * 1440
        hops, vital, loss = _hurt(tr, D["setback_vital_pct"])
        ops += hops
        if tr.get("power"):
            ops.append({"op": "stat", "key": tr["power"][0], "set": 0, "why": "tribulation (ascend, code)"})
        note = _fill(T["setback"], ins=ins_t, trib=trib_t, vital=vital, loss=loss, power=st["power"],
                     date=clock.render(retry, cal), fx=D["fx"]["tribulation"])
    else:
        to = r + 1
        tier = "legendary" if r == 0 else "epic"
        deed = rewards.deed(root, {"what": _fill(T["deed"], name=realm_name(pf, to)), **D["deed"][tier]})
        ops.append({"op": "section", "file": "CHARACTER.md", "heading": T["realm_head"],
                    "text": _fill(T["realm_section"], realm=to, name=realm_name(pf, to)), "why": "breakthrough (ascend, code)"})
        if out == "success":
            note = _fill(T["success"], name=realm_name(pf, to), realm=to, ins=ins_t, trib=trib_t, tier=tier,
                         fx=D["fx"]["success"])
        else:
            hops, vital, loss = _hurt(tr, D["partial_vital_pct"])
            ops += hops
            note = _fill(T["wounded"], name=realm_name(pf, to), realm=to, trib=trib_t, vital=vital, loss=loss,
                         tier=tier, fx=D["fx"]["tribulation"])
    if to > r:   # POOL GROWTH: each realm widens the power / vital bars (never shrinks)
        a, G, gl = attrs(root, pf), D["pool_growth"], []
        for role, ar in G["pools"]:
            t = tr.get(role)
            if t:
                g = growth(t[2], a.get(ar, 0))
                ops.append({"op": "stat", "key": t[0], "delta": g, "grow": g, "why": "realm growth (ascend, code)"})
                gl.append(_fill(T["grow_item"], name=t[0], a=t[2], b=t[2] + g))
        if gl:
            note += _fill(T["grow"], list=", ".join(gl))
    ops.append({"op": "row", "file": D["file"], "create": D["head"], "why": "breakthrough (ascend, code)",
                "values": {"hero": hero, "realm": str(r), "to": str(to), "result": out, "insight": ins_t,
                           "tribulation": trib_t, "sessions": str(sig["sessions"]), "retry_after": str(retry) if retry else ""}})
    fxs = [{"event": "level_up", "archetype": "Breakthrough", "rank": realm_name(pf, to)}] if to > r else []
    out_r = {"ops": ops, "note": head + "\n" + note, "rolls": rolls, "cursor": c, "fx": fxs, "result": out, "realm": to}
    if deed and "deed" in deed:
        out_r["deed"] = deed
    return out_r


# ---------------------------------------------------------------- guard, CODE FACTS, the engine hook

def guard(changes: list) -> list[list]:
    """AI requests that would write the realm mirror (CHARACTER.md `## Realm`) -> [[request json, why]]."""
    out = []
    for c in changes or []:
        if isinstance(c, dict) and str(c.get("file") or "").replace("\\", "/").strip().lstrip("/").lower() == "character.md" \
                and str(c.get("heading") or "").strip().lower() == T["realm_head"].lower():
            out.append([json.dumps(c, ensure_ascii=False, sort_keys=True),
                        "the realm is kept by code: a breakthrough op moves it"])
    return out


def facts_lines(root) -> str:
    """clock.FACTS provider: realm, and the breakthrough gate / risk / cooldown (nothing for a hero far from Master)."""
    root = P(root)
    if not (root / "CHARACTER.md").is_file():
        return ""
    st = status(root)
    sig, out = st["sig"], []
    if st["realm"]:
        out.append(_fill(T["peak_line"] if st["why"] == "peak" else T["realm_line"], name=st["name"], realm=st["realm"],
                         top=st["top"]))
    if st["why"] == "no_ladder" and sig and sig["rank"] >= D["gate_rank"]:
        out.append(_fill(T["mastery_line"], skill=sig["name"]))
    elif st["ready"]:
        tg = st["targets"]
        out.append(_fill(T["ready"], skill=sig["name"], realm=st["realm"], name=st["name"], next=st["next"],
                         days=st["days"], it=tg["insight"], icap=_sg(st["icap"]), tt=tg["tribulation"],
                         tcap=_sg(st["tcap"] + _ktilt(root)), long=st["days"] * D["long_x"], units=(st["realm"] + 1) * D["supply_units"],
                         power=st["power"], cd=cooldown_days(st["realm"])))
    elif st["why"] == "cooldown":
        out.append(_fill(T["cooldown_line"], date=clock.render(st["retry_after"], clock.calendar(root))))
    elif st["why"] == "more" or (st["why"] == "not_master" and sig and sig["rank"] >= D["gate_rank"] - 1):
        out.append(_fill(T["gate_line"], skill=sig["name"], rank=practice.rank_name(sig["rank"]), next=st["next"],
                         more=_fill(T["gate_more"], n=st["more"]) if st["more"] else ""))
    return "\n".join(out)


def _kind_keys(ops) -> list[str]:
    return [str(o["values"]["atoms"]) for o in ops or [] if isinstance(o, dict) and isinstance(o.get("values"), dict)
            and o["values"].get("atoms")]


def reached(root, r: dict) -> list[str]:
    """skill_effect / skill_upgrade landed on a kind_key the evolution map predicted (before this commit's ops apply)
    -> the CODE FACTS note asking the AI to name it."""
    keys = _kind_keys(r.get("ops"))
    if not keys:
        return []
    from . import evomap
    for o in evomap.map(P(root))["owned"]:
        for n in o["next"]:
            if n["kind_key"] in keys:   # skill-smith.md: the hidden pre-name now (or a code name + a rename queued)
                from . import smith
                turn = _n("".join(ch for ch in str(state_map(P(root)).get("last_turn") or "") if ch.isdigit())) + 1
                nm = smith.reveal(P(root), n["kind_key"], o["skill"], n["edge"], turn)
                v = dict(skill=o["name"], line=n["kind_line"], edge=n["edge"], fx=D["fx"]["node"], name=nm.get("name", ""))
                if nm.get("source") == "smith" and nm.get("name"):
                    return [_fill(T["node_named"], about=f" ({nm['about']})" if nm.get("about") else "", **v)]
                return [_fill(T["node"], code=_fill(T["node_code"], name=v["name"]) if v["name"] else "", **v)]
    return []


def after(root, op: str, c: dict, r: dict) -> tuple[list, list]:
    """engine._fx hook for an ACCEPTED request: a breakthrough / trial deed + title -> rewards.note; fx events; notes
    for the next CODE FACTS (the reached-node moment). -> (fx events, notes)."""
    fx, notes = list(r.get("fx") or []), []
    if op in ("breakthrough", "trial_start", "trial_stage", "foe"):
        if r.get("deed"):
            rewards.note(root, "deed", c, r["deed"])
        if r.get("title"):
            rewards.note(root, "title", c, r)
            fx.append({"event": "title_earned", "title": r["title"]})
    elif op in ("skill_effect", "skill_upgrade"):
        notes = reached(root, r)
        if notes:
            fx.append({"event": "level_up", "archetype": "New form", "rank": str(c.get("skill") or "")})
    return fx, notes


# ---------------------------------------------------------------- vectors + self-check

def call(root, fn: str, a: dict):
    if fn == "targets":
        return targets(a["realm"], a["level"])
    if fn == "growth":
        return growth(a["max"], a["rating"])
    if fn == "outcome":
        return outcome(a["ins"], a.get("trib"))
    if fn == "status":
        s = status(root)
        return {k: s[k] for k in ("ladder", "realm", "name", "next", "ready", "why", "more", "targets", "icap", "tcap",
                                  "days")}
    if fn == "facts":
        return facts_lines(root)
    if fn == "breakthrough":
        _DONE.clear()
        r = breakthrough(root, a["plan"], a.get("cursor", 0), a.get("seed", 1), a.get("level"))
        if "rolls" in r:
            r["rolls"] = [[b, o, e] for b, o, e in r["rolls"]]
        return r
    if fn == "seclusion":   # breakthrough, its ops committed: the needs (fasting) + the bars (realm growth) after
        _DONE.clear()
        r = breakthrough(root, a["plan"], a.get("cursor", 0), a.get("seed", 1), a.get("level"))
        if r.get("ops"):
            assert not records.apply(P(root), r["ops"], {})["rejected"]
        return {"result": r.get("result") or r.get("error", ""), "needs": needs.values(root),
                "tracks": state_map(P(root)).get("tracks", "")}
    if fn == "guard":
        return guard(a["changes"])
    if fn == "reached":
        return reached(root, a["r"])
    raise ValueError(fn)


def growth(old_max: int, rating) -> int:
    """Realm pool growth: pct % of the old max (half up) + the role rating, capped so the new max is at most cap_x
    times the old one."""
    G = D["pool_growth"]
    return min((int(old_max) * G["pct"] + 50) // 100 + max(0, int(rating or 0)), int(old_max) * (G["cap_x"] - 1))


def run_vectors(v: dict, regen: bool = False, fn=None) -> int:
    for case in v["cases"]:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            for f, t in v["fixtures"].get(case.get("fixture", ""), {}).items():
                (d / f).parent.mkdir(parents=True, exist_ok=True)
                (d / f).write_bytes(t.encode("utf-8"))
            got = json.loads(json.dumps((fn or call)(d, case["fn"], case.get("args", {})), ensure_ascii=False))
        if regen:
            case["want"] = got
        assert got == case["want"], (case["name"], json.dumps(got, ensure_ascii=False)[:3000])
    return len(v["cases"])


def demo(regen: bool = False) -> None:
    assert outcome("failure", None) == "no_insight" and outcome("partial success", "full success") == "success"
    assert outcome("full success", "partial success") == "wounded" and outcome("full success", "failure") == "setback"
    assert targets(0, "fair") == {"insight": 10, "tribulation": 11} and targets(3, "fair")["insight"] == 13
    assert targets(2, "brutal")["tribulation"] > targets(2, "gentle")["tribulation"]
    assert _hurt({"vital": ("health", 3, 10)}, 50)[2] == 2, "never below 1 left"
    assert _hurt({"vital": ("health", 10, 10)}, 25)[2] == 3, "rounded up"
    g = guard([{"op": "section", "file": "CHARACTER.md", "heading": "## Realm", "text": "realm: 9"},
               {"op": "section", "file": "CHARACTER.md", "heading": "## Notes", "text": "x"}])
    assert len(g) == 1
    v = json.loads(VECTORS.read_text(encoding="utf-8"))
    n = run_vectors(v, regen)
    if regen:
        VECTORS.write_text(json.dumps(v, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"ascend: {n} vector cases ok")


if __name__ == "__main__":
    from rpgtui.power import ascend as _a   # one module instance (store.VPath identity)
    _a.demo("--regen" in sys.argv)
