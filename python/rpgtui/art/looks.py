"""World looks — how places, factions, people, the hero and the setting LOOK, derived from the save.

Pure logic, no database: derive_all(game_dir) returns the rows ftsindex stores in index.db `looks`.
Each entity's words come from its `look:` field (src='look') or, for older saves, from a prose
fallback (src='prose'). Mirror of rust/src/art/looks.rs — the two must produce byte-identical rows, so
every rule here is plain ASCII/token logic (no regex, no Unicode casing) and the three tables live
in data/looks_*.txt, which Rust embeds with include_str!.

Spec: docs/features/world-looks.md.   Self-check: python -m rpgtui.art.looks
"""
from __future__ import annotations

import hashlib
from pathlib import Path

from ..core import engine_native as en
from ..core.store import P

DATA = Path(__file__).resolve().parent.parent / "data"


def _lines(name: str) -> list[str]:
    out = []
    for ln in (DATA / name).read_text(encoding="utf-8").split("\n"):
        ln = ln.strip()
        if ln and not ln.startswith("#"):
            out.append(ln)
    return out


_STOP_LINES = _lines("looks_stop.txt")
_KIND_LINES = _lines("looks_kinds.txt")
_FOLD_LINES = _lines("looks_fold.txt")

STOP = {w for ln in _STOP_LINES for w in ln.split(" ") if w}
FOLD: dict[str, str] = {}
for _ln in _FOLD_LINES:
    _to, _, _chars = _ln.partition(" ")
    for _ch in _chars:
        if _ch != " ":
            FOLD.setdefault(_ch, _to)
KW: dict[str, str] = {}          # keyword -> place kind
KINDS: list[str] = []            # the list the skill picks `kind:` from
for _ln in _KIND_LINES:
    _kind, _, _kws = _ln.partition(":")
    _kind = _kind.strip()
    KINDS.append(_kind)
    KW.setdefault(_kind, _kind)
    for _w in _kws.split(" "):
        if _w:
            KW.setdefault(_w, _kind)
KINDS.append("other")

# id prefixes that name a place, never a membership (loc:glasshouse is where someone is)
PLACE_PRE = ("loc", "room", "area", "zone", "place", "location", "region", "city", "country",
             "continent", "tower")
# Files that list places, first wins. GAZETTEER and TOWERS are place catalogues (every non-npc id
# is a place). WORLD.md is the registry of ALL entities, so only PLACE_PRE ids count there.
PLACE_FILES = ("GAZETTEER.md", "TOWERS.md", "WORLD.md")
# a faction name right after one of these is not a membership ("future Afterlight")
NEG = ("future", "former", "ex", "not", "non", "anti", "rival", "against")
PARENT_COLS = ("parent", "country", "city", "region", "within", "in")
PLACE_SKIP = ("id", "kind", "look", "owner", "parent", "provenance", "place", "name")


# ----------------------------- tokenizer -----------------------------

def toks(text: str | None) -> list[str]:
    """Raw tokens: fold accents (data table), ASCII-lowercase, split on [^a-z0-9]+.
    Combining marks U+0300..U+036F are dropped, so a decomposed 'é' still folds to 'e'."""
    out: list[str] = []
    cur: list[str] = []
    for ch in text or "":
        if 0x300 <= ord(ch) <= 0x36F:
            continue
        for c in FOLD.get(ch, ch):
            o = ord(c)
            if 65 <= o <= 90:
                o += 32
            if 97 <= o <= 122 or 48 <= o <= 57:
                cur.append(chr(o))
            elif cur:
                out.append("".join(cur))
                cur = []
    if cur:
        out.append("".join(cur))
    return out


def tokenize(text: str | None) -> list[str]:
    """THE tokenizer the art kits match against: toks(), drop len<3, drop stopwords.
    No synonyms, no plural stripping — the kits do that at match time."""
    return [t for t in toks(text) if len(t) >= 3 and t not in STOP]


def _alnum(c: str) -> bool:
    return ("a" <= c <= "z") or ("A" <= c <= "Z") or ("0" <= c <= "9")


def _low_or_digit(c: str) -> bool:
    return ("a" <= c <= "z") or ("0" <= c <= "9")


def is_id(s: str) -> bool:
    """`prefix:slug` entity id: [a-z][a-z0-9_]*:[a-z0-9][a-z0-9_-]*"""
    p = s.find(":")
    if p < 1 or p + 1 >= len(s):
        return False
    pre, slug = s[:p], s[p + 1:]
    if not ("a" <= pre[0] <= "z"):
        return False
    if not all(_low_or_digit(c) or c == "_" for c in pre):
        return False
    if not _low_or_digit(slug[0]):
        return False
    return all(_low_or_digit(c) or c in "-_" for c in slug)


def ws_split(s: str) -> list[str]:
    for c in "\t\r\n":
        s = s.replace(c, " ")
    return [w for w in s.split(" ") if w]


def _strip_punct(w: str) -> str:
    a, b = 0, len(w)
    while a < b and not _alnum(w[a]):
        a += 1
    while b > a and not _alnum(w[b - 1]):
        b -= 1
    return w[a:b]


def first_id(value: str | None) -> str | None:
    for w in ws_split(value or ""):
        t = _strip_punct(w)
        if is_id(t):
            return t
    return None


def clean(text: str | None) -> str:
    """Drop what is never a visual word: [T0007]-style provenance, entity ids, @tokens."""
    text = text or ""
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        if text[i] == "[" and i + 2 < n and text[i + 1] == "T" and "0" <= text[i + 2] <= "9":
            j = text.find("]", i)
            if j != -1:
                out.append(" ")
                i = j + 1
                continue
        out.append(text[i])
        i += 1
    return " ".join(w for w in ws_split("".join(out))
                    if not w.startswith("@") and not is_id(_strip_punct(w)))


def _is_turn_tok(t: str) -> bool:
    return len(t) in (4, 5) and t[0] == "t" and all("0" <= c <= "9" for c in t[1:])


def words(text: str | None) -> str:
    """looks.words: tokenize(clean(text)), turn tags dropped, de-duplicated in first-seen order."""
    seen: list[str] = []
    for t in tokenize(clean(text)):
        if not _is_turn_tok(t) and t not in seen:
            seen.append(t)
    return " ".join(seen)


def seq_in(hay: list[str], needle: list[str]) -> int:
    """Index of the first place the token run `needle` occurs in `hay`, else -1."""
    n = len(needle)
    if n == 0:
        return -1
    for i in range(len(hay) - n + 1):
        if hay[i:i + n] == needle:
            return i
    return -1


def _digits(t: str) -> bool:
    return all("0" <= c <= "9" for c in t)


def match_toks(text: str | None) -> list[str]:
    """Tokens for matching a place name against position text: toks() without the possessive
    's' and articles ("Nella's room" == nella-room), numbers without leading zeros (007 == 7)."""
    return [(t.lstrip("0") or "0") if _digits(t) else t
            for t in toks(text) if t not in ("s", "the", "a", "an")]


def _run_in(hay: list[str], nd: list[str], loose: bool = False) -> bool:
    """Token run `nd` occurs in `hay`. loose: the last needle token (4+ letters) may be a
    prefix of the hay token, so "room" finds "rooms"."""
    n = len(nd)
    if n == 0:
        return False
    for i in range(len(hay) - n + 1):
        if hay[i:i + n - 1] == nd[:-1]:
            h = hay[i + n - 1]
            if h == nd[-1] or (loose and len(nd[-1]) >= 4 and h.startswith(nd[-1])):
                return True
    return False


def _is_slug(t: str) -> bool:
    return len(t) >= 3 and all(_low_or_digit(c) or c in "-_" for c in t)


def resolve_place(places: list[tuple[str, str]], position_text: str | None) -> str | None:
    """A STATE `position` text -> the best known place id, or None. `places` = (id, label) in
    id order. First rule that hits wins; inside a rule the first/longest place wins:
      1. an id / @slug / `location=slug` token: the exact id, else the same slug or the id
         spelled with its prefix folded in (loc:tower-007 == tower:007 == tower-7);
      2. a place name (label, slug, or prefix+slug) as a run of words in the text, longest;
      3. the same with a plural-tolerant last word;
      4. every word of a 2+ word place name somewhere in the text, longest;
      5. the position's first clause as a run of words inside a place name, shortest name.
    ponytail: word heuristics, no fuzzy scoring; a miss is None and the fix is an id in STATE."""
    raw = position_text or ""
    text = raw
    for c in "=,;(){}[]\"'":
        text = text.replace(c, " ")
    ws = ws_split(text)
    info = [(pid, match_toks(label), match_toks(slug_of(pid)), match_toks(pid))
            for pid, label in places]

    for i, w in enumerate(ws):                      # 1. id tokens, in text order
        t = _strip_punct(w)
        if w.startswith("@"):
            forms = [match_toks(t)]
        elif is_id(t):
            if any(pid == t for pid, _ in places):
                return t
            forms = [match_toks(slug_of(t)), match_toks(t)]
        elif i > 0 and _strip_punct(ws[i - 1]) == "location" and _is_slug(t):
            forms = [match_toks(t)]
        else:
            continue
        for pid, _, st, it in info:
            if any(f and f in (st, it) for f in forms):
                return pid

    def ok(nd: list[str]) -> bool:
        return len("".join(nd)) >= 3 and not all(_digits(t) for t in nd)

    tt = match_toks(text)
    for rule in (2, 3, 4):                          # 2-4. a place name in the text
        best, best_key = None, (0, 0)
        for pid, lt, st, it in info:
            for nd in (lt, st, it):
                key = (len(nd), len("".join(nd)))
                if not ok(nd) or key <= best_key:
                    continue
                if rule == 4:
                    hit = len(nd) >= 2 and all(t in tt for t in nd)
                else:
                    hit = _run_in(tt, nd, rule == 3)
                if hit:
                    best, best_key = pid, key
        if best:
            return best

    clause = raw                                    # 5. the text inside a place name
    for key in ("location=", "location:"):
        p = clause.find(key)
        if p >= 0:
            clause = clause[p + len(key):]
            break
    clause = clause.lstrip(" {")
    for i, c in enumerate(clause):
        if c in ",;.[(}":
            clause = clause[:i]
            break
    ct = match_toks(clause.rsplit("=", 1)[-1])
    best, best_len = None, 0
    if ok(ct) and len("".join(ct)) >= 4:
        for pid, lt, st, _ in info:
            for hay in (lt, st):
                if _run_in(hay, ct) and (best is None or len(hay) < best_len):
                    best, best_len = pid, len(hay)
    return best


def slug_of(eid: str) -> str:
    return eid.split(":", 1)[1] if ":" in eid else eid


def title(slug: str) -> str:
    return " ".join(w[:1].upper() + w[1:] for w in slug.replace("_", "-").split("-") if w)


def cut(name: str | None) -> str:
    """Display name = text before the first ',' or ';'."""
    name = name or ""
    for i, c in enumerate(name):
        if c in ",;":
            return name[:i].strip()
    return name.strip()


# ----------------------------- md entries -----------------------------

def entries(text: str | None) -> list[dict]:
    """Every id-keyed entry of a GAZETTEER/FACTIONS file, in file order, from BOTH shapes:
    table rows with an `id` column, and `- prefix:slug — text | key: value | ...` bullets.
    -> {id, fields{lower key: value}, desc, indent (-1 for table rows), heading}."""
    out: list[dict] = []
    heading = ""
    block: list[str] = []

    def flush() -> None:
        for d in en.parse_tables("\n".join(block)):
            eid = (d.get("id") or "").strip("`*")
            if is_id(eid):
                out.append({"id": eid, "fields": {k: v for k, v in d.items() if k != "_row"},
                            "desc": "", "indent": -1, "heading": heading})
        block.clear()

    for raw in (text or "").split("\n"):
        line = raw[:-1] if raw.endswith("\r") else raw
        s = line.strip()
        if s.startswith("|"):
            block.append(line)
            continue
        if block:
            flush()
        if s.startswith("#"):
            heading = s.lstrip("#").strip()
            continue
        if not (s.startswith("- ") or s.startswith("* ")):
            continue
        rest = s[2:].strip()
        parts = ws_split(rest)
        if not parts:
            continue
        tok = parts[0]
        eid = tok.strip("`*")
        if not is_id(eid):
            continue
        segs = rest[len(tok):].split("|")
        fields: dict[str, str] = {}
        for seg in segs[1:]:
            p = seg.find(":")
            if p < 1:
                continue
            k = seg[:p].strip()
            if k and len(k) <= 24 and all(_alnum(c) or c in "_ -" for c in k):
                fields.setdefault(k.lower(), seg[p + 1:].strip())
        out.append({"id": eid, "fields": fields,
                    "desc": segs[0].strip().lstrip("—–-: ").strip(),
                    "indent": len(line) - len(line.lstrip(" \t")), "heading": heading})
    if block:
        flush()
    return out


def fields_of(text: str | None) -> dict[str, str]:
    """First-wins field map of a card/file: `key: value` lines, then field|value table rows.
    Empty values never shadow a later one."""
    m: dict[str, str] = {}
    for k, v in en.colon_fields(text):
        if v and k not in m:
            m[k] = v
    for d in en.parse_tables(text):
        k = (en.pick(d, en.KEY) or "").lower()
        v = en.pick(d, en.VALUE) or ""
        if k and v and k not in m:
            m[k] = v
    return m


def split_sections(text: str | None) -> list[tuple[str, str]]:
    """(heading, body) for each `## ` section."""
    out: list[tuple[str, str]] = []
    head: str | None = None
    body: list[str] = []
    for raw in (text or "").split("\n"):
        line = raw[:-1] if raw.endswith("\r") else raw
        if line.startswith("## "):
            if head is not None:
                out.append((head, "\n".join(body)))
            head, body = line[3:].strip(), []
        elif head is not None:
            body.append(line)
    if head is not None:
        out.append((head, "\n".join(body)))
    return out


def npc_files(game_dir: Path) -> list[str]:
    """NPC card files, repo-relative: NPCS.md, NPCS_*.md, NPCS/*.md (sorted within each group)."""
    out: list[str] = []
    if (game_dir / "NPCS.md").is_file():
        out.append("NPCS.md")
    try:
        names = sorted(p.name for p in game_dir.iterdir() if p.is_file())
    except OSError:
        names = []
    out += [n for n in names if n.startswith("NPCS_") and n.endswith(".md")]
    try:
        out += ["NPCS/" + n for n in sorted(p.name for p in (game_dir / "NPCS").iterdir()
                                              if p.is_file()) if n.endswith(".md")]
    except OSError:
        pass
    return out


def card_ids_without_look(text: str | None) -> list[str]:
    """Ids of `## npc:` cards with no look — the validator's NPC check."""
    missing = []
    for head, body in split_sections(text):
        parts = ws_split(head)
        if parts and parts[0].startswith("npc:") and is_id(parts[0]):
            if not fields_of(body).get("look"):
                missing.append(parts[0])
    return missing


# ----------------------------- place kind -----------------------------

def _vote(ts: list[str]) -> str | None:
    count: dict[str, int] = {}
    first: dict[str, int] = {}
    for i, t in enumerate(ts):
        k = KW.get(t)
        if k:
            count[k] = count.get(k, 0) + 1
            first.setdefault(k, i)
    best = None
    for k in count:
        if best is None or (count[k], -first[k]) > (count[best], -first[best]):
            best = k
    return best


def infer_kind(pid: str, label: str, prose: str) -> str | None:
    """place_kind for a place with no `kind:`. Order: id prefix, the name's head noun (word
    before 'of', else the last word), keyword vote over the description, vote over the name.
    ponytail: keyword heuristic, misses are NULL; the real fix is the GM writing kind:."""
    pre = pid.split(":", 1)[0]
    if pre in KW:
        return KW[pre]
    nt = [t for t in toks(label) if not all("0" <= c <= "9" for c in t)]
    if nt:
        head = nt[-1]
        if "of" in nt and nt.index("of") > 0:
            head = nt[nt.index("of") - 1]
        if head in KW:
            return KW[head]
    return _vote(toks(clean(prose))) or _vote(nt)


def explicit_kind(value: str | None) -> str | None:
    t = toks(clean(value))
    if not t:
        return None
    return t[0] if t[0] in KINDS else "other"


# ----------------------------- derivation -----------------------------

def raw_text(frags: list) -> str:
    """looks.text: the RAW source of `words` for the art kits (negators and repeats kept).
    Each fragment clean()ed (provenance, ids, @tokens out), empty ones dropped, joined by LF."""
    return "\n".join(c for c in (clean(f) for f in frags) if c)


def _row(eid, kind, place_kind, look, prose, faction, parent, label, file) -> dict:
    """prose = one string, or the list of fragments the words come from (in that order)."""
    frags = [prose] if isinstance(prose, str) or prose is None else list(prose)
    w = words(look)
    src, text = "look", raw_text([look])
    if not w:
        w, src, text = words(" ".join(f or "" for f in frags)), "prose", raw_text(frags)
    return {"id": eid, "kind": kind, "place_kind": place_kind, "words": w, "faction": faction,
            "parent": parent, "label": label, "src": src, "file": file, "text": text}


WHO = ("pronouns", "gender", "identity", "expression")   # = npc/vocab.json `about`: who a person is, never drawn


def _who(r: dict, f: dict) -> dict:
    """A person's looks.text + its `pronouns:` / `gender:` / `identity:` / `expression:` lines (cleaned):
    the NPC kit reads who the person is from them (no seeded beard on a woman) and never draws them."""
    r["text"] = "\n".join(([r["text"]] if r["text"] else []) + [f"{k}: {c}" for k in WHO for c in [clean(f.get(k))] if c])
    return r


def derive_places(text: str | None, file: str = "GAZETTEER.md") -> list[dict]:
    ents = [e for e in entries(text) if not e["id"].startswith("npc:")]
    if file == "WORLD.md":
        ents = [e for e in ents if e["id"].split(":", 1)[0] in PLACE_PRE]
    ids = [e["id"] for e in ents]
    out: list[dict] = []
    stack: list[tuple[int, str]] = []
    prev_heading = None
    for e in ents:
        eid, f = e["id"], e["fields"]
        if e["indent"] < 0 or e["heading"] != prev_heading:
            stack = []
        prev_heading = e["heading"]
        name = f.get("place") or f.get("name") or ""
        label = cut(name) or title(slug_of(eid))
        if e["indent"] < 0:
            frags = [v for k, v in f.items()
                     if k not in PLACE_SKIP and v and first_id(v) != v.strip()]
        else:
            frags = [e["desc"]]
        prose = " ".join(frags)
        parent = None
        for col in PARENT_COLS:
            v = f.get(col) or ""
            if not v:
                continue
            parent = first_id(v)
            if not parent:
                key = "-".join(toks(clean(v)))
                parent = next((i for i in ids if slug_of(i) == key), None)
            if parent:
                break
        if e["indent"] >= 0:
            while stack and stack[-1][0] >= e["indent"]:
                stack.pop()
            if not parent and stack:
                parent = stack[-1][1]
            stack.append((e["indent"], eid))
        if not parent:  # nesting by heading: "## Larkspur districts and sites" -> city:larkspur
            ht = toks(e["heading"])
            best = 0
            for c in ids:
                ct = toks(slug_of(c))
                if c != eid and len(ct) > best and len("".join(ct)) >= 3 and seq_in(ht, ct) >= 0:
                    parent, best = c, len(ct)
        if parent == eid:
            parent = None
        kind = explicit_kind(f.get("kind")) or infer_kind(eid, label, prose)
        r = _row(eid, "place", kind, f.get("look"), frags, None, parent, label, file)
        r["_owner"] = f.get("owner") or ""
        out.append(r)
    return out


def worldtree_places(text: str | None, seen: set) -> list[dict]:
    """era-world.md: the code-kept world tree (WORLDTREE.md Places table) as place rows: id, parent, name, and the
    row's kind + size as the words. Ids already listed by GAZETTEER / TOWERS / WORLD win (seen is extended)."""
    if not text:
        return []
    from ..world import world
    out = []
    for r in world.parse(text)[2]:
        if not is_id(r["id"]) or r["id"] in seen:
            continue
        seen.add(r["id"])
        frags = [r["kind"], r["size"]]
        kind = explicit_kind(r["kind"]) or infer_kind(r["id"], r["name"], " ".join(frags))
        row = _row(r["id"], "place", kind, None, frags, None, r["parent"] or None, cut(r["name"]) or title(slug_of(r["id"])),
                   "WORLDTREE.md")
        row["_owner"] = ""
        out.append(row)
    return out


def derive_named_places(text: str | None, file: str = "GAZETTEER.md") -> list[dict]:
    """A NAME-ONLY gazetteer (no ids): every heading of level 2+ and every `- **Name:** text`
    bullet is a place with the synthesized id `loc:<toks(name) joined by '-'>`. The ids live in
    the DB only; the save is never written. Parent = the enclosing heading's place. A heading's
    prose = the plain lines under it (tables and bold bullets excluded); a repeated name adds
    its lines to the first one. Used only when the file has no id-keyed place."""
    rows: list[dict] = []
    by_id: dict[str, dict] = {}
    stack: list[tuple[int, str]] = []
    cur: dict | None = None

    def add(name: str, frags: list[str]) -> dict | None:
        label = clean(name).strip().rstrip(":").strip()
        slug = "-".join(toks(label))
        if not slug:
            return None
        eid = "loc:" + slug
        r = by_id.get(eid)
        if r is None:
            parent = stack[-1][1] if stack else None
            r = {"id": eid, "label": label, "parent": None if parent == eid else parent, "frags": []}
            by_id[eid] = r
            rows.append(r)
        r["frags"] += frags
        return r

    for raw in (text or "").split("\n"):
        s = raw.strip()
        if s.startswith("#"):
            level = len(s) - len(s.lstrip("#"))
            while stack and stack[-1][0] >= level:
                stack.pop()
            cur = add(s.lstrip("#"), []) if level >= 2 else None
            if cur:
                stack.append((level, cur["id"]))
            continue
        if not s or s.startswith("|"):
            continue
        if (s.startswith("- ") or s.startswith("* ")) and s[2:].strip().startswith("**"):
            rest = s[2:].strip()
            end = rest.find("**", 2)
            if end > 2:
                add(rest[2:end], [rest[end + 2:].lstrip(" :\u2014\u2013-").strip()])
                continue
        if cur is not None:
            cur["frags"].append(s)
    out = []
    for r in rows:
        kind = infer_kind(r["id"], r["label"], " ".join(r["frags"]))
        row = _row(r["id"], "place", kind, None, r["frags"], None, r["parent"], r["label"], file)
        row["_owner"] = ""
        out.append(row)
    return out


def derive_factions(text: str | None, file: str = "FACTIONS.md") -> list[dict]:
    out: list[dict] = []
    for e in entries(text):
        eid, f = e["id"], e["fields"]
        if eid.startswith("npc:"):
            continue
        raw = f.get("organization") or f.get("name") or f.get("faction") or ""
        label = cut(raw) or title(slug_of(eid))
        frags = [raw] + [v for k, v in f.items()
                         if "function" in k or "description" in k] + [e["desc"]]
        r = _row(eid, "faction", None, f.get("look"), frags, None, None, label, file)
        r["_seat"] = f.get("seat") or ""
        r["_leader"] = first_id(f.get("leader") or f.get("head") or "")
        out.append(r)
    return out


def _name_to_id(value: str, rows: list[dict]) -> str | None:
    """A faction/place named by id, by slug, or by its label -> the id of a known row."""
    t = first_id(value)
    if t:
        if any(r["id"] == t for r in rows):
            return t
        value = slug_of(t)
    vt = toks(clean(value))
    if not vt:
        return None
    for r in rows:
        if toks(slug_of(r["id"])) == vt or toks(r["label"]) == vt:
            return r["id"]
    return None


def _membership(rest: str, factions: list[dict]) -> str | None:
    """Faction named in an identity line (after the person's name).
    ponytail: text heuristic for old saves; `faction:` on the card is the real answer."""
    for w in ws_split(rest):          # an id token: guild:afterlight, house:merrow
        t = _strip_punct(w)
        if is_id(t) and t.split(":", 1)[0] not in PLACE_PRE and not t.startswith("npc:"):
            for r in factions:
                if r["id"] == t or slug_of(r["id"]) == slug_of(t):
                    return r["id"]
    rt = toks(clean(rest))
    best, best_at, best_len = None, -1, 0
    for r in factions:                # the organization's name in prose
        nd = toks(r["label"])
        if len("".join(nd)) < 3:
            continue
        at = seq_in(rt, nd)
        if at < 0 or (at > 0 and rt[at - 1] in NEG):
            continue
        if best is None or at < best_at or (at == best_at and len(nd) > best_len):
            best, best_at, best_len = r["id"], at, len(nd)
    return best


def _after_name(identity: str) -> str:
    for i, c in enumerate(identity):
        if c in ",;":
            return identity[i + 1:]
    return ""


def _first_para(text: str | None, section: str) -> str:
    on = False
    got: list[str] = []
    for raw in (text or "").split("\n"):
        s = raw.strip()
        if s.startswith("#"):
            if on:
                break
            h = s.lstrip("#").strip()
            on = h.isascii() and h.lower() == section
            continue
        if not on:
            continue
        if not s:
            if got:
                break
            continue
        if s[:5].isascii() and s[:5].lower() == "look:":
            continue
        got.append(s)
    return " ".join(got)


def source_files(game_dir: Path) -> list[str]:
    game_dir = P(game_dir)
    out = [n for n in ("CAMPAIGN.md", "CHARACTER.md") + PLACE_FILES + ("WORLDTREE.md", "FACTIONS.md",)
           if (game_dir / n).is_file()]
    return out + npc_files(game_dir)


def fingerprint(game_dir: Path) -> str:
    """Changes when any looks source file or any data table changes -> looks are re-derived."""
    game_dir = P(game_dir)
    h = hashlib.sha256()
    for ln in _STOP_LINES + _KIND_LINES + _FOLD_LINES:
        h.update(ln.encode("utf-8") + b"\n")
    for rel in source_files(game_dir):
        try:
            data = (game_dir / rel).read_bytes()
        except OSError:
            continue
        h.update(rel.encode("utf-8") + b"\0" + hashlib.sha256(data).hexdigest().encode() + b"\n")
    return h.hexdigest()


COLS = ("id", "kind", "place_kind", "words", "faction", "parent", "label", "src", "file", "text")


def derive_all(game_dir: str | Path) -> list[dict]:
    """Every looks row for a save, unique by id (first wins: world, hero, places, factions,
    npcs), sorted by id. Cross-file links (seat -> owner, membership) are resolved here."""
    game_dir = P(game_dir)
    head_rows: list[dict] = []
    npc_rows: list[dict] = []

    camp = en.read(game_dir / "CAMPAIGN.md")
    if camp is not None:
        f = fields_of(camp)
        head_rows.append(_row("world", "world", None, f.get("look"),
                              [f.get("setting") or "", f.get("genre") or ""],
                              None, None, None, "CAMPAIGN.md"))

    char = en.read(game_dir / "CHARACTER.md")
    if char is not None:
        f = fields_of(char)
        head_rows.append(_who(_row("@protagonist", "hero", None, f.get("look"),
                                   _first_para(char, "appearance"), None, None,
                                   (f.get("name") or "").strip() or None, "CHARACTER.md"), f))

    places: list[dict] = []
    seen: set[str] = set()
    named: list[dict] = []
    for name in PLACE_FILES:
        got = derive_places(en.read(game_dir / name), name)
        if name == "GAZETTEER.md" and not got:
            named = derive_named_places(en.read(game_dir / name), name)
        for pr in got:
            if pr["id"] not in seen:
                seen.add(pr["id"])
                places.append(pr)
    # name-only gazetteer: a real id with the same slug wins (first in file order); parents follow
    real: dict[str, str] = {}
    for pr in places:
        real.setdefault(slug_of(pr["id"]), pr["id"])
    for pr in named:
        if pr["parent"]:
            pr["parent"] = real.get(slug_of(pr["parent"]), pr["parent"])
        if slug_of(pr["id"]) not in real:
            places.append(pr)
    places += worldtree_places(en.read(game_dir / "WORLDTREE.md"), seen)
    factions = derive_factions(en.read(game_dir / "FACTIONS.md"))

    seated: dict[str, list[str]] = {}
    for fr in factions:
        seat = _name_to_id(fr.pop("_seat"), places)
        fr["parent"] = seat
        if seat:
            seated.setdefault(seat, []).append(fr["id"])
    for pr in places:
        owner = pr.pop("_owner")
        # explicit owner wins; else the ONE faction seated here (2+ seats = shared ground, no owner)
        pr["faction"] = (_name_to_id(owner, factions) or first_id(owner)) if owner else None
        if not pr["faction"] and len(seated.get(pr["id"], [])) == 1:
            pr["faction"] = seated[pr["id"]][0]

    leader_of: dict[str, str] = {}
    for fr in factions:
        ld = fr.pop("_leader")
        if ld:
            leader_of.setdefault(ld, fr["id"])

    cards: list[dict] = []
    loose: list[tuple[str, str]] = []           # Appearance: lines outside any card
    for rel in npc_files(game_dir):
        for head, body in split_sections(en.read(game_dir / rel)):
            f = fields_of(body)
            parts = ws_split(head)
            if parts and parts[0].startswith("npc:") and is_id(parts[0]):
                ident = f.get("identity") or ""
                cards.append({"id": parts[0], "f": f, "identity": ident, "file": rel,
                              "label": cut(clean(ident)) or title(slug_of(parts[0]))})
            elif f.get("appearance"):
                loose.append((head, f["appearance"]))
    first_n: dict[str, int] = {}
    for c in cards:
        lt = toks(c["label"])
        if lt:
            first_n[lt[0]] = first_n.get(lt[0], 0) + 1
    extra: dict[str, str] = {}
    for head, text in loose:                    # "## Nella: ..." -> npc:nella-saye
        ht = toks(head)
        owner, best = None, 0
        for c in cards:
            lt = toks(c["label"])
            if len(lt) > best and seq_in(ht, lt) >= 0:
                owner, best = c["id"], len(lt)
        if owner is None:
            for c in cards:
                lt = toks(c["label"])
                if lt and len(lt[0]) >= 3 and first_n[lt[0]] == 1 and lt[0] in ht:
                    owner = c["id"]
                    break
        if owner:
            extra.setdefault(owner, text)
    for c in cards:
        f = c["f"]
        rest = _after_name(c["identity"])
        if f.get("faction"):
            fac = _name_to_id(f["faction"], factions) or first_id(f["faction"])
        else:
            fac = leader_of.get(c["id"]) or _membership(rest, factions)
        npc_rows.append(_who(_row(c["id"], "npc", None, f.get("look"),
                                  f.get("appearance") or extra.get(c["id"]) or rest,
                                  fac, None, c["label"], c["file"]), f))

    out: dict[str, dict] = {}
    for r in head_rows + places + factions + npc_rows:
        out.setdefault(r["id"], r)
    return [out[k] for k in sorted(out)]


# ============================ self-check ============================

def demo() -> None:
    import tempfile

    assert tokenize("Café-fog, the ELECTRIC trams; of ab") == ["cafe", "fog", "electric", "trams"]
    assert toks("Straße déjà") == ["strasse", "deja"] and toks("éa") == ["ea"]
    assert words("grey long coats, silver crane emblem [T0000] loc:x grey") == \
        "grey long coats silver crane emblem"
    assert is_id("npc:duke-aldric") and not is_id("06:12") and not is_id("Appearance:")
    assert infer_kind("loc:a", "Temple of Ash", "") == "temple"
    assert infer_kind("loc:a", "Harbor General", "Emergency wards and rehabilitation") == "hospital"
    assert infer_kind("city:x", "X", "a tavern") == "city"
    assert infer_kind("loc:a", "The Gilded Tankard", "nothing telling") is None
    assert explicit_kind("Tavern") == "tavern" and explicit_kind("spaceport") == "other"

    with tempfile.TemporaryDirectory() as tmp:
        g = Path(tmp)
        seed_demo(g)
        rows = {r["id"]: r for r in derive_all(g)}
        assert rows["world"]["src"] == "prose" and rows["world"]["words"] == "foggy port city canal noir"
        assert rows["@protagonist"]["words"] == "black braid scarred cheek oilskin coat"
        assert rows["@protagonist"]["label"] == "Vess Oren" and rows["@protagonist"]["kind"] == "hero"
        gh = rows["city:greyhold"]
        assert gh["src"] == "look" and gh["place_kind"] == "city" and gh["parent"] == "country:valdmark"
        assert gh["words"] == "grey granite walls slate roofs", gh
        assert gh["faction"] == "house:varn", "the one faction seated here owns it"
        tk = rows["loc:tankard"]
        assert tk["parent"] == "city:greyhold" and tk["faction"] == "house:renn", "explicit owner"
        assert tk["place_kind"] == "tavern" and tk["src"] == "prose", tk
        assert rows["country:valdmark"]["place_kind"] == "country"
        assert rows["house:varn"]["parent"] == "city:greyhold" and rows["house:varn"]["src"] == "look"
        assert rows["house:renn"]["parent"] is None and rows["house:renn"]["src"] == "prose"
        da = rows["npc:duke-aldric"]
        assert da["faction"] == "house:varn" and da["label"] == "Duke Aldric Varn" and da["src"] == "look"
        mi = rows["npc:mira"]
        assert mi["words"] == "red scarf freckles" and mi["src"] == "prose", mi
        assert mi["faction"] == "house:varn", "'former Renn' skipped, 'Varn scout' taken"
        assert derive_all(g) == derive_all(g), "pure"
        assert gh["text"] == "grey granite walls, slate roofs" and mi["text"] == "red scarf, freckles.\nidentity: Mira Holt, 30, former Renn courier, now Varn scout"
        assert rows["world"]["text"] == "A foggy port city\ncanal noir", "prose fragments, LF-joined"
        assert tk["text"] == "The Gilded Tankard, a smoky alehouse"
        assert card_ids_without_look((g / "NPCS.md").read_text(encoding="utf-8")) == ["npc:mira"]
        fp = fingerprint(g)
        (g / "FACTIONS.md").write_text("# FACTIONS\n", encoding="utf-8")
        assert fingerprint(g) != fp
    got = [(r["id"], r["label"], r["parent"], r["place_kind"], r["text"])
           for r in derive_named_places(NAMED_DEMO)]
    assert got == NAMED_WANT, got
    # real STATE positions of every test save (+ a few synthetic) -> place, shared with Rust
    places: list[tuple[str, str]] = []
    n = hit = 0
    for ln in (DATA / "position_cases.txt").read_text(encoding="utf-8").split("\n"):
        f = ln.split("\t")
        if ln.startswith("== "):
            places = []
        elif f[0] == "place":
            places.append((f[1], f[2]))
        elif f[0] == "case":
            got = resolve_place(sorted(places), f[2]) or "-"
            assert got == f[1], f"position {f[2]!r}: got {got}, want {f[1]}"
            n, hit = n + 1, hit + (got != "-")
    assert n >= 29 and hit >= 14, (n, hit)
    assert match_toks("Nella's Room 007, the 0") == ["nella", "room", "7", "0"]
    print("looks self-check OK — tokenizer + entries + kind inference + seat/owner/membership "
          f"+ positions ({hit}/{n} resolve)")


# name-only gazetteer fixture, shared with rust/src/art/looks.rs tests::named_places
NAMED_DEMO = ("# GAZETTEER\n\n## The Aetherian Continent [T1491]\nOld trade roads, no single kingdom. [T1491]\n\n"
              "### Kingdom of Astrelia [T0000; clarified T1491]\nCentral kingdom.\n- a plain bullet\n\n"
              "## Kingdom of Astrelia [T0000]\nNo hat, no crown: white-stone walls.\n\n"
              "### Caelan's Hidden Practice Facility [T0218]\n| a | b |\n\n"
              "- **Veyr March:** storm-walled eastern territory; seat at Blackglass Keep. [T0000]\n"
              "* **Temple of Ash** \u2014 grey shrine\n- **:** nothing\n")
NAMED_WANT = [
    ("loc:the-aetherian-continent", "The Aetherian Continent", None, "street", "Old trade roads, no single kingdom."),
    ("loc:kingdom-of-astrelia", "Kingdom of Astrelia", "loc:the-aetherian-continent", "country",
     "Central kingdom.\n- a plain bullet\nNo hat, no crown: white-stone walls."),
    ("loc:caelan-s-hidden-practice-facility", "Caelan's Hidden Practice Facility", "loc:kingdom-of-astrelia",
     None, ""),
    ("loc:veyr-march", "Veyr March", "loc:caelan-s-hidden-practice-facility", None,
     "storm-walled eastern territory; seat at Blackglass Keep."),
    ("loc:temple-of-ash", "Temple of Ash", "loc:caelan-s-hidden-practice-facility", "temple", "grey shrine"),
]


def seed_demo(g: Path) -> None:
    """The fixture the Python and Rust tests share (rust/src/art/looks.rs tests::seed)."""
    def w(name: str, body: str) -> None:
        (g / name).write_text(body, encoding="utf-8", newline="\n")
    w("CAMPAIGN.md", "| field | value |\n|---|---|\n| genre | canal noir |\n| setting | A foggy port city |\n")
    w("CHARACTER.md", "| field | value |\n|---|---|\n| name | Vess Oren |\n\n## Appearance\n"
      "look: black braid, scarred cheek, oilskin coat\n\nTall and tired.\n")
    w("GAZETTEER.md", "# GAZETTEER\n"
      "- country:valdmark — northern kingdom, rival of Ostmark [T0000]\n"
      "  - city:greyhold — capital, seat of house:varn | kind: city | "
      "look: grey granite walls, slate roofs [T0000]\n"
      "    - loc:tankard — The Gilded Tankard, a smoky alehouse | owner: house:renn [T0000]\n")
    w("FACTIONS.md", "# FACTIONS\n"
      "- house:varn | rank: Duke (major) | seat: greyhold | head: npc:duke-aldric | "
      "look: grey long coats, silver crane emblem [T0000]\n"
      "- house:renn | rank: Baron (minor) | seat: fenwick | head: npc:baron-tove [T0000]\n")
    w("NPCS.md", "# NPCS\n## npc:duke-aldric  [T0000]\n"
      "identity: Duke Aldric Varn, 54, lord of Greyhold, house:varn\n"
      "look: iron-grey beard, heavy fur mantle, signet ring\nfaction: house:varn\n\n"
      "## npc:mira  [T0000]\nidentity: Mira Holt, 30, former Renn courier, now Varn scout\n\n"
      "## Mira: notes [T0003]\nAppearance: red scarf, freckles.\n")


if __name__ == "__main__":
    demo()
