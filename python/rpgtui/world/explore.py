"""Dungeons + travel (docs/features/dungeons-travel.md, Phase 3 wave 2). AI leads, code supports:

- Dungeons: the AI outlines one at discovery (theme, boss, floors of named rooms, key-locked rooms) -> `discover`
  stores it; every room is a stub the AI fills on first entry (`fill_room`), then it is locked (like world far-place
  stubs). Code keeps cleared flags, keys (items the hero must carry to enter) and pays loot / keys as Records ops.
- Travel: the AI declares routes between world places (`add_route`: time + danger 0-3). `travel` spends the legs'
  time (x 100 / speed_pct: the mount hook, a plain number) on the code clock, ticks needs, eats rations, and rolls a
  seeded road encounter per dangerous leg (danger x difficulty dial). More than one leg = fast travel: only to known
  places. `stir` = the AI's own surprise on the road: logged; harm only through a roll (dice ledger), once a day.

Truth = tables dungeon / room / route in game.db (ensure_schema); EXPLORE.md is their .md copy (export / import
round trip). Tuning + text: data/explore.json. Twin: rust/src/world/explore.rs (parity: data/explore_vectors.json).
Self-check: `python -m rpgtui.world.explore` (--regen rewrites the expected values).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from ..core import clock, pipeline
from . import difficulty, needs, world
from ..power import ladder, skillfx
from ..core.store import is_save

D = json.loads((Path(__file__).parent.parent / "data" / "explore.json").read_text(encoding="utf-8"))
DOC = "EXPLORE.md"
T = {"dungeon": ("id", "place", "name", "theme", "boss", "floors", "state", "since"),
     "room": ("id", "dungeon", "floor", "num", "name", "key", "final", "state", "cleared", "contents", "since"),
     "route": ("a", "b", "name", "minutes", "danger", "walked", "since")}
INTS = {"floor", "num", "final", "cleared", "minutes", "danger", "walked", "since"}
JS = {"floors": "[]", "contents": "{}"}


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
    return json.dumps(v, separators=(",", ":"), ensure_ascii=False, sort_keys=True)   # = serde_json (sorted keys)


def _fill(s: str, v: dict) -> str:
    for k, x in v.items():
        s = s.replace("{" + k + "}", str(x))
    return s


def _texts(v, cap: int) -> tuple[list[str] | None, bool]:
    """A list of non-empty texts -> (texts cut to cap, was cut); None when v is not such a list. None/[] = []."""
    if v is None:
        return [], False
    if not isinstance(v, list) or not all(_txt(x) for x in v):
        return None, False
    return [_txt(x) for x in v][:cap], len(v) > cap


def _state(root) -> dict:
    from ..core.engine_native import state_map
    return state_map(root) if (root / "STATE.md").is_file() else {}


def _pos(root) -> dict:
    """STATE position pairs (lower keys) + 'here' (world.here)."""
    p = _state(root).get("position", "")
    d = {k.strip().lower(): v.strip() for k, _, v in (x.partition("=") for x in p.split(",")) if v}
    d["here"] = world.here(p)
    return d


def _tmpl(root) -> dict:
    era = (root.save.meta("world_era") if is_save(root) else None) or world.D["default"]
    try:
        return world.template(era)
    except KeyError:
        return world.template(world.D["default"])


def _name(root, pid: str) -> str:
    r = world._row(root.save, pid) if pid else None
    return r["name"] if r else pid


# ---------------------------------------------------------------- the tables + their .md copy

def _sql(t: str) -> str:
    cols = ", ".join(f"{c} {'INTEGER' if c in INTS else 'TEXT'}" + (" PRIMARY KEY" if c == "id" else "") for c in T[t])
    return f"CREATE TABLE IF NOT EXISTS {t} (ord INTEGER, {cols})"


def _parse_doc(text: str) -> dict:
    out, sec = {t: [] for t in T}, ""
    for line in text.split("\n"):
        if line.startswith("## "):
            sec = line[3:].strip()
            continue
        c = [x.strip() for x in line.strip().strip("|").split("|")]
        if sec not in T or not line.strip().startswith("|") or len(c) != len(T[sec]) or c == list(T[sec]) \
                or all(set(x) <= {"-"} for x in c):
            continue
        out[sec].append(tuple((int(x) if x.lstrip("-").isdigit() else None) if k in INTS else x
                              for k, x in zip(T[sec], c)))
    return out


def ensure_schema(con) -> None:
    """Create the three tables; a save without them (new, or just imported from .md) fills them from EXPLORE.md."""
    if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='route'").fetchone():
        return
    r = con.execute("SELECT body FROM doc WHERE path=?", (DOC,)).fetchone()
    rows = _parse_doc(bytes(r[0]).decode("utf-8", errors="replace") if r else "")
    for t, cols in T.items():
        con.execute(_sql(t))
        for i, row in enumerate(rows[t]):
            con.execute(f"INSERT OR REPLACE INTO {t}(ord, {', '.join(cols)}) VALUES ({', '.join('?' * (len(cols) + 1))})", (i, *row))


def _save_doc(root) -> None:
    """Rewrite EXPLORE.md from the tables (inside the caller's transaction)."""
    cell = lambda x: "" if x is None else str(x)   # noqa: E731
    out = D["doc_head"]
    for t, cols in T.items():
        rows = root.save.con.execute(f"SELECT {', '.join(cols)} FROM {t} ORDER BY ord").fetchall()
        out += (f"\n## {t}\n\n| {' | '.join(cols)} |\n|{'---|' * len(cols)}\n"
                + "".join("| " + " | ".join(cell(x) for x in r) + " |\n" for r in rows))
    root.save.put(DOC, out)


def _rows(root, t: str, where: str = "", args=()) -> list[dict]:
    if not is_save(root):
        return []
    with root.save.tx():
        ensure_schema(root.save.con)
        out = [dict(zip(T[t], r)) for r in root.save.con.execute(
            f"SELECT {', '.join(T[t])} FROM {t} {where} ORDER BY ord", args).fetchall()]
    for r in out:
        for k, empty in JS.items():
            if k in r:
                r[k] = json.loads(r[k] or empty)
    return out


def _insert(con, t: str, r: dict) -> None:
    o = con.execute(f"SELECT COALESCE(MAX(ord), -1) + 1 FROM {t}").fetchone()[0]
    vals = [_js(r[k]) if k in JS else r[k] for k in T[t]]
    con.execute(f"INSERT INTO {t}(ord, {', '.join(T[t])}) VALUES ({', '.join('?' * (len(T[t]) + 1))})", (o, *vals))


def _set(root, t: str, where: str, args: tuple, **kv) -> None:
    with root.save.tx():
        for k, x in kv.items():
            root.save.con.execute(f"UPDATE {t} SET {k}=? WHERE {where}", (_js(x) if k in JS else x, *args))
        _save_doc(root)


# ---------------------------------------------------------------- dungeons

def dungeon(root, did: str) -> dict | None:
    """A dungeon + its rooms (in floor / room order)."""
    r = _rows(root, "dungeon", "WHERE id=?", (did,))
    return {**r[0], "rooms": _rows(root, "room", "WHERE dungeon=?", (did,))} if r else None


def room(root, rid: str) -> dict | None:
    r = _rows(root, "room", "WHERE id=?", (rid,))
    return r[0] if r else None


def discover(root, p) -> dict:
    """The AI's outline at discovery -> stored dungeon + room stubs. Outline: {id?, name, place (world place: the
    entrance), theme, boss, floors: [{name?, rooms: [name | {name, key?}]}]}. The boss waits in the last room; a key
    names the item the hero must carry to enter. -> {dungeon (with rooms) or None, errors, notes}; errors = nothing
    stored."""
    if not isinstance(p, dict):
        return {"dungeon": None, "errors": ["dungeon: needs a JSON object"], "notes": []}
    errs, notes = [], []
    name, theme, boss = _txt(p.get("name")), _txt(p.get("theme")), _txt(p.get("boss"))
    for k, v in (("name", name), ("theme", theme), ("boss", boss)):
        if not v:
            errs.append(f"{k}: required")
    pl = _txt(p.get("place")) or _pos(root)["here"]
    pid = world.find(root.save, pl) if is_save(root) and pl else ""
    if not pid:
        errs.append(f"place: '{pl}' is not a world place (the entrance must be in the world tree)")
    fl = p.get("floors")
    if not isinstance(fl, list) or not 1 <= len(fl) <= D["max_floors"]:
        errs.append(f"floors: a list of 1-{D['max_floors']} floors")
        fl = []
    floors, rooms = [], []
    for f, x in enumerate(fl, 1):
        rs = x.get("rooms") if isinstance(x, dict) else None
        if not isinstance(rs, list) or not 1 <= len(rs) <= D["max_rooms"]:
            errs.append(f"floor {f}: rooms = a list of 1-{D['max_rooms']} rooms")
            continue
        floors.append(_txt(x.get("name")) or f"Floor {f}")
        for n, r in enumerate(rs, 1):
            rn, key = (_txt(r.get("name")), _txt(r.get("key"))) if isinstance(r, dict) else (_txt(r), "")
            if not rn:
                errs.append(f"floor {f} room {n}: needs a name")
            if key and f == n == 1:
                errs.append("the entrance room (floor 1, room 1) can't be locked")
            rooms.append({"floor": f, "num": n, "name": rn, "key": key})
    if errs:
        return {"dungeon": None, "errors": errs, "notes": notes}
    now = clock.now(root)
    with root.save.tx():
        con = root.save.con
        ensure_schema(con)
        base = "dungeon:" + (_slug(_txt(p.get("id")).rsplit(":", 1)[-1]) or _slug(name) or "d")
        did, k = base, 2
        while con.execute("SELECT 1 FROM dungeon WHERE id=?", (did,)).fetchone():
            did, k = f"{base}-{k}", k + 1
        _insert(con, "dungeon", {"id": did, "place": pid, "name": name, "theme": theme, "boss": boss,
                                 "floors": floors, "state": "open", "since": now})
        for i, r in enumerate(rooms):
            _insert(con, "room", {**r, "id": f"room:{did.split(':', 1)[1]}-{r['floor']}-{r['num']}", "dungeon": did,
                                  "final": int(i == len(rooms) - 1), "state": "stub", "cleared": 0, "contents": {},
                                  "since": now})
        _save_doc(root)
    return {"dungeon": dungeon(root, did), "errors": [], "notes": notes}


def _carried(root) -> list[str]:
    from ..items import charsheet
    return [it["item"].lower() for it in charsheet.parse(root)["items"]]


def enter(root, rid: str) -> dict:
    """The hero steps into a room: a key-locked room needs its key carried. -> {id, fill (a stub: run room_prompt +
    fill_room first), ops (Records: position), note} or {error}."""
    r = room(root, rid)
    if r is None:
        return {"error": f"{rid}: no such room"}
    if r["key"] and r["key"].lower() not in _carried(root):
        return {"error": f"{rid}: locked, needs the key '{r['key']}' carried"}
    dg = dungeon(root, r["dungeon"])
    note = _fill(D["enter_stub" if r["state"] == "stub" else "enter_note"], {
        "room": r["name"], "dungeon": dg["name"], "floor": r["floor"], "cleared": " (cleared)" if r["cleared"] else ""})
    return {"id": rid, "fill": r["state"] == "stub", "note": note,
            "ops": [{"op": "field", "file": "STATE.md", "key": "position", "value": f"location={rid}"}]}


def fill_room(root, rid: str, data) -> dict:
    """The AI fills a stub room on first entry: {desc, foes [], traps [], items [], keys []}; then it is locked.
    The boss room always holds the boss. -> {id, contents, errors, notes}; errors = nothing stored."""
    r = room(root, rid)
    if r is None or r["state"] != "stub":
        return {"id": rid, "contents": None, "errors": [f"{rid}: " + ("no such room" if r is None else
                                                                        "locked (already filled)")], "notes": []}
    if not isinstance(data, dict):
        return {"id": rid, "contents": None, "errors": ["room: needs a JSON object"], "notes": []}
    errs, notes, c = [], [], {"desc": _txt(data.get("desc"))}
    if not c["desc"]:
        errs.append("desc: required")
    for k, cap in D["room_max"].items():
        c[k], cut = _texts(data.get(k), cap)
        if c[k] is None:
            errs.append(f"{k}: a list of short texts")
        elif cut:
            notes.append(f"{k} cut to {cap}")
    if errs:
        return {"id": rid, "contents": None, "errors": errs, "notes": notes}
    boss = dungeon(root, r["dungeon"])["boss"]
    if r["final"] and boss.lower() not in [x.lower() for x in c["foes"]]:
        c["foes"] = [boss] + c["foes"]
        notes.append(f"the boss {boss} waits here")
    _set(root, "room", "id=?", (rid,), contents=c, state="filled")
    return {"id": rid, "contents": c, "errors": [], "notes": notes}


def clear(root, rid: str) -> dict:
    """The hero cleared a filled room: flag it, pay its loot + keys (Records item ops); the boss room clears the
    dungeon. -> {id, ops, dungeon_cleared, note} or {error}."""
    r = room(root, rid)
    if r is None or r["state"] != "filled" or r["cleared"]:
        return {"error": f"{rid}: " + ("no such room" if r is None else "not filled yet" if r["state"] != "filled"
                                       else "already cleared")}
    dg = dungeon(root, r["dungeon"])
    why = f"found in {r['name']} ({dg['name']}; explore, code)"
    ops = [{"op": "item", "name": n, "qty": 1, "new": True, "kind": "loot", "why": why} for n in r["contents"]["items"]]
    ops += [{"op": "item", "name": n, "qty": 1, "new": True, "kind": "key", "why": why} for n in r["contents"]["keys"]]
    _set(root, "room", "id=?", (rid,), cleared=1)
    got = r["contents"]["items"] + r["contents"]["keys"]
    note = _fill(D["cleared_note"], {"room": r["name"], "loot": " Found: " + ", ".join(got) + "." if got else ""})
    if r["final"]:
        _set(root, "dungeon", "id=?", (dg["id"],), state="cleared")
        note += _fill(D["boss_note"], {"boss": dg["boss"], "dungeon": dg["name"]})
    return {"id": rid, "ops": ops, "dungeon_cleared": bool(r["final"]), "note": note}


# ---------------------------------------------------------------- routes

def _danger(v, notes: list) -> int:
    if isinstance(v, str) and v.strip().lower() in D["danger_words"]:
        return D["danger_words"].index(v.strip().lower())
    if _int(v) is None:
        notes.append(f"danger set to {D['danger_default']}")
        return D["danger_default"]
    d = max(0, min(D["danger_max"], v))
    if d != v:
        notes.append(f"danger {v} -> {d}")
    return d


def add_route(root, p) -> dict:
    """The AI declares a road between two world places: {from (default: here), to, time ('2 days' or minutes),
    danger (0-3 or safe / low / risky / deadly), name?}. A known route is locked. -> {route or None, errors, notes}."""
    if not isinstance(p, dict):
        return {"route": None, "errors": ["route: needs a JSON object"], "notes": []}
    errs, notes = [], []
    ends = []
    for k in ("from", "to"):
        x = _txt(p.get(k)) or (_origin(root) if k == "from" else "")
        pid = world.find(root.save, x) if is_save(root) and x else ""
        if not pid:
            errs.append(f"{k}: '{x}' is not a world place")
        ends.append(pid)
    if ends[0] and ends[0] == ends[1]:
        errs.append("from and to are the same place")
    tm = p.get("time")
    m = tm if _int(tm) is not None else clock.parse_duration(str(tm), clock.calendar(root)) if tm not in (None, "") else None
    if not m or m <= 0:
        errs.append(f"time: can't read '{_txt(tm)}' (try: 3 hours, 2 days)")
    danger = _danger(p.get("danger"), notes)
    a, b = sorted(ends)
    if not errs and _rows(root, "route", "WHERE a=? AND b=?", (a, b)):
        errs.append(f"route {a} - {b}: already known (locked)")
    if errs:
        return {"route": None, "errors": errs, "notes": notes}
    r = {"a": a, "b": b, "name": _txt(p.get("name")), "minutes": m, "danger": danger, "walked": 0,
         "since": clock.now(root)}
    with root.save.tx():
        ensure_schema(root.save.con)
        _insert(root.save.con, "route", r)
        _save_doc(root)
    return {"route": r, "errors": [], "notes": notes}


def _origin(root, position: str | None = None) -> str:
    """Where a trip starts: the world place here (or at `position`, a STATE position text), or the dungeon's entrance
    when the hero is in one of its rooms."""
    h = _pos(root)["here"] if position is None else world.here(position)
    r = room(root, h) if h.startswith("room:") else None
    if r:
        return dungeon(root, r["dungeon"])["place"]
    return world.find(root.save, h) if is_save(root) and h else ""


def routes(root, place: str | None = None) -> list[dict]:
    """Known routes touching a place (default: here), each with `to` = the other end."""
    pid = place or _origin(root)
    return [{**r, "to": r["b"] if r["a"] == pid else r["a"]}
            for r in _rows(root, "route", "WHERE a=? OR b=?", (pid, pid))]


def known(root) -> list[str]:
    """Places fast travel may reach: home, here, every place the hero has stood in (note_visit) and both ends of every
    walked route (sorted)."""
    home = world._load(root.save)[1] if is_save(root) else ""
    s = {home, _origin(root)} | set(_visited(root)) | {x for r in _rows(root, "route", "WHERE walked > 0") for x in (r["a"], r["b"])}
    return sorted(x for x in s if x)


def _visited(root) -> list[str]:
    return [x for x in ((root.save.meta("explore_visited") or "") if is_save(root) else "").split(",") if x]


def note_visit(root) -> None:
    """The place the hero stands in joins the visited set (meta explore_visited), however the hero got there (narration,
    a scene move, a road). engine._records calls it after each saved turn, so the pack-start place counts too."""
    here, have = _origin(root), _visited(root)
    if here and is_save(root) and here not in have:
        root.save.set_meta("explore_visited", ",".join(have + [here]))


def _path(root, a: str, b: str) -> list[dict]:
    """Shortest route chain a -> b (Dijkstra by minutes; ties: lower place id first). [] = unreachable. A place inside
    another uses the roads of the places around it, at both ends and any depth: a free step up the place tree, never up
    to a place holding both ends (a road is still needed). Only real routes come back (the free steps are not legs)."""
    rs = _rows(root, "route")
    ca, cb = (([r["id"] for r in world._chain_rows(root.save, x)] if is_save(root) else []) or [x] for x in (a, b))
    es = rs + [{"a": x, "b": y, "minutes": 0, "up": 1} for c, o in ((ca, cb), (cb, ca)) for x, y in zip(c, c[1:])
               if y not in o]
    nodes = sorted({x for r in es for x in (r["a"], r["b"])} | {a})
    dist, prev, done = {a: 0}, {}, set()
    while True:
        cur = min((n for n in nodes if n in dist and n not in done), key=lambda n: (dist[n], n), default=None)
        if cur is None or cur == b:
            break
        done.add(cur)
        for r in es:
            if cur in (r["a"], r["b"]):
                nxt = r["b"] if r["a"] == cur else r["a"]
                if nxt not in dist or dist[cur] + r["minutes"] < dist[nxt]:
                    dist[nxt], prev[nxt] = dist[cur] + r["minutes"], (cur, r)
    out, n = [], b
    while n in prev:
        cur, r = prev[n]
        if not r.get("up"):
            out.insert(0, {**r, "from": cur, "to": n})
        n = cur
    return out if n == a and b != a else []


def _left(r: dict, i: int, road0: str) -> int:
    """A leg's road minutes; the first leg toward road0 (STATE position road=: the hero stopped on it) is half done.
    Shared by travel and road_minutes. Twin: rust explore::left."""
    return r["minutes"] // 2 if i == 0 and r["to"] == road0 else r["minutes"]


def road_minutes(root, a: str, b: str, speed_pct: int = 100, road0: str = "") -> int:
    """Travel time a -> b along known roads (_path legs, travel's per-leg rounding at the clamped speed); 0 = no road.
    road0 = the road the hero stopped on (_left: half done, as travel). engine's travel-time floor: a saved move between
    two places a road joins takes at least this long."""
    speed = max(skillfx.val(root, "explore.speed_min", D["speed_min"]),
                min(skillfx.val(root, "explore.speed_max", D["speed_max"]), int(speed_pct)))
    return sum(max(1, (_left(r, i, road0) * 100 + speed - 1) // speed)
               for i, r in enumerate(_path(root, a, b))) if a and b and a != b else 0


def floor_note(root, a: str, b: str, road: int, spent: int) -> str:
    """The travel-time floor's line (shown after the scene, the turn's clock row, the next CODE FACTS): road = the road's
    minutes a -> b, spent = what the turn itself took; the clock already moved on."""
    cal = clock.calendar(root)
    return _fill(D["floor_note"], {"tag": D["floor_tag"], "from": _name(root, a), "to": _name(root, b),
                                   "road": clock.span_text(road, cal), "spent": clock.span_text(spent, cal),
                                   "added": clock.span_text(road - spent, cal), "date": clock.render(clock.now(root), cal)})


def floor_lines(root, turn: int | None = None) -> list[str]:
    """/why: the travel-time floor lines code recorded in a turn file's deltas (default: the last turn)."""
    from ..core import records
    n = records._turn_no(_state(root)) if turn is None else turn
    text = records._read(root, f"TURNS/{n:04d}.md") or records._read(root, f"TURNS/T{n:04d}.md")
    return [c[2] for c in (records._cells(ln) for ln in text.split("\n")) if len(c) > 2 and c[2].startswith(D["floor_tag"])]


def _seed_cursor(root, seed, cursor) -> tuple[int, int]:
    if seed is None:
        from ..games import diceledger
        seed = diceledger.seed_of(root)
    if cursor is None:
        c = _state(root).get("rng_cursor", "").strip()
        cursor = int(c) if c.isdigit() else 0
    return seed, cursor


def _roll(root, action: str, stakes: str, target: int, cap: int, seed: int, cursor: int) -> dict:
    from ..social import karma   # karma.md: event luck, +-1 at band 2+ (lazy: karma -> ascend -> needs)
    return pipeline.roll_checks({"checks": [{
        "actor": "road", "action": action, "stakes": stakes, "capability": cap, "situational": karma.tilt(root, "luck"),
        "target": target,
        "opposed_by": "", "opp_capability": 0, "opp_situational": 0}]}, seed, cursor)[0]


def _rations(root, want: int) -> tuple[int, list[dict]]:
    """Eat up to `want` carried rations through needs.eat (hunger drops). -> (eaten, Records ops, one per item)."""
    from ..items import charsheet
    eaten, ops = 0, []
    for it in charsheet.parse(root)["items"]:
        if not any(w in it["item"].lower() for w in D["ration_words"]):
            continue
        k = 0
        while eaten < want and k < it["qty"] and "error" not in needs.eat(root, it["item"]):
            k, eaten = k + 1, eaten + 1
        if k:
            ops.append({"op": "item", "name": it["item"], "qty": -k, "why": "rations on the road (explore, code)"})
    return eaten, ops


def travel(root, to: str, speed_pct: int = 100, seed: int | None = None, cursor: int | None = None,
           level: str | None = None, capability: int = 0) -> dict:
    """A trip from here to a world place along known routes. speed_pct = the mount hook (100 on foot, 200 = twice
    as fast; clamped). Rolls each dangerous leg (2d6 + capability vs danger_target shifted by the dial); an ambush or
    encounter stops the trip halfway along that leg. Spends the time (clock.pass_time, which also stops at a timed
    event), ticks needs, eats one ration per ration_every minutes. -> {from, to, legs, planned, minutes, arrived, at,
    road, encounter, rolls (pipeline outcomes for diceledger.append), drawn, cursor, rations, short, hunger, fatigue,
    ops (Records: position + rations), note} or {error}: nothing changed."""
    a = _origin(root)
    if not a:
        return {"error": "the hero is not at a world place"}
    b = world.find(root.save, _txt(to)) if is_save(root) and _txt(to) else ""
    if not b or b == a:
        return {"error": f"'{to}' is not another world place"}
    path = _path(root, a, b)
    if not path:
        return {"error": f"no known route from {_name(root, a)} to {_name(root, b)} (the AI can add one)"}
    if len(path) > 1 and b not in known(root):
        return {"error": f"fast travel goes only to places the hero has been; {_name(root, b)} is not one yet"}
    speed = max(skillfx.val(root, "explore.speed_min", D["speed_min"]), min(skillfx.val(root, "explore.speed_max", D["speed_max"]), int(speed_pct)))
    seed, cursor = _seed_cursor(root, seed, cursor)
    lv = difficulty.read(root) if level is None else level
    legs, rolls, cum, stop, enc = [], [], 0, None, ""
    road0 = _pos(root).get("road", "")
    for i, r in enumerate(path):
        lm = max(1, (_left(r, i, road0) * 100 + speed - 1) // speed)   # going on after a stop: half done
        leg = {"from": r["from"], "to": r["to"], "minutes": lm, "danger": r["danger"], "result": ""}
        if r["danger"] > 0:
            o = _roll(root, f"the road to {_name(root, r['to'])}", "safe passage or an encounter",
                      difficulty.adjust_target(skillfx.val(root, "explore.danger_target", D["danger_target"][r["danger"]]), lv), capability, seed,
                      cursor + pipeline.drawn(rolls))
            rolls.append(o)
            leg["result"] = D["roll_result"].get(o["degree"], "quiet")
        legs.append(leg)
        if leg["result"] not in ("", "quiet"):
            stop, enc = cum + lm // 2, leg["result"]
            break
        cum += lm
    planned = cum if stop is None else stop
    shift = needs._int(_state(root).get(SHIFT)) or 0   # a skill's travel-time effect (apply_system), used up now
    planned = max(1, planned + shift) if planned else planned
    t0, cal = clock.now(root), clock.calendar(root)
    res = clock.pass_time(root, str(max(1, planned)), "travel_local" if planned <= D["local_max"] else "travel_far")
    used = res["minutes"]
    needs.tick(root, t0, t0 + used)
    at, road, cum = a, "", 0
    for leg in legs:
        if leg["result"] in ("", "quiet") and cum + leg["minutes"] <= used - shift:   # the shift is not distance
            cum += leg["minutes"]
            at = leg["to"]
            x, y = sorted((leg["from"], leg["to"]))
            _set(root, "route", "a=? AND b=?", (x, y), walked=_rows(root, "route", "WHERE a=? AND b=?", (x, y))[0]["walked"] + 1)
        else:
            road = leg["to"]
            break
    if not road:   # every road walked: the steps down the place tree to the goal are free
        at = b
    want = used // skillfx.val(root, "explore.ration_every", D["ration_every"])
    want -= want * ladder.efficiency(root, D["skills"]["travel"]["rations"]) // 100   # skill-ladder.md: survive
    eaten, rops = _rations(root, want)
    v = needs.values(root)
    hit = rolls[-1] if enc else None
    note = _fill(D["travel_note"], {
        "from": _name(root, a), "to": _name(root, b),
        "via": _fill(D["via"], {"via": ", ".join(_name(root, x["to"]) for x in path[:-1])}) if len(path) > 1 else "",
        "spent": clock.span_text(used, cal), "mode": _fill(D["mode"], {"speed": speed}) if speed != 100 else "",
        "where": _fill(D["on_road" if road else "arrived"], {"at": _name(root, at), "road": _name(root, road)}),
        "enc": _fill(D["enc_" + enc], {"road": _name(root, road), "total": hit["total"], "target": hit["target"]})
        if hit else "",
        "rations": (_fill(D["rations_note"], {"n": eaten}) if eaten else "")
        + (_fill(D["short_note"], {"n": want - eaten}) if want > eaten else ""),
        "hunger": needs.stage_name("hunger", v["hunger"]),   # live 12-16: words, never meter numbers in prose
        "fatigue": needs.stage_name("fatigue", v["fatigue"])}) + "\n" + res["note"]
    pos = f"location={at}" + (f", road={road}" if road else "")
    return {"from": a, "to": b, "legs": legs, "planned": planned, "minutes": used, "arrived": at == b, "at": at,
            "road": road, "encounter": enc, "rolls": rolls, "drawn": pipeline.drawn(rolls),
            "cursor": cursor + pipeline.drawn(rolls), "rations": eaten, "short": want - eaten, "hunger": v["hunger"],
            "fatigue": v["fatigue"], "note": note,
            "ops": [{"op": "field", "file": "STATE.md", "key": "position", "value": pos}] + rops
            + ([{"op": "field", "file": "STATE.md", "key": SHIFT, "value": "0"}] if shift else [])}


SHIFT = "travel_shift"   # STATE field: minutes the next trip gains (+) or saves (-), set by a skill use


def apply_system(root, op: dict) -> dict:
    """skillfx.md must-fix 5: a skill use's travel op (sizes clamped by the skill's envelope): minutes -> the next
    trip takes that many minutes more (+) or less (-) (STATE travel_shift, used up by travel); distance / reach -> the
    known routes up to that many hops from here are named. -> {ops, note} / {story} (neither key)."""
    mins = skillfx.sys_n(op, "minutes", "duration", default=0)
    hops = skillfx.sys_n(op, "distance", "reach", default=0)
    if not mins and not hops:
        return {"story": True}
    ops, notes = [], []
    if mins:
        total = (needs._int(_state(root).get(SHIFT)) or 0) + mins
        ops.append({"op": "field", "file": "STATE.md", "key": SHIFT, "value": str(total), "why": "skillfx travel"})
        notes.append(_fill(skillfx.T["sys_travel"], {"minutes": f"{total:+d}"}))
    if hops > 0:
        seen, edge = {_origin(root)}, [_origin(root)]
        for _ in range(hops):
            edge = [r["to"] for p in edge for r in routes(root, p) if r["to"] not in seen]
            seen.update(edge)
        names = sorted(_name(root, x) for x in seen - {_origin(root)})
        notes.append(_fill(skillfx.T["sys_reach"], {"n": hops, "list": ", ".join(names) or "-"}))
    return {"ops": ops, "note": " ".join(notes)}


def stir(root, p, seed: int | None = None, cursor: int | None = None, level: str | None = None,
         capability: int = 0) -> dict:
    """The AI's own surprise on the road / in a dungeon: {what, harm (bool)}. Harmless = logged as is. Harmful =
    priced fairly: a seeded roll (2d6 + capability vs the danger of the roads around here, min 1, shifted by the
    dial) decides hurt / grazed / avoided; at most one harmful stir per stir_every minutes. -> {what, harm, roll
    (pipeline outcome or None), drawn, cursor, result, note} or {error}."""
    if not isinstance(p, dict) or not _txt(p.get("what")):
        return {"error": "stir: needs {what, harm}"}
    what, harm = _txt(p.get("what")), p.get("harm") is True
    seed, cursor = _seed_cursor(root, seed, cursor)
    if not harm:
        return {"what": what, "harm": False, "roll": None, "drawn": 0, "cursor": cursor, "result": "none",
                "note": _fill(D["stir_none"], {"what": what})}
    now, last = clock.now(root), root.save.meta("explore_stir") if is_save(root) else None
    if last is not None and last.isdigit() and now - int(last) < D["stir_every"]:
        return {"error": _fill(D["stir_wait"], {"span": clock.span_text(int(last) + D["stir_every"] - now,
                                                                          clock.calendar(root))})}
    danger = max([1] + [r["danger"] for r in routes(root)])
    lv = difficulty.read(root) if level is None else level
    o = _roll(root, f"stirred: {what}", "harm or none", difficulty.adjust_target(skillfx.val(root, "explore.danger_target", D["danger_target"][danger]), lv),
              capability, seed, cursor)
    result = D["stir_result"].get(o["degree"], "avoided")
    if is_save(root):
        root.save.set_meta("explore_stir", str(now))
    return {"what": what, "harm": True, "roll": o, "drawn": len(o["dice"]), "cursor": cursor + len(o["dice"]),
            "result": result, "note": _fill(D["stir_roll"], {"what": what, "total": o["total"], "target": o["target"],
                                                             "result": result})}


# ---------------------------------------------------------------- CODE FACTS + prompts

def _room_label(r: dict) -> str:
    return f"{r['num']} \"{r['name']}\"" + (f" [locked: {r['key']}]" if r["key"] else "") + \
        (" [cleared]" if r["cleared"] else "")


def facts_lines(root) -> str:
    """clock.register(explore.facts_lines): the room the hero is in (or the dungeons at this place), the road the
    hero is on, and the known roads from here."""
    if not is_save(root):
        return ""
    pos, lines = _pos(root), []
    r = room(root, pos["here"]) if pos["here"].startswith("room:") else None
    if r:
        dg = dungeon(root, r["dungeon"])
        ways = [x for x in dg["rooms"] if x["id"] != r["id"] and
                (x["floor"] == r["floor"] or (x["floor"] == r["floor"] + 1 and x["num"] == 1))]
        lines.append(_fill(D["fact_room"], {
            "dungeon": dg["name"], "theme": dg["theme"], "boss": dg["boss"], "state": dg["state"], "floor": r["floor"],
            "floors": len(dg["floors"]), "floor_name": dg["floors"][r["floor"] - 1], "num": r["num"], "room": r["name"],
            "room_state": D["fact_stub"] if r["state"] == "stub" else "cleared" if r["cleared"] else "not cleared",
            "cleared": sum(x["cleared"] for x in dg["rooms"]), "total": len(dg["rooms"]),
            "exits": "; ".join(("floor %d room " % x["floor"] if x["floor"] != r["floor"] else "room ") + _room_label(x)
                               for x in ways) or "-"}))
        if r["state"] == "filled":
            c = r["contents"]
            lines.append(_fill(D["fact_contents"], {"desc": c["desc"], **{k: ", ".join(c[k]) or "-" for k in D["room_max"]}}))
        return "\n".join(lines)
    here = _origin(root)
    for dg in _rows(root, "dungeon", "WHERE place=?", (here,)):
        rs = _rows(root, "room", "WHERE dungeon=?", (dg["id"],))
        lines.append(_fill(D["fact_dungeon"], {"place": _name(root, here), "name": dg["name"], "theme": dg["theme"],
                                               "state": dg["state"], "cleared": sum(x["cleared"] for x in rs),
                                               "total": len(rs), "entrance": rs[0]["id"]}))
    if pos.get("road"):
        lines.append(_fill(D["fact_road"], {"at": _name(root, here), "road": _name(root, pos["road"])}))
    rs = routes(root, here)
    if rs:
        cal = clock.calendar(root)
        lines.append(_fill(D["fact_routes"], {"at": _name(root, here), "routes": "; ".join(
            f"{_name(root, x['to'])} ({clock.span_text(x['minutes'], cal)}, {D['danger_words'][x['danger']]}"
            + (", walked" if x["walked"] else "") + ")" for x in rs)}))
    return "\n".join(lines)


def _prompt(pid: str, root, extra: dict) -> str:
    from ..ai import prompts
    t = _tmpl(root)
    return _fill(prompts.get(pid), {"era": t["key"], "here": _name(root, _origin(root)) or "-", **extra})


def outline_prompt(root, place: str | None = None) -> str:
    """The dungeon outline instructions (prompts/explore/outline.md). Needs make_promptpack.py (integration)."""
    return _prompt("explore/outline", root, {"place": place or _origin(root) or "-", "max_floors": D["max_floors"],
                                             "max_rooms": D["max_rooms"]})


def ask_outline(root, p: dict) -> dict:
    """The AI's `dungeon` op without floors (a dungeon sighted, not yet outlined): remember the place (game.db meta
    dungeon_ask) so the idle wave asks the dungeon architect (outline_prompt) -> discover. -> {note}."""
    place = str(p.get("place") or "").strip() or _origin(root)
    root.save.set_meta("dungeon_ask", place or "-")
    return {"note": _fill(D["outline_asked"], {"place": place or "here"})}


def outline_ask(root) -> str:
    """The pending outline ask (ask_outline) as the full prompt + CODE FACTS, cleared once read; '' = none."""
    place = (root.save.meta("dungeon_ask") or "") if is_save(root) else ""
    if not place:
        return ""
    root.save.set_meta("dungeon_ask", "")
    from ..core import clock
    return outline_prompt(root, "" if place == "-" else place) + "\n\n" + clock.code_facts(root)


def keep_outline(root, text: str) -> list[str]:
    """The architect's reply -> discover; its errors (the ask retries once with them)."""
    from ..social import crew
    return discover(root, next((v for v in crew._objects(text) if isinstance(v, dict)), None))["errors"]


def room_prompt(root, rid: str) -> str:
    """The room fill instructions (prompts/explore/room.md) for a stub room, '' when it is not one."""
    r = room(root, rid)
    if r is None or r["state"] != "stub":
        return ""
    dg = dungeon(root, r["dungeon"])
    return _prompt("explore/room", root, {
        "room": r["name"], "num": r["num"], "floor": r["floor"], "floor_name": dg["floors"][r["floor"] - 1],
        "dungeon": dg["name"], "theme": dg["theme"], "boss": dg["boss"] if r["final"] else "-",
        "keys": ", ".join(sorted({x["key"] for x in dg["rooms"] if x["key"]})) or "-",
        **{f"max_{k}": v for k, v in D["room_max"].items()}})


def routes_prompt(root) -> str:
    """The road proposal instructions (prompts/explore/routes.md)."""
    return _prompt("explore/routes", root, {"danger_words": ", ".join(D["danger_words"])})


# ---------------------------------------------------------------- self-check (parity vectors)

VEC = Path(__file__).parent.parent / "data" / "explore_vectors.json"


def _scenario(v: dict) -> dict:
    """Run the vectors' save scenario; returns what the Rust twin must reproduce."""
    from ..core import store
    sc, got = v["scenario"], {}
    with store.tempdir() as d:
        save = store.Save.open(Path(d) / "vale")
        root = save.root
        assert world.store_world(save, v["world"]) == [], world.store_world(save, v["world"])
        for name, text in sc["files"].items():
            (root / name).write_text(text, encoding="utf-8")
        seed, cur = sc["seed"], 0
        got["routes"] = [add_route(root, p) for p in sc["routes"]]
        got["facts0"] = facts_lines(root)
        trips = []
        for to, speed in sc["trips"]:
            t = travel(root, to, speed, seed, cur)
            cur = t.get("cursor", cur)
            if "ops" in t:   # Records would apply the position op; the scenario writes it straight
                st = (root / "STATE.md").read_text(encoding="utf-8")
                old = next(x for x in st.split("\n") if x.startswith("| position |"))
                (root / "STATE.md").write_text(st.replace(old, f"| position | {t['ops'][0]['value']} |"), encoding="utf-8")
            trips.append(t)
        got["trips"] = trips
        # the travel-time floor's road time (engine-fixes-2026-12-15.md): places inside places use the roads around them
        # [a, b, speed(, road0)]: a stop on the road (position road=) leaves its first leg half done
        got["road_minutes"] = [road_minutes(root, *x) for x in sc["road_minutes"]]
        got["floor_note"] = floor_note(root, "loc:greyhold-gate", "village:fenwick", got["road_minutes"][0], 15)
        got["known"] = known(root)
        got["facts1"] = facts_lines(root)
        stirs = []
        for p in sc["stirs"]:
            s = stir(root, p, seed, cur)
            cur = s.get("cursor", cur)
            stirs.append(s)
        got["stirs"] = stirs
        got["discover"] = [discover(root, p) for p in sc["dungeons"]]
        # a sighted dungeon (a `dungeon` op without floors): the outline ask waits in meta, is read once, the reply
        # goes through discover (python-only asserts; rust: explore_outline_ask)
        assert "architect" in ask_outline(root, {"name": "a ruin"})["note"]
        ask = outline_ask(root)
        assert ask.startswith("You are the dungeon architect") and outline_ask(root) == "", ask[:200]
        assert keep_outline(root, "no json here") == ["dungeon: needs a JSON object"]
        steps = []
        for op, rid, data in sc["steps"]:
            if op == "files":
                for name, text in data.items():
                    (root / name).write_text(text, encoding="utf-8")
                continue
            r = {"enter": lambda: enter(root, rid), "fill": lambda: fill_room(root, rid, data),
                 "clear": lambda: clear(root, rid), "facts": lambda: facts_lines(root)}[op]()
            if op == "enter" and "ops" in r:
                st = (root / "STATE.md").read_text(encoding="utf-8")
                old = next(x for x in st.split("\n") if x.startswith("| position |"))
                (root / "STATE.md").write_text(st.replace(old, f"| position | {r['ops'][0]['value']} |"), encoding="utf-8")
            steps.append(r)
        got["steps"] = steps
        got["doc"] = save.get(DOC).decode("utf-8")
        before = [_rows(root, t) for t in T]
        with save.tx():
            for t in T:
                save.con.execute(f"DROP TABLE {t}")
        got["reimport"] = [_rows(root, t) for t in T] == before
    return json.loads(json.dumps(got))


def check(regen: bool = False) -> None:
    v = json.loads(VEC.read_text(encoding="utf-8"))
    got = _scenario(v)
    if regen:
        v["want"] = got
        VEC.write_text(json.dumps(v, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print("explore vectors regenerated")
        return
    for k, w in v["want"].items():
        assert got[k] == w, (k, got[k], w)
    # invariants: bad input stores nothing, harm only with a roll, loot only on clear, rooms lock once filled
    assert any(r["errors"] for r in got["routes"]) and any(not r["errors"] for r in got["routes"])
    assert any("error" in t for t in got["trips"]) and any(t.get("arrived") for t in got["trips"])
    assert all(s["roll"] is not None for s in got["stirs"] if s.get("harm"))
    assert any("error" in s for s in got["stirs"]), "the stir cooldown held"
    assert any(d["errors"] for d in got["discover"]) and any(d["dungeon"] for d in got["discover"])
    assert any(isinstance(s, dict) and s.get("dungeon_cleared") for s in got["steps"])
    assert got["reimport"]
    print("explore check ok")


if __name__ == "__main__":
    check("--regen" in sys.argv)
