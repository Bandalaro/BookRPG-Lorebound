"""mutations.py — BODY / MUTATIONS (docs/features/body-mutations.md; power-system.md step 6). Twin: rust/src/power/mutations.rs;
both read data/mutations.json and are pinned by data/mutations_vectors.json.

The AI picks a catalogue part, a source and a tier and proposes the price ({op: mutate, part, name, source, tier, gift,
drawback, visibility, look, skill?, species?}); code gates the source (edge = a mutate path on the evolution map + a
major deed, deviation = a tribulation setback this turn or the last, evolution = a deed of the tier, exposure / pact =
free but priced harder), caps active rows at 1 + realm, refuses a drawback below the tier floor, clamps the gift, sets
the cure tier and raises the instability meter (0..120). Crossing 100 rolls one seeded crisis (2d6 on the dice
stream): mostly bad (a minor defect or a loss of control), sometimes good (a drawback eased or a hidden gift), then the
meter drops to 70 (+ the overflow). At 120 every check carries -1 until stabilised. Drawbacks always bite (loot.
check_bonus, outside the +3 cap); visible parts are appearance signals; the look words grow the LPC sprite.

  add(root, p, cursor, seed)      the mutate op -> {ops, note, rolls?, cursor?} | {error}
  cure(root, p) / stabilise(root, p)   cure_mutation / stabilise -> {ops, note} | {error}
  run(root, op, c, cursor)        the engine dispatch
  state(root)                     {rows, n, cap, realm, inst, band, lost_until, species}
  look_words(root)                {species, words}   (lpc_look.hero_row appends them; LOOK.md rows still win)
  visible(root, texts)            names of the parts other people can see (appearance.profile signals)
  check_rows(root, sids)          {up {name: n}, down {name: n}}   (loot.check_bonus: up inside the cap, down outside)
  grants(root)                    [{skill, rank, from}]            (skillfx ownership)
  facts_lines(root) / view_lines(root)
Check: python -m rpgtui.power.mutations   (--regen rewrites the vectors' expected values)
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from . import ascend, rewards
from ..core import clock, pipeline, records
from ..items import loot
from ..core.engine_native import state_map
from ..core.store import P

DATA = Path(__file__).parent.parent / "data"
D = json.loads((DATA / "mutations.json").read_text(encoding="utf-8"))
T = D["text"]
PARTS = {x["id"]: x for x in D["parts"]}
TIERS, VIS = D["tiers"], D["vis"]
VECTORS = DATA / "mutations_vectors.json"
WHY = "mutation (code)"
_DONE: list[str] = []   # "<root>|<turn>" that already ran a mutate op (one per turn; ops land at commit)


def _fill(s: str, **v) -> str:
    for k, x in v.items():
        s = s.replace("{" + k + "}", str(x))
    return s


def _tn(s) -> int:
    d = "".join(ch for ch in str(s or "") if ch.isdigit())[:12]
    return int(d) if d else 0


def _ti(t: str) -> int:
    return TIERS.index(t) if t in TIERS else -1


def _clean(v, n: int) -> str:
    return records._clean(v)[:n].strip() if isinstance(v, str) else ""


# ---------------------------------------------------------------- pure (the vectors)

def gain(tier: str, source: str) -> int:
    """Instability a new mutation adds: gain[tier] x source_pct / 100 (floored)."""
    return D["gain"][max(0, _ti(tier))] * D["source_pct"].get(source, 100) // 100


def cure_tier(tier: str, source: str) -> str:
    """minor | deep | permanent: pact / evolution are permanent; edge or an epic+ tier is deep; else minor."""
    C = D["cure"]
    if source in C["permanent_sources"]:
        return "permanent"
    return "deep" if source in C["deep_sources"] or _ti(tier) >= _ti(C["deep_from"]) else "minor"


def floor_for(tier: str, source: str) -> int:
    return D["drawback_floor"][max(0, _ti(tier))] + D["floor_plus"].get(source, 0)


def mods(v, sign: int) -> tuple[list, str]:
    """A gift / drawback proposal ('stealth-1, persuasion-1; price words' or {stats: {k: n}, text}) -> ([[skill id,
    n signed by `sign`]] in the given order (a {stats} object key-sorted, as rust serde_json reads it), first
    max_mods, a repeated id keeps the first; price text)."""
    if isinstance(v, dict):
        raw, text = [[str(k), loot._int(x) or 0] for k, x in sorted((v.get("stats") or {}).items())] \
            if isinstance(v.get("stats"), dict) else [], v.get("text")
    elif isinstance(v, str):
        raw, _t, text = loot.parse_mods(v)
    else:
        raw, text = [], ""
    out, seen = [], set()
    for k, n in raw:
        sid = loot._sid(k)
        if sid and n and sid not in seen:
            seen.add(sid)
            out.append([sid, abs(n) * sign])
    return out[:D["max_mods"]], _clean(text, 80)


def weight(ms: list, text: str) -> int:
    """A drawback's weight: each -n counts n, price words count 1."""
    return sum(abs(n) for _, n in ms) + (1 if text else 0)


def say(cell: str) -> str:
    """'+1 intimidation, -1 stealth: price words' ('-' = nothing)."""
    ms, _t, text = loot.parse_mods(cell)
    s = ", ".join(f"{n:+d} {k}" for k, n in ms)
    return (s + (": " if s and text else "") + text) or "-"


def current(stored: int, last: int, now: int) -> int:
    """The meter now: below decay_below it falls 1 per decay_every turns since it last changed (never below 0)."""
    if stored < D["decay_below"]:
        return max(0, stored - max(0, now - last) // D["decay_every"])
    return stored


def band(n: int) -> str:
    return [w for at, w in D["bands"] if n >= at][-1]


def crisis_kind(total: int) -> str:
    """good | defect | control from the crisis 2d6 total."""
    return "good" if total >= D["crisis_good_at"] else "control" if total <= D["crisis_control_at_most"] else "defect"


def after(raw: int, crossed: bool) -> int:
    """The meter after a gain to `raw`: a crossing drops it to crisis_after + the overflow; capped at max."""
    return min(D["max"], D["crisis_after"] + raw - D["crisis_at"] if crossed else raw)


def ease(cell: str) -> str:
    """A crisis' good twist: the largest -n of a drawback cell 1 smaller (a 0 drops; weight stays >= 1)."""
    ms, _t, text = loot.parse_mods(cell)
    if not ms:
        return cell
    i = max(range(len(ms)), key=lambda j: (abs(ms[j][1]), -j))
    ms[i][1] += 1
    return loot.mods_cell([m for m in ms if m[1]], "", text)


# ---------------------------------------------------------------- the save

def _read(root) -> str:
    return ascend._read(root, D["file"])


def rows(root) -> list[dict]:
    return ascend.table_rows(_read(root), {"id", "part", "status"})


def active(root) -> list[dict]:
    return [r for r in rows(root) if r["status"] == "active"]


def _fields(root) -> dict:
    return {r["field"]: r["value"] for r in ascend.table_rows(_read(root), {"field", "value"})}


def _now_turn(root) -> int:
    return _tn(state_map(P(root)).get("last_turn")) if (P(root) / "STATE.md").is_file() else 0


def instability(root) -> int:
    f = _fields(root)
    return current(_tn(f.get("instability")), _tn(f.get("last_change_turn")), _now_turn(root))


def _species(root) -> dict | None:
    sp = ascend.table_rows(_read(root), {"from", "to"})
    return sp[-1] if sp else None


def state(root) -> dict:
    act, r = active(root), ascend.realm(root)
    inst = instability(root)
    return {"rows": act, "n": len(act), "cap": 1 + r, "realm": r, "inst": inst, "band": band(inst),
            "lost_until": _tn(_fields(root).get("lost_control_until")), "species": _species(root)}


def _once(root) -> str:
    k = f"{P(root)}|{_now_turn(root)}"
    if k in _DONE:
        return T["once"]
    _DONE.append(k)
    del _DONE[:-16]
    return ""


def _row_op(vals: dict, match: dict | None = None) -> dict:
    op = {"op": "row", "file": D["file"], "values": vals, "why": WHY, "create": D["head"]}
    if match:
        op["match"] = match
    return op


def _inst_ops(**vals) -> list[dict]:
    return [_row_op({"value": str(v)}, {"field": k}) for k, v in vals.items()]


def _new_row(rid, part, name, tier, source, gift, drawback, vis, cure, look, skill) -> dict:
    return _row_op({"id": rid, "part": part, "name": name, "tier": tier, "source": source, "gift": gift,
                    "drawback": drawback, "visibility": vis, "cure": cure, "look": look, "skill": skill,
                    "status": "active"})


def _edge_open(root) -> bool:
    from . import evomap   # lazy: evomap -> ... -> loot
    return any(n["edge"] == "mutate" for o in evomap.map(P(root))["owned"] for n in o["next"])


def _free_part(src: str, taken: set) -> str:
    return next((x for x in D["defects"][src] if x not in taken), "")


def _crisis(root, source: str, turn: int, act: list, taken: set, cap: int, seed, cursor) -> dict:
    """The seeded crisis roll -> {ops, what, rolls, cursor}; act = the active rows before this op, taken = their parts
    + the new one, the new row counts toward the cap."""
    seed, cursor = ascend.seed_cursor(root, seed, cursor)
    o = pipeline.roll_checks({"checks": [{"actor": "hero", "action": "crisis", "stakes": "mutation", "capability": 0,
                                          "situational": 0, "target": D["crisis_good_at"], "opposed_by": "",
                                          "opp_capability": 0, "opp_situational": 0}]}, seed, cursor)[0]
    kind, ops, room = crisis_kind(o["total"]), [], len(act) + 1 < cap
    fp = _free_part(source, taken)
    if kind == "good":
        r = next((r for r in reversed(act) if weight(*loot.parse_mods(r["drawback"])[::2]) >= 2), None)
        if r:
            new = ease(r["drawback"])
            ops.append(_row_op({"drawback": new}, {"id": r["id"]}))
            what = _fill(T["crisis_good_drawback"], name=r["name"], old=say(r["drawback"]), new=say(new))
        elif room and fp:
            g = loot.mods_cell(mods(D["crisis_gift"][source], 1)[0])
            ops.append(_new_row(f"{fp}-{turn}", fp, _fill(T["gift_name"], part=PARTS[fp]["name"]), TIERS[0], source,
                                g, "-", VIS[0], "minor", "-", "-"))
            what = _fill(T["crisis_good_gift"], gift=say(g), part=fp)
        else:
            what = T["crisis_good_none"]
    else:
        if kind == "defect" and room and fp:
            p = PARTS[fp]
            (gm, gt), (dm, dt) = mods(p["defect"]["gift"], 1), mods(p["defect"]["drawback"], -1)
            g, dr = loot.mods_cell(gm, "", gt), loot.mods_cell(dm, "", dt)
            ops.append(_new_row(f"{fp}-{turn}", fp, p["name"], TIERS[0], source, g, dr, p["vis"], "minor",
                                p["look"] or "-", "-"))
            what = _fill(T["crisis_defect"], name=p["name"], gift=say(g), drawback=say(dr))
        else:
            cal = clock.calendar(root)
            until = clock.now(root) + D["control_days"] * clock.day_minutes(cal)
            ops += _inst_ops(lost_control_until=until)
            what = _fill(T["crisis_control"], days=D["control_days"], date=clock.render(until, cal))
    return {"ops": ops, "what": what, "total": o["total"], "rolls": [(cursor, o, cursor + 2)], "cursor": cursor + 2}


def add(root, p, cursor=None, seed=None) -> dict:
    """The AI's {op: mutate, ...} -> {ops, note, rolls?, cursor?} | {error}."""
    root = P(root)
    p = p if isinstance(p, dict) else {}
    pid, source, tier = (str(p.get(k) or "").strip().lower() for k in ("part", "source", "tier"))
    if not pid or source not in D["sources"] or tier not in TIERS:
        return {"error": T["bad"]}
    part = PARTS.get(pid)
    if not part:
        return {"error": _fill(T["bad_part"], part=pid, parts=", ".join(PARTS))}
    pi = _ti(tier)
    if pi < _ti(part["min_tier"]):
        return {"error": _fill(T["low_tier"], part=pid, power=part["power"], min=part["min_tier"])}
    st = state(root)
    if any(r["part"] == pid for r in st["rows"]):
        return {"error": _fill(T["has_part"], part=pid)}
    if st["n"] >= st["cap"]:
        return {"error": _fill(T["cap"], n=st["n"], cap=st["cap"], realm=st["realm"])}
    mx = D["max_tier"].get(source)
    if mx and pi > _ti(mx):
        return {"error": _fill(T["max_tier"], source=source, max=mx)}
    need = D["need_deed"].get(source)
    if need:
        cur = rewards.current_tier(root)
        if _ti(cur) < max(_ti(need), pi):
            return {"error": _fill(T["no_deed"], source=source, need=TIERS[max(_ti(need), pi)], tier=cur or "none")}
    if source == "edge" and not _edge_open(root):
        return {"error": T["no_edge"]}
    if source == "deviation" and not ascend.deviation_open(root):
        return {"error": T["no_deviation"]}
    sp = str(p.get("species") or "").strip().lower()
    if sp and source != "evolution":
        return {"error": T["species_src"]}
    if sp and sp not in D["species"]:
        return {"error": _fill(T["bad_species"], species=sp, list=", ".join(D["species"]))}
    gm, gt = mods(p.get("gift"), 1)
    if not gm:
        return {"error": T["no_gift"]}
    gmax = D["gift_max"][pi]
    gc = [[k, min(n, gmax)] for k, n in gm]
    dm, dt = mods(p.get("drawback"), -1)
    w, fl = weight(dm, dt), floor_for(tier, source)
    if w < fl:
        return {"error": _fill(T["floor"], tier=tier, source=source, floor=fl, w=w)}
    o1 = _once(root)
    if o1:
        return {"error": o1}
    turn = _now_turn(root) + 1
    asked = str(p.get("visibility") or "").strip().lower()
    vis = VIS[max(VIS.index(asked) if asked in VIS else 0, VIS.index(part["vis"]))]
    cure = cure_tier(tier, source)
    flav = _clean(p.get("look"), 80)
    look = "; ".join(x for x in (part["look"], flav) if x) or "-"
    name = _clean(p.get("name"), 40) or part["name"]
    skill = _clean(p.get("skill"), 60) or "-"
    gift, drawback = loot.mods_cell(gc, "", gt), loot.mods_cell(dm, "", dt) or "-"
    ops = [_new_row(f"{pid}-{turn}", pid, name, tier, source, gift, drawback, vis, cure, look, skill)]
    a = st["inst"]
    raw = a + gain(tier, source)
    crossed = a < D["crisis_at"] <= raw
    extra, out = "", {}
    if crossed:
        c = _crisis(root, source, turn, st["rows"], {r["part"] for r in st["rows"]} | {pid}, st["cap"], seed, cursor)
        ops += c["ops"]
        out = {"rolls": c["rolls"], "cursor": c["cursor"]}
        extra = _fill(T["crisis"], total=c["total"], what=c["what"], after=after(raw, True))
    b = after(raw, crossed)
    ops += _inst_ops(instability=b, last_change_turn=turn)
    note = _fill(T["note"], name=name, part=pid, tier=tier, source=source, gift=say(gift), drawback=say(drawback),
                 vis=vis, cure=cure, a=a, b=b, band=band(b))
    if gc != gm:
        note += _fill(T["clamped"], asked=say(loot.mods_cell(gm)), got=say(loot.mods_cell(gc)), tier=tier, max=gmax)
    if skill != "-":
        note += _fill(T["grants"], skill=skill, rank=D["skill_rank"][pi])
    if sp:
        frm = str(state_map(root, "CHARACTER.md").get("ancestry") or "human").strip() \
            if (root / "CHARACTER.md").is_file() else "human"
        ops.append({"op": "row", "file": D["file"], "create": D["species_head"], "why": WHY,
                    "values": {"from": frm, "to": sp}})
        ops.append({"op": "field", "file": "CHARACTER.md", "key": "ancestry", "value": sp, "why": WHY})
        lk = _look_line(root)
        if lk is not None:   # the old species word -> the new one, else the new one leads the look line
            pat = re.compile(rf"\b{re.escape(frm)}\b", re.I)
            new = pat.sub(sp, lk, count=1) if pat.search(lk) else f"{sp}, {lk}" if lk else sp
            ops.append({"op": "field", "file": "CHARACTER.md", "key": "look", "value": new, "why": WHY})
        note += _fill(T["species"], to=sp, **{"from": frm})
    return {"ops": ops, "note": note + extra, **out}


def _look_line(root) -> str | None:
    """CHARACTER.md's `look:` value (None = no look line)."""
    from ..core import tools
    t = ascend._read(root, "CHARACTER.md")
    return next((ln.split(":", 1)[1].strip() for ln in t.split("\n") if not ln.lstrip().startswith("|")
                 and tools._key(ln) == "look"), None)


def _find(root, key) -> dict | None:
    k = str(key or "").strip().lower()
    return next((r for r in active(root) if k and k in (r["id"].lower(), r["part"], r["name"].lower())), None)


def cure(root, p) -> dict:
    """{op: cure_mutation, id, by}: minor = healer / pill / quest / rite, deep = quest / rite, permanent = never.
    The meter falls by half the gain the mutation added."""
    p = p if isinstance(p, dict) else {}
    by = str(p.get("by") or "").strip().lower()
    if not p.get("id") or by not in D["cure"]["by"]["minor"]:
        return {"error": T["cure_bad"]}
    r = _find(root, p.get("id"))
    if not r:
        return {"error": _fill(T["cure_none"], id=_clean(str(p.get("id")), 40))}
    ways = D["cure"]["by"].get(r["cure"], [])
    if not ways:
        return {"error": _fill(T["cure_perm"], name=r["name"], source=r["source"])}
    if by not in ways:
        return {"error": _fill(T["cure_by"], cure=r["cure"], ways=" / ".join(ways), by=by)}
    a = instability(root)
    b = max(0, a - gain(r["tier"], r["source"]) // 2)
    sk = r.get("skill") if r.get("skill") not in ("", "-", None) else ""
    return {"ops": [_row_op({"status": "cured"}, {"id": r["id"]})] + _inst_ops(instability=b, last_change_turn=_now_turn(root) + 1),
            "note": _fill(T["cured"], name=r["name"], by=by, a=a, b=b) + (_fill(T["cured_skill"], skill=sk) if sk else "")}


def mitigate(root, p) -> dict:
    """{op: mitigate, id, by}: a technique / tool shrinks a mutation's drawback by 1 (ease), never below weight 1,
    never touches the gift; once per realm per mutation (Instability field `mitigated`: 'id@realm ...')."""
    p = p if isinstance(p, dict) else {}
    by = _clean(str(p.get("by") or ""), 40)
    if not p.get("id") or not by:
        return {"error": T["mit_bad"]}
    r = _find(root, p.get("id"))
    if not r:
        return {"error": _fill(T["mit_none"], id=_clean(str(p.get("id")), 40))}
    rl, f = ascend.realm(root), _fields(root)
    done = str(f.get("mitigated") or "").split()
    if f"{r['id']}@{rl}" in done:
        return {"error": _fill(T["mit_again"], name=r["name"], realm=rl)}
    if weight(*loot.parse_mods(r["drawback"])[::2]) <= 1:
        return {"error": _fill(T["mit_floor"], name=r["name"])}
    new, val = ease(r["drawback"]), " ".join(done + [f"{r['id']}@{rl}"])
    mark = _row_op({"value": val}, {"field": "mitigated"}) if "mitigated" in f else         _row_op({"field": "mitigated", "value": val})
    return {"ops": [_row_op({"drawback": new}, {"id": r["id"]}), mark],
            "note": _fill(T["mitigated"], name=r["name"], by=by, old=say(r["drawback"]), new=say(new))}


def stabilise(root, p) -> dict:
    """{op: stabilise, by: rest|rite|pill, amount?, item?}: rest / rite settle up to their cap a day, a carried pill
    by its grade (the pill is spent)."""
    root = P(root)
    p = p if isinstance(p, dict) else {}
    by = str(p.get("by") or "").strip().lower()
    if by not in ("rest", "rite", "pill"):
        return {"error": T["stab_bad"]}
    a = instability(root)
    if a <= 0:
        return {"error": T["stab_zero"]}
    ops, used = [], ["-", "0", "0"]
    day = str(clock.now(root) // clock.day_minutes(clock.calendar(root)))
    u = str(_fields(root).get("stab_used") or "").split(":")
    if len(u) == 3 and u[0] == day:
        used = u
    if by == "pill":
        it = ascend._carried(root).get(str(p.get("item") or "").strip().lower())
        if not it or it[2] != "item":
            return {"error": T["stab_pill"]}
        rar = (loot.loot_rows(root).get(it[0].lower()) or {}).get("rarity") or "common"
        amt = D["pill"].get(rar, D["pill"]["common"])
        ops.append({"op": "item", "name": it[0], "qty": -1, "why": WHY})
    else:
        cap = D["stabilise"][by]
        i = 1 if by == "rest" else 2
        left = cap - _tn(used[i])
        if left <= 0:
            return {"error": _fill(T["stab_cap"], by=by, cap=cap)}
        ask = p.get("amount")
        amt = min(left, ask) if isinstance(ask, int) and not isinstance(ask, bool) and ask > 0 else left
        used = [day] + [str(_tn(used[j]) + (amt if j == i else 0)) for j in (1, 2)]
    b = max(0, a - amt)
    vals = {"instability": b, "last_change_turn": _now_turn(root) + 1}
    if by != "pill":
        vals["stab_used"] = ":".join(used)
    return {"ops": ops + _inst_ops(**vals), "note": _fill(T["stabilised"], by=by, a=a, b=b, band=band(b))}


def run(root, op: str, c: dict, cursor=None) -> dict:
    """The engine's dispatch for mutate / cure_mutation / stabilise / mitigate (rolls as (before, outcome, after))."""
    c = c if isinstance(c, dict) else {}
    if op == "mutate":
        return add(root, c, cursor)
    if op == "mitigate":
        return mitigate(root, c)
    return cure(root, c) if op == "cure_mutation" else stabilise(root, c)


# ---------------------------------------------------------------- reads: look, appearance, checks, skills, facts

def look_words(root) -> dict:
    """{species ('' = none), words [the active rows' catalogue look words]}."""
    sp = _species(root)
    return {"species": sp["to"] if sp else "",
            "words": [w for r in active(root) for w in [r["look"].split(";")[0].strip()] if w and w != "-"]}


def visible(root, texts: list[str]) -> list[str]:
    """The names of the parts others see: obvious always, concealable unless the worn texts have a concealing word,
    hidden never; at instability >= signs_at a hidden part shows like a concealable one."""
    st = state(root)
    if not st["rows"]:
        return []
    toks = {w for t in texts for w in "".join(ch if ch.isalnum() else " " for ch in str(t).lower()).split()}
    hid = bool(toks & set(D["conceal_words"]))
    out = []
    for r in st["rows"]:
        v = VIS.index(r["visibility"]) if r["visibility"] in VIS else 0
        if st["inst"] >= D["signs_at"]:
            v = max(v, 1)
        if v == 2 or (v == 1 and not hid):
            out.append(r["name"])
    return out


def check_rows(root, sids) -> dict:
    """{up: {name: best +n on these skills}, down: {name: sum -n}}; at max instability every check -1."""
    up, down = {}, {}
    st = state(root)
    for r in st["rows"]:
        g = max([n for k, n in loot.parse_mods(r["gift"])[0] if k in sids and n > 0], default=0)
        if g:
            up[r["name"]] = g
        d = sum(-n for k, n in loot.parse_mods(r["drawback"])[0] if k in sids and n < 0)
        if d:
            down[r["name"]] = d
    if st["inst"] >= D["max"]:
        down[T["check"]] = down.get(T["check"], 0) + 1
    return {"up": up, "down": down}


def grants(root) -> list[dict]:
    return [{"skill": r["skill"], "rank": D["skill_rank"][max(0, _ti(r["tier"]))], "from": r["name"]}
            for r in active(root) if r.get("skill") not in ("", "-", None)]


def facts_lines(root) -> str:
    root = P(root)
    out = []
    if (root / D["file"]).is_file():
        st = state(root)
        lost = st["lost_until"] > clock.now(root)
        if st["rows"] or st["inst"] or lost:
            ls = "; ".join(_fill(T["fact_row"], name=r["name"], gift=say(r["gift"]), drawback=say(r["drawback"]))
                           for r in st["rows"])
            extra = (_fill(T["fact_control"], date=clock.render(st["lost_until"], clock.calendar(root))) if lost else "") + \
                (T["fact_max"] if st["inst"] >= D["max"] else "")
            out.append(_fill(T["fact"], n=st["n"], cap=st["cap"], list=f" ({ls})" if ls else "", inst=st["inst"],
                             band=st["band"], extra=extra))
    if (root / "CHARACTER.md").is_file() and ascend.deviation_open(root) \
            and not any(r["source"] == "deviation" and _tn(r.get("turn")) >= _now_turn(root) for r in rows(root)):
        out.append(T["fact_deviation"])
    return "\n".join(out)


def view_lines(root) -> list[str]:
    """The /standing tab block ([] = no mutations, meter 0)."""
    st = state(root)
    if not st["rows"] and not st["inst"] and not st["species"]:
        return []
    out = [_fill(T["view_head"], n=st["n"], cap=st["cap"], inst=st["inst"], band=st["band"])]
    out += [_fill(T["view_row"], name=r["name"], part=r["part"], tier=r["tier"], source=r["source"], vis=r["visibility"],
                  cure=r["cure"], gift=say(r["gift"]), drawback=say(r["drawback"])) for r in st["rows"]]
    if st["species"]:
        out.append(_fill(T["view_species"], to=st["species"]["to"], **{"from": st["species"]["from"]}))
    return out


# ---------------------------------------------------------------- vectors + self-check

PURE = {"gain": gain, "cure_tier": cure_tier, "floor_for": floor_for, "mods": mods, "weight": weight, "say": say,
        "current": current, "band": band, "crisis_kind": crisis_kind, "after": after, "ease": ease}


def call(root, fn: str, a: dict):
    if fn in PURE:
        return PURE[fn](*a["args"])
    if fn != "steps":
        raise ValueError(fn)
    _DONE.clear()
    out = []
    for s in a["steps"]:
        f, x = s["fn"], s.get("args", {})
        if f in ("mutate", "cure_mutation", "stabilise", "mitigate"):
            r = add(root, x, x.get("cursor", 0), 1) if f == "mutate" else run(root, f, x)
        elif f == "facts":
            r = facts_lines(root)
        elif f == "view":
            r = view_lines(root)
        elif f == "look":
            r = look_words(root)
        elif f == "visible":
            r = visible(root, x["texts"])
        elif f == "check":
            r = check_rows(root, set(x["sids"]))
        elif f == "bonus":
            r = loot.check_bonus(root, x["terms"])
        elif f == "grants":
            r = grants(root)
        elif f == "state":
            s_ = state(root)
            r = {k: s_[k] for k in ("n", "cap", "realm", "inst", "band", "lost_until")}
        else:
            raise ValueError(f)
        if isinstance(r, dict) and r.get("ops"):
            rep = records.apply(P(root), r["ops"], {})
            assert not rep["rejected"], (f, rep["rejected"])
        if isinstance(r, dict) and "rolls" in r:
            r = {**r, "rolls": [[b, o, e] for b, o, e in r["rolls"]]}
        out.append(r)
    out.append({f: (P(root) / f).read_text(encoding="utf-8") for f in (D["file"], "CHARACTER.md")
                if (P(root) / f).is_file()})
    return out


def _cured_skill_check(fx: dict) -> None:
    """A cured mutation's granted skill: its SKILLFX effect stays, shown NOT OWNED and refused by usable."""
    import tempfile
    from . import skillfx
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        for f, t in fx.items():
            (d / f).write_bytes(t.encode("utf-8"))
        _DONE.clear()
        r = add(d, {"part": "eyes", "source": "exposure", "tier": "minor", "gift": "perception+1",
                    "drawback": "persuasion-1; the eyes unsettle people", "skill": "Night Sight"}, 0, 1)
        records.apply(P(d), r["ops"], {})
        r = skillfx.define(d, "Night Sight", {"effect": "Sees in the dark."}, 1)
        records.apply(P(d), r["ops"], {})
        assert "NOT OWNED" not in " ".join(skillfx.facts_lines(d)) and skillfx.usable(d, "Night Sight")["ok"]
        r = cure(d, {"id": "eyes", "by": "healer"})
        assert "Night Sight goes with it" in r["note"], r["note"]
        records.apply(P(d), r["ops"], {})
        assert skillfx.T["facts_unowned"] in " ".join(skillfx.facts_lines(d))
        assert not skillfx.usable(d, "Night Sight")["ok"]
        _DONE.clear()


def demo(regen: bool = False) -> None:
    from ..art import lpc_words
    vocab = lpc_words._load()
    assert all(s in vocab["species"] for s in D["species"]), [s for s in D["species"] if s not in vocab["species"]]
    assert all(p["min_tier"] in TIERS and p["vis"] in VIS and set(D["parts"][0]) == set(p) for p in D["parts"])
    assert all(x in PARTS for v in D["defects"].values() for x in v) and set(D["defects"]) == set(D["sources"])
    assert len(D["gain"]) == len(D["drawback_floor"]) == len(D["gift_max"]) == len(D["skill_rank"]) == len(TIERS)
    assert gain("legendary", "exposure") == 67 and floor_for("major", "pact") == 3 and cure_tier("minor", "pact") == "permanent"
    assert current(40, 10, 35) == 38 and current(60, 0, 99) == 60 and after(137, True) == 107 and after(130, False) == 120
    assert ease("stealth-2, persuasion-1; x") == "stealth-1, persuasion-1; x" and ease("stealth-1, lore-1") == "lore-1"
    assert mods({"stats": {"stealth": 1, "athletics": 2}}, -1)[0] == [["athletics", -2], ["stealth", -1]], "key-sorted"
    v = json.loads(VECTORS.read_text(encoding="utf-8"))
    _cured_skill_check(v["fixtures"]["hero"])
    n = ascend.run_vectors(v, regen, call)
    if regen:
        VECTORS.write_text(json.dumps(v, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"mutations: {n} vector cases ok")


if __name__ == "__main__":
    from rpgtui.power import mutations as _m   # one module instance (store.VPath identity)
    _m.demo("--regen" in sys.argv)
