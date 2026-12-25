"""Records — the crew's only writer (docs/features/agent-crew.md 2.2, 2.3). Twin: rust/src/core/records.rs.

Agents never write files. They return short JSON change requests; `apply` validates each one against the save,
applies the valid ones in ONE transaction, writes the turn file (the skill's mechanical envelope, state-files.md
"TURNS/<NNNN>.md") from what was applied, advances STATE (last_turn, save_revision, rng_cursor) and refreshes the
typed view. Rejected requests are reported, never half-applied. The save stays in the skill's own formats, so the
skill, the index and export keep working.

Change requests (all fields strings unless noted; `why` optional everywhere):
  {"op":"stat",    "key":"health", "delta":-3}            tracks / resources / dp in STATE; tracks clamp to 0..max
  {"op":"stat",    "key":"coins",  "set":20}               ("new":true adds a missing resource/track)
  {"op":"field",   "file":"STATE.md", "key":"position", "value":"..."}     a field/value row (added if missing)
  {"op":"row",     "file":"KNOWLEDGE.md", "values":{"owner":..,"content":..,"class":..}}   append to the table whose
                   header has those columns ("match":{"id":"thread:x"} updates that row instead; "table":"## heading"
                   picks the table under that heading). A turn / last_touched column is filled with this turn.
  {"op":"section", "file":"NPCS.md", "heading":"## npc:ann-vey", "text":"..."}  replace or add a '## ' section
  {"op":"append",  "file":"CHRONICLE.md", "text":"..."}
  {"op":"item",    "name":"Rope", "qty":-1}   / {"op":"item","name":"Lamp","qty":1,"new":true,"kind":"tool"}
                   / {"op":"item","name":"Sword","slot":"main-hand"}   CHARACTER item table; qty <= 0 removes
  {"op":"party",   "act":"join","npc":"npc:ann-vey"}  companions (party.apply_op: game.db table + PARTY.md, no file here)
  {"op":"link",    "text":"the crossing", "id":"loc:old-bridge"}   a vague phrase -> an entity id (existing, or a new
                   kind:slug); a LINKS.md row with this turn: the index finds the turn by the id and the phrase
                   (recall-upgrades.md)
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import tools
from .store import P, derive, is_save

CLASSES = ("player-visible", "character-known", "gm-secret")
# full: class names models write for a real class (the 1c recall alias, now for every KNOWLEDGE row)
CLASS_ALIAS = {"actor-known": "character-known", "npc-known": "character-known", "hero-known": "character-known"}
_NAME = re.compile(r"[A-Z][\w'’-]*(?:[ 	]+[A-Z][\w'’-]*)*")
_NOT_NAME = {"the", "a", "an", "he", "she", "it", "his", "her", "they", "their", "its", "this", "that", "in", "at", "of"}


def _names(text: str) -> set[str]:
    """Capitalised name phrases in a text ("Ninth Prince", "Helix Arcology"), lowercase, no leading article, no 's."""
    out = set()
    for m in _NAME.findall(text or ""):
        w = [x for x in re.sub(r"['’]s\b", "", m).lower().split()]
        while w and w[0] in _NOT_NAME:
            w = w[1:]
        if w:
            out.add(" ".join(w))
    return out


def secret_leak(root, text: str) -> str:
    """full-3: the GM_SECRET hidden fact a text gives away ('' = none): it names two of the fact's name phrases (one
    phrase inside the other counts). A row of the hidden-facts table whose cells say "revealed" is out in play. Twin:
    rust records::secret_leak."""
    have = _leak_names(text)
    if len(have) < 2:
        return ""
    gm = _read(root, "GM_SECRET.md")
    lines, words = gm.split(chr(10)), _gist(text)
    for t in tables(gm):
        if "fact" not in t["head"]:
            continue
        for i in t["rows"]:
            cells = _cells(lines[i])
            fact = cells[t["head"].index("fact")] if t["head"].index("fact") < len(cells) else ""
            if any("revealed" in c.lower() for c in cells):
                continue
            names = _leak_names(fact, ordered=True)
            hit = [n for n in names if any(f" {n} " in f" {h} " or f" {h} " in f" {n} " for h in have)]
            # the fact's subject (its first name run, "Fat Bao's Cloudstep Jade Slip") is public in play: it plus one
            # more name leaks only with the fact's own content ("stolen", "informant"); two other names always do
            own = _gist(fact) - _gist(" ".join(names))
            if len(hit) >= 2 and (len([n for n in hit if n != names[0]]) >= 2 or words & own):
                return fact
    return ""


def hidden_facts(root) -> list[tuple]:
    """GM_SECRET's facts not revealed in play -> [(fact, its name phrases, its content words, those no public text has,
    names no public text has: "lan shui")]. Public = WORLD.md without gm-secret rows + the hero's KNOWLEDGE rows (for a
    name also the people, places, factions and the sheet). Twin: rust records::hidden_facts."""
    gm = _read(root, "GM_SECRET.md")
    lines, out = gm.split(chr(10)), []
    pub = _gist(" ".join([ln for ln in _read(root, "WORLD.md").split(chr(10)) if "gm-secret" not in ln]
                         + [ln for ln in _read(root, "KNOWLEDGE.md").split(chr(10)) if ln.startswith("| @protagonist")]))
    seen = _flat(" ".join([ln for f in ("WORLD.md", "NPCS.md", "GAZETTEER.md", "FACTIONS.md", "CHARACTER.md")
                           for ln in _read(root, f).split(chr(10)) if "gm-secret" not in ln]
                          + [ln for ln in _read(root, "KNOWLEDGE.md").split(chr(10)) if ln.startswith("| @protagonist")]))
    for t in tables(gm):
        for i in t["rows"] if "fact" in t["head"] else []:
            cells, k = _cells(lines[i]), t["head"].index("fact")
            if k < len(cells) and not any("revealed" in c.lower() for c in cells):
                names = _leak_names(cells[k], ordered=True)
                own = _gist(cells[k]) - _gist(" ".join(names))
                new = [" ".join(w[a:b]) for w in (_flat(n).split() for n in names[1:]) for a in range(len(w)) for b in range(a + 2, len(w) + 1)]
                out.append((cells[k], names, own, own - pub, [n for n in new if f" {n} " not in seen]))
    return out


def _flat(text: str) -> str:
    return " " + " ".join(re.findall(r"[^\W_]+", re.sub(r"['’]s\b", "", (text or "").lower()))) + " "


def secret_hint(facts: list[tuple], text: str, least: int = 2) -> str:
    """The hidden fact a plan / NPC text hints at in other words ('' = none): a name no public text has,
    one of its names + `least` (2) of its hidden words, or 3 hidden words. Stricter than secret_leak: only for what an AI hands the story's writer. Twin: rust secret_hint."""
    have, words = _leak_names(text), _gist(text)
    flat = _flat(text)
    for fact, names, _own, hid, new in facts:
        n = len(words & hid)
        if any(f" {x} " in flat for x in new) or n >= 3 or n >= least and any(f" {x} " in f" {h} " or f" {h} " in f" {x} " for x in names for h in have):
            return fact
    return ""


def asks_secret(facts: list[tuple], move: str) -> bool:
    """The player's move digs at a fact still hidden: one of its names + one of its content words."""
    have, words, low = _leak_names(move), _gist(move), (move or "").lower()
    return any(words & own and any(x in low or any(f" {h} " in f" {x} " for h in have) for x in names)
               for _f, names, own, *_ in facts)


_LEAK_STOP = {"i", "year", "month", "day", "week", "morning", "noon", "evening", "night", "today", "tomorrow"}


def _leak_names(text: str, ordered: bool = False):
    """secret_leak's name phrases: _names minus tiny tokens ("I"), stamps ("T0003", "Year 1207"), calendar words; a
    possessive run stays one name ("Fat Bao's Cloudstep Jade Slip" = the fact's subject). ponytail: a word heuristic,
    a paraphrased leak without the fact's names or words passes."""
    out = []
    for m in _NAME.findall(text or ""):
        w = [x for x in re.sub(r"['’]s\b", "", m).lower().split() if not any(ch.isdigit() for ch in x)]
        while w and (w[0] in _NOT_NAME or w[0] in _LEAK_STOP):
            w = w[1:]
        if len(w) == 1 and len(w[0]) < 3:
            continue
        if w and " ".join(w) not in out:
            out.append(" ".join(w))
    return out if ordered else set(out)
_NUMW = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
                                      "fifteen sixteen seventeen eighteen nineteen twenty".split())}
_UNITS = {"day", "night", "week", "month", "year", "hour", "season", "century", "generation", "league", "mile", "li"}
_QTY = re.compile(r"\b(\d[\d,]*|" + "|".join(_NUMW) + r")[ -]([a-z]+)", re.I)


def _qty(text: str) -> dict:
    """{unit: {numbers}} for counted spans ('nine days', '3 years')."""
    out = {}
    for n, u in _QTY.findall(text or ""):
        u = u.lower().rstrip("s") if u.lower() not in ("li",) else "li"
        if u in _UNITS:
            out.setdefault(u, set()).add(_NUMW.get(n.lower(), None) if n.lower() in _NUMW else int(n.replace(",", "")))
    return out


def world_conflict_text(world: str, text: str) -> str:
    """full-5: the WORLD fact a hero KNOWLEDGE text contradicts ('' = none): a non-secret WORLD row sharing a name
    phrase with the text and giving another number for the same unit ('nine days' vs 'three days'). Twin: rust
    records::world_conflict_text."""
    have, q = _names(text), _qty(text)
    if not q:
        return ""
    for ln in (world or "").splitlines():
        if not ln.startswith("|") or "gm-secret" in ln:
            continue
        # ponytail: subject = a shared 2+ word name phrase ('red rain'); one-word names (a city) are too loose
        if not any((n in h or h in n) and " " in min(n, h, key=len) for n in _names(ln) for h in have):
            continue
        wq = _qty(ln)
        if any(u in wq and not (wq[u] & ns) for u, ns in q.items()):
            return next((c.strip() for c in ln.strip("|").split("|") if len(c.strip()) > 20), ln.strip())
    return ""


OPS = ("stat", "field", "row", "section", "append", "item", "party", "link")
LINK_TEXT_MAX = 80
TOP_FILES_EDITABLE = ("STATE.md", "CAMPAIGN.md", "CHARACTER.md")   # field op targets
NUM = re.compile(r"-?\d+(?:\.\d+)?")
_ASCII = str.maketrans({"‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-", "−": "-", " ": " "})


def ascii_text(v):
    """GM typography in ids/tags/classes -> ASCII: U+2010-2014 and U+2212 -> '-', NBSP -> space; deep over dict/list/str,
    other values as is. Twin: records::ascii_text / ascii_j."""
    if isinstance(v, str):
        return v.translate(_ASCII)
    if isinstance(v, dict):
        return {ascii_text(k): ascii_text(x) for k, x in v.items()}
    if isinstance(v, list):
        return [ascii_text(x) for x in v]
    return v


def ascii_table(text: str) -> str:
    """A file the GM writes: only its table rows are normalized (ids, classes, owners live there; prose is left alone).
    Twin: records::ascii_table."""
    return "\n".join(ascii_text(ln) if ln.lstrip().startswith("|") else ln for ln in text.split("\n"))


class Reject(Exception):
    pass


_META = ("op", "file", "why", "match", "values")


def alias(c):
    """test 1c: op names models invent for a real op, mapped where the shape is unambiguous (live runs): recall /
    knowledge -> a KNOWLEDGE.md row (owner @protagonist, class character-known by default), thread / add -> row,
    state / update with key + value -> field, npc with heading + text -> section. Anything else is returned as is
    (roll / practice / scene stay rejected: the app owns dice and practice). Twin: rust records::alias."""
    if not isinstance(c, dict) or c.get("op") in OPS:
        return c
    op = c.get("op")
    if op in ("recall", "knowledge"):
        vals = c.get("values") if isinstance(c.get("values"), dict) else {k: v for k, v in c.items() if k not in _META}
        vals = {"owner": "@protagonist", "class": "character-known"} | vals
        return {"op": "row", "file": "KNOWLEDGE.md", "values": vals, **({"why": c["why"]} if "why" in c else {})}
    if op in ("thread", "add") and isinstance(c.get("values"), dict):
        return dict(c, op="row", file=c.get("file") or "THREADS.md")
    if op in ("state", "update") and "key" in c and "value" in c:
        return dict(c, op="field", file=c.get("file") or "STATE.md")
    if op == "npc" and c.get("heading") and c.get("text"):
        return dict(c, op="section", file=c.get("file") or "NPCS.md")
    return c


# ---------------------------------------------------------------- small table helpers (any column layout)

def _cells(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def _is_sep(line: str) -> bool:
    s = line.strip()
    return s.startswith("|") and set(s.replace("|", "").strip()) <= set("-: ") and "-" in s


def tables(text: str) -> list[dict]:
    """Every markdown table: {head: lowercased columns, start: header line index, rows: [line indices],
    section: the '## ' heading above it or ''}."""
    lines = text.split("\n")
    out, section, i = [], "", 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("## "):
            section = ln.strip()
        if ln.strip().startswith("|") and i + 1 < len(lines) and _is_sep(lines[i + 1]):
            t = {"head": [c.lower() for c in _cells(ln)], "start": i, "rows": [], "section": section}
            j = i + 2
            while j < len(lines) and lines[j].strip().startswith("|"):
                t["rows"].append(j)
                j += 1
            out.append(t)
            i = j
            continue
        i += 1
    return out


def _row_line(head: list[str], values: dict) -> str:
    return "| " + " | ".join(_clean(values.get(c, "")) for c in head) + " |"


def _clean(v) -> str:
    """One table cell: single line, no bare pipe."""
    return " ".join(str(v).split()).replace("|", "/")


def _turn_col(head: list[str]) -> str | None:
    return next((c for c in ("turn", "last_touched", "since") if c in head), None)


# ---------------------------------------------------------------- the ops

def _path(rel: str) -> str:
    rel = str(rel or "").replace("\\", "/").strip().lstrip("/")
    parts = [p for p in rel.split("/") if p not in ("", ".")]
    if not parts or any(p == ".." or p.startswith(".") for p in parts) or ":" in parts[0]:
        raise Reject(f"bad path: {rel!r}")
    if not parts[-1].lower().endswith(".md"):
        raise Reject(f"not a save file: {rel!r}")
    return "/".join(parts)


APP_DIRS = ("ledger/", "turns/")                               # the dice ledger + the turn files: written by code only
APP_KEYS = {"STATE.md": ("last_turn", "save_revision", "rng_cursor"), "CAMPAIGN.md": ("rng_seed",)}
NUM_MAX = 1e12


def _usable(v: float | None, what: str) -> float | None:
    """A finite number of a sane size (NaN / infinity would poison the save). Twin: records::usable."""
    if v is not None and not abs(v) < NUM_MAX:
        raise Reject(f"{what}: not a usable number")
    return v


def app_owned(rel: str, old: str, new: str) -> str:
    """Why a change request may not turn `old` into `new` ("" = it may), whatever op it used: the turn files, the dice
    ledger, the app's own STATE / CAMPAIGN fields, money below zero. Twin: records::app_owned."""
    low = rel.lower()
    if low.startswith(APP_DIRS):
        return f"{rel} is written by the app"
    name = next((k for k in APP_KEYS if k.lower() == low), "")
    if not name:
        return ""
    if rel != name:
        return f"{rel}: the file is {name}"
    a, b = _fields(old), _fields(new)
    for k in APP_KEYS[name]:
        if a.get(k, "") and a.get(k, "") != b.get(k, ""):
            return f"{k} is the app's"
    if name == "STATE.md":
        from ..world import needs
        (key, had), (key2, has) = needs._coins(a), needs._coins(b)
        if key and had is not None and (key2 != key or has is None):
            return f"{key}: the purse must stay a number"
        if key2 and has is not None and has < 0 and has < (had or 0):
            return f"not enough {key2}: {had or 0} carried"
        for field in ("tracks", "resources"):   # a whole-line rewrite: each meter it changes stays a number in 0..max
            kept = [p.strip() for p in a.get(field, "").split(",")]
            for part in (p.strip() for p in b.get(field, "").split(",")):
                v = part.partition("=")[2].strip()
                m = re.match(r"(-?\d+(?:\.\d+)?)\s*/\s*(\d+(?:\.\d+)?)", v)
                if part not in kept and (v.lower().lstrip("+-").split("/")[0].strip() in ("nan", "inf", "infinity")
                                         or m and not 0 <= float(m.group(1)) <= float(m.group(2))):
                    return f"{part}: not a usable value"
    return ""


def _fields(text: str) -> dict:
    from .engine_native import fields_text
    m: dict[str, str] = {}
    for k, v in fields_text(text):   # first wins, both shapes (table row or `key: value`), as state_map reads them
        m.setdefault(k, v)
    return m


def _write(root, rel: str, text: str) -> None:
    """LF bytes as given (no Windows newline translation; same bytes as the Rust app and as game.db holds)."""
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(text.encode("utf-8"))


def _read(root, rel: str) -> str:
    p = root / rel
    return p.read_text(encoding="utf-8") if p.is_file() else ""


def _stat(root, c: dict, turn: str) -> tuple[str, str]:
    key = str(c.get("key", "")).strip().lower()
    if not key:
        raise Reject("stat: no key")
    if "delta" not in c and "set" not in c:
        raise Reject(f"stat {key}: needs delta or set")
    rel = re.fullmatch(rf"\s*{re.escape(key)}\s*([+-])\s*(\d+(?:\.\d+)?)\s*", str(c.get("set", "")), re.I)
    if rel and "delta" not in c:   # small models write "set": "coins - 3" for a spend: that is delta -3. Twin: rust stat
        c = {k: v for k, v in c.items() if k != "set"} | {"delta": float(rel.group(2)) * (-1 if rel.group(1) == "-" else 1)}
    try:
        delta = float(c["delta"]) if "delta" in c else None
        setv = float(c["set"]) if "set" in c else None
    except (TypeError, ValueError):
        raise Reject(f"stat {key}: delta/set must be a number") from None
    try:
        grow = max(0.0, float(c.get("grow") or 0))
    except (TypeError, ValueError):
        raise Reject(f"stat {key}: grow must be a number") from None
    for x in (delta, setv, grow):
        _usable(x, f"stat {key}")
    state = _read(root, "STATE.md")
    from .engine_native import state_map
    st = state_map(root)

    def new_val(old: float, mx: float | None) -> float:
        v = setv if setv is not None else old + delta
        if mx is not None:
            v = min(v, mx)
        return max(v, 0.0) if mx is not None else v

    if key == "dp":
        old = _num(st.get("dp"))
        if old is None and not c.get("new"):
            raise Reject("stat dp: STATE has no numeric dp")
        v = new_val(old or 0.0, None)
        return tools.patch_row(state, "dp", _fmt(v)), f"STATE.dp | {_fmt(old) if old is not None else '-'} -> {_fmt(v)}"
    for field, with_max in (("tracks", True), ("resources", False)):
        parts = [p.strip() for p in (st.get(field) or "").split(",") if p.strip()]
        for i, part in enumerate(parts):
            name, _, rest = part.partition("=")
            if name.strip().lower() != key:
                continue
            m = NUM.match(rest.strip())
            if not m:
                raise Reject(f"stat {key}: {field} value {rest.strip()!r} is not a number")
            old = float(m.group(0))
            mx = None
            if with_max:
                mm = re.match(r"\s*-?\d+(?:\.\d+)?\s*/\s*(\d+(?:\.\d+)?)", rest)
                mx = float(mm.group(1)) if mm else None
                if mm and grow:   # "grow": the bar's max rises (code ops only: a realm breakthrough, ascend.py)
                    mx += grow
                    rest = rest[:mm.start(1)] + _fmt(mx) + rest[mm.end(1):]
            v = new_val(old, mx)
            parts[i] = f"{name.strip()}={rest.strip().replace(m.group(0), _fmt(v), 1)}"
            return (tools.patch_row(state, field, ", ".join(parts)),
                    f"STATE.{field}.{name.strip()} | {_fmt(old)} -> {_fmt(v)}")
    if c.get("new"):
        field = "tracks" if c.get("max") is not None else "resources"
        v = setv if setv is not None else delta
        if field == "tracks":
            try:
                mx = _usable(float(c["max"]), f"stat {key}")
            except (TypeError, ValueError):
                raise Reject(f"stat {key}: max must be a number") from None
            if mx <= 0:
                raise Reject(f"stat {key}: max must be above 0")
            v = max(min(v, mx), 0.0)
        cell = f"{key}={_fmt(v)}" + (f"/{_fmt(float(c['max']))}" if field == "tracks" else "")
        cur = st.get(field, "")
        return (tools.patch_row(state, field, (cur + ", " if cur.strip() else "") + cell),
                f"STATE.{field}.{key} | added {cell}")
    raise Reject(f"stat {key}: not in STATE tracks/resources/dp (set \"new\": true to add it)")


def _num(v) -> float | None:
    if v is None:
        return None
    s = str(v).strip().replace(",", "")
    return float(s) if re.fullmatch(r"-?\d+(?:\.\d+)?", s) else None


def _fmt(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else f"{v:.2f}".rstrip("0").rstrip(".")


def _field(root, c: dict) -> tuple[str, str, str]:
    rel = _path(c.get("file", "STATE.md"))
    if rel not in TOP_FILES_EDITABLE:
        raise Reject(f"field: {rel} is not a field/value file ({', '.join(TOP_FILES_EDITABLE)})")
    key = str(c.get("key", "")).strip()
    if not key or "value" not in c:
        raise Reject("field: needs key and value")
    if rel == "STATE.md" and key.lower() in ("last_turn", "save_revision", "rng_cursor"):
        raise Reject(f"field: {key} is the app's (Records keeps it)")
    if rel == "STATE.md" and key.lower() == "equipped":   # B4b: worn gear must be carried (the bag), never narrated
        from ..items import charsheet
        owned = {it["item"].lower() for it in charsheet.parse(root)["items"]}
        bad = [n.strip() for part in str(c["value"]).split(";") if "=" in part
               for n in [part.split("=", 1)[1]] if n.strip() and n.strip().lower() not in owned]
        if bad:
            raise Reject(f"field: equipped names {', '.join(bad)}, not carried (buy, take or loot it first)")
    text = _read(root, rel) or "| field | value |\n|---|---|\n"
    return rel, tools.patch_row(text, key, _clean(c["value"])), f"{rel[:-3]}.{key} | -> {_clean(c['value'])[:120]}"


HERO_IDS = ("@protagonist", "@hero", "hero", "protagonist")
_SAME_STOP = {"that", "this", "with", "from", "have", "were", "they", "their", "there", "them", "into", "your",
              "about", "still", "been", "will", "which", "when", "where", "what"}
_RECALL_WORDS = re.compile(r"\b(remember|recall|recollect|remind)\b", re.I)
_FIRST_PERSON = re.compile(r"\b(i|my|me|mine)\b", re.I)


def _gist(text: str) -> set[str]:
    """Content words of a fact, 5-letter prefixes (a cheap stem). Twin: records.rs gist."""
    return {w[:5] for w in re.findall(r"[a-z0-9]+", str(text).lower()) if len(w) >= 4 and w not in _SAME_STOP}


def same_gist(a: set[str], b: set[str]) -> bool:
    """Two facts' gists say the same fact: >= 3 shared content words covering at least half of the shorter. The write
    guard (same_fact) and MEMORY's read-time dedupe (memory.fact_rows) both use it. Twin: records.rs same_gist."""
    n = len(a & b)
    return n >= 3 and n * 2 >= min(len(a), len(b))


def recall_turn(player: str) -> bool:
    """The player asks about their own memory ("What do I remember…", "Where are my taels?"): such a turn changes
    nothing in the world, so it may not rewrite a saved fact. Twin: records.rs recall_turn."""
    p = str(player or "")
    return bool(_RECALL_WORDS.search(p)) or ("?" in p and bool(_FIRST_PERSON.search(p)))


def same_fact(text: str, fact: str) -> tuple[str, str] | None:
    """The hero's saved KNOWLEDGE fact this new one restates or updates: >= 3 shared content words covering at least
    half of the shorter fact (best overlap, then the newest row) -> (its column, its text). research-pilot.md:
    duplicates let stale state win.
    Twin: records.rs same_fact."""
    from .engine_native import FACT, HOLDER, KLASS
    new = _gist(fact)
    best, score = None, (0, 0.0)
    lines = text.split("\n")
    for t in tables(text):
        h = t["head"]
        hc = next((h.index(n) for n in HOLDER if n in h), None)
        fc = next((h.index(n) for n in FACT if n in h), None)
        kc = next((h.index(n) for n in KLASS if n in h), None)
        if hc is None or fc is None:
            continue
        for i in t["rows"]:
            cs = _cells(lines[i])
            if fc >= len(cs) or (cs[hc] if hc < len(cs) else "") not in HERO_IDS \
                    or (kc is not None and kc < len(cs) and cs[kc] == "gm-secret"):
                continue
            old = _gist(cs[fc])
            n = len(new & old)
            if same_gist(new, old) and (n, n / max(len(old), 1)) >= score:
                best, score = (h[fc], cs[fc]), (n, n / max(len(old), 1))
    return best


def _row(root, c: dict, turn: str, ctx: dict | None = None) -> tuple[str, str, str]:
    rel = _path(c.get("file"))
    values = {str(k).strip().lower(): v for k, v in (c.get("values") or {}).items()}
    match = {str(k).strip().lower(): str(v).strip() for k, v in (c.get("match") or {}).items()}
    if not values:
        raise Reject(f"row {rel}: no values")
    if "class" in values:
        values["class"] = CLASS_ALIAS.get(str(values["class"]).strip().lower(), str(values["class"]).strip())
        if values["class"] not in CLASSES:   # a made-up class ("merchant-info") lost the fact: keep it, never leak it
            low = values["class"].lower()
            values["class"] = "gm-secret" if any(w in low for w in ("secret", "gm", "hidden")) else "character-known"
    if "class" in values and values["class"] not in CLASSES:
        raise Reject(f"row {rel}: class must be one of {', '.join(CLASSES)}")
    leak = secret_leak(root, " ".join(str(v) for v in values.values())) if rel == "JOURNAL.md" else ""
    if leak:   # full-3: a journal kept as a table holds no hidden fact either (_append)
        raise Reject(f"row {rel}: that is a gm-secret not revealed in play ({leak[:60]})")
    if rel == "KNOWLEDGE.md" and values.get("class") != "gm-secret" and             str(values.get("owner") or "@protagonist").strip() in HERO_IDS:
        leak = secret_leak(root, " ".join(str(v) for v in values.values()))
        if leak:   # full-3: the hero learns a hidden fact only when play reveals it, never by a write
            raise Reject(f"row {rel}: that is a gm-secret not revealed in play ({leak[:60]})")
        clash = world_conflict_text(_read(root, "WORLD.md"), " ".join(str(v) for v in values.values()))
        if clash:   # full-5: the world's canon wins over a mis-told number
            raise Reject(f"row {rel}: contradicts the world fact ({clash[:80]})")
        # write guard (research-pilot.md): a fact the hero already holds is superseded in place (latest state wins),
        # and a turn that only asks the hero's memory may not rewrite it (a recall answer must not become a fact)
        fk = next((k for k in ("content", "fact", "claim", "belief", "statement") if values.get(k)), None)
        old = same_fact(_read(root, rel), values[fk]) if fk and not match else None
        if old:
            if recall_turn((ctx or {}).get("player_input", "")):
                raise Reject(f"row {rel}: a recall turn restates a saved fact, it does not change it ({old[1][:60]})")
            match = {old[0]: old[1]}
            if old[0] != fk:   # the table names the fact column differently: write the new text there
                values[old[0]] = values.pop(fk)
    text = _read(root, rel)
    create = str(c.get("create") or "")   # the table this row needs (a heading + header), made once, here only
    if create and not any(set(match) <= set(t["head"]) and set(values) <= set(t["head"]) for t in tables(text)):
        text += ("" if not text or text.endswith("\n") else "\n") + create
    if not text:
        if match:
            raise Reject(f"row {rel}: no such file to update")
        # a new campaign has no KNOWLEDGE.md / THREADS.md yet: start the table with this row's columns (+ turn)
        cols = list(values) + ([] if _turn_col(list(values)) else ["turn"])
        text = (f"# {Path(rel).stem.upper()}\n\n| " + " | ".join(cols) + " |\n|" + "---|" * len(cols) + "\n")
    # the table that has every match column and the most value columns; value columns it lacks are dropped (noted)
    cands = [t for t in tables(text) if set(match) <= set(t["head"]) and set(values) & set(t["head"])]
    if c.get("table"):
        cands = [t for t in cands if t["section"].lower() == str(c["table"]).strip().lower()]
    if not cands:
        raise Reject(f"row {rel}: no table with columns {', '.join(sorted(set(values) | set(match)))}")
    t = max(cands, key=lambda t: len(set(values) & set(t["head"])))   # first of the best (max keeps the first)
    dropped = [k for k in values if k not in t["head"]]
    values = {k: v for k, v in values.items() if k in t["head"]}
    lines = text.split("\n")
    tc = _turn_col(t["head"])
    if tc and tc not in values:
        values[tc] = turn
    if match:
        hit = [i for i in t["rows"] if all(
            _cells(lines[i])[t["head"].index(k)] == v if t["head"].index(k) < len(_cells(lines[i])) else False
            for k, v in match.items())]
        if not hit:
            raise Reject(f"row {rel}: no row matching {match}")
        i = hit[-1]
        old = dict(zip(t["head"], _cells(lines[i])))
        old.update({k: v for k, v in values.items()})
        lines[i] = _row_line(t["head"], old)
        what = f"{rel[:-3]} row {', '.join(f'{k}={v}' for k, v in match.items())} | updated"
    else:
        at = t["rows"][-1] + 1 if t["rows"] else t["start"] + 2
        lines.insert(at, _row_line(t["head"], values))
        what = f"{rel[:-3]} += | {_clean('; '.join(f'{k}={v}' for k, v in values.items() if k != tc))[:160]}"
    if dropped:
        what += f" (dropped columns: {', '.join(dropped)})"
    return rel, "\n".join(lines), what


def _link(root, c: dict, turn: str) -> tuple[str, str, str]:
    """recall-upgrades.md: a LINKS.md row (text | id | turn). The id is one entity id (graph.link_id); the phrase
    3..LINK_TEXT_MAX chars. The same phrase + id again is a no-op. Twin: records::link."""
    from ..memory import graph
    lid = graph.link_id(c.get("id"))
    text = _clean(c.get("text") or "")
    if not lid:
        raise Reject(f"link: id must be one entity id like loc:old-bridge or npc:the-ferryman (got {c.get('id')!r})")
    if not graph.link_alias(text) or len(text) > LINK_TEXT_MAX:
        raise Reject(f"link: text must be 3..{LINK_TEXT_MAX} chars")
    old = _read(root, "LINKS.md")
    lines = old.split("\n")
    if any(t["head"][:2] == ["text", "id"] and [x.lower() for x in _cells(lines[i])[:2]] == [text.lower(), lid]
           for t in tables(old) for i in t["rows"]):
        return "", "", f"LINKS | {text} = {lid} | already linked"
    rel, new, _ = _row(root, {"file": "LINKS.md", "values": {"text": text, "id": lid},
                              "create": "" if old else "# LINKS\n\n| text | id | turn |\n|---|---|---|\n"}, turn)
    return rel, new, f"LINKS += | {_clean(text)} = {lid}"


def _section(root, c: dict) -> tuple[str, str, str]:
    rel = _path(c.get("file"))
    heading = str(c.get("heading", "")).strip()
    if not heading.startswith("## "):
        raise Reject(f"section {rel}: heading must start with '## '")
    return rel, tools.replace_section(_read(root, rel), heading, str(c.get("text", ""))), f"{rel[:-3]} {heading} | written"


def _append(root, c: dict) -> tuple[str, str, str]:
    rel = _path(c.get("file"))
    add = str(c.get("text", ""))
    if not add.strip():
        raise Reject(f"append {rel}: empty text")
    leak = secret_leak(root, add) if rel == "JOURNAL.md" else ""
    if leak:   # full-3: the hero's journal holds what play revealed, never a GM_SECRET hidden fact (as KNOWLEDGE rows)
        raise Reject(f"append {rel}: that is a gm-secret not revealed in play ({leak[:60]})")
    old = _read(root, rel)
    # JOURNAL's line is what MEMORY quotes as a scene: at 120 it lost "...reburied under the old well" (research-pilot.md)
    cap = 400 if rel == "JOURNAL.md" else 120
    return rel, old + ("" if not old or old.endswith("\n") else "\n") + add.rstrip("\n") + "\n", f"{rel[:-3]} += | {_clean(add)[:cap]}"


def _item(root, c: dict, turn: str) -> tuple[str, str, str]:
    name = _clean(c.get("name", ""))
    if not name:
        raise Reject("item: no name")
    text = _read(root, "CHARACTER.md")
    ts = [t for t in tables(text) if "item" in t["head"]]
    if not ts:
        raise Reject("item: CHARACTER.md has no item table")
    t, lines = ts[0], text.split("\n")
    col = t["head"].index("item")
    hit = [i for i in t["rows"] if len(_cells(lines[i])) > col and _cells(lines[i])[col].lower() == name.lower()]
    if not hit:
        if not c.get("new"):
            raise Reject(f"item {name}: not carried (set \"new\": true to add it)")
        qty = _num(c.get("qty", 1))
        if qty is None or qty <= 0:
            raise Reject(f"item {name}: a new item needs qty >= 1")
        from .engine_native import ITEM_KINDS   # live 12-16: an unknown kind ("manual") maps (trade item_kinds) or is misc
        from ..social.trade import D as TD
        kind = str(c.get("kind", "misc")).strip().lower()
        kind = kind if kind in ITEM_KINDS else TD["item_kinds"].get(kind, "misc")
        row = {"item": name, "qty": _fmt(qty), "kind": kind, "slot": c.get("slot", "pack"),
               "note": c.get("note", "")}
        at = t["rows"][-1] + 1 if t["rows"] else t["start"] + 2
        lines.insert(at, _row_line(t["head"], row))
        return "CHARACTER.md", "\n".join(lines), f"CHARACTER.items | + {name} x{_fmt(qty)}"
    i = hit[0]
    row = dict(zip(t["head"], _cells(lines[i])))
    what = []
    if "qty" in c:
        try:
            d = float(c["qty"])
        except (TypeError, ValueError):
            raise Reject(f"item {name}: qty must be a number") from None
        _usable(d, f"item {name}")
        old = _num(row.get("qty", "1")) or 1.0
        new = old + d
        if new < 0:
            raise Reject(f"item {name}: only {_fmt(old)} carried, cannot use {_fmt(-d)}")
        if new == 0:
            del lines[i]
            return "CHARACTER.md", "\n".join(lines), f"CHARACTER.items | - {name} (gone)"
        if "qty" in t["head"]:
            row["qty"] = _fmt(new)
        what.append(f"qty {_fmt(old)} -> {_fmt(new)}")
    if c.get("slot"):
        if "slot" not in t["head"]:
            raise Reject(f"item {name}: the item table has no slot column")
        what.append(f"slot {row.get('slot', '')} -> {c['slot']}")
        row["slot"] = _clean(c["slot"])
    if c.get("note"):
        row["note"] = _clean(c["note"])
    if not what and not c.get("note"):
        raise Reject(f"item {name}: nothing to change")
    lines[i] = _row_line(t["head"], row)
    return "CHARACTER.md", "\n".join(lines), f"CHARACTER.items.{name} | {'; '.join(what) or 'note'}"


# ---------------------------------------------------------------- turn file

def _turn_no(st: dict) -> int:
    m = re.search(r"\d+", st.get("last_turn", "") or "")
    return int(m.group(0)) if m else 0


def next_turn(root, st: dict) -> tuple[int, str]:
    """The next turn number and its file: after STATE last_turn AND every turn file already there (append-only log,
    never overwritten); TNNNN.md when the newest top-level turn file uses the T prefix, else NNNN.md."""
    if is_save(root):   # phase6-robustness.md: one query (iterdir + is_file per turn file was O(turns) queries a turn)
        names = [p[6:] for p in root.save.paths("TURNS") if "/" not in p[6:]]
    else:
        names = [p.name for p in ((root / "TURNS").iterdir() if (root / "TURNS").is_dir() else []) if p.is_file()]
    turns = sorted((int(m.group(1)), n) for n in names for m in [re.fullmatch(r"[Tt]?(\d+)\.md", n)] if m)
    n = max([_turn_no(st)] + [t for t, _ in turns]) + 1
    pre = "T" if turns and turns[-1][1][:1] in "Tt" else ""
    return n, f"TURNS/{pre}{n:04d}.md"


def _envelope(n: int, ctx: dict, deltas: list[str], rejected: list[str]) -> str:
    q = lambda v: '"' + _clean(v).replace('"', "'") + '"'   # noqa: E731
    out = [f"# T{n:04d}", "", "## Envelope", "| field | value |", "|---|---|"]
    for k in ("world_date_before", "mode", "player_input", "intent", "authorized_scope"):
        if ctx.get(k):
            out.append(f"| {k} | {q(ctx[k]) if k in ('player_input', 'world_date_before') else _clean(ctx[k])} |")
    rolls = ctx.get("rolls") or []
    if rolls:
        out += ["", "## Resolution", "| check | dice | total | target | degree |", "|---|---|---|---|---|"]
        for r in rolls:
            out.append("| " + " | ".join(_clean(r.get(k, "")) for k in ("check", "dice", "total", "target", "degree")) + " |")
    out += ["", "## Committed deltas", "| target | change | reason |", "|---|---|---|"]
    for d in deltas:
        out.append("| " + d + " |")
    if rejected:
        out += ["", "## Rejected requests", "| request | why |", "|---|---|"]
        out += [f"| {_clean(a)[:160]} | {_clean(b)} |" for a, b in rejected]
    if ctx.get("world_date_after"):
        out += ["", "## Close", "| field | value |", "|---|---|", f"| world_date_after | {q(ctx['world_date_after'])} |"]
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- the unfinished hero (test 1c)

_LOCKED = re.compile(r"^(\|\s*LOCKED\s*\|\s*)false(\s*\|)", re.M | re.I)


def hero_fallback(root) -> str:
    """test 1c code guard: play never runs on an unfinished hero. CHARACTER.md still an unlocked draft (LOCKED false)
    with every attribute 0 -> the hero's role words (profession / role / class rows, skillatoms roles) pick a primary
    (3) and a secondary (2) attribute, the rest get 1; the sheet is locked. "" when the sheet is fine (or missing),
    else a note of what code set. Twin: rust records::hero_fallback.
    ponytail: a keyword spread, not a synthesis; the GM's own P4 (the setup brief) is the real path."""
    from ..power import skillatoms
    rel = "CHARACTER.md"
    text = _read(root, rel)
    if not _LOCKED.search(text):
        return ""
    lines = text.split("\n")
    t = next((t for t in tables(text) if t["head"][:2] == ["attribute", "rating"]), None)
    if t is None or not t["rows"]:
        return ""
    rows = [_cells(lines[i]) for i in t["rows"]]
    words = [c[0] for c in rows if c and c[0]]
    if not words or any((NUM.match(c[1]) and float(NUM.match(c[1]).group()) != 0) for c in rows if len(c) > 1):
        return ""
    fields = [c for t2 in tables(text) if t2["head"][:2] == ["field", "value"]
              for c in (_cells(lines[i]) for i in t2["rows"]) if len(c) > 1]
    if not any(c[0].lower() == "name" and c[1] for c in fields):   # no name yet: a questionnaire still running
        return ""
    role = " ".join(c[1] for c in fields if c[0].lower() in ("profession", "role", "class"))
    got = skillatoms.roles(skillatoms.validate(role.split())["atoms"]) + ["force", "finesse"]
    from ..power import power
    rm = power.parse_roles(power._campaign(root).get("role_map", "")) or skillatoms.role_map(words)   # CAMPAIGN.md first
    first = rm.get(got[0], words[0])
    second = next((rm[r] for r in got[1:] if rm.get(r) and rm[r] != first), next((w for w in words if w != first), ""))
    score = {first: 3, second: 2}
    for i, c in zip(t["rows"], rows):
        lines[i] = "| " + " | ".join([c[0], str(score.get(c[0], 1))] + c[2:]) + " |"
    text = _LOCKED.sub(r"\1true\2", "\n".join(lines), count=1)
    text = re.sub(r"^(# CHARACTER[^\n]*?)\s*\(draft\)", r"\1", text, count=1, flags=re.M)
    _write(root, rel, text)
    return f"{first} 3, {second} 2, the rest 1; CHARACTER.md locked"


# ---------------------------------------------------------------- apply

def apply(campaign, changes: list, ctx: dict | None = None, turn_file: bool = True) -> dict:
    """Validate + apply a turn's change requests, write its turn file, advance STATE; one transaction on a game.db
    campaign (plain folders: file by file, for tests and tools). ctx: player_input, intent, mode, rolls [{check,
    dice, total, target, degree}], rng_cursor (int, where this turn's dice stream ended), world_date_after,
    absolute_day (the code clock's day), rejected ([[request json, why]] refused before apply: listed too).
    turn_file=False (pipeline turns: BOOKKEEP already wrote this turn): apply the requests to the CURRENT turn, no turn
    file and no last_turn / save_revision / rng_cursor advance (world_date / absolute_day still patched).
    Returns {"turn": n, "path": turn file, "applied": [...], "rejected": [[request, why]...]}."""
    root, ctx = P(campaign), dict(ctx or {})
    from .engine_native import state_map
    from ..pack import legacy   # legacy-ironman.md: a sealed run (dead / retired) is a read-only memorial
    sealed = legacy.writable(root)
    if sealed:
        return {"turn": _turn_no(state_map(root)), "path": "", "applied": [],
                "rejected": [[json.dumps(c, ensure_ascii=False, sort_keys=True), sealed] for c in changes or []]}

    def run() -> dict:
        st = state_map(root)
        n, turn_rel = next_turn(root, st) if turn_file else (_turn_no(st), "")
        if turn_file and n >= 1:   # test 1c: the first Records turn freezes the setup-time world (/pack: code only)
            from ..pack import worldpack
            worldpack.snapshot(root)
        turn = f"T{n:04d}"
        ctx.setdefault("world_date_before", st.get("world_date", "").strip().strip("\"'").strip())   # no stray quotes
        ctx.setdefault("mode", "PLAY")
        applied, deltas = [], []
        rejected = [list(r) for r in ctx.get("rejected") or []]   # refused before apply (practice.guard)
        for c in changes or []:
            c = alias(ascii_text(c))
            try:
                if not isinstance(c, dict) or c.get("op") not in OPS:
                    raise Reject(f"unknown op {c.get('op') if isinstance(c, dict) else c!r} (ops: {', '.join(OPS)})")
                op = c["op"]
                if op == "stat":
                    text, what = _stat(root, c, turn)
                    rel = "STATE.md"
                elif op == "field":
                    rel, text, what = _field(root, c)
                elif op == "row":
                    rel, text, what = _row(root, c, turn, ctx)
                elif op == "section":
                    rel, text, what = _section(root, c)
                elif op == "append":
                    rel, text, what = _append(root, c)
                elif op == "link":
                    rel, text, what = _link(root, c, turn)
                elif op == "party":   # party-companions.md: its own table (+ PARTY.md), in this transaction
                    from ..social import party
                    rel, text, what = "", "", "PARTY | " + party.apply_op(root, c, n)
                else:
                    rel, text, what = _item(root, c, turn)
                if rel:
                    why = app_owned(rel, _read(root, rel), text)
                    if why:
                        raise Reject(f"{op}: {why}")
                    _write(root, rel, text)
                applied.append(c)
                deltas.append(f"{what} | {_clean(c.get('why', '')) or op}")
            except (Reject, TypeError, ValueError, AttributeError, KeyError) as e:   # a malformed request: refuse it alone
                rejected.append([json.dumps(c, ensure_ascii=False, sort_keys=True), str(e)])
        from ..social import crew   # distinct-npcs.md: every NPC card ends the commit with its own free type
        for frel, ftext, what in crew.type_fixes(root, turn):
            _write(root, frel, ftext)
            deltas.append(f"{what} | code: cast diversity")
        rel = turn_rel
        state = _read(root, "STATE.md") or "| field | value |\n|---|---|\n"
        if turn_file:
            _write(root, rel, _envelope(n, ctx, deltas, rejected))
            state = tools.patch_row(state, "last_turn", turn)
            rev = _num(state_map(root).get("save_revision"))
            state = tools.patch_row(state, "save_revision", _fmt((rev or 0) + 1))
            if ctx.get("rng_cursor") is not None:
                state = tools.patch_row(state, "rng_cursor", str(int(ctx["rng_cursor"])))
        if ctx.get("world_date_after"):
            state = tools.patch_row(state, "world_date", _clean(ctx["world_date_after"]))
        if ctx.get("absolute_day") not in (None, ""):   # code clock (code-clock-2a.md): the .md carries the minute
            state = tools.patch_row(state, "absolute_day", _clean(ctx["absolute_day"]))
        _write(root, "STATE.md", state)
        return {"turn": n, "path": rel, "applied": applied, "rejected": rejected}

    if is_save(root):
        with root.save.tx():
            rep = run()
            derive(root.save)
        return rep
    return run()


# ---------------------------------------------------------------- the hidden change list at the end of a scene

CHANGES_MARK = "@@CHANGES"


def _salvage(s: str) -> list:
    """Every {...} with an "op" that decodes on its own, in order (nested objects stay inside their parent)."""
    out, dec, i = [], json.JSONDecoder(), 0
    while True:
        i = s.find("{", i)
        if i < 0:
            return out
        try:
            v, j = dec.raw_decode(s, i)
        except json.JSONDecodeError:
            i += 1
            continue
        if isinstance(v, dict) and "op" in v:
            out.append(v)
            i = j
        else:
            i += 1


def parse_changes(block: str) -> tuple[list, str]:
    """The text the stream filter captured from "@@CHANGES" on -> (change requests, error). The JSON list may sit in a
    ``` fence and may end with @@END; anything else is an error string (the caller asks once for a corrected list)."""
    s = block.strip()
    if s.startswith(CHANGES_MARK):
        s = s[len(CHANGES_MARK):]
    s = s.split("@@END")[0].strip()
    # full-1: any lead-in the model put between the mark and the list (`, **, :, a ```json fence) is not the list
    k = min([i for i in (s.find("["), s.find("{")) if i >= 0] or [len(s)])
    s = s[k:].rstrip().rstrip("`").strip()
    if not s:
        return [], ""
    try:
        v = json.loads(s)
    except json.JSONDecodeError as e:
        # one bad comma must not lose the whole turn: keep every change object that decodes on its own
        got = _salvage(s)
        if got:
            return got, ""
        return [], f"the @@CHANGES list is not valid JSON: {e.msg} at char {e.pos}"
    if isinstance(v, dict) and isinstance(v.get("changes"), list):
        v = v["changes"]
    if not isinstance(v, list):
        return [], "the @@CHANGES block must be a JSON list of change requests"
    return v, ""


# ---------------------------------------------------------------- vectors + self-check

VECTORS = Path(__file__).parent.parent / "data" / "records_vectors.json"


def run_vectors(regen: bool = False) -> int:
    """Each case: fixture files + changes + ctx -> the resulting files and report. Shared with rust records.rs."""
    import shutil
    import tempfile
    v = json.loads(VECTORS.read_text(encoding="utf-8"))
    n = 0
    for case in v["cases"]:
        d = Path(tempfile.mkdtemp(prefix="lbrec-"))
        try:
            for rel, text in case["files"].items():
                (d / rel).parent.mkdir(parents=True, exist_ok=True)
                (d / rel).write_bytes(text.encode("utf-8"))
            rep = apply(d, case["changes"], case.get("ctx"))
            got = {p.relative_to(d).as_posix(): p.read_bytes().decode("utf-8") for p in sorted(d.rglob("*.md"))}
            if regen:
                case["expect_files"], case["expect_report"] = got, rep
            else:
                assert got == case["expect_files"], (case["name"], {k: got.get(k) for k in got if got.get(k) != case["expect_files"].get(k)})
                assert rep == case["expect_report"], (case["name"], rep)
            n += 1
        finally:
            shutil.rmtree(d, ignore_errors=True)
    if regen:
        VECTORS.write_text(json.dumps(v, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return n


_LEAK_GM = ("## Hidden facts\n| fact | turn |\n|---|---|\n"
            "| Lady Qiao Wen is the Hollow Saint's informant; her plum silk hides a grey ash brand on her wrist. | T0000 |\n"
            "| Fat Bao's Cloudstep Jade Slip is real, stolen from Cloudpeak's library by Whisper Li two years ago. | T0000 |\n"
            "| The Sunken Sect did not drown by accident: in Year 977 Sect Mistress Lan Shui cracked the Nine Sorrows seal "
            "to steal its power. | T0000 |\n")
_LEAK_OK = ("T0003 · Year 1207 · 1/1 · 08:20 - Bought the Cloudstep Jade Slip from merchant Fat Bao for 78 taels; I learned "
            "it is a Cloudpeak Sect breathing manual.",
            "T0005 - Offered three silver for the brocade court robe; Fat Bao refused and revealed its purpose for Lord "
            "Qiao Wen's reception. I left.",
            "T0006 · Year 1207 · 1/3 · 12:20 · Arrived in Emberfall after two hungry days on the Cinder Road; the Tower of "
            "Nine Sorrows' third floor is sealed.",
            "[T0009] A cloaked knife-fighter ambushed me outside the forge. I fought to disarm him but failed, taking a graze.")


def _check() -> None:
    from . import store
    assert [t["head"] for t in tables("x\n| a | b |\n|---|---|\n| 1 | 2 |\n\n## H\n| c |\n|---|\n")] == [["a", "b"], ["c"]]
    n = run_vectors()
    assert parse_changes('@@CHANGES\n```json\n[{"op":"stat","key":"hp","delta":-1}]\n```\n@@END\n') == (
        [{"op": "stat", "key": "hp", "delta": -1}], "")
    assert parse_changes("@@CHANGES\n@@END") == ([], "") and parse_changes("@@CHANGES\n[1,")[1].startswith("the @@CHANGES")
    assert parse_changes('@@CHANGES {"changes": []}')[0] == []
    assert parse_changes('@@CHANGES`**:\n```json\n[{"op":"foe","name":"Wen"}]\n```')[0] == [{"op": "foe", "name": "Wen"}]
    # malformed requests are refused one by one, the rest still apply (as rust)
    with store.tempdir() as d:
        (Path(d) / "STATE.md").write_text("| field | value |\n|---|---|\n| tracks | hp=3/5 |\n", encoding="utf-8")
        rep = apply(Path(d), [{"op": "row", "file": "K.md", "values": ["x"]},
                              {"op": "stat", "key": "mp", "set": 1, "new": True, "max": "lots"},
                              {"op": "stat", "key": "hp", "delta": 1}], {})
        assert len(rep["rejected"]) == 2 and rep["applied"] == [{"op": "stat", "key": "hp", "delta": 1}], rep
        # full-3 (engine-fixes-2026-12-15.md): a JOURNAL line / row giving a GM_SECRET hidden fact away is refused
        (Path(d) / "GM_SECRET.md").write_text("## Hidden facts\n| fact | turn |\n|---|---|\n| Fat Bao's Cloudstep Jade Slip is "
                                              "real, stolen from Cloudpeak's library by Whisper Li. | T0000 |\n", encoding="utf-8")
        leak = "Studied the Cloudstep Jade Slip, stolen from Cloudpeak's library by the thief Whisper Li."
        rep = apply(Path(d), [{"op": "append", "file": "JOURNAL.md", "text": leak},
                              {"op": "row", "file": "JOURNAL.md", "values": {"line": leak}},
                              {"op": "append", "file": "JOURNAL.md", "text": "Bought the Cloudstep Jade Slip from Fat Bao."}], {})
        assert [r[1].split(":")[0] for r in rep["rejected"]] == ["append JOURNAL.md", "row JOURNAL.md"], rep
        assert "Whisper" not in (Path(d) / "JOURNAL.md").read_text(encoding="utf-8") and len(rep["applied"]) == 1, rep
        # live 2026-12-16: ordinary lines are no leak ("I", "Year 1207", the public Fat Bao + slip); a real one is
        (Path(d) / "GM_SECRET.md").write_text(_LEAK_GM, encoding="utf-8")
        for line in _LEAK_OK:
            assert secret_leak(Path(d), line) == "", line
        hf = hidden_facts(Path(d))   # 12-25: a paraphrase is a hint too, and a question about it is known as one
        assert secret_hint(hf, "Qiao Wen covers a grey brand on her wrist").startswith("Lady Qiao")
        assert not secret_hint(hf, "Lady Qiao Wen pours the tea and smiles") and not secret_hint(hf, "Fat Bao praises his Cloudstep Jade Slip")
        assert secret_hint(hf, "They say Lan Shui did it.").startswith("The Sunken") and not secret_hint(hf, "Fat Bao's Cloudstep Jade Slip gleams.")
        assert asks_secret(hf, "I ask Fat Bao what Lady Qiao Wen hides under her sleeves.")
        assert asks_secret(hf, "I ask who really sank the Sunken Sect and whether it was an accident.")
        assert not asks_secret(hf, "I greet Lady Qiao Wen.") and not asks_secret(hf, "I walk to the market.")
        assert secret_leak(Path(d), "Lady Qiao Wen is the Hollow Saint's informant, I am sure.").startswith("Lady Qiao")
    # a broken list keeps the objects that decode (a missing comma, a cut-off last item)
    assert parse_changes('@@CHANGES\n[{"op":"stat","key":"hp","delta":-1} {"op":"append","file":"J.md","text":"x"},'
                         '{"op":"row","file":"K.md","values":{"a":"1"}},{"op":"item","na')[0] == [
        {"op": "stat", "key": "hp", "delta": -1}, {"op": "append", "file": "J.md", "text": "x"},
        {"op": "row", "file": "K.md", "values": {"a": "1"}}]
    # the same changes through a game.db campaign: one transaction, typed view refreshed
    v = json.loads(VECTORS.read_text(encoding="utf-8"))["cases"][0]
    with store.tempdir() as d:
        src = Path(d) / "src"
        for rel, text in v["files"].items():
            (src / rel).parent.mkdir(parents=True, exist_ok=True)
            (src / rel).write_bytes(text.encode("utf-8"))
        save = store.import_folder(src, Path(d) / "db")
        rep = apply(save.root, v["changes"], v.get("ctx"))
        assert rep == v["expect_report"], rep
        for rel, text in v["expect_files"].items():
            assert (save.root / rel).read_text(encoding="utf-8") == text.replace("\r\n", "\n"), rel
        hp = save.con.execute("SELECT value FROM stat WHERE key='health'").fetchone()[0]
        assert hp == 3.0, hp
        assert not (Path(d) / "db" / "TURNS").exists(), "Records writes game.db, not the folder"
        # a failure inside apply rolls the whole turn back
        before = store.dump_hash(save)
        try:
            with save.tx():
                apply(save.root, [{"op": "stat", "key": "health", "delta": -1}], {})
                raise RuntimeError("boom")
        except RuntimeError:
            pass
        assert store.dump_hash(save) == before
        # test 1c: the first play turn freezes the setup-time world first (/pack packs it with no GM turn)
        from ..pack import worldpack
        w = Path(d) / "w"
        w.mkdir()
        (w / "CAMPAIGN.md").write_text("# CAMPAIGN — X\n| tone | calm |\n", encoding="utf-8")
        (w / "STATE.md").write_text("| field | value |\n|---|---|\n| last_turn | T0000 |\n", encoding="utf-8")
        apply(w, [{"op": "field", "file": "CAMPAIGN.md", "key": "tone", "value": "grim"}], {})
        assert (w / worldpack.GENESIS / "CAMPAIGN.md").read_text(encoding="utf-8") == "# CAMPAIGN — X\n| tone | calm |\n"
        assert "grim" in (w / "CAMPAIGN.md").read_text(encoding="utf-8")
        # test 1c: an unlocked all-zero hero is finished by code before play (rust records_hero_fallback twin)
        h = Path(d) / "h"
        h.mkdir()
        (h / "CAMPAIGN.md").write_bytes(b"| field | value |\n|---|---|\n"
                                        b"| role_map | force=Martial Might, finesse=Footwork, mind=Comprehension |\n")
        ch = ("# CHARACTER — Lin Yue (draft)\n\n## Header\n| field | value |\n|---|---|\n| LOCKED | false |\n\n## Identity\n"
              "| field | value |\n|---|---|\n| name | Lin Yue |\n| profession | outer disciple with a borrowed sword |\n\n"
              "## Attributes\n"
              "| attribute | rating |\n|---|---|\n| Martial Might | 0 |\n| Footwork | 0 |\n| Comprehension | 0 |\n")
        (h / "CHARACTER.md").write_bytes(ch.encode("utf-8"))
        assert hero_fallback(h) == "Martial Might 3, Footwork 2, the rest 1; CHARACTER.md locked"
        assert (h / "CHARACTER.md").read_bytes().decode("utf-8") == ch.replace(" (draft)", "").replace(
            "| LOCKED | false |", "| LOCKED | true |").replace("| Martial Might | 0 |", "| Martial Might | 3 |").replace(
            "| Footwork | 0 |", "| Footwork | 2 |").replace("| Comprehension | 0 |", "| Comprehension | 1 |")
        assert hero_fallback(h) == "", "locked now: never twice"
    print(f"records: {n} vector cases + store transaction ok")


if __name__ == "__main__":
    import sys
    from rpgtui.core import records as _r   # one module instance (store.VPath identity)
    if "--regen" in sys.argv:
        print("regenerated", _r.run_vectors(regen=True))
    else:
        _r._check()
