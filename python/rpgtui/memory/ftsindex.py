"""Derived, rebuildable SQLite + FTS5 full-text index over a campaign's Markdown save.

The .md files stay the sole source of truth. This DB is a disposable projection
living at games/<slug>/.cache/index.db — delete it anytime and rebuild() regenerates
it byte-for-byte from the .md + this module. NEVER written back to the .md.

Ingestion reuses engine_native's deterministic md parser (the same parse the
validator uses), so the index derives from one canonical reading of each file.

CODE-01: search output is a DEV/OOC surface — never relay it into player-facing prose.

Caller: app.py (/search, /recall commands) + this module's own __main__ self-check.

API:
  ensure_index(game_dir)                 -> incremental sync (tiered mtime/size then sha256)
  rebuild(game_dir)                      -> drop + full rebuild
  search(game_dir, query, limit=8)       -> [{turn, path, snippet, score}], BM25-ranked
  stats(game_dir)                        -> {files, docs, fts, db_path, backend}
  look_for(game_dir, id)                 -> looks row (how an entity looks) or None
  faction_of(game_dir, id)               -> member faction (npc) / owning faction (place) or None
  place_for_position(game_dir, text)     -> place id for a STATE position text or None
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import threading
from pathlib import Path
from ..core.store import P, is_save

from ..core import engine_native
from . import graph
from ..art import looks

SCHEMA_VERSION = "8"   # 8: edges.stems (a fact's recall stems, stored at index time: retrieval-precision.md part A); 7: porter stemming + LINKS.md (recall-upgrades.md); 6: looks.text + who-lines (pronouns/identity) for the NPC kit; 5: looks.text (raw source for the art kits), loc: ids for name-only gazetteers

# Top-level projected state files worth indexing alongside each turn.
STATE_FILES = [
    "STATE.md", "KNOWLEDGE.md", "RELATIONSHIPS.md", "THREADS.md",
    "NPCS.md", "JOURNAL.md", "WORLD.md", "DICE.md", "WORLDTREE.md", "LINKS.md",
]
# recall-upgrades.md: stemmed index ("hiding" finds "hide"); the bench patches this to measure the plain one
TOKENIZE = "porter unicode61"


def _fts5_ok() -> bool:
    try:
        c = sqlite3.connect(":memory:")
        c.execute("CREATE VIRTUAL TABLE t USING fts5(x)")
        c.close()
        return True
    except sqlite3.OperationalError:
        return False


FTS5 = _fts5_ok()


def _db_path(game_dir: Path) -> Path:
    # a disposable search cache next to the save (from the store's docs when the campaign has a game.db)
    base = game_dir.save.dir if is_save(game_dir) else P(game_dir)
    return base / ".cache" / "index.db"


def _connect(game_dir: Path) -> sqlite3.Connection:
    p = _db_path(game_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    for retry in (False, True):
        con = sqlite3.connect(p)
        try:
            con.row_factory = sqlite3.Row
            _ensure_schema(con)
            return con
        except sqlite3.DatabaseError:
            con.close()
            if retry:
                raise
            for x in (p, p.with_name(p.name + "-wal"), p.with_name(p.name + "-shm"), p.with_name(p.name + "-journal")):
                x.unlink(missing_ok=True)   # phase6-robustness.md: a corrupt cache is deleted and rebuilt from the save


def _ensure_schema(con: sqlite3.Connection) -> None:
    """Create schema if absent. Lazy migration: version mismatch -> drop + rebuild."""
    row = con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='meta'"
    ).fetchone()
    if row is not None:
        ver = con.execute("SELECT v FROM meta WHERE k='schema_version'").fetchone()
        if ver is not None and ver[0] == SCHEMA_VERSION:
            return
    _drop(con)
    con.executescript(
        """
        CREATE TABLE meta (k TEXT PRIMARY KEY, v TEXT);
        CREATE TABLE files (
            path   TEXT PRIMARY KEY,   -- repo-relative, forward slashes
            mtime  REAL NOT NULL,
            size   INTEGER NOT NULL,
            sha256 TEXT NOT NULL
        );
        -- one row per indexed document (a turn, or a projected state file)
        CREATE TABLE docs (
            id   INTEGER PRIMARY KEY,
            path TEXT NOT NULL,         -- source .md, cite as [path]
            turn INTEGER,               -- turn number, or NULL for state files
            body TEXT NOT NULL
        );
        CREATE INDEX docs_path ON docs(path);
        -- derived graph (Phase 2/3): nodes keyed by entity id, edges tagged by source file
        -- so an incremental re-index drops+re-derives a file's edges in one DELETE+INSERT.
        CREATE TABLE nodes (
            id    TEXT PRIMARY KEY,
            kind  TEXT NOT NULL,          -- actor|tower|thread|faction|...|turn|fact|other
            label TEXT
        );
        CREATE TABLE edges (
            id    INTEGER PRIMARY KEY,
            src   TEXT NOT NULL,
            dst   TEXT NOT NULL,
            type  TEXT NOT NULL,          -- knows|social|mentions
            turn  INTEGER,
            cls   TEXT,                   -- knowledge class on 'knows'
            attrs TEXT,                   -- JSON weights on 'social'
            label TEXT,                   -- fact display text on 'knows'
            file  TEXT NOT NULL,          -- provenance: source .md
            stems TEXT                    -- 'knows' only: sorted _stems(label), space-joined (recall's word match)
        );
        CREATE INDEX edges_src  ON edges(src);
        CREATE INDEX edges_dst  ON edges(dst);
        CREATE INDEX edges_type ON edges(type);
        CREATE INDEX edges_file ON edges(file);
        -- how things look (schema v3): one row per place/faction/npc/world/hero, for the apps'
        -- art. words = tokenized look: field (src='look') or prose fallback (src='prose').
        CREATE TABLE looks (
            id         TEXT PRIMARY KEY,
            kind       TEXT,              -- npc|place|faction|world|hero
            place_kind TEXT,              -- tavern|gate|... (places only)
            words      TEXT,              -- space-separated tokens
            faction    TEXT,              -- member faction (npc) / owning faction (place)
            parent     TEXT,              -- containing place (place) / seat (faction)
            label      TEXT,
            src        TEXT,              -- look|prose
            file       TEXT,              -- provenance: source .md
            text       TEXT               -- RAW source of `words` (clean()ed fragments, LF-joined)
        );
        CREATE INDEX looks_file ON looks(file);
        """
    )
    if FTS5:
        # external-content FTS5 over docs.body, ranked by BM25.
        con.executescript(
            """
            CREATE VIRTUAL TABLE docs_fts USING fts5(
                body, content='docs', content_rowid='id', tokenize='%s'
            );
            """ % TOKENIZE
        )
    con.execute("INSERT INTO meta(k, v) VALUES ('schema_version', ?)", (SCHEMA_VERSION,))
    con.commit()


def _drop(con: sqlite3.Connection) -> None:
    for t in ("docs_fts", "docs", "files", "edges", "nodes", "looks", "meta"):
        con.execute(f"DROP TABLE IF EXISTS {t}")


# --- turning .md files into indexable documents (reuse engine_native parser) ---

def _rel(game_dir: Path, p: Path) -> str:
    return str(p.relative_to(game_dir)).replace("\\", "/")


SECRET_MARKS = ("gm-secret", "not revealed in play")   # a turn's secret / rejected-secret lines never reach /search or /recall


def _turn_body(text: str) -> str:
    """Narration + envelope flattened to searchable text. Lines carrying GM-secret text are dropped at index time
    (player-facing search must never show them). Twin: ftsindex.rs reindex_file."""
    return "\n".join(ln for ln in (text or "").split("\n") if not any(m in ln.lower() for m in SECRET_MARKS))


def _sources(game_dir: Path) -> list[tuple[Path, int | None, str]]:
    """(path, turn|None, rel) for every doc to index: each turn file + each state file (rel computed once: pathlib's
    relative_to was most of a no-change sync at 2,000 turns)."""
    out: list[tuple[Path, int | None, str]] = []
    for t in engine_native.list_turn_files(game_dir):
        if t["num"] > 0 and not t["misnamed"]:
            out.append((t["path"], t["num"], _rel(game_dir, t["path"])))
    for name in STATE_FILES:
        p = game_dir / name
        if p.is_file():
            out.append((p, None, _rel(game_dir, p)))
    # deterministic order: by path string
    out.sort(key=lambda x: x[2])
    return out


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _reindex_file(con: sqlite3.Connection, game_dir: Path, path: Path, turn: int | None,
                  aliases: dict | None = None) -> None:
    rel = _rel(game_dir, path)
    _delete_file(con, rel)
    try:  # the bytes as they are on disk: no newline translation, so a CRLF file stores CRLF
        text = path.read_bytes().decode("utf-8")   # (ftsindex.rs read_to_string does the same)
    except (OSError, UnicodeDecodeError):
        return
    body = _turn_body(text)
    cur = con.execute(
        "INSERT INTO docs(path, turn, body) VALUES (?, ?, ?)", (rel, turn, body)
    )
    if FTS5:
        con.execute(
            "INSERT INTO docs_fts(rowid, body) VALUES (?, ?)", (cur.lastrowid, body)
        )
    for e in graph.derive_edges(rel, turn, text, aliases):
        con.execute(
            "INSERT INTO edges(src, dst, type, turn, cls, attrs, label, file, stems) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (e["src"], e["dst"], e["type"], e["turn"], e["cls"],
             graph.attrs_json(e["attrs"]),
             e["label"], rel, " ".join(sorted(_stems(e["label"] or ""))) if e["type"] == "knows" else None),
        )


def _delete_file(con: sqlite3.Connection, rel: str) -> None:
    if FTS5:
        # external-content FTS5: the 'delete' command must replay the ORIGINAL body
        # (stored in docs.body) to reverse its postings — '' would leave them stale.
        for r in con.execute("SELECT id, body FROM docs WHERE path = ?", (rel,)):
            con.execute("INSERT INTO docs_fts(docs_fts, rowid, body) VALUES ('delete', ?, ?)",
                        (r["id"], r["body"]))
    con.execute("DELETE FROM docs WHERE path = ?", (rel,))
    con.execute("DELETE FROM edges WHERE file = ?", (rel,))


def _rebuild_nodes(con: sqlite3.Connection) -> None:
    """Derive the nodes table from edge endpoints (O(edges), once per sync). Fact labels
    come from their knows edge; entity nodes label to their own id. Deterministic order.
    ponytail: full rebuild per sync, make incremental only if sync time becomes a problem."""
    con.execute("DELETE FROM nodes")
    labels: dict[str, str] = {}
    for r in con.execute(
        "SELECT dst, label FROM edges WHERE type='knows' AND label IS NOT NULL ORDER BY id"
    ):
        labels.setdefault(r["dst"], r["label"])
    ids = {r[0] for r in con.execute("SELECT src FROM edges UNION SELECT dst FROM edges")}
    for nid in sorted(ids):
        con.execute(
            "INSERT INTO nodes(id, kind, label) VALUES (?,?,?)",
            (nid, graph.node_kind(nid), labels.get(nid, nid)),
        )


def _sync_looks(con: sqlite3.Connection, game_dir: Path) -> bool:
    """Keep `looks` in step with its source files (CAMPAIGN, CHARACTER, GAZETTEER, FACTIONS,
    NPC card files). Rows are tagged by `file` and replaced per file (DELETE WHERE file=? then
    re-derive), but a row also depends on the OTHER files (a place's owner comes from FACTIONS
    seats, an npc's faction from FACTIONS names), so one changed source re-derives them all.
    Skipped entirely when the fingerprint of sources + data tables is unchanged."""
    fp = looks.fingerprint(game_dir)
    prev = con.execute("SELECT v FROM meta WHERE k='looks_fp'").fetchone()
    if prev is not None and prev[0] == fp:
        return False
    rows = looks.derive_all(game_dir)
    stale = {r[0] for r in con.execute("SELECT DISTINCT file FROM looks")}
    for rel in sorted(stale | {r["file"] for r in rows}):
        con.execute("DELETE FROM looks WHERE file = ?", (rel,))
    for r in rows:
        con.execute("INSERT INTO looks(id, kind, place_kind, words, faction, parent, label, src, file, text) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?)", tuple(r[c] for c in looks.COLS))
    con.execute("INSERT INTO meta(k, v) VALUES ('looks_fp', ?) "
                "ON CONFLICT(k) DO UPDATE SET v=excluded.v", (fp,))
    return True


# --- public API ---

RACY_S = 2.0              # a file modified this close to (or after) the last sync is hashed even when mtime+size match
_SYNCED: dict[str, float] = {}   # index.db -> wall time this process's last completed sync started


_SYNC_LOCK = threading.Lock()   # one sync at a time per process (turn thread + idle wave raced: FTS corruption)


def ensure_index(game_dir: str | Path) -> dict:
    """Serialised _ensure_index: two threads re-indexing the same changed file both replayed the FTS 'delete' for the
    old row, and an external-content FTS5 'delete' of a row already gone corrupts the index (stale rowids, then
    snippet() rows with no doc). Twin: rust ftsindex::ensure_index (SYNC_LOCK)."""
    with _SYNC_LOCK:
        return _ensure_index(game_dir)


def _ensure_index(game_dir: str | Path) -> dict:
    """Incremental sync. Tiered: mtime+size fast filter, then sha256 content hash
    (mtime alone is not sufficient — same-size/mtime edits must still re-index).
    Unchanged files write nothing (no commit: the index generation stays, so the session caches do too); changed files
    do one DELETE+INSERT. Returns counts."""
    import time
    game_dir = P(game_dir)
    con = _connect(game_dir)
    key = str(_db_path(game_dir))
    started, last = time.time(), _SYNCED.get(key)
    try:
        aliases = graph.load_aliases(game_dir)  # once per sync; derives mention canon
        manifest = {r["path"]: r for r in con.execute("SELECT * FROM files")}
        seen: set[str] = set()
        added = changed = unchanged = removed = 0
        for path, turn, rel in _sources(game_dir):
            seen.add(rel)
            try:
                st = path.stat()
            except OSError:
                continue
            prev = manifest.get(rel)
            # Tiered, but correctness-first: a same-mtime+size edit must still be caught
            # (mtime alone is NOT sufficient — a refuted claim), so the sha256 is the
            # authority. fts-traversal-2026-12.md: the hash is skipped only for a file whose mtime+size match the
            # manifest AND whose mtime is older than this process's previous sync by RACY_S (git's racy-clean rule:
            # every write since that sync, or in the same clock tick as it, is hashed). Hashing every file was 1.27 s
            # per turn at 2,000 turns. The first sync of a process hashes everything.
            if (prev and last is not None and prev["mtime"] == st.st_mtime and prev["size"] == st.st_size
                    and st.st_mtime < last - RACY_S):
                unchanged += 1
                continue
            digest = _sha256(path.read_bytes())
            if prev and prev["sha256"] == digest:
                if prev["mtime"] != st.st_mtime or prev["size"] != st.st_size:
                    # content identical but metadata drifted: refresh manifest, no reindex
                    con.execute(
                        "UPDATE files SET mtime=?, size=? WHERE path=?",
                        (st.st_mtime, st.st_size, rel),
                    )
                unchanged += 1
                continue
            _reindex_file(con, game_dir, path, turn, aliases)
            con.execute(
                "INSERT INTO files(path, mtime, size, sha256) VALUES (?,?,?,?) "
                "ON CONFLICT(path) DO UPDATE SET mtime=excluded.mtime, "
                "size=excluded.size, sha256=excluded.sha256",
                (rel, st.st_mtime, st.st_size, digest),
            )
            if prev:
                changed += 1
            else:
                added += 1
        # drop files that vanished from disk
        for rel in list(manifest):
            if rel not in seen:
                _delete_file(con, rel)
                con.execute("DELETE FROM files WHERE path = ?", (rel,))
                removed += 1
        dirty = bool(added or changed or removed)
        if dirty:   # nodes derive from the edges alone
            _rebuild_nodes(con)
        _sync_looks(con, game_dir)
        # fts-traversal-2026-12.md k + d + y: composite edge indexes, docs(turn), and planner statistics. Never the
        # indexes without ANALYZE (a measured regression: the planner drove the self-join from the wrong side).
        if con.execute("SELECT 1 FROM sqlite_master WHERE name='edges_tsd'").fetchone() is None:
            con.execute("CREATE INDEX edges_tsd ON edges(type, src, dst)")
            con.execute("CREATE INDEX edges_tds ON edges(type, dst, src)")
            con.execute("CREATE INDEX IF NOT EXISTS docs_turn ON docs(turn)")
            dirty = True
        if dirty:
            con.execute("ANALYZE")
        con.commit()
        _SYNCED[key] = started
        return {"added": added, "changed": changed, "unchanged": unchanged,
                "removed": removed, "backend": "fts5" if FTS5 else "like"}
    finally:
        con.close()


def rebuild(game_dir: str | Path) -> dict:
    """Drop everything and do a full rebuild from the .md + config."""
    game_dir = P(game_dir)
    p = _db_path(game_dir)
    if p.exists():
        p.unlink()
    return ensure_index(game_dir)


def _escape_like(q: str) -> str:
    return q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _ranked(con: sqlite3.Connection, m: str, limit: int) -> list[dict]:
    """The top `limit` docs by BM25, then snippet() for those alone (retrieval-precision.md part A: snippet() over every
    matching doc before the LIMIT was ~half the retrieval time at 500 turns). Twin: ftsindex::ranked."""
    top = con.execute("SELECT rowid, bm25(docs_fts) AS score FROM docs_fts WHERE docs_fts MATCH ? ORDER BY score LIMIT ?",
                      (m, limit)).fetchall()
    out = []
    for rid, score in top:
        r = con.execute("SELECT d.turn, d.path, snippet(docs_fts, 0, '[', ']', ' … ', 12) FROM docs_fts "
                        "JOIN docs d ON d.id = docs_fts.rowid WHERE docs_fts MATCH ? AND docs_fts.rowid = ?",
                        (m, rid)).fetchone()
        if r is None:   # an FTS rowid with no doc: the index is damaged (an older racing sync) -> heal it, ask again
            raise _Stale()
        out.append({"turn": r[0], "path": r[1], "snippet": r[2], "score": score})
    return out


class _Stale(Exception):
    pass


def _ranked_healed(con: sqlite3.Connection, m: str, limit: int) -> list[dict]:
    """_ranked; on a stale FTS row, rebuild docs_fts from the docs table once (FTS5 'rebuild') and ask again."""
    try:
        return _ranked(con, m, limit)
    except _Stale:
        with _SYNC_LOCK:
            con.execute("INSERT INTO docs_fts(docs_fts) VALUES('rebuild')")
            con.commit()
        return _ranked(con, m, limit)


def search(game_dir: str | Path, query: str, limit: int = 8) -> list[dict]:
    """Ranked hits. FTS5: BM25 + snippet(). Fallback: LIKE substring, no ranking."""
    game_dir = P(game_dir)
    q = (query or "").strip()
    if not q:
        return []
    con = _connect(game_dir)
    try:
        if FTS5:
            try:
                rows = _ranked_healed(con, q, limit)
            except sqlite3.OperationalError:
                # malformed MATCH (e.g. stray quotes) -> treat as a quoted phrase
                rows = _ranked_healed(con, '"' + q.replace('"', '') + '"', limit)
        else:
            like = f"%{_escape_like(q)}%"
            rows = con.execute(
                "SELECT turn, path, substr(body, 1, 160) AS snippet, 0.0 AS score "
                "FROM docs WHERE body LIKE ? ESCAPE '\\' ORDER BY turn LIMIT ?",
                (like, limit),
            ).fetchall()
        return [
            {"turn": r["turn"], "path": r["path"],
             "snippet": " ".join((r["snippet"] or "").split()), "score": r["score"]}
            for r in rows
        ]
    finally:
        con.close()


def stats(game_dir: str | Path) -> dict:
    game_dir = P(game_dir)
    con = _connect(game_dir)
    try:
        files = con.execute("SELECT COUNT(*) FROM files").fetchone()[0]
        docs = con.execute("SELECT COUNT(*) FROM docs").fetchone()[0]
        fts = con.execute("SELECT COUNT(*) FROM docs_fts").fetchone()[0] if FTS5 else 0
        nodes = con.execute("SELECT COUNT(*) FROM nodes").fetchone()[0]
        edges = con.execute("SELECT COUNT(*) FROM edges").fetchone()[0]
        return {"files": files, "docs": docs, "fts": fts, "nodes": nodes, "edges": edges,
                "db_path": str(_db_path(game_dir)), "backend": "fts5" if FTS5 else "like"}
    finally:
        con.close()


# --- looks queries (schema v3): how an entity looks, for the apps' art ---------

LOOK_COLS = "id, kind, place_kind, words, faction, parent, label, src, file, text"


def look_for(game_dir: str | Path, node: str) -> dict | None:
    """The looks row for an id ({id, kind, place_kind, words, faction, parent, label, src,
    file}) or None. '@player'/'hero' mean the protagonist; '@slug' also tries 'npc:slug'."""
    node = (node or "").strip()
    cands = [node]
    if node in ("@player", "hero"):
        cands.append("@protagonist")
    elif node.startswith("@"):
        cands.append("npc:" + node[1:])
    con = _connect(P(game_dir))
    try:
        for c in cands:
            r = con.execute(f"SELECT {LOOK_COLS} FROM looks WHERE id = ?", (c,)).fetchone()
            if r is not None:
                return dict(r)
        return None
    finally:
        con.close()


def faction_of(game_dir: str | Path, node: str) -> str | None:
    """Member faction of an npc / owning faction of a place, or None."""
    r = look_for(game_dir, node)
    return r["faction"] if r else None


def place_for_position(game_dir: str | Path, position_text: str) -> str | None:
    """Resolve a STATE `position` text to the best known place id, or None
    (rules: looks.resolve_place)."""
    con = _connect(P(game_dir))
    try:
        places = [(r["id"], r["label"] or "") for r in con.execute(
            "SELECT id, label FROM looks WHERE kind='place' ORDER BY id")]
    finally:
        con.close()
    return looks.resolve_place(places, position_text)


def looks_summary(game_dir: str | Path) -> dict:
    """Counts for the looks table: rows per kind, look vs prose, inferred kinds, seats, members."""
    con = _connect(P(game_dir))
    try:
        def one(q: str) -> int:
            return con.execute(q).fetchone()[0]
        return {
            "rows": one("SELECT COUNT(*) FROM looks"),
            "by_kind": {r[0]: r[1] for r in con.execute(
                "SELECT kind, COUNT(*) FROM looks GROUP BY kind ORDER BY kind")},
            "by_src": {r[0]: r[1] for r in con.execute(
                "SELECT src, COUNT(*) FROM looks GROUP BY src ORDER BY src")},
            "places_with_kind": one("SELECT COUNT(*) FROM looks WHERE kind='place' AND place_kind IS NOT NULL"),
            "places_with_parent": one("SELECT COUNT(*) FROM looks WHERE kind='place' AND parent IS NOT NULL"),
            "places_with_owner": one("SELECT COUNT(*) FROM looks WHERE kind='place' AND faction IS NOT NULL"),
            "factions_with_seat": one("SELECT COUNT(*) FROM looks WHERE kind='faction' AND parent IS NOT NULL"),
            "npcs_with_faction": one("SELECT COUNT(*) FROM looks WHERE kind='npc' AND faction IS NOT NULL"),
            "empty_words": one("SELECT COUNT(*) FROM looks WHERE words = ''"),
        }
    finally:
        con.close()


def format_looks_summary(s: dict) -> str:
    kinds = " ".join(f"{k}={v}" for k, v in s["by_kind"].items())
    srcs = " ".join(f"{k}={v}" for k, v in s["by_src"].items())
    return (f"looks: {s['rows']} rows  [{kinds}]  src[{srcs}]\n"
            f"  places: kind {s['places_with_kind']}, parent {s['places_with_parent']}, "
            f"owner {s['places_with_owner']}\n"
            f"  factions with seat: {s['factions_with_seat']}\n"
            f"  npcs with faction: {s['npcs_with_faction']}\n"
            f"  rows with no words: {s['empty_words']}")


def dump_looks(game_dir: str | Path) -> str:
    """Every looks row as a tab-separated line, id-sorted (NULL -> \\N). Same text as the Rust
    dump_looks: dump_table's lines without the table name (cells escaped: looks.text holds LF)."""
    return "".join(ln[len("looks\t"):] + "\n" for ln in dump_table(game_dir, "looks").split("\n") if ln)


# Every table, every column that is a function of the save (files.mtime is the one that is not).
# Row ids are included: a fresh rebuild must also insert in the same order.
DUMP_TABLES = (
    ("meta", "SELECT k, v FROM meta ORDER BY k"),
    ("files", "SELECT path, size, sha256 FROM files ORDER BY path"),
    ("docs", "SELECT id, path, turn, body FROM docs ORDER BY id"),
    ("edges", "SELECT id, src, dst, type, turn, cls, attrs, label, file, stems FROM edges ORDER BY id"),
    ("nodes", "SELECT id, kind, label FROM nodes ORDER BY id"),
    ("looks", f"SELECT {LOOK_COLS} FROM looks ORDER BY id"),
)


def _dump_cell(v) -> str:
    if v is None:
        return "\\N"
    return (str(v).replace("\\", "\\\\").replace("\t", "\\t")
            .replace("\n", "\\n").replace("\r", "\\r"))


def dump_table(game_dir: str | Path, table: str) -> str:
    """One table as `table<TAB>cell<TAB>cell` lines (NULL -> \\N; backslash, TAB, LF, CR
    escaped). Same text as the Rust dump_table: THE cross-language byte-identity check."""
    con = _connect(P(game_dir))
    try:
        return "".join(table + "\t" + "\t".join(_dump_cell(v) for v in r) + "\n"
                       for r in con.execute(dict(DUMP_TABLES)[table]))
    finally:
        con.close()


def dump_all(game_dir: str | Path) -> str:
    return "".join(dump_table(game_dir, t) for t, _ in DUMP_TABLES)


def dump_hashes(game_dir: str | Path) -> str:
    """`table<TAB>rows<TAB>sha256` per table, then an `all` line over the whole dump."""
    out, whole = [], hashlib.sha256()
    for t, _ in DUMP_TABLES:
        d = dump_table(game_dir, t).encode("utf-8")
        whole.update(d)
        out.append(f"{t}\t{d.count(b'\n')}\t{hashlib.sha256(d).hexdigest()}\n")
    return "".join(out) + f"all\t-\t{whole.hexdigest()}\n"


def parity_fixture() -> tuple[str, dict[str, bytes]]:
    """(golden sha256, {repo-relative path: file bytes}) from data/parity_fixture.txt, the one
    small save both this self-check and the Rust golden_parity test index and hash."""
    text = (looks.DATA / "parity_fixture.txt").read_bytes().decode("utf-8")
    golden, files = "", {}
    name, crlf, buf = None, False, []

    def flush() -> None:
        if name is not None:
            body = "\n".join(buf) + "\n"
            files[name] = (body.replace("\n", "\r\n") if crlf else body).encode("utf-8")

    for line in text.rstrip("\n").split("\n"):
        if line.startswith("=== "):
            flush()
            parts = line[4:].split(" ")
            name, crlf, buf = parts[0], "crlf" in parts[1:], []
        elif name is not None:
            buf.append(line)
        elif line.startswith("golden "):
            golden = line[7:].strip()
    flush()
    return golden, files


# --- graph queries (Phase 2/3): neighbors + fused recall ---------------------

DEFAULT_ALLOWED = ("player-visible", "character-known")
# entity kinds that can be graph seeds / walked (facts and turns are doc-nodes, not actors)
_ENTITY_KINDS = {"actor", "tower", "thread", "faction", "place", "clan", "org",
                 "item", "rune", "party", "team", "guild", "event", "god",
                 "title", "region", "location"}


def _class_ok(cls: str | None, allowed, actor: str | None, holder: str) -> bool:
    """recall.mjs classFilter, default-deny: unknown/blank -> gm-secret -> dropped."""
    c = (cls or "").lower()
    if c not in graph.KNOWN_CLASS:
        c = "gm-secret"
    if c == "gm-secret":
        return False
    if c == "actor-known":
        return actor is not None and holder == actor
    return c in allowed


def neighbors(game_dir: str | Path, node: str, limit: int = 40) -> dict:
    """Direct graph neighborhood of one node: social edges (both directions), facts it
    knows, and co-mention links (entities sharing a doc with it). READ-ONLY."""
    game_dir = P(game_dir)
    con = _connect(game_dir)
    try:
        social_out = [dict(r) for r in con.execute(
            "SELECT dst, attrs, turn FROM edges WHERE src=? AND type='social' "
            "ORDER BY dst, id LIMIT ?", (node, limit))]
        social_in = [dict(r) for r in con.execute(
            "SELECT src, attrs, turn FROM edges WHERE dst=? AND type='social' "
            "ORDER BY src, id LIMIT ?", (node, limit))]
        knows = [dict(r) for r in con.execute(
            "SELECT dst, label, cls, turn FROM edges WHERE src=? AND type='knows' "
            "ORDER BY turn, dst, id LIMIT ?", (node, limit))]
        comention = [r[0] for r in con.execute(
            "SELECT DISTINCT e2.dst FROM edges e1 JOIN edges e2 ON e1.src=e2.src "
            "WHERE e1.dst=? AND e1.type='mentions' AND e2.type='mentions' AND e2.dst<>? "
            "ORDER BY e2.dst LIMIT ?", (node, node, limit))]
        kind = con.execute("SELECT kind FROM nodes WHERE id=?", (node,)).fetchone()
        return {"node": node, "kind": kind[0] if kind else graph.node_kind(node),
                "social_out": social_out, "social_in": social_in,
                "knows": knows, "comention": comention}
    finally:
        con.close()


def _is_hub(n: str) -> bool:
    """Ubiquitous nodes that co-occur with nearly everything (the PC, any place). Walking
    co-mention THROUGH them explodes scope, so expansion gates them out as pivots."""
    return n == "@protagonist" or graph.node_kind(n) == "place"


EXPAND_MAX = 8    # recall-upgrades.md: expansion terms / ids taken (Director `recall` or code)
OR_MAX = 24       # FTS terms in one OR query (query words first, then expansion surface forms)


def _stems(text: str) -> set[str]:
    # ponytail: a 5-letter prefix stands in for porter ("hiding" ~ "hidden"); a real stemmer if matches pick badly
    return {w[:5] for w in looks.tokenize(text)}


class _Fact:
    """One 'knows' row: its stems as stored at index time (= _stems(label)) and its class normalised once
    (fts-traversal-2026-12.md x)."""
    __slots__ = ("src", "dst", "label", "cls", "turn", "fs", "cn")

    def __init__(self, src, dst, label, cls, turn, stems):
        self.src, self.dst, self.label, self.cls, self.turn = src, dst, label, cls, turn
        self.fs = frozenset((stems or "").split())
        c = (cls or "").lower()
        self.cn = c if c in graph.KNOWN_CLASS else "gm-secret"

    def ok(self, allowed, actor) -> bool:
        """_class_ok on the normalised class."""
        if self.cn == "gm-secret":
            return False
        if self.cn == "actor-known":
            return actor is not None and self.src == actor
        return self.cn in allowed

    def row(self) -> dict:
        return {"holder": self.src, "fact": self.label, "class": self.cls, "turn": self.turn}


class _Graph:
    """The index's edges in memory (fts-traversal-2026-12.md a + b): adjacency lists in edge-id order, every 'knows' row
    once, and a stem -> fact inverted index. Loaded once per index generation (_session). Twin: ftsindex::Graph.
    ponytail: a full reload per changed index (~0.1 s at 2,000 turns); apply the commit's file delta if that shows."""

    def __init__(self, con: sqlite3.Connection):
        self.so, self.si, self.rel = {}, {}, {}       # social: out / in neighbours, (src, dst, attrs, turn) rows by src
        self.ms, self.md = {}, {}                     # mentions: dst by src, src by dst
        self.kn, self.kd = {}, {}                     # knows: facts by holder, facts by fact node
        self.turns: dict[str, set[int]] = {}          # entity -> turns whose turn: doc mentions it
        self.rows: list[_Fact] = []                   # every 'knows' row, id order
        self.inv: dict[str, list[int]] = {}           # stem -> indexes into rows
        self._co: dict[str, list[str]] = {}
        for src, dst, typ, turn, cls, attrs, label, stems in con.execute(
                "SELECT src, dst, type, turn, cls, attrs, label, stems FROM edges ORDER BY id"):
            if typ == "social":
                self.so.setdefault(src, []).append(dst)
                self.si.setdefault(dst, []).append(src)
                self.rel.setdefault(src, []).append((src, dst, attrs, turn))
            elif typ == "mentions":
                self.ms.setdefault(src, []).append(dst)
                self.md.setdefault(dst, []).append(src)
                if turn is not None and src.startswith("turn:"):
                    self.turns.setdefault(dst, set()).add(turn)
            elif typ == "knows":
                k = _Fact(src, dst, label, cls, turn, stems)
                self.kn.setdefault(src, []).append(k)
                self.kd.setdefault(dst, []).append(k)
                for s in k.fs:
                    self.inv.setdefault(s, []).append(len(self.rows))
                self.rows.append(k)
        self.denied: list[str] | None = None          # denied_facts(DEFAULT_ALLOWED), then its tokens (scenes)
        self.denied_toks: list[str] | None = None

    def social(self, e: str) -> list[str]:
        return self.so.get(e, []) + self.si.get(e, [])

    def comen(self, e: str) -> list[str]:
        """Entities sharing a doc with e (not hubs; e itself included, callers drop it)."""
        if e not in self._co:
            out = {n for s in self.md.get(e, ()) for n in self.ms[s]}
            self._co[e] = sorted(n for n in out if graph.node_kind(n) in _ENTITY_KINDS and not _is_hub(n))
        return self._co[e]

    def mentioning(self, e: str) -> list[_Fact]:
        return [k for s in self.md.get(e, ()) for k in self.kd.get(s, ())]

    def with_stems(self, stems: set[str]) -> list[_Fact]:
        """The facts holding any of these stems, id order (b: the word lanes never scan every fact)."""
        return [self.rows[i] for i in sorted({i for s in stems for i in self.inv.get(s, ())})]


_SESS: dict[str, dict] = {}   # per index.db: {"gen": ..., "graph": _Graph}; a new generation drops the rest


def _gen(p: Path):
    """The index file's generation: mtime_ns, size and SQLite's file change counter (header bytes 24-27, bumped by every
    committed write in rollback-journal mode, whichever process or connection made it). None: no file."""
    try:
        st = p.stat()
        with open(p, "rb") as f:
            return st.st_mtime_ns, st.st_size, f.read(28)[24:28]
    except OSError:
        return None


def _graph(game_dir: Path) -> _Graph:
    p = _db_path(game_dir)
    gen = _gen(p)
    s = _SESS.get(str(p))
    if s is None or s["gen"] != gen or gen is None:
        con = _connect(game_dir)
        try:
            s = _SESS[str(p)] = {"gen": gen, "graph": _Graph(con)}
        finally:
            con.close()
    return s["graph"]


def or_query(text: str) -> str:
    """recall's FTS query: the content words (looks.tokenize: folded, len >= 3, stopwords out), deduped, each quoted,
    OR-joined, capped at OR_MAX. bm25 ranks by how many / how rare. '' when no word is left. Twin: ftsindex::or_query."""
    seen: list[str] = []
    for t in looks.tokenize(text):
        if t not in seen:
            seen.append(t)
    return " OR ".join(f'"{t}"' for t in seen[:OR_MAX])


def expand_terms(game_dir: str | Path, present: list[str]) -> list[str]:
    """App mode's code-side query expansion (no model call): the present cast's ids (names resolved by the aliases),
    capped at EXPAND_MAX. recall itself adds every seed's surface forms (names + LINKS.md aliases). The place's
    ancestors were tried and dropped: -15 points on the recall test (recall-upgrades.md). Twin: ftsindex::expand_terms."""
    al = graph.load_aliases(P(game_dir))
    return [e for e in graph.extract_entities(" ; ".join(present or []), al) if e != "@protagonist"][:EXPAND_MAX]


# best-first traversal (retrieval-precision.md part B). Integer scores; a node's score = 4 x stems it shares with the
# terms + its route's weight + half its parent's score. Seeds: named / present, the top text hits' entities, the hero.
BF_W = {"named": 8, "hit": 4, "hero": 0, "held": 3, "social": 2, "mention": 1, "comention": 1}
BF_BUDGET = 48   # nodes popped (entities and facts)
BF_DEPTH = 2     # entity hops from a seed
BF_HITS = 3      # top fused turns whose entities become seeds


def _best_first(G: _Graph, aliases: dict, seeds: set[str], hit_seeds: set[str], terms: set[str], allowed,
                actor) -> list[dict]:
    """Facts in pop order of a best-first walk from the seeds: pop the best node; an entity pushes its own facts
    ('held'), the facts that mention it ('mention'; not through a hub), its social neighbours and (not a hub) its
    co-mentioned entities, up to BF_DEPTH hops. Ties: score, then newer turn, then key, then shallower. A fact failing the class filter
    is never pushed, whichever route reached it; nor is one sharing no stem with the terms, unless a named / present
    seed holds it (scores inherit, so without this a named seed's neighbours' unrelated facts flooded in). An entity
    pushes only its best BF_BUDGET unseen facts (fts-traversal-2026-12.md x: at most BF_BUDGET pops in all, so the rest
    could never pop; exact). Twin: ftsindex::best_first."""
    import heapq
    import itertools
    forms: dict[str, set[str]] = {}
    for a, i in aliases["names"].items():
        forms.setdefault(i, set()).update(_stems(a))
    ename = lambda e: _stems(e) | forms.get(e, set())   # noqa: E731
    heap: list = []
    tick = itertools.count()

    def push(score: int, turn: int, key: str, depth: int, item) -> None:   # the order: score, newer, key, shallower
        heapq.heappush(heap, (-score, -turn, key, depth, next(tick), item))   # (equal up to depth = the same node)

    for e in sorted(seeds | hit_seeds | {"@protagonist"}):
        base = BF_W["hero"] if e == "@protagonist" else BF_W["named"] if e in seeds else BF_W["hit"]
        push(4 * len(terms & ename(e)) + base, 0, "e:" + e, 0, ("e", e, 0))
    seen: set[str] = set()
    out: list[dict] = []
    pops = 0
    while heap and pops < BF_BUDGET:
        nsc, _, key, _, _, item = heapq.heappop(heap)
        if key in seen:
            continue
        seen.add(key)
        pops += 1
        if item[0] == "f":
            out.append(item[1])
            continue
        _, e, depth = item
        sc = -nsc
        facts = [(BF_W["held"], True, k) for k in G.kn.get(e, ())]
        if not _is_hub(e):
            facts += [(BF_W["mention"], False, k) for k in G.mentioning(e)]
        cand = []
        for w, held, k in facts:
            if not k.ok(allowed, actor):
                continue
            m = len(terms & k.fs)
            key = f"f:{k.src} {k.dst}"
            if (m or (held and e in seeds)) and key not in seen:
                cand.append((4 * m + w + sc // 2, k.turn or 0, key, k))
        cand.sort(key=lambda c: (-c[0], -c[1], c[2]))   # stable = the heap's order (push order breaks the last tie)
        kept: set[str] = set()
        for score, turn, key, k in cand:
            if key not in kept and len(kept) < BF_BUDGET:   # first per key = the push that would pop
                kept.add(key)
                push(score, turn, key, 0, ("f", k.row()))
        if depth >= BF_DEPTH:
            continue
        nb = [(BF_W["social"], n) for n in G.social(e)]
        if not _is_hub(e):
            nb += [(BF_W["comention"], n) for n in G.comen(e)]
        for w, n in nb:
            if n != e and "e:" + n not in seen:
                push(4 * len(terms & ename(n)) + w + sc // 2, 0, "e:" + n, depth + 1, ("e", n, depth + 1))
    return out


def recall(game_dir: str | Path, query: str, limit: int = 8, hops: int = 1,
           allowed=DEFAULT_ALLOWED, actor: str | None = None,
           known_limit: int = 30, max_reached: int = 60, expand=(),
           terms: set[str] | None = None, floor: bool = False, seeds_only: bool = False, common: int = 0,
           rare: bool = False, hero: bool = False, best_first: bool = False) -> dict:
    """Fused retrieval: FTS keyword seed -> graph expand -> turns, word hits first, plus the
    class-filtered who-knows subgraph for the in-scope cast. gm-secret never survives the
    filter (default-deny). READ-ONLY, never routed to the model (CODE-01).
    expand (recall-upgrades.md): up to EXPAND_MAX extra terms / entity ids (the Director's `recall`, or
    expand_terms): ids join the seeds, words join the FTS query; every seed's known surface forms (names, LINKS.md
    aliases) join the FTS query too, so "Old Bridge" also finds the turns that only said "the crossing".
    MEMORY's fact rules (retrieval-precision.md; off by default, so /recall is unchanged). terms = the stems of the move
    + the Director's recall words. floor: graph-route facts sharing a term go first, and one whose holder is no seed
    (neither present nor named) that shares none is dropped. seeds_only: graph-route facts come from the seeds' rows, not
    every reached holder. Weights (common > 0): a stem in more than 1/common of all facts weighs 1, any other 2; rare
    applies them to the word match. hero: rc["hero"] = the hero's facts sharing a term of weight 2, most weight then
    newest (MEMORY reserves slots for them: the hero is never a seed).
    The graph walks run on the in-memory graph (_graph, fts-traversal-2026-12.md); only the text search is SQL."""
    game_dir = P(game_dir)
    aliases = graph.load_aliases(game_dir)
    # seeds = the entities the QUERY itself names (id tokens + alias/name resolution) + expansion ids, minus the PC.
    # Seeding from every entity in the FTS hit-turns was tried and floods — long turns name the whole cast, so every
    # query reached ~everyone. A place the query names IS a seed (its turns rank) but never a pivot (hub gate below).
    words: list[str] = []
    ents = list(graph.extract_entities(query, aliases))
    for t in list(expand or [])[:EXPAND_MAX]:
        t = " ".join(str(t).split())
        if graph.link_id(t):
            ents.append(graph.canon_id(graph.link_id(t), aliases))
        elif t:
            words.append(t)
            ents += graph.extract_entities(t, aliases)
    seeds: set[str] = {e for e in ents if graph.node_kind(e) in _ENTITY_KINDS and e != "@protagonist"}
    words += sorted(a for a, i in aliases["names"].items() if i in seeds)   # surface forms of the seeds
    q = or_query(" ".join([query, *words]))
    hits = search(game_dir, q, limit * 2) if q else []   # x2: state files take FTS slots too
    G = _graph(game_dir)
    terms = terms or set()

    # bounded expand: social neighbors always; co-mention only through non-hub pivots
    # (the PC/places co-occur with everything, so they'd pull the whole cast in).
    reached = set(seeds)
    frontier = set(seeds)
    for _ in range(max(0, hops)):
        nxt: set[str] = set()
        for n in frontier:
            nxt.update(G.social(n))
            if not _is_hub(n):
                nxt.update(G.comen(n))
        nxt -= reached
        reached |= nxt
        frontier = nxt
        if len(reached) >= max_reached or not frontier:
            break

    # graph-ranked turns: # distinct reached entities each turn mentions
    graph_turns: list[int] = []
    known: list[dict] = []
    known_total = 0
    rels: list[dict] = []
    if reached:
        c: dict[int, int] = {}
        for e in reached:
            for t in G.turns.get(e, ()):
                c[t] = c.get(t, 0) + 1
        graph_turns = sorted(c, key=lambda t: (-c[t], -t))
        # who-knows subgraph, class-filtered then ranked (queried cast first, recent first)
        # and capped — a seed like @protagonist owns hundreds of facts and would flood.
        kr = [k for e in sorted(reached) for k in G.kn.get(e, ())
              if k.ok(allowed, actor) and (not seeds_only or k.src in seeds)
              and (not floor or k.src in seeds or terms & k.fs)]
        known_total = len(kr)
        kr.sort(key=lambda k: (0 if not floor or terms & k.fs else 1, 0 if k.src in seeds else 1, -(k.turn or 0), k.src))
        known = [k.row() for k in kr[:known_limit]]
        for a, b, at, t in sorted((r for e in reached for r in G.rel.get(e, ()) if r[1] in reached),
                                  key=lambda r: (r[0], r[1])):
            rels.append({"from": a, "to": b, "attrs": json.loads(at) if at else {}, "turn": t})

    fts_turns = [h["turn"] for h in hits if h["turn"]][:limit]
    # word turns first, then the people route: an equal mix let recent turns naming the same cast push the old answer out
    # in long games (benchmarks/README.md test 4). Twin: ftsindex.rs words_first
    fused = list(dict.fromkeys([*fts_turns, *graph_turns]))
    if best_first:   # part B: the graph route is the best-first walk (seeds + the top fused turns' entities + hero)
        hit_seeds = {e for t in fused[:BF_HITS] for e in G.ms.get(f"turn:{t:04d}", ())
                     if graph.node_kind(e) in _ENTITY_KINDS}
        bf = _best_first(G, aliases, seeds, hit_seeds, terms, allowed, actor)
        # the named / present cast's own facts first (stable), the rest in pop order: without it one present
        # character's fact lost its line to walk facts on the replay (retrieval-precision.md part B)
        bf = [f for f in bf if f["holder"] in seeds] + [f for f in bf if f["holder"] not in seeds]
        known, known_total = bf[:known_limit], len(bf)

    # word match: facts sharing >= 2 query words (1 for a one-word query) come first, most shared then newest.
    # Reaches what no seed does: a lore name no entity carries ("Sunken Sect") and the hero's own facts ("my
    # taels": @protagonist is never a seed, it would flood). research-pilot.md: without it MEMORY was empty.
    # Only the facts holding a query / term stem can match: the inverted index hands exactly those over (b).
    qs = _stems(query)
    lane: list[dict] = []
    rows = G.with_stems(qs | terms) if qs or (hero and terms) else []
    # rare-word weights (integers only, so both apps agree): df = facts holding the stem, of all facts; a stem in
    # more than 1/common of them is "common" and weighs 1, any other 2. Only the query's / terms' stems are counted.
    common_set = {s for s in qs | terms if common and len(G.inv.get(s, ())) * common > len(G.rows)}
    if hero and terms:   # the hero lane: one shared term that is not common is enough
        hl = []
        for k in rows:
            sh = terms & k.fs
            if k.src == "@protagonist" and sh - common_set and k.ok(allowed, actor):
                hl.append((sum(1 if s in common_set else 2 for s in sh), k))
        hl.sort(key=lambda x: (-x[0], -(x[1].turn or 0), x[1].label or "", x[1].cls or ""))
        lane = [k.row() for _, k in hl[:known_limit]]
    if qs:
        need = 2 * min(2, len(qs))   # in weight units: a plain shared stem weighs 2
        have = {(k["holder"], k["fact"]) for k in known}
        wr = []
        for k in rows:
            n = sum(1 if rare and s in common_set else 2 for s in qs & k.fs)
            if n >= need and (k.src, k.label) not in have and k.ok(allowed, actor):
                wr.append((n, k))
        wr.sort(key=lambda x: (-x[0], -(x[1].turn or 0), x[1].src, x[1].label or "", x[1].cls or ""))
        known_total += len(wr)
        known = ([k.row() for _, k in wr] + known)[:known_limit]

    snippet = {h["turn"]: h["snippet"] for h in hits if h["turn"]}
    turns = [{"turn": t, "snippet": snippet.get(t, "")} for t in fused]

    return {"query": query, "seeds": sorted(seeds), "reached": sorted(reached), "hero": lane,
            "turns": turns, "known": known, "known_total": known_total,
            "relationships": rels, "fts_only": [h for h in hits if not h["turn"]][:limit]}


def denied_facts(game_dir: str | Path, allowed=DEFAULT_ALLOWED) -> list[str]:
    """Labels of every committed fact recall's class filter denies (gm-secret, actor-known, unclassed): the MEMORY
    scene snippets never quote a sentence holding one (memory.scenes). Sorted, deduped. Twin: ftsindex::denied_facts."""
    G = _graph(P(game_dir))
    if allowed != DEFAULT_ALLOWED:
        return sorted({k.label for k in G.rows if k.label and not k.ok(allowed, None)})
    if G.denied is None:   # j: once per index generation
        G.denied = sorted({k.label for k in G.rows if k.label and not k.ok(allowed, None)})
    return G.denied


def denied_tokens(game_dir: str | Path) -> list[str]:
    """denied_facts as memory.scenes matches them (" " + looks.toks joined), tokenised once per index generation
    (fts-traversal-2026-12.md j: it was ~23% of a gather). Twin: ftsindex::denied_tokens."""
    G = _graph(P(game_dir))
    if G.denied_toks is None:
        G.denied_toks = [" " + " ".join(looks.toks(d)) for d in denied_facts(game_dir)]
    return G.denied_toks


def turn_bodies(game_dir: str | Path, turns: list[int]) -> dict[int, str]:
    """{turn: indexed text} of those turns (one file per turn; by path order the last wins). Twin: ftsindex::turn_bodies."""
    if not turns:
        return {}
    con = _connect(P(game_dir))
    try:
        return {r["turn"]: r["body"] for r in con.execute(
            f"SELECT turn, body FROM docs WHERE turn IN ({','.join('?' * len(turns))}) ORDER BY path", list(turns))}
    finally:
        con.close()


def _rrf(rank_lists: list[list[int]], k: int = 60) -> list[int]:
    """Reciprocal Rank Fusion: score = sum 1/(k+rank). Deterministic tiebreak by turn."""
    score: dict[int, float] = {}
    for rl in rank_lists:
        for i, t in enumerate(rl):
            score[t] = score.get(t, 0.0) + 1.0 / (k + i)
    return sorted(score, key=lambda t: (-score[t], -t))


def format_recall(rc: dict) -> str:
    lines = [f'recall "{rc["query"]}"  seeds={rc["seeds"]} reached={len(rc["reached"])}', "",
             "turns:"]
    for t in rc["turns"][:10]:
        s = f"  {t['snippet']}" if t["snippet"] else ""
        lines.append(f"  [T{t['turn']:04d}]{s}")
    if rc["known"]:
        lines.append(f'\nknown ({len(rc["known"])} of {rc["known_total"]} in scope):')
        for k in rc["known"]:
            lines.append(f"  {k['holder']} :: {k['fact']}")
    if rc["relationships"]:
        lines.append("\nrelationships:")
        for r in rc["relationships"]:
            lines.append(f"  {r['from']} -> {r['to']}")
    return "\n".join(lines)


def format_neighbors(nb: dict) -> str:
    lines = [f"{nb['node']} ({nb['kind']})", ""]
    if nb["social_out"]:
        lines.append("social out:")
        lines += [f"  -> {e['dst']}" for e in nb["social_out"]]
    if nb["social_in"]:
        lines.append("social in:")
        lines += [f"  <- {e['src']}" for e in nb["social_in"]]
    if nb["knows"]:
        lines.append(f"knows ({len(nb['knows'])}):")
        lines += [f"  {e['label']}" for e in nb["knows"][:10]]
    if nb["comention"]:
        lines.append("co-mentioned with:")
        lines.append("  " + ", ".join(nb["comention"]))
    return "\n".join(lines)


def format_search(game_dir: str | Path, query: str, hits: list[dict]) -> str:
    if not hits:
        return f'No hits for "{query}".'
    lines = [f'{len(hits)} hit(s) for "{query}"  (backend: {"fts5" if FTS5 else "like"})', ""]
    for h in hits:
        tag = f"[T{h['turn']:04d}] " if h["turn"] else ""
        lines.append(f"{tag}{h['path']}")
        if h["snippet"]:
            lines.append(f"    {h['snippet']}")
    return "\n".join(lines)


# ============================ self-check ============================

def demo() -> None:
    import os
    import tempfile
    import time

    with tempfile.TemporaryDirectory() as tmp:
        game = Path(tmp) / "slug"
        (game / "TURNS").mkdir(parents=True)
        (game / "TURNS" / "T0001.md").write_text(
            "# T0001\n\n## Envelope\nposition: nursery\n\n"
            "You wake in a cold stone cell. A raven watches from the sill.\n")
        (game / "TURNS" / "T0002.md").write_text(
            "# T0002\n\nThe gatekeeper demands a password before the portcullis rises.\n")
        (game / "STATE.md").write_text("save_revision: 2\nlast_turn: 0002\n")
        (game / "KNOWLEDGE.md").write_text(
            "| owner | content | class | turn |\n|---|---|---|---|\n"
            "| npc:a | the raven is an omen | actor-known | T0001 |\n")

        # --- index + search finds a known term with the right turn/path ---
        ensure_index(game)
        hits = search(game, "raven")
        assert hits, "raven found"
        turns = {h["turn"] for h in hits}
        paths = {h["path"] for h in hits}
        assert 1 in turns, f"raven in T0001: {hits}"
        assert "TURNS/T0001.md" in paths, f"raven cites turn path: {hits}"
        assert "KNOWLEDGE.md" in paths, f"raven in KNOWLEDGE: {hits}"
        gk = search(game, "gatekeeper")
        assert gk and gk[0]["turn"] == 2, f"gatekeeper in T0002: {gk}"

        # --- golden rebuild determinism: snapshot rows, drop db, rebuild, compare ---
        before = dump_all(game)   # every table, every column (not just a few)
        _db_path(game).unlink()
        rebuild(game)
        assert dump_all(game) == before, "rebuild is byte-identical (determinism)"

        # --- content-hash path: edit preserving mtime+size is still re-indexed ---
        tp = game / "TURNS" / "T0002.md"
        st = tp.stat()
        old = tp.read_text()
        # same length so size is unchanged: swap 'password' -> 'passwerd'
        new = old.replace("password", "passwerd")
        assert len(new) == len(old), "edit preserves byte size"
        tp.write_text(new)
        os.utime(tp, (st.st_atime, st.st_mtime))  # restore mtime
        st2 = tp.stat()
        assert st2.st_size == st.st_size and st2.st_mtime == st.st_mtime, "mtime+size preserved"
        r = ensure_index(game)
        assert r["changed"] == 1, f"content-hash caught same-size/mtime edit: {r}"
        assert search(game, "passwerd"), "re-indexed content searchable"
        assert not search(game, "password"), "stale content gone"

        # --- unchanged re-ensure_index writes nothing ---
        r2 = ensure_index(game)
        assert r2["added"] == 0 and r2["changed"] == 0 and r2["removed"] == 0, \
            f"no-op sync writes nothing: {r2}"
        assert r2["unchanged"] > 0, "files accounted as unchanged"
        g0 = _gen(_db_path(game))
        ensure_index(game)
        assert g0 is not None and _gen(_db_path(game)) == g0, "a no-op sync commits nothing (the session graph stays)"

        # --- removed file drops from index ---
        (game / "KNOWLEDGE.md").unlink()
        r3 = ensure_index(game)
        assert r3["removed"] == 1, f"removal tracked: {r3}"
        assert not any(h["path"] == "KNOWLEDGE.md" for h in search(game, "raven")), \
            "deleted file gone from results"

        # --- stats sane ---
        s = stats(game)
        assert s["docs"] == s["files"], f"docs/files aligned: {s}"

    # --- graph persistence + fused recall (fresh dir, entity-rich seed) ---
    with tempfile.TemporaryDirectory() as tmp:
        game = Path(tmp) / "slug"
        (game / "TURNS").mkdir(parents=True)
        (game / "TURNS" / "T0007.md").write_text(
            "# T0007\n\nAt 06:12 npc:elias-renn met @protagonist near tower:003.\n")
        (game / "TURNS" / "T0008.md").write_text(
            "# T0008\n\nnpc:mira-solis watched tower:003 from afar.\n")
        (game / "KNOWLEDGE.md").write_text(
            "| owner | content | class | turn |\n|---|---|---|---|\n"
            "| npc:elias-renn | The raven over tower:003 is an omen. | actor-known | T0007 |\n"
            "| @protagonist | The vault key is hidden in tower:003. | gm-secret | T0008 |\n")
        (game / "RELATIONSHIPS.md").write_text(
            "## Directed social edges\n"
            "| source | target | trust | affection | turn |\n|---|---|---|---|---|\n"
            "| @protagonist | npc:elias-renn | 0.64 | 0 | T0007 |\n")
        ensure_index(game)

        s = stats(game)
        assert s["nodes"] > 0 and s["edges"] > 0, f"graph persisted: {s}"

        # neighbors: elias has an inbound social edge + co-mentions tower:003 via T0007
        nb = neighbors(game, "npc:elias-renn")
        assert any(e["src"] == "@protagonist" for e in nb["social_in"]), nb
        assert "tower:003" in nb["comention"], nb

        # recall seeded by an id in the query; fused turns come back, tower co-mention expands
        rc = recall(game, "tower:003 omen")
        assert "tower:003" in rc["seeds"], rc["seeds"]
        assert 7 in [t["turn"] for t in rc["turns"]], rc["turns"]
        # default-deny firewall: the gm-secret vault-key fact never surfaces
        assert not any("vault key" in k["fact"].lower() for k in rc["known"]), rc["known"]
        # but it DOES surface for its owner under actor scope widening? no — gm-secret is always denied
        rc2 = recall(game, "tower:003", actor="@protagonist")
        assert not any("vault key" in k["fact"].lower() for k in rc2["known"]), "gm-secret stays denied"
        # the actor-known omen fact surfaces for its holder
        rc3 = recall(game, "npc:elias-renn", actor="npc:elias-renn")
        assert any("omen" in k["fact"].lower() for k in rc3["known"]), rc3["known"]

        # golden rebuild covers the graph too
        b = dump_all(game)
        _db_path(game).unlink()
        rebuild(game)
        assert dump_all(game) == b, "graph rebuild is byte-identical"

    # --- looks (schema v3): derived rows, helpers, incremental re-derive, golden rebuild ---
    with tempfile.TemporaryDirectory() as tmp:
        game = Path(tmp) / "slug"
        (game / "TURNS").mkdir(parents=True)
        (game / "TURNS" / "T0001.md").write_text("# T0001\n\nRain on the canal.\n")
        looks.seed_demo(game)
        ensure_index(game)
        s = looks_summary(game)
        assert s["by_kind"] == {"faction": 2, "hero": 1, "npc": 2, "place": 3, "world": 1}, s
        assert s["by_src"] == {"look": 4, "prose": 5}, s
        assert s["factions_with_seat"] == 1 and s["npcs_with_faction"] == 2, s
        assert look_for(game, "city:greyhold")["words"] == "grey granite walls slate roofs"
        assert look_for(game, "@player")["kind"] == "hero"
        assert look_for(game, "@mira")["id"] == "npc:mira" and look_for(game, "npc:nobody") is None
        assert faction_of(game, "npc:mira") == "house:varn"
        assert faction_of(game, "loc:tankard") == "house:renn"
        assert place_for_position(game, "location=city:greyhold, posture=standing") == "city:greyhold"
        assert place_for_position(game, "@tankard, by the fire") == "loc:tankard"
        assert place_for_position(game, "the north gate of Greyhold") == "city:greyhold"
        assert place_for_position(game, "the open sea") is None

        before = dump_looks(game)
        assert ensure_index(game)["changed"] == 0 and dump_looks(game) == before, "no-op sync keeps looks"
        # a look: added to a faction re-derives its row
        fp = game / "FACTIONS.md"
        fp.write_text(fp.read_text(encoding="utf-8").replace(
            "head: npc:baron-tove", "head: npc:baron-tove | look: green sashes, otter badge"),
            encoding="utf-8", newline="\n")
        ensure_index(game)
        r = look_for(game, "house:renn")
        assert r["src"] == "look" and r["words"] == "green sashes otter badge", r
        # a removed source file drops its rows, and rows that leaned on it follow
        (game / "GAZETTEER.md").unlink()
        ensure_index(game)
        assert look_for(game, "city:greyhold") is None
        assert look_for(game, "house:varn")["parent"] is None, "seat gone with the gazetteer"
        after = dump_looks(game)
        _db_path(game).unlink()
        rebuild(game)
        assert dump_looks(game) == after, "looks rebuild is byte-identical"

    # --- cross-language golden: the shared fixture must hash to the value Rust gets too ---
    with tempfile.TemporaryDirectory() as tmp:
        game = Path(tmp) / "slug"
        golden, files = parity_fixture()
        for rel, data in files.items():
            (game / rel).parent.mkdir(parents=True, exist_ok=True)
            (game / rel).write_bytes(data)
        ensure_index(game)
        dump = dump_all(game)
        _db_path(game).unlink()
        rebuild(game)
        assert dump_all(game) == dump, "fixture rebuild is byte-identical"
        got = hashlib.sha256(dump.encode("utf-8")).hexdigest()
        assert got == golden, (
            f"index.db parity: sha256(dump_all) is {got}, data/parity_fixture.txt says {golden}. "
            "Run the Rust golden_parity test: change the golden line only if it prints the same value.")
        con = _connect(game)
        try:
            soc = {(r["src"], r["dst"]): r["attrs"] for r in con.execute(
                "SELECT src, dst, attrs FROM edges WHERE type='social'")}
        finally:
            con.close()
        assert soc[("@protagonist", "npc:mira")] == '{"affection":"0","trust":"0.64"}', soc
        assert soc[("npc:mira", "npc:duke-aldric")] == '{"type:strength":"[material:med]"}', soc
        assert soc[("npc:duke-aldric", "npc:mira")] is None, "no weights -> NULL"
        assert '"event_id":"bond:first-meeting"' in soc[("npc:mira", "@protagonist")], soc
        tw = look_for(game, "tower:007")
        assert tw["kind"] == "place" and tw["place_kind"] == "tower" and tw["file"] == "TOWERS.md", tw
        assert tw["label"] == "Hammerfall" and tw["words"].startswith("brace collapsing presses"), tw
        assert look_for(game, "loc:drowned-chapel")["file"] == "WORLD.md"
        assert look_for(game, "loc:tankard")["file"] == "GAZETTEER.md", "first source wins"
        assert look_for(game, "house:varn")["kind"] == "faction" and look_for(game, "item:lantern") is None
        pos = engine_native.state_map(game).get("position")
        assert place_for_position(game, pos) == "tower:007", pos
        # recall-upgrades.md: a LINKS.md phrase seeds its id; the id's turns rank; a stemmed word still matches
        rc = recall(game, "who walked the old crossing")
        assert rc["seeds"] == ["loc:old-bridge"] and [t["turn"] for t in rc["turns"]][:2] == [3, 2], rc
        assert search(game, "crosses"), "porter: crosses ~ crossed"
        assert recall(game, "draft", expand=["npc:hooded-stranger", "Hammerfall"])["seeds"] == \
            ["npc:hooded-stranger", "tower:007"]

    backend = "fts5" if FTS5 else "LIKE fallback"
    print(f"ftsindex self-check OK — {backend}; index + search + golden rebuild + "
          f"content-hash + graph(nodes/edges) + neighbors + fused recall + firewall + looks")


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1:   # python -m rpgtui.memory.ftsindex <COPY of a game dir> [--dump]; writes .cache/
        d = Path(sys.argv[1])
        rebuild(d)
        sys.stdout.reconfigure(encoding="utf-8", newline="\n")
        if "--dump" in sys.argv:
            sys.stdout.write(dump_looks(d))
        elif "--dump-all" in sys.argv:   # every table; diff against Rust's .cache/dump.rust.tsv
            sys.stdout.write(dump_all(d))
        elif "--hashes" in sys.argv:     # per-table sha256 of that dump
            sys.stdout.write(dump_hashes(d))
        else:
            print(format_looks_summary(looks_summary(d)))
    else:
        demo()
