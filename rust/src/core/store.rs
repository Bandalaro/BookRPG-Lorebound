//! game.db — the app's campaign store (docs/features/agent-crew.md Part 1). Twin of python/rpgtui/core/store.py;
//! both pinned by python/rpgtui/data/store_vectors.json (`cargo test store`).
//!
//! One SQLite file per campaign: games/<slug>/game.db. The `.md` folder is only an edge format:
//!   import_folder  .md folder -> game.db   (a skill save the app opens, once; or re-import after outside edits)
//!   export         game.db   -> .md folder (on quit, for the skill, world packs, the story book)
//! Every save file's bytes are kept verbatim in `doc`, so import -> export is lossless by construction. The typed
//! tables (field, stat, item, skill) are a view derived from the docs with the app's existing parsers (`derive`).
//!
//! Stage 2: the app plays from game.db. Campaign IO goes through the path router at the bottom of this file
//! (`read`, `write`, `is_file`, `list`, ...): a path inside a campaign folder that has a game.db is served from its
//! `doc` table; any other path (a plain .md folder, a test fixture, the games folder itself) from disk. Twin of
//! python's VPath + campaign_root.

use crate::{items::charsheet, ui::hud, core::validate};
use rusqlite::{params, types::ValueRef, Connection, OptionalExtension};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet, HashMap};
use std::fs;
use std::io;
use std::path::{Component, Path, PathBuf};
use std::sync::{Arc, Condvar, Mutex, MutexGuard, OnceLock};
use std::time::{SystemTime, UNIX_EPOCH};

pub const DB_NAME: &str = "game.db";
pub const SCHEMA_VERSION: &str = "1";
const SKIP_DIRS: [&str; 3] = [".cache", ".backup", ".trash"];
const SKIP_FILES: [&str; 5] = ["game.db", "game.db-wal", "game.db-shm", "game.db-journal", "game.db.tmp"];
const BACKUP_KEEP: usize = 5;
const BACKUP_EVERY: u64 = 10; // turns

pub const SCHEMA: &str = "
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS doc (path TEXT PRIMARY KEY, body BLOB NOT NULL, mtime REAL NOT NULL);
-- what the .md folder held at the last import/export (path -> sha256): outside-edit detection + export deletes
CREATE TABLE IF NOT EXISTS synced (path TEXT PRIMARY KEY, sha256 TEXT NOT NULL);
-- typed view, derived from the docs (derive): field/value rows of STATE, CAMPAIGN, CHARACTER
CREATE TABLE IF NOT EXISTS field (file TEXT, ord INTEGER, key TEXT, value TEXT, PRIMARY KEY (file, ord));
CREATE TABLE IF NOT EXISTS stat (actor TEXT, key TEXT, value REAL, max REAL, raw TEXT, kind TEXT,
                                 PRIMARY KEY (actor, kind, key));
CREATE TABLE IF NOT EXISTS item (owner TEXT, ord INTEGER, name TEXT, qty TEXT, slot TEXT, props TEXT,
                                 PRIMARY KEY (owner, ord));
CREATE TABLE IF NOT EXISTS skill (actor TEXT, node TEXT, name TEXT, branch TEXT, kind TEXT, tier INTEGER,
                                  status TEXT, cost INTEGER, requires TEXT, PRIMARY KEY (actor, node));
-- crew tables (filled from stage 3 on: Records / World / Heart / Director)
CREATE TABLE IF NOT EXISTS agenda (npc TEXT PRIMARY KEY, goal TEXT, plan TEXT, mood TEXT, updated_turn INTEGER);
CREATE TABLE IF NOT EXISTS routine (npc TEXT, from_time TEXT, to_time TEXT, place TEXT);
CREATE TABLE IF NOT EXISTS event (id TEXT PRIMARY KEY, at INTEGER, place TEXT, who TEXT, what TEXT, state TEXT);  -- at = turn number
CREATE TABLE IF NOT EXISTS clock (id TEXT PRIMARY KEY, label TEXT, filled INTEGER, size INTEGER);
CREATE TABLE IF NOT EXISTS turn_log (n INTEGER PRIMARY KEY, player_text TEXT, scene TEXT, changes TEXT, rolls TEXT);
CREATE TABLE IF NOT EXISTS prep (for_turn INTEGER, dept TEXT, payload TEXT, PRIMARY KEY (for_turn, dept));
-- the turn journal (phase6-robustness.md): each doc's body before this play turn first wrote it (NULL = absent)
CREATE TABLE IF NOT EXISTS undo (path TEXT PRIMARY KEY, body BLOB, new BLOB);
-- Heart (crew idle wave): turns two characters spent in the same scene
CREATE TABLE IF NOT EXISTS together (a TEXT, b TEXT, turns INTEGER, last_turn INTEGER, PRIMARY KEY (a, b));
-- world tree (world.rs): derived from WORLDTREE.md, so the .md save and world packs carry it
CREATE TABLE IF NOT EXISTS place (id TEXT PRIMARY KEY, ord INTEGER, level TEXT, kind TEXT, parent TEXT, name TEXT,
                                  size TEXT, ruler_npc TEXT, gov TEXT, house TEXT, relations TEXT, state TEXT, since TEXT);
CREATE TABLE IF NOT EXISTS office (place TEXT, ord INTEGER, title TEXT, npc TEXT, PRIMARY KEY (place, title, npc));
CREATE TABLE IF NOT EXISTS service (place TEXT, ord INTEGER, service TEXT, tier TEXT, price INTEGER,
                                    PRIMARY KEY (place, service, tier));
-- practice ledger (practice.rs): derived from PRACTICE.md, so the skill-only save carries it
CREATE TABLE IF NOT EXISTS practice (actor TEXT, skill TEXT, name TEXT, sessions INTEGER, minutes INTEGER,
                                     last_turn INTEGER, PRIMARY KEY (actor, skill));
";
const VIEW_TABLES: [&str; 4] = ["field", "stat", "item", "skill"];
/// Tables whose truth has an .md copy (QUESTS.md / PARTY.md / TRADE.md): an import drops them so they rebuild from it.
/// + wave 2: EXPLORE.md / ALMANAC.md / CODEX.md / HOUSING.md.
pub const MIRRORED: &[&str] = &["quest", "party", "standing", "merchant", "ware", "haggle", "dungeon", "room", "route", "almanac",
                                  "codex", "holding", "upgrade", "staff", "stash", "animal", "animal_limit",
                                  "cf_species", "cf_food", "cf_buff", "cf_spot", "arena_foe", "arena_bout", "race", "race_runner", "race_bet", "ghost", "ghost_beat", "ripple_dep", "ripple_log", "ripple_news",
                                  "fact_run", "fact_beat", "fact_death", "fact_deed", "fact_change", "fact_whatif", // + lineage (LINEAGE.md)
                                  "dim_hero", "dim_place", "dim_faction", "dim_era", "summary"]; // + summaries (SUMMARIES.md) // + wave 3, + Phase 4 (GHOST.md)
const DUMP_TABLES: [&str; 10] = ["doc", "field", "stat", "item", "skill", "agenda", "routine", "event", "clock", "turn_log"];

pub type Res<T> = Result<T, String>;

fn e<E: std::fmt::Display>(x: E) -> String {
    x.to_string()
}

fn sha(b: &[u8]) -> String {
    hex::encode(Sha256::digest(b))
}

fn now() -> f64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs_f64()).unwrap_or(0.0)
}

fn norm(rel: &str) -> Res<String> {
    let parts: Vec<&str> = rel.split(['/', '\\']).filter(|p| !p.is_empty() && *p != ".").collect();
    if parts.contains(&"..") {
        return Err(format!("path escapes the save: {rel}"));
    }
    Ok(parts.join("/"))
}

/// Absolute, `.`/`..` folded, no disk access.
fn lex(p: &Path) -> PathBuf {
    let a = std::path::absolute(p).unwrap_or_else(|_| p.to_path_buf());
    let mut out = PathBuf::new();
    for c in a.components() {
        match c {
            Component::ParentDir => {
                out.pop();
            }
            Component::CurDir => {}
            x => out.push(x),
        }
    }
    out
}

/// Registry key of a campaign folder: lexical (no disk access, so the router can test every ancestor of a path).
/// ponytail: case-folded, verbatim prefix stripped; a symlinked spelling of the same folder would open a 2nd handle.
fn key_of(dir: &Path) -> String {
    let s = lex(dir).to_string_lossy().replace('\\', "/").to_lowercase();
    s.strip_prefix("//?/").unwrap_or(&s).trim_end_matches('/').to_string()
}

/// `%Y%m%d-%H%M%S` of now. ponytail: UTC (Python uses local time); it only names backup files.
pub(crate) fn stamp() -> String {
    let s = SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs() as i64).unwrap_or(0);
    let (days, sod) = (s.div_euclid(86400), s.rem_euclid(86400));
    // civil-from-days (H. Hinnant)
    let z = days + 719468;
    let era = z.div_euclid(146097);
    let doe = z - era * 146097;
    let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    let y = yoe + era * 400 + i64::from(m <= 2);
    format!("{y:04}{m:02}{d:02}-{:02}{:02}{:02}", sod / 3600, sod / 60 % 60, sod % 60)
}

// ---------------------------------------------------------------- Save (one open campaign db)

/// One campaign's game.db. Shared per db path (open()), one connection behind a lock: the UI thread and the turn
/// worker both use it. ponytail: one lock per save, a reader pool only if a profile ever shows contention.
pub struct Save {
    pub dir: PathBuf,
    pub db: PathBuf,
    con: Mutex<Connection>,
    /// The thread running a `turn` (python's reentrant save lock held across `with save.tx()`): other threads wait.
    turn: Mutex<Option<std::thread::ThreadId>>,
    free: Condvar,
}

/// Clears the turn owner on every exit (Err or unwind) and wakes the waiting threads.
struct TurnGate<'a>(&'a Save);

impl Drop for TurnGate<'_> {
    fn drop(&mut self) {
        *self.0.turn.lock().unwrap_or_else(|p| p.into_inner()) = None;
        self.0.free.notify_all();
    }
}

fn registry() -> &'static Mutex<HashMap<String, Arc<Save>>> {
    static R: OnceLock<Mutex<HashMap<String, Arc<Save>>>> = OnceLock::new();
    R.get_or_init(Default::default)
}

/// The thread whose doc writes the turn journal records, per db file (Save::stage). Twin: python Save._stager.
fn stagers() -> &'static Mutex<HashMap<String, std::thread::ThreadId>> {
    static S: OnceLock<Mutex<HashMap<String, std::thread::ThreadId>>> = OnceLock::new();
    S.get_or_init(Default::default)
}

/// Before a doc write on `c`: the staging thread journals the doc's old body once (NULL = it did not exist) and the
/// body it now writes (`new`, NULL = a delete): restore only undoes a doc that still holds the turn's own `new`.
fn journal(c: &Connection, rel: &str, new: Option<&[u8]>) -> Res<()> {
    let key = c.path().unwrap_or("").to_string();
    let me = std::thread::current().id();
    if stagers().lock().unwrap_or_else(|p| p.into_inner()).get(&key) == Some(&me) {
        c.execute("INSERT OR IGNORE INTO undo(path, body) VALUES (?1, (SELECT body FROM doc WHERE path=?1))", [rel]).map_err(e)?;
        c.execute("UPDATE undo SET new=?2 WHERE path=?1", params![rel, new]).map_err(e)?;
    }
    Ok(())
}

/// Run `f` in a transaction (BEGIN IMMEDIATE .. COMMIT, ROLLBACK on Err). Nested calls join the outer one.
pub fn tx_on<T>(c: &Connection, f: impl FnOnce(&Connection) -> Res<T>) -> Res<T> {
    if !c.is_autocommit() {
        return f(c);
    }
    c.execute_batch("BEGIN IMMEDIATE").map_err(e)?;
    match f(c) {
        Ok(v) => {
            c.execute_batch("COMMIT").map_err(e)?;
            Ok(v)
        }
        Err(x) => {
            let _ = c.execute_batch("ROLLBACK");
            Err(x)
        }
    }
}

pub(crate) fn set_meta_on(c: &Connection, k: &str, v: Option<&str>) -> Res<()> {
    c.execute("INSERT INTO meta(k,v) VALUES (?1,?2) ON CONFLICT(k) DO UPDATE SET v=excluded.v", params![k, v])
        .map(|_| ())
        .map_err(e)
}

impl Save {
    fn new(dir: &Path) -> Res<Save> {
        fs::create_dir_all(dir).map_err(e)?;
        let db = dir.join(DB_NAME);
        let c = Connection::open(&db).map_err(e)?;
        c.busy_timeout(std::time::Duration::from_secs(5)).map_err(e)?;
        c.pragma_update(None, "journal_mode", "WAL").map_err(e)?;
        c.pragma_update(None, "synchronous", "NORMAL").map_err(e)?;
        c.execute_batch(SCHEMA).map_err(e)?;
        let _ = c.execute("ALTER TABLE undo ADD COLUMN new BLOB", []); // an undo table from before `new` (dev builds)
        let s = Save { dir: dir.to_path_buf(), db, con: Mutex::new(c), turn: Mutex::new(None), free: Condvar::new() };
        if s.meta("schema_version").is_none() {
            s.set_meta("schema_version", Some(SCHEMA_VERSION))?;
        }
        Ok(s)
    }

    /// The shared handle for `dir` (opened on first use).
    pub fn open(dir: &Path) -> Res<Arc<Save>> {
        let mut r = registry().lock().unwrap_or_else(|p| p.into_inner());
        let key = {
            fs::create_dir_all(dir).map_err(e)?;
            key_of(dir)
        };
        if let Some(s) = r.get(&key) {
            return Ok(s.clone());
        }
        let s = Arc::new(Save::new(dir)?);
        r.insert(key, s.clone());
        Ok(s)
    }

    /// Forget the shared handle; the connection closes when the last Arc drops.
    pub fn close(&self) {
        registry().lock().unwrap_or_else(|p| p.into_inner()).remove(&key_of(&self.dir));
    }

    pub fn slug(&self) -> String {
        self.dir.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default()
    }

    /// The connection, locked. Hold it for a multi-statement read; use `tx` for writes.
    /// While another thread runs a `turn`, waits for it to end (its open transaction is not ours to join).
    pub fn con(&self) -> MutexGuard<'_, Connection> {
        let me = std::thread::current().id();
        loop {
            let g = self.con.lock().unwrap_or_else(|p| p.into_inner());
            let t = self.turn.lock().unwrap_or_else(|p| p.into_inner());
            if !matches!(*t, Some(id) if id != me) {
                return g;
            }
            drop(g);
            drop(self.free.wait(t).unwrap_or_else(|p| p.into_inner()));
        }
    }

    /// Writes inside commit together (one turn = one transaction).
    pub fn tx<T>(&self, f: impl FnOnce(&Connection) -> Res<T>) -> Res<T> {
        tx_on(&self.con(), f)
    }

    /// Run `f` as ONE transaction while it calls ordinary store functions (each takes the connection lock itself, so
    /// `tx` cannot hold it across them): BEGIN IMMEDIATE, every write on this thread joins it (nested `tx` calls too),
    /// COMMIT on Ok, ROLLBACK on Err; other threads wait at `con` until it ends. Nested `turn` joins. Twin: python
    /// `with save.tx():` around several module calls (engine._commit2).
    pub fn turn<T>(&self, f: impl FnOnce() -> Res<T>) -> Res<T> {
        let me = std::thread::current().id();
        let mut t = self.turn.lock().unwrap_or_else(|p| p.into_inner());
        if *t == Some(me) {
            drop(t);
            return f();
        }
        while t.is_some() {
            t = self.free.wait(t).unwrap_or_else(|p| p.into_inner());
        }
        *t = Some(me);
        drop(t);
        let _gate = TurnGate(self);
        self.con().execute_batch("BEGIN IMMEDIATE").map_err(e)?;
        let r = f();
        let c = self.con();
        match r {
            Ok(v) => match c.execute_batch("COMMIT") {
                Ok(()) => Ok(v),
                Err(x) => {
                    let _ = c.execute_batch("ROLLBACK");
                    Err(e(x))
                }
            },
            Err(x) => {
                let _ = c.execute_batch("ROLLBACK");
                Err(x)
            }
        }
    }

    pub fn meta(&self, k: &str) -> Option<String> {
        self.con().query_row("SELECT v FROM meta WHERE k=?1", [k], |r| r.get::<_, Option<String>>(0)).optional().ok().flatten().flatten()
    }

    pub fn set_meta(&self, k: &str, v: Option<&str>) -> Res<()> {
        set_meta_on(&self.con(), k, v)
    }

    pub fn get(&self, rel: &str) -> Option<Vec<u8>> {
        let rel = norm(rel).ok()?;
        self.con().query_row("SELECT body FROM doc WHERE path=?1", [rel], |r| r.get(0)).optional().ok().flatten()
    }

    pub fn mtime(&self, rel: &str) -> Option<f64> {
        let rel = norm(rel).ok()?;
        self.con().query_row("SELECT mtime FROM doc WHERE path=?1", [rel], |r| r.get(0)).optional().ok().flatten()
    }

    pub fn put(&self, rel: &str, data: &[u8], mtime: Option<f64>) -> Res<()> {
        self.tx(|c| put_on(c, rel, data, mtime))
    }

    pub fn delete(&self, rel: &str) -> Res<bool> {
        let rel = norm(rel)?;
        self.tx(|c| {
            journal(c, &rel, None)?;
            let n = c.execute("DELETE FROM doc WHERE path=?1", [&rel]).map_err(e)?;
            if n > 0 {
                set_meta_on(c, "dirty", Some("1"))?;
            }
            Ok(n > 0)
        })
    }

    /// The turn journal (phase6-robustness.md): a play turn's doc writes before its commit (the GM's @@SAVE / tool /
    /// BOOKKEEP files, the crew's pre-commit writes) are undone unless the commit lands. `stage` at the turn start,
    /// `unstage` inside the commit transaction, `restore` at the turn end (no commit: cancelled, provider error, a
    /// failed commit) and at load (a crash mid-turn). Only the staging thread's writes are journalled. ponytail: an
    /// idle-wave write to a doc this turn also wrote is undone with it. Twin: python Save.stage / unstage / restore.
    fn key(&self) -> String {
        self.con().path().unwrap_or("").to_string()
    }

    pub fn stage(&self) -> Res<()> {
        self.tx(|c| {
            c.execute("DELETE FROM undo", []).map_err(e)?;
            set_meta_on(c, "staging", Some("1"))
        })?;
        stagers().lock().unwrap_or_else(|p| p.into_inner()).insert(self.key(), std::thread::current().id());
        Ok(())
    }

    /// Inside the commit transaction: the turn's writes are now the turn (a rollback keeps the journal).
    pub fn unstage(&self) -> Res<()> {
        stagers().lock().unwrap_or_else(|p| p.into_inner()).remove(&self.key());
        if self.meta("staging").as_deref() != Some("1") {
            return Ok(());
        }
        self.tx(|c| {
            c.execute("DELETE FROM undo", []).map_err(e)?;
            set_meta_on(c, "staging", Some("0"))
        })
    }

    /// Undo an uncommitted turn's doc writes (the journal) -> how many docs went back.
    pub fn restore(&self) -> Res<usize> {
        stagers().lock().unwrap_or_else(|p| p.into_inner()).remove(&self.key());
        if self.meta("staging").as_deref() != Some("1") {
            return Ok(0);
        }
        self.tx(|c| {
            type Row = (String, Option<Vec<u8>>, Option<Vec<u8>>);
            let rows: Vec<Row> = c.prepare("SELECT path, body, new FROM undo").map_err(e)?
                .query_map([], |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?))).map_err(e)?.collect::<rusqlite::Result<_>>().map_err(e)?;
            let mut back = 0;
            for (rel, body, new) in &rows {
                let cur: Option<Vec<u8>> = c.query_row("SELECT body FROM doc WHERE path=?1", [rel], |r| r.get(0)).optional().map_err(e)?;
                if cur != *new {
                    continue; // another thread wrote it after this turn: its content stays
                }
                back += 1;
                match body {
                    None => { c.execute("DELETE FROM doc WHERE path=?1", [rel]).map_err(e)?; }
                    Some(b) => {
                        c.execute("INSERT INTO doc(path, body, mtime) VALUES (?1,?2,?3) ON CONFLICT(path) DO UPDATE SET body=excluded.body, mtime=excluded.mtime",
                                  params![rel, b, now()]).map_err(e)?;
                    }
                }
            }
            c.execute("DELETE FROM undo", []).map_err(e)?;
            set_meta_on(c, "staging", Some("0"))?;
            set_meta_on(c, "dirty", Some("1"))?;
            Ok(back)
        })
    }

    /// Every doc path under `prefix` (a directory rel, "" = all), sorted.
    pub fn paths(&self, prefix: &str) -> Vec<String> {
        let Ok(prefix) = norm(prefix) else { return vec![] };
        let c = self.con();
        let rows = if prefix.is_empty() {
            c.prepare("SELECT path FROM doc ORDER BY path").and_then(|mut s| s.query_map([], |r| r.get(0))?.collect())
        } else {
            // '0' sorts right after '/'
            c.prepare("SELECT path FROM doc WHERE path >= ?1 AND path < ?2 ORDER BY path")
                .and_then(|mut s| s.query_map(params![format!("{prefix}/"), format!("{prefix}0")], |r| r.get(0))?.collect())
        };
        rows.unwrap_or_default()
    }

    pub fn is_dir(&self, rel: &str) -> bool {
        let Ok(rel) = norm(rel) else { return false };
        if rel.is_empty() {
            return true;
        }
        self.con()
            .query_row("SELECT 1 FROM doc WHERE path >= ?1 AND path < ?2 LIMIT 1", params![format!("{rel}/"), format!("{rel}0")], |_| Ok(()))
            .optional()
            .ok()
            .flatten()
            .is_some()
    }
}

/// A query's rows as .md table lines `| a | b |\n` (NULL -> "", whitespace collapsed, `|` -> `/`): the PARTY.md /
/// TRADE.md mirrors (python's `cell` lambda in party._save_doc / trade._save_doc).
pub fn md_rows(c: &Connection, sql: &str) -> Res<String> {
    let mut st = c.prepare(sql).map_err(e)?;
    let k = st.column_count();
    let rows: Vec<String> = st
        .query_map([], |r| {
            let mut cells = vec![];
            for i in 0..k {
                let s = match r.get_ref(i)? {
                    ValueRef::Null => String::new(),
                    ValueRef::Integer(x) => x.to_string(),
                    ValueRef::Real(x) => x.to_string(),
                    ValueRef::Text(x) | ValueRef::Blob(x) => String::from_utf8_lossy(x).into_owned(),
                };
                cells.push(s.split_whitespace().collect::<Vec<_>>().join(" ").replace('|', "/"));
            }
            Ok(format!("| {} |\n", cells.join(" | ")))
        })
        .map_err(e)?
        .collect::<rusqlite::Result<_>>()
        .map_err(e)?;
    Ok(rows.concat())
}

/// put inside an open transaction (`save.tx(|c| put_on(c, ..))`).
pub fn put_on(c: &Connection, rel: &str, data: &[u8], mtime: Option<f64>) -> Res<()> {
    let rel = norm(rel)?;
    if rel.is_empty() {
        return Err("empty path".into());
    }
    let hit = |q: &str, a: &str, b: &str| c.query_row(q, params![a, b], |_| Ok(())).optional().ok().flatten().is_some();
    if hit("SELECT 1 FROM doc WHERE path >= ?1 AND path < ?2 LIMIT 1", &format!("{rel}/"), &format!("{rel}0")) {
        return Err(format!("is a directory: {rel}"));
    }
    let parts: Vec<&str> = rel.split('/').collect();
    for i in 1..parts.len() {
        let up = parts[..i].join("/");
        if hit("SELECT 1 FROM doc WHERE path=?1 OR path=?2", &up, &up) {
            return Err(format!("not a directory: {up}"));
        }
    }
    tx_on(c, |c| {
        journal(c, &rel, Some(data))?;
        c.execute(
            "INSERT INTO doc(path, body, mtime) VALUES (?1,?2,?3) ON CONFLICT(path) DO UPDATE SET body=excluded.body, mtime=excluded.mtime",
            params![rel, data, mtime.filter(|m| *m != 0.0).unwrap_or_else(now)],
        )
        .map_err(e)?;
        set_meta_on(c, "dirty", Some("1"))
    })
}

// ---------------------------------------------------------------- folder edge: import / export / sync state

pub(crate) fn folder_files(folder: &Path) -> BTreeMap<String, PathBuf> {
    fn walk(d: &Path, rel: &str, out: &mut BTreeMap<String, PathBuf>) {
        let Ok(rd) = fs::read_dir(d) else { return };
        let mut ents: Vec<_> = rd.flatten().collect();
        ents.sort_by_key(|x| x.file_name());
        for ent in ents {
            let name = ent.file_name().to_string_lossy().into_owned();
            let p = ent.path();
            let r = if rel.is_empty() { name.clone() } else { format!("{rel}/{name}") };
            if ent.file_type().map(|t| t.is_dir()).unwrap_or(false) {
                if !SKIP_DIRS.contains(&name.as_str()) {
                    walk(&p, &r, out);
                }
            } else if !(SKIP_FILES.contains(&name.as_str()) || name.starts_with("game.db.bak")) && p.is_file() {
                out.insert(r, p);
            }
        }
    }
    let mut out = BTreeMap::new();
    if folder.is_dir() {
        walk(folder, "", &mut out);
    }
    out
}

fn file_mtime(p: &Path) -> f64 {
    fs::metadata(p).and_then(|m| m.modified()).ok().and_then(|t| t.duration_since(UNIX_EPOCH).ok()).map(|d| d.as_secs_f64()).unwrap_or(0.0)
}

/// Read every file of a .md save folder into game_dir/game.db (default: the folder itself). Replaces the docs and
/// the derived view; crew tables are kept. The folder is never modified.
pub fn import_folder(folder: &Path, game_dir: Option<&Path>) -> Res<Arc<Save>> {
    let save = Save::open(game_dir.unwrap_or(folder))?;
    let files = folder_files(folder);
    save.tx(|c| {
        c.execute("DELETE FROM doc", []).map_err(e)?;
        c.execute("DELETE FROM synced", []).map_err(e)?;
        for t in MIRRORED {
            // rebuilt from their .md copy by the module's ensure_schema on next use
            c.execute_batch(&format!("DROP TABLE IF EXISTS {t}")).map_err(e)?;
        }
        for (rel, p) in &files {
            let b = fs::read(p).map_err(e)?;
            c.execute("INSERT INTO doc(path, body, mtime) VALUES (?1,?2,?3)", params![rel, b, file_mtime(p)]).map_err(e)?;
            c.execute("INSERT INTO synced(path, sha256) VALUES (?1,?2)", params![rel, sha(&b)]).map_err(e)?;
        }
        derive_on(c)?;
        set_meta_on(c, "dirty", Some("0"))?;
        set_meta_on(c, "imported_at", Some(&format!("{:.3}", now())))
    })?;
    Ok(save)
}

#[derive(Debug, Default, PartialEq)]
pub struct ExportReport {
    pub written: usize,
    pub removed: usize,
    pub files: usize,
}

fn all_docs(c: &Connection) -> Res<Vec<(String, Vec<u8>)>> {
    let mut s = c.prepare("SELECT path, body FROM doc ORDER BY path").map_err(e)?;
    let rows = s.query_map([], |r| Ok((r.get(0)?, r.get(1)?))).map_err(e)?.collect::<Result<_, _>>().map_err(e);
    rows
}

fn synced_map(c: &Connection) -> Res<BTreeMap<String, String>> {
    let mut s = c.prepare("SELECT path, sha256 FROM synced").map_err(e)?;
    let rows = s.query_map([], |r| Ok((r.get(0)?, r.get(1)?))).map_err(e)?.collect::<Result<_, _>>().map_err(e);
    rows
}

/// Write every doc to the folder (default: the campaign folder). Unchanged files are skipped (their mtimes stay);
/// files the app deleted since the last sync are removed. Writes are atomic per file (temp + rename).
pub fn export(save: &Save, dest: Option<&Path>) -> Res<ExportReport> {
    let dest = dest.unwrap_or(&save.dir);
    let same = key_of(dest) == key_of(&save.dir);
    let (rows, prev) = {
        let c = save.con();
        let prev: BTreeSet<String> = if same { synced_map(&c)?.into_keys().collect() } else { BTreeSet::new() };
        (all_docs(&c)?, prev)
    };
    let mut rep = ExportReport { files: rows.len(), ..Default::default() };
    for (rel, body) in &rows {
        let p = dest.join(rel);
        if p.is_file() && fs::read(&p).map_or(false, |b| b == *body) {
            continue;
        }
        if let Some(par) = p.parent() {
            fs::create_dir_all(par).map_err(e)?;
        }
        let mut tmp = p.clone().into_os_string();
        tmp.push(".lbtmp");
        // phase6-robustness.md: a full disk / failed write leaves no .lbtmp behind (the db, the real save, is untouched)
        if let Err(x) = fs::write(&tmp, body).and_then(|_| fs::rename(&tmp, &p)) {
            let _ = fs::remove_file(&tmp);
            return Err(e(x));
        }
        rep.written += 1;
    }
    let have: BTreeSet<&String> = rows.iter().map(|(r, _)| r).collect();
    for rel in prev.iter().filter(|r| !have.contains(r)) {
        if fs::remove_file(dest.join(rel)).is_ok() {
            rep.removed += 1;
        }
    }
    if same {
        save.tx(|c| {
            c.execute("DELETE FROM synced", []).map_err(e)?;
            for (r, b) in &rows {
                c.execute("INSERT INTO synced(path, sha256) VALUES (?1,?2)", params![r, sha(b)]).map_err(e)?;
            }
            set_meta_on(c, "dirty", Some("0"))?;
            set_meta_on(c, "exported_at", Some(&format!("{:.3}", now())))
        })?;
    }
    Ok(rep)
}

/// Paths whose folder copy differs from what the last import/export left there (edited, added or deleted by
/// someone else). ponytail: hashes the folder each load (~350 turns = a few MB, ms).
pub fn outside_changes(save: &Save) -> Res<Vec<String>> {
    let synced = synced_map(&save.con())?;
    let files = folder_files(&save.dir);
    let mut out: BTreeSet<String> = BTreeSet::new();
    for (rel, p) in &files {
        let h = fs::read(p).map(|b| sha(&b)).unwrap_or_default();
        if synced.get(rel) != Some(&h) {
            out.insert(rel.clone());
        }
    }
    out.extend(synced.keys().filter(|r| !files.contains_key(*r)).cloned());
    Ok(out.into_iter().collect())
}

/// The Load entry point. Returns (save, what happened):
///   "imported"   no game.db yet: the folder (a skill save) was imported
///   "reimported" the folder was changed outside the app and the db had no unsaved play: re-imported (db backed up)
///   "conflict"   both changed: the db wins, the outside copies are kept in .backup/outside-<stamp>/
///   "ok"         nothing to do
/// + the engine_version hop (migrate.rs, a no-op unless the save is 0.10). A failed hop rolls back (one transaction)
/// and is kept in meta `migrate_error`: the save still loads as it was.
pub fn open_campaign(game_dir: &Path) -> Res<(Arc<Save>, &'static str)> {
    let (save, how) = open_campaign_inner(game_dir)?;
    if let Err(x) = crate::core::migrate::migrate(game_dir) {
        let _ = save.set_meta("migrate_error", Some(&x));
    }
    Ok((save, how))
}

fn open_campaign_inner(game_dir: &Path) -> Res<(Arc<Save>, &'static str)> {
    if !game_dir.join(DB_NAME).is_file() {
        return Ok((import_folder(game_dir, None)?, "imported"));
    }
    let save = Save::open(game_dir)?;
    // phase6-robustness.md: a crash mid-turn left the journal: back to the last committed turn (never under a turn of
    // this process, which may open the campaign again)
    if !stagers().lock().unwrap_or_else(|p| p.into_inner()).contains_key(&save.key()) {
        save.restore()?;
    }
    let changed = outside_changes(&save)?;
    if changed.is_empty() {
        return Ok((save, "ok"));
    }
    // legacy-ironman.md: an Ironman run never rewinds from an outside .md copy (db wins = conflict)
    if save.meta("dirty").as_deref() != Some("1") && !crate::pack::legacy::is_ironman(game_dir) {
        backup(&save, "pre-reimport")?;
        return Ok((import_folder(game_dir, None)?, "reimported"));
    }
    let keep = game_dir.join(".backup").join(format!("outside-{}", stamp()));
    for rel in &changed {
        let src = game_dir.join(rel);
        if src.is_file() {
            let dst = keep.join(rel);
            if let Some(par) = dst.parent() {
                fs::create_dir_all(par).map_err(e)?;
            }
            fs::copy(&src, &dst).map_err(e)?;
        }
    }
    Ok((save, "conflict"))
}

/// SQLite online backup into .backup/; keeps the newest BACKUP_KEEP.
pub fn backup(save: &Save, tag: &str) -> Res<PathBuf> {
    let d = save.dir.join(".backup");
    fs::create_dir_all(&d).map_err(e)?;
    let mut out = d.join(format!("game-{}{}.db", stamp(), if tag.is_empty() { String::new() } else { format!("-{tag}") }));
    let mut n = 1;
    while out.exists() {
        let stem = out.file_stem().map(|s| s.to_string_lossy().into_owned()).unwrap_or_default();
        out = d.join(format!("{stem}-{n}.db"));
        n += 1;
    }
    {
        let src = save.con();
        let mut dst = Connection::open(&out).map_err(e)?;
        rusqlite::backup::Backup::new(&src, &mut dst).and_then(|b| b.run_to_completion(1024, std::time::Duration::ZERO, None)).map_err(e)?;
    }
    let mut old: Vec<(f64, PathBuf)> = fs::read_dir(&d)
        .map_err(e)?
        .flatten()
        .map(|x| x.path())
        .filter(|p| {
            let n = p.file_name().map(|s| s.to_string_lossy().into_owned()).unwrap_or_default();
            n.starts_with("game-") && n.ends_with(".db")
        })
        .map(|p| (file_mtime(&p), p))
        .collect();
    old.sort_by(|a, b| a.0.total_cmp(&b.0));
    let cut = old.len().saturating_sub(BACKUP_KEEP);
    for (_, p) in &old[..cut] {
        let _ = fs::remove_file(p);
    }
    Ok(out)
}

pub fn maybe_backup(save: &Save, turn: u64) -> Res<Option<PathBuf>> {
    if turn != 0 && turn % BACKUP_EVERY == 0 { backup(save, "").map(Some) } else { Ok(None) }
}

/// Export every open save that has unexported play (the app calls this when the game exits). Never fails: an export
/// error leaves the db (the real save) untouched and is reported.
pub fn export_all() -> Vec<String> {
    let open: Vec<Arc<Save>> = registry().lock().unwrap_or_else(|p| p.into_inner()).values().cloned().collect();
    let mut errs = Vec::new();
    for s in open {
        if s.meta("dirty").as_deref() == Some("1") {
            if let Err(x) = export(&s, None) {
                errs.push(format!("{}: {x}", s.slug()));
            }
        }
    }
    errs
}

/// Close the game.db of one campaign folder (before moving/deleting the folder: Windows cannot move an open db).
pub fn close_dir(dir: &Path) {
    registry().lock().unwrap_or_else(|p| p.into_inner()).remove(&key_of(dir));
}

/// Close every open game.db (the app at exit).
pub fn close_all() {
    registry().lock().unwrap_or_else(|p| p.into_inner()).clear();
}

/// Close every game.db under `root` (tests, before deleting their temp folder).
pub fn close_under(root: &Path) {
    let k = key_of(root);
    registry().lock().unwrap_or_else(|p| p.into_inner()).retain(|key, _| !(key == &k || key.starts_with(&format!("{k}/"))));
}

/// Tests: close the saves under a temp folder, then delete it (python store.tempdir).
#[cfg(test)]
pub fn rm_tree(p: &Path) {
    close_under(p);
    let _ = fs::remove_dir_all(p);
}

pub fn is_open(dir: &Path) -> bool {
    registry().lock().unwrap_or_else(|p| p.into_inner()).contains_key(&key_of(dir))
}

/// The campaign as the app sees it: is `dir` served from a game.db (python `is_save(campaign_root(dir))`)?
pub fn is_save(dir: &Path) -> bool {
    is_open(dir) || dir.join(DB_NAME).is_file()
}

/// The open save of a campaign folder (opened when it has a game.db), else None (a plain folder).
pub fn save_of(dir: &Path) -> Option<Arc<Save>> {
    route(dir).filter(|(_, rel)| rel.is_empty()).map(|(s, _)| s)
}

// ---------------------------------------------------------------- the path router (python VPath / campaign_root)

/// Where `p` lives: (its campaign's save, rel inside it), or None = plain disk. A campaign folder is one with an open
/// save or a game.db; its `.cache`/`.backup`/`.trash` and the db files themselves stay on disk.
fn route(p: &Path) -> Option<(Arc<Save>, String)> {
    let lp = lex(p);
    let found = {
        let reg = registry().lock().unwrap_or_else(|x| x.into_inner());
        if reg.is_empty() {
            None
        } else {
            lp.ancestors().find_map(|a| reg.get(&key_of(a)).map(|s| (s.clone(), a.to_path_buf())))
        }
    };
    // ponytail: up to 4 levels (campaign/TURNS/book-01/T0001.md) are checked for a game.db not opened yet
    let (save, base) = match found {
        Some(x) => x,
        None => {
            let a = lp.ancestors().take(4).find(|a| a.join(DB_NAME).is_file())?;
            (Save::open(a).ok()?, a.to_path_buf())
        }
    };
    let rel: Vec<String> = lp.strip_prefix(&base).ok()?.components().map(|c| c.as_os_str().to_string_lossy().into_owned()).collect();
    if let Some(first) = rel.first() {
        if SKIP_DIRS.contains(&first.as_str()) || (rel.len() == 1 && (SKIP_FILES.contains(&first.as_str()) || first.starts_with("game.db.bak"))) {
            return None;
        }
    }
    Some((save, rel.join("/")))
}

fn io_err(x: String) -> io::Error {
    io::Error::other(x)
}

fn not_found(p: &Path) -> io::Error {
    io::Error::new(io::ErrorKind::NotFound, format!("not found: {}", p.display()))
}

pub fn read(p: &Path) -> io::Result<Vec<u8>> {
    match route(p) {
        Some((s, rel)) => s.get(&rel).ok_or_else(|| not_found(p)),
        None => fs::read(p),
    }
}

/// fs::read_to_string through the store (strict UTF-8, newlines as stored).
pub fn read_to_string(p: &Path) -> io::Result<String> {
    String::from_utf8(read(p)?).map_err(|x| io::Error::new(io::ErrorKind::InvalidData, x))
}

pub fn is_file(p: &Path) -> bool {
    match route(p) {
        Some((s, rel)) => !rel.is_empty() && s.mtime(&rel).is_some(),
        None => p.is_file(),
    }
}

pub fn is_dir(p: &Path) -> bool {
    match route(p) {
        Some((s, rel)) => s.is_dir(&rel),
        None => p.is_dir(),
    }
}

pub fn exists(p: &Path) -> bool {
    is_file(p) || is_dir(p)
}

/// The children of a directory as (name, is_dir), sorted by name; empty when it is not one.
pub fn list(p: &Path) -> Vec<(String, bool)> {
    match route(p) {
        Some((s, rel)) => {
            let cut = if rel.is_empty() { 0 } else { rel.len() + 1 };
            let mut out: Vec<(String, bool)> = Vec::new();
            for path in s.paths(&rel) {
                let rest = &path[cut..];
                let (head, sub) = rest.split_once('/').map_or((rest, false), |(h, _)| (h, true));
                match out.last_mut() {
                    Some((n, d)) if n == head => *d |= sub,
                    _ => out.push((head.to_string(), sub)),
                }
            }
            out
        }
        None => {
            let mut out: Vec<(String, bool)> = fs::read_dir(p)
                .map(|rd| rd.flatten().map(|x| (x.file_name().to_string_lossy().into_owned(), x.path().is_dir())).collect())
                .unwrap_or_default();
            out.sort();
            out
        }
    }
}

/// Child paths of a directory (sorted), like read_dir + path().
pub fn list_paths(p: &Path) -> Vec<PathBuf> {
    list(p).into_iter().map(|(n, _)| p.join(n)).collect()
}

/// fs::write through the store. In a campaign the parent folders exist implicitly.
pub fn write(p: &Path, data: impl AsRef<[u8]>) -> io::Result<()> {
    match route(p) {
        Some((s, rel)) => s.put(&rel, data.as_ref(), None).map_err(io_err),
        None => fs::write(p, data),
    }
}

/// Append (creating the file).
pub fn append(p: &Path, data: impl AsRef<[u8]>) -> io::Result<()> {
    match route(p) {
        Some((s, rel)) => s
            .tx(|c| {
                let mut b = c.query_row("SELECT body FROM doc WHERE path=?1", [&rel], |r| r.get::<_, Vec<u8>>(0)).optional().map_err(e)?.unwrap_or_default();
                b.extend_from_slice(data.as_ref());
                put_on(c, &rel, &b, None)
            })
            .map_err(io_err),
        None => {
            use std::io::Write;
            fs::OpenOptions::new().create(true).append(true).open(p).and_then(|mut f| f.write_all(data.as_ref()))
        }
    }
}

/// Write via temp + rename on disk; a store write is one transaction already.
pub fn write_atomic(p: &Path, data: impl AsRef<[u8]>) -> io::Result<()> {
    if route(p).is_some() {
        return write(p, data);
    }
    if let Some(d) = p.parent() {
        fs::create_dir_all(d)?;
    }
    let mut tmp = p.as_os_str().to_owned();
    tmp.push(".tmp");
    fs::write(&tmp, data)?;
    fs::rename(&tmp, p) // MoveFileEx(REPLACE_EXISTING) on Windows
}

pub fn create_dir_all(p: &Path) -> io::Result<()> {
    match route(p) {
        Some(_) => Ok(()), // directories exist implicitly (a prefix of some doc path)
        None => fs::create_dir_all(p),
    }
}

pub fn remove_file(p: &Path) -> io::Result<()> {
    match route(p) {
        Some((s, rel)) => match s.delete(&rel) {
            Ok(true) => Ok(()),
            Ok(false) => Err(not_found(p)),
            Err(x) => Err(io_err(x)),
        },
        None => fs::remove_file(p),
    }
}

/// Delete a directory (every doc under it) or a file.
pub fn remove_dir_all(p: &Path) -> io::Result<()> {
    match route(p) {
        Some((s, rel)) => s
            .tx(|c| {
                let under = if rel.is_empty() { "".to_string() } else { format!("{rel}/") };
                c.execute("DELETE FROM doc WHERE path >= ?1 AND path < ?2", params![under, format!("{}\u{10ffff}", under)]).map_err(e)?;
                c.execute("DELETE FROM doc WHERE path=?1", [&rel]).map_err(e)?;
                set_meta_on(c, "dirty", Some("1"))
            })
            .map_err(io_err),
        None => fs::remove_dir_all(p),
    }
}

/// Move a file or a whole directory (one transaction in a campaign). Both ends in the same place.
pub fn rename(from: &Path, to: &Path) -> io::Result<()> {
    match (route(from), route(to)) {
        (None, None) => fs::rename(from, to),
        (Some((s, a)), Some((t, b))) if Arc::ptr_eq(&s, &t) => s
            .tx(|c| {
                let docs: Vec<(String, Vec<u8>)> = all_docs(c)?
                    .into_iter()
                    .filter(|(p, _)| *p == a || p.starts_with(&format!("{a}/")))
                    .collect();
                if docs.is_empty() || a.is_empty() || b.is_empty() {
                    return Err(format!("not found: {a}"));
                }
                for (p, body) in docs {
                    c.execute("DELETE FROM doc WHERE path=?1", [&p]).map_err(e)?;
                    put_on(c, &format!("{b}{}", &p[a.len()..]), &body, None)?;
                }
                Ok(())
            })
            .map_err(io_err),
        _ => Err(io::Error::new(io::ErrorKind::Unsupported, "rename across the store edge")),
    }
}

pub fn modified(p: &Path) -> Option<SystemTime> {
    match route(p) {
        Some((s, rel)) => s.mtime(&rel).map(|m| UNIX_EPOCH + std::time::Duration::from_secs_f64(m.max(0.0))),
        None => fs::metadata(p).and_then(|m| m.modified()).ok(),
    }
}

/// Size of a file (None when it is not one).
pub fn file_len(p: &Path) -> Option<u64> {
    match route(p) {
        Some((s, rel)) => s.get(&rel).map(|b| b.len() as u64),
        None => fs::metadata(p).ok().filter(|m| m.is_file()).map(|m| m.len()),
    }
}

// ---------------------------------------------------------------- the typed view

fn doc_text(c: &Connection, rel: &str) -> Option<String> {
    let b: Vec<u8> = c.query_row("SELECT body FROM doc WHERE path=?1", [rel], |r| r.get(0)).optional().ok().flatten()?;
    Some(String::from_utf8(b).unwrap_or_default())
}

/// hud.num of the Python app: tags stripped, commas dropped, `-?\d+(\.\d+)?` only.
fn py_num(v: &str) -> Option<f64> {
    let v = hud::strip_tags(v).replace(',', "");
    let v = v.trim();
    let (int, frac) = v.strip_prefix('-').unwrap_or(v).split_once('.').map_or((v.strip_prefix('-').unwrap_or(v), None), |(a, b)| (a, Some(b)));
    let digits = |s: &str| !s.is_empty() && s.bytes().all(|b| b.is_ascii_digit());
    (digits(int) && frac.map_or(true, digits)).then(|| v.parse().ok()).flatten()
}

/// Python `json.dumps(obj, ensure_ascii=False)` of a str (serde_json escapes the same set, same hex case).
fn js(s: &str) -> String {
    serde_json::to_string(s).unwrap_or_default()
}

fn item_props(it: &charsheet::Item) -> String {
    // json.dumps(it, sort_keys=True, ensure_ascii=False): keys sorted, ", " / ": " separators
    format!(
        "{{\"item\": {}, \"kind\": {}, \"note\": {}, \"qty\": {}, \"slot\": {}}}",
        js(&it.item), js(&it.kind), js(&it.note), it.qty, js(&it.slot)
    )
}

fn requires_json(r: &[(String, Option<i64>)]) -> String {
    let parts: Vec<String> = r.iter().map(|(id, n)| format!("[{}, {}]", js(id), n.map_or("null".into(), |x| x.to_string()))).collect();
    format!("[{}]", parts.join(", "))
}

pub fn derive(save: &Save) -> Res<()> {
    save.tx(derive_on)
}

/// Refresh field/stat/item/skill from the docs with the app's own parsers (same reads as the HUD, character sheet
/// and skill tree). Called by import (and by Records after every turn, inside its transaction).
pub fn derive_on(c: &Connection) -> Res<()> {
    tx_on(c, |c| {
        for t in VIEW_TABLES {
            c.execute(&format!("DELETE FROM {t}"), []).map_err(e)?;
        }
        let mut st: HashMap<&str, Vec<(String, String)>> = HashMap::new();
        for f in ["STATE.md", "CAMPAIGN.md", "CHARACTER.md"] {
            let Some(text) = doc_text(c, f) else { continue };
            let text = text.replace("\r\n", "\n").replace('\r', "\n"); // read_text: universal newlines
            let rows = validate::md_fields_text(&text);
            for (i, (k, v)) in rows.iter().enumerate() {
                c.execute("INSERT INTO field(file, ord, key, value) VALUES (?1,?2,?3,?4)", params![f, i as i64, k, v]).map_err(e)?;
            }
            let mut m: Vec<(String, String)> = Vec::new(); // state_map: first wins
            for (k, v) in rows {
                if !m.iter().any(|(x, _)| *x == k) {
                    m.push((k, v));
                }
            }
            st.insert(f, m);
        }
        let empty = Vec::new();
        let (s, cmp) = (st.get("STATE.md").unwrap_or(&empty), st.get("CAMPAIGN.md").unwrap_or(&empty));
        let sget = |k: &str| validate::map_get(s, k);
        let hero = sget("character_id").filter(|v| !v.is_empty()).unwrap_or("hero").trim();
        let hero = if hero.is_empty() { "hero" } else { hero };
        type V = (Option<f64>, Option<f64>, Option<String>);
        let mut stats: BTreeMap<(String, String), V> = BTreeMap::new();
        if let Some(tr) = sget("tracks").filter(|v| !v.is_empty()) {
            for t in hud::parse_tracks(tr, validate::map_get(cmp, "tracks").unwrap_or("")) {
                // the Rust HUD names the no-numbers fallback "", Python "tracks"
                let name = if t.name.is_empty() && t.value.is_none() { "tracks".to_string() } else { t.name };
                stats.insert(("track".into(), name), (t.value, t.max, Some(t.raw)));
            }
        }
        if let Some(dp) = sget("dp") {
            if let Some(n) = py_num(dp) {
                stats.insert(("dp".into(), "dp".into()), (Some(n), None, Some(dp.to_string())));
            }
        }
        for (k, v) in hud::parse_kv_numbers(sget("resources").unwrap_or("")) {
            stats.insert(("resource".into(), k), (Some(v), None, None));
        }
        if let Some(ch) = doc_text(c, "CHARACTER.md") {
            let sheet = charsheet::parse_text(&ch, &doc_text(c, "STATE.md").unwrap_or_default(), &doc_text(c, "CAMPAIGN.md").unwrap_or_default());
            // Python keys these by kind[:-1]: attribute, skill, abilitie
            for (kind, list) in [("attribute", &sheet.attributes), ("skill", &sheet.skills), ("abilitie", &sheet.abilities)] {
                for a in list {
                    let desc = (!a.desc.is_empty()).then(|| a.desc.clone());
                    stats.insert((kind.into(), a.name.clone()), (Some(a.rating as f64), None, desc));
                }
            }
            for (i, it) in sheet.items.iter().enumerate() {
                c.execute(
                    "INSERT INTO item(owner, ord, name, qty, slot, props) VALUES (?1,?2,?3,?4,?5,?6)",
                    params![hero, i as i64, it.item, it.qty.to_string(), it.slot, item_props(it)],
                )
                .map_err(e)?;
            }
            if !sheet.tree_derived {
                for n in &sheet.tree {
                    c.execute(
                        "INSERT OR REPLACE INTO skill(actor, node, name, branch, kind, tier, status, cost, requires) VALUES (?1,?2,?3,?4,?5,?6,?7,?8,?9)",
                        params![hero, n.node, n.name, n.branch, n.kind, n.tier, n.status, n.cost_dp, requires_json(&n.requires)],
                    )
                    .map_err(e)?;
                }
            }
        }
        for ((kind, k), (v, mx, raw)) in &stats {
            c.execute(
                "INSERT OR REPLACE INTO stat(actor, key, value, max, raw, kind) VALUES (?1,?2,?3,?4,?5,?6)",
                params![hero, k, v, mx, raw, kind],
            )
            .map_err(e)?;
        }
        crate::world::world::derive_on(c)?;
        crate::power::practice::derive_on(c)?;
        let mark: String = c.query_row(DOC_MARK, [], |r| r.get(0)).map_err(e)?;
        set_meta_on(c, "derived", Some(&mark))
    })
}

/// The docs' fingerprint derive last saw (count + mtime sum; same SQL as python store.DOC_MARK).
const DOC_MARK: &str = "SELECT count(*) || ':' || printf('%.6f', total(mtime)) FROM doc";

/// derive only when a doc changed since the last derive (phase6-robustness.md: records apply already derived the turn).
/// ponytail: count + mtime sum fingerprint; a put that keeps the exact same mtime is missed (import derives itself).
/// Twin: python store.refresh.
pub fn refresh(save: &Save) -> Res<()> {
    let mark: Option<String> = save.con().query_row(DOC_MARK, [], |r| r.get(0)).ok();
    if mark.is_some() && save.meta("derived") == mark { Ok(()) } else { derive(save) }
}

// ---------------------------------------------------------------- parity dump (the round-trip gate)

/// Python `repr(float)`: shortest round trip, `.0` on integers, exponent form outside [1e-4, 1e16).
fn py_float(v: f64) -> String {
    if v.is_nan() {
        return "nan".into();
    }
    if v.is_infinite() {
        return if v > 0.0 { "inf".into() } else { "-inf".into() };
    }
    let a = v.abs();
    if a == 0.0 || (1e-4..1e16).contains(&a) {
        let s = format!("{v}");
        return if s.contains('.') { s } else { s + ".0" };
    }
    let s = format!("{v:e}");
    let (m, x) = s.split_once('e').unwrap_or((&s, "0"));
    let (sign, digits) = x.strip_prefix('-').map_or(("+", x), |d| ("-", d));
    format!("{m}e{sign}{digits:0>2}")
}

fn cell(v: ValueRef) -> String {
    match v {
        ValueRef::Null => "∅".into(),
        ValueRef::Blob(b) => format!("sha:{}", sha(b)),
        ValueRef::Real(f) => py_float(f),
        ValueRef::Integer(i) => i.to_string(),
        ValueRef::Text(t) => String::from_utf8_lossy(t).replace('\\', "\\\\").replace('\t', "\\t").replace('\n', "\\n"),
    }
}

/// Deterministic text of the store (doc bodies as hashes, mtimes left out). Python and Rust must match.
pub fn dump(save: &Save) -> Res<String> {
    let c = save.con();
    let mut out: Vec<String> = Vec::new();
    for t in DUMP_TABLES {
        let mut info = c.prepare(&format!("PRAGMA table_info({t})")).map_err(e)?;
        let cols: Vec<String> =
            info.query_map([], |r| r.get::<_, String>(1)).map_err(e)?.flatten().filter(|n| n != "mtime").collect();
        out.push(format!("## {t}"));
        let list = cols.join(", ");
        let mut q = c.prepare(&format!("SELECT {list} FROM {t} ORDER BY {list}")).map_err(e)?;
        let mut rows = q.query([]).map_err(e)?;
        while let Some(r) = rows.next().map_err(e)? {
            let line: Vec<String> = (0..cols.len()).map(|i| r.get_ref(i).map(cell).unwrap_or_default()).collect();
            out.push(line.join("\t"));
        }
    }
    Ok(out.join("\n") + "\n")
}

pub fn dump_hash(save: &Save) -> Res<String> {
    Ok(sha(dump(save)?.as_bytes()))
}

// ---------------------------------------------------------------- tests

#[cfg(test)]
mod tests {
    use super::*;

    const ROOT: &str = concat!(env!("CARGO_MANIFEST_DIR"), "/..");

    fn tmp(name: &str) -> PathBuf {
        let d = std::env::temp_dir().join(format!("lbstore-{}-{name}", std::process::id()));
        let _ = fs::remove_dir_all(&d);
        fs::create_dir_all(&d).unwrap();
        d
    }


    fn b64(s: &str) -> Vec<u8> {
        let val = |c: u8| match c {
            b'A'..=b'Z' => c - b'A',
            b'a'..=b'z' => c - b'a' + 26,
            b'0'..=b'9' => c - b'0' + 52,
            b'+' => 62,
            _ => 63,
        };
        let (mut out, mut acc, mut bits) = (Vec::new(), 0u32, 0);
        for c in s.bytes().filter(|c| !matches!(c, b'=' | b'\n' | b'\r' | b' ')) {
            acc = (acc << 6) | val(c) as u32;
            bits += 6;
            if bits >= 8 {
                bits -= 8;
                out.push((acc >> bits) as u8);
            }
        }
        out
    }

    #[test]
    fn floats_like_python() {
        let cases = [(6.0, "6.0"), (4.5, "4.5"), (0.1, "0.1"), (-0.0, "-0.0"), (1e16, "1e+16"), (1e15, "1000000000000000.0"),
                     (0.0001, "0.0001"), (0.00001, "1e-05"), (1.5e-7, "1.5e-07"), (1706.0, "1706.0"), (7.6, "7.6")];
        for (v, want) in cases {
            assert_eq!(py_float(v), want);
        }
        assert_eq!(py_num("1,200 [T0003]"), Some(1200.0));
        assert_eq!(py_num("4.5"), Some(4.5));
        assert_eq!(py_num("1e3"), None);
        assert_eq!(py_num("+3"), None);
    }

    #[test]
    fn parity_vectors() {
        let v: serde_json::Value =
            serde_json::from_str(&fs::read_to_string(format!("{ROOT}/python/rpgtui/data/store_vectors.json")).unwrap()).unwrap();
        let t = tmp("vec");
        let src = t.join("src").join("demo");
        for (rel, b) in v["fixture"].as_object().unwrap() {
            let p = src.join(rel);
            fs::create_dir_all(p.parent().unwrap()).unwrap();
            fs::write(p, b64(b.as_str().unwrap())).unwrap();
        }
        let a = import_folder(&src, Some(&t.join("a"))).unwrap();
        assert_eq!(dump(&a).unwrap(), v["fixture_dump"].as_str().unwrap());
        for (rel, h) in v["saves"].as_object().unwrap() {
            let g = Path::new(ROOT).join("tests").join("fixtures").join("legacy-saves").join(rel); // 2026-11-30: one kept old save
            if !g.join("STATE.md").is_file() {
                continue;
            }
            let name = g.file_name().unwrap().to_string_lossy().into_owned();
            let s1 = import_folder(&g, Some(&t.join(format!("t1-{name}")))).unwrap();
            let h1 = dump_hash(&s1).unwrap();
            assert_eq!(h1, h.as_str().unwrap(), "{rel}");
            // round trip: export -> import gives the same store
            export(&s1, Some(&t.join(format!("o-{name}")))).unwrap();
            let s2 = import_folder(&t.join(format!("o-{name}")), Some(&t.join(format!("t2-{name}")))).unwrap();
            assert_eq!(dump_hash(&s2).unwrap(), h1, "{rel} round trip");
            s1.close();
            s2.close();
        }
        a.close();
        drop(a);
        let _ = fs::remove_dir_all(&t);
    }

    /// phase6-robustness.md: the export at quit fails half way (a read-only file the replace cannot overwrite, as a full
    /// disk would): an error, no .lbtmp left, the db stays dirty, a later export finishes. Twin: test_robust.export_fails.
    #[test]
    fn export_failure_leaves_no_tmp() {
        let t = tmp("expfail");
        let src = t.join("demo");
        fs::create_dir_all(&src).unwrap();
        fs::write(src.join("JOURNAL.md"), "| T0001 | x |\n").unwrap();
        let a = import_folder(&src, None).unwrap();
        a.put("JOURNAL.md", b"| T0002 | changed |\n", None).unwrap();
        let j = src.join("JOURNAL.md");
        let mut p = fs::metadata(&j).unwrap().permissions();
        p.set_readonly(true);
        fs::set_permissions(&j, p.clone()).unwrap();
        let r = export(&a, None);
        #[allow(clippy::permissions_set_readonly_false)]
        p.set_readonly(false);
        fs::set_permissions(&j, p).unwrap();
        assert!(r.is_err(), "the read-only target refuses the replace");
        assert!(!src.join("JOURNAL.md.lbtmp").exists() && a.meta("dirty").as_deref() == Some("1"));
        export(&a, None).unwrap();
        assert_eq!(fs::read(&j).unwrap(), b"| T0002 | changed |\n");
        a.close();
        drop(a);
        let _ = fs::remove_dir_all(&t);
    }

    /// phase6-robustness.md: restore undoes only what the turn itself wrote: a doc another thread (the idle wave)
    /// wrote after the turn, or alone, keeps that thread's content. Twin: python store._check.
    #[test]
    fn journal_keeps_other_threads() {
        let t = tmp("journal2");
        let src = t.join("demo");
        fs::create_dir_all(&src).unwrap();
        fs::write(src.join("A.md"), "a0").unwrap();
        fs::write(src.join("B.md"), "b0").unwrap();
        let a = import_folder(&src, None).unwrap();
        a.stage().unwrap();
        a.put("A.md", b"a-turn", None).unwrap();
        a.put("B.md", b"b-turn", None).unwrap();
        let a2 = a.clone();
        std::thread::spawn(move || {
            a2.put("B.md", b"b-idle", None).unwrap(); // the idle wave, after the turn
            a2.put("C.md", b"c-idle", None).unwrap();
        }).join().unwrap();
        assert_eq!(a.restore().unwrap(), 1);
        assert_eq!(a.get("A.md").unwrap(), b"a0");
        assert_eq!(a.get("B.md").unwrap(), b"b-idle");
        assert_eq!(a.get("C.md").unwrap(), b"c-idle");
        a.close();
        drop(a);
        let _ = fs::remove_dir_all(&t);
    }

    /// phase6-robustness.md: a crash mid-turn (journal still staged) -> the next load restores the previous turn's docs.
    #[test]
    fn journal_restored_on_load() {
        let t = tmp("journal");
        let src = t.join("demo");
        fs::create_dir_all(&src).unwrap();
        fs::write(src.join("JOURNAL.md"), "| T0001 | x |
").unwrap();
        let a = import_folder(&src, None).unwrap();
        a.stage().unwrap();
        a.put("JOURNAL.md", b"| T0002 | half a turn |
", None).unwrap();
        a.put("NEW.md", b"new
", None).unwrap();
        stagers().lock().unwrap().remove(&a.key()); // the process died: no live turn stages it any more
        a.close();
        drop(a);
        let (b, _) = open_campaign(&src).unwrap();
        assert_eq!(b.get("JOURNAL.md").unwrap(), b"| T0001 | x |
");
        assert!(b.get("NEW.md").is_none() && b.meta("staging").as_deref() == Some("0"));
        b.close();
        drop(b);
        let _ = fs::remove_dir_all(&t);
    }

    /// phase6-robustness.md: refresh derives only after a doc changed (records apply already derived the turn).
    #[test]
    fn refresh_once() {
        let t = tmp("refresh");
        let src = t.join("src").join("demo");
        fs::create_dir_all(&src).unwrap();
        fs::write(src.join("STATE.md"), "| field | value |\n|---|---|\n| dp | 4 |\n").unwrap();
        let a = import_folder(&src, Some(&t.join("a"))).unwrap();
        let m0 = a.meta("derived");
        assert!(m0.is_some());
        a.con().execute("DELETE FROM stat", []).unwrap(); // a no-op refresh leaves the view alone
        refresh(&a).unwrap();
        assert_eq!(a.con().query_row("SELECT count(*) FROM stat", [], |r| r.get::<_, i64>(0)).unwrap(), 0);
        a.put("STATE.md", b"| field | value |\n|---|---|\n| dp | 9 |\n", None).unwrap();
        refresh(&a).unwrap();
        assert_eq!(a.con().query_row("SELECT value FROM stat WHERE key='dp'", [], |r| r.get::<_, f64>(0)).unwrap(), 9.0);
        assert_ne!(a.meta("derived"), m0);
        a.close();
        drop(a);
        let _ = fs::remove_dir_all(&t);
    }

    #[test]
    fn flow() {
        let t = tmp("flow");
        let src = t.join("src").join("demo");
        fs::create_dir_all(src.join("TURNS")).unwrap();
        fs::create_dir_all(src.join(".genesis")).unwrap();
        fs::create_dir_all(src.join(".cache")).unwrap();
        fs::write(src.join("STATE.md"), "# STATE\n| field | value |\n|---|---|\n| character_id | ana |\n| tracks | health=6/8 |\n| dp | 4 |\n").unwrap();
        fs::write(src.join("CAMPAIGN.md"), b"# CAMPAIGN \xe2\x80\x94 Demo\r\n| field | value |\r\n|---|---|\r\n| title | Demo |\r\n").unwrap();
        fs::write(src.join("TURNS/T0001.md"), "# T0001\nhello\n").unwrap();
        fs::write(src.join(".genesis/WORLD.md"), "world\n").unwrap();
        fs::write(src.join(".cache/index.db"), "junk").unwrap();
        fs::write(src.join("game.db.bak1"), "junk").unwrap();
        let a = import_folder(&src, Some(&t.join("a"))).unwrap();
        assert_eq!(a.paths(""), [".genesis/WORLD.md", "CAMPAIGN.md", "STATE.md", "TURNS/T0001.md"]);
        assert_eq!(a.paths("TURNS"), ["TURNS/T0001.md"]);
        assert!(a.is_dir("TURNS") && !a.is_dir("STATE.md"));
        assert!(a.get("CAMPAIGN.md").unwrap().ends_with(b"\r\n")); // bytes verbatim
        assert_eq!(a.meta("dirty").as_deref(), Some("0"));
        // round trip, bytes identical, skipped dirs not exported
        let h = dump_hash(&a).unwrap();
        export(&a, Some(&t.join("out"))).unwrap();
        let b = import_folder(&t.join("out"), Some(&t.join("b"))).unwrap();
        assert_eq!(dump_hash(&b).unwrap(), h);
        assert_eq!(fs::read(t.join("out/CAMPAIGN.md")).unwrap(), fs::read(src.join("CAMPAIGN.md")).unwrap());
        assert!(!t.join("out/.cache").exists());
        // writes + rollback
        a.put("TURNS/T0002.md", b"# T0002\n", None).unwrap();
        assert_eq!(a.meta("dirty").as_deref(), Some("1"));
        let r: Res<()> = a.tx(|c| {
            put_on(c, "STATE.md", b"broken", None)?;
            Err("boom".into())
        });
        assert!(r.is_err() && a.get("STATE.md").unwrap().starts_with(b"# STATE"));
        // turn: ordinary calls + a nested tx roll back together; another thread waits for the turn to end
        let r: Res<()> = a.turn(|| {
            a.set_meta("minute", Some("99"))?;
            a.put("STATE.md", b"half", None)?;
            a.tx(|c| put_on(c, "TURNS/T0003.md", b"x", None))?;
            Err("boom".into())
        });
        assert!(r.is_err() && a.meta("minute").is_none() && a.get("TURNS/T0003.md").is_none());
        assert!(a.get("STATE.md").unwrap().starts_with(b"# STATE"));
        let a2 = a.clone();
        let other = a.turn(|| {
            a.set_meta("minute", Some("5"))?;
            let h = std::thread::spawn(move || a2.set_meta("minute", Some("7")));
            std::thread::sleep(std::time::Duration::from_millis(50));
            Ok(h)
        }).unwrap();
        other.join().unwrap().unwrap();
        assert_eq!(a.meta("minute").as_deref(), Some("7"), "the other thread wrote after the turn, not inside it");
        assert!(norm("../x").is_err());
        // export to its own folder, outside edits, open_campaign
        let cdir = t.join("c");
        let c = import_folder(&src, Some(&cdir)).unwrap();
        assert_eq!(export(&c, None).unwrap().written, 4);
        assert_eq!(export(&c, None).unwrap().written, 0); // unchanged files skipped
        assert!(outside_changes(&c).unwrap().is_empty() && c.meta("dirty").as_deref() == Some("0"));
        fs::write(cdir.join("STATE.md"), "edited by the skill\n").unwrap();
        let (root, how) = open_campaign(&cdir).unwrap();
        assert_eq!(how, "reimported");
        assert_eq!(root.get("STATE.md").unwrap(), b"edited by the skill\n");
        root.put("TURNS/T0009.md", b"app turn\n", None).unwrap(); // db dirty
        fs::write(cdir.join("STATE.md"), "edited again\n").unwrap();
        let (root, how) = open_campaign(&cdir).unwrap();
        assert_eq!(how, "conflict");
        assert_eq!(root.get("STATE.md").unwrap(), b"edited by the skill\n");
        let kept = fs::read_dir(cdir.join(".backup")).unwrap().flatten().any(|d| d.path().join("STATE.md").is_file());
        assert!(kept);
        // export to its own folder removes files the app deleted
        root.delete("TURNS/T0001.md").unwrap();
        let rep = export(&root, None).unwrap();
        assert_eq!(rep.removed, 1);
        assert!(!cdir.join("TURNS/T0001.md").exists());
        let (_, how) = open_campaign(&cdir).unwrap();
        assert_eq!(how, "ok");
        for _ in 0..7 {
            assert!(backup(&c, "").unwrap().is_file());
        }
        let n = fs::read_dir(cdir.join(".backup")).unwrap().flatten().filter(|d| d.file_name().to_string_lossy().starts_with("game-")).count();
        assert_eq!(n, BACKUP_KEEP);
        assert!(maybe_backup(&c, 7).unwrap().is_none() && maybe_backup(&c, 10).unwrap().is_some());
        // a fresh folder imports on first open
        let (_, how) = open_campaign(&src).unwrap();
        assert_eq!(how, "imported");
        drop((a, b, c, root));
        close_under(&t);
        let _ = fs::remove_dir_all(&t);
    }

    /// Stage 2 (twin of the python store/saves/charsheet checks): the router serves a campaign with a game.db from
    /// the db, plain folders from disk; equip writes through it and re-derives; scan lists a db-only campaign; export
    /// on exit; trash closes the db first.
    #[test]
    fn router_play_from_db() {
        let t = tmp("router");
        let games = t.join("games");
        let g = games.join("skill");
        fs::create_dir_all(g.join("TURNS")).unwrap();
        let st = "# STATE\n| field | value |\n|---|---|\n| character_id | ana |\n| last_turn | T0003 |\n| tracks | health=6/8 |\n";
        fs::write(g.join("STATE.md"), st).unwrap();
        fs::write(g.join("CAMPAIGN.md"), "# CAMPAIGN — Demo\n| field | value |\n|---|---|\n| title | Demo |\n").unwrap();
        fs::write(g.join("CHARACTER.md"), "# CHARACTER — Ana\n## Equipment\n| item | qty | slot |\n|---|---|---|\n| Rope | 1 | pack |\n| Sword | 1 | pack |\n").unwrap();
        fs::write(g.join("TURNS/0003.md"), "# T0003\nThe ferry waits.\n").unwrap();
        // a plain folder reads from disk and is a skill save on the shelf
        assert!(!is_save(&g) && is_file(&g.join("STATE.md")) && !g.join(DB_NAME).exists());
        let shelf = crate::core::saves::scan(games.to_str().unwrap());
        assert!(shelf.len() == 1 && shelf[0].skill_save);
        // Load: imported once; from then on reads and writes go to game.db, the .md folder stays as it was
        let (_, how) = open_campaign(&g).unwrap();
        assert_eq!((how, open_campaign(&g).unwrap().1), ("imported", "ok"));
        assert!(is_save(&g) && save_of(&g).is_some() && save_of(&g.join("TURNS")).is_none());
        write(&g.join("JOURNAL.md"), "- T0004\n").unwrap();
        append(&g.join("JOURNAL.md"), "- T0005\n").unwrap();
        assert_eq!(read_to_string(&g.join("JOURNAL.md")).unwrap(), "- T0004\n- T0005\n");
        assert!(!g.join("JOURNAL.md").exists(), "writes land in game.db, not on disk");
        assert_eq!(list(&g), [("CAMPAIGN.md".to_string(), false), ("CHARACTER.md".into(), false), ("JOURNAL.md".into(), false),
                              ("STATE.md".into(), false), ("TURNS".into(), true)]);
        assert!(is_dir(&g.join("TURNS")) && !is_file(&g.join("TURNS")) && write(&g.join("TURNS"), "x").is_err());
        assert!(write(&g.join("STATE.md/x"), "x").is_err(), "a file is not a folder");
        assert_eq!(file_len(&g.join("TURNS/0003.md")), Some(25));
        assert!(modified(&g.join("STATE.md")).is_some() && read(&g.join("../skill/STATE.md")).is_ok());
        rename(&g.join("TURNS"), &g.join("OLD")).unwrap();
        assert!(is_file(&g.join("OLD/0003.md")) && !is_dir(&g.join("TURNS")) && g.join("TURNS/0003.md").is_file());
        remove_dir_all(&g.join("OLD")).unwrap();
        assert!(!exists(&g.join("OLD")));
        // the search cache and backups stay on disk
        create_dir_all(&g.join(".cache")).unwrap();
        write(&g.join(".cache/x.txt"), "c").unwrap();
        assert!(g.join(".cache/x.txt").is_file());
        // equip writes through the store and refreshes the typed view
        crate::items::charsheet::equip(&g, "Sword", "main-hand").unwrap();
        assert!(read_to_string(&g.join("CHARACTER.md")).unwrap().contains("| Sword | 1 | main-hand |"));
        assert!(!fs::read_to_string(g.join("CHARACTER.md")).unwrap().contains("main-hand"), "disk copy untouched");
        let slot: String = save_of(&g).unwrap().con().query_row("SELECT slot FROM item WHERE name='Sword'", [], |r| r.get(0)).unwrap();
        assert_eq!(slot, "main-hand");
        // a campaign that only has game.db (no STATE.md on disk) is on the shelf, read through the db
        let n = games.join("dbonly");
        open_campaign(&n).unwrap();
        write(&n.join("STATE.md"), st).unwrap();
        write(&n.join("CAMPAIGN.md"), "| field | value |\n|---|---|\n| title | Db Only |\n").unwrap();
        close_dir(&n);
        assert!(!n.join("STATE.md").exists() && n.join(DB_NAME).is_file());
        let shelf = crate::core::saves::scan(games.to_str().unwrap());
        let d = shelf.iter().find(|s| s.slug == "dbonly").expect("db-only campaign listed");
        assert!(!d.skill_save && d.title == "Db Only" && d.turns == 3, "{} {}", d.title, d.turns);
        // export on exit writes the .md folder; trash closes the db before moving the folder
        export(&save_of(&g).unwrap(), None).unwrap(); // what export_all does on exit (per save: parallel tests)
        assert_eq!(fs::read_to_string(g.join("JOURNAL.md")).unwrap(), "- T0004\n- T0005\n");
        assert!(fs::read_to_string(g.join("CHARACTER.md")).unwrap().contains("main-hand") && !g.join("TURNS/0003.md").exists());
        let moved = crate::core::saves::trash(d).unwrap();
        assert!(!is_open(&n) && moved.join(DB_NAME).is_file() && !n.exists());
        assert_eq!(read_to_string(&moved.join("STATE.md")).unwrap(), st);
        rm_tree(&t);
    }
}
