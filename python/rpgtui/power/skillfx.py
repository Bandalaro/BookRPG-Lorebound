"""skillfx.py — open skill effects, budgeted outcomes, precedent, numeric modifiers (docs/features/skillfx.md).
Twin: rust/src/power/skillfx.rs; both pinned by data/skillfx_vectors.json, tuned by data/skillfx.json.

No effect corpus. A skill's effect is FREE TEXT (any novelty); the AI may invent custom resources (name, value,
min/max, reset none / daily / scene / event:<word>) that code keeps as numbers, never meaning. At use time the AI
adjudicates the outcome as ordinary change requests (any Records op, or another system's op); `adjudicate` SCALES them
to the rank's POWER ENVELOPE (size, never kind: roll bonus, harm / heal, value, items, subjects, reach, minutes ...),
charges the use (fatigue + uses per day / scene / game) and stores the first ruling per situation as a PRECEDENT the
AI gets next time (case law). Flaws widen the envelope a step. `invoke` = any skill on any roll: a fixed bonus or a
re-roll for fatigue, capped per scene. MODIFIERS put numbers on any code formula: a hook is '<module>.<path>' of a
numeric leaf in that module's data JSON (registry generated into data/skillfx_hooks.json), `apply(hook, base, ctx)`
folds the active modifiers in inside a per-mod envelope + per-hook stack cap. Everything is stored in SKILLFX.md
(Skills / Resources / Precedents / Modifiers tables) through the Records ops these functions RETURN; nothing writes.

Check: python -m rpgtui.power.skillfx          (--regen rewrites the hook registry + the expected values in the vectors)
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
from pathlib import Path

from ..core import clock, pipeline, records
from . import ladder, practice, skillatoms
from ..world import needs
from ..ai import prompts
from ..core.engine_native import state_map
from ..core.store import P

DATA = Path(__file__).parent.parent / "data"
D = json.loads((DATA / "skillfx.json").read_text(encoding="utf-8"))
FILE, T, E, M = D["file"], D["text"], D["envelope"], D["modifiers"]
_HP = DATA / D["hooks"]["registry"]
HOOKS = json.loads(_HP.read_text(encoding="utf-8"))["hooks"] if _HP.is_file() else {}
TOP = len(E["harm"]) - 1


def _fill(s: str, v: dict) -> str:
    for k, x in v.items():
        s = s.replace("{" + k + "}", str(x))
    return s


def _clean(s, n: int = 120) -> str:
    return " ".join(re.sub(r"[\[\];|]", " ", str(s if s is not None else "")).split())[:n]


def _text(s, n: int) -> str:
    """Free text for one cell (effect, situation, when): one line, no bare pipe, punctuation kept."""
    return " ".join(str(s if s is not None else "").split()).replace("|", "/")[:n]


def _key(s) -> str:
    return "_".join(re.sub(r"[^a-z0-9]+", " ", str(s).lower()).split())


def _num(v) -> int:
    """An AI number -> int (truncated); junk -> 0."""
    try:
        return int(float(v))
    except (TypeError, ValueError, OverflowError):
        return 0


def _fnum(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _fmt(v) -> str:
    return records._fmt(float(v))


def _read(root, rel: str) -> str:
    p = root / rel
    return p.read_text(encoding="utf-8").replace("\r\n", "\n") if p.is_file() else ""


def _idx(rank: int, flaws: int) -> int:
    return max(0, min(TOP, rank + min(flaws, D["max_flaw_steps"])))


def envelope(rank: int, flaws: int = 0, floor: int = 0, step: int = 0) -> dict:
    """The size caps at rank + flaw steps, at least `floor` (an A0 reward floor kept on the skill's ## Kinds row)
    (+ reroll allowed, fatigue cost per use by rank). step = a combo reaction's +-1 for one use (fusion.py), clamped
    to the table (envelope max)."""
    i = max(0, min(TOP, max(_idx(rank, flaws), max(0, min(TOP, int(floor)))) + int(step)))
    out = {k: v[i] for k, v in E.items()}
    out.update(idx=i, reroll=i >= D["reroll_at"], cost=D["cost"][max(0, min(len(D["cost"]) - 1, rank))])
    return out


def _camp(root) -> dict:
    return state_map(P(root), "CAMPAIGN.md") if (P(root) / "CAMPAIGN.md").is_file() else {}


def _scale(root) -> dict:
    """GENRE SCALE: the tier is the campaign's POWER PROFILE tier (power.profile_of); a derived profile (no known lens)
    falls back to the genre-text keyword (skillatoms.scale_for: no ceiling word = x1, old saves unchanged).
    REALM STEP (ladder-breakthroughs-trials.md): the hero's realm (ascend.realm, 0 = no ASCEND.md) is the ladder step:
    factor x ladder_mult^realm on the world-size keys only."""
    from . import ascend, power   # lazy: power -> lpc_words; ascend imports power
    pr, rl = power.profile_of(P(root)), ascend.realm(P(root))
    if pr.get("derived") or pr.get("power") not in skillatoms.D["scale"]["tiers"]:
        c = _camp(root)
        return skillatoms.scale_for(f"{c.get('genre_lens', '')} {c.get('genre', '')}", rl)
    S, t = skillatoms.D["scale"], pr["power"]
    m = S["ladder_mult"] ** max(0, min(S["max_step"], rl))
    return {"tier": t, "factor": S["tiers"][t]["factor"] * m, "unit": S["tiers"][t]["unit"], "keys": S["keys"]}


def _pay(root, a: str, sid: str, rank: int) -> dict:
    """COST POOL (power.pool_for_atoms, with the skill's atoms): what one use costs and from which hero track.
    -> {word, pool, cost (fatigue points: cost[rank] + mod fatigue), bar (what a draining bar pays: pool_pct[rank] +
    mod fatigue, as % of its max, ceil, >= 1; 0 = fatigue), have, drained (a POWER bar that cannot pay), vital}.
    No atoms / no matching track -> 'fatigue' (today's cost, never drained)."""
    from . import power
    from ..ui.hud import parse_tracks
    root = P(root)
    st = state_map(root) if (root / "STATE.md").is_file() else {}
    ts = [t for t in parse_tracks(st.get("tracks", ""), _camp(root).get("tracks", "")) if t.value is not None]
    k = (_kind_row(root, a, sid) or {}).get("atoms", "")
    at = k.split("+") if k else []
    prof = power.profile_of(root)
    pf = power.pool_for_atoms(skillatoms.roles(at), prof, skillatoms.power(at), [t.name for t in ts], at)
    r = max(0, min(len(D["cost"]) - 1, int(rank)))
    extra = sum(1 for x in at if x.startswith("mod:")) * skillatoms.D["mod_fatigue"]
    cost, w = D["cost"][r] + extra, pf["word"]
    tr = next((t for t in ts if t.name == w), None)
    mx, have = int(tr.max or 0) if tr else 0, int(tr.value) if tr else 0
    bar = 0 if w == D["invoke"]["resource"] else (
        max(1, ((D["pool_pct"][r] + extra) * mx + 99) // 100) if mx else cost)
    vital = next((t.name for t in ts if power.pool_role(t.name, prof) == "vital"),
                 (prof.get("pools") or {}).get("vital") or "health")
    return {"word": w, "pool": pf["pool"], "cost": cost, "bar": bar, "have": have,
            "drained": bool(bar and cost and pf["pool"] == "power" and have < bar), "vital": vital}


def _pay_op(p: dict, nm: str) -> dict:
    """fatigue counts UP (today's op); any other pool drains by `bar`; a drained power bar overdrawn (the player
    chose it) pays DOUBLE from the vital track instead."""
    I = D["invoke"]
    if not p["bar"]:
        return {"op": "stat", "key": I["resource"], "delta": p["cost"], "new": True, "max": I["scale"], "why": f"skillfx {nm}"}
    if p["drained"]:
        return {"op": "stat", "key": p["vital"], "delta": -2 * p["bar"], "why": f"skillfx {nm} overdraw"}
    return {"op": "stat", "key": p["word"], "delta": -p["bar"], "why": f"skillfx {nm}"}


def _env(root, rank: int, flaws: int, floor: int = 0, step: int = 0) -> dict:
    """The envelope a USE runs at: envelope() with the genre scale on its world-size keys (reach, subjects, value,
    items); harm / heal / roll stay per person. A later power ladder passes its step to scale_for here."""
    return skillatoms.scaled(envelope(rank, flaws, floor, step), _scale(root))


# ---------------------------------------------------------------- reading SKILLFX.md

def _tables(root) -> dict:
    """{skills, res, prec, mods}: row dicts (cells by column) from SKILLFX.md."""
    text = _read(P(root), FILE)
    lines, out = text.split("\n"), {"skills": [], "res": [], "prec": [], "mods": [], "kinds": []}
    for t in records.tables(text):
        h = t["head"]
        kind = "kinds" if "atoms" in h else "mods" if "hook" in h else "prec" if "situation" in h else "res" if "res" in h else \
            "skills" if "effect" in h else ""
        if kind:
            out[kind] += [dict(zip(h, records._cells(lines[i]))) for i in t["rows"]]
    return out


def _flaws(cell: str) -> list[dict]:
    """'only outdoors [outdoors]; costs blood' -> [{text, needs}]."""
    out = []
    for part in cell.split(";"):
        part = part.strip()
        m = re.fullmatch(r"(.*?)\s*\[([a-z0-9_]+)\]", part)
        text, need = (m.group(1), m.group(2)) if m else (part, "")
        if text:
            out.append({"text": text, "needs": need})
    return out


def _flaws_cell(fl: list) -> str:
    return "; ".join(f["text"] + (f" [{f['needs']}]" if f["needs"] else "") for f in fl)


def _uses(cell: str) -> dict:
    n, _, per = str(cell).partition("/")
    return {"n": _num(n), "per": per.strip() or "day"}


def _used(cell: str) -> tuple[str, int]:
    k, _, n = str(cell).rpartition(":")
    return k, _num(n)


def _skill_rows(root) -> list[dict]:
    out = []
    for c in _tables(root)["skills"]:
        if c.get("actor") and c.get("skill"):
            out.append({"actor": c["actor"], "skill": c["skill"], "name": c.get("name") or c["skill"],
                        "effect": c.get("effect", ""), "flaws": _flaws(c.get("flaws", "")),
                        "uses": _uses(c.get("uses", "")), "rank": _num(c.get("rank")), "used": _used(c.get("used", ""))})
    return out


def _res_rows(root, actor: str, sid: str) -> list[dict]:
    out = []
    for c in _tables(root)["res"]:
        if c.get("actor") == actor and c.get("skill") == sid and c.get("res"):
            out.append({"name": c["res"], "value": _num(c.get("value")), "min": _num(c.get("min")),
                        "max": _num(c.get("max")), "start": _num(c.get("start")), "reset": c.get("reset") or "none",
                        "at": c.get("at", "")})
    return out


def _hero(root) -> str:
    return practice.hero_id(P(root))


def granted(root) -> dict:
    """body-mutations.md ownership: {skill id: (name, rank)} the hero holds through an item or the body: an installed
    chip, an active rune / mark, a carried grimoire (one rank lower) and an active mutation (best rank wins)."""
    from . import learning, mutations   # lazy: both import skillfx
    out = {}

    def put(name, rank):
        sid = practice.normalize_skill(str(name or ""))[0]
        if sid and name not in ("", "-", "?") and rank > 0 and rank > out.get(sid, ("", 0))[1]:
            out[sid] = (name, rank)
    car = learning._carried(root)
    for r in learning.items(root):
        n = _num(r.get("rank"))
        if r["state"] == "installed" and r["kind"] != "memory":
            put(r["teaches"], n)
        elif r["kind"] in ("grimoire", "inheritance") and r["state"] != "learned" and r["item"].lower() in car:
            put(r["teaches"], n - 1)
    for x in learning.inscriptions(root):
        put(x["skill"], _num(x["rank"]))
    for g in mutations.grants(root):
        put(g["skill"], g["rank"])
    return out


def _find(root, skill: str):
    """-> (sid, name, rank, row or None): the skill on the sheet / ledger / tags (or granted by an item / the body:
    the better rank), and its SKILLFX row."""
    root = P(root)
    sks = ladder.skills(root)
    sid, name = practice.normalize_skill(str(skill or ""), [s["name"] for s in sks])
    sk = next((s for s in sks if s["skill"] == sid), None)
    a = _hero(root)
    row = next((r for r in _skill_rows(root) if r["actor"] == a and r["skill"] == sid), None)
    g = granted(root).get(sid, ("", 0)) if sid else ("", 0)
    nm = sk["name"] if sk else (row["name"] if row else g[0] or name)
    return sid, nm, max(sk["rank"] if sk else 0, g[1]), row


def _scene(root, ctx: dict) -> str:
    s = ctx.get("scene") or (state_map(root).get("scene", "") if (root / "STATE.md").is_file() else "")
    return " ".join(str(s or "").lower().split()) or "-"


def _period(root, per: str, ctx: dict) -> str:
    """The key a uses / reset counter belongs to: the clock day, the scene, or the game being played."""
    if per in ("day", "daily"):
        return str(clock.now(root) // clock.day_minutes(clock.calendar(root)))
    if per == "scene":
        return _scene(root, ctx)
    return _clean(ctx.get("game"), 60) or "-"


def _res_value(root, r: dict, ctx: dict) -> int:
    """A resource's value now: a daily / scene reset whose period changed reads as `start`."""
    if r["reset"] in ("daily", "scene") and r["at"] != _period(root, r["reset"], ctx):
        return r["start"]
    return r["value"]


# ---------------------------------------------------------------- validate / define / upgrade

def _vres(items, notes: list, have=()) -> list[dict]:
    out, names = [], [h.lower() for h in have]
    for x in items if isinstance(items, list) else []:
        if not isinstance(x, dict):
            continue
        name = _clean(x.get("name"), 40)
        if not name:
            continue
        if name.lower() in names:
            notes.append(_fill(T["res_dup"], {"name": name}))
            continue
        if len(names) >= D["max_resources"]:
            notes.append(_fill(T["res_over"], {"max": D["max_resources"], "name": name}))
            continue
        lo = max(0, min(D["res_max"], _num(x.get("min", 0))))
        hi = max(lo, min(D["res_max"], _num(x.get("max", 5))))
        st = max(lo, min(hi, _num(x.get("start", lo))))
        rs = str(x.get("reset") or "none").strip().lower()
        if rs.startswith("event:") and _key(rs[6:]):
            rs = "event:" + _key(rs[6:])
        elif rs not in D["resets"]:
            notes.append(_fill(T["reset_bad"], {"reset": rs}))
            rs = "none"
        names.append(name.lower())
        out.append({"name": name, "start": st, "min": lo, "max": hi, "reset": rs})
    return out


def validate(proposal: dict, rank: int, floor: int = 0) -> dict:
    """The AI's skill effect -> {effect, flaws [{text, needs}], uses {n, per}, resources, envelope, notes} or
    {error, notes}. Effect = free text; flaws widen the envelope a step each (max_flaw_steps); uses scaled down.
    floor = an A0 reward floor (the uses cap is read at the lifted step)."""
    p = proposal if isinstance(proposal, dict) else {"effect": proposal}
    notes = []
    eff = _text(p.get("effect"), D["effect_max"])
    if not eff:
        return {"error": T["no_effect"], "notes": notes}
    fl = []
    for f in p.get("flaws") if isinstance(p.get("flaws"), list) else []:
        f = f if isinstance(f, dict) else {"text": f}
        text, need = _clean(f.get("text"), 80), _key(f.get("needs") or "")
        if not text:
            continue
        if len(fl) >= D["max_flaws"]:
            notes.append(_fill(T["flaws_over"], {"max": D["max_flaws"], "flaw": text}))
            continue
        fl.append({"text": text, "needs": need})
    env = envelope(rank, len(fl), floor)
    u = p.get("uses")
    u = _uses(u) if isinstance(u, str) else {"n": _num(u.get("n", 0)), "per": str(u.get("per") or "day")}         if isinstance(u, dict) else {"n": 0, "per": "day"}
    if u["per"] not in D["uses_per"]:
        notes.append(_fill(T["per_bad"], {"per": u["per"]}))
        u["per"] = "day"
    if u["n"] > env["uses"]:
        notes.append(_fill(T["uses_clamp"], {"n": u["n"], "per": u["per"], "max": env["uses"]}))
    u["n"] = env["uses"] if u["n"] <= 0 else min(u["n"], env["uses"])
    return {"effect": eff, "flaws": fl, "uses": u, "resources": _vres(p.get("resources"), notes), "envelope": env,
            "notes": notes}


def _skel(root) -> list[dict]:
    return [] if (P(root) / FILE).is_file() else [{"op": "append", "file": FILE, "text": D["skeleton"], "why": "skillfx"}]


def _res_op(a: str, sid: str, r: dict) -> dict:
    return {"op": "row", "file": FILE, "values": {"actor": a, "skill": sid, "res": r["name"], "value": str(r["start"]),
            "min": str(r["min"]), "max": str(r["max"]), "start": str(r["start"]), "reset": r["reset"], "at": ""},
            "why": "skillfx"}


def _kind_row(root, a: str, sid: str):
    return next((c for c in _tables(root)["kinds"] if c.get("actor") == a and c.get("skill") == sid), None)


def kind_of(root, skill: str) -> dict:
    """The hero's skill for synergy / fusion (fusion.py): {sid, name, rank, defined (has an effect), atoms (its ## Kinds
    atoms, [] = untagged)}."""
    sid, name, have, row = _find(root, skill)
    k = _kind_row(root, _hero(root), sid) if sid else None
    return {"sid": sid, "name": name, "rank": have, "defined": row is not None,
            "atoms": [x for x in str((k or {}).get("atoms") or "").split("+") if x]}


def _floor(root, a: str, sid: str) -> int:
    """The A0 reward floor kept for a skill (0 = none)."""
    return _num((_kind_row(root, a, sid) or {}).get("floor"))


def _reward_floor(root, idx: int) -> tuple[int, str]:
    """A0: a skill defined / upgraded while a deed is owed (or seen this commit) is that deed's reward: its envelope
    step is lifted to rewards.skill_floor(tier). -> (floor to store, 0 = idx already meets it; tier)."""
    from . import rewards   # lazy: rewards -> loot / quests -> ... -> skillfx
    tier = rewards.current_tier(root)
    fl = rewards.skill_floor(tier) if tier else 0
    return (fl if fl > idx else 0), tier


def _kind_ops(root, a: str, sid: str, atoms, rank: int, nflaws: int, floor: int = 0) -> tuple[list, dict | None]:
    """The AI's `atoms` tags (free words, attached AFTER it invented the skill) + an A0 reward floor -> the ## Kinds
    row op + the compose result. No tags and no floor -> ([], None): the skill works exactly as before."""
    c = skillatoms.compose(atoms, rank, nflaws) if atoms and isinstance(atoms, (list, str)) else None
    vals = {"atoms": c["kind_key"], "kind": c["id"], "line": c["line"]} if c and c["kind_key"] else {}
    if floor:
        vals["floor"] = str(floor)
    if not vals:
        return [], c
    if _kind_row(root, a, sid):
        return [{"op": "row", "file": FILE, "match": {"actor": a, "skill": sid}, "values": vals, "why": "skillfx"}], c
    return [{"op": "row", "file": FILE, "values": {"actor": a, "skill": sid, **vals}, "create": D["kinds_head"],
             "why": "skillfx"}], c


def define(root, skill: str, proposal, rank: int, granted: int = 0) -> dict:
    """Store a skill's effect once (rank = the rank it is defined at, <= the skill's rank). granted = a rank code is
    writing to the sheet in this same commit (a fusion, fusion.py). -> {ops, effect, note, notes} or {error, notes}."""
    root = P(root)
    sid, name, have, row = _find(root, skill)
    have = max(have, int(granted))
    if not sid:
        return {"error": T["no_name"], "notes": []}
    if row:
        return {"error": _fill(T["defined"], {"skill": row["name"]}), "notes": []}
    rank = int(rank)
    if rank < 1:
        return {"error": _fill(T["rank0"], {"skill": name}), "notes": []}
    if have < rank:
        return {"error": _fill(T["no_skill"] if have == 0 else T["too_low"], {
            "skill": name, "have": practice.rank_name(have), "rank": practice.rank_name(rank)}), "notes": []}
    v = validate(proposal, rank)
    if "error" in v:
        return v
    a = _hero(root)
    # A0: a skill granted as a deed's REWARD gets its envelope lifted to the tier's floor (stored on ## Kinds)
    fl, tier = _reward_floor(root, v["envelope"]["idx"])
    if fl:
        v = validate(proposal, rank, fl)   # re-read at the lifted step so uses/day follows the floor
    ops = _skel(root) + [{"op": "row", "file": FILE, "values": {
        "actor": a, "skill": sid, "name": name, "effect": v["effect"], "flaws": _flaws_cell(v["flaws"]),
        "uses": f"{v['uses']['n']}/{v['uses']['per']}", "rank": str(rank), "used": ""}, "why": "skillfx"}]
    ops += [_res_op(a, sid, r) for r in v["resources"]]
    kops, kind = _kind_ops(root, a, sid, (proposal if isinstance(proposal, dict) else {}).get("atoms"), rank,
                           len(v["flaws"]), fl)
    ops += kops
    out = {"ops": ops, "effect": v, "notes": v["notes"] + ([_fill(T["floor"], {"skill": name, "tier": tier, "idx": fl})]
                                                            if fl else []),
           "note": _fill(T["new_fx"], {"skill": name, "rank": practice.rank_name(rank), "idx": v["envelope"]["idx"]})}
    if kind:
        out["notes"] = out["notes"] + kind["notes"]
        if kops and kind["kind_key"]:
            out["kind"] = {"key": kind["kind_key"], "id": kind["id"], "line": kind["line"], "roles": kind["roles"],
                           "power": kind["power"]}
            out["notes"] = out["notes"] + [_fill(T["kind"], {"skill": name, "line": kind["line"]})]
    return out


def upgrade(root, skill: str, change: dict, new_rank: int) -> dict:
    """At a rank-up: a stronger effect / new flaws / uses / new resources / refined precedents ({refine: [{situation,
    shape}]}), validated at new_rank. -> {ops, effect, note, notes} or {error, notes}."""
    root = P(root)
    sid, name, have, row = _find(root, skill)
    if not row:
        return {"error": _fill(T["undefined"], {"skill": name}), "notes": []}
    new_rank, ch = int(new_rank), change if isinstance(change, dict) else {}
    if new_rank <= row["rank"]:
        return {"error": _fill(T["not_up"], {"skill": row["name"], "rank": practice.rank_name(row["rank"])}), "notes": []}
    if have < new_rank:
        return {"error": _fill(T["too_low"], {"skill": row["name"], "have": practice.rank_name(have),
                                              "rank": practice.rank_name(new_rank)}), "notes": []}
    prop = {"effect": ch.get("effect") or row["effect"], "flaws": ch["flaws"] if "flaws" in ch else row["flaws"],
            "uses": ch.get("uses") or f"{row['uses']['n']}/{row['uses']['per']}"}
    a = _hero(root)
    old = _floor(root, a, sid)
    v = validate(prop, new_rank, old)
    if "error" in v:
        return v
    fl, tier = _reward_floor(root, v["envelope"]["idx"])
    if fl:
        v = validate(prop, new_rank, fl)   # uses/day read at the lifted step
    notes = v["notes"]
    have_res = [r["name"] for r in _res_rows(root, a, sid)]
    match = {"actor": a, "skill": sid}
    ops = [{"op": "row", "file": FILE, "match": match, "values": {
        "effect": v["effect"], "flaws": _flaws_cell(v["flaws"]), "uses": f"{v['uses']['n']}/{v['uses']['per']}",
        "rank": str(new_rank)}, "why": "skillfx"}]
    ops += [_res_op(a, sid, r) for r in _vres(ch.get("resources"), notes, have_res)]
    precs = [c.get("situation", "") for c in _tables(root)["prec"] if c.get("actor") == a and c.get("skill") == sid]
    for rf in ch.get("refine") if isinstance(ch.get("refine"), list) else []:
        if not isinstance(rf, dict):
            continue
        s, shape = _text((rf or {}).get("situation"), 160), _text((rf or {}).get("shape"), 200)
        if s not in precs or not shape:
            notes.append(_fill(T["refine_none"], {"situation": s}))
            continue
        ops.append({"op": "row", "file": FILE, "match": {**match, "situation": s},
                    "values": {"shape": shape, "rank": str(new_rank)}, "why": "skillfx"})
    if fl:
        notes.append(_fill(T["floor"], {"skill": row["name"], "tier": tier, "idx": fl}))
    kops, kind = _kind_ops(root, a, sid, ch.get("atoms"), new_rank, len(v["flaws"]), fl)
    ops += kops
    if kind:
        notes += kind["notes"] + ([_fill(T["kind"], {"skill": row["name"], "line": kind["line"]})]
                                  if kops and kind["kind_key"] else [])
    return {"ops": ops, "effect": v, "notes": notes, "note": _fill(T["up_fx"], {"skill": row["name"],
                                                                                "rank": practice.rank_name(new_rank)})}


# ---------------------------------------------------------------- use

def _flags(ctx: dict) -> set:
    return {_key(f) for f in ctx.get("flags") or []} | {_key(ctx.get("day_part") or "")} - {""}


def usable(root, skill: str, context: dict | None = None) -> dict:
    """Can the skill be used now? flaw needs (code-checkable words) vs context flags, reach vs context distance,
    uses left this day / scene / game. -> {ok, reason, left, per, envelope}."""
    root, ctx = P(root), context or {}
    sid, name, have, row = _find(root, skill)
    if not row:
        return {"ok": False, "reason": _fill(T["undefined"], {"skill": name}), "left": 0, "per": "day", "envelope": {}}
    if have <= 0:   # body-mutations.md: one ownership rule (a sheet skill, or an active item / mutation grants it)
        return {"ok": False, "reason": _fill(T["not_owned"], {"skill": row["name"]}), "left": 0, "per": "day",
                "envelope": {}}
    env = _env(root, row["rank"], len(row["flaws"]), _floor(root, _hero(root), row["skill"]))
    u = row["uses"]
    k, n = row["used"]
    left = max(0, u["n"] - (n if k == _period(root, u["per"], ctx) else 0))
    pay = _pay(root, _hero(root), row["skill"], row["rank"])
    out = {"ok": False, "reason": "", "left": left, "per": u["per"], "envelope": env, "pool": pay["word"]}
    if pay["drained"]:   # the GM may offer it: "you could burn your own blood for it"
        out["overdraw"] = {"pool": pay["vital"], "cost": 2 * pay["bar"]}
    flags = _flags(ctx)
    miss = [f["needs"] for f in row["flaws"] if f["needs"] and f["needs"] not in flags]
    dist = _num(ctx.get("distance", 0))
    if miss:
        out["reason"] = _fill(T["needs"], {"skill": row["name"], "need": ", ".join(miss)})
    elif dist > env["reach"]:
        out["reason"] = _fill(T["reach"], {"skill": row["name"], "distance": dist, "reach": env["reach"]})
    elif left <= 0:
        out["reason"] = _fill(T["no_uses"], {"skill": row["name"], "per": u["per"], "max": u["n"]})
    elif pay["drained"] and ctx.get("overdraw") is not True:
        out["reason"] = _fill(T["drained"], {"skill": row["name"], "pool": pay["word"], "have": pay["have"],
                                              "cost": pay["bar"], "vital": pay["vital"], "over": 2 * pay["bar"]})
    else:
        out.update(ok=True, reason=_fill(T["ok"], {"skill": row["name"], "left": left, "per": u["per"]}))
    return out


def _words(s: str) -> set:
    P_ = D["precedent"]
    return {w for w in re.split(r"[^a-z0-9]+", str(s).lower()) if len(w) >= P_["min_word"] and w not in P_["stop"]}


def precedent(root, skill: str, situation: str) -> dict | None:
    """The stored ruling closest to `situation` (word sets, 2*shared >= union; first wins a tie) or None. None of its
    own -> the closest ruling of a skill of the SAME KIND (same ## Kinds atoms key), marked {"kin": that skill}: a new
    frost lance rules like the old one until it has case law of its own."""
    root = P(root)
    sid, _, _, _ = _find(root, skill)
    a, want, tb = _hero(root), _words(situation), _tables(root)

    def best_of(sids: set):
        best, bs = None, (0, 1)
        for c in tb["prec"]:
            if c.get("actor") != a or c.get("skill") not in sids:
                continue
            w = _words(c.get("situation", ""))
            i, u = len(w & want), len(w | want)
            if i and 2 * i >= u and i * bs[1] > bs[0] * u:
                best, bs = {"situation": c.get("situation", ""), "shape": c.get("shape", ""), "rank": _num(c.get("rank"))}, (i, u)
                if c.get("skill") != sid:
                    best["kin"] = c.get("skill", "")
        return best

    own = best_of({sid})
    k = _kind_row(root, a, sid) if own is None else None
    if not k or not k.get("atoms"):
        return own
    return best_of({c.get("skill") for c in tb["kinds"] if c.get("actor") == a and c.get("atoms") == k["atoms"]} - {sid})


def _subject(c: dict) -> str:
    op = str(c.get("op", ""))
    if op == "stat":
        return "stat:" + str(c.get("key", "")).strip().lower()
    if op == "item":
        return "item:" + _clean(c.get("name"), 60).lower()
    if op == "party":
        return str(c.get("npc", ""))
    if op in ("row", "section", "field", "append"):
        f = str(c.get("file", ""))
        tail = next(iter((c.get("match") or {}).values()), "") or c.get("heading") or c.get("key") or ""
        return f + (":" + str(tail) if tail else "")
    for k in D["subject_keys"]:
        if c.get(k):
            return f"{op}:{c[k]}"
    return op


def adjudicate(root, skill: str, changes: list, context: dict | None = None) -> dict:
    """The AI's ruling on one use (or, with context use=false, a resource tick like feeding the crows) -> the ops
    SCALED to the envelope. -> {ops (Records), system (other systems' ops), roll_mods, ripple, precedent (the matched
    one or None), new_precedent, shape, note, notes} or {error}."""
    root, ctx = P(root), context or {}
    sid, name, have, row = _find(root, skill)
    if not row:
        return {"error": _fill(T["undefined"], {"skill": name})}
    use = ctx.get("use", True) is not False
    if use:
        u = usable(root, skill, ctx)
        if not u["ok"]:
            return {"error": u["reason"]}
    a, nm = _hero(root), row["name"]
    kr = _kind_row(root, a, sid) or {}   # combinatorial-skills.md phase 2: a combo's reaction step + mod fatigue
    env = _env(root, row["rank"], len(row["flaws"]), _num(kr.get("floor")), _num(ctx.get("step")))
    nmods = sum(1 for x in str(kr.get("atoms") or "").split("+") if x.startswith("mod:"))
    res = {r["name"].lower(): {**r, "now": _res_value(root, r, ctx)} for r in _res_rows(root, a, sid)}
    ops, system, mods, notes, shape, subj, rtouched = [], [], [], [], [], [], []
    left = {k: env[k] for k in ("harm", "heal", "value", "items")}
    left["roll"] = env["roll_bonus"]

    def cap(what, got, mx):
        if abs(got) > mx:
            notes.append(_fill(T["clamp"], {"what": what, "got": got, "max": mx, "skill": nm}))
            return mx if got > 0 else -mx
        return got

    for c in changes or []:
        if not isinstance(c, dict):
            continue
        op = str(c.get("op", ""))
        what = op + (" " + str(c.get("key") or c.get("name") or c.get("tag") or "")).rstrip()
        if not use and op != "res":
            notes.append(_fill(T["not_use"], {"what": what}))
            continue
        if op == "res":
            r = res.get(_clean(c.get("name"), 40).lower())
            if not r:
                notes.append(_fill(T["res_unknown"], {"name": _clean(c.get("name"), 40), "skill": nm}))
                continue
            d = _num(c.get("delta"))
            want = r["now"] + d
            r["now"] = max(r["min"], min(r["max"], want))
            if r["now"] != want:
                notes.append(_fill(T["res_clamp"], {"name": r["name"], "got": want, "value": r["now"], "min": r["min"],
                                                    "max": r["max"]}))
            if r["name"] not in rtouched:
                rtouched.append(r["name"])
            shape.append(f"res {r['name']} {d:+d}")
            continue
        if op in ("roll", "reroll"):
            tag = ladder.canon(c.get("tag", "")) or _clean(c.get("tag"), 30)
            if op == "reroll" and env["reroll"]:
                mods.append({"kind": "reroll", "tag": tag, "n": 0})
                shape.append(f"reroll {tag}".rstrip())
                continue
            n = _num(c.get("n", 1)) if op == "roll" else env["roll_bonus"]
            if op == "reroll":
                notes.append(_fill(T["reroll_bad"], {"at": D["reroll_at"], "n": n}))
            n = cap(what, n, left["roll"])
            if n > 0:
                left["roll"] -= n
                mods.append({"kind": "bonus", "tag": tag, "n": n})
                shape.append(f"roll {tag} +{n}")
            continue
        f = str(c.get("file", "")).replace("\\", "/").strip().lstrip("/")
        if op == "stat" and str(c.get("key", "")).strip().lower() in D["protected_keys"] or f in D["protected_files"]:
            notes.append(_fill(T["protected"], {"what": what}))
            continue
        if op == "stat" and "set" in c:
            notes.append(_fill(T["set_bad"], {"key": c.get("key", "")}))
            continue
        s = _subject(c)
        if s not in subj and len(subj) >= env["subjects"]:
            notes.append(_fill(T["subjects"], {"what": what, "max": env["subjects"]}))
            continue
        c = dict(c)
        if op == "stat":
            key, d = str(c.get("key", "")).strip().lower(), _num(c.get("delta"))
            pool = "value" if key in D["value_keys"] else "harm" if d < 0 else "heal"
            d = cap(what, d, left[pool])
            if not d:
                continue
            left[pool] -= abs(d)
            c["delta"] = d
            shape.append(f"stat {key} {d:+d}")
        elif op == "item":
            q = _num(c.get("qty", 1))
            if q > 0:
                q = cap(what, q, left["items"])
                if not q:
                    continue
                left["items"] -= q
            c["qty"] = q
            shape.append(f"item {_clean(c.get('name'), 60)} {q:+d}")
        elif op in records.OPS:
            shape.append(f"{op} {s}")
        else:
            for k, pool in D["size_keys"].items():
                if k in c and _fnum(c[k]) is not None:
                    c[k] = cap(f"{op} {k}", _num(c[k]), env[pool])
            shape.append(s + "".join(f" {k}={c[k]}" for k in D["size_keys"] if k in c))
        if s not in subj:
            subj.append(s)
        (ops if op in records.OPS else system).append(c)
    for r in res.values():
        if r["name"] in rtouched:
            at = _period(root, r["reset"], ctx) if r["reset"] in ("daily", "scene") else ""
            ops.append({"op": "row", "file": FILE, "match": {"actor": a, "skill": sid, "res": r["name"]},
                        "values": {"value": str(r["now"]), "at": at}, "why": "skillfx"})
    if use:
        per = row["uses"]["per"]
        k, n = row["used"]
        pk = _period(root, per, ctx)
        ops.append({"op": "row", "file": FILE, "match": {"actor": a, "skill": sid},
                    "values": {"used": f"{pk}:{(n if k == pk else 0) + 1}"}, "why": "skillfx"})
        pay = _pay(root, a, sid, row["rank"])
        if pay["cost"]:
            ops.append(_pay_op(pay, nm))
            if pay["drained"]:
                notes.append(_fill(T["overdraw"], {"skill": nm, "pool": pay["word"], "vital": pay["vital"],
                                                   "cost": 2 * pay["bar"]}))
    sh = "; ".join(shape)
    sit = _text(ctx.get("situation"), 160)
    pre = precedent(root, skill, sit) if sit else None
    if sit and (not pre or pre.get("kin")) and sh:   # a kin ruling guides; this skill still starts its own case law
        ops.append({"op": "row", "file": FILE, "values": {"actor": a, "skill": sid, "situation": sit, "shape": sh,
                                                          "rank": str(row["rank"])}, "why": "skillfx"})
    return {"ops": ops, "system": system, "roll_mods": mods, "ripple": [x for x in subj if not x.startswith("stat:")],
            "precedent": pre, "new_precedent": bool(sit and (not pre or pre.get("kin")) and sh), "shape": sh, "notes": notes,
            "note": _fill(T["used"], {"skill": nm, "shape": sh or "-"})}


def reset_resources(root, event: str) -> list[dict]:
    """Ops resetting every hero resource whose reset is event:<event> to its start (rest, dawn, a feast...)."""
    root, ev = P(root), "event:" + _key(event)
    a = _hero(root)
    return [{"op": "row", "file": FILE, "match": {"actor": a, "skill": c["skill"], "res": c["res"]},
             "values": {"value": c.get("start", "0")}, "why": "skillfx"}
            for c in _tables(root)["res"] if c.get("actor") == a and c.get("reset") == ev]


# ---------------------------------------------------------------- invoke (the floor: any skill, any roll)

def invoke(root, skill: str, reason: str, check: dict, seed: int, cursor: int, scene: str = "") -> dict:
    """Invoke a skill on a check the AI judged it fits. check without dice -> a fixed bonus (a source inside the
    loot bonus_cap); a rolled outcome (has dice) -> a re-roll of that check (new result stands). Costs fatigue, capped
    per scene. -> {mode, ops, bonus, source, rolls, drawn, cursor, note} or {error}."""
    root, I = P(root), D["invoke"]
    sid, name, have, row = _find(root, skill)
    if not sid or (have == 0 and not row):
        return {"error": _fill(T["no_skill"], {"skill": _clean(skill, 60)})}
    why = _clean(reason, 160)
    if len(why.split()) < I["min_reason_words"]:
        return {"error": _fill(T["invoke_reason"], {"skill": name})}
    st = state_map(root) if (root / "STATE.md").is_file() else {}
    sc = _scene(root, {"scene": scene})
    k, _, n = str(st.get(I["field"], "")).rpartition("#")
    used = _num(n) if k == sc else 0
    if used >= I["per_scene"]:
        return {"error": _fill(T["invoke_cap"], {"max": I["per_scene"]})}
    rolled = isinstance(check, dict) and bool(check.get("dice"))
    cost = I["reroll_cost" if rolled else "bonus_cost"]
    fat = needs.values(root)[I["resource"]] if I["resource"] in needs.NEEDS else 0
    if fat + cost > I["scale"]:
        return {"error": _fill(T["invoke_tired"], {"resource": I["resource"], "have": fat, "cost": cost, "scale": I["scale"]})}
    ops = [{"op": "stat", "key": I["resource"], "delta": cost, "new": True, "max": I["scale"], "why": f"invoke {name}"},
           {"op": "field", "file": "STATE.md", "key": I["field"], "value": f"{sc}#{used + 1}", "why": "invoke"}]
    out = {"mode": "reroll" if rolled else "bonus", "ops": ops, "bonus": 0, "source": f"invoke ({name})", "rolls": [],
           "drawn": 0, "cursor": cursor}
    if not rolled:
        out["bonus"] = I["bonus"]
        out["note"] = _fill(T["invoke_bonus"], {"skill": name, "bonus": I["bonus"], "reason": why})
        return out
    c = check
    plan = {"checks": [{"actor": c.get("actor", ""), "action": c.get("action", ""), "stakes": c.get("stakes", ""),
                        "capability": _num(c.get("capability")), "situational": _num(c.get("situational")),
                        "target": _num(c.get("target")), "opposed_by": c.get("opposed_by", ""),
                        "opp_capability": _num(c.get("opp_capability")), "opp_situational": _num(c.get("opp_situational"))}]}
    outs = pipeline.roll_checks(plan, seed, cursor)
    n = pipeline.drawn(outs)
    out.update(rolls=outs, drawn=n, cursor=cursor + n,
               note=_fill(T["invoke_reroll"], {"skill": name, "reason": why, "degree": outs[0]["degree"]}))
    return out


# ---------------------------------------------------------------- modifiers on code formulas

def build_hooks() -> dict:
    """Every numeric leaf (or all-number list) in the hooks.files data JSON -> {'<module>.<path>': base}."""
    out = {}

    def walk(v, path):
        if isinstance(v, bool):
            return
        if isinstance(v, (int, float)) or (isinstance(v, list) and v and all(
                isinstance(x, (int, float)) and not isinstance(x, bool) for x in v)):
            out[".".join(path)] = v
        elif isinstance(v, dict):
            for k, x in v.items():
                if not k.startswith("_") and k not in D["hooks"]["skip_keys"]:
                    walk(x, path + [k])

    for f in D["hooks"]["files"]:
        p = DATA / f"{f}.json"
        if p.is_file():
            walk(json.loads(p.read_text(encoding="utf-8")), [f])
    return out


def _mod_rank(rank) -> int:
    if isinstance(rank, str) and not rank.strip().lstrip("-").isdigit():
        return M["rarity"].get(rank.strip().lower(), 1)
    return max(0, min(practice.MAX_RANK, _num(rank)))


def _conds_cell(conds: dict) -> str:
    return ", ".join(f"{k}={v}" for k, v in conds.items())


def _conds(cell: str) -> dict:
    out = {}
    for part in cell.split(","):
        k, _, v = part.partition("=")
        if k.strip() and v.strip():
            out[k.strip()] = v.strip()
    return out


def define_modifier(root, proposal: dict, rank) -> dict:
    """A numeric modifier on a code formula: {source, hook, op mul|add|min|max, value, when, conds {place_kind,
    day_part, item, npc, tag, flag}, uses 'n/per', flaws (count or list)}. rank = the source's rank or rarity word.
    Same id (source~hook) again = update. Unknown hook -> stored unbound (not refused). -> {ops, modifier, note, notes}
    or {error, notes}."""
    root, p, notes = P(root), proposal if isinstance(proposal, dict) else {}, []
    src, hook = _clean(p.get("source"), 60), _clean(p.get("hook"), 80).replace(" ", "")
    if not src or not hook:
        return {"error": T["mod_source"], "notes": notes}
    op = str(p.get("op", "")).strip().lower()
    if op not in M["ops"]:
        return {"error": _fill(T["mod_op"], {"ops": ", ".join(M["ops"])}), "notes": notes}
    val = _fnum(p.get("value"))
    if val is None or (op == "mul" and val <= 0):
        return {"error": T["mod_value"], "notes": notes}
    conds = {}
    for k, v in sorted((p.get("conds") if isinstance(p.get("conds"), dict) else {}).items()):   # sorted = rust Map
        if k in M["conds"] and _clean(v, 40).replace(",", " ").replace("=", " ").strip():
            conds[k] = _clean(v, 40).replace(",", " ").replace("=", " ").strip()
        else:
            notes.append(_fill(T["mod_cond"], {"cond": k}))
    fl = p.get("flaws", 0)
    fl = len(fl) if isinstance(fl, list) else max(0, _num(fl))
    bound = hook in HOOKS
    if not bound:
        notes.append(_fill(T["mod_unbound"], {"hook": hook}))
    mid = f"{_key(src)}~{hook}"
    u = _uses(p.get("uses")) if p.get("uses") else None
    if u and u["per"] not in D["uses_per"]:
        u["per"] = "day"
    vals = {"id": mid, "actor": _hero(root), "source": src, "hook": hook, "op": op, "value": _fmt(val),
            "when": _text(p.get("when"), 120), "conds": _conds_cell(conds), "rank": str(_mod_rank(rank)),
            "flaws": str(fl), "uses": f"{max(1, u['n'])}/{u['per']}" if u else "", "used": "",
            "bound": "bound" if bound else "unbound"}
    exists = any(c.get("id") == mid for c in _tables(root)["mods"])
    opx = {"op": "row", "file": FILE, "values": vals, "why": "skillfx"}
    if exists:
        opx = {"op": "row", "file": FILE, "match": {"id": mid}, "values": {k: v for k, v in vals.items() if k != "id"},
               "why": "skillfx"}
    return {"ops": _skel(root) + [opx], "modifier": vals, "notes": notes,
            "note": _fill(T["mod_new"], {"id": mid, "op": op, "value": _fmt(val), "hook": hook})}


def _mods(root, actor: str = "") -> list[dict]:
    a = actor or _hero(root)
    return [c for c in _tables(root)["mods"] if c.get("id") and c.get("actor") == a]


def _active(root, c: dict, ctx: dict) -> str:
    """'' = applies now, else why not."""
    conds = _conds(c.get("conds", ""))
    if conds:
        lists = {"item": "items", "npc": "npcs", "tag": "tags", "flag": "flags"}
        for k, v in conds.items():
            have = [str(x).lower() for x in ctx.get(lists[k]) or []] if k in lists else [str(ctx.get(k, "")).lower()]
            if v.lower() not in have:
                return f"{k} {v}"
    elif c.get("when") and (ctx.get("rulings") or {}).get(c["id"]) is not True:
        return _fill(T["mod_ruling"], {"id": c["id"], "when": c["when"]})
    if c.get("uses"):
        u, (k, n) = _uses(c["uses"]), _used(c.get("used", ""))
        if (n if k == _period(root, u["per"], ctx) else 0) >= u["n"]:
            return f"no uses left this {u['per']}"
    return ""


def apply(root, hook: str, base, context: dict | None = None) -> dict:
    """The value of a tunable after the active modifiers: (base + adds) * muls, then min floors / max ceilings; each
    modifier clamped to its envelope (rank/rarity + flaws), the stack capped per hook. -> {hook, base, value, parts,
    skipped, notes, ops (uses counters)}. value is a float; the caller rounds as its formula does."""
    root, ctx = P(root), context or {}
    b = float(base)
    out = {"hook": hook, "base": b, "value": b, "parts": [], "skipped": [], "notes": [], "ops": []}
    add, mul, lows, highs, n = 0.0, 1.0, [], [], 0
    for c in _mods(root, ctx.get("actor", "")):
        if c.get("hook") != hook or c.get("bound") != "bound":
            continue
        why = _active(root, c, ctx)
        if why:
            out["skipped"].append(why if why.startswith(c["id"]) else f"{c['id']}: {why}")
            continue
        if n >= M["stack_max"]:
            out["notes"].append(_fill(T["mod_stack"], {"hook": hook, "max": M["stack_max"], "id": c["id"]}))
            continue
        n += 1
        i = _idx(_num(c.get("rank")), _num(c.get("flaws")))
        op, v = c.get("op"), _fnum(c.get("value")) or 0.0
        lo, hi = M["mul_floor"][i], M["mul_cap"][i]
        if op == "mul":
            got, v = v, max(lo, min(hi, v))
        elif op == "add":
            mx = max(float(M["add_abs"][i]), abs(b) * M["add_pct"][i] / 100)
            got, v = v, max(-mx, min(mx, v))
        elif op == "min":
            got, v = v, min(v, b * hi) if b >= 0 else v
        else:
            got, v = v, max(v, b * lo) if b >= 0 else v
        if v != got:
            out["notes"].append(_fill(T["mod_clamp"], {"id": c["id"], "op": op, "got": _fmt(got), "max": _fmt(v)}))
        if op == "mul":
            mul *= v
        elif op == "add":
            add += v
        elif op == "min":
            lows.append(v)
        else:
            highs.append(v)
        out["parts"].append(f"{c['source']} {op} {_fmt(v)}")
        if c.get("uses"):
            u, (k, un) = _uses(c["uses"]), _used(c.get("used", ""))
            pk = _period(root, u["per"], ctx)
            out["ops"].append({"op": "row", "file": FILE, "match": {"id": c["id"]},
                               "values": {"used": f"{pk}:{(un if k == pk else 0) + 1}"}, "why": "skillfx"})
    mx = abs(b) * M["stack_add_pct"] / 100
    if abs(add) > mx:
        out["notes"].append(_fill(T["mod_stack_clamp"], {"hook": hook, "what": "add", "got": _fmt(add), "max": _fmt(mx)}))
        add = mx if add > 0 else -mx
    if not M["stack_mul_floor"] <= mul <= M["stack_mul_cap"]:
        cl = max(M["stack_mul_floor"], min(M["stack_mul_cap"], mul))
        out["notes"].append(_fill(T["mod_stack_clamp"], {"hook": hook, "what": "mul", "got": _fmt(mul), "max": _fmt(cl)}))
        mul = cl
    v = (b + add) * mul
    for x in lows:
        v = max(v, x)
    for x in highs:
        v = min(v, x)
    out["value"] = v
    return out


PENDING: list[dict] = []   # uses-counter ops from val(); the engine drains them into the next commit (process memory)
NOTES: list[str] = []      # val()'s clamp / stack notes since the last commit (the Referee audits modifier stacking)
RULINGS: dict = {}         # {modifier id: bool} this turn's AI rulings for a `when` with no conds (engine sets / clears)


def context(root) -> dict:
    """apply()'s ctx from the save now: place kind, day part, carried items, NPCs present, the hero's ladder tags."""
    from ..world import world
    root, out = P(root), {}
    st = state_map(root) if (root / "STATE.md").is_file() else {}
    try:
        pid = world.find(root, world.here(st.get("position", "")))
        out["place_kind"] = (world._row(world._save(root), pid) or {}).get("kind", "") if pid else ""
    except Exception:   # noqa: BLE001 - no world tree
        pass
    out["day_part"] = clock.day_part(clock.now(root), clock.calendar(root))
    ch = _read(root, "CHARACTER.md")
    for t in records.tables(ch):
        if "item" in t["head"]:
            i, lines = t["head"].index("item"), ch.split("\n")
            out["items"] = [x for x in ((records._cells(lines[r]) + [""] * (i + 1))[i].lower() for r in t["rows"]) if x]
            break
    out["npcs"] = re.findall(r"npc:[a-z0-9][a-z0-9_-]*", str(st.get("present", "")).lower())
    out["tags"] = sorted({t for s in ladder.skills(root) for t in s["tags"]})
    out["rulings"] = dict(RULINGS)
    return out


def val(root, hook: str, base, ctx: dict | None = None):
    """A formula's one-liner: `base` with the hero's active modifiers on `hook` (int base -> rounded int); no
    modifier on the hook = base untouched (no read beyond SKILLFX.md). Uses counters go to PENDING."""
    try:
        if not any(c.get("hook") == hook and c.get("bound") == "bound" for c in _mods(P(root))):
            return base
        r = apply(root, hook, base, {**context(root), **(ctx or {})})
    except Exception:   # noqa: BLE001 - a modifier must never break a formula
        return base
    PENDING.extend(r["ops"])
    NOTES.extend(r["notes"])
    return round(r["value"]) if isinstance(base, int) and not isinstance(base, bool) else r["value"]


def ruling_lines(root) -> list[str]:
    """CODE FACTS: the hero's bound modifiers whose `when` has no code-checkable conds (they apply only on a turn the
    AI rules them true: plan `rulings` / a `ruling` change request). [] = none."""
    ms = [c for c in _mods(P(root)) if c.get("bound") == "bound" and c.get("when") and not _conds(c.get("conds", ""))]
    if not ms:
        return []
    return [T["facts_rulings"]] + [f"- {c['id']}: {c['hook']} {c['op']} {c['value']} when {c['when']}" for c in ms]


def sys_n(op: dict, *keys, default: int = 1) -> int:
    """A system op's size (adjudicate already clamped it to the envelope): the first numeric key, else default."""
    return next((int(v) for v in (_fnum(op.get(k)) for k in keys) if v is not None), default)


def sys_text(key: str, v: dict) -> str:
    return _fill(T[key], v)


def system_owner(op: dict) -> str:
    """The module that takes a skill use's system op (data `system_owners`, by op name), '' = story only."""
    return D["system_owners"].get(str(op.get("op", "")).strip().lower(), "")


def missing_hooks(root) -> list[str]:
    """Unbound hooks the AI asked for (the dev backlog: a formula that should call apply)."""
    return sorted({c["hook"] for c in _tables(P(root))["mods"] if c.get("bound") == "unbound" and c.get("hook")})


# ---------------------------------------------------------------- CODE FACTS + prompts

def facts_lines(root, hooks=None) -> list[str]:
    """The hero's skill effects (envelope, uses, resources, last precedents) + the modifiers on `hooks` (None = all
    the hero's) + unbound hooks. [] = nothing defined."""
    root = P(root)
    a, tb, out = _hero(root), _tables(root), []
    own = {s["skill"]: s["rank"] for s in ladder.skills(root)}
    gr = granted(root) if _skill_rows(root) else {}
    for r in _skill_rows(root):
        if r["actor"] != a:
            continue
        env = _env(root, r["rank"], len(r["flaws"]), _floor(root, a, r["skill"]))
        k, n = r["used"]
        line = f"- {r['name']} ({practice.rank_name(r['rank'])}): {r['effect']}"
        if r["flaws"]:
            line += f" | flaws: {_flaws_cell(r['flaws'])}"
        line += f" | {r['uses']['n']}/{r['uses']['per']} (used {n if k == _period(root, r['uses']['per'], {}) else 0})"
        for x in _res_rows(root, a, r["skill"]):
            line += f" | {x['name']} {_res_value(root, x, {})} ({x['min']}-{x['max']}, {x['reset']})"
        line += f" | pays: {_pay(root, a, r['skill'], r['rank'])['word']}"
        line += (f" | envelope: roll +{env['roll_bonus']}, harm/heal {env['harm']}/{env['heal']}, value {env['value']},"
                 f" items {env['items']}, subjects {env['subjects']}, reach {env['reach']}, {env['minutes']} min")
        k = _kind_row(root, a, r["skill"])
        if k and k.get("line"):
            rl = skillatoms.roles(k.get("atoms", "").split("+"))
            line += f" | kind: {k['line']}" + (f" (succeeds on {'+'.join(rl)})" if rl else "")
        if max(own.get(r["skill"], 0), gr.get(r["skill"], ("", 0))[1]) <= 0:   # a cured mutation / lost item's skill
            line += T["facts_unowned"]
        out.append(line)
        ps = [c for c in tb["prec"] if c.get("actor") == a and c.get("skill") == r["skill"]]
        out += ["  " + _fill(T["precedent"], {"situation": c.get("situation", ""), "shape": c.get("shape", "")})
                for c in ps[-D["precedent"]["show"]:]]
    out = [T["facts_head"]] + out if out else []
    ms = [c for c in _mods(root) if c.get("bound") == "bound" and (hooks is None or c.get("hook") in hooks)]
    if ms:
        out.append(T["facts_mods"])
        out += [f"- {c['source']}: {c['hook']} {c['op']} {c['value']}" + (f" when {c['when']}" if c.get("when") else "")
                + (f" [{c['conds']}]" if c.get("conds") else "") for c in ms]
    miss = missing_hooks(root)
    if miss:
        out.append(_fill(T["facts_unbound"], {"list": ", ".join(miss)}))
    return out


def prompt_text(which: str = "compose") -> str:
    """compose / upgrade / invoke / adjudicate / modifier (prompts/skillfx/<which>.md, in prompts.blob once repacked)."""
    return prompts.resolve(f"@prompt:skillfx/{which}")


# ---------------------------------------------------------------- vectors + self-check

VECTORS = DATA / "skillfx_vectors.json"


def call(root, fn: str, a: dict):
    """One vector step (the Rust test dispatches the same names)."""
    if fn == "validate":
        return validate(a["proposal"], a["rank"])
    if fn == "define":
        return define(root, a["skill"], a["proposal"], a["rank"])
    if fn == "upgrade":
        return upgrade(root, a["skill"], a["change"], a["rank"])
    if fn == "usable":
        return usable(root, a["skill"], a.get("context"))
    if fn == "adjudicate":
        return adjudicate(root, a["skill"], a["changes"], a.get("context"))
    if fn == "precedent":
        return precedent(root, a["skill"], a["situation"])
    if fn == "invoke":
        return invoke(root, a["skill"], a["reason"], a["check"], a["seed"], a["cursor"], a.get("scene", ""))
    if fn == "reset":
        return reset_resources(root, a["event"])
    if fn == "define_modifier":
        return define_modifier(root, a["proposal"], a["rank"])
    if fn == "apply":
        return apply(root, a["hook"], a["base"], a.get("context"))
    if fn == "missing":
        return missing_hooks(root)
    if fn == "facts":
        return facts_lines(root, a.get("hooks"))
    raise ValueError(fn)


def run_vectors(v: dict, regen: bool = False) -> int:
    n = 0
    for case in v["cases"]:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            for f, t in v["fixtures"][case["fixture"]].items():
                (d / f).write_bytes(t.encode("utf-8"))
            got = []
            for st in case["steps"]:
                r = json.loads(json.dumps(call(d, st["fn"], st.get("args", {}))))
                if isinstance(r, dict) and r.get("ops") and st.get("commit", True):
                    ap = records.apply(d, r["ops"], {})
                    assert not ap["rejected"], (case["name"], ap["rejected"])
                got.append(r)
            files = {f: (d / f).read_text(encoding="utf-8") for f in (FILE,) if (d / f).is_file()}
        if regen:
            case["want"], case["files"] = got, files
        assert got == case["want"], (case["name"], json.dumps(got, indent=1)[:4000])
        assert files == case["files"], (case["name"], files)
        n += 1
    return n


def _check(regen: bool) -> None:
    for k, v in E.items():
        assert len(v) == TOP + 1 and v == sorted(v), k
    assert len(D["cost"]) == practice.MAX_RANK + 1 and len(M["mul_cap"]) == len(M["mul_floor"]) == TOP + 1
    assert _flaws("only outdoors [outdoors]; costs blood") == [{"text": "only outdoors", "needs": "outdoors"},
                                                                {"text": "costs blood", "needs": ""}]
    assert _words("Mira asks the crows about the burned mill") == {"mira", "asks", "crows", "about", "burned", "mill"}
    for w in ("compose", "upgrade", "invoke", "adjudicate", "modifier"):
        assert (prompts.DIR / "skillfx" / f"{w}.md").is_file(), w
    hooks = build_hooks()
    if regen:
        _HP.write_text(json.dumps({"_doc": "GENERATED by python -m rpgtui.power.skillfx --regen from skillfx.json hooks.files: "
                                           "every tunable number a modifier may target, with its base value.",
                                   "hooks": hooks}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        HOOKS.clear()
        HOOKS.update(hooks)
    assert hooks == HOOKS, "data changed: run python -m rpgtui.power.skillfx --regen"
    v = json.loads(VECTORS.read_text(encoding="utf-8"))
    n = run_vectors(v, regen)
    if regen:
        VECTORS.write_text(json.dumps(v, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"skillfx: {len(HOOKS)} hooks, {n} vector cases ok")


if __name__ == "__main__":
    from rpgtui.power import skillfx as _s   # one module instance (store.VPath identity)
    _s._check("--regen" in sys.argv)
