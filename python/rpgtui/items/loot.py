"""Loot + classes + titles + gear in the bag (docs/features/loot-classes-titles.md, Phase 3 wave 1).

The AI invents (item names, lore, rarity reasons, proposed stats; a class archetype + the skills that feed it; earned
titles). Code validates + clamps by rarity tier and stores through Records change requests (row ops) on three save
files, so the .md carries everything: LOOT.md (one row per loot item: rarity, stats, durability, +N, set, identified,
lore), CLASS.md (actor, archetype, class skills), TITLES.md (actor, title, perk, reason). Class rank is never stored:
it is read from the practice ledger (practice.py). Every function here RETURNS ops; the caller commits them with the
turn (records.apply). `guard` refuses AI requests that write these files directly.

bag(items, loot, resources) is the pure "gear in the bag" data: the hero's items grouped by use with a "what it does"
label per piece, drawn from the code systems that use it (needs sleeping gear + food, situation gear map, loot).

Tuning + text: data/loot.json. Twin: rust/src/items/loot.rs (data/loot_vectors.json). Self-check: `python -m rpgtui.items.loot`
(--regen rewrites the expected values).
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
from pathlib import Path

from . import charsheet
from ..core import clock, records, tools
from ..power import ladder, practice, skillfx
from ..world import needs
from ..core.engine_native import state_map
from ..core.store import P, write_atomic

D = json.loads((Path(__file__).parent.parent / "data" / "loot.json").read_text(encoding="utf-8"))
GEAR = json.loads((Path(__file__).parent.parent / "data" / "situation.json").read_text(encoding="utf-8"))["skills"]["gear"]   # by ladder tag
FILES = D["files"]
RAR = D["rarities"]


# ---------------------------------------------------------------- small helpers

def _read(root, rel: str) -> str:
    p = P(root) / rel
    return p.read_text(encoding="utf-8").replace("\r\n", "\n") if p.is_file() else ""


def _int(v) -> int | None:
    m = re.search(r"-?\d+", str(v if v is not None else ""))
    return int(m.group()) if m else None


def _fill(s: str, v: dict) -> str:
    for k, x in v.items():
        s = s.replace("{" + k + "}", str(x))
    return s


def _cut(v, n: int) -> str:
    return records._clean(v if v is not None else "")[:n]


def _sid(name) -> str:
    return practice.normalize_skill(str(name or ""))[0]


def _rows(text: str, need: str, col: str | None = None) -> list[dict]:
    """Rows of every table that has column `need` (and `col`), as {column: cell}."""
    lines, out = text.split("\n"), []
    for t in records.tables(text):
        if need in t["head"] and (col is None or col in t["head"]):
            for i in t["rows"]:
                c = dict(zip(t["head"], records._cells(lines[i])))
                if c.get(need):
                    out.append(c)
    return out


def _row_op(kind: str, values: dict, match: dict | None = None) -> dict:
    """A Records row op; value keys in sorted order so a new file's header is the same in both apps."""
    op = {"op": "row", "file": FILES[kind], "values": dict(sorted(values.items()))}
    if match:
        op["match"] = match
    return op


def hero(root) -> str:
    return practice.hero_id(P(root))


# ---------------------------------------------------------------- loot rows

def stats_cell(stats: list) -> str:
    return ", ".join(f"{k}+{n}" for k, n in stats)


def parse_stats(cell: str) -> list:
    out = []
    for part in (cell or "").split(","):
        m = re.fullmatch(r"\s*(.+?)\s*\+\s*(\d+)\s*", part)
        if m:
            out.append([m.group(1), int(m.group(2))])
    return out


def parse_mods(cell: str) -> tuple[list, str, str]:
    """A double-edged cell 'might+2, fatigue-20, addictive:med; text' -> ([[name, signed n]], addictive tier, text)."""
    head, _, text = (cell or "").partition(";")
    mods, tier = [], ""
    for part in head.split(","):
        m = re.fullmatch(r"\s*addictive\s*:\s*(\w+)\s*", part)
        if m:
            tier = m.group(1).lower()
            continue
        m = re.fullmatch(r"\s*(.+?)\s*([+-])\s*(\d+)\s*", part)
        if m and int(m.group(3)):
            mods.append([m.group(1), int(m.group(3)) * (1 if m.group(2) == "+" else -1)])
    return mods, tier, text.strip()


def mods_cell(mods: list, tier: str = "", text: str = "", lasts: int = 0) -> str:
    head = ", ".join([f"{k}{'+' if n > 0 else '-'}{abs(n)}" for k, n in mods] + ([f"addictive:{tier}"] if tier else [])
                     + ([f"lasts:{_unit(lasts)}"] if lasts else []))
    return head + ("; " + text if text else "")


def _mods_text(mods: list, tier: str = "", text: str = "", lasts: int = 0) -> str:
    """Bag / facts wording of a mods cell: 'might+2, fatigue-20, addictive (med), lasts 2h: text'."""
    t = ", ".join([f"{k}{'+' if n > 0 else '-'}{abs(n)}" for k, n in mods] + ([f"addictive ({tier})"] if tier else [])
                  + ([f"lasts {span(lasts)}"] if lasts else []))
    return t + (": " if t and text else "") + text


def minutes_of(v) -> int:
    """A consumable's duration '30m' / '2h' / '1d' / '90' / '2 hours' -> game minutes (0 = none or unreadable)."""
    m = re.fullmatch(r"\s*(\d+)\s*([a-z]*)\s*", str(v if v is not None else "").lower())
    mult = D["edge"]["units"].get(m.group(2)) if m else None
    return int(m.group(1)) * mult if mult else 0


def _unit(m: int) -> str:
    """Minutes as one compact unit for the cell: 1d / 2h / 30m."""
    return f"{m // 1440}d" if m % 1440 == 0 else f"{m // 60}h" if m % 60 == 0 else f"{m}m"


def span(m: int) -> str:
    """Minutes in words for the bag / CODE FACTS: '1d 2h 5m' (0 -> '0m'). ponytail: a 1440-minute day."""
    parts = [f"{n}{u}" for n, u in ((m // 1440, "d"), (m % 1440 // 60, "h"), (m % 60, "m")) if n]
    return " ".join(parts) or "0m"


def _lasts(cell: str) -> int:
    """The `lasts:2h` token of an effect cell -> minutes (0 = the boost ends at the next clock move)."""
    for part in (cell or "").partition(";")[0].split(","):
        m = re.fullmatch(r"\s*lasts\s*:\s*(.+?)\s*", part)
        if m:
            return minutes_of(m.group(1))
    return 0


E = D["edge"]


def _loot_row(c: dict, e: dict | None = None) -> dict:
    dur = re.fullmatch(r"\s*(\d+)\s*/\s*(\d+)\s*", c.get("durability", ""))
    r = c.get("rarity", "").strip().lower()
    e = e or {}
    pen, _, dtext = parse_mods(e.get("drawback", ""))
    eff, _, etext = parse_mods(e.get("effect", ""))
    side, tier, stext = parse_mods(e.get("side_effect", ""))
    curse = e.get("curse", "").strip()
    return {"item": c["item"], "rarity": r if r in RAR else RAR[0], "stats": parse_stats(c.get("stats", "")),
            "durability": [int(dur.group(1)), int(dur.group(2))] if dur else None,
            "upgrade": _int(c.get("upgrade")) or 0, "set": c.get("set", ""),
            "identified": c.get("identified", "yes").strip().lower() != "no", "lore": c.get("lore", ""),
            "drawback": pen, "drawback_text": dtext, "curse": "" if curse == "-" else curse,
            "effect": eff, "effect_text": etext, "side_effect": side, "side_text": stext, "addictive": tier,
            "lasts": _lasts(e.get("effect", ""))}


def loot_rows(root) -> dict:
    """{item name lowercase: loot row} from LOOT.md (the last row wins), its ## Double-edged row merged in."""
    text = _read(root, FILES["loot"])
    edge = {r["item"].lower(): r for r in _rows(text, "item", "side_effect")}
    return {r["item"].lower(): _loot_row(r, edge.get(r["item"].lower())) for r in _rows(text, "rarity")}


def clamp_stats(stats, rarity: str) -> tuple[list, bool]:
    """AI-proposed {stat: n} -> ([[stat id, n]] sorted by -n then name, clamped to the tier), changed?"""
    t = D["tiers"][rarity]
    got = {}
    for k, v in (stats or {}).items() if isinstance(stats, dict) else []:
        sid, n = _sid(k), _int(v)
        if sid and n:
            got[sid] = max(got.get(sid, n), n)
    out, total = [], 0
    for sid, n in sorted(got.items(), key=lambda x: (-x[1], x[0]))[:D["max_stats"]]:
        n = min(n, t["stat_max"], t["stat_total"] - total)
        if n > 0:
            out.append([sid, n])
            total += n
    return out, sorted(got.items(), key=lambda x: (-x[1], x[0])) != [tuple(x) for x in out]


def effective(row: dict, kind: str) -> list:
    """Stats with the +N upgrade added to the top stat (or the kind's stat). [] when broken."""
    if row["durability"] and row["durability"][0] <= 0:
        return []
    out = [list(x) for x in row["stats"]]
    if row["upgrade"]:
        tgt = out[0][0] if out else D["kind_stat"].get(kind, "")
        if tgt:
            hit = next((x for x in out if x[0] == tgt), None)
            if hit:
                hit[1] += row["upgrade"]
            else:
                out.append([tgt, row["upgrade"]])
    return out


def _carried(root) -> list[dict]:
    return charsheet.parse(P(root))["items"] if (P(root) / "CHARACTER.md").is_file() else []


def add(root, prop: dict) -> dict:
    """A new loot item the AI proposed: {name, kind, rarity, stats {stat: n}, set, identified, lore, qty}.
    -> {ops, item (the stored row), note} or {error}. Rarity defaults to common, stats clamp to the tier, durability
    is the tier's (durable kinds only). A name already on record only stacks (qty), its stats stay; a carried item
    without a record gets its record (no qty change)."""
    name = _cut(prop.get("name"), D["name_max"])
    if not name:
        return {"error": "loot: no name"}
    qty = max(1, _int(prop.get("qty")) or 1)
    carried = next((it for it in _carried(root) if it["item"].lower() == name.lower()), None)
    if name.lower() in loot_rows(root):
        if not carried:
            return {"error": f"loot: {name} is on record but not carried"}
        return {"ops": [{"op": "item", "name": carried["item"], "qty": qty}], "item": loot_rows(root)[name.lower()],
                "note": _fill(D["notes"]["stacked"], {"name": carried["item"]})}
    kind = str(prop.get("kind") or "").strip().lower()
    learn = None
    if isinstance(prop.get("learn"), dict):   # learning-items.md: a manual / skill book / chip / grimoire / legacy
        from ..power import learning
        learn = learning.on_loot(root, name, prop)
        if "error" in learn:
            return learn
        prop = {**prop, "rarity": learn["rarity"]}
        kind = learn["kind"]
    kind = carried["kind"] if carried else (kind if kind in charsheet.KINDS else "misc")
    what = []
    rarity = str(prop.get("rarity") or "").strip().lower()
    if rarity not in RAR:
        what.append(f"rarity {rarity or 'none'} -> {RAR[0]}")
        rarity = RAR[0]
    stats, changed = clamp_stats(prop.get("stats"), rarity)
    if changed:
        what.append(f"stats -> {stats_cell(stats) or 'none'} ({rarity} cap)")
    edge = _edge_vals(name, prop, rarity, stats, what)
    if "error" in edge:
        return edge
    dmax = skillfx.val(root, f"loot.tiers.{rarity}.durability", D["tiers"][rarity]["durability"]) if kind in D["durable_kinds"] else 0
    vals = {"item": name, "rarity": rarity, "stats": stats_cell(stats), "durability": f"{dmax}/{dmax}" if dmax else "-",
            "upgrade": "0", "set": _cut(prop.get("set"), D["name_max"]),
            "identified": "no" if prop.get("identified") is False else "yes", "lore": _cut(prop.get("lore"), D["lore_max"])}
    # a carried item without a record: record it, the bag already holds it
    ops = ([] if carried else [{"op": "item", "name": name, "qty": qty, "new": True, "kind": kind}]) + \
        [_row_op("loot", vals)]
    if edge["vals"]:   # double-edged-items.md: its own table in LOOT.md; Records makes it once (`create`)
        ops.append({**_row_op("loot", edge["vals"]), "create": E["head"]})
    note = _fill(D["notes"]["added"], {"name": name, "rarity": rarity}) + \
        (_fill(D["notes"]["clamped"], {"what": "; ".join(what)}) if what else "")
    kreq = str(prop.get("karma") or "").strip().lower()
    if kreq in _karma_gates():   # karma.md gates: an optional requirement word, its own small table (made once)
        ops.append({**_row_op("loot", {"item": name, "karma": kreq}), "create": D["karma_head"]})
    if learn:
        ops += learn["ops"]
        note += " " + learn["note"]
    return {"ops": ops, "item": _loot_row(vals, edge["vals"]), "note": note}


def _karma_gates() -> list[str]:
    from ..social import karma
    return [k for k, _ in karma.D["gates"]]


def karma_gate(root, item: str) -> str:
    """karma.md gates: the refusal when the hero's band misses the item's `karma` requirement; '' = allowed (no
    requirement, an unknown word, or a world without a karma word)."""
    low = str(item or "").strip().lower()
    req = next((r["karma"].strip().lower() for r in reversed(_rows(_read(root, FILES["loot"]), "karma"))
                if r.get("item", "").strip().lower() == low), "")
    from ..social import karma
    if not req or karma.allows(root, req):
        return ""
    st = karma.state(root)
    return _fill(D["notes"]["karma_gate"], {"name": str(item).strip(), "req": req, "word": st["word"],
                                             "band": f"{st['band']:+d}"})


def _signed(v) -> list:
    """AI-proposed {name: n} -> [[id, n]] sorted by id (needs keep their name; 0 / non-numbers left out)."""
    out = {}
    for k, x in (v or {}).items() if isinstance(v, dict) else []:
        key = str(k).strip().lower()
        sid = key if key in E["needs"] else _sid(k)
        n = _int(x)
        if sid and n:
            out[sid] = n
    return [[k, out[k]] for k in sorted(out)]


def _part(v, key: str) -> dict:
    """A double-edged proposal part: a dict, or a bare string = its text (curse: its breaking condition)."""
    if isinstance(v, dict):
        return v
    return {key: v} if isinstance(v, str) and v.strip() else ({key: ""} if v else {})


def _edge_vals(name: str, prop: dict, rarity: str, stats: list, what: list) -> dict:
    """double-edged-items.md (LOOT-08..10): drawback {stats, text}, curse {breaks} (or its text), effect {stats,
    text}, side_effect {stats, addictive, text} -> {vals (the ## Double-edged row, {} = none)} or {error}. Bonuses keep
    the tier caps; drawbacks and side effects are kept as proposed (sign-agnostic: always a cost), never dropped. A
    curse needs a real benefit and a way to break it (fair difficulty)."""
    dr, cu = _part(prop.get("drawback"), "text"), _part(prop.get("curse"), "breaks")
    ef, se = _part(prop.get("effect"), "text"), _part(prop.get("side_effect"), "text")
    pen = [[k, -abs(n)] for k, n in _signed(dr.get("stats"))]
    raw = _signed(ef.get("stats"))
    eff, ch = clamp_stats({k: n for k, n in raw if k not in E["needs"]}, rarity)
    if ch and raw:
        what.append(f"effect -> {stats_cell(eff) or 'none'} ({rarity} cap)")
    eff += [[k, -min(abs(n), E["relief_max"])] for k, n in raw if k in E["needs"]]
    side = [[k, abs(n) if k in E["needs"] else -abs(n)] for k, n in _signed(se.get("stats"))]
    tier = str(se.get("addictive") or "").strip().lower()
    if tier and tier not in E["tiers"]:
        what.append(f"addictive {tier} -> {E['tiers'][0]}")
        tier = E["tiers"][0]
    dur = ef.get("duration") or prop.get("duration")   # the consumable's own boost duration (game time)
    lasts = min(minutes_of(dur), E["lasts_max"])
    if dur and not minutes_of(dur):
        what.append(f"duration {_cut(dur, 20)} -> until the clock next moves")
    elif minutes_of(dur) > E["lasts_max"]:
        what.append(f"duration -> {_unit(lasts)} (max)")
    breaks = _cut(cu.get("breaks"), D["lore_max"]) if cu else ""
    if cu and not breaks:
        return {"error": f"loot: cursed {name} needs a way to break the curse (curse.breaks)"}
    if cu and not stats and not any(n > 0 for _, n in eff):
        return {"error": f"loot: cursed {name} needs a real benefit (stats at uncommon or higher, or an effect)"}
    cells = {"drawback": mods_cell(pen, "", _cut(dr.get("text"), D["lore_max"])), "curse": breaks,
             "effect": mods_cell(eff, "", _cut(ef.get("text"), D["lore_max"]), lasts),
             "side_effect": mods_cell(side, tier, _cut(se.get("text"), D["lore_max"]))}
    return {"vals": dict(sorted({"item": name, **cells}.items())) if any(cells.values()) else {}}


def _find(root, name: str):
    """(loot row, carried item or None) for a name, or (None, None)."""
    row = loot_rows(root).get(str(name or "").strip().lower())
    it = next((x for x in _carried(root) if row and x["item"].lower() == row["item"].lower()), None)
    return row, it


def _equipped_loot(root) -> list[tuple[dict, dict]]:
    rows = loot_rows(root)
    return [(rows[it["item"].lower()], it) for it in _carried(root)
            if it["slot"] != "pack" and it["item"].lower() in rows]


def wear(root, terms, n: int = 1) -> dict:
    """Durability -n on every worn loot piece the check used: an item named in `terms`, or one whose effective stats
    match a term's skill. -> {ops, note}."""
    sids = {_sid(t) for t in terms or []} - {""}
    low = {str(t).strip().lower() for t in terms or []}
    ops, notes = [], []
    for row, it in _equipped_loot(root):
        if not row["durability"] or row["durability"][0] <= 0:
            continue
        if it["item"].lower() not in low and not any(s in sids for s, _ in effective(row, it["kind"])):
            continue
        cur, mx = max(0, row["durability"][0] - max(0, n)), row["durability"][1]
        ops.append(_row_op("loot", {"durability": f"{cur}/{mx}"}, {"item": row["item"]}))
        notes.append(_fill(D["notes"]["broke" if cur == 0 else "worn"], {"name": row["item"], "cur": cur, "max": mx}))
    return {"ops": ops, "note": " ".join(notes)}


def repair(root, name: str) -> dict:
    """Durability back to max. -> {ops, points (restored), note} or {error}. Who pays is the caller's (economy)."""
    row, it = _find(root, name)
    if not it:
        return {"error": f"loot: {name} is not carried loot"}
    if not row["durability"] or row["durability"][0] >= row["durability"][1]:
        return {"error": f"loot: {row['item']} needs no repair"}
    cur, mx = row["durability"]
    return {"ops": [_row_op("loot", {"durability": f"{mx}/{mx}"}, {"item": row["item"]})], "points": mx - cur,
            "note": _fill(D["notes"]["repaired"], {"name": row["item"], "max": mx, "points": mx - cur})}


def upgrade(root, name: str) -> dict:
    """+1 upgrade, capped by the rarity tier. -> {ops, level, note} or {error}. Materials / price: the caller's."""
    row, it = _find(root, name)
    if not it:
        return {"error": f"loot: {name} is not carried loot"}
    if row["upgrade"] >= D["tiers"][row["rarity"]]["upgrade_max"]:
        return {"error": f"loot: {row['item']} is at its {row['rarity']} cap (+{row['upgrade']})"}
    if row["durability"] and row["durability"][0] <= 0:
        return {"error": f"loot: {row['item']} is broken: repair it first"}
    tgt = row["stats"][0][0] if row["stats"] else D["kind_stat"].get(it["kind"], "")
    if not tgt:
        return {"error": f"loot: {row['item']} has nothing to upgrade"}
    lv = row["upgrade"] + 1
    total = dict((k, v) for k, v in effective({**row, "upgrade": lv}, it["kind"]))[tgt]
    return {"ops": [_row_op("loot", {"upgrade": str(lv)}, {"item": row["item"]})], "level": lv,
            "note": _fill(D["notes"]["upgraded"], {"name": row["item"], "n": lv, "stat": tgt, "total": total})}


def identify(root, name: str) -> dict:
    """Reveal an unidentified item. -> {ops, note} (the note tells the AI what it is) or {error}."""
    row, it = _find(root, name)
    if not it:
        return {"error": f"loot: {name} is not carried loot"}
    if row["identified"]:
        return {"error": f"loot: {row['item']} is already identified"}
    what = ", ".join([row["rarity"]] + [f"+{n} {s}" for s, n in row["stats"]] + ([f"set {row['set']}"] if row["set"] else [])
                     + _edge_bits(row))
    return {"ops": [_row_op("loot", {"identified": "yes"}, {"item": row["item"]})],
            "note": _fill(D["notes"]["identified"], {"name": row["item"], "what": what})}


# ---------------------------------------------------------------- double-edged items + hero dependency

def _edge_bits(row: dict) -> list[str]:
    """The double-edged part of an item in words (identify note, CODE FACTS)."""
    out = [f"-{-n} {s}" for s, n in row["drawback"]]
    if row["drawback_text"]:
        out.append(f"price: {row['drawback_text']}")
    if row["curse"]:
        out.append(f"cursed (bound until {row['curse']})")
    if row["effect"] or row["effect_text"] or row["lasts"]:
        out.append("use: " + _mods_text(row["effect"], "", row["effect_text"], row["lasts"]))
    if row["side_effect"] or row["side_text"] or row["addictive"]:
        out.append("after: " + _mods_text(row["side_effect"], row["addictive"], row["side_text"]))
    return out


def bound(root, item: str) -> str:
    """The refusal when a worn item may not leave its slot (a curse, LOOT-09); '' = free to move."""
    row = loot_rows(root).get(str(item or "").strip().lower())
    if not row or not row["curse"]:
        return ""
    return _fill(D["notes"]["bound" if row["identified"] else "bound_hidden"], {"name": row["item"], "breaks": row["curse"]})


def uncurse(root, name: str) -> dict:
    """The fiction met the curse's breaking condition: the item is no longer bound (its drawback stays while worn)."""
    row, it = _find(root, name)
    if not it:
        return {"error": f"loot: {name} is not carried loot"}
    if not row["curse"]:
        return {"error": f"loot: {row['item']} carries no curse"}
    return {"ops": [_row_op("loot", {"curse": "-"}, {"item": row["item"]})],
            "note": _fill(D["notes"]["uncursed"], {"name": row["item"]})}


def active(root) -> list[dict]:
    """STATE `conditions` entries that carry numbers: 'Name (might+2 stealth-1)' -> [{name, mods [[stat, signed n]]}]."""
    root = P(root)
    st = state_map(root) if (root / "STATE.md").is_file() else {}
    out = []
    for part in st.get("conditions", "").split(","):
        m = re.fullmatch(r"\s*(.+?)\s*\(([^()]*)\)\s*", part)
        toks = m.group(2).split() if m else []
        mods = [re.fullmatch(r"([a-z0-9_-]+)([+-])(\d+)", t) for t in toks]
        if toks and all(mods):
            out.append({"name": m.group(1), "mods": [[x.group(1), int(x.group(3)) * (1 if x.group(2) == "+" else -1)]
                                                     for x in mods]})
    return out


def dependencies(root) -> list[dict]:
    """The hero's dependencies (RELATIONSHIPS.md ## Dependencies rows @protagonist -> target with a vice tier; the latest
    row per target wins). Craving is derived, never stored: turns since the row's turn (0 while the target is worn).
    -> [{source, target, level (0 = recovered), tier, stage, since, penalty}] sorted by target."""
    root = P(root)
    st = state_map(root) if (root / "STATE.md").is_file() else {}
    now, ids = _int(st.get("last_turn")) or 0, set(E["hero_ids"]) | {hero(root)}
    worn = {it["item"].lower() for it in _carried(root) if it["slot"] != "pack"}
    got = {}
    for r in _rows(_read(root, E["deps_file"]), "source", "type:strength"):
        m = re.search(r"\bvice\s*:\s*(low|med|high)\b", r.get("type:strength", "").lower())
        if r["source"].strip() in ids and m and r.get("target", "").strip():
            got[r["target"].strip().lower()] = (r, m.group(1))
    out, seen = [], _dep_seen(st)
    for key in sorted(got):
        r, t = got[key]
        since = 0 if key.removeprefix("item:") in worn else max(0, now - (_int(r.get("turn")) or 0))
        lv = max(0, E["tiers"].index(t) + 1 - since // E["recover_every"])
        stage = "recovered" if not lv else "sated" if since < E["craving_after"] else \
            "craving" if since < E["withdrawal_after"] else "withdrawal"
        # the needs warning floor (needs._effective): a stage costs only once CODE FACTS showed it on an earlier turn
        cur = STAGES.index(stage) if lv else 0
        k = charsheet.slug(r["target"])
        eff = needs._effective(cur, seen.get(k, (0, -1, 0)), now)
        out.append({"source": r["source"].strip(), "target": r["target"].strip(), "level": lv,
                    "tier": E["tiers"][lv - 1] if lv else "none", "stage": stage, "since": since, "key": k, "cur": cur,
                    "warned": STAGES[eff], "penalty": E["penalty"][STAGES[eff]][lv - 1] if lv else 0})
    return out


STAGES = ["sated", "craving", "withdrawal"]   # the warning-floor index of a dependency stage (recovered = 0)


def _dep_seen(st: dict) -> dict:
    """STATE `dep_seen`: key=stage@turn/prev per dependency (needs_seen's format and meaning)."""
    out = {}
    for part in st.get("dep_seen", "").split(","):
        m = re.fullmatch(r"\s*([a-z0-9-]+)\s*=\s*(\d+)\s*@\s*(-?\d+)\s*/\s*(\d+)\s*", part)
        if m:
            out[m.group(1)] = (int(m.group(2)), int(m.group(3)), int(m.group(4)))
    return out


def _write_state(root, rows: dict) -> None:
    """Patch STATE rows directly (code-owned, like needs._write)."""
    text = _read(root, "STATE.md")
    for k, v in rows.items():
        text = tools.patch_row(text, k, v)
    write_atomic(P(root) / "STATE.md", text)


def _announce_deps(root) -> list[dict]:
    """CODE FACTS now shows each dependency's stage: record it (STATE dep_seen, needs._announce's rule); penalties of a
    newly shown stage start on a later turn. -> the dependencies, read after the record."""
    root = P(root)
    if not (root / "STATE.md").is_file():
        return dependencies(root)
    st = state_map(root)
    now, seen = _int(st.get("last_turn")) or 0, _dep_seen(st)
    new = dict(seen)
    for d in dependencies(root):
        s = seen.get(d["key"], (0, -1, 0))
        if d["cur"] != s[0]:
            new[d["key"]] = (d["cur"], now, needs._effective(d["cur"], s, now))
    if new != seen:
        _write_state(root, {"dep_seen": ", ".join(f"{k}={a}@{t}/{p}" for k, (a, t, p) in sorted(new.items()))})
    return dependencies(root)


def settle(root, now: int) -> None:
    """double-edged-items.md: a used consumable's boost ends and its side effect lands once the clock reaches the end
    minute (STATE `pending_after` 'Item@end': use + its duration, or use + 1 = the next clock move when it has none).
    needs.tick / needs.sleep call this. Writes STATE directly, like the needs."""
    root = P(root)
    if not (root / "STATE.md").is_file():
        return
    st = state_map(root)
    keep, due = [], []
    for p in st.get("pending_after", "").split(","):
        name, _, m = p.strip().rpartition("@")
        if not name.strip():
            continue
        if (_int(m) or 0) <= now:
            due.append(name.strip())
        else:
            keep.append(p.strip())
    if not due:
        return
    rows, delta = loot_rows(root), {k: 0 for k in needs.NEEDS}
    conds = [c.strip() for c in st.get("conditions", "").split(",") if c.strip()]
    for name in due:
        conds = [c for c in conds if not c.lower().startswith(name.lower() + " (")]
        row = rows.get(name.lower())
        if not row:
            continue
        mods = [f"{k}{'+' if n > 0 else '-'}{abs(n)}" for k, n in row["side_effect"] if k not in delta]
        if mods:
            conds.append(f"After {row['item']} (" + " ".join(mods) + ")")
        for k, n in row["side_effect"]:
            if k in delta:
                delta[k] += n
    _write_state(root, {"conditions": ", ".join(conds), "pending_after": ", ".join(keep)})
    if any(delta.values()):
        v = needs.values(root)
        needs._write(root, {k: max(0, min(needs.SCALE, v[k] + delta[k])) for k in needs.NEEDS})


def vice(root, target: str, tier=None) -> dict:
    """A dose / an indulgence (the player chose it): the hero's dependency on `target` is (re)set to now. A dose while
    dependent raises the tier one step (tolerance), up to the top tier. -> {ops, level, note} or {error}."""
    target = _cut(target, D["name_max"])
    if not target:
        return {"error": "vice: no target"}
    t = str(tier or "").strip().lower()
    cur = next((d for d in dependencies(root) if d["target"].lower() == target.lower()), None)
    lv = E["tiers"].index(t) + 1 if t in E["tiers"] else 0
    if cur and cur["level"]:
        lv = max(lv, cur["level"] + 1)
    if not lv:
        return {"error": f"vice: no dependency on {target} yet: give a tier ({', '.join(E['tiers'])})"}
    name = E["tiers"][min(lv, len(E["tiers"])) - 1]
    op = {"op": "row", "file": E["deps_file"], "values": {"type:strength": f"[ vice:{name} ]"}, "create": E["deps_head"]}
    if cur:
        op["match"] = {"source": cur["source"], "target": cur["target"]}
    else:
        op["values"] = {"source": "@protagonist", "target": target, "type:strength": f"[ vice:{name} ]"}
    return {"ops": [op], "level": min(lv, len(E["tiers"])),
            "note": _fill(D["notes"]["vice"], {"target": cur["target"] if cur else target, "tier": name})}


def use(root, name: str) -> dict:
    """/use <item>: a carried consumable with a recorded effect (LOOT-10). qty -1; its stat mods become ONE STATE
    condition 'Item (might+2 stealth-1)' (replacing an older one of the same item; the AI removes it when it wears
    off); hunger / fatigue move at once (code-owned needs); addictive -> vice(). -> {ops, note} or {error}."""
    root = P(root)
    low = str(name or "").strip().lower()
    items = _carried(root)
    it = next((x for x in items if x["item"].lower() == low), None) or \
        next((x for x in items if low and low in x["item"].lower() and x["kind"] == "consumable"), None) or \
        next((x for x in items if low and low in x["item"].lower()), None)
    if it is None:
        return {"error": f"'{str(name or '').strip()}' is not carried"}
    kg = karma_gate(root, it["item"])
    if kg:
        return {"error": kg}
    from ..power import learning   # learning-items.md: /use on a skill book / rune learns it (a chip installs)
    lr = learning._mine(root, it["item"])
    if lr:
        return learning.install(root, {"item": it["item"]}) if lr[0]["form"] == "install" else             learning.study(root, {"item": it["item"]})
    row = loot_rows(root).get(it["item"].lower())
    if (it["kind"] or "").lower() != "consumable" or not row or not (
            row["effect"] or row["effect_text"] or row["lasts"] or row["side_effect"] or row["side_text"] or row["addictive"]):
        return {"error": f"'{it['item']}' has no recorded effect to use: use it in the story instead"}
    dep = next((d for d in dependencies(root) if d["target"].lower() == row["item"].lower()), None)
    tol = bool(dep and dep["level"] >= E["tolerance_from"])
    stat = [[k, n - 1 if tol and n > 0 else n] for k, n in row["effect"] if k not in E["needs"]]
    stat = [x for x in stat if x[1]]
    ops = [{"op": "item", "name": it["item"], "qty": -1, "why": "used (loot, code)"}]
    st = state_map(root) if (root / "STATE.md").is_file() else {}
    if row["side_effect"] or row["lasts"]:   # the boost ends at use + its duration (or the next clock move): settle
        pend = [p.strip() for p in st.get("pending_after", "").split(",") if p.strip() and
                p.strip().rpartition("@")[0].strip().lower() != row["item"].lower()]   # one entry per item: re-dose replaces
        end = clock.now(root) + max(row["lasts"], 1)
        ops.append({"op": "field", "file": "STATE.md", "key": "pending_after",
                    "value": ", ".join(pend + [f"{row['item']}@{end}"]), "why": "used (loot, code)"})
    if stat:
        keep = [p.strip() for p in st.get("conditions", "").split(",") if p.strip() and p.strip().lower() not in
                ("none", "-", "—") and not p.strip().lower().startswith(row["item"].lower() + " (")]
        entry = row["item"] + " (" + " ".join(f"{k}{'+' if n > 0 else '-'}{abs(n)}" for k, n in stat) + ")"
        ops.append({"op": "field", "file": "STATE.md", "key": "conditions", "value": ", ".join(keep + [entry]),
                    "why": "used (loot, code)"})
    delta = {k: 0 for k in E["needs"]}
    for k, n in row["effect"]:
        if k in delta:
            delta[k] += n
    if any(delta.values()) and (root / "STATE.md").is_file():
        v = needs.values(root)
        needs._write(root, {k: max(0, min(needs.SCALE, v[k] + delta[k])) for k in needs.NEEDS})
    what = "; ".join(x for x in [_mods_text(row["effect"], "", row["effect_text"], row["lasts"]),
                                 ("after: " + _mods_text(row["side_effect"], row["addictive"], row["side_text"]))
                                 if row["side_effect"] or row["side_text"] or row["addictive"] else ""] if x)
    note = _fill(D["notes"]["used"], {"name": row["item"], "what": what}) + (D["notes"]["tolerance"] if tol else "") + \
        (_fill(D["notes"]["lasts"], {"span": span(row["lasts"]), "after": D["notes"]["lasts_after"] if row["side_effect"]
                                     else ""}) if row["lasts"] else D["notes"]["after_later"] if row["side_effect"] else "")
    if row["addictive"]:
        v = vice(root, row["item"], row["addictive"])
        ops += v.get("ops") or []
        note += " " + v.get("note", v.get("error", ""))
    return {"ops": ops, "note": note}


# ---------------------------------------------------------------- classes

def _ledger(root) -> list[dict]:
    return practice.ledger_text(_read(root, practice.LEDGER))


def set_class(root, prop: dict, actor: str | None = None) -> dict:
    """The AI's archetype for an actor (the hero by default): {archetype, skills [..]}; skills are normalised against
    the sheet + ledger, deduplicated, skills_min..skills_max kept. One class per actor. -> {ops, note} or {error}."""
    root, cfg = P(root), D["class"]
    actor = actor or hero(root)
    arch = _cut(prop.get("archetype"), cfg["archetype_max"])
    if not arch:
        return {"error": "class: no archetype"}
    if any(r["actor"] == actor for r in _rows(_read(root, FILES["class"]), "archetype")):
        return {"error": f"class: {actor} already has a class"}
    known = [s["name"] for s in (charsheet.parse(root)["skills"] if actor == hero(root) and
                                 (root / "CHARACTER.md").is_file() else [])] + \
        [r["name"] for r in _ledger(root) if r["actor"] == actor]
    skills = []
    for s in prop.get("skills") or [] if isinstance(prop.get("skills"), list) else []:
        sid = practice.normalize_skill(str(s), known)[0]
        if sid and sid not in skills:
            skills.append(sid)
    skills = skills[:cfg["skills_max"]]
    if len(skills) < cfg["skills_min"]:
        return {"error": f"class: needs {cfg['skills_min']}-{cfg['skills_max']} distinct skills"}
    return {"ops": [_row_op("class", {"actor": actor, "archetype": arch, "skills": ", ".join(skills)})],
            "note": _fill(D["notes"]["class"], {"actor": actor, "archetype": arch, "skills": ", ".join(skills)})}


def class_of(root, actor: str | None = None) -> dict | None:
    """{actor, archetype, skills, sessions, rank, name, bonus, next [sessions, name] | None}; None = no class."""
    root = P(root)
    actor = actor or hero(root)
    row = next((r for r in reversed(_rows(_read(root, FILES["class"]), "archetype")) if r["actor"] == actor), None)
    if not row:
        return None
    skills = [s.strip() for s in row.get("skills", "").split(",") if s.strip()]
    sessions = sum(r["sessions"] for r in _ledger(root)
                   if r["actor"] == actor and practice.normalize_skill(r["skill"], skills)[0] in skills)
    ranks = D["class"]["ranks"]
    i = max(j for j, (need, _, _) in enumerate(ranks) if sessions >= need)
    return {"actor": actor, "archetype": row["archetype"], "skills": skills, "sessions": sessions, "rank": i,
            "name": ranks[i][1], "bonus": ranks[i][2], "next": ranks[i + 1][:2] if i + 1 < len(ranks) else None}


# ---------------------------------------------------------------- titles

def titles_of(root, actor: str | None = None) -> list[dict]:
    actor = actor or hero(root)
    return [r for r in _rows(_read(root, FILES["titles"]), "title") if r.get("actor") == actor]


def add_title(root, prop: dict, actor: str | None = None) -> dict:
    """An AI-earned epithet: {title, perk, reason}. Unknown perk -> default_perk. -> {ops, note} or {error}."""
    actor = actor or hero(root)
    title = _cut(prop.get("title"), D["name_max"])
    if not title:
        return {"error": "title: no title"}
    if any(r["title"].lower() == title.lower() for r in titles_of(root, actor)):
        return {"error": f"title: {actor} already holds {title}"}
    perk = str(prop.get("perk") or "").strip().lower()
    perk = perk if perk in D["titles"]["perks"] else D["titles"]["default_perk"]
    return {"ops": [_row_op("titles", {"actor": actor, "perk": perk, "reason": _cut(prop.get("reason"), D["lore_max"]),
                                       "title": title})],
            "note": _fill(D["notes"]["title"], {"actor": actor, "title": title})}


def _perk(p: str) -> dict:
    return D["titles"]["perks"].get(p) or D["titles"]["perks"][D["titles"]["default_perk"]]


# ---------------------------------------------------------------- check bonuses

def bonuses(root) -> list[dict]:
    """Every active bonus of the hero: [{from, stat, n}] — worn identified unbroken loot (+N), sets, class, titles."""
    root = P(root)
    out, sets = [], {}
    for row, it in _equipped_loot(root):
        if not row["identified"]:
            continue
        eff = effective(row, it["kind"])
        out += [{"from": row["item"], "stat": s, "n": n} for s, n in eff]
        if row["set"] and eff:
            sets.setdefault(row["set"], []).append(eff)
    for name, pieces in sorted(sets.items()):
        tot = {}
        for eff in pieces:
            for s, n in eff:
                tot[s] = tot.get(s, 0) + n
        b = D["set_bonus"][min(len(pieces), len(D["set_bonus"]) - 1)]
        if b:
            out.append({"from": f"{name} set ({len(pieces)})", "stat": min(tot, key=lambda s: (-tot[s], s)), "n": b})
    c = class_of(root)
    if c and c["bonus"]:
        # skill-ladder.md: a class skill also counts for its ladder tag (any skill carrying it)
        out += [{"from": f"{c['archetype']} ({c['name']})", "stat": s, "n": c["bonus"]}
                for s in dict.fromkeys(list(c["skills"]) + [x for x in map(ladder.canon, c["skills"]) if x])]
    seen = set()
    for t in titles_of(root):
        if t["perk"] in seen:
            continue
        seen.add(t["perk"])
        p = _perk(t["perk"])
        out += [{"from": t["title"], "stat": s, "n": p["bonus"]}   # + the perk's ladder tags (skill-ladder.md)
                for s in dict.fromkeys(list(p["skills"]) + D["skills"]["perk_tags"].get(t["perk"], []))]
    return out


def check_bonus(root, terms) -> dict:
    """The bonus for one check whose skill terms are `terms` (situation.skill_terms; add "attack" / "defense" for
    blows): each source counts once (its best match), the total is capped. -> {bonus, parts [text], capped}."""
    from ..social import situation   # lazy: situation -> cookfish -> ... ; a term's ladder tag (sheet skill -> primary tag)
    tags = {situation.term_tag(root, t) for t in terms or []} - {""}
    sids = ({_sid(t) for t in terms or []} | tags) - {""}
    best = {}
    for tag in sorted(tags):   # skill-ladder.md: the ladder's per-rank bonus, one source, inside bonus_cap
        lv = ladder.level(root, tag)
        if lv["bonus"] and lv["bonus"] > best.get(f"skill ({lv['skill']})", 0):
            best[f"skill ({lv['skill']})"] = lv["bonus"]
    for b in bonuses(root):
        if b["stat"] in sids and b["n"] > best.get(b["from"], 0):
            best[b["from"]] = b["n"]
    # double-edged-items.md: an active effect's plus counts like a source (inside the cap); every minus — worn
    # drawbacks (identified or not), an effect's after-cost, withdrawal — comes off OUTSIDE the cap, never dropped
    pen = {}
    for c in active(root):
        up = max([n for s, n in c["mods"] if s in sids and n > 0], default=0)
        if up > best.get(c["name"], 0):
            best[c["name"]] = up
        down = sum(-n for s, n in c["mods"] if s in sids and n < 0)
        if down:
            pen[c["name"]] = pen.get(c["name"], 0) + down
    for row, _ in _equipped_loot(root):
        down = sum(-n for s, n in row["drawback"] if s in sids)
        if down:
            pen[row["item"]] = pen.get(row["item"], 0) + down
    for d in dependencies(root):
        if d["penalty"]:
            k = f"{d['stage']} ({d['target']})"
            pen[k] = pen.get(k, 0) + d["penalty"]
    from ..power import mutations   # body-mutations.md: always worn; a gift is a source, a drawback / max instability bites
    mr = mutations.check_rows(root, sids)
    for k, n in mr["up"].items():
        if n > best.get(k, 0):
            best[k] = n
    for k, n in mr["down"].items():
        pen[k] = pen.get(k, 0) + n
    total = sum(best.values())
    return {"bonus": min(total, D["bonus_cap"]), "parts": [f"{k} +{n}" for k, n in best.items()],
            "capped": total > D["bonus_cap"], "penalty": sum(pen.values()),
            "penalty_parts": [f"{k} -{n}" for k, n in pen.items()]}


# ---------------------------------------------------------------- gear in the bag (pure)

def _coins(resources: str) -> list[dict]:
    out = []
    for k, v in needs._kv(resources or ""):
        if k in needs.D["money_words"] and v is not None:
            out.append({"name": k, "qty": v, "kind": "misc", "slot": "pack", "icon": "misc", "rarity": "",
                        "identified": True, "does": [D["does"]["coins"]]})
    return out


def boosts_left(root) -> dict:
    """{item lowercase: game minutes left} for the boosts still running (STATE pending_after end minute vs the clock)."""
    root = P(root)
    if not (root / "STATE.md").is_file():
        return {}
    st, now, out = state_map(root), clock.now(root), {}
    for p in st.get("pending_after", "").split(","):
        name, _, m = p.strip().rpartition("@")
        if name.strip() and (_int(m) or 0) > now:
            out[name.strip().lower()] = (_int(m) or 0) - now
    return out


def bag(items: list, loot: dict, resources: str = "", deps: list | None = None, left: dict | None = None) -> list[dict]:
    """The hero's items grouped by use: [{group, label, items [{name, qty, kind, slot, icon, rarity, identified,
    does [text]}]}] in D["groups"] order, empty groups left out. `items` = charsheet.parse()["items"], `loot` =
    loot_rows(), `resources` = STATE resources (coins), `deps` = dependencies() (a substance the hero depends on says
    so). The `does` labels come from the code systems that use the piece."""
    W, nd = D["does"], needs.D
    dep = {d["target"].lower().removeprefix("item:"): d for d in deps or [] if d["level"]}
    groups = {g: [] for g, _ in D["groups"]}
    for it in items:
        name, kind = it["item"], it["kind"]
        row = loot.get(name.lower())
        ident = not row or row["identified"]
        does = []
        camp = needs.gear_kinds([name])
        does += [_fill(W["camp"][k], {"fire_bonus": nd["fire_bonus"]}) for k in camp]
        tools = [sid for sid, words in sorted(GEAR.items()) if needs._has(name, words)]
        does += [_fill(W["tool"], {"skill": s}) for s in tools]
        food = needs._has(name, nd["food_words"])
        if food:
            size = "feast" if needs._has(name, nd["feast_words"]) else "snack" if needs._has(name, nd["snack_words"]) \
                else "meal"
            does.append(_fill(W["food"], {"n": nd["food_values"][size]}))
        if row and not ident:
            does.append(W["unidentified"])
        elif row:
            broken = row["durability"] and row["durability"][0] <= 0
            does.append(_fill(W["rarity"], {"rarity": row["rarity"]}))
            does += [_fill(W["stat"], {"n": n, "stat": s}) for s, n in effective({**row, "durability": None}, kind)]
            if row["upgrade"]:
                does.append(_fill(W["upgrade"], {"n": row["upgrade"]}))
            if broken:
                does.append(W["broken"])
            elif row["durability"]:
                does.append(_fill(W["durability"], {"cur": row["durability"][0], "max": row["durability"][1]}))
            if row["set"]:
                does.append(_fill(W["set"], {"set": row["set"]}))
            does += [_fill(W["minus"], {"n": -n, "stat": s}) for s, n in row["drawback"]]
            if row["drawback_text"]:
                does.append(_fill(W["drawback"], {"text": row["drawback_text"]}))
            if row["curse"]:
                does.append(_fill(W["cursed"], {"breaks": row["curse"]}))
            if row["effect"] or row["effect_text"] or row["lasts"]:
                does.append(_fill(W["use"], {"what": _mods_text(row["effect"], "", row["effect_text"], row["lasts"])}))
            if row["side_effect"] or row["side_text"] or row["addictive"]:
                does.append(_fill(W["after"], {"what": _mods_text(row["side_effect"], row["addictive"], row["side_text"])}))
        if name.lower() in (left or {}):   # a boost of this consumable is running
            does.append(_fill(W["active"], {"span": span(left[name.lower()])}))
        if name.lower() in dep:
            does.append(_fill(W["depends"], {"tier": dep[name.lower()]["tier"], "stage": dep[name.lower()]["stage"]}))
        if kind == "weapon":
            g = "weapons"
        elif kind in ("armor", "shield", "outfit"):
            g = "armour"
        elif food:
            g = "food"
        elif camp:
            g = "camp"
        elif kind == "tool" or tools:
            g = "tools"
        elif kind in ("trinket", "key") or (row and ident and RAR.index(row["rarity"]) >= D["valuable_rarity"]) or \
                needs._has(name, D["valuable_words"]):
            g = "valuables"
        elif needs._has(name, nd["money_words"]):   # after valuables: a Silver Ring is jewellery, a gold pouch is money
            g = "coins"
            does.append(W["coins"])
        else:
            g = "other"
        groups[g].append({"name": name if ident else f"unidentified {kind}", "qty": it["qty"], "kind": kind,
                          "slot": it["slot"], "icon": kind, "rarity": row["rarity"] if row and ident else "",
                          "identified": ident, "does": does})
    groups["coins"] += _coins(resources)
    return [{"group": g, "label": lab, "items": groups[g]} for g, lab in D["groups"] if groups[g]]


def bag_of(root) -> list[dict]:
    root = P(root)
    st = state_map(root) if (root / "STATE.md").is_file() else {}
    return bag(_carried(root), loot_rows(root), st.get("resources", ""), dependencies(root), boosts_left(root))


# ---------------------------------------------------------------- CODE FACTS + guard

def facts_lines(root) -> str:
    """The class / titles / carried-loot lines for CODE FACTS ('' when there is nothing)."""
    root, F = P(root), D["facts"]
    out = []
    c = class_of(root)
    if c:
        nxt = _fill(F["class_next"], {"name": c["next"][1], "at": c["next"][0]}) if c["next"] else ""
        out.append(_fill(F["class"], {"archetype": c["archetype"], "rank": c["name"], "sessions": c["sessions"],
                                      "skills": ", ".join(c["skills"]), "next": nxt,
                                      "bonus": _fill(F["class_bonus"], {"n": c["bonus"]}) if c["bonus"] else F["class_none"]}))
    ts = titles_of(root)
    if ts:
        out.append(_fill(F["titles"], {"list": "; ".join(
            f"{t['title']} ({_fill(_perk(t['perk'])['text'], {'n': _perk(t['perk'])['bonus']})})" for t in ts)}))
    rows, parts = loot_rows(root), []
    for it in _carried(root):
        row = rows.get(it["item"].lower())
        if not row:
            continue
        if not row["identified"]:   # LOOT-05: hidden from the hero; the GM still has to play its price (LOOT-08/09)
            eb = _edge_bits(row)
            parts.append(_fill(F["hidden"], {"name": row["item"]}) +
                         (_fill(F["edge_hidden"], {"bits": ", ".join(eb)}) if eb else ""))
            continue
        bits = [row["rarity"]] + [f"+{n} {s}" for s, n in effective({**row, "durability": None}, it["kind"])]
        if row["upgrade"]:
            bits.append(f"upgraded +{row['upgrade']}")
        if row["durability"]:
            bits.append("broken" if row["durability"][0] <= 0 else f"{row['durability'][0]}/{row['durability'][1]}")
        if row["set"]:
            bits.append(f"set {row['set']}")
        bits += _edge_bits(row)
        if it["slot"] != "pack":
            bits.append(f"worn ({it['slot']})")
        parts.append(f"{row['item']} ({', '.join(bits)})")
    if parts:
        out.append(_fill(F["loot"], {"list": "; ".join(parts)}))
    act, left = active(root), boosts_left(root)
    if act:
        out.append(_fill(F["active"], {"list": "; ".join(
            c["name"] + " (" + " ".join(f"{s}{'+' if n > 0 else '-'}{abs(n)}" for s, n in c["mods"]) + ")" +
            (_fill(F["left"], {"span": span(left[c["name"].lower()])}) if c["name"].lower() in left else "")
            for c in act)}))
    deps = [d for d in _announce_deps(root) if d["level"]]   # showing a stage here IS its warning (needs' floor)
    if deps:
        out.append(_fill(F["dependency"], {"list": "; ".join(_fill(F["dep_item"], {
            "target": d["target"], "tier": d["tier"], "stage": d["stage"],
            "pen": f", -{d['penalty']} on every check" if d["penalty"] else "", "every": E["recover_every"]}) for d in deps)}))
        out += [_fill(F["dep_warning"], {"target": d["target"], "stage": d["stage"],
                                         "n": E["penalty"][d["stage"]][d["level"] - 1]})
                for d in deps if d["cur"] > STAGES.index(d["warned"])]
    return "\n".join(out)


def guard(changes: list) -> list[list]:
    """AI change requests Records must refuse: any direct write of LOOT.md / CLASS.md / TITLES.md (code keeps them).
    -> [[request json, why]] (Records' rejected format)."""
    own = {f.lower() for f in FILES.values()}
    out = []
    for c in changes or []:
        if isinstance(c, dict):
            f = str(c.get("file") or "").replace("\\", "/").strip().lstrip("/")
            if f.lower() in own:
                out.append([json.dumps(c, ensure_ascii=False, sort_keys=True),
                            f"{f} is kept by code (loot): propose loot / class / titles, the app stores them"])
    return out


# ---------------------------------------------------------------- self-check (parity vectors)

VEC = Path(__file__).parent.parent / "data" / "loot_vectors.json"


def _scenario(v: dict) -> dict:
    """Run the vectors' save scenario on a plain folder; every step's result + the files, for the Rust twin."""
    got = {"steps": []}
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        for n, t in v["files"].items():
            (root / n).write_bytes(t.encode("utf-8"))
        for s in v["steps"]:
            a = s.get("args", {})
            fn = s["fn"]
            if fn == "add":
                r = add(root, a)
            elif fn == "wear":
                r = wear(root, a["terms"], a.get("n", 1))
            elif fn in ("repair", "upgrade", "identify"):
                r = globals()[fn](root, a["name"])
            elif fn == "set_class":
                r = set_class(root, a)
            elif fn == "add_title":
                r = add_title(root, a)
            elif fn == "ops":      # raw Records ops (e.g. equip) between steps
                r = {"ops": a["ops"]}
            elif fn == "check_bonus":
                r = check_bonus(root, a["terms"])
            elif fn == "class_of":
                r = class_of(root)
            elif fn == "bag":
                r = bag_of(root)
            elif fn == "facts":
                r = facts_lines(root)
            elif fn == "guard":
                r = guard(a["changes"])
            elif fn == "use":
                r = use(root, a["name"])
            elif fn == "uncurse":
                r = uncurse(root, a["name"])
            elif fn == "vice":
                r = vice(root, a["target"], a.get("tier"))
            elif fn == "dependencies":
                r = dependencies(root)
            elif fn == "equip":   # the app's equip (charsheet) refuses to move a worn cursed piece
                try:
                    r = {"line": charsheet.equip(root, a["item"], a["slot"])}
                except ValueError as e:
                    r = {"error": str(e)}
            elif fn == "tick":   # the clock moves: a used consumable's boost ends at its duration, its side effect lands
                t0 = clock.now(root)   # the clock moves (a plain folder's minute = absolute_day + world_date HH:MM)
                t1 = t0 + a["minutes"]
                _write_state(root, {"absolute_day": str(t1 // 1440), "world_date": f"Day {t1 // 1440} {t1 % 1440 // 60:02d}:{t1 % 60:02d}"})
                r = {"now": clock.now(root), **needs.tick(root, t0, t1)}
            elif fn == "set_turn":   # time passes (craving / recovery are derived from turns)
                (root / "STATE.md").write_bytes(re.sub(r"\| last_turn \| T\d+ \|", f"| last_turn | {a['turn']} |",
                                                       _read(root, "STATE.md")).encode("utf-8"))
                r = None
            else:
                raise ValueError(fn)
            if isinstance(r, dict) and r.get("ops"):
                rep = records.apply(root, r["ops"], {})
                assert not rep["rejected"], (fn, rep["rejected"])
            got["steps"].append(r)
        got["files"] = {f: _read(root, f) for f in ("CHARACTER.md", *FILES.values(), "STATE.md", E["deps_file"])}
    return json.loads(json.dumps(got))


def _two_finds() -> int:
    """Two cursed finds proposed in one turn (ops collected first, one Records apply) on a LOOT.md without the table."""
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / "CHARACTER.md").write_text("## Equipment\n| item | kind | slot | qty | note |\n|---|---|---|---|---|\n",
                                           encoding="utf-8")
        (root / "LOOT.md").write_text("# LOOT\n\n| durability | identified | item | lore | rarity | set | stats | upgrade "
                                      "| turn |\n|---|---|---|---|---|---|---|---|---|\n", encoding="utf-8")
        ops = []
        for n in ("Red Blade", "Grey Blade"):
            ops += add(root, {"name": n, "kind": "weapon", "rarity": "rare", "stats": {"attack": 1},
                              "curse": "break it at the altar"})["ops"]
        assert not records.apply(root, ops, {})["rejected"]
        return _read(root, "LOOT.md").count("## Double-edged")


def check(regen: bool = False) -> None:
    v = json.loads(VEC.read_text(encoding="utf-8"))
    for c in v["clamp"]:
        got = list(clamp_stats(c["stats"], c["rarity"]))
        if regen:
            c["want"] = got
        assert json.loads(json.dumps(got)) == c["want"], (c, got)
    assert parse_stats(stats_cell([["archery", 2], ["stealth", 1]])) == [["archery", 2], ["stealth", 1]]
    assert _two_finds() == 1, "two double-edged finds in one turn on an old save: ONE ## Double-edged table"
    got = _scenario(v)
    if regen:
        v["want"] = got
        VEC.write_text(json.dumps(v, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print("loot vectors regenerated")
        return
    for i, (s, w) in enumerate(zip(got["steps"], v["want"]["steps"])):
        assert s == w, (i, v["steps"][i]["fn"], s, w)
    assert got == v["want"]
    # the floors the vectors must keep showing
    errs = [s for s in got["steps"] if isinstance(s, dict) and s.get("error")]
    assert len(errs) >= 3, "duplicate class / title and over-cap upgrade are refused"
    assert all(s["bonus"] <= D["bonus_cap"] for s, st in zip(got["steps"], v["steps"]) if st["fn"] == "check_bonus")
    print(f"loot check ok ({len(v['steps'])} steps, {len(v['clamp'])} clamp cases)")


if __name__ == "__main__":
    from rpgtui.items import loot as _l   # one module instance (store.VPath identity)
    _l.check("--regen" in sys.argv)
