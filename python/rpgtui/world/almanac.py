"""Calendar life (docs/features/calendar-codex.md, Phase 3 wave 2). The AI invents festivals, market days and holy days
per era / place as JSON; code validates them and keeps them as RECURRING events on the code clock (weekly / monthly /
yearly, 1-7 days long), says what is on today and soon where the hero stands (CODE FACTS), and shifts NPC routines on
those days: an event's `shifts` replace the base `routine` table rows of the NPCs it names, only on its days.

Named almanac (not calendar) so it never shadows the stdlib module or clock.calendar(). Truth = the `almanac` table
in game.db (ensure_schema); ALMANAC.md is its .md copy (export / import round trip, like QUESTS.md). Tuning + text:
data/almanac.json. Twin: rust/src/world/almanac.rs (parity: data/almanac_vectors.json).
Self-check: `python -m rpgtui.world.almanac` (--regen rewrites the expected values).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from ..core import clock
from . import world
from ..core.store import is_save

D = json.loads((Path(__file__).parent.parent / "data" / "almanac.json").read_text(encoding="utf-8"))
DOC = "ALMANAC.md"
COLS = ("id", "kind", "title", "place", "recur", "month", "day", "days", "about", "shifts", "since")
SQL = ("CREATE TABLE IF NOT EXISTS almanac (id TEXT PRIMARY KEY, ord INTEGER, kind TEXT, title TEXT, place TEXT, "
       "recur TEXT, month INTEGER, day INTEGER, days INTEGER, about TEXT, shifts TEXT, since INTEGER)")


def _txt(v) -> str:
    """One clean line: whitespace collapsed, '|' -> '/', at most text_max characters."""
    s = " ".join(str(v).split()).replace("|", "/") if isinstance(v, (str, int)) and not isinstance(v, bool) else ""
    return s[:D["text_max"]].strip()


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def _int(v) -> int | None:
    return v if isinstance(v, int) and not isinstance(v, bool) else None


def _fill(s: str, v: dict) -> str:
    for k, x in v.items():
        s = s.replace("{" + k + "}", str(x))
    return s


def _hhmm(s: str, cal: dict) -> bool:
    m = re.fullmatch(r"([0-9]{1,2}):([0-9]{2})", s)
    return bool(m) and int(m.group(1)) < cal["hours"] and int(m.group(2)) < 60


# ---------------------------------------------------------------- calendar geometry (pure)

def months_in_year(cal: dict) -> int:
    return 12 if cal.get("gregorian") else -(-cal["year_length"] // cal["month"])


def date_of(day: int, cal: dict) -> list[int]:
    """Absolute day -> [year index or real year, month 1.., day of month 1.., weekday 1..week, month length]."""
    day = max(0, day)
    if cal.get("gregorian"):
        z = clock._days_from_civil(*cal["gregorian"]) + day
        y, m, d = clock._civil_from_days(z)
        nxt = clock._days_from_civil(y + (m == 12), m % 12 + 1, 1)
        return [y, m, d, (z + 3) % 7 + 1, nxt - clock._days_from_civil(y, m, 1)]
    year, doy = divmod(day, cal["year_length"])
    mi, md = divmod(doy, cal["month"])
    return [year, mi + 1, md + 1, day % cal["week"] + 1, min(cal["month"], cal["year_length"] - mi * cal["month"])]


def starts(ev: dict, day: int, cal: dict) -> bool:
    """Does the event begin on this absolute day? (a day past the month's end = the month's last day)"""
    if day < 0:
        return False
    _y, m, md, wd, mlen = date_of(day, cal)
    if ev["recur"] == "weekly":
        return wd == ev["day"]
    if ev["recur"] == "monthly":
        return md == min(ev["day"], mlen)
    return m == ev["month"] and md == min(ev["day"], mlen)


def day_n(ev: dict, day: int, cal: dict) -> int:
    """Which day of the event this is (1..days), 0 when it is not on."""
    return next((k + 1 for k in range(ev["days"]) if starts(ev, day - k, cal)), 0)


# ---------------------------------------------------------------- the table + its .md copy

def _parse_doc(text: str) -> list[tuple]:
    out = []
    for line in text.split("\n"):
        c = [x.strip() for x in line.strip().strip("|").split("|")]
        if len(c) == len(COLS) and all(x.isdigit() for x in (c[5], c[6], c[7])):
            out.append((*c[:5], int(c[5]), int(c[6]), int(c[7]), c[8], c[9], int(c[10]) if c[10].isdigit() else 0))
    return out


def ensure_schema(con) -> None:
    """Create the almanac table; a save without it (new, or just imported from .md) fills it from ALMANAC.md."""
    if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='almanac'").fetchone():
        return
    con.execute(SQL)
    r = con.execute("SELECT body FROM doc WHERE path=?", (DOC,)).fetchone()
    for i, row in enumerate(_parse_doc(bytes(r[0]).decode("utf-8", errors="replace") if r else "")):
        con.execute(f"INSERT OR REPLACE INTO almanac(ord, {', '.join(COLS)}) VALUES ({', '.join('?' * 12)})", (i, *row))


def _ev(r) -> dict:
    e = dict(zip(COLS, r))
    e["shifts"] = json.loads(e["shifts"] or "[]")
    return e


def events(root) -> list[dict]:
    """Every almanac event, in the order they were added."""
    if not is_save(root):
        return []
    with root.save.tx():
        ensure_schema(root.save.con)
        return [_ev(r) for r in root.save.con.execute(f"SELECT {', '.join(COLS)} FROM almanac ORDER BY ord")]



def _save_doc(root) -> None:
    rows = root.save.con.execute(f"SELECT {', '.join(COLS)} FROM almanac ORDER BY ord").fetchall()
    root.save.put(DOC, D["doc_head"] + "".join("| " + " | ".join("" if x is None else str(x) for x in r) + " |\n"
                                               for r in rows))


# ---------------------------------------------------------------- the AI's proposal

def validate(root, p) -> dict:
    """An AI almanac proposal -> {event (or None), errors, notes}. Proposal: {id?, kind festival|market|holy|other,
    title, place? (a world-tree place; empty = everywhere), recur weekly|monthly|yearly, month? (yearly), day,
    days? (1-7), about (what people do), shifts? [{npc, from 'HH:MM', to 'HH:MM', place}]}. days and the shift
    list are clamped with a note; anything else wrong rejects it."""
    if not isinstance(p, dict):
        return {"event": None, "errors": ["event: needs a JSON object"], "notes": []}
    errs, notes = [], []
    cal = clock.calendar(root)
    kind = p.get("kind") or "festival"
    if kind not in D["kinds"]:
        errs.append(f"kind: '{kind}' is not one of {', '.join(D['kinds'])}")
    title = _txt(p.get("title"))
    if not title:
        errs.append("title: required")
    recur = p.get("recur")
    if recur not in D["recurs"]:
        errs.append(f"recur: one of {', '.join(D['recurs'])}")
    week, mlen, mcount = (7, 31, 12) if cal.get("gregorian") else (cal["week"], cal["month"], months_in_year(cal))
    day, month = _int(p.get("day")), _int(p.get("month")) or 0
    hi = week if recur == "weekly" else mlen
    if day is None or not 1 <= day <= hi:
        errs.append(f"day: a whole number 1-{hi}" + (" (weekday)" if recur == "weekly" else " (day of the month)"))
    if recur == "yearly" and not 1 <= month <= mcount:
        errs.append(f"month: a whole number 1-{mcount}")
    if recur != "yearly":
        month = 0
    days = _int(p.get("days")) or 1
    if not 1 <= days <= D["max_days"]:
        nd = max(1, min(D["max_days"], days))
        notes.append(f"days {days} -> {nd}")
        days = nd
    place = _txt(p.get("place"))
    if place and is_save(root):
        pid = world.find(root.save, place)
        if not pid:
            errs.append(f"place: '{place}' is not in the world tree (use a place id, or leave it empty for everywhere)")
        place = pid or place
    elif place:
        errs.append("place: needs the app's world tree (leave it empty for everywhere)")
    shifts = []
    raw = p.get("shifts") or []
    if not isinstance(raw, list):
        errs.append("shifts: a list of {npc, from, to, place}")
        raw = []
    if len(raw) > D["max_shifts"]:
        notes.append(f"shifts cut to {D['max_shifts']}")
        raw = raw[:D["max_shifts"]]
    for s in raw:
        s = s if isinstance(s, dict) else {}
        row = [_txt(s.get("npc")), _txt(s.get("from")), _txt(s.get("to")), _txt(s.get("place"))]
        if not row[0] or not row[3] or not _hhmm(row[1], cal) or not _hhmm(row[2], cal):
            errs.append("shifts: each needs npc, place and from / to as HH:MM")
            break
        shifts.append(row)
    if errs:
        return {"event": None, "errors": errs, "notes": notes}
    raw_id = _txt(p.get("id")).rsplit(":", 1)[-1]
    e = {"id": "cal:" + (_slug(raw_id) or _slug(title) or "event"), "kind": kind, "title": title, "place": place,
         "recur": recur, "month": month, "day": day, "days": days, "about": _txt(p.get("about")), "shifts": shifts,
         "since": clock.now(root)}
    return {"event": e, "errors": [], "notes": notes}


def add(root, p) -> dict:
    """Validate + store (same id = the AI revising its event: replaced in place, with a note). -> the validate dict;
    with errors nothing is stored."""
    v = validate(root, p)
    if v["errors"]:
        return v
    if not is_save(root):
        return {**v, "event": None, "errors": ["the almanac needs the app's game.db"]}
    e = v["event"]
    with root.save.tx():
        con = root.save.con
        ensure_schema(con)
        old = con.execute("SELECT ord FROM almanac WHERE id=?", (e["id"],)).fetchone()
        if old:
            v["notes"].append(f"{e['id']} replaced")
        o = old[0] if old else con.execute("SELECT COALESCE(MAX(ord), -1) + 1 FROM almanac").fetchone()[0]
        row = [e[k] for k in COLS]
        row[COLS.index("shifts")] = json.dumps(e["shifts"], separators=(",", ":"), ensure_ascii=False)
        con.execute(f"INSERT OR REPLACE INTO almanac(ord, {', '.join(COLS)}) VALUES ({', '.join('?' * 12)})", (o, *row))
        _save_doc(root)
    return v


# ---------------------------------------------------------------- what is on

def _state(root) -> dict:
    from ..core.engine_native import state_map
    return state_map(root) if (root / "STATE.md").is_file() else {}


def _chain(root, place: str | None) -> list[dict]:
    """The world-tree rows from the place (default: where the hero is) up to the top."""
    if not is_save(root):
        return []
    key = place if place is not None else world.here(_state(root).get("position", ""))
    pid = world.find(root.save, key) if key else ""
    return world._chain_rows(root.save, pid) if pid else []


def _here_ok(e: dict, ids: list[str]) -> bool:
    return not e["place"] or e["place"] in ids


def today(root, place: str | None = None, day: int | None = None) -> list[dict]:
    """Events on today (or `day`) that hold at the place (default: the hero's): each event + day_n (1..days)."""
    cal = clock.calendar(root)
    day = clock.now(root) // clock.day_minutes(cal) if day is None else day
    ids = [r["id"] for r in _chain(root, place)]
    return [{**e, "day_n": n} for e in events(root) if _here_ok(e, ids) and (n := day_n(e, day, cal))]


def upcoming(root, place: str | None = None, days: int | None = None) -> list[dict]:
    """Events that begin in the next `days` (default soon_days) days at the place, soonest first: each event +
    in (days from today) + date (its first day, rendered)."""
    cal = clock.calendar(root)
    d0 = clock.now(root) // clock.day_minutes(cal)
    ids = [r["id"] for r in _chain(root, place)]
    out = []
    for e in events(root):
        if not _here_ok(e, ids):
            continue
        k = next((k for k in range(1, (days or D["soon_days"]) + 1) if starts(e, d0 + k, cal)), 0)
        if k:
            out.append({**e, "in": k, "date": clock.render((d0 + k) * clock.day_minutes(cal), cal).rsplit(" · ", 1)[0]})
    return sorted(out, key=lambda x: x["in"])


def routines(root, day: int | None = None) -> list[dict]:
    """The NPC routines for a day: the base `routine` table rows, except that an NPC named in a shift of an event on
    that day (anywhere) follows the shift rows instead. -> [{npc, from, to, place, why ('' = base, else event id)}]."""
    if not is_save(root):
        return []
    cal = clock.calendar(root)
    day = clock.now(root) // clock.day_minutes(cal) if day is None else day
    shift = [{"npc": n, "from": a, "to": b, "place": pl, "why": e["id"]}
             for e in events(root) if day_n(e, day, cal) for n, a, b, pl in e["shifts"]]
    moved = {s["npc"] for s in shift}
    with root.save.tx():
        base = root.save.con.execute("SELECT npc, from_time, to_time, place FROM routine ORDER BY rowid").fetchall()
    return [{"npc": n, "from": a or "", "to": b or "", "place": pl or "", "why": ""}
            for n, a, b, pl in base if n not in moved] + shift


def facts_lines(root) -> str:
    """clock.register(almanac.facts_lines): what is on today where the hero is (with the NPC shifts) + soon."""
    if not is_save(root):
        return ""
    if not events(root):
        return D["fact_none"]
    names = {r["id"]: r["name"] for r in _chain(root, None)}

    def where(e):
        return D["fact_where_all"] if not e["place"] else _fill(D["fact_where"], {"name": names.get(e["place"], e["place"])})

    lines = []
    for e in today(root):
        sh = "; ".join(_fill(D["fact_shift"], {"npc": n, "place": pl, "from": a, "to": b}) for n, a, b, pl in e["shifts"])
        lines.append(_fill(D["fact_today"], {
            "title": e["title"], "kind": e["kind"], "where": where(e), "about": e["about"] or "-",
            "span": _fill(D["fact_span"], {"n": e["day_n"], "days": e["days"]}) if e["days"] > 1 else "",
            "shifts": _fill(D["fact_shifts"], {"list": sh}) if sh else ""}))
    for e in upcoming(root):
        lines.append(_fill(D["fact_soon"], {"title": e["title"], "kind": e["kind"], "where": where(e), "n": e["in"],
                                            "date": e["date"]}))
    return "\n".join(lines[:D["max_facts"]])


def propose_prompt(root) -> str:
    """The calendar giver's instructions (prompts/almanac/propose.md) with this world's era and calendar shape.
    Needs make_promptpack.py to have sealed the prompt (integration)."""
    from ..ai import prompts
    cal = clock.calendar(root)
    era = (root.save.meta("world_era") if is_save(root) else None) or world.D["default"]
    if cal.get("gregorian"):
        shape = "Gregorian: 7-day weeks (weekday 1 = Monday), 12 months of 28-31 days"
    else:
        names = ", ".join(cal.get("months") or []) or "numbered"
        shape = (f"{cal['week']}-day weeks, {months_in_year(cal)} months of {cal['month']} days "
                 f"({cal['year_length']} days a year); month names: {names}")
    here = world.here(_state(root).get("position", ""))
    return _fill(prompts.get("almanac/propose"), {
        "era": era, "calendar": shape, "here": here or "-", "max_days": D["max_days"], "max_shifts": D["max_shifts"],
        "known": ", ".join(f"{e['id']} ({e['title']})" for e in events(root)) or "none"})


# ---------------------------------------------------------------- self-check (parity vectors)

VEC = Path(__file__).parent.parent / "data" / "almanac_vectors.json"


def _scenario(v: dict) -> dict:
    from ..core import store
    sc, got = v["scenario"], {}
    with store.tempdir() as d:
        save = store.Save.open(Path(d) / "vale")
        root = save.root
        assert world.store_world(save, v["world"]) == []
        for name, text in sc["files"].items():
            (root / name).write_text(text, encoding="utf-8")
        with save.tx():
            save.con.executemany("INSERT INTO routine(npc, from_time, to_time, place) VALUES (?,?,?,?)", sc["routine"])
        got["none"] = facts_lines(root)
        got["adds"] = [add(root, p) for p in sc["proposals"]]
        got["days"] = {}
        for k in sc["days"]:
            clock.set_now(root, k * 1440 + 600)
            got["days"][str(k)] = {"today": today(root), "upcoming": upcoming(root), "routines": routines(root),
                                   "facts": facts_lines(root)}
        got["greyhold"] = today(root, "city:greyhold", sc["greyhold_day"])
        got["doc"] = save.get(DOC).decode("utf-8")
        log = events(root)
        with save.tx():
            save.con.execute("DROP TABLE almanac")
        got["reimport"] = events(root) == log
    return json.loads(json.dumps(got))


def check(regen: bool = False) -> None:
    v = json.loads(VEC.read_text(encoding="utf-8"))
    for c in v["date_of"]:
        cal = clock.parse_calendar(c["calendar"], c["epoch"])
        got = [date_of(dd, cal) for dd in c["days"]]
        if regen:
            c["want"] = got
        assert got == c["want"], (c, got)
    for c in v["starts"]:
        cal = clock.parse_calendar(c["calendar"], c["epoch"])
        got = [dd for dd in range(c["range"][0], c["range"][1]) if starts(c["event"], dd, cal)]
        if regen:
            c["want"] = got
        assert got == c["want"], (c, got)
    got = _scenario(v)
    if regen:
        v["want"] = got
        VEC.write_text(json.dumps(v, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print("almanac vectors regenerated")
        return
    for k, w in v["want"].items():
        assert got[k] == w, (k, got[k], w)
    # invariants: bad proposals store nothing, a festival day moves its NPC, other days keep the base routine
    assert any(a["errors"] for a in got["adds"]) and got["reimport"]
    assert any(r["why"] for d in got["days"].values() for r in d["routines"])
    assert any(not any(r["why"] for r in d["routines"]) for d in got["days"].values())
    print("almanac check ok")


if __name__ == "__main__":
    check("--regen" in sys.argv)
