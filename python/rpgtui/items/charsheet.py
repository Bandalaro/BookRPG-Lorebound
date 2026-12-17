"""charsheet.py — inventory + skill-tree save format: parse the sheet, derive a tree for old saves,
and write app-side equip changes (docs/features/inventory-and-skill-tree.md, "Save format v-next" +
"App-side equipping"). Rust twin: rust/src/items/charsheet.rs; both pinned by data/charsheet_vectors.json.

The app writes ONLY equip changes: the `slot` column of CHARACTER.md's item table (an old 2-column
table is upgraded to the 5-column form in place, every other line byte-identical) and the STATE
`equipped` mirror row. Provenance is not written into the files; equip() returns the one change line
the engine prefixes to the next player message.

Check: python -m rpgtui.items.charsheet          (--regen rewrites the expected values in the vectors)
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from pathlib import Path

from ..core.engine_native import _cells, _is_sep, parse_tables, state_map
from ..art.looks import split_sections
from ..core.store import P, derive, is_save, write_atomic

SLOTS = ["main-hand", "off-hand", "both-hands", "body", "armor", "head", "accessory"]  # equipped slots
ALL_SLOTS = SLOTS + ["pack"]     # body = outfit / clothes; armor = worn OVER body (both may be filled)
KINDS = {"weapon", "armor", "outfit", "shield", "tool", "consumable", "trinket", "key", "misc"}
DEFAULT_COSTS = {"skill": [2, 2], "attribute": [6, 4], "specialization": [3, 3],
                 "ability_tiers": [4, 8, 14, 22]}
MAX_RATING = 5  # attributes / skills are 0-5; abilities cap at len(ability_tiers)
_BRANCHES = (("attributes", "attr", "Attributes", "attribute"),
             ("skills", "sk", "Skills", "skill"),
             ("abilities", "ab", "Abilities", "ability"))


def _read(p: Path) -> str:
    try:
        return p.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def _int(s, default):
    m = re.search(r"\d+", s or "")
    return int(m.group()) if m else default


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def _vals(row: dict) -> list[str]:
    return [v for k, v in row.items() if k != "_row"]


def _fields(rows: list[dict]) -> dict[str, str]:
    """first-wins `| field | value |` map, keyed by the lowercased first cell."""
    out: dict[str, str] = {}
    for r in rows:
        v = _vals(r)
        if len(v) >= 2 and v[0].lower() not in out:
            out[v[0].lower()] = v[1]
    return out


def _get(cells: list[str], i: int) -> str:
    return cells[i] if 0 <= i < len(cells) else ""


def _item_tables(lines: list[str]) -> list[dict]:
    """Item tables (a header with an `item` column) inside `## Equipment...` sections."""
    out, in_eq, i, n = [], False, 0, len(lines)
    while i < n:
        s = lines[i].rstrip("\r")
        if s.startswith("## "):
            in_eq = s[3:].strip().lower().startswith("equipment")
            i += 1
            continue
        if not (in_eq and s.strip().startswith("|")):
            i += 1
            continue
        j = i
        while j < n and lines[j].strip().startswith("|"):
            j += 1
        cols = [c.lower() for c in _cells(lines[i])]
        if "item" in cols:
            ii = cols.index("item")
            sep = i + 1 if i + 1 < j and _is_sep(lines[i + 1]) else None
            rows = [k for k in range(i + 1, j) if not _is_sep(lines[k]) and _get(_cells(lines[k]), ii)]
            out.append({"hdr": i, "sep": sep, "cols": cols, "rows": rows})
        i = j
    return out


def _item(cols: list[str], cells: list[str]) -> dict:
    g = lambda k: _get(cells, cols.index(k)) if k in cols else ""
    kind, slot = g("kind").lower(), g("slot").lower()
    return {"item": g("item"), "kind": kind if kind in KINDS else "misc",
            "slot": slot if slot in ALL_SLOTS else "pack", "qty": _int(g("qty"), 1), "note": g("note")}


def _kv_list(s: str, sep: str) -> list[tuple[str, str]]:
    out = []
    for part in s.split(sep):
        k, _, v = part.partition("=")
        if k.strip():
            out.append((k.strip(), v.strip()))
    return out


def _equipped(items: list[dict], slots: list[str]) -> dict[str, str]:
    eq = {s: "" for s in SLOTS}
    for it, s in zip(items, slots):
        if s != "pack" and not eq[s]:
            eq[s] = it["item"]
    return eq


def _costs(campaign: str) -> dict:
    c = {k: list(v) for k, v in DEFAULT_COSTS.items()}
    s = _fields(parse_tables(campaign)).get("advancement_costs", "")
    for k in ("skill", "attribute", "specialization"):
        m = re.search(r"\b" + k + r'\s*=\s*"?\s*(\d+)\s*\+\s*(\d+)\s*\*?\s*r', s)
        if m:
            c[k] = [int(m.group(1)), int(m.group(2))]
    m = re.search(r"\bability_tiers\s*=\s*\[([0-9,\s]*)\]", s)
    if m:
        tiers = [int(x) for x in m.group(1).split(",") if x.strip()]
        if tiers:
            c["ability_tiers"] = tiers
    return c


def cost(costs: dict, kind: str, tier: int):
    """DP to reach `tier` (resolution §6: a + b*r for the new rating r; ability rank N = tiers[N-1])."""
    if kind == "ability":
        t = costs["ability_tiers"]
        return t[tier - 1] if 1 <= tier <= len(t) else None
    if kind in ("skill", "attribute", "specialization"):
        a, b = costs[kind]
        return a + b * tier
    return None


def _requires(s: str) -> list:
    out = []
    for part in s.split(","):
        p = part.strip()
        if not p or p.lower() in ("-", "none"):
            continue
        rid, ge, n = p.partition(">=")
        out.append([rid.strip(), _int(n, None) if ge else None])
    return out


def _node(node, name, branch, kind, tier, requires, cost_dp, status, desc, since) -> dict:
    return {"node": node, "name": name, "branch": branch, "kind": kind, "tier": tier,
            "requires": requires, "cost_dp": cost_dp, "status": status, "desc": desc, "since": since}


def _derive(sheet: dict) -> list[dict]:
    out, c = [], sheet["costs"]
    for key, pre, branch, kind in _BRANCHES:
        for e in sheet[key]:
            nid, r = f"{pre}:{slug(e['name'])}", e["rating"]
            out.append(_node(nid, e["name"], branch, kind, r, [], cost(c, kind, r) or 0, "owned",
                             e["desc"], ""))
            nxt = cost(c, kind, r + 1)
            if nxt is not None and (kind == "ability" or r < MAX_RATING):
                out.append(_node(f"{nid}@{r + 1}", f"{e['name']} {r + 1}", branch, kind, r + 1,
                                 [[nid, None]], nxt, "available", "", ""))
    return out


def parse(campaign_dir) -> dict:
    d = P(campaign_dir)
    return parse_text(*(_read(d / n) for n in ("CHARACTER.md", "STATE.md", "CAMPAIGN.md")))


def parse_text(ch: str, st: str, cp: str) -> dict:
    """parse() over the CHARACTER / STATE / CAMPAIGN text already in hand (st "" = the sheet alone: worldpack.claim).
    Twin: rust charsheet::parse_text."""
    secs = split_sections(ch)

    def rows(prefix: str, key: str) -> list[dict]:
        return [r for h, b in secs if h.lower().startswith(prefix)
                for r in parse_tables(b) if r.get(key)]

    state = _fields(parse_tables(st))
    lines = ch.split("\n")
    items, has_slot = [], False
    for t in _item_tables(lines):
        has_slot = has_slot or "slot" in t["cols"]
        items += [_item(t["cols"], _cells(lines[i])) for i in t["rows"]]
    state_eq = {k.lower(): v for k, v in _kv_list(state.get("equipped", ""), ";") if v}
    source = "character" if has_slot else "none"
    if not has_slot and state_eq:  # old table + a STATE mirror: the mirror says what is in hand
        source = "state"
        for s, name in state_eq.items():
            it = next((x for x in items if x["item"].lower() == name.lower() and x["slot"] == "pack"), None)
            if it and s in SLOTS:
                it["slot"] = s
    equipped = _equipped(items, [it["slot"] for it in items])
    mirror_ok = True
    if has_slot and "equipped" in state:
        mirror_ok = {k: v.lower() for k, v in state_eq.items()} == \
                    {k: v.lower() for k, v in equipped.items() if v}

    if "resources" in state:
        resources = [{"name": k, "amount": v} for k, v in _kv_list(state["resources"], ",")]
    else:
        resources = [{"name": r["resource"], "amount": r.get("amount", "")}
                     for r in rows("equipment", "resource")]

    def stats(prefix, key, rating_keys):
        return [{"name": r[key], "rating": _int(next((r[k] for k in rating_keys if r.get(k)), ""), 0),
                 "desc": r.get("desc", "")} for r in rows(prefix, key)]

    dp = _int(state.get("dp"), None)
    if dp is None:
        prog = _fields([r for h, b in secs if h.lower().startswith("progression") for r in parse_tables(b)])
        dp = _int(prog.get("dp"), 0)
    sheet = {
        "items": items, "resources": resources, "equipped": equipped,
        "equipped_source": source, "mirror_ok": mirror_ok,
        "attributes": stats("attributes", "attribute", ("rating",)),
        "skills": stats("skills", "skill", ("rating",)),
        "abilities": stats("abilities", "ability", ("rank", "rating")),
        "dp": dp, "costs": _costs(cp),
    }
    tree = [_node(r["node"], r.get("name") or r["node"], r.get("branch", ""), r.get("kind", "").lower(),
                  _int(r.get("tier"), 0), _requires(r.get("requires", "")), _int(r.get("cost_dp"), 0),
                  (r.get("status") or "locked").lower(), r.get("desc", ""), r.get("since", ""))
            for r in rows("skill tree", "node")]
    sheet["tree_derived"] = not tree
    sheet["tree"] = tree or _derive(sheet)
    return sheet


def equipped_row(campaign_dir) -> dict | None:
    """What the hero wears, for the figure renderer (npckit `equip`): STATE.md's `equipped` row as written,
    slot -> item, "" = empty (an old row without `armor=` stays without it: npckit reads a missing slot as
    unknown); no row -> CHARACTER.md's slot column when it has one; else None (nothing known)."""
    d = P(campaign_dir)
    row = state_map(d).get("equipped")
    if row is not None:
        return {k.lower(): v for k, v in _kv_list(row, ";")}
    sh = parse(d)
    return dict(sh["equipped"]) if sh["equipped_source"] == "character" else None


# ---------------------------------------------------------------- tree helpers

def _level(sheet: dict, ref: str):
    base = ref.lower().partition("@")[0]
    pre, _, name = base.partition(":")
    best = None
    table = {"attr": "attributes", "sk": "skills", "ab": "abilities"}.get(pre)
    for e in sheet[table] if table else []:
        if slug(e["name"]) == name:
            best = e["rating"] if best is None else max(best, e["rating"])
    for n in sheet["tree"]:
        if n["status"] == "owned" and n["node"].lower().partition("@")[0] == base:
            best = n["tier"] if best is None else max(best, n["tier"])
    return best


def requirement_status(sheet: dict, node: dict) -> list:
    """[((id, min), met)] — `id@N` without `>=` needs tier N of id."""
    out = []
    for rid, mn in node["requires"]:
        need = mn if mn is not None else _int(rid.partition("@")[2], None)
        lvl = _level(sheet, rid)
        out.append(((rid, mn), lvl is not None and (need is None or lvl >= need)))
    return out


def affordable(sheet: dict, node: dict) -> bool:
    return (node["status"] != "owned" and node["cost_dp"] <= sheet["dp"]
            and all(met for _, met in requirement_status(sheet, node)))


# ---------------------------------------------------------------- equip (the only app write)

def _keep_cr(old: str, new: str) -> str:
    return new + "\r" if old.endswith("\r") else new


def _row(cells: list[str]) -> str:
    return "|" + "|".join(f" {c} " if c else " " for c in cells) + "|"


def _write_character(text: str, items: list[dict], new: list[str]) -> str:
    lines, k = text.split("\n"), 0
    for t in _item_tables(lines):
        cols = t["cols"]
        if "slot" in cols:
            si = cols.index("slot")
            for i in t["rows"]:
                if new[k] != items[k]["slot"]:
                    c = _cells(lines[i])
                    c += [""] * (si + 1 - len(c))
                    c[si] = new[k]
                    lines[i] = _keep_cr(lines[i], _row(c))
                k += 1
        else:  # upgrade the old `| item | note |` table to the 5-column form
            lines[t["hdr"]] = _keep_cr(lines[t["hdr"]], "| item | kind | slot | qty | note |")
            if t["sep"] is not None:
                lines[t["sep"]] = _keep_cr(lines[t["sep"]], "|---|---|---|---|---|")
            for i in t["rows"]:
                it = items[k]
                lines[i] = _keep_cr(lines[i], _row([it["item"], it["kind"], new[k], str(it["qty"]), it["note"]]))
                k += 1
    return "\n".join(lines)


def _state_value(eq: dict) -> str:
    parts = [f"main-hand={eq['main-hand']}", f"off-hand={eq['off-hand']}"]
    if eq["both-hands"]:
        parts.append(f"both-hands={eq['both-hands']}")
    return "; ".join(parts + [f"{s}={eq[s]}" for s in ("body", "armor", "head", "accessory")])


def _write_state(text: str, value: str) -> str:
    lines, row = text.split("\n"), f"| equipped | {value} |"

    def key(l: str):
        s = l.strip()
        return _cells(s)[0].lower() if s.startswith("|") else None

    keys = [key(l) for l in lines]
    if "equipped" in keys:
        i = keys.index("equipped")
        lines[i] = _keep_cr(lines[i], row)
    else:
        at = next((keys.index(a) for a in ("resources", "dp") if a in keys), None)
        if at is None:
            at = max((i for i, k in enumerate(keys) if k is not None), default=len(lines) - 1)
        lines.insert(at + 1, _keep_cr(lines[at] if lines else "", row))
    return "\n".join(lines)


def _atomic(p: Path, text: str) -> None:
    write_atomic(p, text)   # disk: temp + replace; game.db: one transaction


def equip(campaign_dir, item: str, slot: str) -> str:
    """Move `item` to `slot` (or "pack" to unequip). Returns the change line; ValueError on a bad move."""
    d, slot = P(campaign_dir), slot.strip().lower()
    if slot not in ALL_SLOTS:
        raise ValueError(f"unknown slot: {slot}")
    sheet = parse(d)
    items = sheet["items"]
    idx = next((i for i, it in enumerate(items) if it["item"].lower() == item.strip().lower()), None)
    if idx is None:
        raise ValueError(f"no such item: {item.strip()}")
    if items[idx]["slot"] == slot:
        raise ValueError(f"already in {slot}: {items[idx]['item']}")
    clear = {"both-hands": {"main-hand", "off-hand", "both-hands"},
             "main-hand": {"main-hand", "both-hands"},
             "off-hand": {"off-hand", "both-hands"},
             "pack": set()}.get(slot, {slot})
    new = ["pack" if i != idx and it["slot"] in clear else it["slot"] for i, it in enumerate(items)]
    new[idx] = slot
    from . import loot   # lazy: loot imports charsheet. double-edged-items.md LOOT-09: a worn cursed piece stays put
    for i, it in enumerate(items):
        why = loot.bound(d, it["item"]) if it["slot"] != "pack" and new[i] != it["slot"] else ""
        if why:
            raise ValueError(why)
    kg = loot.karma_gate(d, items[idx]["item"]) if slot != "pack" else ""   # karma.md gates: holy / demonic gear
    if kg:
        raise ValueError(kg)
    before, after = sheet["equipped"], _equipped(items, new)
    changes = [f"{s}: {before[s] or 'empty'} -> {after[s] or 'empty'}" for s in SLOTS if before[s] != after[s]]
    _atomic(d / "CHARACTER.md", _write_character(_read(d / "CHARACTER.md"), items, new))
    if (d / "STATE.md").is_file():
        _atomic(d / "STATE.md", _write_state(_read(d / "STATE.md"), _state_value(after)))
    if is_save(d):
        derive(d.save)   # the character window reads the typed view
    return "[app: equipment changed outside the story — " + "; ".join(changes) + "]"


# ---------------------------------------------------------------- check

VECTORS = Path(__file__).parent.parent / "data" / "charsheet_vectors.json"


def _fixture_dir(root: Path, files: dict) -> Path:
    for n, t in files.items():
        (root / n).write_bytes(t.encode("utf-8"))
    return root


def run_vectors(v: dict, regen: bool = False) -> int:
    n = 0
    for case in v["parse"]:
        with tempfile.TemporaryDirectory() as td:
            sh = parse(_fixture_dir(Path(td), v["fixtures"][case["fixture"]]))
        got = json.loads(json.dumps(sh))
        if regen:
            case["sheet"] = got
        assert got == case["sheet"], f"parse {case['fixture']}: {json.dumps(got)}"
        for r in case.get("reqs", []):
            node = next(x for x in sh["tree"] if x["node"] == r["node"])
            st = [[i, m, met] for (i, m), met in requirement_status(sh, node)]
            af = affordable(sh, node)
            if regen:
                r["status"], r["affordable"] = st, af
            assert (st, af) == (r["status"], r["affordable"]), f"reqs {r['node']}: {st} {af}"
        n += 1
    for case in v["equip"]:
        with tempfile.TemporaryDirectory() as td:
            d = _fixture_dir(Path(td), v["fixtures"][case["fixture"]])
            try:
                got = {"ok": True, "line": equip(d, case["item"], case["slot"]),
                       "files": {f: _read(d / f) for f in ("CHARACTER.md", "STATE.md") if (d / f).exists()}}
            except ValueError as e:
                got = {"ok": False, "error": str(e)}
            assert not list(Path(td).glob("*.tmp")), "temp file left behind"
        if regen:
            case["want"] = got
        assert got == case["want"], f"equip {case}: {json.dumps(got)}"
        n += 1
    return n


def _smoke() -> int:
    root = Path.home() / ".rpgtui" / "games"
    n = 0
    for g in sorted(root.glob("*/CHARACTER.md")) if root.is_dir() else []:
        sh = parse(g.parent)  # read-only
        assert sh["tree"], g
        n += 1
        print(f"  smoke {g.parent.name}: {len(sh['items'])} items, eq={sh['equipped_source']}, "
              f"{len(sh['tree'])} nodes (derived={sh['tree_derived']}), dp={sh['dp']}")
    return n


if __name__ == "__main__":
    regen = "--regen" in sys.argv
    v = json.loads(VECTORS.read_text(encoding="utf-8"))
    n = run_vectors(v, regen)
    with tempfile.TemporaryDirectory() as td:     # the figure renderer's view: the STATE row as written
        d = _fixture_dir(Path(td), v["fixtures"]["new"])
        assert equipped_row(d) == {"main-hand": "silver letter-opener", "off-hand": "reading lens",
                                   "body": "greyweave coat", "head": "", "accessory": ""}   # old row: no armor key
        equip(d, "greyweave coat", "armor")
        assert equipped_row(d)["armor"] == "greyweave coat" and equipped_row(d)["body"] == ""
    with tempfile.TemporaryDirectory() as td:     # no STATE row: CHARACTER's slot column
        d = _fixture_dir(Path(td), v["fixtures"]["nostate"])
        assert equipped_row(d) == parse(d)["equipped"] and equipped_row(d)["both-hands"] == "maul"
        (d / "CHARACTER.md").write_text("# CHARACTER\n", encoding="utf-8")
        assert equipped_row(d) is None
    if regen:
        VECTORS.write_text(json.dumps(v, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"charsheet: {n} vector cases ok; {_smoke()} real saves parsed (read-only)")
