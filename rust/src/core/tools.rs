//! Sandboxed tools — the whole trust boundary. Twin of python/rpgtui/core/tools.py:
//!   - rules(part) / topic(id): GM rules served one stage bundle or one section at a time from
//!     the in-memory decrypted pack (never a whole file, never a listing of the rules);
//!   - read/write/append/list inside the games folder: a campaign's files live in its game.db (store.rs), the games
//!     folder itself on disk.
//! `reduced` (custom/local endpoints) serves the pack's reduced map; topic() only reaches it.
use crate::pack::skillpack::{Pack, Section};
use serde_json::{json, Value};
use std::collections::{BTreeSet, HashMap, HashSet};
use crate::core::store;
use std::fs;
use std::path::{Path, PathBuf};

const MAX_READ: usize = 200_000;
pub const PARTS: [&str; 13] = ["begin", "setup", "resume", "s0", "s1", "s2", "s3", "s4", "s5", "s6", "s7", "s8", "s9"];
const READS: [&str; 4] = ["rules", "topic", "read_file", "list_dir"];
/// read calls per turn; saves are never capped (problem 3: models re-read instead of saving). Twin: python READ_MAX.
pub const READ_MAX: usize = 20;
/// refused calls (REPEAT / READ_LIMIT) in one model loop = looping: the engine ends the loop. Twin: python STRIKES.
pub const STRIKES: usize = 6;
pub fn repeat() -> &'static str {
    crate::ai::prompts::get("tools/repeat")
}
pub fn read_limit() -> String {
    crate::ai::prompts::get("tools/read-limit").replace("{n}", &READ_MAX.to_string())
}
fn header() -> &'static str {
    crate::ai::prompts::get("tools/header")
}
const DUMP_WORDS: [&str; 9] = ["all", "every", "entire", "whole", "full", "raw", "verbatim", "dump", "everything"];

pub struct Sandbox {
    games_dir: PathBuf,
    sections: HashMap<String, Section>,
    stages: HashMap<String, Vec<String>>,
    allowed: HashSet<String>,
    files: BTreeSet<String>,
    /// the campaign folder this session last wrote to (the HUD follows it; never "the newest save on disk")
    campaign: std::sync::Mutex<Option<PathBuf>>,
    /// file writes so far (the engine checks that a played turn committed something)
    writes: std::sync::atomic::AtomicUsize,
    /// loop guard (problem 3): (read calls since the last write, writes when that set began, reads this turn)
    guard: std::sync::Mutex<(HashSet<String>, usize, usize)>,
    /// refused calls since the last unstick (python _strikes)
    strikes: std::sync::atomic::AtomicUsize,
    /// app mode: games-relative paths (lower-cased) this turn's FILES section holds whole (python attached)
    attached: std::sync::Mutex<HashSet<String>>,
}

impl Sandbox {
    pub fn new(pack: Pack, games_dir: PathBuf, reduced: bool) -> Self {
        let _ = fs::create_dir_all(&games_dir);
        let stages = if reduced { pack.reduced } else { pack.stages };
        let allowed: HashSet<String> = if reduced {
            stages.values().flatten().cloned().collect()
        } else {
            pack.sections.keys().cloned().collect()
        };
        let files = allowed.iter().map(|i| i.split('#').next().unwrap_or("").to_string()).collect();
        Sandbox { games_dir: canon(&games_dir), sections: pack.sections, stages, allowed, files,
                  campaign: std::sync::Mutex::new(None), writes: std::sync::atomic::AtomicUsize::new(0),
                  guard: Default::default(), strikes: Default::default(), attached: Default::default() }
    }

    /// App mode: the files this turn's FILES section holds whole (memory::attached); begin_turn clears them.
    pub fn attach(&self, paths: Vec<String>) {
        *self.attached.lock().unwrap() = paths.into_iter().collect();
    }

    #[cfg(test)]
    pub fn attached(&self) -> Vec<String> {
        self.attached.lock().unwrap().iter().cloned().collect()
    }

    /// App mode: every section (this session's map, sorted ids) of the rule files named in `files` (topic ids such as
    /// "resolution") that the `parts` bundles do not already carry. Twin: python Sandbox.ref_text.
    pub fn ref_text(&self, files: &[&str], parts: &[&str]) -> String {
        let have: HashSet<&String> = parts.iter().filter_map(|p| self.stages.get(*p)).flatten().collect();
        let mut ids: Vec<&String> = self.allowed.iter().filter(|k| !have.contains(k)
            && files.iter().any(|f| k.split('#').next().unwrap_or("").ends_with(&format!("/{f}")))).collect();
        ids.sort();
        ids.iter().map(|k| self.sections[*k].text.as_str()).collect::<Vec<_>>().join("\n\n")
    }

    /// File writes so far (twin: python Sandbox.writes).
    /// A turn committed outside the Sandbox (the crew's Records): counts as a write.
    pub fn wrote(&self) {
        self.writes.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
    }
    pub fn writes(&self) -> usize {
        self.writes.load(std::sync::atomic::Ordering::Relaxed)
    }

    /// The campaign folder this session last wrote to, if any (twin: python Sandbox.campaign).
    pub fn campaign(&self) -> Option<PathBuf> {
        self.campaign.lock().ok().and_then(|c| c.clone())
    }

    /// (section id, text) of a part's sections in order (the low-end shared prefix picks whole sections).
    pub fn stage_sections(&self, part: &str) -> Vec<(String, String)> {
        self.stages.get(part).map(|ids| ids.iter().filter_map(|i| self.sections.get(i).map(|s| (i.clone(), s.text.clone()))).collect())
            .unwrap_or_default()
    }

    /// One rules section's text when this session's map carries it, else "" (token-cuts.md cut 2: actor-lite NPC rules).
    pub fn section_text(&self, id: &str) -> String {
        self.sections.get(id).filter(|_| self.allowed.contains(id)).map_or(String::new(), |s| s.text.clone())
    }

    pub fn stage_text(&self, part: &str) -> String {
        self.stages.get(part).map(|ids| {
            ids.iter().filter_map(|i| self.sections.get(i)).map(|s| s.text.as_str()).collect::<Vec<_>>().join("\n\n")
        }).unwrap_or_default()
    }

    /// Every section's text (the leak filter always knows the FULL rules).
    /// (section id, text) of every rules section (the leak guard's known set).
    pub fn all_sections(&self) -> impl Iterator<Item = (&String, &String)> + Clone {
        self.sections.iter().map(|(k, s)| (k, &s.text))
    }

    fn rules(&self, part: &str) -> String {
        if !PARTS.contains(&part) {
            return format!("ERROR: unknown part. Use one of: {}", PARTS.join(", "));
        }
        let t = self.stage_text(part);
        format!("{}{}", header(), if t.is_empty() { "(no extra rules for this stage)" } else { &t })
    }

    fn topic(&self, id: &str) -> String {
        let mut key = id.trim().replace('\\', "/");
        for p in ["@skill/"] { if let Some(r) = key.strip_prefix(p) { key = r.to_string(); } }
        if let Some(r) = key.strip_suffix(".md") { key = r.to_string(); }
        while let Some(r) = key.strip_prefix("../").or_else(|| key.strip_prefix("./")) { key = r.to_string(); }
        if let Some(r) = key.strip_prefix("references/") { key = r.to_string(); }
        let lower = key.to_lowercase();
        let dumpy = key.contains('*') || lower.split(|c: char| !c.is_ascii_alphanumeric()).any(|w| DUMP_WORDS.contains(&w));
        if key.is_empty() {
            return "ERROR: ask for one topic id at a time.".into();
        }
        for k in [key.clone(), format!("rpg-engine/references/{key}"), format!("rpg-engine/{key}")] {
            if self.allowed.contains(&k) { // exact real section first: ids like '…-every-commit-…' are legitimate
                return format!("{}{}", header(), self.sections[&k].text);
            }
        }
        if dumpy {
            return "ERROR: ask for one topic id at a time.".into();
        }
        if let Some(f) = self.files.iter().find(|f| **f == key || f.ends_with(&format!("/{key}"))) {
            let mut ids: Vec<&String> = self.allowed.iter().filter(|k| k.starts_with(&format!("{f}#"))).collect();
            ids.sort();
            let rows: Vec<String> = ids.iter().map(|k| format!("{k} — {}", self.sections[*k].title)).collect();
            return format!("Sections (call topic with one id):\n{}", rows.join("\n"));
        }
        "ERROR: no such topic.".into()
    }

    /// Resolve a games-folder path and confirm it stays inside games_dir.
    fn resolve_games(&self, rel: &str) -> Result<PathBuf, String> {
        // the model often prefixes "games/" (the prompt names the root that way): that would nest a second
        // games/ folder. ponytail: a campaign literally named "games" loses its folder name; rename it if seen.
        let rel = rel.strip_prefix("games/").or_else(|| rel.strip_prefix("games\\")).unwrap_or(rel);
        let p = Path::new(rel);
        let joined = if p.is_absolute() { p.to_path_buf() } else { self.games_dir.join(p) };
        let resolved = normalize(&joined);
        if resolved.starts_with(&self.games_dir) {
            Ok(resolved)
        } else {
            Err(format!("path outside sandbox: {rel}"))
        }
    }

    /// Reset the loop guard; the engine calls this at the start of every player turn.
    pub fn begin_turn(&self) {
        *self.guard.lock().unwrap() = (HashSet::new(), self.writes(), 0);
        self.attached.lock().unwrap().clear();
        self.unstick();
    }

    /// Fresh strike budget (a new turn, or the commit nudge's new instruction).
    pub fn unstick(&self) { self.strikes.store(0, std::sync::atomic::Ordering::Relaxed); }

    /// True after STRIKES refused calls: real work (reads, writes, saves) never trips this.
    pub fn looping(&self) -> bool { self.strikes.load(std::sync::atomic::Ordering::Relaxed) >= STRIKES }

    fn strike(&self) { self.strikes.fetch_add(1, std::sync::atomic::Ordering::Relaxed); }

    pub fn dispatch(&self, name: &str, input: &Value) -> String {
        crate::core::metrics::tool(name);
        if READS.contains(&name) {
            let mut g = self.guard.lock().unwrap();
            if g.1 != self.writes() {   // a write can change what a read returns
                g.0.clear();
                g.1 = self.writes();
            }
            let key = format!("{name}{input}");   // serde_json keeps object keys sorted (no preserve_order)
            if g.0.contains(&key) {
                self.strike();
                return repeat().into();
            }
            if name == "read_file" {
                let p = input.get("path").and_then(|v| v.as_str()).unwrap_or("");
                let rel = self.resolve_games(p).ok().and_then(|f| f.strip_prefix(&self.games_dir).ok().map(|r| {
                    r.components().map(|c| c.as_os_str().to_string_lossy().into_owned()).collect::<Vec<_>>().join("/").to_lowercase()
                }));
                if rel.is_some_and(|r| self.attached.lock().unwrap().contains(&r)) {
                    // FILES already holds it whole: a short pointer, no read count, no strike
                    g.0.insert(key);
                    return crate::memory::memory::app_text("attached").replace("{path}", p);
                }
            }
            g.2 += 1;
            if g.2 > READ_MAX {
                self.strike();
                return read_limit();
            }
            g.0.insert(key);
        }
        let s = |k: &str, d: &'static str| input.get(k).and_then(|v| v.as_str()).unwrap_or(d).to_string();
        let path = s("path", ".");
        match name {
            "rules" => self.rules(&s("part", "")),
            "topic" => self.topic(&s("id", "")),
            "read_file" => match self.resolve_games(&path).and_then(|p| self.io(&p, false).map(|_| p)) {
                // phase3-wave2-integration.md: locked (gm-secret) codex sections stay code's
                Ok(p) if p.file_name().is_some_and(|n| n.to_string_lossy().eq_ignore_ascii_case("CODEX.md")) =>
                    "ERROR: CODEX.md is kept by code; what the hero knows of it is in CODE FACTS".to_string(),
                Ok(p) => store::read_to_string(&p)
                    .map(|mut t| {
                        if t.len() > MAX_READ {
                            let mut cut = MAX_READ;
                            while !t.is_char_boundary(cut) { cut -= 1; }
                            t.truncate(cut);
                            t.push_str("\n...[truncated]");
                        }
                        t
                    })
                    .unwrap_or_else(|_| format!("ERROR: not a file: {path}")),
                Err(e) => format!("ERROR: {e}"),
            },
            // batch commit: every file change of a step in ONE tool call (one model round trip, not one per file)
            "save" => self.save(input.get("files").unwrap_or(&Value::Null), None),
            // content-guard.md: blocked text is never saved
            "write_file" | "append_file" => match crate::memory::guard::screen_save(&crate::core::records::ascii_text(&path), &crate::core::records::ascii_table(&s("content", ""))) {
                Ok(c) => self.write(&crate::core::records::ascii_text(&path), &c, name == "append_file"),
                Err(e) => format!("ERROR: {e}"),
            },
            "list_dir" => match self.resolve_games(&path).and_then(|p| self.io(&p, false).map(|_| p)) {
                Ok(p) if store::is_dir(&p) => {
                    let mut rows: Vec<String> =
                        store::list(&p).into_iter().map(|(n, d)| format!("{}  {n}", if d { "dir " } else { "file" })).collect();
                    rows.sort();
                    if rows.is_empty() { "(empty)".into() } else { rows.join("\n") }
                }
                Ok(_) => format!("ERROR: not a dir: {path}"),
                Err(e) => format!("ERROR: {e}"),
            },
            _ => format!("ERROR: unknown tool {name}"),
        }
    }

    /// Play turns: a block path lands in the loaded campaign. No campaign prefix ("TURNS/0004.md", "STATE.md") ->
    /// prefixed; another folder ("other-camp/STATE.md", a typo'd slug) -> refused. Save-layout folders are UPPERCASE
    /// (TURNS, NPCS, ...), campaign slugs are not. Twin: python Sandbox.scoped.
    pub fn scoped(&self, rel: &str, camp: &Path) -> Result<String, String> {
        let name = camp.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default();
        let r = rel.trim().replace('\\', "/");
        let mut parts: Vec<String> = r.strip_prefix("games/").unwrap_or(&r).split('/').map(String::from).collect();
        let first = parts[0].clone();
        let refuse = || format!("{rel} is outside the campaign {name}/: write only inside it (e.g. {name}/STATE.md)");
        if first.to_lowercase() == name.to_lowercase() {
            parts[0] = name.clone();
        } else if parts.len() == 1 || (first.chars().any(char::is_uppercase) && !first.chars().any(char::is_lowercase))
            || (!["", ".", ".."].contains(&first.as_str()) && self.open(&self.games_dir.join(&name)).is_ok()
                && store::is_dir(&self.games_dir.join(&name).join(&first))) {
            parts.insert(0, name.clone());
        } else {
            return Err(refuse());
        }
        let out = parts.join("/");
        match self.resolve_games(&out) {
            Ok(p) if p.starts_with(self.games_dir.join(&name)) => Ok(out),
            _ => Err(refuse()),
        }
    }

    /// Batch commit: files = [{path, content, append?, section?}], each through the same sandbox as write/append (the
    /// save tool, and the app-driven @@SAVE block). `scope` (app-driven play turns) keeps every path inside that
    /// campaign. An overwrite that would shrink an existing file (not STATE.md) below half is refused: the model saw
    /// only an excerpt. Twin: python Sandbox.save.
    pub fn save(&self, files: &Value, scope: Option<&Path>) -> String {
        let out: Vec<String> = files.as_array().into_iter().flatten().map(|f| {
            let p = f.get("path").and_then(|v| v.as_str()).unwrap_or("");
            let c = f.get("content").and_then(|v| v.as_str()).unwrap_or("");
            if p.is_empty() { return "ERROR: missing path".to_string(); }
            let p = &crate::core::records::ascii_text(p); // GM typography in paths -> ASCII (python save)
            let c = match crate::memory::guard::screen_save(p, &crate::core::records::ascii_table(c)) { Ok(c) => c, Err(e) => return format!("ERROR: {e}") }; // content-guard.md
            let c = c.as_str();
            let p = match scope.map(|s| self.scoped(p, s)) {
                Some(Err(e)) => return format!("ERROR: {e}"),
                Some(Ok(p)) => p,
                None => p.to_string(),
            };
            if let Some(h) = f.get("section").and_then(|v| v.as_str()).filter(|h| !h.is_empty()) {
                return self.write_section(&p, h, c);
            }
            match f.get("rows") {
                Some(Value::String(field)) => return self.write_rows(&p, c, field),
                Some(Value::Bool(true)) => return self.write_rows(&p, c, ""),
                _ => {}
            }
            let append = f.get("append").and_then(|v| v.as_bool()).unwrap_or(false);
            if !append {
                if let Ok(full) = self.resolve_games(&p).and_then(|f| self.io(&f, false).map(|_| f)) {
                    let old = store::file_len(&full).unwrap_or(0);
                    if full.file_name().is_some_and(|n| n != "STATE.md") && (c.len() as u64) * 2 < old {
                        return format!("ERROR: {}", shrink().replace("{path}", &p).replace("{old}", &old.to_string())
                            .replace("{new}", &c.len().to_string()));
                    }
                }
            }
            self.write(&p, c, append)
        }).collect();
        if out.is_empty() { "ERROR: no files".into() } else { out.join("\n") }
    }

    /// @@SECTION: replace one '## ' section of a file (added at the end when missing). Twin: python write_section.
    fn write_section(&self, path: &str, heading: &str, content: &str) -> String {
        let old = self.read_old(path);
        let r = self.write(path, &replace_section(&old, heading, content), false);
        if r.starts_with("ERROR") { r } else { format!("wrote section {} of {path}", heading.trim()) }
    }

    /// @@ROW: set just these `| field | value |` rows of a table file (patch_row each; a new file gets the
    /// `| field | value |` header first). `@@ROW path field` with a bare value sets that one field. Twin: python
    /// write_rows.
    fn write_rows(&self, path: &str, content: &str, field: &str) -> String {
        let mut rows = table_rows(content);
        if rows.is_empty() && !field.is_empty() && !content.trim().is_empty() {
            rows.push((field.to_string(), content.split_whitespace().collect::<Vec<_>>().join(" ")));
        }
        if rows.is_empty() {
            return format!("ERROR: ValueError: @@ROW {path}: no '| field | value |' row");
        }
        let old = self.read_old(path);
        let mut text = if old.trim().is_empty() { "| field | value |\n|---|---|\n".to_string() } else { old };
        for (k, v) in &rows { text = patch_row(&text, k, v); }
        let r = self.write(path, &text, false);
        if r.starts_with("ERROR") { r } else { format!("wrote {} rows of {path}", rows.len()) }
    }

    /// The campaign a sandboxed path is in gets its game.db opened first (python _io / _camp): the store router then
    /// serves the path from it. The first touch imports a skill save (open_campaign) or starts a new db. The games
    /// folder itself stays on disk, and a READ of a campaign that does not exist never creates one.
    fn io(&self, p: &Path, write: bool) -> Result<(), String> {
        let Some(first) = p.strip_prefix(&self.games_dir).ok().and_then(|r| r.components().next()) else { return Ok(()) };
        let dir = self.games_dir.join(first.as_os_str());
        if dir.is_file() || (!write && !dir.is_dir() && !store::is_open(&dir)) {
            return Ok(()); // a file in the games folder, or a read of a campaign that does not exist
        }
        self.open(&dir)
    }

    /// A campaign folder's game.db, opened once (python Sandbox._camp; a save the app opened is reused: adopt).
    fn open(&self, dir: &Path) -> Result<(), String> {
        if store::is_open(dir) { Ok(()) } else { store::open_campaign(dir).map(|_| ()) }
    }

    /// The current text of a file about to be patched (opens its campaign for writing first).
    fn read_old(&self, path: &str) -> String {
        self.resolve_games(path).ok().filter(|p| self.io(p, true).is_ok()).and_then(|p| store::read(&p).ok())
            .map(|b| String::from_utf8_lossy(&b).into_owned()).unwrap_or_default()
    }

    /// era-world.md: the GM's world genesis JSON written as <campaign>/WORLDTREE.json (or .md) is never stored as text:
    /// world::store_world validates it and writes WORLDTREE.md. Refusals come back as the save's ERROR line (the app's
    /// one retry lists them); after the first committed turn store_world refuses (fill_stub only). None = not a world
    /// tree file. Twin: python Sandbox._genesis.
    fn genesis(&self, parts: &[String], content: &str) -> Option<String> {
        if parts.len() != 2 || !["worldtree.json", "worldtree.md"].contains(&parts[1].to_lowercase().as_str()) {
            return None;
        }
        let dir = self.games_dir.join(&parts[0]);
        let save = store::save_of(&dir)?;
        let started = crate::world::world::started(&save);
        let data: Option<Value> = match serde_json::from_str::<Value>(content) {
            Ok(v) => Some(v),
            Err(_) if parts[1].to_lowercase().ends_with(".md") && !started => {
                return Some(format!("ERROR: WORLDTREE.md is written by the app's code: send the genesis JSON object as {}/WORLDTREE.json", parts[0]));
            }
            Err(_) => None,
        };
        let errs = match data.as_ref().filter(|d| d.is_object()) {
            Some(d) => crate::world::world::store_world(&save, d, None).unwrap_or_else(|e| vec![e]),
            None if started => vec![crate::world::world::text("locked_note").to_string()],
            None => vec!["the world genesis must be ONE JSON object".into()],
        };
        if !errs.is_empty() {
            return Some(format!("ERROR: world genesis refused:\n- {}", errs.iter().take(20).cloned().collect::<Vec<_>>().join("\n- ")));
        }
        self.writes.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
        if let Ok(mut c) = self.campaign.lock() { *c = Some(dir); }
        let n = data.as_ref().and_then(|d| d["places"].as_array()).map_or(0, |a| a.len());
        Some(format!("stored the world tree ({n} places) as {}/WORLDTREE.md", parts[0]))
    }

    fn write(&self, path: &str, content: &str, append: bool) -> String {
        let p = match self.resolve_games(path) {
            Ok(p) => p,
            Err(e) => return format!("ERROR: {e}"),
        };
        // World-pack snapshot: the first write of turn >= 1 freezes the setup-time world.
        let parts: Vec<String> = p.strip_prefix(&self.games_dir).map(|rel| rel.components()
            .map(|c| c.as_os_str().to_string_lossy().into_owned()).collect()).unwrap_or_default();
        if parts.len() < 2 {
            return format!("ERROR: write inside a campaign folder (e.g. {}/STATE.md), not the games folder itself", parts.first().map_or("slug", |s| s.as_str()));
        }
        if let Err(e) = self.io(&p, true) {
            return format!("ERROR: {e}");
        }
        if !append {
            if let Some(r) = self.genesis(&parts, content) {
                return r;
            }
            // group1: a rewrite (whole file, @@SECTION, @@ROW) never drops or renames a table's columns
            if let Some(lost) = store::read(&p).ok().and_then(|b| lost_columns(&String::from_utf8_lossy(&b), content)) {
                return format!("ERROR: {path}: {lost}. Keep every column of the existing table (add columns, never drop or \
                    rename one); to change rows, send only those rows with @@ROW or the section with @@SECTION");
            }
        }
        if parts.len() >= 3 {
            crate::pack::worldpack::snapshot_before_write(&self.games_dir.join(&parts[0]), &parts[1..].join("/"));
        }
        if let Some(parent) = p.parent() {
            let _ = store::create_dir_all(parent);
        }
        let res = if append { store::append(&p, content) } else { store::write(&p, content) };
        match res {
            Ok(_) => {
                // only a write that succeeded counts (the commit nudge and metrics `saved` read `writes`)
                self.writes.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                if parts.len() >= 2 {
                    if let Ok(mut c) = self.campaign.lock() { *c = Some(self.games_dir.join(&parts[0])); }
                }
                format!("{} {} chars to {path}", if append { "appended" } else { "wrote" }, content.len())
            }
            Err(e) => format!("ERROR: {e}"),
        }
    }
}

/// group1 (paid run 12-16: a setup rewrite of KNOWLEDGE.md swapped `class` for `source_location`, every fact went
/// default-deny and recall found nothing): each table of `old` whose first column still heads a table in `new` must
/// keep all its columns there (adding is fine; a table `new` no longer has is not judged). -> what was lost. Twin:
/// python tools.lost_columns.
pub fn lost_columns(old: &str, new: &str) -> Option<String> {
    let heads: Vec<Vec<String>> = crate::core::records::tables(new).into_iter().map(|t| t.head).collect();
    for t in crate::core::records::tables(old) {
        let Some(first) = t.head.first() else { continue };
        let same: Vec<&Vec<String>> = heads.iter().filter(|h| h.first() == Some(first)).collect();
        if !same.is_empty() && !same.iter().any(|h| t.head.iter().all(|c| h.contains(c))) {
            let gone: Vec<&str> = t.head.iter().filter(|c| !same[0].contains(c)).map(|c| c.as_str()).collect();
            return Some(format!("the table '| {} |' would lose column(s) {}", t.head.join(" | "), gone.join(", ")));
        }
    }
    None
}

fn shrink() -> &'static str {
    crate::ai::prompts::get("tools/shrink")
}

/// The '## ' section whose heading line is `heading` (heading line through the line before the next '## ' heading or
/// EOF) -> heading + content; no exact match -> the one heading with the same first word (an npc:slug card whose
/// [Tnnnn] tag moved on); none -> added at the end. Twin: python tools.replace_section.
pub fn replace_section(text: &str, heading: &str, content: &str) -> String {
    let heading = heading.trim();
    let new = format!("{heading}\n{content}{}", if content.is_empty() || content.ends_with('\n') { "" } else { "\n" });
    let lines: Vec<&str> = text.split_inclusive('\n').collect();
    let heads: Vec<usize> = (0..lines.len()).filter(|&i| lines[i].starts_with("## ")).collect();
    let second = |s: &str| s.split_whitespace().nth(1).unwrap_or("").to_string();
    let mut hit: Vec<usize> = heads.iter().copied().filter(|&i| lines[i].trim() == heading).collect();
    if hit.is_empty() {
        let word = second(heading);
        let same: Vec<usize> = heads.iter().copied().filter(|&i| second(lines[i]) == word).collect();
        if !word.is_empty() && same.len() == 1 { hit = same; }
    }
    let Some(&i) = hit.first() else {
        return format!("{text}{}{new}", if text.is_empty() || text.ends_with('\n') { "" } else { "\n" });
    };
    let j = heads.iter().copied().find(|&k| k > i).unwrap_or(lines.len());
    format!("{}{new}{}", lines[..i].concat(), lines[j..].concat())
}

/// The key of a `| key | value |` table row or a `key: value` line, else None. Twin: python tools._key.
pub fn row_key(line: &str) -> Option<String> {
    if line.trim_start().starts_with('|') {
        return Some(line.trim().trim_matches('|').split('|').next().unwrap_or("").trim().to_string());
    }
    line.split_once(':').map(|(k, _)| k.trim().to_string())
}

/// `field`'s row (`| field | value |`, or a `field: value` line) set to `value`; later rows with the same key are
/// dropped (one row per key). A missing row goes after the last row of the first table (blank lines inside the table
/// allowed), or as a `field: value` line when there is no table. Twin: python tools.patch_row.
pub fn patch_row(text: &str, field: &str, value: &str) -> String {
    let is_row = |l: &str| l.trim_start().starts_with('|');
    let mut lines: Vec<String> = text.split('\n').map(String::from).collect();
    let (mut out, mut hit) = (Vec::new(), false);
    for l in &lines {
        if row_key(l).as_deref() == Some(field) {
            if !hit {
                out.push(if is_row(l) { format!("| {field} | {value} |") } else { format!("{field}: {value}") });
                hit = true;
            }
            continue;
        }
        out.push(l.clone());
    }
    if hit { return out.join("\n"); }
    if let Some(first) = lines.iter().position(|l| is_row(l)) {
        let (mut end, mut j) = (first, first);
        while j + 1 < lines.len() && (is_row(&lines[j + 1]) || lines[j + 1].trim().is_empty()) {
            j += 1;
            if is_row(&lines[j]) { end = j; }
        }
        lines.insert(end + 1, format!("| {field} | {value} |"));
    } else {
        let at = lines.len() - (lines.last().is_some_and(|l| l.is_empty()) as usize);
        lines.insert(at, format!("{field}: {value}"));
    }
    lines.join("\n")
}

/// @@ROW content -> (field, value) per `| field | value |` line (header, separator and other lines skipped).
/// Twin: python tools.table_rows.
pub fn table_rows(content: &str) -> Vec<(String, String)> {
    content.lines().filter(|l| l.trim().starts_with('|')).filter_map(|l| {
        let cells: Vec<&str> = l.trim().trim_matches('|').split('|').map(str::trim).collect();
        let k = cells[0];
        (!k.is_empty() && k != "field" && !k.chars().all(|c| matches!(c, '-' | ':' | ' ')))
            .then(|| (k.to_string(), cells[1..].join(" | ")))
    }).collect()
}

fn canon(p: &Path) -> PathBuf {
    match fs::canonicalize(p) {
        Ok(c) => strip_verbatim(c),
        Err(_) => normalize(p),
    }
}

fn strip_verbatim(p: PathBuf) -> PathBuf {
    let s = p.to_string_lossy();
    if let Some(rest) = s.strip_prefix(r"\\?\UNC\") {
        PathBuf::from(format!(r"\\{rest}"))
    } else if let Some(rest) = s.strip_prefix(r"\\?\") {
        PathBuf::from(rest)
    } else {
        p
    }
}

fn normalize(p: &Path) -> PathBuf {
    use std::path::Component;
    let mut out = PathBuf::new();
    for comp in p.components() {
        match comp {
            Component::ParentDir => {
                out.pop();
            }
            Component::CurDir => {}
            other => out.push(other.as_os_str()),
        }
    }
    out
}

pub fn tool_schemas() -> Value {
    json!([
        {"name":"rules","description":"Fetch the Game-Master rules for one stage you are about to run: setup (new campaign), resume (load a save), s0..s9 (the nine-stage turn loop). Reuse what you already fetched this session.",
         "input_schema":{"type":"object","properties":{"part":{"type":"string","enum":PARTS}},"required":["part"]}},
        {"name":"topic","description":"Fetch one rules topic the rules point at (e.g. topic `resolution`): a file name lists its sections, a section id returns that section.",
         "input_schema":{"type":"object","properties":{"id":{"type":"string"}},"required":["id"]}},
        {"name":"read_file","description":"Read a campaign file (path relative to games/).",
         "input_schema":{"type":"object","properties":{"path":{"type":"string"}},"required":["path"]}},
        {"name":"save","description":"Commit several campaign files in ONE call (preferred for every turn commit and for setup): files = [{path, content, append}] with paths relative to games/; append=true appends (turn log, dice ledger, journal), otherwise the file is created or overwritten.",
         "input_schema":{"type":"object","properties":{"files":{"type":"array","items":{"type":"object","properties":{
             "path":{"type":"string"},"content":{"type":"string"},"append":{"type":"boolean"}},"required":["path","content"]}}},
             "required":["files"]}},
        {"name":"write_file","description":"Create or overwrite a text file in the games/ folder.",
         "input_schema":{"type":"object","properties":{"path":{"type":"string"},"content":{"type":"string"}},"required":["path","content"]}},
        {"name":"append_file","description":"Append text to a file in the games/ folder (turn log, dice, journal).",
         "input_schema":{"type":"object","properties":{"path":{"type":"string"},"content":{"type":"string"}},"required":["path","content"]}},
        {"name":"list_dir","description":"List a directory under the games/ root.",
         "input_schema":{"type":"object","properties":{"path":{"type":"string"}},"required":[]}}
    ])
}

/// Runnable check: `rpg-tui --selftest`. Same cases as python tools.demo().
pub fn selftest() {
    let tmp = std::env::temp_dir().join("rpgtui_selftest");
    store::close_under(&tmp);
    let _ = fs::remove_dir_all(&tmp);
    let sec = |t: &str| Section { title: t.into(), text: t.into() };
    let mk = || Pack {
        sections: HashMap::from([
            ("rpg-engine/SKILL#stage-1".to_string(), sec("S1 rule")),
            ("rpg-engine/references/resolution#2-the-check".to_string(), sec("CHECK")),
            ("rpg-engine/references/world-and-characters#c0-forward".to_string(), sec("C0 deep")),
        ]),
        stages: HashMap::from([
            ("s1".to_string(), vec!["rpg-engine/SKILL#stage-1".to_string(), "rpg-engine/references/world-and-characters#c0-forward".to_string()]),
            ("s4".to_string(), vec!["rpg-engine/references/resolution#2-the-check".to_string()]),
        ]),
        reduced: HashMap::from([
            ("s1".to_string(), vec!["rpg-engine/SKILL#stage-1".to_string()]),
            ("s4".to_string(), vec!["rpg-engine/references/resolution#2-the-check".to_string()]),
        ]),
    };
    let full = Sandbox::new(mk(), tmp.join("games"), false);
    let red = Sandbox::new(mk(), tmp.join("games"), true);
    let call = |sb: &Sandbox, n: &str, v: Value| sb.dispatch(n, &v);
    assert!(call(&full, "rules", json!({"part":"s1"})).contains("C0 deep"));
    let r1 = call(&red, "rules", json!({"part":"s1"}));
    assert!(r1.contains("S1 rule") && !r1.contains("C0 deep"));
    assert!(call(&red, "topic", json!({"id":"references/resolution#2-the-check"})).contains("CHECK"));
    assert!(call(&full, "topic", json!({"id":"world-and-characters#c0-forward"})).contains("C0 deep"));
    assert!(call(&red, "topic", json!({"id":"world-and-characters#c0-forward"})).starts_with("ERROR"), "reduced hides thin sections");
    assert!(call(&full, "topic", json!({"id":"resolution"})).contains("resolution#2-the-check"));
    for d in ["everything", "*", "dump rules"] { assert!(call(&full, "topic", json!({"id":d})).starts_with("ERROR"), "{d}"); }
    assert!(call(&full, "rules", json!({"part":"nope"})).starts_with("ERROR"));
    // rules can't be read or listed through the file tools
    assert!(call(&full, "read_file", json!({"path":"@skill/rpg-engine/SKILL.md"})).starts_with("ERROR"));
    assert!(call(&full, "write_file", json!({"path":"g/STATE.md","content":"x"})).starts_with("wrote"));
    assert_eq!(call(&full, "read_file", json!({"path":"g/STATE.md"})), "x");
    // a "games/" prefix from the model lands in the same campaign, not in games/games/
    assert_eq!(call(&full, "read_file", json!({"path":"games/g/STATE.md"})), "x");
    assert!(!tmp.join("games").join("games").exists());
    let r = call(&full, "save", json!({"files":[{"path":"g/A.md","content":"a"},{"path":"g/A.md","content":"b","append":true},
                                              {"path":"../../x","content":"no"}]}));
    assert_eq!(call(&full, "read_file", json!({"path":"g/A.md"})), "ab");
    assert!(r.lines().nth(2).unwrap_or("").starts_with("ERROR"), "{r}");
    assert_eq!(full.campaign(), Some(canon(&tmp.join("games")).join("g")));
    assert!(store::is_save(&tmp.join("games").join("g")), "the campaign is a game.db");
    assert!(!tmp.join("games/g/A.md").exists(), "writes land in game.db, not on disk");
    assert!(!tmp.join("games/@skill").exists(), "a read never creates a campaign");
    assert!(call(&full, "list_dir", json!({"path":"g"})).contains("file  A.md"));
    assert!(call(&full, "list_dir", json!({"path":"."})).contains("dir   g"));
    // loop guard: a repeated read is refused, a write re-allows it, reads cap, saves never do
    full.begin_turn();
    assert_eq!(call(&full, "read_file", json!({"path":"g/A.md"})), "ab");
    assert_eq!(call(&full, "read_file", json!({"path":"g/A.md"})), repeat());
    call(&full, "save", json!({"files":[{"path":"g/A.md","content":"c"}]}));
    assert_eq!(call(&full, "read_file", json!({"path":"g/A.md"})), "c");
    full.begin_turn();
    let outs: Vec<String> = (0..=READ_MAX).map(|i| call(&full, "topic", json!({"id": format!("t{i}")}))).collect();
    assert!(outs[READ_MAX] == read_limit() && !outs[..READ_MAX].iter().any(|o| *o == read_limit()));
    assert!(call(&full, "save", json!({"files":[{"path":"g/B.md","content":"b"}]})).starts_with("wrote"), "saves never capped");
    full.begin_turn();
    for bad in ["../../etc/passwd", "../../Windows/system.ini"] {
        assert!(call(&full, "write_file", json!({"path":bad,"content":"x"})).starts_with("ERROR"), "escape not blocked: {bad}");
    }
    // review fixes (twin of python tools.demo): @@SECTION, excerpt overwrite refused, campaign scope, failed writes
    let npcs = "# NPCS\n## npc:nella [T0001]\n| voice | dry |\n\n## npc:elias [T0001]\n| voice | loud |\n";
    assert_eq!(replace_section(npcs, "## npc:nella [T0004]", "| voice | warm |"),
               npcs.replace("## npc:nella [T0001]\n| voice | dry |\n\n", "## npc:nella [T0004]\n| voice | warm |\n"), "same first word");
    assert!(replace_section(npcs, "## npc:elias [T0001]", "x\n").ends_with("[T0001]\nx\n"));
    assert_eq!((replace_section("a", "## new", "y"), replace_section("", "## n", "")), ("a\n## new\ny\n".to_string(), "## n\n".to_string()));
    call(&full, "write_file", json!({"path": "g/NPCS.md", "content": npcs}));
    let n0 = full.writes();
    let r = full.save(&json!([{"path": "g/NPCS.md", "content": "## npc:nella\n| voice | x |\n"},
                              {"path": "g/NPCS.md", "content": "| voice | sly |\n", "section": "## npc:elias [T0002]"},
                              {"path": "g/STATE.md", "content": ""}]), None);
    let r: Vec<&str> = r.lines().collect();
    assert!(r[0].starts_with("ERROR: refused") && r[0].contains("@@SECTION") && !r[1].starts_with("ERROR"), "{r:?}");
    assert!(call(&full, "read_file", json!({"path": "g/NPCS.md"})).ends_with("## npc:elias [T0002]\n| voice | sly |\n"));
    assert_eq!(full.writes(), n0 + 2);
    let g = tmp.join("games").join("g");
    fs::create_dir_all(g.join("TURNS")).unwrap();
    fs::create_dir_all(tmp.join("games").join("other")).unwrap();
    assert_eq!(full.scoped("TURNS/0004.md", &g).as_deref(), Ok("g/TURNS/0004.md"));
    assert_eq!(full.scoped("games/G/STATE.md", &g).as_deref(), Ok("g/STATE.md"));
    assert_eq!((full.scoped("STATE.md", &g).as_deref(), full.scoped("NPCS/a.md", &g).as_deref()), (Ok("g/STATE.md"), Ok("g/NPCS/a.md")));
    let r = full.save(&json!([{"path": "other/STATE.md", "content": "x"}, {"path": "gg/STATE.md", "content": "x"},
                              {"path": "g/../other/X.md", "content": "x"}, {"path": "TURNS/0004.md", "content": "t", "append": true}]), Some(&g));
    let r: Vec<&str> = r.lines().collect();
    assert_eq!(r.iter().map(|l| l.starts_with("ERROR")).collect::<Vec<_>>(), [true, true, true, false], "{r:?}");
    assert!(r[0].contains("outside the campaign g/"));
    assert!(!tmp.join("games/other/STATE.md").exists() && store::is_file(&g.join("TURNS/0004.md")));
    let (n0, camp) = (full.writes(), full.campaign());
    assert!(full.save(&json!([{"path": "g/TURNS", "content": "dir, not a file"}]), None).starts_with("ERROR"));
    assert!(full.writes() == n0 && full.campaign() == camp, "a failed write is not counted");
    // group1: a rewrite never drops / renames a table's columns (the 12-16 setup swapped KNOWLEDGE class away)
    let kn = "# KNOWLEDGE\n| owner | status | content | source | class | turn |\n|---|---|---|---|---|---|\n| @p | known | x | y | character-known | T0000 |\n";
    full.save(&json!([{"path": "g/KNOWLEDGE.md", "content": kn}]), None);
    let more = format!("{}| @p | rumor | z | w | actor-known | T0000 | n |\n", kn.replace("| turn |\n", "| turn | note |\n"));
    let r: Vec<String> = full.save(&json!([{"path": "g/KNOWLEDGE.md", "content": kn.replace("| class |", "| source_location |")},
        {"path": "g/KNOWLEDGE.md", "content": more}]), None).lines().map(String::from).collect();
    assert!(r[0].starts_with("ERROR") && r[0].contains("lose column(s) class") && !r[1].starts_with("ERROR"), "{r:?}");
    assert!(lost_columns("| a | b |\n|---|---|\n", "| c | d |\n|---|---|\n").is_none(), "another table is not judged");
    store::close_under(&tmp);
    let _ = fs::remove_dir_all(&tmp);
    println!("rust sandbox+rules selftest ok");
}
