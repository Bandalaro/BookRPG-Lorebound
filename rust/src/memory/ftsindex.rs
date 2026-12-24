//! ftsindex.rs — derived, rebuildable SQLite + FTS5 full-text index over a campaign's
//! Markdown save. Native Rust mirror of python/rpgtui/memory/ftsindex.py (same schema, same
//! tiered sha256-authoritative incremental sync, same BM25 search).
//!
//! The .md files stay the sole source of truth. This DB lives at games/<slug>/.cache/index.db
//! — delete it anytime and rebuild() regenerates it byte-for-byte from the .md + this module.
//! NEVER written back to the .md. Ingestion reuses validate.rs's deterministic md read.
//!
//! CODE-01: search output is a DEV/OOC surface — never relay it into player-facing prose.
//!
//! rusqlite `bundled` statically links SQLite with FTS5 on by default -> single zero-install exe.

use crate::memory::graph::{self, Aliases};
use crate::core::validate::{list_turn_files, read, rel};
use rusqlite::{params, Connection, OptionalExtension};
use sha2::{Digest, Sha256};
use std::collections::{HashMap, HashSet};
use std::path::{Path, PathBuf};

/// How things look (schema v3). Declared here, not in main.rs: pure derivation, no UI yet.
#[path = "../art/looks.rs"]
pub(crate) mod looks;

const SCHEMA_VERSION: &str = "8"; // 8: edges.stems (a fact's recall stems, stored at index time: retrieval-precision.md part A); 7: porter stemming + LINKS.md (recall-upgrades.md); 6: looks.text + who-lines (pronouns/identity) for the NPC kit; 5: looks.text (raw source for the art kits), loc: ids for name-only gazetteers

/// Top-level projected state files worth indexing alongside each turn.
const STATE_FILES: &[&str] = &[
    "STATE.md", "KNOWLEDGE.md", "RELATIONSHIPS.md", "THREADS.md",
    "NPCS.md", "JOURNAL.md", "WORLD.md", "DICE.md", "WORLDTREE.md", "LINKS.md",
];

fn db_path(game_dir: &Path) -> PathBuf {
    game_dir.join(".cache").join("index.db")
}

fn connect(game_dir: &Path) -> rusqlite::Result<Connection> {
    let p = db_path(game_dir);
    if let Some(parent) = p.parent() {
        let _ = std::fs::create_dir_all(parent);
    }
    let con = Connection::open(&p)?;
    match ensure_schema(&con) {
        Ok(()) => Ok(con),
        Err(_) => {
            // phase6-robustness.md: a corrupt cache is deleted and rebuilt from the save. Twin: python _connect.
            drop(con);
            for x in ["", "-wal", "-shm", "-journal"] {
                let _ = std::fs::remove_file(format!("{}{x}", p.display()));
            }
            let con = Connection::open(&p)?;
            ensure_schema(&con)?;
            Ok(con)
        }
    }
}

/// Create schema if absent. Lazy migration: version mismatch -> drop + rebuild.
fn ensure_schema(con: &Connection) -> rusqlite::Result<()> {
    let has_meta: bool = con
        .query_row(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='meta'",
            [],
            |_| Ok(true),
        )
        .optional()?
        .unwrap_or(false);
    if has_meta {
        let ver: Option<String> = con
            .query_row("SELECT v FROM meta WHERE k='schema_version'", [], |r| r.get(0))
            .optional()?;
        if ver.as_deref() == Some(SCHEMA_VERSION) {
            return Ok(());
        }
    }
    drop_tables(con)?;
    con.execute_batch(
        "CREATE TABLE meta (k TEXT PRIMARY KEY, v TEXT);
         CREATE TABLE files (
             path   TEXT PRIMARY KEY,
             mtime  REAL NOT NULL,
             size   INTEGER NOT NULL,
             sha256 TEXT NOT NULL
         );
         CREATE TABLE docs (
             id   INTEGER PRIMARY KEY,
             path TEXT NOT NULL,
             turn INTEGER,
             body TEXT NOT NULL
         );
         CREATE INDEX docs_path ON docs(path);
         CREATE VIRTUAL TABLE docs_fts USING fts5(body, content='docs', content_rowid='id', tokenize='porter unicode61');
         CREATE TABLE nodes (id TEXT PRIMARY KEY, kind TEXT NOT NULL, label TEXT);
         CREATE TABLE edges (
             id INTEGER PRIMARY KEY, src TEXT NOT NULL, dst TEXT NOT NULL, type TEXT NOT NULL,
             turn INTEGER, cls TEXT, attrs TEXT, label TEXT, file TEXT NOT NULL,
             stems TEXT -- 'knows' only: sorted stems(label), space-joined (recall's word match)
         );
         CREATE INDEX edges_src ON edges(src);
         CREATE INDEX edges_dst ON edges(dst);
         CREATE INDEX edges_type ON edges(type);
         CREATE INDEX edges_file ON edges(file);
         CREATE TABLE looks (
             id TEXT PRIMARY KEY, kind TEXT, place_kind TEXT, words TEXT, faction TEXT,
             parent TEXT, label TEXT, src TEXT, file TEXT, text TEXT
         );
         CREATE INDEX looks_file ON looks(file);",
    )?;
    con.execute("INSERT INTO meta(k, v) VALUES ('schema_version', ?1)", params![SCHEMA_VERSION])?;
    Ok(())
}

fn drop_tables(con: &Connection) -> rusqlite::Result<()> {
    for t in ["docs_fts", "docs", "files", "edges", "nodes", "looks", "meta"] {
        con.execute(&format!("DROP TABLE IF EXISTS {t}"), [])?;
    }
    Ok(())
}

/// (path, turn|None) for every doc to index: each turn file + each state file, path-sorted.
fn sources(game_dir: &Path) -> Vec<(PathBuf, Option<i64>)> {
    let mut out: Vec<(PathBuf, Option<i64>)> = Vec::new();
    for t in list_turn_files(game_dir) {
        if t.num > 0 && !t.misnamed {
            out.push((t.path, Some(t.num)));
        }
    }
    for name in STATE_FILES {
        let p = game_dir.join(name);
        if crate::core::store::is_file(&p) {
            out.push((p, None));
        }
    }
    out.sort_by_cached_key(|a| rel(game_dir, &a.0)); // one rel per file (a comparator rel was most of a no-change sync)
    out
}

fn sha256(data: &[u8]) -> String {
    let mut h = Sha256::new();
    h.update(data);
    hex::encode(h.finalize())
}

/// External-content FTS5 delete must replay the ORIGINAL body (stored in docs.body) to
/// reverse its postings — '' would leave them stale.
fn delete_file(con: &Connection, rel_path: &str) -> rusqlite::Result<()> {
    let old: Vec<(i64, String)> = {
        let mut stmt = con.prepare("SELECT id, body FROM docs WHERE path = ?1")?;
        let rows = stmt.query_map(params![rel_path], |r| Ok((r.get(0)?, r.get(1)?)))?;
        rows.collect::<rusqlite::Result<_>>()?
    };
    for (id, body) in old {
        con.execute(
            "INSERT INTO docs_fts(docs_fts, rowid, body) VALUES ('delete', ?1, ?2)",
            params![id, body],
        )?;
    }
    con.execute("DELETE FROM docs WHERE path = ?1", params![rel_path])?;
    con.execute("DELETE FROM edges WHERE file = ?1", params![rel_path])?;
    Ok(())
}

/// Twin: ftsindex.py _turn_body. Lines carrying GM-secret text are dropped at index time (player-facing search/recall).
pub(crate) const SECRET_MARKS: [&str; 2] = ["gm-secret", "not revealed in play"];

fn turn_body(text: &str) -> String {
    text.split('\n')
        .filter(|ln| {
            let l = ln.to_lowercase();
            !SECRET_MARKS.iter().any(|m| l.contains(m))
        })
        .collect::<Vec<_>>()
        .join("\n")
}

fn reindex_file(con: &Connection, game_dir: &Path, path: &Path, turn: Option<i64>,
                aliases: &Aliases) -> rusqlite::Result<()> {
    let r = rel(game_dir, path);
    delete_file(con, &r)?;
    let text = match read(path) {
        Some(t) => t,
        None => return Ok(()),
    };
    let body = turn_body(&text);
    con.execute("INSERT INTO docs(path, turn, body) VALUES (?1, ?2, ?3)", params![r, turn, body])?;
    let id = con.last_insert_rowid();
    con.execute("INSERT INTO docs_fts(rowid, body) VALUES (?1, ?2)", params![id, body])?;
    for e in graph::derive_edges(&r, turn, &text, aliases) {
        con.execute(
            "INSERT INTO edges(src, dst, type, turn, cls, attrs, label, file, stems) \
             VALUES (?1,?2,?3,?4,?5,?6,?7,?8,?9)",
            params![e.src, e.dst, e.etype, e.turn, e.cls, e.attrs, e.label, r,
                    (e.etype == "knows").then(|| stem_key(e.label.as_deref().unwrap_or("")))],
        )?;
    }
    Ok(())
}

/// Derive the nodes table from edge endpoints (O(edges), once per sync). Fact labels come from
/// their knows edge; entity nodes label to their own id. Deterministic order.
fn rebuild_nodes(con: &Connection) -> rusqlite::Result<()> {
    con.execute("DELETE FROM nodes", [])?;
    let mut labels: HashMap<String, String> = HashMap::new();
    {
        let mut stmt = con.prepare(
            "SELECT dst, label FROM edges WHERE type='knows' AND label IS NOT NULL ORDER BY id")?;
        let rows = stmt.query_map([], |r| Ok((r.get::<_, String>(0)?, r.get::<_, String>(1)?)))?;
        for row in rows {
            let (d, l) = row?;
            labels.entry(d).or_insert(l);
        }
    }
    let mut ids: std::collections::BTreeSet<String> = Default::default();
    {
        let mut stmt = con.prepare("SELECT src FROM edges UNION SELECT dst FROM edges")?;
        let rows = stmt.query_map([], |r| r.get::<_, String>(0))?;
        for row in rows {
            ids.insert(row?);
        }
    }
    for id in ids {
        let kind = graph::node_kind(&id);
        let label = labels.get(&id).cloned().unwrap_or_else(|| id.clone());
        con.execute("INSERT INTO nodes(id, kind, label) VALUES (?1,?2,?3)",
                    params![id, kind, label])?;
    }
    Ok(())
}

/// Keep `looks` in step with its source files (CAMPAIGN, CHARACTER, GAZETTEER, FACTIONS, NPC
/// card files). Rows are tagged by `file` and replaced per file (DELETE WHERE file=? then
/// re-derive), but a row also depends on the OTHER files (a place's owner comes from FACTIONS
/// seats, an npc's faction from FACTIONS names), so one changed source re-derives them all.
/// Skipped entirely when the fingerprint of sources + data tables is unchanged.
fn sync_looks(con: &Connection, game_dir: &Path) -> rusqlite::Result<bool> {
    let fp = looks::fingerprint(game_dir);
    let prev: Option<String> = con
        .query_row("SELECT v FROM meta WHERE k='looks_fp'", [], |r| r.get(0))
        .optional()?;
    if prev.as_deref() == Some(fp.as_str()) {
        return Ok(false);
    }
    let rows = looks::derive_all(game_dir);
    let mut files: std::collections::BTreeSet<String> = rows.iter().map(|r| r.file.clone()).collect();
    {
        let mut stmt = con.prepare("SELECT DISTINCT file FROM looks")?;
        for f in stmt.query_map([], |r| r.get::<_, String>(0))? {
            files.insert(f?);
        }
    }
    for f in &files {
        con.execute("DELETE FROM looks WHERE file = ?1", params![f])?;
    }
    for r in &rows {
        con.execute(
            "INSERT INTO looks(id, kind, place_kind, words, faction, parent, label, src, file, text) \
             VALUES (?1,?2,?3,?4,?5,?6,?7,?8,?9,?10)",
            params![r.id, r.kind, r.place_kind, r.words, r.faction, r.parent, r.label, r.src, r.file, r.text],
        )?;
    }
    con.execute(
        "INSERT INTO meta(k, v) VALUES ('looks_fp', ?1) ON CONFLICT(k) DO UPDATE SET v=excluded.v",
        params![fp],
    )?;
    Ok(true)
}

#[derive(Debug, Default)]
pub struct Counts {
    pub added: i64,
    pub changed: i64,
    pub unchanged: i64,
    pub removed: i64,
}

/// Incremental sync. sha256 is authoritative (a same-mtime+size edit must still re-index —
/// mtime alone is NOT sufficient). mtime+size only lets us refresh manifest metadata without
/// a reindex when content is unchanged. Unchanged files write nothing.
/// A file modified this close to (or after) the last sync is hashed even when mtime+size match. Twin: python RACY_S.
const RACY_S: f64 = 2.0;
/// index.db -> wall time this process's last completed sync started. Twin: python _SYNCED.
static SYNCED: std::sync::OnceLock<std::sync::Mutex<HashMap<PathBuf, f64>>> = std::sync::OnceLock::new();

/// One sync at a time per process (python _SYNC_LOCK): two racing syncs replayed the FTS 'delete' of one old row
/// and corrupted the external-content index.
static SYNC_LOCK: std::sync::Mutex<()> = std::sync::Mutex::new(());

pub fn ensure_index(game_dir: &Path) -> rusqlite::Result<Counts> {
    let _one = SYNC_LOCK.lock().unwrap_or_else(|e| e.into_inner());
    let con = connect(game_dir)?;
    let synced = SYNCED.get_or_init(Default::default);
    let started = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_secs_f64()).unwrap_or(0.0);
    let last = synced.lock().unwrap_or_else(|e| e.into_inner()).get(&db_path(game_dir)).copied();
    // phase6-robustness.md: ONE transaction per sync (python's implicit one). Autocommit made every row its own
    // commit + fsync: 500 turns = 15.6 s cold / 3.9 s warm (every recall and turn prompt). An Err drops the connection
    // = rollback.
    con.execute_batch("BEGIN IMMEDIATE")?;
    let aliases = graph::load_aliases(game_dir); // once per sync; derives mention canon
    let mut manifest: HashMap<String, (f64, i64, String)> = HashMap::new();
    {
        let mut stmt = con.prepare("SELECT path, mtime, size, sha256 FROM files")?;
        let rows = stmt.query_map([], |r| {
            Ok((r.get::<_, String>(0)?, (r.get::<_, f64>(1)?, r.get::<_, i64>(2)?, r.get::<_, String>(3)?)))
        })?;
        for row in rows {
            let (k, v) = row?;
            manifest.insert(k, v);
        }
    }
    let mut seen: HashSet<String> = HashSet::new();
    let mut c = Counts::default();
    for (path, turn) in sources(game_dir) {
        let r = rel(game_dir, &path);
        seen.insert(r.clone());
        let Some(size) = crate::core::store::file_len(&path).map(|n| n as i64) else { continue };
        let mtime = crate::core::store::modified(&path)
            .and_then(|t| t.duration_since(std::time::UNIX_EPOCH).ok())
            .map(|d| d.as_secs_f64())
            .unwrap_or(0.0);
        let prev = manifest.get(&r);
        // fts-traversal-2026-12.md: the hash is skipped only for a file whose mtime+size match the manifest AND whose
        // mtime is older than this process's previous sync by RACY_S (git's racy-clean rule: every write since that
        // sync, or in the same clock tick as it, is hashed). Hashing every file was 1.27 s per turn at 2,000 turns.
        // The first sync of a process hashes everything. Twin: python ensure_index.
        if let (Some((pm, ps, _)), Some(last)) = (prev, last) {
            if *pm == mtime && *ps == size && mtime < last - RACY_S {
                c.unchanged += 1;
                continue;
            }
        }
        let bytes = match crate::core::store::read(&path) {
            Ok(b) => b,
            Err(_) => continue,
        };
        let digest = sha256(&bytes);
        if let Some((pm, ps, psha)) = prev {
            if *psha == digest {
                if *pm != mtime || *ps != size {
                    con.execute(
                        "UPDATE files SET mtime=?1, size=?2 WHERE path=?3",
                        params![mtime, size, r],
                    )?;
                }
                c.unchanged += 1;
                continue;
            }
        }
        reindex_file(&con, game_dir, &path, turn, &aliases)?;
        con.execute(
            "INSERT INTO files(path, mtime, size, sha256) VALUES (?1,?2,?3,?4) \
             ON CONFLICT(path) DO UPDATE SET mtime=excluded.mtime, size=excluded.size, sha256=excluded.sha256",
            params![r, mtime, size, digest],
        )?;
        if prev.is_some() {
            c.changed += 1;
        } else {
            c.added += 1;
        }
    }
    let gone: Vec<String> = manifest.keys().filter(|k| !seen.contains(*k)).cloned().collect();
    for r in gone {
        delete_file(&con, &r)?;
        con.execute("DELETE FROM files WHERE path = ?1", params![r])?;
        c.removed += 1;
    }
    let mut dirty = c.added + c.changed + c.removed > 0;
    if dirty { rebuild_nodes(&con)?; } // nodes derive from the edges alone
    sync_looks(&con, game_dir)?;
    // fts-traversal-2026-12.md k + d + y: composite edge indexes, docs(turn), and planner statistics. Never the indexes
    // without ANALYZE (a measured regression). Twin: python ensure_index.
    let has: Option<i64> = con.query_row("SELECT 1 FROM sqlite_master WHERE name='edges_tsd'", [], |r| r.get(0)).optional()?;
    if has.is_none() {
        con.execute_batch("CREATE INDEX edges_tsd ON edges(type, src, dst);
                           CREATE INDEX edges_tds ON edges(type, dst, src);
                           CREATE INDEX IF NOT EXISTS docs_turn ON docs(turn);")?;
        dirty = true;
    }
    if dirty { con.execute_batch("ANALYZE")?; }
    con.execute_batch("COMMIT")?;
    synced.lock().unwrap_or_else(|e| e.into_inner()).insert(db_path(game_dir), started);
    Ok(c)
}

/// Drop everything and do a full rebuild from the .md.
pub fn rebuild(game_dir: &Path) -> rusqlite::Result<Counts> {
    let _ = std::fs::remove_file(db_path(game_dir));
    ensure_index(game_dir)
}

pub struct Hit {
    pub turn: Option<i64>,
    pub path: String,
    pub snippet: String,
    pub score: f64,
}

fn normalize_ws(s: &str) -> String {
    s.split_whitespace().collect::<Vec<_>>().join(" ")
}

/// Ranked hits: BM25 + snippet(). A malformed MATCH (stray quotes) retries as a quoted phrase.
pub fn search(game_dir: &Path, query: &str, limit: i64) -> rusqlite::Result<Vec<Hit>> {
    let q = query.trim();
    if q.is_empty() {
        return Ok(vec![]);
    }
    let con = connect(game_dir)?;
    // the top `limit` docs by BM25, then snippet() for those alone (retrieval-precision.md part A: snippet() over every
    // matching doc before the LIMIT was ~half the retrieval time at 500 turns). Twin: python _ranked.
    let run = |m: &str| -> rusqlite::Result<Vec<Hit>> {
        let mut top = con.prepare(
            "SELECT rowid, bm25(docs_fts) AS score FROM docs_fts WHERE docs_fts MATCH ?1 ORDER BY score LIMIT ?2")?;
        let ids = top.query_map(params![m, limit], |r| Ok((r.get::<_, i64>(0)?, r.get::<_, f64>(1)?)))?
            .collect::<rusqlite::Result<Vec<_>>>()?;
        let mut one = con.prepare(
            "SELECT d.turn, d.path, snippet(docs_fts, 0, '[', ']', ' … ', 12) FROM docs_fts \
             JOIN docs d ON d.id = docs_fts.rowid WHERE docs_fts MATCH ?1 AND docs_fts.rowid = ?2")?;
        ids.into_iter().map(|(id, score)| one.query_row(params![m, id], |r| Ok(Hit {
            turn: r.get(0)?,
            path: r.get(1)?,
            snippet: normalize_ws(&r.get::<_, String>(2)?),
            score,
        }))).collect()
    };
    // an FTS rowid with no doc (QueryReturnedNoRows: an index damaged by an older racing sync) -> rebuild docs_fts
    // from docs once and ask again. Twin: python _ranked_healed.
    let healed = |m: &str| -> rusqlite::Result<Vec<Hit>> {
        match run(m) {
            Err(rusqlite::Error::QueryReturnedNoRows) => {
                {
                    let _one = SYNC_LOCK.lock().unwrap_or_else(|e| e.into_inner());
                    con.execute("INSERT INTO docs_fts(docs_fts) VALUES('rebuild')", [])?;
                }
                run(m)
            }
            r => r,
        }
    };
    match healed(q) {
        Ok(v) => Ok(v),
        Err(_) => healed(&format!("\"{}\"", q.replace('"', ""))),
    }
}

pub struct Stats {
    pub files: i64,
    pub docs: i64,
    pub fts: i64,
    pub db_path: String,
}

pub fn stats(game_dir: &Path) -> rusqlite::Result<Stats> {
    let con = connect(game_dir)?;
    let files = con.query_row("SELECT COUNT(*) FROM files", [], |r| r.get(0))?;
    let docs = con.query_row("SELECT COUNT(*) FROM docs", [], |r| r.get(0))?;
    let fts = con.query_row("SELECT COUNT(*) FROM docs_fts", [], |r| r.get(0))?;
    Ok(Stats { files, docs, fts, db_path: db_path(game_dir).to_string_lossy().into_owned() })
}

// --- graph queries (Phase 2/3): neighbors + fused recall -------------------

pub(crate) const DEFAULT_ALLOWED: &[&str] = &["player-visible", "character-known"];

fn is_entity_kind(k: &str) -> bool {
    matches!(k, "actor" | "tower" | "thread" | "faction" | "place" | "clan" | "org" | "item"
        | "rune" | "party" | "team" | "guild" | "event" | "god" | "title" | "region" | "location")
}

/// Ubiquitous nodes (the PC, any place) that would explode co-mention expansion as pivots.
fn is_hub(n: &str) -> bool {
    n == "@protagonist" || graph::node_kind(n) == "place"
}

fn class_ok(cls: Option<&str>, allowed: &[&str], actor: Option<&str>, holder: &str) -> bool {
    let lc = cls.unwrap_or("").to_lowercase();
    let c = if graph::KNOWN_CLASS.contains(&lc.as_str()) { lc.as_str() } else { "gm-secret" };
    match c {
        "gm-secret" => false,
        "actor-known" => actor == Some(holder),
        other => allowed.contains(&other),
    }
}

pub struct Neighbor {
    pub other: String,
    pub attrs: Option<String>,
    pub turn: Option<i64>,
}
pub struct Neighbors {
    pub node: String,
    pub kind: String,
    pub social_out: Vec<Neighbor>,
    pub social_in: Vec<Neighbor>,
    pub knows: Vec<(String, Option<i64>)>, // (fact label, turn)
    pub comention: Vec<String>,
}

pub fn neighbors(game_dir: &Path, node: &str, limit: i64) -> rusqlite::Result<Neighbors> {
    let con = connect(game_dir)?;
    let mut s1 = con.prepare(
        "SELECT dst, attrs, turn FROM edges WHERE src=?1 AND type='social' ORDER BY dst, id LIMIT ?2")?;
    let social_out: Vec<Neighbor> = s1.query_map(params![node, limit], |r| Ok(Neighbor {
        other: r.get(0)?, attrs: r.get(1)?, turn: r.get(2)? }))?
        .collect::<rusqlite::Result<Vec<_>>>()?;
    let mut s2 = con.prepare(
        "SELECT src, attrs, turn FROM edges WHERE dst=?1 AND type='social' ORDER BY src, id LIMIT ?2")?;
    let social_in: Vec<Neighbor> = s2.query_map(params![node, limit], |r| Ok(Neighbor {
        other: r.get(0)?, attrs: r.get(1)?, turn: r.get(2)? }))?
        .collect::<rusqlite::Result<Vec<_>>>()?;
    let mut s3 = con.prepare(
        "SELECT label, turn FROM edges WHERE src=?1 AND type='knows' ORDER BY turn, dst, id LIMIT ?2")?;
    let knows: Vec<(String, Option<i64>)> = s3.query_map(params![node, limit],
        |r| Ok((r.get::<_, Option<String>>(0)?.unwrap_or_default(), r.get(1)?)))?
        .collect::<rusqlite::Result<Vec<_>>>()?;
    let mut s4 = con.prepare(
        "SELECT DISTINCT e2.dst FROM edges e1 JOIN edges e2 ON e1.src=e2.src \
         WHERE e1.dst=?1 AND e1.type='mentions' AND e2.type='mentions' AND e2.dst<>?1 \
         ORDER BY e2.dst LIMIT ?2")?;
    let comention: Vec<String> = s4.query_map(params![node, limit], |r| r.get::<_, String>(0))?
        .collect::<rusqlite::Result<Vec<_>>>()?;
    Ok(Neighbors {
        node: node.to_string(), kind: graph::node_kind(node).to_string(),
        social_out, social_in, knows, comention,
    })
}

pub struct RecallTurn {
    pub turn: i64,
    pub snippet: String,
}
pub struct Known {
    pub holder: String,
    pub fact: String,
    pub class: Option<String>,
    pub turn: Option<i64>,
}
pub struct RelRow {
    pub from: String,
    pub to: String,
    pub attrs: Option<String>,
    pub turn: Option<i64>,
}
pub struct Recall {
    pub query: String,
    pub seeds: Vec<String>,
    pub reached: Vec<String>,
    pub turns: Vec<RecallTurn>,
    pub known: Vec<Known>,
    /// the hero lane (Rules::hero): the hero's facts sharing a term of weight 2, most weight then newest
    pub hero: Vec<Known>,
    pub known_total: usize,
    pub relationships: Vec<RelRow>,
}

/// One 'knows' row: its stems as stored at index time and its class normalised once (fts-traversal-2026-12.md x).
pub(crate) struct Fact {
    src: String,
    dst: String,
    label: Option<String>,
    cls: Option<String>,
    turn: Option<i64>,
    fs: HashSet<String>,
    cn: String,
}

impl Fact {
    /// class_ok on the normalised class.
    fn ok(&self, allowed: &[&str], actor: Option<&str>) -> bool {
        match self.cn.as_str() {
            "gm-secret" => false,
            "actor-known" => actor == Some(self.src.as_str()),
            other => allowed.contains(&other),
        }
    }
    fn known(&self) -> Known {
        Known { holder: self.src.clone(), fact: self.label.clone().unwrap_or_default(), class: self.cls.clone(),
                turn: self.turn }
    }
}

/// The index's edges in memory (fts-traversal-2026-12.md a + b): adjacency lists in edge-id order, every 'knows' row
/// once, and a stem -> fact inverted index. Loaded once per index generation (graph()). Twin: python _Graph.
/// ponytail: a full reload per changed index (~tens of ms at 2,000 turns); apply the commit's file delta if that shows.
#[derive(Default)]
pub(crate) struct Graph {
    so: HashMap<String, Vec<String>>,
    si: HashMap<String, Vec<String>>,
    rel: HashMap<String, Vec<(String, String, Option<String>, Option<i64>)>>,
    ms: HashMap<String, Vec<String>>,
    md: HashMap<String, Vec<String>>,
    kn: HashMap<String, Vec<usize>>,
    kd: HashMap<String, Vec<usize>>,
    turns: HashMap<String, std::collections::BTreeSet<i64>>,
    rows: Vec<Fact>,
    inv: HashMap<String, Vec<usize>>,
    denied: std::sync::OnceLock<Vec<String>>,
    denied_toks: std::sync::OnceLock<Vec<String>>,
}

impl Graph {
    fn load(con: &Connection) -> rusqlite::Result<Graph> {
        let mut g = Graph::default();
        let mut st = con.prepare("SELECT src, dst, type, turn, cls, attrs, label, stems FROM edges ORDER BY id")?;
        let mut rows = st.query([])?;
        while let Some(r) = rows.next()? {
            let (src, dst, typ, turn): (String, String, String, Option<i64>) = (r.get(0)?, r.get(1)?, r.get(2)?, r.get(3)?);
            match typ.as_str() {
                "social" => {
                    g.so.entry(src.clone()).or_default().push(dst.clone());
                    g.si.entry(dst.clone()).or_default().push(src.clone());
                    g.rel.entry(src.clone()).or_default().push((src, dst, r.get(5)?, turn));
                }
                "mentions" => {
                    if let (Some(t), true) = (turn, src.starts_with("turn:")) {
                        g.turns.entry(dst.clone()).or_default().insert(t);
                    }
                    g.md.entry(dst.clone()).or_default().push(src.clone());
                    g.ms.entry(src).or_default().push(dst);
                }
                "knows" => {
                    let cls: Option<String> = r.get(4)?;
                    let lc = cls.as_deref().unwrap_or("").to_lowercase();
                    let cn = if graph::KNOWN_CLASS.contains(&lc.as_str()) { lc } else { "gm-secret".to_string() };
                    let i = g.rows.len();
                    let f = Fact { src, dst, label: r.get(6)?, cls, turn, fs: stored(r.get(7)?), cn };
                    for s in &f.fs { g.inv.entry(s.clone()).or_default().push(i); }
                    g.kn.entry(f.src.clone()).or_default().push(i);
                    g.kd.entry(f.dst.clone()).or_default().push(i);
                    g.rows.push(f);
                }
                _ => {}
            }
        }
        Ok(g)
    }

    fn social(&self, e: &str) -> Vec<String> {
        self.so.get(e).into_iter().chain(self.si.get(e)).flatten().cloned().collect()
    }

    /// Entities sharing a doc with e (not hubs; e itself included, callers drop it).
    fn comen(&self, e: &str) -> std::collections::BTreeSet<String> {
        self.md.get(e).into_iter().flatten().flat_map(|s| self.ms.get(s).into_iter().flatten())
            .filter(|n| is_entity_kind(graph::node_kind(n)) && !is_hub(n)).cloned().collect()
    }

    fn mentioning(&self, e: &str) -> Vec<usize> {
        self.md.get(e).into_iter().flatten().flat_map(|s| self.kd.get(s).into_iter().flatten().copied()).collect()
    }

    /// The facts holding any of these stems, id order (b: the word lanes never scan every fact).
    fn with_stems(&self, stems: &HashSet<String>) -> Vec<&Fact> {
        let ids: std::collections::BTreeSet<usize> =
            stems.iter().flat_map(|s| self.inv.get(s).into_iter().flatten().copied()).collect();
        ids.into_iter().map(|i| &self.rows[i]).collect()
    }

    fn df(&self, s: &str) -> usize {
        self.inv.get(s).map_or(0, Vec::len)
    }
}

type Gen = Option<(u128, u64, [u8; 4])>;

/// The index file's generation: mtime, size and SQLite's file change counter (header bytes 24-27, bumped by every
/// committed write in rollback-journal mode, whichever process or connection made it). Twin: python _gen.
fn generation(p: &Path) -> Gen {
    use std::io::Read;
    let m = std::fs::metadata(p).ok()?;
    let t = m.modified().ok()?.duration_since(std::time::UNIX_EPOCH).ok()?.as_nanos();
    let mut h = [0u8; 28];
    std::fs::File::open(p).ok()?.read_exact(&mut h).ok()?;
    Some((t, m.len(), [h[24], h[25], h[26], h[27]]))
}

static SESS: std::sync::OnceLock<std::sync::Mutex<HashMap<PathBuf, (Gen, std::sync::Arc<Graph>)>>> =
    std::sync::OnceLock::new();

/// The in-memory graph of this index generation (loaded on first use after any write). Twin: python _graph.
pub(crate) fn graph(game_dir: &Path) -> rusqlite::Result<std::sync::Arc<Graph>> {
    let p = db_path(game_dir);
    let gen = generation(&p);
    let mut m = SESS.get_or_init(Default::default).lock().unwrap_or_else(|e| e.into_inner());
    if let Some((g, gr)) = m.get(&p) {
        if gen.is_some() && *g == gen { return Ok(gr.clone()); }
    }
    let gr = std::sync::Arc::new(Graph::load(&connect(game_dir)?)?);
    m.insert(p, (gen, gr.clone()));
    Ok(gr)
}

fn denied_of(g: &Graph) -> &Vec<String> {
    g.denied.get_or_init(|| {
        let s: std::collections::BTreeSet<String> = g.rows.iter()
            .filter(|k| !k.ok(DEFAULT_ALLOWED, None))
            .filter_map(|k| k.label.clone().filter(|l| !l.is_empty())).collect();
        s.into_iter().collect()
    })
}

/// Labels of every committed fact recall's class filter denies (gm-secret, actor-known, unclassed): the MEMORY scene
/// snippets never quote a sentence holding one (memory::scenes). Sorted, deduped, once per index generation. Twin:
/// python denied_facts.
pub(crate) fn denied_facts(game_dir: &Path) -> rusqlite::Result<Vec<String>> {
    let g = graph(game_dir)?;
    Ok(denied_of(&g).clone())
}

/// denied_facts as memory::scenes matches them (" " + wordread::toks joined), tokenised once per index generation
/// (fts-traversal-2026-12.md j). Twin: python denied_tokens.
pub(crate) fn denied_tokens(game_dir: &Path) -> rusqlite::Result<Vec<String>> {
    let g = graph(game_dir)?;
    Ok(g.denied_toks.get_or_init(|| denied_of(&g).iter()
        .map(|d| format!(" {}", crate::art::wordread::toks(d).join(" "))).collect()).clone())
}

/// {turn: indexed text} of those turns (one file per turn; by path order the last wins). Twin: python turn_bodies.
pub(crate) fn turn_bodies(game_dir: &Path, turns: &[i64]) -> rusqlite::Result<HashMap<i64, String>> {
    if turns.is_empty() { return Ok(HashMap::new()); }
    let con = connect(game_dir)?;
    let sql = format!("SELECT turn, body FROM docs WHERE turn IN ({}) ORDER BY path", vec!["?"; turns.len()].join(","));
    let mut st = con.prepare(&sql)?;
    let rows = st.query_map(rusqlite::params_from_iter(turns.iter()), |r| Ok((r.get::<_, i64>(0)?, r.get::<_, String>(1)?)))?;
    rows.collect()
}

/// Word turns first, then the people route, each turn once: an equal mix let recent turns naming the same cast push the
/// old answer out in long games (benchmarks/README.md test 4). Twin: python recall's `fused`.
fn words_first(words: &[i64], people: &[i64]) -> Vec<i64> {
    let mut seen = std::collections::HashSet::new();
    words.iter().chain(people).copied().filter(|t| seen.insert(*t)).collect()
}

/// recall-upgrades.md: expansion terms / ids taken (Director `recall` or code), FTS terms in one OR query.
pub(crate) const EXPAND_MAX: usize = 8;
const OR_MAX: usize = 24;

/// recall's FTS query: the content words (wordread::tokenize), deduped, quoted, OR-joined, capped. Twin: or_query.
/// ponytail: a 5-letter prefix stands in for porter; a real stemmer if matches pick badly. Twin: python _stems.
pub(crate) fn stems(text: &str) -> HashSet<String> {
    crate::art::wordread::tokenize(text).into_iter().map(|w| w.chars().take(5).collect()).collect()
}

/// edges.stems as stored at index time: stems(label) sorted, space-joined. Twin: python _reindex_file.
fn stem_key(label: &str) -> String {
    let mut v: Vec<String> = stems(label).into_iter().collect();
    v.sort();
    v.join(" ")
}

/// A knows row's stored stems back as a set (= stems(label)). Twin: python _fs.
fn stored(s: Option<String>) -> HashSet<String> {
    s.unwrap_or_default().split(' ').filter(|w| !w.is_empty()).map(str::to_string).collect()
}

pub(crate) fn or_query(text: &str) -> String {
    let mut seen: Vec<String> = Vec::new();
    for t in crate::art::wordread::tokenize(text) {
        if !seen.contains(&t) {
            seen.push(t);
        }
    }
    seen.iter().take(OR_MAX).map(|t| format!("\"{t}\"")).collect::<Vec<_>>().join(" OR ")
}

/// App mode's code-side query expansion: the present cast's ids, capped at EXPAND_MAX (recall adds every seed's
/// surface forms itself; the place's ancestors measured -15 points and were dropped). Twin: python expand_terms.
pub(crate) fn expand_terms(game_dir: &Path, present: &[String]) -> Vec<String> {
    let al = graph::load_aliases(game_dir);
    let mut out: Vec<String> = graph::extract_entities(&present.join(" ; "), &al).into_iter()
        .filter(|e| e != "@protagonist").collect();
    out.truncate(EXPAND_MAX);
    out
}

/// Fused retrieval: FTS keyword seed -> graph expand -> turns, word hits first, plus the
/// class-filtered who-knows subgraph. gm-secret never survives the filter. READ-ONLY.
#[allow(clippy::too_many_arguments)]
pub fn recall(game_dir: &Path, query: &str, limit: i64, hops: i64, allowed: &[&str],
              actor: Option<&str>, known_limit: usize, max_reached: usize) -> rusqlite::Result<Recall> {
    recall_x(game_dir, query, limit, hops, allowed, actor, known_limit, max_reached, &[])
}

// best-first traversal (retrieval-precision.md part B). Integer scores; a node's score = 4 x stems it shares with the
// terms + its route's weight + half its parent's score. Twin: python BF_W & co.
const W_NAMED: i64 = 8;
const W_HIT: i64 = 4;
const W_HERO: i64 = 0;
const W_HELD: i64 = 3;
const W_SOCIAL: i64 = 2;
const W_MENTION: i64 = 1;
const W_COMENTION: i64 = 1;
const BF_BUDGET: usize = 48; // nodes popped (entities and facts)
const BF_DEPTH: i64 = 2; // entity hops from a seed
const BF_HITS: usize = 3; // top fused turns whose entities become seeds

/// Facts in pop order of a best-first walk from the seeds: pop the best node; an entity pushes its own facts (held),
/// the facts that mention it (not through a hub), its social neighbours and (not a hub) its co-mentioned entities, up to
/// BF_DEPTH hops. Ties: score, then newer turn, then key, then shallower. A fact failing the class filter is never
/// pushed, whichever route reached it; nor is one sharing no stem with the terms, unless a named / present seed holds
/// it (scores inherit, so without this a named seed's neighbours' unrelated facts flooded in). An entity pushes only its
/// best BF_BUDGET unseen facts (fts-traversal-2026-12.md x: at most BF_BUDGET pops in all, so the rest could never pop;
/// exact). Twin: python _best_first.
#[allow(clippy::too_many_arguments)]
fn best_first(g: &Graph, aliases: &Aliases, seeds: &std::collections::BTreeSet<String>,
              hit_seeds: &std::collections::BTreeSet<String>, terms: &HashSet<String>, allowed: &[&str],
              actor: Option<&str>) -> Vec<Known> {
    use std::cmp::Reverse;
    use std::collections::BinaryHeap;
    let mut forms: HashMap<String, HashSet<String>> = HashMap::new();
    for (a, i) in &aliases.names {
        forms.entry(i.clone()).or_default().extend(stems(a));
    }
    let ename = |e: &str| -> i64 {
        let mut s = stems(e);
        if let Some(f) = forms.get(e) { s.extend(f.iter().cloned()); }
        4 * s.intersection(terms).count() as i64
    };
    // max-heap on (score, newer turn), then the smaller key, then the shallower depth, then push order (same node)
    type Item = (i64, i64, Reverse<String>, Reverse<i64>, Reverse<u64>);
    let mut heap: BinaryHeap<Item> = BinaryHeap::new();
    let mut data: HashMap<u64, Option<Known>> = HashMap::new(); // tick -> fact (None = entity at that key/depth)
    let mut tick = 0u64;
    let mut push = |heap: &mut BinaryHeap<Item>, data: &mut HashMap<u64, Option<Known>>, score: i64, turn: i64,
                    key: String, depth: i64, item: Option<Known>| {
        heap.push((score, turn, Reverse(key), Reverse(depth), Reverse(tick)));
        data.insert(tick, item);
        tick += 1;
    };
    let mut all: std::collections::BTreeSet<String> = seeds.union(hit_seeds).cloned().collect();
    all.insert("@protagonist".into());
    for e in &all {
        let base = if e == "@protagonist" { W_HERO } else if seeds.contains(e) { W_NAMED } else { W_HIT };
        push(&mut heap, &mut data, ename(e) + base, 0, format!("e:{e}"), 0, None);
    }
    let mut seen: HashSet<String> = HashSet::new();
    let mut out: Vec<Known> = Vec::new();
    let mut pops = 0usize;
    while pops < BF_BUDGET {
        let Some((sc, _, Reverse(key), Reverse(depth), Reverse(t))) = heap.pop() else { break };
        if !seen.insert(key.clone()) { continue; }
        pops += 1;
        if let Some(Some(k)) = data.remove(&t) { out.push(k); continue; }
        let e = key[2..].to_string();
        let mut facts: Vec<(i64, bool, usize)> =
            g.kn.get(&e).into_iter().flatten().map(|&i| (W_HELD, true, i)).collect();
        if !is_hub(&e) {
            facts.extend(g.mentioning(&e).into_iter().map(|i| (W_MENTION, false, i)));
        }
        let mut cand: Vec<(i64, i64, String, usize)> = Vec::new();
        for (w, held, i) in facts {
            let f = &g.rows[i];
            if !f.ok(allowed, actor) { continue; }
            let m = f.fs.intersection(terms).count() as i64;
            let fk = format!("f:{} {}", f.src, f.dst);
            if (m > 0 || (held && seeds.contains(&e))) && !seen.contains(&fk) {
                cand.push((4 * m + w + sc.div_euclid(2), f.turn.unwrap_or(0), fk, i));
            }
        }
        // stable = the heap's order (push order breaks the last tie); first per key = the push that would pop
        cand.sort_by(|a, b| b.0.cmp(&a.0).then(b.1.cmp(&a.1)).then_with(|| a.2.cmp(&b.2)));
        let mut kept: HashSet<String> = HashSet::new();
        for (score, turn, fk, i) in cand {
            if kept.len() >= BF_BUDGET { break; }
            if kept.insert(fk.clone()) {
                push(&mut heap, &mut data, score, turn, fk, 0, Some(g.rows[i].known()));
            }
        }
        if depth >= BF_DEPTH { continue; }
        let mut nb: Vec<(i64, String)> = g.social(&e).into_iter().map(|n| (W_SOCIAL, n)).collect();
        if !is_hub(&e) {
            nb.extend(g.comen(&e).into_iter().map(|n| (W_COMENTION, n)));
        }
        for (w, n) in nb {
            let k = format!("e:{n}");
            if n != e && !seen.contains(&k) {
                push(&mut heap, &mut data, ename(&n) + w + sc.div_euclid(2), 0, k, depth + 1, None);
            }
        }
    }
    out
}

/// MEMORY's fact rules (retrieval-precision.md); the default is all off, so /recall is unchanged. terms = the stems of
/// the move + the Director's recall words. floor: graph-route facts sharing a term go first, and one whose holder is no
/// seed (neither present nor named) that shares none is dropped. seeds_only: graph-route facts come from the seeds'
/// rows, not every reached holder. Weights (common > 0): a stem in more than 1/common of all facts weighs 1, any other
/// 2; rare applies them to the word match. hero: fill Recall::hero (MEMORY reserves slots for it). Twin: python recall.
#[derive(Default)]
pub struct Rules {
    pub terms: HashSet<String>,
    pub floor: bool,
    pub seeds_only: bool,
    pub common: usize,
    pub rare: bool,
    pub hero: bool,
    /// part B: the graph route is the best-first walk (seeds + the top fused turns' entities + the hero)
    pub best_first: bool,
}

/// recall + `expand` (recall-upgrades.md): up to EXPAND_MAX extra terms / entity ids (the Director's `recall`, or
/// expand_terms): ids join the seeds, words join the FTS query; every seed's surface forms (names, LINKS.md aliases)
/// join the FTS query too. Twin: python recall(expand=).
#[allow(clippy::too_many_arguments)]
pub fn recall_x(game_dir: &Path, query: &str, limit: i64, hops: i64, allowed: &[&str],
                actor: Option<&str>, known_limit: usize, max_reached: usize, expand: &[String]) -> rusqlite::Result<Recall> {
    recall_r(game_dir, query, limit, hops, allowed, actor, known_limit, max_reached, expand, &Rules::default())
}

/// recall_x + MEMORY's fact rules. Twin: python recall(terms=, floor=, seeds_only=, common=, rare=, hero=).
#[allow(clippy::too_many_arguments)]
pub fn recall_r(game_dir: &Path, query: &str, limit: i64, hops: i64, allowed: &[&str], actor: Option<&str>,
                known_limit: usize, max_reached: usize, expand: &[String], rules: &Rules) -> rusqlite::Result<Recall> {
    let aliases = graph::load_aliases(game_dir);
    // seeds = entities the QUERY names + expansion ids, minus the PC; a named place is a seed, never a pivot.
    let mut words: Vec<String> = Vec::new();
    let mut ents = graph::extract_entities(query, &aliases);
    for t in expand.iter().take(EXPAND_MAX) {
        let t = t.split_whitespace().collect::<Vec<_>>().join(" ");
        if let Some(id) = graph::link_id(&t) {
            ents.push(graph::canon_id(&id, &aliases));
        } else if !t.is_empty() {
            ents.extend(graph::extract_entities(&t, &aliases));
            words.push(t);
        }
    }
    let seeds: std::collections::BTreeSet<String> = ents.into_iter()
        .filter(|e| is_entity_kind(graph::node_kind(e)) && e != "@protagonist")
        .collect();
    let mut forms: Vec<&String> = aliases.names.iter().filter(|(_, i)| seeds.contains(i)).map(|(a, _)| a).collect();
    forms.sort();
    words.extend(forms.into_iter().cloned());
    let q = or_query(&format!("{query} {}", words.join(" ")));
    let hits = if q.is_empty() { Vec::new() } else { search(game_dir, &q, limit * 2)? };
    // the graph walks run on the in-memory graph (fts-traversal-2026-12.md); only the text search is SQL
    let g = graph(game_dir)?;

    let mut reached = seeds.clone();
    let mut frontier: Vec<String> = seeds.iter().cloned().collect();
    for _ in 0..hops.max(0) {
        let mut nxt: std::collections::BTreeSet<String> = Default::default();
        for n in &frontier {
            nxt.extend(g.social(n));
            if !is_hub(n) { nxt.extend(g.comen(n)); }
        }
        let new: Vec<String> = nxt.into_iter().filter(|x| !reached.contains(x)).collect();
        for x in &new { reached.insert(x.clone()); }
        frontier = new;
        if reached.len() >= max_reached || frontier.is_empty() { break; }
    }

    let rl: Vec<String> = reached.iter().cloned().collect();
    let mut graph_turns: Vec<i64> = Vec::new();
    let mut known: Vec<Known> = Vec::new();
    let mut known_total = 0usize;
    let mut relationships: Vec<RelRow> = Vec::new();
    if !rl.is_empty() {
        // graph-ranked turns: # distinct reached entities each turn mentions, most then newest
        let mut c: HashMap<i64, usize> = HashMap::new();
        for e in &rl {
            for t in g.turns.get(e).into_iter().flatten() { *c.entry(*t).or_default() += 1; }
        }
        let mut gt: Vec<(i64, usize)> = c.into_iter().collect();
        gt.sort_by(|a, b| b.1.cmp(&a.1).then(b.0.cmp(&a.0)));
        graph_turns = gt.into_iter().map(|(t, _)| t).collect();
        // who-knows subgraph: class-filter, then rank (queried cast first, recent first), cap.
        let mut kr: Vec<&Fact> = rl.iter().flat_map(|e| g.kn.get(e).into_iter().flatten().map(|&i| &g.rows[i])).collect();
        let hits_terms = |fs: &HashSet<String>| !rules.floor || fs.iter().any(|s| rules.terms.contains(s));
        kr.retain(|k| k.ok(allowed, actor)
            && (!rules.seeds_only || seeds.contains(&k.src))
            && (seeds.contains(&k.src) || hits_terms(&k.fs)));
        known_total = kr.len();
        kr.sort_by_cached_key(|k| (if hits_terms(&k.fs) { 0 } else { 1 }, if seeds.contains(&k.src) { 0 } else { 1 },
                                   -k.turn.unwrap_or(0), k.src.clone()));
        kr.truncate(known_limit);
        known = kr.into_iter().map(Fact::known).collect();
        let mut rs: Vec<&(String, String, Option<String>, Option<i64>)> = rl.iter()
            .flat_map(|e| g.rel.get(e).into_iter().flatten()).filter(|r| reached.contains(&r.1)).collect();
        rs.sort_by(|a, b| a.0.cmp(&b.0).then_with(|| a.1.cmp(&b.1))); // stable: edge-id order within a pair
        relationships = rs.into_iter().map(|(f, t, a, tn)| RelRow { from: f.clone(), to: t.clone(), attrs: a.clone(),
                                                                    turn: *tn }).collect();
    }

    let fts_turns: Vec<i64> = hits.iter().filter_map(|h| h.turn).take(limit.max(0) as usize).collect();
    let fused = words_first(&fts_turns, &graph_turns);
    if rules.best_first {
        let hit_seeds: std::collections::BTreeSet<String> = fused.iter().take(BF_HITS)
            .flat_map(|t| g.ms.get(&format!("turn:{t:04}")).into_iter().flatten())
            .filter(|d| is_entity_kind(graph::node_kind(d))).cloned().collect();
        let bf = best_first(&g, &aliases, &seeds, &hit_seeds, &rules.terms, allowed, actor);
        // the named / present cast's own facts first (stable), the rest in pop order: without it one present
        // character's fact lost its line to walk facts on the replay (retrieval-precision.md part B). Twin: python.
        let (mut bf, rest): (Vec<Known>, Vec<Known>) = bf.into_iter().partition(|k| seeds.contains(&k.holder));
        bf.extend(rest);
        known_total = bf.len();
        bf.truncate(known_limit);
        known = bf;
    }

    // word match: facts sharing >= 2 query words (1 for a one-word query) first, most shared then newest. Reaches a
    // lore name no entity carries and the hero's own facts (@protagonist is never a seed). Only the facts holding a
    // query / term stem can match: the inverted index hands exactly those over (b). Twin: python recall.
    let qs = stems(query);
    let rows: Vec<&Fact> = if !qs.is_empty() || (rules.hero && !rules.terms.is_empty()) {
        g.with_stems(&qs.union(&rules.terms).cloned().collect())
    } else { Vec::new() };
    // rare-word weights (integers only, so both apps agree): df = facts holding the stem, of all facts; a stem in more
    // than 1/common of them is "common" and weighs 1, any other 2. Only the query's / terms' stems are counted.
    let common: HashSet<String> = if rules.common == 0 { HashSet::new() } else {
        qs.union(&rules.terms).filter(|s| g.df(s) * rules.common > g.rows.len()).cloned().collect()
    };
    let weight = |s: &String| if common.contains(s) { 1usize } else { 2 };
    let mut hero: Vec<Known> = Vec::new();
    if rules.hero && !rules.terms.is_empty() { // the hero lane: one shared term that is not common is enough
        let mut hl: Vec<(usize, &Fact)> = rows.iter().filter_map(|k| {
            let sh: Vec<&String> = rules.terms.intersection(&k.fs).collect();
            (k.src == "@protagonist" && sh.iter().any(|s| !common.contains(*s))
                && k.ok(allowed, actor)).then(|| (sh.into_iter().map(weight).sum(), *k))
        }).collect();
        let fact = |k: &Fact| k.label.clone().unwrap_or_default();
        hl.sort_by(|(na, a), (nb, b)| nb.cmp(na).then(b.turn.unwrap_or(0).cmp(&a.turn.unwrap_or(0)))
            .then_with(|| fact(a).cmp(&fact(b)))
            .then_with(|| a.cls.clone().unwrap_or_default().cmp(&b.cls.clone().unwrap_or_default())));
        hero = hl.into_iter().take(known_limit).map(|(_, k)| k.known()).collect();
    }
    if !qs.is_empty() {
        let need = 2 * qs.len().min(2); // in weight units: a plain shared stem weighs 2
        let have: HashSet<(String, String)> = known.iter().map(|k| (k.holder.clone(), k.fact.clone())).collect();
        let mut wr: Vec<(usize, Known)> = rows.into_iter()
            .filter_map(|f| {
                let n: usize = qs.intersection(&f.fs).map(|s| if rules.rare { weight(s) } else { 2 }).sum();
                let k = f.known();
                (n >= need && !have.contains(&(k.holder.clone(), k.fact.clone())) && f.ok(allowed, actor))
                    .then_some((n, k))
            }).collect();
        wr.sort_by(|(na, a), (nb, b)| nb.cmp(na).then(b.turn.unwrap_or(0).cmp(&a.turn.unwrap_or(0)))
            .then_with(|| a.holder.cmp(&b.holder)).then_with(|| a.fact.cmp(&b.fact))
            .then_with(|| a.class.clone().unwrap_or_default().cmp(&b.class.clone().unwrap_or_default())));
        known_total += wr.len();
        let mut merged: Vec<Known> = wr.into_iter().map(|(_, k)| k).collect();
        merged.extend(known);
        merged.truncate(known_limit);
        known = merged;
    }

    let snippet: HashMap<i64, String> =
        hits.iter().filter_map(|h| h.turn.map(|t| (t, h.snippet.clone()))).collect();
    let turns = fused.into_iter()
        .map(|t| RecallTurn { turn: t, snippet: snippet.get(&t).cloned().unwrap_or_default() })
        .collect();

    Ok(Recall {
        query: query.to_string(),
        seeds: seeds.into_iter().collect(),
        reached: rl,
        turns, known, hero, known_total, relationships,
    })
}

pub fn format_recall(rc: &Recall) -> String {
    let mut lines = vec![format!(
        "recall \"{}\"  seeds={:?} reached={}", rc.query, rc.seeds, rc.reached.len()), String::new()];
    lines.push("turns:".into());
    for t in rc.turns.iter().take(10) {
        let s = if t.snippet.is_empty() { String::new() } else { format!("  {}", t.snippet) };
        lines.push(format!("  [T{:04}]{s}", t.turn));
    }
    if !rc.known.is_empty() {
        lines.push(format!("\nknown ({} of {} in scope):", rc.known.len(), rc.known_total));
        for k in &rc.known {
            lines.push(format!("  {} :: {}", k.holder, k.fact));
        }
    }
    if !rc.relationships.is_empty() {
        lines.push("\nrelationships:".into());
        for r in &rc.relationships {
            lines.push(format!("  {} -> {}", r.from, r.to));
        }
    }
    lines.join("\n")
}

pub fn format_neighbors(nb: &Neighbors) -> String {
    let mut lines = vec![format!("{} ({})", nb.node, nb.kind), String::new()];
    if !nb.social_out.is_empty() {
        lines.push("social out:".into());
        for e in &nb.social_out { lines.push(format!("  -> {}", e.other)); }
    }
    if !nb.social_in.is_empty() {
        lines.push("social in:".into());
        for e in &nb.social_in { lines.push(format!("  <- {}", e.other)); }
    }
    if !nb.knows.is_empty() {
        lines.push(format!("knows ({}):", nb.knows.len()));
        for (fact, _t) in nb.knows.iter().take(10) { lines.push(format!("  {fact}")); }
    }
    if !nb.comention.is_empty() {
        lines.push("co-mentioned with:".into());
        lines.push(format!("  {}", nb.comention.join(", ")));
    }
    lines.join("\n")
}

pub fn format_search(query: &str, hits: &[Hit]) -> String {
    if hits.is_empty() {
        return format!("No hits for \"{query}\".");
    }
    let mut lines = vec![format!("{} hit(s) for \"{}\"  (backend: fts5)", hits.len(), query), String::new()];
    for h in hits {
        let tag = match h.turn {
            Some(t) if t > 0 => format!("[T{t:04}] "),
            _ => String::new(),
        };
        lines.push(format!("{tag}{}", h.path));
        if !h.snippet.is_empty() {
            lines.push(format!("    {}", h.snippet));
        }
    }
    lines.join("\n")
}

// ---------------------------------------------------------------------------
// looks queries (schema v3): how an entity looks, for the apps' art.
// Not called by the UI yet (wiring comes later), hence allow(dead_code).
// ---------------------------------------------------------------------------

const LOOK_COLS: &str = "id, kind, place_kind, words, faction, parent, label, src, file, text";

fn look_row(r: &rusqlite::Row) -> rusqlite::Result<looks::Look> {
    Ok(looks::Look {
        id: r.get(0)?, kind: r.get(1)?, place_kind: r.get(2)?, words: r.get(3)?, faction: r.get(4)?,
        parent: r.get(5)?, label: r.get(6)?, src: r.get(7)?, file: r.get(8)?, text: r.get(9)?,
    })
}

/// The looks row for an id, or None. '@player'/'hero' mean the protagonist; '@slug' also
/// tries 'npc:slug'.
#[allow(dead_code)]
pub(crate) fn look_for(game_dir: &Path, node: &str) -> rusqlite::Result<Option<looks::Look>> {
    let node = node.trim();
    let mut cands = vec![node.to_string()];
    if node == "@player" || node == "hero" {
        cands.push("@protagonist".to_string());
    } else if let Some(slug) = node.strip_prefix('@') {
        cands.push(format!("npc:{slug}"));
    }
    let con = connect(game_dir)?;
    let sql = format!("SELECT {LOOK_COLS} FROM looks WHERE id = ?1");
    for c in cands {
        let r = con.query_row(&sql, params![c], look_row).optional()?;
        if r.is_some() {
            return Ok(r);
        }
    }
    Ok(None)
}

/// Member faction of an npc / owning faction of a place, or None.
#[allow(dead_code)]
pub(crate) fn faction_of(game_dir: &Path, node: &str) -> rusqlite::Result<Option<String>> {
    Ok(look_for(game_dir, node)?.and_then(|r| r.faction))
}

/// Resolve a STATE `position` text to the best known place id, or None
/// (rules: looks::resolve_place).
#[allow(dead_code)]
pub(crate) fn place_for_position(game_dir: &Path, position_text: &str) -> rusqlite::Result<Option<String>> {
    let places: Vec<(String, String)> = {
        let con = connect(game_dir)?;
        let mut stmt = con.prepare(
            "SELECT id, COALESCE(label, '') FROM looks WHERE kind='place' ORDER BY id")?;
        let rows = stmt.query_map([], |r| Ok((r.get(0)?, r.get(1)?)))?;
        rows.collect::<rusqlite::Result<_>>()?
    };
    Ok(looks::resolve_place(&places, position_text))
}

#[allow(dead_code)]
pub(crate) struct LooksSummary {
    pub rows: i64,
    pub by_kind: Vec<(String, i64)>,
    pub by_src: Vec<(String, i64)>,
    pub places_with_kind: i64,
    pub places_with_parent: i64,
    pub places_with_owner: i64,
    pub factions_with_seat: i64,
    pub npcs_with_faction: i64,
    pub empty_words: i64,
}

/// Counts for the looks table: rows per kind, look vs prose, inferred kinds, seats, members.
#[allow(dead_code)]
pub(crate) fn looks_summary(game_dir: &Path) -> rusqlite::Result<LooksSummary> {
    let con = connect(game_dir)?;
    let one = |q: &str| -> rusqlite::Result<i64> { con.query_row(q, [], |r| r.get(0)) };
    let group = |col: &str| -> rusqlite::Result<Vec<(String, i64)>> {
        let mut stmt = con.prepare(&format!("SELECT {col}, COUNT(*) FROM looks GROUP BY {col} ORDER BY {col}"))?;
        let rows = stmt.query_map([], |r| Ok((r.get(0)?, r.get(1)?)))?;
        rows.collect()
    };
    Ok(LooksSummary {
        rows: one("SELECT COUNT(*) FROM looks")?,
        by_kind: group("kind")?,
        by_src: group("src")?,
        places_with_kind: one("SELECT COUNT(*) FROM looks WHERE kind='place' AND place_kind IS NOT NULL")?,
        places_with_parent: one("SELECT COUNT(*) FROM looks WHERE kind='place' AND parent IS NOT NULL")?,
        places_with_owner: one("SELECT COUNT(*) FROM looks WHERE kind='place' AND faction IS NOT NULL")?,
        factions_with_seat: one("SELECT COUNT(*) FROM looks WHERE kind='faction' AND parent IS NOT NULL")?,
        npcs_with_faction: one("SELECT COUNT(*) FROM looks WHERE kind='npc' AND faction IS NOT NULL")?,
        empty_words: one("SELECT COUNT(*) FROM looks WHERE words = ''")?,
    })
}

#[allow(dead_code)]
pub(crate) fn format_looks_summary(s: &LooksSummary) -> String {
    let kv = |v: &[(String, i64)]| v.iter().map(|(k, n)| format!("{k}={n}")).collect::<Vec<_>>().join(" ");
    format!(
        "looks: {} rows  [{}]  src[{}]\n  places: kind {}, parent {}, owner {}\n  \
         factions with seat: {}\n  npcs with faction: {}\n  rows with no words: {}",
        s.rows, kv(&s.by_kind), kv(&s.by_src), s.places_with_kind, s.places_with_parent,
        s.places_with_owner, s.factions_with_seat, s.npcs_with_faction, s.empty_words
    )
}

/// Every looks row as a tab-separated line, id-sorted (NULL -> \N). Same text as the Python
/// dump_looks — diffing the two is the cross-language byte-identity check.
#[allow(dead_code)]
pub(crate) fn dump_looks(game_dir: &Path) -> rusqlite::Result<String> {
    // dump_table's lines without the table name (cells escaped: looks.text holds LF)
    Ok(dump_table(game_dir, "looks")?.lines().map(|l| format!("{}\n", &l["looks\t".len()..])).collect())
}

/// Every table, every column that is a function of the save (files.mtime is the one that is
/// not). Row ids are included: a fresh rebuild must also insert in the same order.
#[allow(dead_code)]
const DUMP_TABLES: &[(&str, &str)] = &[
    ("meta", "SELECT k, v FROM meta ORDER BY k"),
    ("files", "SELECT path, size, sha256 FROM files ORDER BY path"),
    ("docs", "SELECT id, path, turn, body FROM docs ORDER BY id"),
    ("edges", "SELECT id, src, dst, type, turn, cls, attrs, label, file, stems FROM edges ORDER BY id"),
    ("nodes", "SELECT id, kind, label FROM nodes ORDER BY id"),
    ("looks", "SELECT id, kind, place_kind, words, faction, parent, label, src, file, text FROM looks ORDER BY id"),
];

/// One table as `table<TAB>cell<TAB>cell` lines (NULL -> \N; backslash, TAB, LF, CR escaped).
/// Same text as the Python dump_table: THE cross-language byte-identity check.
#[allow(dead_code)]
pub(crate) fn dump_table(game_dir: &Path, table: &str) -> rusqlite::Result<String> {
    use rusqlite::types::ValueRef;
    let sql = DUMP_TABLES.iter().find(|(t, _)| *t == table).map(|(_, q)| *q)
        .ok_or(rusqlite::Error::InvalidQuery)?;
    let con = connect(game_dir)?;
    let mut stmt = con.prepare(sql)?;
    let n = stmt.column_count();
    let mut out = String::new();
    let mut rows = stmt.query([])?;
    while let Some(r) = rows.next()? {
        out.push_str(table);
        for i in 0..n {
            out.push('\t');
            match r.get_ref(i)? {
                ValueRef::Null => out.push_str("\\N"),
                ValueRef::Integer(v) => out.push_str(&v.to_string()),
                ValueRef::Real(v) => out.push_str(&v.to_string()),
                ValueRef::Text(b) | ValueRef::Blob(b) => {
                    for c in String::from_utf8_lossy(b).chars() {
                        match c {
                            '\\' => out.push_str("\\\\"),
                            '\t' => out.push_str("\\t"),
                            '\n' => out.push_str("\\n"),
                            '\r' => out.push_str("\\r"),
                            c => out.push(c),
                        }
                    }
                }
            }
        }
        out.push('\n');
    }
    Ok(out)
}

#[allow(dead_code)]
pub(crate) fn dump_all(game_dir: &Path) -> rusqlite::Result<String> {
    let mut out = String::new();
    for (t, _) in DUMP_TABLES {
        out.push_str(&dump_table(game_dir, t)?);
    }
    Ok(out)
}

/// `table<TAB>rows<TAB>sha256` per table, then an `all` line over the whole dump.
#[allow(dead_code)]
pub(crate) fn dump_hashes(game_dir: &Path) -> rusqlite::Result<String> {
    let mut out = String::new();
    let mut whole = Sha256::new();
    for (t, _) in DUMP_TABLES {
        let d = dump_table(game_dir, t)?;
        whole.update(d.as_bytes());
        out.push_str(&format!("{t}\t{}\t{}\n", d.matches('\n').count(), sha256(d.as_bytes())));
    }
    out.push_str(&format!("all\t-\t{}\n", hex::encode(whole.finalize())));
    Ok(out)
}

// ===========================================================================
// tests (mirror python/rpgtui/memory/ftsindex.py demo())
// ===========================================================================
#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::atomic::{AtomicU32, Ordering};

    fn tmp() -> PathBuf {
        static N: AtomicU32 = AtomicU32::new(0);
        let n = N.fetch_add(1, Ordering::SeqCst);
        let p = std::env::temp_dir().join(format!("rpg-fts-{}-{}", std::process::id(), n));
        let _ = std::fs::remove_dir_all(&p);
        std::fs::create_dir_all(&p).unwrap();
        p
    }
    fn w(dir: &Path, name: &str, body: &str) {
        let p = dir.join(name);
        if let Some(parent) = p.parent() {
            std::fs::create_dir_all(parent).unwrap();
        }
        std::fs::write(p, body).unwrap();
    }
    fn seed(d: &Path) {
        w(d, "TURNS/T0001.md", "# T0001\n\n## Envelope\nposition: nursery\n\nYou wake in a cold stone cell. A raven watches from the sill.\n");
        w(d, "TURNS/T0002.md", "# T0002\n\nThe gatekeeper demands a password before the portcullis rises.\n");
        w(d, "STATE.md", "save_revision: 2\nlast_turn: 0002\n");
        w(d, "KNOWLEDGE.md", "| owner | content | class | turn |\n|---|---|---|---|\n| npc:a | the raven is an omen | actor-known | T0001 |\n");
    }

    // --- index + search finds a known term with the right turn/path ---
    #[test]
    fn search_hits() {
        let d = tmp();
        seed(&d);
        ensure_index(&d).unwrap();
        let hits = search(&d, "raven", 8).unwrap();
        assert!(!hits.is_empty(), "raven found");
        let turns: HashSet<Option<i64>> = hits.iter().map(|h| h.turn).collect();
        let paths: HashSet<&str> = hits.iter().map(|h| h.path.as_str()).collect();
        assert!(turns.contains(&Some(1)), "raven in T0001: {turns:?}");
        assert!(paths.contains("TURNS/T0001.md"), "raven cites turn path: {paths:?}");
        assert!(paths.contains("KNOWLEDGE.md"), "raven in KNOWLEDGE: {paths:?}");
        let gk = search(&d, "gatekeeper", 8).unwrap();
        assert_eq!(gk.first().map(|h| h.turn), Some(Some(2)), "gatekeeper in T0002");
    }

    /// Every table, every column (dump_all), so no table can drift unnoticed.
    fn snapshot(d: &Path) -> String {
        dump_all(d).unwrap()
    }

    // --- golden rebuild determinism: snapshot, drop db, rebuild, compare ---
    #[test]
    fn golden_rebuild() {
        let d = tmp();
        seed(&d);
        looks::tests::seed(&d); // the golden contract covers the looks table too
        ensure_index(&d).unwrap();
        let before = snapshot(&d);
        assert_eq!(dump_looks(&d).unwrap().lines().count(), 9, "looks rows present");
        std::fs::remove_file(db_path(&d)).unwrap();
        rebuild(&d).unwrap();
        assert_eq!(snapshot(&d), before, "rebuild is byte-identical (determinism)");
    }

    /// (golden sha256, [(repo-relative path, file bytes)]) from the fixture the Python self-check
    /// reads too (python/rpgtui/data/parity_fixture.txt; mirror of ftsindex.py parity_fixture).
    fn parity_fixture() -> (String, Vec<(String, Vec<u8>)>) {
        let text = include_str!("../../../python/rpgtui/data/parity_fixture.txt");
        let mut golden = String::new();
        let mut files: Vec<(String, Vec<u8>)> = Vec::new();
        let mut cur: Option<(String, bool, Vec<&str>)> = None;
        let flush = |cur: Option<(String, bool, Vec<&str>)>, files: &mut Vec<(String, Vec<u8>)>| {
            if let Some((name, crlf, buf)) = cur {
                let body = buf.join("\n") + "\n";
                files.push((name, if crlf { body.replace('\n', "\r\n") } else { body }.into_bytes()));
            }
        };
        for line in text.trim_end_matches('\n').split('\n') {
            if let Some(head) = line.strip_prefix("=== ") {
                flush(cur.take(), &mut files);
                let mut parts = head.split(' ');
                let name = parts.next().unwrap_or("").to_string();
                cur = Some((name, parts.any(|x| x == "crlf"), Vec::new()));
            } else if let Some(c) = cur.as_mut() {
                c.2.push(line);
            } else if let Some(g) = line.strip_prefix("golden ") {
                golden = g.trim().to_string();
            }
        }
        flush(cur.take(), &mut files);
        (golden, files)
    }

    // --- cross-language golden: the shared fixture must hash to the value Python gets too ---
    #[test]
    fn golden_parity() {
        let d = tmp();
        let (golden, files) = parity_fixture();
        for (name, data) in &files {
            let p = d.join(name);
            std::fs::create_dir_all(p.parent().unwrap()).unwrap();
            std::fs::write(p, data).unwrap();
        }
        ensure_index(&d).unwrap();
        let dump = snapshot(&d);
        std::fs::remove_file(db_path(&d)).unwrap();
        rebuild(&d).unwrap();
        assert_eq!(snapshot(&d), dump, "fixture rebuild is byte-identical");
        let got = sha256(dump.as_bytes());
        assert_eq!(got, golden, "index.db parity: sha256(dump_all) differs from data/parity_fixture.txt. \
            Run `python -m rpgtui.memory.ftsindex`: change the golden line only if it prints the same value.");

        let nb = neighbors(&d, "npc:mira", 40).unwrap();
        let attrs = |v: &[Neighbor], other: &str| v.iter().find(|e| e.other == other).unwrap().attrs.clone();
        assert_eq!(attrs(&nb.social_in, "@protagonist").as_deref(), Some(r#"{"affection":"0","trust":"0.64"}"#));
        assert_eq!(attrs(&nb.social_out, "npc:duke-aldric").as_deref(), Some(r#"{"type:strength":"[material:med]"}"#));
        assert_eq!(attrs(&nb.social_in, "npc:duke-aldric"), None, "no weights -> NULL");
        assert!(attrs(&nb.social_out, "@protagonist").unwrap().contains(r#""event_id":"bond:first-meeting""#));
        let tw = look_for(&d, "tower:007").unwrap().unwrap();
        assert_eq!((tw.kind.as_str(), tw.place_kind.as_deref(), tw.file.as_str()), ("place", Some("tower"), "TOWERS.md"));
        assert_eq!(tw.label.as_deref(), Some("Hammerfall"));
        assert!(tw.words.starts_with("brace collapsing presses"), "{}", tw.words);
        assert_eq!(look_for(&d, "loc:drowned-chapel").unwrap().unwrap().file, "WORLD.md");
        assert_eq!(look_for(&d, "loc:tankard").unwrap().unwrap().file, "GAZETTEER.md", "first source wins");
        assert_eq!(look_for(&d, "house:varn").unwrap().unwrap().kind, "faction");
        assert!(look_for(&d, "item:lantern").unwrap().is_none());
        let sm = crate::core::validate::state_map(&d);
        let pos = crate::core::validate::map_get(&sm, "position").unwrap().to_string();
        assert_eq!(place_for_position(&d, &pos).unwrap().as_deref(), Some("tower:007"), "{pos}");
        // recall-upgrades.md: a LINKS.md phrase seeds its id; the id's turns rank; a stemmed word still matches
        let rc = recall(&d, "who walked the old crossing", 8, 1, DEFAULT_ALLOWED, None, 30, 60).unwrap();
        assert_eq!(rc.seeds, ["loc:old-bridge"]);
        assert_eq!(rc.turns.iter().take(2).map(|t| t.turn).collect::<Vec<_>>(), [3, 2]);
        assert!(!search(&d, "crosses", 8).unwrap().is_empty(), "porter: crosses ~ crossed");
        let ex = ["npc:hooded-stranger".to_string(), "Hammerfall".to_string()];
        assert_eq!(recall_x(&d, "draft", 8, 1, DEFAULT_ALLOWED, None, 30, 60, &ex).unwrap().seeds,
                   ["npc:hooded-stranger", "tower:007"]);
    }

    // --- looks (schema v3): derived rows, helpers, incremental re-derive, rebuild ---
    #[test]
    fn looks_db() {
        let d = tmp();
        w(&d, "TURNS/T0001.md", "# T0001\n\nRain on the canal.\n");
        looks::tests::seed(&d);
        ensure_index(&d).unwrap();
        let s = looks_summary(&d).unwrap();
        let pairs = |v: &[(String, i64)]| v.iter().map(|(k, n)| format!("{k}={n}")).collect::<Vec<_>>().join(" ");
        assert_eq!(pairs(&s.by_kind), "faction=2 hero=1 npc=2 place=3 world=1");
        assert_eq!(pairs(&s.by_src), "look=4 prose=5");
        assert_eq!((s.factions_with_seat, s.npcs_with_faction), (1, 2));
        assert_eq!(look_for(&d, "city:greyhold").unwrap().unwrap().words, "grey granite walls slate roofs");
        assert_eq!(look_for(&d, "@player").unwrap().unwrap().kind, "hero");
        assert_eq!(look_for(&d, "@mira").unwrap().unwrap().id, "npc:mira");
        assert!(look_for(&d, "npc:nobody").unwrap().is_none());
        assert_eq!(faction_of(&d, "npc:mira").unwrap().as_deref(), Some("house:varn"));
        assert_eq!(faction_of(&d, "loc:tankard").unwrap().as_deref(), Some("house:renn"));
        let pos = |t: &str| place_for_position(&d, t).unwrap();
        assert_eq!(pos("location=city:greyhold, posture=standing").as_deref(), Some("city:greyhold"));
        assert_eq!(pos("@tankard, by the fire").as_deref(), Some("loc:tankard"));
        assert_eq!(pos("the north gate of Greyhold").as_deref(), Some("city:greyhold"));
        assert_eq!(pos("the open sea"), None);

        let before = dump_looks(&d).unwrap();
        assert_eq!(ensure_index(&d).unwrap().changed, 0);
        assert_eq!(dump_looks(&d).unwrap(), before, "no-op sync keeps looks");
        // a look: added to a faction re-derives its row
        let fp = d.join("FACTIONS.md");
        let t = std::fs::read_to_string(&fp).unwrap()
            .replace("head: npc:baron-tove", "head: npc:baron-tove | look: green sashes, otter badge");
        std::fs::write(&fp, t).unwrap();
        ensure_index(&d).unwrap();
        let r = look_for(&d, "house:renn").unwrap().unwrap();
        assert_eq!((r.src.as_str(), r.words.as_str()), ("look", "green sashes otter badge"));
        // a removed source file drops its rows, and rows that leaned on it follow
        std::fs::remove_file(d.join("GAZETTEER.md")).unwrap();
        ensure_index(&d).unwrap();
        assert!(look_for(&d, "city:greyhold").unwrap().is_none());
        assert_eq!(look_for(&d, "house:varn").unwrap().unwrap().parent, None, "seat gone with the gazetteer");
        let after = dump_looks(&d).unwrap();
        std::fs::remove_file(db_path(&d)).unwrap();
        rebuild(&d).unwrap();
        assert_eq!(dump_looks(&d).unwrap(), after, "looks rebuild is byte-identical");
    }

    /// Cross-language check on a real save. Point LOOKS_SAVE at a COPY (this writes .cache/):
    ///   cargo test --release real_save_looks -- --ignored --nocapture
    /// then diff .cache/looks.rust.tsv with `python -m rpgtui.memory.ftsindex <copy> --dump`.
    #[test]
    #[ignore]
    fn real_save_looks() {
        let d = PathBuf::from(std::env::var("LOOKS_SAVE").expect("set LOOKS_SAVE to a COPY of a save"));
        rebuild(&d).unwrap();
        println!("{}", format_looks_summary(&looks_summary(&d).unwrap()));
        std::fs::write(d.join(".cache").join("looks.rust.tsv"), dump_looks(&d).unwrap()).unwrap();
        // every table: diff with `python -m rpgtui.memory.ftsindex <copy> --dump-all` / `--hashes`
        std::fs::write(d.join(".cache").join("dump.rust.tsv"), dump_all(&d).unwrap()).unwrap();
        std::fs::write(d.join(".cache").join("hashes.rust.tsv"), dump_hashes(&d).unwrap()).unwrap();
    }

    // --- content-hash authority: same-size edit with manifest mtime+size pinned is re-indexed ---
    #[test]
    fn content_hash_authority() {
        let d = tmp();
        seed(&d);
        ensure_index(&d).unwrap();
        let tp = d.join("TURNS/T0002.md");
        let old = std::fs::read_to_string(&tp).unwrap();
        let new = old.replace("password", "passwerd"); // same byte length
        assert_eq!(new.len(), old.len(), "edit preserves byte size");
        std::fs::write(&tp, &new).unwrap();
        // Pin the manifest's mtime+size to the edited file's so ONLY the sha differs:
        // proves sha256 is the authority (the fast mtime+size filter would say "unchanged").
        let m = std::fs::metadata(&tp).unwrap();
        let mt = m.modified().unwrap().duration_since(std::time::UNIX_EPOCH).unwrap().as_secs_f64();
        {
            let con = Connection::open(db_path(&d)).unwrap();
            con.execute("UPDATE files SET mtime=?1, size=?2 WHERE path='TURNS/T0002.md'", params![mt, m.len() as i64]).unwrap();
        }
        let c = ensure_index(&d).unwrap();
        assert_eq!(c.changed, 1, "content-hash caught same-size/pinned-mtime edit: {c:?}");
        assert!(!search(&d, "passwerd", 8).unwrap().is_empty(), "re-indexed content searchable");
        assert!(search(&d, "password", 8).unwrap().is_empty(), "stale content gone");
    }

    // --- unchanged re-ensure_index writes nothing ---
    #[test]
    fn noop_sync() {
        let d = tmp();
        seed(&d);
        ensure_index(&d).unwrap();
        let c = ensure_index(&d).unwrap();
        assert_eq!((c.added, c.changed, c.removed), (0, 0, 0), "no-op sync writes nothing: {c:?}");
        assert!(c.unchanged > 0, "files accounted as unchanged");
        // a no-change sync commits nothing, so the index generation (and the session graph) stays
        let g0 = generation(&db_path(&d));
        ensure_index(&d).unwrap();
        assert!(g0.is_some() && generation(&db_path(&d)) == g0, "no-op sync keeps the generation");
    }

    // --- removed file drops from index ---
    #[test]
    fn removal_tracked() {
        let d = tmp();
        seed(&d);
        ensure_index(&d).unwrap();
        std::fs::remove_file(d.join("KNOWLEDGE.md")).unwrap();
        let c = ensure_index(&d).unwrap();
        assert_eq!(c.removed, 1, "removal tracked: {c:?}");
        assert!(
            !search(&d, "raven", 8).unwrap().iter().any(|h| h.path == "KNOWLEDGE.md"),
            "deleted file gone from results"
        );
        let s = stats(&d).unwrap();
        assert_eq!(s.docs, s.files, "docs/files aligned: docs={} files={}", s.docs, s.files);
    }

    // --- graph persistence + fused recall + firewall (mirrors the python demo block) ---
    #[test]
    fn graph_recall() {
        let d = tmp();
        w(&d, "TURNS/T0007.md", "# T0007\n\nAt 06:12 npc:elias-renn met @protagonist near tower:003.\n");
        w(&d, "TURNS/T0008.md", "# T0008\n\nnpc:mira-solis watched tower:003 from afar.\n");
        w(&d, "KNOWLEDGE.md",
          "| owner | content | class | turn |\n|---|---|---|---|\n\
           | npc:elias-renn | The raven over tower:003 is an omen. | actor-known | T0007 |\n\
           | @protagonist | The vault key is hidden in tower:003. | gm-secret | T0008 |\n");
        w(&d, "RELATIONSHIPS.md",
          "## Directed social edges\n| source | target | trust | affection | turn |\n\
           |---|---|---|---|---|\n| @protagonist | npc:elias-renn | 0.64 | 0 | T0007 |\n");
        ensure_index(&d).unwrap();

        // neighbors: elias has an inbound social edge + co-mentions tower:003 via T0007
        let nb = neighbors(&d, "npc:elias-renn", 40).unwrap();
        assert!(nb.social_in.iter().any(|e| e.other == "@protagonist"));
        assert!(nb.comention.contains(&"tower:003".to_string()));

        // recall seeded by an id in the query; fused turns come back; gm-secret stays denied
        let rc = recall(&d, "tower:003 omen", 6, 1, DEFAULT_ALLOWED, None, 30, 60).unwrap();
        assert!(rc.seeds.contains(&"tower:003".to_string()), "{:?}", rc.seeds);
        assert!(rc.turns.iter().any(|t| t.turn == 7), "T0007 fused in");
        assert!(!rc.known.iter().any(|k| k.fact.to_lowercase().contains("vault key")),
                "gm-secret vault-key denied");
        // actor-known omen fact surfaces for its holder
        let rc3 = recall(&d, "npc:elias-renn", 6, 1, DEFAULT_ALLOWED, Some("npc:elias-renn"), 30, 60).unwrap();
        assert!(rc3.known.iter().any(|k| k.fact.to_lowercase().contains("omen")), "{:?}",
                rc3.known.iter().map(|k| &k.fact).collect::<Vec<_>>());

        // golden rebuild covers the graph too
        let before = snapshot(&d);
        std::fs::remove_file(db_path(&d)).unwrap();
        rebuild(&d).unwrap();
        assert_eq!(snapshot(&d), before, "graph rebuild is byte-identical");
    }

    /// tests/live/research/fts/ship_check.py's Rust side: gather + recall per scripted move on every save of
    /// LB_SHIP_IN (moves.json), written to LB_SHIP_OUT; then gather timings. Run by hand (ignored).
    /// A long game: the old turn holding the words outranks 60 newer turns that only name the same person.
    #[test]
    fn words_before_people() {
        assert_eq!(words_first(&[3, 1], &[9, 3]), [3, 1, 9]);
        let d = std::env::temp_dir().join(format!("rpg-words-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(d.join("TURNS")).unwrap();
        std::fs::write(d.join("NPCS.md"), "# NPCS\n\n## npc:mara-quell [T0001]\n| field | value |\n|---|---|\n| identity | Mara Quell; captain |\n").unwrap();
        std::fs::write(d.join("TURNS/T0001.md"), "# T0001\n\nThe captain hid a cracked compass under the pier.\n").unwrap();
        for t in 2..=61 {
            std::fs::write(d.join(format!("TURNS/T{t:04}.md")), format!("# T{t:04}\n\nMara Quell mended a net.\n")).unwrap();
        }
        ensure_index(&d).unwrap();
        let rc = recall_r(&d, "Mara Quell cracked compass pier", 8, 1, DEFAULT_ALLOWED, None, 30, 60, &[], &Rules::default()).unwrap();
        assert_eq!(rc.turns[0].turn, 1, "{:?}", rc.turns.iter().map(|t| t.turn).take(5).collect::<Vec<_>>());
        assert!(rc.turns.len() > 8, "the people route still fills the rest");
        let _ = std::fs::remove_dir_all(&d);
    }

    #[test]
    #[ignore]
    fn ship_dump() {
        use serde_json::{json, Value};
        let (Ok(inp), Ok(out)) = (std::env::var("LB_SHIP_IN"), std::env::var("LB_SHIP_OUT")) else { return };
        let saves: Value = serde_json::from_str(&std::fs::read_to_string(inp).unwrap()).unwrap();
        let k = |v: &[Known]| -> Value { v.iter().map(|k| json!({"holder": k.holder, "fact": k.fact, "class": k.class,
            "turn": k.turn})).collect() };
        let rc = |r: &Recall| json!({"seeds": r.seeds, "reached": r.reached,
            "turns": r.turns.iter().map(|t| json!({"turn": t.turn, "snippet": t.snippet})).collect::<Vec<_>>(),
            "known": k(&r.known), "known_total": r.known_total, "hero": k(&r.hero),
            "relationships": r.relationships.iter().map(|x| json!({"from": x.from, "to": x.to, "turn": x.turn}))
                .collect::<Vec<_>>()});
        let mut res = Vec::new();
        let mut times = Vec::new();
        for s in saves.as_array().unwrap() {
            let g = PathBuf::from(s["dir"].as_str().unwrap());
            ensure_index(&g).unwrap();
            let moves: Vec<(String, Vec<String>, String)> = s["moves"].as_array().unwrap().iter().map(|m| (
                m["player"].as_str().unwrap().to_string(),
                m["present"].as_array().unwrap().iter().map(|x| x.as_str().unwrap().to_string()).collect(),
                m["position"].as_str().unwrap().to_string())).collect();
            let mut rows = Vec::new();
            for (p, present, pos) in &moves {
                let (facts, sc) = crate::memory::memory::gather(&g, p, present, pos, crate::memory::memory::MEM_MAX, &[], "");
                let ex = expand_terms(&g, present);
                rows.push(json!({"facts": k(&facts),
                    "scenes": sc.iter().map(|s| json!({"turn": s.turn, "text": s.text})).collect::<Vec<_>>(),
                    "rx": rc(&recall_x(&g, p, 8, 1, DEFAULT_ALLOWED, None, 30, 60, &ex).unwrap()),
                    "r": rc(&recall(&g, p, 8, 1, DEFAULT_ALLOWED, None, 30, 60).unwrap())}));
            }
            res.push(json!({"dir": s["dir"], "rows": rows}));
            let t0 = std::time::Instant::now();
            ensure_index(&g).unwrap();
            let sync = t0.elapsed().as_secs_f64() * 1000.0;
            let mut ms = Vec::new();
            for _ in 0..3 {
                for (p, present, pos) in &moves {
                    let t0 = std::time::Instant::now();
                    crate::memory::memory::gather(&g, p, present, pos, crate::memory::memory::MEM_MAX, &[], "");
                    ms.push(t0.elapsed().as_secs_f64() * 1000.0);
                }
            }
            ms.sort_by(|a, b| a.partial_cmp(b).unwrap());
            times.push(json!({"dir": s["dir"], "gather_median_incl_sync": ms[ms.len() / 2],
                              "gather_p95_incl_sync": ms[(ms.len() - 1) * 95 / 100], "sync_nochange": sync}));
        }
        std::fs::write(&out, serde_json::to_string_pretty(&res).unwrap()).unwrap();
        std::fs::write(format!("{out}.times.json"), serde_json::to_string_pretty(&times).unwrap()).unwrap();
        println!("{}", serde_json::to_string_pretty(&times).unwrap());
    }
}
