"""Deterministic knowledge/relationship graph over a campaign's Markdown save.

Pure logic — NO database, NO I/O beyond engine_native.read (the same canonical md
read the validator uses). This is the Python port of skills/rpg-engine/engine/lib/graph.mjs
(build_graph / knows / query — the who-knows-what firewall) PLUS the Phase 2/3 edge
derivation that persistence (ftsindex) rides on.

Why no embeddings: the save's entities are EXPLICIT id tokens (@protagonist, npc:elias-renn,
tower:001, thread:hundredth-wish). Latent edges come from deterministic id-mention extraction,
not fuzzy vectors — so the whole graph is byte-reproducible and survives the golden rebuild.

Graph model:
  nodes  id ('@protagonist' | 'npc:x' | 'tower:001' | 'thread:x' | 'turn:0042' | 'fact:<hash>')
         kind derived from the id prefix (actor|tower|thread|faction|...|turn|fact|other)
  edges  (src, dst, type, turn, cls, attrs, file)
         type = knows   KNOWLEDGE row:      owner  --knows-->   fact   (cls = class)
                social  RELATIONSHIPS row:  source --social-->  target (attrs = weights)
                mentions id co-occurrence:  turn/thread/fact --mentions--> entity

CODE-01: graph output is a DEV/OOC surface — never relay it into player-facing prose.
gm-secret knowledge stays in the graph (the firewall needs it); the recall class filter,
not this module, is what keeps it out of the player packet.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from ..core import engine_native as en
from ..core.engine_native import FACT, FROM, HOLDER, KLASS, TO, TURN_BRANCH
from ..core.store import P

KNOWN_CLASS = {"player-visible", "character-known", "actor-known", "gm-secret"}

# Entity id grammar. Prefix is whitelisted so prose times ("06:12", "14:00") never match.
# Prefixes observed in real saves: npc tower loc thread item guild clan rune; the rest are
# forward-compatible. `loc`/`room`/`area`/`zone` are the position vocabulary.
_KINDS = (
    "npc", "tower", "thread", "faction", "place", "clan", "org", "item", "rune",
    "party", "team", "guild", "event", "god", "title", "region", "location",
    "loc", "room", "area", "zone",
)
# longest-first alternation so 'location' isn't shadowed by 'loc'
_PREFIX_ALT = "|".join(sorted(_KINDS, key=len, reverse=True))
ENTITY_RE = re.compile(r"@[a-z][a-z0-9-]+|(?:" + _PREFIX_ALT + r"):[a-z0-9][a-z0-9-]*")
_TURN_NUM = re.compile(r"T?(\d{3,4})")

# The PC actor aliases; every other @token is a position marker (@loc, @room-307), unless it
# aliases a known npc (@nella-saye -> npc:nella-saye), resolved at canonicalization time.
_PC = {"protagonist", "player"}
_PLACE_PREFIXES = {"loc", "room", "area", "zone", "place", "location", "region"}


def node_kind(node_id: str) -> str:
    if node_id.startswith("@"):
        return "actor" if node_id[1:] in _PC else "place"
    pre = node_id.split(":", 1)[0] if ":" in node_id else ""
    if pre == "npc":
        return "actor"
    if pre == "fact":
        return "fact"
    if pre == "turn":
        return "turn"
    if pre in _PLACE_PREFIXES:
        return "place"
    if pre in _KINDS:
        return pre
    return "other"


def normalize_fact(fact) -> str:
    """Lowercase, strip leading articles, collapse whitespace — the lexical firewall norm
    (port of graph.mjs normalizeQuery). Also the basis of the content-addressed fact id.
    re.ASCII on purpose: \\b and \\s then mean the same bytes as in graph.rs (and JS \\b is
    ASCII too), so the fact ids agree ("A-2149" loses its "a" everywhere)."""
    s = str(fact if fact is not None else "").lower()
    s = re.sub(r"\b(the|a|an)\b", " ", s, flags=re.ASCII)
    s = re.sub(r"\s+", " ", s, flags=re.ASCII)
    return s.strip(" ")


def fact_id(content: str) -> str:
    """Content-addressed fact node id. Identical facts owned by different actors share the
    node (so 'who all knows X' is a star around one fact), and the id is stable across rebuilds.
    SHA-256 (not sha1) so the Node, Python, and Rust implementations agree on the same ids."""
    h = hashlib.sha256(normalize_fact(content).encode("utf-8")).hexdigest()[:12]
    return f"fact:{h}"


# A small English/role stoplist so a display-name alias can't be a common prose word.
_NAME_STOP = {"the", "and", "for", "you", "his", "her", "him", "she", "was", "are",
              "day", "one", "two", "red", "ash", "ors", "sae"}  # last 3: too-short/ambiguous names


def _word_in(hay: str, needle: str) -> bool:
    """needle occurs in hay on word boundaries (same \\b semantics the name matcher uses)."""
    return re.search(r"(?<!\w)" + re.escape(needle) + r"(?!\w)", hay) is not None


ALIAS_FILES = ("NPCS.md", "CHARACTER.md", "TOWERS.md", "FACTIONS.md", "LINKS.md")   # what load_aliases reads
_ALIASES: dict[str, tuple] = {}   # game dir -> (stat signature, loaded at, aliases)


def load_aliases(game_dir: str | Path) -> dict:
    """_load_aliases, cached per game dir while its source files keep their mtime + size (fts-traversal-2026-12.md j:
    it was parsed 4x per MEMORY block). The cache is trusted only once every source is older than its load by 2 s
    (racy-clean rule: a same-size rewrite in the same clock tick reloads). The dict is shared: callers never mutate it.
    Twin: graph::load_aliases."""
    import time
    game_dir = P(game_dir)
    sig = []
    for n in ALIAS_FILES:
        try:
            st = (game_dir / n).stat()
            sig.append((st.st_mtime, st.st_size))
        except OSError:
            sig.append(None)
    hit = _ALIASES.get(str(game_dir))
    if hit and hit[0] == sig and all(s is None or s[0] < hit[1] - 2.0 for s in sig):
        return hit[2]
    now = time.time()
    al = _load_aliases(game_dir)
    _ALIASES[str(game_dir)] = (sig, now, al)
    return al


def _load_aliases(game_dir: Path) -> dict:
    """Deterministic alias map from the committed save, for mention canonicalization:
      - every npc id (so @slug -> npc:slug and name-token -> npc:slug)
      - display names from NPCS.md `identity` field (full name + unambiguous first name)
      - the PC's name from CHARACTER.md -> @protagonist
    Ambiguous first names (shared by 2+ cast) collapse to full-name-only. Returns
    {'npc_ids': set, 'names': {lower_alias: id}, 'name_re': compiled|None}."""
    game_dir = P(game_dir)
    npc_ids: set[str] = set()
    full: dict[str, str] = {}       # full name -> id (always safe)
    first_counts: dict[str, int] = {}
    first_map: dict[str, str] = {}

    text = en.read(game_dir / "NPCS.md") or ""
    for sec in re.split(r"(?m)^##\s+", text)[1:]:
        nid = sec.split("\n", 1)[0].strip().split()[0]  # 'npc:nella-saye' (strip [T...])
        if not nid.startswith("npc:"):
            continue
        npc_ids.add(nid)
        # card form 'identity: Lady Qiao Wen, 48, …' (the name is the part before , ; ( |); tables come first below
        card = next((re.split(r"[,;(|]", ln.split(":", 1)[1])[0] for ln in sec.split("\n")
                     if ln.strip().lower().startswith("identity:")), None)
        rows = en.parse_tables("## " + sec) + ([{"field": "identity", "value": card}] if card else [])
        for d in rows:
            if (d.get("field") or "").lower() == "identity":
                name = str(d.get("value", "")).split(";")[0].strip().lower()
                if name and name not in _NAME_STOP:
                    full[name] = nid
                    tok = name.split()[0]
                    if len(tok) >= 3 and tok not in _NAME_STOP:
                        first_counts[tok] = first_counts.get(tok, 0) + 1
                        first_map[tok] = nid
                break

    names = dict(full)
    for tok, cnt in first_counts.items():
        if cnt == 1 and tok not in full:   # unambiguous, not already a full-name key
            names[tok] = first_map[tok]

    pname = None
    for d in en.parse_tables(en.read(game_dir / "CHARACTER.md")):
        if (d.get("field") or "").lower() == "name":
            pname = str(d.get("value", "")).strip().lower()
            break
    if pname:
        names[pname] = "@protagonist"
        first = pname.split()[0]
        if len(first) >= 3 and first not in _NAME_STOP:
            names[first] = "@protagonist"

    # Tower + faction display names → their catalogue id (tower:007 <- "Hammerfall",
    # guild:afterlight <- "Afterlight"). Conservative: skip any name that word-overlaps an
    # existing alias of a different id (clan "Vale" vs npc "Dorian Vale") — ambiguous, so FTS
    # handles it. Dropping overlaps keeps the per-alias matcher equivalent to a non-overlapping
    # finditer, which is what keeps the Python and Rust indexes byte-identical.
    def _add_catalog(path: str, id_key: str, name_key: str) -> None:
        for d in en.parse_tables(en.read(game_dir / path) or ""):
            cid = str(d.get(id_key, "")).strip()
            pre = cid.split(":", 1)[0] if ":" in cid else ""
            if not pre or pre == "npc" or ":" not in cid:
                continue
            nm = str(d.get(name_key, "")).strip().lower()
            if not nm or nm in _NAME_STOP or nm in names:
                continue
            if any(oid != cid and (_word_in(onm, nm) or _word_in(nm, onm))
                   for onm, oid in names.items()):
                continue
            names[nm] = cid

    _add_catalog("TOWERS.md", "id", "name")
    _add_catalog("FACTIONS.md", "id", "organization")
    # recall-upgrades.md: LINKS.md (the commit's `link` requests) — "the crossing" -> loc:old-bridge. Same
    # conservative overlap rule; the phrase is matched without its leading article.
    for d in en.parse_tables(en.read(game_dir / "LINKS.md") or ""):
        lid = link_id(d.get("id"))
        nm = link_alias(d.get("text"))
        if not lid or not nm or nm in _NAME_STOP or nm in names:
            continue
        if any(oid != lid and (_word_in(onm, nm) or _word_in(nm, onm)) for onm, oid in names.items()):
            continue
        names[nm] = lid

    name_re = None
    if names:
        alt = "|".join(re.escape(a) for a in sorted(names, key=len, reverse=True))
        name_re = re.compile(r"\b(" + alt + r")\b", re.IGNORECASE)
    return {"npc_ids": npc_ids, "names": names, "name_re": name_re}


def link_id(v) -> str | None:
    """A LINKS.md / `link` request id: one whole entity id (kind:slug of a known kind, or @protagonist), else None."""
    t = str(v or "").strip().lower()
    return t if ENTITY_RE.fullmatch(t) and (":" in t or t[1:] in _PC) else None


def link_alias(v) -> str:
    """The alias a linked phrase is matched by: lower-cased, spaces collapsed, a leading the/a/an dropped; '' when
    shorter than 3 chars. Twin: graph::link_alias."""
    t = " ".join(str(v or "").lower().split())
    for art in ("the ", "a ", "an "):
        if t.startswith(art):
            t = t[len(art):]
            break
    return t if len(t) >= 3 else ""


def canon_id(tok: str, aliases: dict | None = None) -> str:
    """Canonicalize one entity token. @protagonist/@player stay the PC; @slug that names a
    known npc merges to npc:slug; any other @slug is a place marker kept as-is."""
    if tok.startswith("@"):
        slug = tok[1:]
        if slug in _PC:
            return "@protagonist"
        if aliases and ("npc:" + slug) in aliases["npc_ids"]:
            return "npc:" + slug
    return tok


def extract_entities(text: str | None, aliases: dict | None = None) -> list[str]:
    """Sorted unique canonical entity ids mentioned in text (deterministic). With `aliases`,
    @tokens canonicalize and display names (Nella, Rian) resolve to ids — the big coverage
    win, since turn prose names the cast but rarely writes the ids.
    ponytail: name resolution is a conservative boundary+stoplist heuristic; a novel cast with
    common-word names needs the stoplist widened, not a smarter matcher."""
    if not text:
        return []
    out = {canon_id(t, aliases) for t in ENTITY_RE.findall(text)}
    if aliases and aliases.get("name_re"):
        for m in aliases["name_re"].finditer(text):
            out.add(aliases["names"][m.group(1).lower()])
    return sorted(out)


def _turn_of(row_text: str) -> int | None:
    m = _TURN_NUM.search(row_text or "")
    return int(m.group(1)) if m else None


# --------------------------------------------------------------------------
# build_graph / knows / query — in-memory firewall port of graph.mjs (deterministic)
# --------------------------------------------------------------------------

def build_graph(game_dir: str | Path) -> dict:
    """{active_branch, nodes[], knows[], relationships[]} — mirrors graph.mjs buildGraph.
    knows row:  {holder, fact, class, branch}.  relationship: {from, to, attrs}."""
    game_dir = P(game_dir)
    aliases = load_aliases(game_dir)
    nodes: set[str] = set()
    knows: list[dict] = []
    relationships: list[dict] = []

    for d in en.parse_tables(en.read(game_dir / "KNOWLEDGE.md")):
        holder = en.pick(d, HOLDER)
        fact = en.pick(d, FACT)
        if not holder or not fact:
            continue  # holderless (player/world-visible) -> not NPC-private
        holder = canon_id(holder, aliases)
        bm = TURN_BRANCH.search(d.get("_row", ""))
        cls = (en.pick(d, KLASS) or "").lower()
        nodes.add(holder)
        knows.append({
            "holder": holder, "fact": fact,
            "class": cls if cls in KNOWN_CLASS else "gm-secret",
            "branch": bm.group(1) if bm else "main",
        })

    for d in en.parse_tables(en.read(game_dir / "RELATIONSHIPS.md")):
        a = en.pick(d, FROM)
        b = en.pick(d, TO)
        if not a or not b:
            continue
        a = canon_id(a, aliases)
        b = canon_id(b, aliases)
        nodes.add(a)
        nodes.add(b)
        skip = set(FROM) | set(TO) | {"_row"}
        attrs = {k: v for k, v in d.items() if k not in skip}
        relationships.append({"from": a, "to": b, "attrs": attrs})

    active = (en.state_map(game_dir).get("active_branch") or "main").strip() or "main"
    return {"active_branch": active, "nodes": sorted(nodes),
            "knows": knows, "relationships": relationships}


def knows(graph: dict, holder: str, fact: str) -> bool:
    """Substring firewall: does `holder` own a committed knowledge row matching `fact`?"""
    f = normalize_fact(fact)
    h = str(holder).lower()
    return any(e["holder"].lower() == h and f in normalize_fact(e["fact"])
               for e in graph["knows"])


def query(game_dir: str | Path, holder: str, fact: str) -> bool:
    return knows(build_graph(game_dir), holder, fact)


# --------------------------------------------------------------------------
# derive_edges — per-file deterministic edge rows that ftsindex persists.
# Called once per indexed file; returns rows tagged with `file` so an incremental
# re-index can DELETE WHERE file=? then re-insert. Edges are sorted for byte-stable rebuild.
# --------------------------------------------------------------------------

def attrs_json(attrs: dict | None) -> str | None:
    """THE stored form of edges.attrs: compact JSON, keys sorted, non-ASCII kept as-is.
    Byte-identical to graph.rs social_attrs (serde_json over a BTreeMap)."""
    if not attrs:
        return None
    return json.dumps(attrs, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _edge(src, dst, typ, turn=None, cls=None, attrs=None, label=None) -> dict:
    return {"src": src, "dst": dst, "type": typ, "turn": turn,
            "cls": cls, "attrs": attrs, "label": label}


def derive_edges(rel: str, turn: int | None, text: str | None,
                 aliases: dict | None = None) -> list[dict]:
    """Edge rows for one indexed file. rel is the repo-relative path; turn is its turn
    number (None for state files). High-signal sources only: KNOWLEDGE, RELATIONSHIPS,
    THREADS, and turn files. `aliases` (from load_aliases) canonicalizes @tokens and resolves
    display names in mention edges. Deterministic + sorted."""
    name = rel.rsplit("/", 1)[-1]
    out: list[dict] = []

    if name == "KNOWLEDGE.md":
        for d in en.parse_tables(text):
            holder = en.pick(d, HOLDER)
            fact = en.pick(d, FACT)
            if not holder or not fact:
                continue
            holder = canon_id(holder, aliases)
            fid = fact_id(fact)
            cls = (en.pick(d, KLASS) or "").lower()
            cls = cls if cls in KNOWN_CLASS else "gm-secret"
            t = _turn_of(d.get("_row", ""))
            label = " ".join(str(fact).split())[:120]  # fact node display text
            out.append(_edge(holder, fid, "knows", t, cls, label=label))
            # fact mentions the entities named in its content (latent edge)
            for ent in extract_entities(fact, aliases):
                if ent != holder:
                    out.append(_edge(fid, ent, "mentions", t))

    elif name == "RELATIONSHIPS.md":
        for d in en.parse_tables(text):
            a = en.pick(d, FROM)
            b = en.pick(d, TO)
            if not a or not b:
                continue
            a = canon_id(a, aliases)
            b = canon_id(b, aliases)
            skip = set(FROM) | set(TO) | {"_row", "turn"}
            attrs = {k: v for k, v in d.items() if k not in skip and v not in ("", None)}
            out.append(_edge(a, b, "social", _turn_of(d.get("_row", "")),
                             attrs=attrs or None))

    elif name == "THREADS.md":
        for d in en.parse_tables(text):
            tid = d.get("id")
            if not tid:
                continue
            t = _turn_of(d.get("_row", ""))
            for ent in extract_entities(d.get("_row", ""), aliases):
                if ent != tid:
                    out.append(_edge(tid, ent, "mentions", t))

    elif name == "LINKS.md":   # recall-upgrades.md: the linked turn mentions the id (label = the phrase)
        for d in en.parse_tables(text):
            lid = link_id(d.get("id"))
            t = _turn_of(str(d.get("turn") or ""))
            if lid and t is not None:
                out.append(_edge(f"turn:{t:04d}", canon_id(lid, aliases), "mentions", t,
                                 label=" ".join(str(d.get("text") or "").split())[:120] or None))

    elif turn is not None:
        src = f"turn:{turn:04d}"
        for ent in extract_entities(text, aliases):
            out.append(_edge(src, ent, "mentions", turn))

    out.sort(key=lambda e: (e["type"], e["src"], e["dst"], e["turn"] or -1))
    return out


# ============================ self-check ============================

def demo() -> None:
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        g = Path(tmp)
        (g / "KNOWLEDGE.md").write_text(
            "| owner | content | class | turn |\n|---|---|---|---|\n"
            "| npc:elias-renn | The raven over tower:003 is an omen. | actor-known | T0007 |\n"
            "| @protagonist | The raven over tower:003 is an omen. | gm-secret | T0008 |\n")
        (g / "RELATIONSHIPS.md").write_text(
            "## Directed social edges\n"
            "| source | target | trust | affection | turn |\n|---|---|---|---|---|\n"
            "| @protagonist | npc:elias-renn | 0.64 | 0 | T0007 |\n")
        (g / "THREADS.md").write_text(
            "| id | status | opened | owed / payoff | last_touched |\n|---|---|---|---|---|\n"
            "| thread:omen | open | T0007 | Learn why npc:elias-renn fears tower:003. | T0009 |\n")
        (g / "STATE.md").write_text("active_branch: main\n")

        # --- build_graph: firewall port parity ---
        gr = build_graph(g)
        assert "npc:elias-renn" in gr["nodes"] and "@protagonist" in gr["nodes"]
        assert knows(gr, "npc:elias-renn", "raven over tower:003"), "holder owns fact"
        assert not knows(gr, "npc:mira-solis", "raven"), "non-holder does not"
        assert gr["relationships"][0]["from"] == "@protagonist"

        # --- content-addressed fact: same fact, two owners -> one fact node, two knows edges ---
        ke = derive_edges("KNOWLEDGE.md", None, (g / "KNOWLEDGE.md").read_text())
        knows_e = [e for e in ke if e["type"] == "knows"]
        assert len(knows_e) == 2, knows_e
        assert knows_e[0]["dst"] == knows_e[1]["dst"], "identical fact shares node"
        assert {e["cls"] for e in knows_e} == {"actor-known", "gm-secret"}
        # fact mentions the tower named in its content
        fm = [e for e in ke if e["type"] == "mentions"]
        assert any(e["dst"] == "tower:003" for e in fm), fm

        # --- social edge carries weight attrs, not the turn column ---
        re_ = derive_edges("RELATIONSHIPS.md", None, (g / "RELATIONSHIPS.md").read_text())
        soc = [e for e in re_ if e["type"] == "social"]
        assert soc and soc[0]["attrs"]["trust"] == "0.64" and "turn" not in soc[0]["attrs"]

        # --- stored attrs: compact, sorted keys, raw non-ASCII; every non-key column kept ---
        assert attrs_json(soc[0]["attrs"]) == '{"affection":"0","trust":"0.64"}'
        assert attrs_json({}) is None and attrs_json({"é": 'a"b'}) == '{"é":"a\\"b"}'
        led = derive_edges("RELATIONSHIPS.md", None,
                           "| from | to | type:strength | note | turn |\n|---|---|---|---|---|\n"
                           "| npc:a | npc:b | [material:med] |  | T0003 |\n")
        assert led[0]["attrs"] == {"type:strength": "[material:med]"} and led[0]["turn"] == 3, led

        # --- fact norm: an article is a whole ASCII word, also when glued to punctuation ---
        assert normalize_fact("The  draft A-2149 is an\tomen, a sign") == "draft -2149 is omen, sign"
        assert normalize_fact("Athena and thea, a café") == "athena and thea, café"

        # --- thread mentions its entities, not itself ---
        te = derive_edges("THREADS.md", None, (g / "THREADS.md").read_text())
        dsts = {e["dst"] for e in te}
        assert "npc:elias-renn" in dsts and "tower:003" in dsts
        assert "thread:omen" not in dsts, "no self-mention"

        # --- turn file mentions; times like 06:12 are NOT entities ---
        tf = derive_edges("TURNS/T0042.md", 42,
                          "At 06:12 npc:elias-renn met @protagonist near tower:003.")
        tdst = {e["dst"] for e in tf}
        assert tdst == {"npc:elias-renn", "@protagonist", "tower:003"}, tdst
        assert all(e["src"] == "turn:0042" for e in tf)

        # --- node kinds (incl @place vs @actor split and loc prefix) ---
        assert node_kind("@protagonist") == "actor"
        assert node_kind("@loc") == "place" and node_kind("@room-307") == "place"
        assert node_kind("npc:x") == "actor"
        assert node_kind("tower:003") == "tower"
        assert node_kind("loc:merrow-house") == "place"
        assert node_kind("fact:abc") == "fact"
        assert node_kind("turn:0042") == "turn"

        # --- alias canonicalization + name resolution ---
        (g / "NPCS.md").write_text(
            "## npc:nella-saye [T0000]\n| field | value |\n|---|---|\n"
            "| identity | Nella Saye; age 16; artifactor |\n")
        (g / "CHARACTER.md").write_text("| field | value |\n|---|---|\n| name | Rian Voss |\n")
        (g / "TOWERS.md").write_text(
            "## Catalogue\n| id | name | clear objective |\n|---|---|---|\n"
            "| tower:007 | Hammerfall | Brace three collapsing presses |\n")
        (g / "FACTIONS.md").write_text(
            "| id | organization | leader |\n|---|---|---|\n"
            "| guild:afterlight | Afterlight | npc:vera-kells |\n"
            "| clan:vale | Vale | npc:garrick-vale |\n")
        al = load_aliases(g)
        assert canon_id("@nella-saye", al) == "npc:nella-saye", "@alias merges to npc id"
        assert canon_id("@loc", al) == "@loc", "non-npc @token stays a place"
        assert canon_id("@player", al) == "@protagonist"
        ents = extract_entities("Nella met Rian at 06:12 near tower:003.", al)
        assert "npc:nella-saye" in ents, f"name->id: {ents}"
        assert "@protagonist" in ents, f"PC name->@protagonist: {ents}"
        assert "tower:003" in ents and all(":" not in e or not e[0].isdigit() for e in ents)
        # tower + faction display names resolve to their catalogue id
        assert extract_entities("He climbed Hammerfall for the Afterlight guild.", al) \
            == ["guild:afterlight", "tower:007"], "tower/faction name->id"
        assert al["names"].get("vale") == "clan:vale", "unambiguous 'Vale' resolves to the clan"
        # add an npc 'Dorian Vale' -> 'Vale' now word-overlaps a different id, so it's dropped
        (g / "NPCS.md").write_text(
            (g / "NPCS.md").read_text() +
            "\n## npc:dorian-vale [T0000]\n| field | value |\n|---|---|\n"
            "| identity | Dorian Vale; age 17 |\n")
        al2 = load_aliases(g)
        assert al2["names"].get("vale") is None, "ambiguous 'Vale' dropped vs npc Dorian Vale"
        assert extract_entities("Dorian Vale trained today.", al2) == ["npc:dorian-vale"]

        # --- LINKS.md (recall-upgrades.md): ids checked, phrases become aliases, the linked turn mentions the id ---
        assert link_id(" NPC:Key-Crone ") == "npc:key-crone" and link_id("@player") == "@player"
        assert link_id("ferry") is None and link_id("@tankard") is None and link_id("npc:a b") is None
        assert link_alias("The  Old Crossing") == "old crossing" and link_alias("an") == ""
        (g / "LINKS.md").write_text("| text | id | turn |\n|---|---|---|\n"
                                    "| the old crossing | loc:old-bridge | T0012 |\n| Dorian | npc:x | T0001 |\n")
        al3 = load_aliases(g)
        assert al3["names"]["old crossing"] == "loc:old-bridge" and al3["names"]["dorian"] == "npc:dorian-vale", "a taken alias stays"
        assert extract_entities("We met at the old crossing.", al3) == ["loc:old-bridge"]
        le = derive_edges("LINKS.md", None, (g / "LINKS.md").read_text(), al3)
        assert [(e["src"], e["dst"], e["label"]) for e in le] == [
            ("turn:0001", "npc:x", "Dorian"), ("turn:0012", "loc:old-bridge", "the old crossing")], le

        # --- determinism: derive is pure/sorted ---
        assert derive_edges("KNOWLEDGE.md", None, (g / "KNOWLEDGE.md").read_text()) == ke

    print("graph self-check OK — build_graph firewall + knows/social/mentions edges + id-extract")


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1:  # audit a real campaign dir
        d = Path(sys.argv[1])
        gr = build_graph(d)
        print(f"nodes={len(gr['nodes'])} knows={len(gr['knows'])} "
              f"relationships={len(gr['relationships'])} active={gr['active_branch']}")
        al = load_aliases(d)
        print(f"aliases: npc_ids={len(al['npc_ids'])} names={len(al['names'])}")
        allv: list[dict] = []
        for t in en.list_turn_files(d):
            if t["num"] > 0 and not t["misnamed"]:
                allv += derive_edges(f"TURNS/{t['path'].name}", t["num"],
                                     en.read(t["path"]), al)
        for fn in ("KNOWLEDGE.md", "RELATIONSHIPS.md", "THREADS.md"):
            allv += derive_edges(fn, None, en.read(d / fn), al)
        kinds: dict[str, int] = {}
        types: dict[str, int] = {}
        for e in allv:
            types[e["type"]] = types.get(e["type"], 0) + 1
            kinds[node_kind(e["dst"])] = kinds.get(node_kind(e["dst"]), 0) + 1
        print(f"edges={len(allv)} by-type={types}")
        print(f"edge-dst-kinds={kinds}")
    else:
        demo()
