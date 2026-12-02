"""Era world genesis (docs/features/era-world.md, code-clock.md Part 2): the AI fills an era template's slots as JSON,
code validates it, stores the place tree / offices / services, fills far-place stubs on first visit and keeps prices
fair. Templates + prompt text: data/eras.json. Twin: rust/src/world/world.rs (parity: data/world_vectors.json).

Truth = the save doc WORLDTREE.md (top level, so world packs and the .md save carry it); the game.db tables
place / office / service are its view, refreshed by `derive` (store.derive calls it, so import -> export round-trips).

Self-check: `python -m rpgtui.world.world` (`--vectors` rewrites data/world_vectors.json from this implementation).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from ..ai import prompts

D = prompts.resolve_tree(json.loads((Path(__file__).parent.parent / "data" / "eras.json").read_text(encoding="utf-8")))
DOC = "WORLDTREE.md"
ORDER = D["level_order"]                       # top > realm > domain > settlement > place
RELS = D["relations"]
ID = re.compile(r"[a-z][a-z0-9_]*:[a-z0-9][a-z0-9_-]*")
NPC = re.compile(r"npc:[a-z0-9][a-z0-9_-]*")
P_COLS = ("id", "level", "kind", "parent", "name", "size", "gov", "house", "relations", "state", "since")
O_COLS = ("place", "title", "npc")
S_COLS = ("place", "service", "tier", "price")


# ---------------------------------------------------------------- templates

def template(era: str) -> dict:
    """The era's template; 'a+b' blends b into a (kinds, titles, sizes, services, governments added; a's coin and
    prices win). Raises KeyError on an unknown era."""
    keys = [k.strip() for k in (era or "").split("+") if k.strip()]
    if not keys:
        raise KeyError(era)
    t = json.loads(json.dumps(D["eras"][keys[0]]))
    t["key"] = "+".join(keys)
    for k in keys[1:]:
        b = D["eras"][k]
        t["label"] += " + " + b["label"]
        t["governments"] += [g for g in b["governments"] if g not in t["governments"]]
        for la, lb in zip(t["levels"], b["levels"]):
            la["kinds"] += [x for x in lb["kinds"] if x not in la["kinds"]]
            la["titles"] += [x for x in lb["titles"] if x not in la["titles"]]
        sizes = {s[0]: s for s in t["sizes"]}
        for s in b["sizes"]:
            if s[0] in sizes:
                sizes[s[0]][2] += [x for x in s[2] if x not in sizes[s[0]][2]]
            else:
                t["sizes"].append(json.loads(json.dumps(s)))
        for name in sorted(b["services"]):
            t["services"].setdefault(name, json.loads(json.dumps(b["services"][name])))
    return t


def pick_era(text: str) -> str:
    """Genre lens / brief -> era key: most lens-word hits wins, ties go to the earlier era; none = the default.
    Two eras both hit and close (the runner-up has at least half the winner's hits) -> a blend 'a+b'."""
    low = " " + re.sub(r"[^a-z0-9]+", " ", (text or "").lower()) + " "
    hits = [(sum(low.count(" " + w + " ") for w in D["eras"][k]["lens"]), i, k) for i, k in enumerate(D["order"])]
    hits = sorted([h for h in hits if h[0] > 0], key=lambda h: (-h[0], h[1]))
    if not hits:
        return D["default"]
    if len(hits) > 1 and hits[1][0] * 2 >= hits[0][0]:
        return hits[0][2] + "+" + hits[1][2]
    return hits[0][2]


def _levels(t: dict) -> dict:
    return {lv["key"]: lv for lv in t["levels"]}


def _sizes(t: dict) -> dict:
    return {s[0]: s for s in t["sizes"]}


def genesis_schema(era: str) -> dict:
    """JSON schema of the genesis object for this era (enums from the template)."""
    t = template(era)
    kinds = []
    for lv in t["levels"]:
        kinds += [k for k in lv["kinds"] if k not in kinds]
    services = sorted({s for row in t["sizes"] for s in row[2]})
    idp = "^[a-z][a-z0-9_]*:[a-z0-9][a-z0-9_-]*$"
    place = {"type": "object", "required": ["id", "level", "kind", "name"],
             "properties": {"id": {"type": "string", "pattern": idp},
                            "level": {"enum": [lv["key"] for lv in t["levels"]]},
                            "kind": {"enum": kinds},
                            "parent": {"type": "string"},
                            "name": {"type": "string", "minLength": 1},
                            "gov": {"enum": t["governments"]},
                            "house": {"type": "string"},
                            "size": {"enum": [s[0] for s in t["sizes"]]},
                            "services": {"type": "array", "items": {"enum": services}},
                            "relations": {"type": "object", "additionalProperties": {"enum": RELS}},
                            "stub": {"type": "boolean"}}}
    office = {"type": "object", "required": ["place", "title", "npc"],
              "properties": {"place": {"type": "string"}, "title": {"type": "string", "minLength": 1},
                             "npc": {"type": "string", "pattern": "^npc:[a-z0-9][a-z0-9_-]*$"}}}
    return {"type": "object", "required": ["era", "home", "places", "offices"],
            "properties": {"era": {"const": t["key"]}, "home": {"type": "string"},
                           "places": {"type": "array", "minItems": 1, "items": place},
                           "offices": {"type": "array", "items": office}}}


def _fill(s: str, v: dict) -> str:
    for k, x in v.items():
        s = s.replace("{" + k + "}", x)
    return s


def genesis_prompt(era: str, brief: str = "") -> str:
    """The one-call genesis prompt: whole map named, home deep, far places stubbed."""
    t = template(era)
    levels = "\n".join(f"- {lv['key']} = {lv['label']}: {', '.join(lv['kinds'])}"
                       + (f"; min {lv['min']}" if lv["min"] else "")
                       + (f"; titles {', '.join(lv['titles'])}" if lv["titles"] else "") for lv in t["levels"])
    sizes = "\n".join(f"- {s[0]}: {', '.join(s[2])}" for s in t["sizes"])
    return _fill(D["prompt"], {"era": t["key"], "label": t["label"], "coin": t["coin"],
                               "governments": ", ".join(t["governments"]), "levels": levels, "sizes": sizes,
                               "brief": (brief or "").strip() or "(see the campaign setup above)"})


# ---------------------------------------------------------------- validation

def _s(x) -> str:
    return x.strip() if isinstance(x, str) else ""


def _chain(by: dict, pid: str) -> list[str]:
    """pid and its ancestors, nearest first (stops at an unknown parent or a loop)."""
    out = []
    while pid in by and pid not in out:
        out.append(pid)
        pid = _s(by[pid].get("parent"))
    return out


def _up(by: dict, pid: str, level: str) -> str:
    return next((c for c in _chain(by, pid) if _s(by[c].get("level")) == level), "")


def validate(data, era: str | None = None) -> tuple[bool, list[str]]:
    """Check a genesis object against its era template. (ok, errors); errors are plain lines the AI can fix."""
    if not isinstance(data, dict):
        return False, ["genesis is not a JSON object"]
    era = era or _s(data.get("era"))
    try:
        t = template(era)
    except KeyError:
        return False, [f"unknown era '{era}' (one of {', '.join(D['order'])})"]
    places, offices = data.get("places"), data.get("offices")
    if not isinstance(places, list) or not places:
        return False, ["places: missing or empty"]
    errs: list[str] = []
    if offices is None:
        offices = []
    if not isinstance(offices, list):
        errs.append("offices: not a list")
        offices = []
    lv, sizes = _levels(t), _sizes(t)
    by: dict[str, dict] = {}
    for i, p in enumerate(places):
        if not isinstance(p, dict):
            errs.append(f"places[{i}]: not an object")
            continue
        pid = _s(p.get("id"))
        if not ID.fullmatch(pid):
            errs.append(f"places[{i}]: bad id '{pid}' (lowercase prefix:slug)")
        elif pid in by:
            errs.append(f"{pid}: duplicate id")
        else:
            by[pid] = p
    for pid, p in by.items():
        level, kind, parent = _s(p.get("level")), _s(p.get("kind")), _s(p.get("parent"))
        if level not in lv:
            errs.append(f"{pid}: unknown level '{level}' ({', '.join(ORDER)})")
            continue
        if kind not in lv[level]["kinds"]:
            errs.append(f"{pid}: kind '{kind}' is not a {level} of this era ({', '.join(lv[level]['kinds'])})")
        if not _s(p.get("name")):
            errs.append(f"{pid}: no name")
        if level == "top":
            if parent:
                errs.append(f"{pid}: a top-level place has no parent")
        elif parent not in by:
            errs.append(f"{pid}: parent '{parent}' not found")
        elif _s(by[parent].get("level")) not in ORDER or ORDER.index(_s(by[parent].get("level"))) >= ORDER.index(level):
            errs.append(f"{pid}: parent '{parent}' is not above it")
        gov = _s(p.get("gov"))
        if gov and gov not in t["governments"]:
            errs.append(f"{pid}: gov '{gov}' is not one of {', '.join(t['governments'])}")
        if p.get("stub") is not True and level == "settlement":
            size = _s(p.get("size"))
            if size not in sizes:
                errs.append(f"{pid}: size '{size}' is not one of {', '.join(sizes)}")
            elif p.get("services") is not None:
                if not isinstance(p["services"], list):
                    errs.append(f"{pid}: services is not a list")
                else:
                    for sv in p["services"]:
                        if _s(sv) not in sizes[size][2]:
                            errs.append(f"{pid}: service '{_s(sv)}' does not fit a {size} ({', '.join(sizes[size][2])})")
        rel = p.get("relations")
        if rel is not None and not isinstance(rel, dict):
            errs.append(f"{pid}: relations is not an object")
        elif rel:
            for k in sorted(rel):
                if k not in by:
                    errs.append(f"{pid}: relation to unknown '{k}'")
                elif _s(rel[k]) not in RELS:
                    errs.append(f"{pid}: relation '{_s(rel[k])}' is not one of {', '.join(RELS)}")
    held: set[str] = set()
    for i, o in enumerate(offices):
        if not isinstance(o, dict):
            errs.append(f"offices[{i}]: not an object")
            continue
        place, npc = _s(o.get("place")), _s(o.get("npc"))
        if place not in by:
            errs.append(f"offices[{i}]: place '{place}' not found")
            continue
        if not _s(o.get("title")):
            errs.append(f"offices[{i}]: no title")
        if not NPC.fullmatch(npc):
            errs.append(f"offices[{i}]: npc '{npc}' is not an npc: id")
        held.add(place)
    for L in t["levels"]:
        n = sum(1 for p in by.values() if _s(p.get("level")) == L["key"])
        if n < L["min"]:
            errs.append(f"needs at least {L['min']} {L['label']} ({L['key']}), got {n}")
    home = _s(data.get("home"))
    home_realm = home_domain = ""
    if home not in by or _s(by[home].get("level")) != "settlement":
        errs.append(f"home: '{home}' is not a settlement")
    else:
        for c in _chain(by, home):
            if by[c].get("stub") is True:
                errs.append(f"home: '{c}' on the home chain is a stub")
        home_realm, home_domain = _up(by, home, "realm"), _up(by, home, "domain")
    for pid, p in by.items():
        level = _s(p.get("level"))
        if level not in lv:
            continue
        stub = p.get("stub") is True
        deep = (level == "domain" and home_realm and _up(by, pid, "realm") == home_realm) or \
               (level == "settlement" and home_domain and _up(by, pid, "domain") == home_domain)
        if deep and stub:
            errs.append(f"{pid}: in the home {'realm' if level == 'domain' else 'domain'}, so it cannot be a stub")
        if lv[level]["office"] and (level == "realm" or not stub) and pid not in held:
            errs.append(f"{pid}: a {lv[level]['label']} needs a ruler office (title + npc)")
    return not errs, errs


# ---------------------------------------------------------------- the doc (truth) and its rows

def _cell(x) -> str:
    return " ".join(str(x).replace("|", "/").split())


def _rel_text(rel) -> str:
    return "; ".join(f"{k}={_s(rel[k])}" for k in sorted(rel)) if isinstance(rel, dict) else ""


def _scale(base: int, pct: int) -> int:
    return max(1, (base * pct + 50) // 100)


def _rows(data: dict, t: dict, since: str) -> tuple[list[dict], list[dict], list[dict]]:
    """A validated genesis object -> place / office / service rows (prices from the era table x size)."""
    sizes = _sizes(t)
    places, offices, services = [], [], []
    for p in data["places"]:
        stub = p.get("stub") is True
        size = "" if stub else _s(p.get("size"))
        places.append({"id": _s(p["id"]), "level": _s(p.get("level")), "kind": _s(p.get("kind")),
                       "parent": _s(p.get("parent")), "name": _s(p.get("name")), "size": size,
                       "gov": _s(p.get("gov")), "house": _s(p.get("house")),
                       "relations": _rel_text(p.get("relations")), "state": "stub" if stub else "locked",
                       "since": since})
        if size in sizes and _s(p.get("level")) == "settlement":
            want = p.get("services")
            want = sizes[size][2] if want is None else [_s(x) for x in want]
            seen = []
            for sv in want:
                if sv in seen or sv not in t["services"]:
                    continue
                seen.append(sv)
                for tier, base in t["services"][sv]["tiers"]:
                    services.append({"place": _s(p["id"]), "service": sv, "tier": tier,
                                     "price": str(_scale(base, sizes[size][1]))})
    seen_o = set()
    for o in data.get("offices") or []:
        row = {"place": _s(o["place"]), "title": _s(o["title"]), "npc": _s(o["npc"])}
        if tuple(row.values()) not in seen_o:
            seen_o.add(tuple(row.values()))
            offices.append(row)
    return places, offices, services


def render(era: str, home: str, places: list[dict], offices: list[dict], services: list[dict]) -> str:
    try:
        coin = template(era)["coin"]
    except KeyError:
        coin = "coins"
    out = ["# WORLDTREE — the world's place tree, kept by the app's code [T0000]",
           "Validated against the era template (data/eras.json); change it through the app, not by hand.", "",
           f"era: {_cell(era)}", f"home: {_cell(home)}", ""]

    def table(title, cols, rows):
        out.extend([title, "| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)])
        out.extend("| " + " | ".join(_cell(r[c]) for c in cols) + " |" for r in rows)
        out.append("")
    table("## Places", P_COLS, places)
    table("## Offices", O_COLS, offices)
    table(f"## Services ({coin})", S_COLS, services)
    return "\n".join(out)


def parse(text: str) -> tuple[str, str, list[dict], list[dict], list[dict]]:
    era = home = ""
    sec, tabs = "", {"places": [], "offices": [], "services": []}
    cols = {"places": P_COLS, "offices": O_COLS, "services": S_COLS}
    for line in text.replace("\r\n", "\n").split("\n"):
        s = line.strip()
        if s.startswith("era:") and not sec:
            era = s[4:].strip()
        elif s.startswith("home:") and not sec:
            home = s[5:].strip()
        elif s.startswith("## "):
            h = s[3:].lower()
            sec = next((k for k in tabs if h.startswith(k)), "")
        elif sec and s.startswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            if not cells or cells[0] in ("id", "place") or not cells[0].strip("-: "):
                continue
            cells += [""] * len(cols[sec])
            tabs[sec].append(dict(zip(cols[sec], cells)))
    return era, home, tabs["places"], tabs["offices"], tabs["services"]


# ---------------------------------------------------------------- the store

def _save(x):
    from ..core import store
    if isinstance(x, store.VPath):
        return x.save
    if isinstance(x, store.Save):
        return x
    return store.Save.open(Path(x))


def derive(save) -> None:
    """Refresh place / office / service from WORLDTREE.md (store.derive calls this inside its transaction)."""
    save = _save(save)
    b = save.get(DOC)
    with save.tx():
        for t in ("place", "office", "service"):
            save.con.execute(f"DELETE FROM {t}")
        save.con.execute("DELETE FROM meta WHERE k IN ('world_era', 'world_home')")
        if b is None:
            return
        era, home, places, offices, services = parse(b.decode("utf-8", errors="replace"))
        save.set_meta("world_era", era)
        save.set_meta("world_home", home)
        ruler = {}
        for o in offices:
            ruler.setdefault(o["place"], o["npc"])
        for i, p in enumerate(places):
            save.con.execute("INSERT OR REPLACE INTO place(id, ord, level, kind, parent, name, size, ruler_npc, gov, "
                             "house, relations, state, since) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                             (p["id"], i, p["level"], p["kind"], p["parent"], p["name"], p["size"],
                              ruler.get(p["id"], ""), p["gov"], p["house"], p["relations"], p["state"], p["since"]))
        for i, o in enumerate(offices):
            save.con.execute("INSERT OR REPLACE INTO office(place, ord, title, npc) VALUES (?,?,?,?)",
                             (o["place"], i, o["title"], o["npc"]))
        for i, s in enumerate(services):
            n = int(s["price"]) if s["price"].isdigit() else 0
            save.con.execute("INSERT OR REPLACE INTO service(place, ord, service, tier, price) VALUES (?,?,?,?,?)",
                             (s["place"], i, s["service"], s["tier"], n))


def _write(save, era, home, places, offices, services) -> None:
    with save.tx():
        save.put(DOC, render(era, home, places, offices, services))
        derive(save)


def _load(save):
    b = save.get(DOC)
    return parse(b.decode("utf-8", errors="replace")) if b is not None else ("", "", [], [], [])


def started(save) -> bool:
    """A committed turn exists (STATE last_turn >= 1): genesis is over, only fill_stub may change the tree."""
    from ..core import engine_native, records
    root = _save(save).root
    return (root / "STATE.md").is_file() and records._turn_no(engine_native.state_map(root)) >= 1


def store_world(save, data, era: str | None = None) -> list[str]:
    """Validate + store a genesis object (replaces the world). Only at genesis: once a turn is committed the tree is
    locked (era-world.md, must fix at integration) and only fill_stub changes it. Returns the errors ([] = stored)."""
    save = _save(save)
    if started(save):
        return [D["locked_note"]]
    ok, errs = validate(data, era)
    if not ok:
        return errs
    era = era or _s(data.get("era"))
    places, offices, services = _rows(data, template(era), "T0000")
    _write(save, template(era)["key"], _s(data.get("home")), places, offices, services)
    return []


def _row(save, pid: str) -> dict | None:
    with save.lock:
        r = save.con.execute("SELECT id, level, kind, parent, name, size, ruler_npc, gov, house, relations, state, "
                             "since FROM place WHERE id=?", (pid,)).fetchone()
    return dict(zip(("id", "level", "kind", "parent", "name", "size", "ruler_npc", "gov", "house", "relations",
                     "state", "since"), r)) if r else None


def stub(save, pid: str) -> dict | None:
    """The place row if it is an unfilled stub, else None."""
    r = _row(_save(save), pid)
    return r if r and r["state"] == "stub" else None


def locked(save, pid: str) -> bool:
    r = _row(_save(save), pid)
    return bool(r) and r["state"] == "locked"


def fill_prompt(save, pid: str) -> str:
    save = _save(save)
    r = stub(save, pid)
    if r is None:
        return ""
    era = save.meta("world_era") or D["default"]
    t = template(era)
    par = _row(save, r["parent"])
    return _fill(D["fill_prompt"], {"id": r["id"], "name": r["name"], "kind": r["kind"], "level": r["level"],
                                    "label": _levels(t)[r["level"]]["label"] if r["level"] in _levels(t) else r["level"],
                                    "parent": r["parent"], "parent_name": par["name"] if par else r["parent"],
                                    "era": t["key"], "coin": t["coin"],
                                    "sizes": ", ".join(s[0] for s in t["sizes"])})


def _as_genesis(places: list[dict], services: list[dict]) -> list[dict]:
    out = []
    for p in places:
        g = {k: p[k] for k in ("id", "level", "kind", "parent", "name")}
        g.update({"gov": p["gov"], "house": p["house"], "stub": p["state"] == "stub"})
        if p["size"]:
            g["size"] = p["size"]
            sv = []
            for s in services:
                if s["place"] == p["id"] and s["service"] not in sv:
                    sv.append(s["service"])
            g["services"] = sv
        g["relations"] = dict(kv.split("=", 1) for kv in p["relations"].split("; ") if "=" in kv)
        out.append(g)
    return out


def fill_stub(save, pid: str, data, turn: int = 0) -> list[str]:
    """Fill a stub on first visit: {place: {...}, places: [children], offices: [...]}; then it is locked.
    Returns the errors ([] = stored)."""
    save = _save(save)
    era, home, places, offices, services = _load(save)
    cur = next((p for p in places if p["id"] == pid), None)
    if cur is None:
        return [f"{pid}: no such place"]
    if cur["state"] != "stub":
        return [f"{pid}: locked (already filled)"]
    if not isinstance(data, dict) or not isinstance(data.get("place"), dict):
        return ["fill: needs {place: {...}}"]
    p = dict(data["place"])
    p["stub"] = False
    if any(_s(p.get(k)) != cur[k] for k in ("id", "level", "kind", "name", "parent")):
        return [f"{pid}: a fill keeps the stub's id, level, kind, name and parent"]
    kids = data.get("places") or []
    new_off = data.get("offices") or []
    if not isinstance(kids, list) or not isinstance(new_off, list):
        return ["fill: places and offices are lists"]
    merged = [p if g["id"] == pid else g for g in _as_genesis(places, services)] + kids
    old_off = [dict(o) for o in offices]
    errs = validate({"era": era, "home": home, "places": merged, "offices": old_off + new_off}, era)[1]
    by = {_s(g.get("id")): g for g in merged if isinstance(g, dict)}
    for k in kids:
        kid = _s(k.get("id")) if isinstance(k, dict) else ""
        if kid and pid not in _chain(by, kid)[1:]:
            errs.append(f"{kid}: not inside {pid}")
    for o in new_off:
        if isinstance(o, dict) and _s(o.get("place")) not in [pid] + [_s(k.get("id")) for k in kids if isinstance(k, dict)]:
            errs.append(f"fill office for '{_s(o.get('place'))}' is outside {pid}")
    if errs:
        return errs
    t = template(era)
    since = f"T{turn:04d}"
    new_p, new_o, new_s = _rows({"places": [p] + kids, "offices": new_off}, t, since)
    places = [new_p[0] if q["id"] == pid else q for q in places] + new_p[1:]
    _write(save, era, home, places, offices + [o for o in new_o if o not in offices], services + new_s)
    return []


# ---------------------------------------------------------------- queries

def _chain_rows(save, pid: str) -> list[dict]:
    out, seen = [], set()
    r = _row(save, pid)
    while r and r["id"] not in seen:
        seen.add(r["id"])
        out.append(r)
        r = _row(save, r["parent"]) if r["parent"] else None
    return out


def _settlement(save, pid: str) -> str:
    return next((r["id"] for r in _chain_rows(save, pid) if r["level"] == "settlement"), "")


def services_at(save, place: str) -> list[tuple[str, str, int]]:
    """(service, tier, base price) at the place's settlement (the place itself or its nearest settlement above)."""
    save = _save(save)
    sid = _settlement(save, place)
    with save.lock:
        return [tuple(r) for r in save.con.execute(
            "SELECT service, tier, price FROM service WHERE place=? ORDER BY ord", (sid,))]


def price(save, place: str, service: str, tier: str, standing: float = 0.0) -> int | None:
    """What the hero pays here: the stored price (era base x settlement size) x standing (-1..1 -> +25% .. -25%).
    None if the service / tier is not offered here."""
    hit = next((p for s, t, p in services_at(save, place) if s == service and t == tier), None)
    if hit is None:
        return None
    pct = int(max(-1.0, min(1.0, float(standing))) * 100)
    return max(1, (hit * (10000 - 25 * pct) + 5000) // 10000)


def facts_lines(save, place: str) -> list[str]:
    """CODE FACTS lines for the scene's place: where it sits in the tree, who holds each level, services + prices."""
    save = _save(save)
    chain = _chain_rows(save, place)
    if not chain:
        return []
    era = save.meta("world_era") or D["default"]
    try:
        t = template(era)
    except KeyError:
        t = template(D["default"])
    out = ["World: " + " < ".join(f"{r['name']} ({r['kind']}{', ' + r['size'] if r['size'] and r['size'] != r['kind'] else ''})" for r in chain)
           + f" · era {t['key']}"]
    held = []
    with save.lock:
        for r in chain:
            offs = save.con.execute("SELECT title, npc FROM office WHERE place=? ORDER BY ord", (r["id"],)).fetchall()
            if offs:
                held.append(f"{r['name']}: " + ", ".join(f"{a} {b}" for a, b in offs))
    if held:
        out.append("Held by: " + "; ".join(held))
    if chain[0]["state"] == "stub":
        out.append(f"{chain[0]['name']} is an unfilled stub: fill it (world fill prompt) before describing it")
    sv = services_at(save, place)
    if sv:
        sname = _row(save, _settlement(save, place))["name"]
        by: dict[str, list[str]] = {}
        for s, tier, p in sv:
            by.setdefault(s, []).append(f"{tier} {p}")
        out.append(f"Services at {sname} ({t['coin']}, before standing): " + "; ".join(
            f"{t['services'].get(s, {}).get('label', s)}: {', '.join(v)}" for s, v in by.items()))
    return out


def here(position: str) -> str:
    """STATE.md `position` -> the place key: `location=` (else the first pair's value, else the whole text), tags off."""
    from ..ui import hud
    p = hud.clean(position)
    if "=" in p:
        pairs = [kv.split("=", 1) for kv in p.split(",") if "=" in kv]
        d = {k.strip().lower(): v.strip() for k, v in pairs}
        p = d.get("location") or pairs[0][1].strip()
    return p.strip()


def find(save, key: str) -> str:
    """A place id from an id or a name (case-insensitive), else the one place the key fuzzily names ('grande-market'
    -> loc:lanshan-market 'Lanshan Grand Market', see fuzzy_place); '' if the tree has no such place."""
    save = _save(save)
    with save.lock:
        r = save.con.execute("SELECT id FROM place WHERE id=? OR lower(name)=lower(?) ORDER BY id<>? , ord LIMIT 1",
                             (key, key, key)).fetchone()
        rows = [] if r else save.con.execute("SELECT id, name, kind, level FROM place ORDER BY ord, id").fetchall()
    return r[0] if r else fuzzy_place(key, [tuple(x) for x in rows])


STOP = {"the", "a", "an", "of", "and", "at", "in", "on", "to", "near", "by"}


def _pwords(s: str) -> list[str]:
    """Content words of a place key / name / id ('loc:lanshan-market' -> lanshan, market)."""
    s = (s or "").lower()
    if ":" in s and " " not in s.split(":", 1)[0]:
        s = s.split(":", 1)[1]
    return [w for w in re.findall(r"[a-z0-9]+", s) if w not in STOP]


def _lev1(a: str, b: str) -> bool:
    """Edit distance <= 1."""
    if abs(len(a) - len(b)) > 1:
        return False
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]:
        i += 1
    return a[i + 1:] == b[i + 1:] or a[i:] == b[i + 1:] or a[i + 1:] == b[i:]


def _wsim(a: str, b: str) -> bool:
    n = min(len(a), len(b))
    return a == b or (n >= 4 and (a.startswith(b) or b.startswith(a))) or (n >= 5 and _lev1(a, b))


def fuzzy_place(key: str, places: list) -> str:
    """The place id a drifted key names: places = [(id, name, kind, level)]. Each content word of the key matches a
    place word when equal, a prefix (4+ letters) or one edit away (5+ letters). A place qualifies when at least half
    the key's words match and one of them is not a generic kind/level word ('market', 'alley'); the single best
    place wins, a tie = '' (ambiguous). Twin: rust world::fuzzy_place."""
    kw = _pwords(key)
    if not kw:
        return ""
    generic = {w for _, _, k, lv in places for w in _pwords(f"{k} {lv}")}
    best, best_id, tie = 0, "", False
    for pid, name, kind, _ in places:
        pw = _pwords(name) + _pwords(pid)
        hit = [k for k in kw if any(_wsim(k, w) for w in pw)]
        if 2 * len(hit) < len(kw) or all(k in generic for k in hit):
            continue
        sc = 2 * len(hit) + any(w in kw for w in _pwords(kind))   # full: 'lanshan-city' -> the city, not its market
        if sc > best:
            best, best_id, tie = sc, pid, False
        elif sc == best:
            tie = True
    return "" if tie else best_id


def fact(root) -> str:
    """clock.register(world.fact): facts_lines for the hero's current place (STATE.md position) as '- ' lines."""
    from ..core import engine_native, store
    if not isinstance(root, store.VPath):
        return ""   # a plain folder (no game.db): no world tables
    pid = find(root, here(engine_native.state_map(root, "STATE.md").get("position", "")))
    lines = facts_lines(root, pid) if pid else []
    if lines:   # REGION-01: the realm's own flavour (world fact + its twin in rust world::fact)
        try:
            gaz = (root / "GAZETTEER.md").read_text(encoding="utf-8")
        except OSError:
            gaz = ""
        reg = region_line(root, pid, gaz)
        lines += [reg] if reg else []
    return "\n".join(["- " + lines[0]] + ["  " + x for x in lines[1:]]) if lines else ""


REGION_TANKARD = ("Region: Valdmark (kingdom), look: grey keeps, rye; here: low beams — describe this place with this "
                  "region's own look, tech and customs only; the flavour of Ostmark belongs there, not here")   # twin test: rust


def _looks(text: str) -> dict[str, str]:
    """GAZETTEER.md '- <id> — … | look: <words> [Tnnnn]' lines -> {id: words} (first one per id wins)."""
    out: dict[str, str] = {}
    for ln in (text or "").splitlines():
        s = ln.strip()
        if not s.startswith("- ") or "| look:" not in s or not s[2:].strip():
            continue
        pid, look = s[2:].split(None, 1)[0].lower(), s.split("| look:", 1)[1].split("|", 1)[0].strip()
        if look.endswith("]") and "[" in look:
            look = look[:look.rindex("[")].strip()
        if look:
            out.setdefault(pid, look)
    return out


def region_line(save, pid: str, gazetteer: str = "") -> str:
    """CODE FACTS (REGION-01): the place's realm with its GAZETTEER looks, and the other realms whose flavour stays
    out (a wuxia market never gets the neighbouring concession's holo-ads). '' when the place has no realm above it.
    Twin: rust world::region_line."""
    save = _save(save)
    chain = _chain_rows(save, pid)
    realm = next((r for r in chain if r["level"] == "realm"), None)
    if realm is None:
        return ""
    with save.lock:
        others = [n for (n,) in save.con.execute("SELECT name FROM place WHERE level='realm' AND id<>? ORDER BY ord, id",
                                                 (realm["id"],))]
    looks = _looks(gazetteer)
    here_look = next((looks[r["id"].lower()] for r in chain[:chain.index(realm)] if r["id"].lower() in looks), "")
    out = f"Region: {realm['name']} ({realm['kind']})"
    out += f", look: {looks[realm['id'].lower()]}" if realm["id"].lower() in looks else ""
    out += f"; here: {here_look}" if here_look else ""
    out += " — describe this place with this region's own look, tech and customs only"
    return out + (f"; the flavour of {', '.join(others)} belongs there, not here" if others else "")


# ---------------------------------------------------------------- self-check (parity vectors)

VEC = Path(__file__).parent.parent / "data" / "world_vectors.json"


def _sample() -> dict:
    return {"era": "medieval", "home": "village:fenwick",
            "places": [
                {"id": "continent:aster", "level": "top", "kind": "continent", "name": "Aster"},
                {"id": "country:valdmark", "level": "realm", "kind": "kingdom", "parent": "continent:aster",
                 "name": "Valdmark", "gov": "monarchy", "relations": {"country:ostmark": "rival"}},
                {"id": "country:ostmark", "level": "realm", "kind": "empire", "parent": "continent:aster",
                 "name": "Ostmark", "gov": "feudal", "relations": {"country:valdmark": "rival"}, "stub": True},
                {"id": "county:renn", "level": "domain", "kind": "county", "parent": "country:valdmark",
                 "name": "Renn", "house": "house:renn"},
                {"id": "village:fenwick", "level": "settlement", "kind": "village", "parent": "county:renn",
                 "name": "Fenwick", "size": "village", "services": ["lodging", "meal"]},
                {"id": "city:greyhold", "level": "settlement", "kind": "city", "parent": "county:renn",
                 "name": "Greyhold", "size": "city"},
                {"id": "loc:tankard", "level": "place", "kind": "tavern", "parent": "village:fenwick",
                 "name": "The Tankard"},
                {"id": "city:ostburg", "level": "settlement", "kind": "city", "parent": "country:ostmark",
                 "name": "Ostburg", "stub": True}],
            "offices": [{"place": "country:valdmark", "title": "King", "npc": "npc:aldric"},
                        {"place": "country:ostmark", "title": "Empress", "npc": "npc:irsa"},
                        {"place": "county:renn", "title": "Count", "npc": "npc:tove"},
                        {"place": "village:fenwick", "title": "Reeve", "npc": "npc:bo"},
                        {"place": "city:greyhold", "title": "Lord Mayor", "npc": "npc:hale"},
                        {"place": "loc:tankard", "title": "Innkeeper", "npc": "npc:nella"}]}


def _bad_cases() -> list[dict]:
    s = _sample()
    out = []

    def case(name, f):
        d = json.loads(json.dumps(s))
        f(d)
        out.append({"name": name, "data": d})
    case("ok", lambda d: None)
    case("bad id + dup", lambda d: d["places"].extend([{"id": "Bad Id", "level": "top"},
                                                         {"id": "continent:aster", "level": "top"}]))
    case("kind + level", lambda d: d["places"][6].update(kind="spaceport") or d["places"][5].update(level="moon"))
    case("orphan + upside", lambda d: d["places"][4].update(parent="county:nowhere")
         or d["places"][3].update(parent="village:fenwick"))
    case("size + service", lambda d: d["places"][4].update(size="metropolis")
         or d["places"][5].update(services=["guild", "sect"]))
    case("no offices", lambda d: d.update(offices=[o for o in d["offices"] if o["place"] not in
                                                   ("country:ostmark", "village:fenwick")]))
    case("home stub + deep stub", lambda d: d["places"][4].update(stub=True) or d["places"][5].update(stub=True))
    case("relations + gov", lambda d: d["places"][1].update(gov="anarchy", relations={"country:zed": "ally",
                                                                                      "country:ostmark": "hug"}))
    case("min levels", lambda d: d.update(places=[p for p in d["places"] if p["level"] != "realm"]))
    case("bad npc", lambda d: d["offices"].append({"place": "city:greyhold", "title": "", "npc": "Hale"}))
    out.append({"name": "not object", "data": [1]})
    out.append({"name": "unknown era", "data": {"era": "steam", "places": [{}]}})
    return out


def _fill_data() -> dict:
    return {"place": {"id": "city:ostburg", "level": "settlement", "kind": "city", "parent": "country:ostmark",
                      "name": "Ostburg", "size": "town", "services": ["lodging", "smith"]},
            "places": [{"id": "loc:ost-gate", "level": "place", "kind": "gate", "parent": "city:ostburg",
                        "name": "Iron Gate"}],
            "offices": [{"place": "city:ostburg", "title": "Burgomaster", "npc": "npc:kell"}]}


def _vectors() -> dict:
    """Everything the Rust twin must reproduce."""
    from ..core import store
    import hashlib
    import tempfile
    v = {"pick": {}, "validate": [], "schema_medieval": genesis_schema("medieval"),
         "prompt_sha": hashlib.sha256(genesis_prompt("wuxia", "a sect boy").encode()).hexdigest(),
         "blend_kinds": template("wuxia+modern")["levels"][3]["kinds"]}
    for txt in ("a xianxia cultivation sect story", "gritty medieval knight court intrigue", "cyberpunk heist",
                "steampunk victorian detective mystery", "", "wuxia modern city", "space opera"):
        v["pick"][txt] = pick_era(txt)
    for c in _bad_cases():
        v["validate"].append({"name": c["name"], "data": c["data"], "errors": validate(c["data"])[1]})
    with store.tempdir() as d:
        s = store.Save.open(Path(d) / "g")
        assert store_world(s, _sample()) == []
        doc = s.get(DOC).decode("utf-8")
        v["doc"] = doc
        v["facts_tankard"] = facts_lines(s, "loc:tankard")
        v["facts_ostburg_stub"] = facts_lines(s, "city:ostburg")
        v["fill_prompt"] = fill_prompt(s, "city:ostburg")
        v["prices"] = [[pl, sv, tr, st, price(s, pl, sv, tr, st)] for pl, sv, tr, st in (
            ("loc:tankard", "lodging", "private room", 0.0), ("village:fenwick", "lodging", "suite", 1.0),
            ("city:greyhold", "smith", "armour", -1.0), ("city:greyhold", "guild", "entry fee", 0.29),
            ("village:fenwick", "smith", "repair", 0.0), ("city:greyhold", "meal", "plain", 0.5))]
        v["services_greyhold"] = [list(x) for x in services_at(s, "city:greyhold")]
        v["fill_errors_bad"] = fill_stub(s, "city:ostburg", {"place": {"id": "city:ostburg", "level": "settlement",
                                                                       "kind": "city", "parent": "country:ostmark",
                                                                       "name": "Ostburg", "size": "village",
                                                                       "services": ["guild"]}}, 7)
        v["fill_errors_locked"] = fill_stub(s, "village:fenwick", _fill_data(), 7)
        assert fill_stub(s, "city:ostburg", _fill_data(), 7) == []
        v["doc_filled"] = s.get(DOC).decode("utf-8")
        v["facts_gate"] = facts_lines(s, "loc:ost-gate")
        gaz = "- country:valdmark — x | look: grey keeps, rye [T0000]\n- loc:tankard — y | look: low beams"
        assert region_line(s, "loc:tankard", gaz) == REGION_TANKARD, region_line(s, "loc:tankard", gaz)
        v["here"] = [[x, find(s, here(x))] for x in ("scene=night, location=loc:tankard [T0003]", "Greyhold",
                                                      "location=village:fenwick", "the moon",
                                                      "location=tankerd-inn", "the tavern", "grey hold")]
    return v


def _check() -> None:
    from ..core import store
    import shutil
    import tempfile
    want = json.loads(VEC.read_text(encoding="utf-8"))
    got = _vectors()
    for k in want:
        assert got[k] == want[k], f"world vector mismatch: {k}\n got {got[k]!r}\nwant {want[k]!r}"
    assert want["validate"][0]["errors"] == [] and all(c["errors"] for c in want["validate"][1:])
    # stub lifecycle, locks and the .md round trip (import -> derive rebuilds the tables from WORLDTREE.md)
    tmp = Path(tempfile.mkdtemp(prefix="lbworld-"))
    try:
        s = store.Save.open(tmp / "a")
        assert store_world(s, {"era": "medieval"}) == ["places: missing or empty"]
        assert store_world(s, _sample()) == []
        assert stub(s, "city:ostburg") and not locked(s, "city:ostburg") and locked(s, "village:fenwick")
        assert fill_stub(s, "city:ostburg", _fill_data(), 3) == []
        assert stub(s, "city:ostburg") is None and locked(s, "city:ostburg") and locked(s, "loc:ost-gate")
        assert fill_stub(s, "city:ostburg", _fill_data(), 4) == ["city:ostburg: locked (already filled)"]
        assert price(s, "loc:ost-gate", "smith", "weapon") == 25 and price(s, "loc:ost-gate", "guild", "entry fee") is None
        before = [tuple(r) for r in s.con.execute("SELECT * FROM place ORDER BY id")]
        store.export(s, tmp / "out")
        b = store.import_folder(tmp / "out", tmp / "b")
        assert [tuple(r) for r in b.con.execute("SELECT * FROM place ORDER BY id")] == before
        assert services_at(b, "village:fenwick") == services_at(s, "village:fenwick")
        assert "T0003" in (tmp / "out" / DOC).read_text(encoding="utf-8")
        s.put("STATE.md", "| field | value |\n|---|---|\n| last_turn | T0001 |\n")
        assert store_world(s, _sample()) == [D["locked_note"]], "no genesis after the first committed turn"
    finally:
        store.close_all()
        shutil.rmtree(tmp, ignore_errors=True)
    print("world: all checks passed")


if __name__ == "__main__":
    import sys
    from rpgtui.world import world as _w   # run as the package module (one store.Save class)
    if "--vectors" in sys.argv:
        _w.VEC.write_bytes((json.dumps(_w._vectors(), ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
        print(f"wrote {_w.VEC}")
    else:
        _w._check()
