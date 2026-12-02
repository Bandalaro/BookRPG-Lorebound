"""Code clock + time costs (docs/features/code-clock-2a.md, Phase 2a). The app's code owns the in-world time:

- one absolute minute counter per campaign (game.db meta `minute`; migrated once from STATE absolute_day + the HH:MM
  in world_date), the campaign calendar from CAMPAIGN.md (`calendar`, `epoch`; any era), world_date rendered by code;
- the AI proposes minutes + an action kind per turn, code clamps them into data/clock.json `actions` (advance);
- /wait, /timeskip, sleep and training durations are parsed + spent by code (pass_time), stopping at a timed event;
- timed events (`timed_event` table, at = absolute minute) fire when their minute comes (events_due). Turn-keyed
  crew events (`event`, crew.due_events) keep working unchanged;
- CODE FACTS: code_facts(root) is the block every agent prompt gets. Other tracks add lines with register(fn).

`root` is the campaign as the app passes it (a game.db VPath, or a plain folder: then nothing persists and the
minute is derived from STATE.md each call). Twin: rust/src/core/clock.rs. Self-check: `python -m rpgtui.core.clock`.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .store import is_save

D = json.loads((Path(__file__).parent.parent / "data" / "clock.json").read_text(encoding="utf-8"))
ACTIONS: dict[str, list[int]] = D["actions"]
EVENT_SQL = ("CREATE TABLE IF NOT EXISTS timed_event (id TEXT PRIMARY KEY, at INTEGER, place TEXT, who TEXT, "
             "what TEXT, state TEXT)")   # at = absolute minute (crew's `event` table stays turn-keyed)


# ---------------------------------------------------------------- calendar

def _digits(s: str) -> bool:
    return bool(s) and all(c in "0123456789" for c in s)


def _int(s: str) -> int | None:
    """The ASCII digits at the start of s (after spaces), else None."""
    t = (s or "").lstrip()
    n = len(t) - len(t.lstrip("0123456789"))
    return int(t[:n]) if n else None


def _words(text: str) -> list[str]:
    """ASCII letter/digit runs (everything else separates)."""
    return re.findall(r"[A-Za-z0-9]+", text or "")


def _month_no(name: str) -> int:
    low = [n.lower() for n in D["gregorian_months"]]
    return low.index(name.lower()) + 1 if name.lower() in low else 0


def _greg_date(text: str) -> list[int] | None:
    """[y, m, d] from '2146-01-01', '1 January 2146' or 'January 1, 2146' in text, else None."""
    for tok in re.split(r"[^A-Za-z0-9-]+", text or ""):
        p = tok.split("-")
        if len(p) == 3 and all(_digits(x) for x in p) and len(p[0]) <= 6 and len(p[1]) <= 2 and len(p[2]) <= 2:
            return [int(p[0]), int(p[1]), int(p[2])]
    w = _words(text)
    small = lambda x: _digits(x) and len(x) <= 2      # noqa: E731
    year = lambda x: _digits(x) and len(x) <= 6       # noqa: E731
    for i, t in enumerate(w):
        m = _month_no(t)
        if not m:
            continue
        if i >= 1 and small(w[i - 1]) and i + 1 < len(w) and year(w[i + 1]):
            return [int(w[i + 1]), m, int(w[i - 1])]
        if i + 2 < len(w) and small(w[i + 1]) and year(w[i + 2]):
            return [int(w[i + 2]), m, int(w[i + 1])]
    return None


def _kv(text: str) -> dict:
    """`key=value` pairs split on , and ; (key = the last word before =, lowercased)."""
    out = {}
    for seg in re.split(r"[,;]", text or ""):
        if "=" not in seg:
            continue
        k, v = seg.split("=", 1)
        k = (k.split() or [""])[-1].lower()
        if k and all(c.isascii() and (c.isalpha() or c == "_") for c in k):
            out.setdefault(k, v.strip())
    return out


def _era(epoch: str) -> tuple[str, int] | None:
    """('Year', 312) from 'Year 312': the first all-digit word after a Capitalised word (+ the Capitalised words
    right before it)."""
    w = epoch.replace('"', " ").split()
    cap = lambda x: x[:1].isascii() and x[:1].isupper()   # noqa: E731
    for i in range(1, len(w)):
        n = w[i].rstrip(",;:).")
        if _digits(n) and cap(w[i - 1]):
            j = i - 1
            while j > 0 and cap(w[j - 1]) and not w[j - 1].endswith((",", ";", ":", ".")):
                j -= 1
            return " ".join(w[j:i]).rstrip("."), int(n)
    return None


def parse_calendar(calendar: str = "", epoch: str = "") -> dict:
    """CAMPAIGN.md `calendar` + `epoch` -> the calendar dict. calendar: `key=value` pairs (week, month, year_length,
    hours, era, start_year, months=Frost|Thaw|..., start=<gregorian date>) or the word gregorian; epoch: 'Year 312'
    (era + first year), or a Gregorian date ('1 January 2146' -> real months + leap years from that day).
    Unknown / bad values = defaults."""
    cal = dict(D["calendar_default"], months=[], gregorian=None)
    c, e = (calendar or "").strip().strip('"'), (epoch or "").strip().strip('"')
    kv = _kv(c)
    for k in ("week", "month", "year_length", "hours"):
        n = _int(kv.get(k, ""))
        if n:
            cal[k] = n
    if kv.get("months"):
        cal["months"] = [x.strip() for x in re.split(r"[|/]", kv["months"]) if x.strip()]
    g = _greg_date(kv.get("start", "")) or _greg_date(e)
    if g or "gregorian" in c.lower():
        cal.update(gregorian=g or [_int(kv.get("start_year", "")) or 2000, 1, 1], hours=24, week=7)
        return cal
    era = _era(e)
    if era:
        cal["era"], cal["start_year"] = era
    elif e:
        cal["era"] = e.split("(")[0].strip().strip("\"'").strip()[:24]
    if "era" in kv:
        cal["era"] = kv["era"].strip("\"'")
    sy = kv.get("start_year", "").strip()
    n = _int(sy[1:] if sy.startswith("-") else sy)
    if n is not None:
        cal["start_year"] = -n if sy.startswith("-") else n   # signed: an anchor can sit before year 0
    return cal


def calendar(root) -> dict:
    """The campaign's calendar from CAMPAIGN.md (defaults when there is none)."""
    from . import engine_native
    c = engine_native.state_map(root, "CAMPAIGN.md") if (root / "CAMPAIGN.md").is_file() else {}
    return parse_calendar(c.get("calendar", ""), c.get("epoch", ""))


def day_minutes(cal: dict) -> int:
    return cal["hours"] * 60


def _days_from_civil(y: int, m: int, d: int) -> int:   # H. Hinnant; = rust clock::days_from_civil
    y -= m <= 2
    era = (y if y >= 0 else y - 399) // 400
    yoe = y - era * 400
    doy = (153 * (m + (-3 if m > 2 else 9)) + 2) // 5 + d - 1
    return era * 146097 + yoe * 365 + yoe // 4 - yoe // 100 + doy - 719468


def _civil_from_days(z: int) -> tuple[int, int, int]:
    z += 719468
    era = (z if z >= 0 else z - 146096) // 146097
    doe = z - era * 146097
    yoe = (doe - doe // 1460 + doe // 36524 - doe // 146096) // 365
    doy = doe - (365 * yoe + yoe // 4 - yoe // 100)
    mp = (5 * doy + 2) // 153
    d = doy - (153 * mp + 2) // 5 + 1
    m = mp + 3 if mp < 10 else mp - 9
    return yoe + era * 400 + (m <= 2), m, d


def render(minute: int, cal: dict) -> str:
    """world_date text for an absolute minute: 'Year 312 · 3/14 · 06:30', '14 Frost' with month names,
    '12 January 2146 · 06:12' on a Gregorian calendar."""
    dm = day_minutes(cal)
    day, mod = divmod(max(0, minute), dm)
    hm = f"{mod // 60:02d}:{mod % 60:02d}"
    if cal.get("gregorian"):
        y, m, d = _civil_from_days(_days_from_civil(*cal["gregorian"]) + day)
        return f"{d} {D['gregorian_months'][m - 1]} {y} · {hm}"
    year, doy = divmod(day, cal["year_length"])
    mi, md = divmod(doy, cal["month"])
    y = f"{cal['era']} {cal['start_year'] + year}".strip()
    names = cal.get("months") or []
    date = f"{md + 1} {names[mi]}" if mi < len(names) else f"{mi + 1}/{md + 1}"
    return f"{y} · {date} · {hm}"


def day_part(minute: int, cal: dict) -> str:
    pos = (max(0, minute) % day_minutes(cal)) * 1440 // day_minutes(cal)
    return [name for start, name in D["day_parts"] if start <= pos][-1]


def span_text(minutes: int, cal: dict) -> str:
    """'3 days 2 hours', '45 minutes', 'no time' (days in the calendar's day length)."""
    d, rest = divmod(max(0, minutes), day_minutes(cal))
    parts = [(d, "day"), (rest // 60, "hour"), (rest % 60, "minute")]
    return " ".join(f"{n} {w}{'s' if n != 1 else ''}" for n, w in parts if n) or "no time"


# ---------------------------------------------------------------- durations

def parse_duration(text, cal: dict | None = None) -> int | None:
    """'2 hours', 'a night', '3 days', 'half an hour', 'an hour and a half', '1h30', '90' (bare = minutes) ->
    minutes (week / month / year from the calendar). None when unreadable (an unknown word, nothing to count)."""
    if isinstance(text, int) and not isinstance(text, bool):
        return max(0, text)
    cal = cal or parse_calendar()
    dm = day_minutes(cal)
    base = {"minute": 1, "hour": 60, "day": dm, "week": cal["week"] * dm, "month": cal["month"] * dm,
            "year": cal["year_length"] * dm, "night": D["night_minutes"], "fortnight": 2 * cal["week"] * dm}
    total, pend, art, last, seen = 0.0, None, False, 0, False
    for tok in re.findall(r"[0-9]+(?:\.[0-9]+)?|[a-z]+", str(text or "").lower()):
        if tok[0].isdigit():
            pend, art = float(tok), False
        elif tok in D["units"]:
            f = base[D["units"][tok]]
            total += (1.0 if pend is None else pend) * f
            pend, art, last, seen = None, False, f, True
        elif tok in D["numbers"]:
            v = float(D["numbers"][tok])
            if tok in ("a", "an"):
                if pend is None:
                    pend, art = 1.0, True
            elif v < 1:
                pend, art = (v if pend is None or art else pend + v), False
            else:
                pend, art = v, False
        elif tok not in D["skip"]:
            return None
    if pend is not None and not art:
        total += pend * last if pend < 1 and last else pend
        seen = True
    return int(total + 0.5) if seen else None


# ---------------------------------------------------------------- the counter

def _state(root) -> dict:
    from . import engine_native
    return engine_native.state_map(root) if (root / "STATE.md").is_file() else {}


def _hhmm(text: str) -> int:
    """Minutes of the first H:MM / HH:MM in text (1-2 digits, ':', exactly 2 digits), else 0."""
    for i, ch in enumerate(text):
        if ch != ":":
            continue
        a = i
        while a > 0 and text[a - 1] in "0123456789":
            a -= 1
        b = i + 1
        while b < len(text) and text[b] in "0123456789":
            b += 1
        if 1 <= i - a <= 2 and b - i - 1 == 2:
            return int(text[a:i]) * 60 + int(text[i + 1:b])
    return 0


def derive_minute(root, cal: dict | None = None) -> int:
    """The minute the save's text implies: STATE absolute_day * day length + the HH:MM in world_date (0 when the day
    is missing / not a number, e.g. 'unverified')."""
    cal = cal or calendar(root)
    st = _state(root)
    day = _int(st.get("absolute_day", "").strip().strip('"'))
    if day is None:
        return 0
    tod = _hhmm(st.get("world_date", ""))
    return day * day_minutes(cal) + min(tod, day_minutes(cal) - 1)


def now(root) -> int:
    """The absolute minute. game.db: meta `minute` (migrated once from the save text); a plain folder: derived."""
    if is_save(root):
        v = root.save.meta("minute")
        if v is not None and _digits(v):
            return int(v)
        m = derive_minute(root)
        root.save.set_meta("minute", str(m))
        return m
    return derive_minute(root)


ANCHOR_SKIP = ("day", "days", "week", "month", "turn", "hour", "night", "morning", "evening")


def anchor(root) -> str:
    """Existing saves (integration decision, code-clock-2a.md): the first time code takes over the clock it keeps the
    year + era the save already shows. When STATE world_date names an era + year (or a Gregorian date) that render()
    would not give, CAMPAIGN.md `calendar` gets `era=<shown>, start_year=<year at day 0>` (or `start=YYYY-MM-DD`)
    appended. Returns the new calendar value ('' = nothing to do). Skipped once the calendar has start_year / start /
    gregorian (anchored or explicit). Twin: rust clock::anchor."""
    from . import engine_native, tools
    if not (root / "CAMPAIGN.md").is_file():
        return ""
    c = engine_native.state_map(root, "CAMPAIGN.md")
    text = c.get("calendar", "").strip().strip('"').strip()
    kv = _kv(text)
    if "start_year" in kv or "start" in kv or "gregorian" in text.lower():
        return ""
    cal = parse_calendar(text, c.get("epoch", ""))
    shown = _state(root).get("world_date", "")
    if cal["gregorian"] or not shown.strip():
        return ""
    day = now(root) // day_minutes(cal)
    g = _greg_date(shown)
    if g:
        y, m, d = _civil_from_days(_days_from_civil(*g) - day)
        add = f"start={y:04d}-{m:02d}-{d:02d}"
    else:
        era = _era(shown)
        if not era or era[0].lower() in ANCHOR_SKIP:
            return ""
        start = era[1] - day // cal["year_length"]
        if era[0] == cal["era"] and start == cal["start_year"]:
            return ""
        add = f"era={era[0]}, start_year={start}"
    value = (text + ", " if text else "") + add
    p = root / "CAMPAIGN.md"
    p.write_text(tools.patch_row(p.read_text(encoding="utf-8", errors="replace"), "calendar", value), encoding="utf-8")
    return value


def set_now(root, minute: int) -> None:
    if is_save(root):
        root.save.set_meta("minute", str(max(0, int(minute))))


def clamp(kind: str, proposed) -> tuple[int, bool]:
    """(minutes, clamped) for a kind: missing / non-number proposal = the kind's default (not a clamp)."""
    lo, hi, df = ACTIONS.get(kind) or ACTIONS[D["fallback_kind"]]
    try:
        p = int(proposed)
    except (TypeError, ValueError):
        return df, False
    return min(max(p, lo), hi), not lo <= p <= hi


def advance(root, proposed, kind: str) -> tuple[int, bool]:
    """One turn's time cost: the AI's proposed minutes clamped to the kind's range, added to the counter."""
    used, clamped = clamp(kind, proposed)
    if used:
        set_now(root, now(root) + used)
    return used, clamped


def state_fields(root) -> dict:
    """What the commit writes to STATE.md (so the .md export carries the time): world_date + absolute_day."""
    cal, m = calendar(root), now(root)
    return {"world_date": render(m, cal), "absolute_day": str(m // day_minutes(cal))}


# ---------------------------------------------------------------- timed events

EVENTS_DOC = "TIMED_EVENTS.md"   # the .md copy of the pending timed events (export / import round trip)
EVENTS_HEAD = ("# Timed events — kept by the app's clock (at = absolute minute; do not edit)\n\n"
               "| id | at | place | who | what |\n|---|---|---|---|---|\n")


def _cell(v) -> str:
    return " ".join(str(v).split()).replace("|", "/")


def _save_events(root) -> None:
    """Rewrite EVENTS_DOC from the pending rows (no doc while none ever existed)."""
    rows = root.save.con.execute("SELECT id, at, place, who, what FROM timed_event WHERE state='pending' "
                                 "ORDER BY at, id").fetchall()
    if rows or root.save.get(EVENTS_DOC) is not None:
        root.save.put(EVENTS_DOC, EVENTS_HEAD + "".join("| " + " | ".join(_cell(x) for x in r) + " |\n" for r in rows))


def _rows(root, sql: str, args=()) -> list:
    """Query timed_event. A save without the table (new, or just imported from .md) builds it from EVENTS_DOC."""
    if not is_save(root):
        return []
    with root.save.tx():
        con = root.save.con
        if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='timed_event'").fetchone():
            con.execute(EVENT_SQL)
            b = root.save.get(EVENTS_DOC)
            for line in (b.decode("utf-8", errors="replace").split("\n") if b else []):
                c = [x.strip() for x in line.strip().strip("|").split("|")]
                if len(c) == 5 and _digits(c[1]):
                    con.execute("INSERT OR REPLACE INTO timed_event(id, at, place, who, what, state) "
                                "VALUES (?,?,?,?,?,?)", (c[0], int(c[1]), c[2], c[3], c[4], "pending"))
        return con.execute(sql, args).fetchall()


def _event_id(raw: str) -> str:
    return re.sub(r"[^a-z0-9-]+", "-", str(raw or "").lower()).strip("-")


def schedule(root, events: list, at_from: int | None = None) -> list[str]:
    """Store timed events: each {id, place, who, what} + `at_minute` (absolute) or `in` (a duration from now:
    '2 days'). Unreadable times are skipped. Returns the stored ids."""
    if not is_save(root):
        return []
    cal, base, ids = calendar(root), now(root) if at_from is None else at_from, []
    _rows(root, "SELECT 1")
    with root.save.tx():
        for e in events or []:
            at = e.get("at_minute")
            if not isinstance(at, int) or isinstance(at, bool):
                d = parse_duration(e.get("in"), cal)
                if d is None:
                    continue
                at = base + d
            eid = _event_id(e.get("id")) or f"tev-{at}"
            root.save.con.execute(
                "INSERT OR REPLACE INTO timed_event(id, at, place, who, what, state) VALUES (?,?,?,?,?,?)",
                (eid, at, str(e.get("place", "")), str(e.get("who", "")), str(e.get("what", "")), "pending"))
            ids.append(eid)
        _save_events(root)
    return ids


def next_event(root, after: int, upto: int) -> int | None:
    """The minute of the first pending timed event in (after, upto], else None."""
    r = _rows(root, "SELECT MIN(at) FROM timed_event WHERE state='pending' AND at > ? AND at <= ?", (after, upto))
    return r[0][0] if r and r[0][0] is not None else None


def events_due(root, upto: int, mark: bool = True) -> list[tuple]:
    """Pending timed events whose minute has come (at <= upto; overdue ones too, so none is ever lost), oldest first,
    marked fired (mark=False: a play turn's prep only peeks; its commit fires them, phase6-robustness.md).
    -> [(id, at, place, who, what)]."""
    rows = _rows(root, "SELECT id, at, place, who, what FROM timed_event WHERE state='pending' AND at <= ? "
                       "ORDER BY at, id", (upto,))
    if mark:
        fire(root, [r[0] for r in rows])
    return rows


def fire(root, ids: list) -> None:
    """Mark timed events fired (+ their .md copy)."""
    if ids:
        with root.save.tx():
            root.save.con.executemany("UPDATE timed_event SET state='fired' WHERE id=?", [(i,) for i in ids])
            _save_events(root)



# ---------------------------------------------------------------- commands: /wait, /timeskip (code first)

def pass_time(root, duration, kind: str = "wait") -> dict:
    """Spend a parsed duration (clamped to the kind's range), stopping early at the first pending timed event (it
    needs the hero: rules commands.md /timeskip), then fire what is due. -> {minutes, clamped, stopped, due, date,
    part, note} or {error} when the duration is unreadable. The AI narrates from `note`."""
    cal = calendar(root)
    want = parse_duration(duration, cal)
    if want is None:
        return {"error": f"can't read the duration '{duration}' (try: 30 minutes, 2 hours, a night, 3 days)"}
    used, clamped = clamp(kind, want)
    t0 = now(root)
    stop = next_event(root, t0, t0 + used)
    if stop is not None:
        used = stop - t0
    set_now(root, t0 + used)
    due = events_due(root, t0 + used)
    t = t0 + used
    res = {"minutes": used, "clamped": clamped, "stopped": stop is not None, "due": due,
           "date": render(t, cal), "part": day_part(t, cal)}
    res["note"] = pass_note(res, kind, cal)
    return res


def timeskip(root, duration) -> dict:
    return pass_time(root, duration, "timeskip")


def pass_note(res: dict, kind: str, cal: dict) -> str:
    spent = span_text(res["minutes"], cal)
    fill = lambda s: s.replace("{spent}", spent).replace("{kind}", kind)   # noqa: E731
    ev = "; ".join(f"{w} @ {p} ({who})" if p or who else w for _i, _a, p, who, w in res["due"])
    return (D["pass_note"].replace("{spent}", spent).replace("{date}", res["date"]).replace("{part}", res["part"])
            .replace("{clamp_note}", fill(D["clamp_note"]) if res["clamped"] else "")
            .replace("{stop_note}", D["stop_note"] if res["stopped"] else "")
            .replace("{due_note}", D["due_note"].replace("{events}", ev) if ev else ""))


# ---------------------------------------------------------------- CODE FACTS (the hook other tracks use)

FACTS: list = []   # fn(root) -> str (one or more '- ' lines, '' = nothing to say); run in registration order


def register(fn) -> None:
    """Add a CODE FACTS line provider (needs / practice / difficulty tracks). Idempotent per function."""
    if fn not in FACTS:
        FACTS.append(fn)


def time_fact(root) -> str:
    cal, m = calendar(root), now(root)
    return (D["fact_time"].replace("{date}", render(m, cal)).replace("{part}", day_part(m, cal))
            .replace("{day}", str(m // day_minutes(cal))))


def code_facts(root) -> str:
    """The CODE FACTS block for every agent prompt: the time line, then each registered provider's lines. A provider
    that raises is skipped (a prompt is never lost to one track's bug)."""
    lines = [time_fact(root)]
    for fn in FACTS:
        try:
            s = fn(root)
        except Exception:   # noqa: BLE001
            continue
        if s and s.strip():
            lines.append(s.rstrip())
    return "\n".join([D["facts_head"], *lines])


# ---------------------------------------------------------------- self-check

def check() -> None:
    v = json.loads((Path(__file__).parent.parent / "data" / "clock_vectors.json").read_text(encoding="utf-8"))
    for c in v["parse_calendar"]:
        assert parse_calendar(c["calendar"], c["epoch"]) == c["want"], (c, parse_calendar(c["calendar"], c["epoch"]))
    for c in v["render"]:
        cal = parse_calendar(c["calendar"], c["epoch"])
        got = [render(m, cal) for m in c["minutes"]], [day_part(m, cal) for m in c["minutes"]]
        assert list(got) == [c["want"], c["parts"]], (c, got)
    for text, want in v["parse_duration"]:
        assert parse_duration(text) == want, (text, parse_duration(text), want)
    for kind, p, want in v["clamp"]:
        assert list(clamp(kind, p)) == want, (kind, p, clamp(kind, p))
    for mins, want in v["span_text"]:
        assert span_text(mins, parse_calendar()) == want, (mins, span_text(mins, parse_calendar()))
    for k, (lo, hi, df) in ACTIONS.items():
        assert lo <= df <= hi, k
    for y, m, d in [(2146, 1, 1), (2000, 2, 29), (1970, 1, 1), (-44, 3, 15), (12146, 12, 31)]:
        assert _civil_from_days(_days_from_civil(y, m, d)) == (y, m, d)
    assert _days_from_civil(1970, 1, 1) == 0
    # a save: migration, advance, timed events, pass_time stop, facts hook
    from . import store
    sc = v["scenario"]
    with store.tempdir() as d:
        save = store.Save.open(Path(d) / "vale")
        root = save.root
        (root / "CAMPAIGN.md").write_text(sc["campaign"], encoding="utf-8")
        (root / "STATE.md").write_text(sc["state"], encoding="utf-8")
        assert now(root) == sc["migrated"] and save.meta("minute") == str(sc["migrated"])
        assert advance(root, 9999, "talk") == (60, True) and now(root) == sc["migrated"] + 60
        assert advance(root, None, "look") == (5, False)
        assert schedule(root, sc["events"]) == sc["event_ids"]
        res = timeskip(root, "3 days")
        assert {k: res[k] for k in ("minutes", "stopped", "date", "note")} == sc["skip"], res
        assert [r[0] for r in res["due"]] == sc["skip_due"]
        assert state_fields(root) == sc["state_fields"], state_fields(root)
        assert pass_time(root, "three bananas")["error"].startswith("can't read")
        n = len(FACTS)
        register(lambda r: "- Hunger: fed.")
        register(lambda r: 1 / 0)   # a broken provider is skipped
        assert code_facts(root) == sc["facts"], code_facts(root)
        del FACTS[n:]
        # timed events round-trip through TIMED_EVENTS.md (export -> import rebuilds the table)
        schedule(root, [{"id": "Late Bell", "in": "2 days", "place": "loc:a|b", "who": "npc:x", "what": "rings"}])
        doc = save.get(EVENTS_DOC).decode("utf-8")
        assert "| late-bell | " in doc and "loc:a/b" in doc, doc
        with root.save.tx():
            root.save.con.execute("DROP TABLE timed_event")
        assert next_event(root, 0, 10 ** 9) is not None, "rebuilt from the doc"
        assert "late-bell" in [r[0] for r in events_due(root, 10 ** 9)]
        assert "late-bell" not in save.get(EVENTS_DOC).decode("utf-8"), "fired events leave the doc"
    # anchoring an existing save on the date it shows (era + year; Gregorian start)
    with store.tempdir() as d:
        root = store.Save.open(Path(d) / "old").root
        (root / "CAMPAIGN.md").write_text("| field | value |\n|---|---|\n| epoch | Ascension Year |\n", encoding="utf-8")
        (root / "STATE.md").write_text("| field | value |\n|---|---|\n| absolute_day | 7468 |\n"
                                       "| world_date | AY 15 · 9/6 · 08:00 |\n", encoding="utf-8")
        assert anchor(root) == "era=AY, start_year=-5", anchor(root)
        assert render(now(root), calendar(root)).startswith("AY 15 · "), render(now(root), calendar(root))
        assert anchor(root) == "", "once"
        root = store.Save.open(Path(d) / "old2").root
        (root / "CAMPAIGN.md").write_text("| field | value |\n|---|---|\n| calendar | 12 months |\n", encoding="utf-8")
        (root / "STATE.md").write_text("| field | value |\n|---|---|\n| absolute_day | 10 |\n"
                                       "| world_date | 12 January 2146, 06:00 |\n", encoding="utf-8")
        assert anchor(root) == "12 months, start=2146-01-02", anchor(root)
        assert render(now(root), calendar(root)).startswith("12 January 2146"), render(now(root), calendar(root))
    print("clock check ok")


if __name__ == "__main__":
    check()
