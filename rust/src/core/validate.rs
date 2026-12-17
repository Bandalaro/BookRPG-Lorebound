//! validate.rs — native Rust port of the RPG-Engine Node save-validator
//! (engine/lib/md.mjs + validate.mjs + project.mjs::{parseEnvelope,latestTurn,derive,compare}
//! + preflight.mjs). READ-ONLY: never mutates a save. std-only, no new deps (serde_json is
//! already in the crate; the Node regexes are simple enough to hand-roll).
//!
//! Semantics are matched exactly to the Node source: first-wins STATE fields, int-vs-string
//! drift compare, turns numbered 1..N, the TURN/TURN_BRANCH regexes.

use serde_json::{json, Value};
use std::fs;
use std::path::{Path, PathBuf};

// ---------------------------------------------------------------------------
// md core (md.mjs)
// ---------------------------------------------------------------------------

pub(crate) const HOLDER: &[&str] = &["owner", "holder", "entity", "who"];
pub(crate) const FACT: &[&str] = &["content", "fact", "claim", "belief", "statement"];
pub(crate) const KLASS: &[&str] = &["class", "visibility"];
pub(crate) const FROM: &[&str] = &["source", "from", "subject"];
pub(crate) const TO: &[&str] = &["target", "to", "object"];
pub(crate) const KEY: &[&str] = &["field", "key"];
pub(crate) const VALUE: &[&str] = &["value", "val"];

/// CAMPAIGN.md content_rating: (value, New Game label, art level) -- mirrors engine_native.RATINGS.
/// 'standard' (every old save) = teen. No save migration.
pub const RATINGS: [(&str, &str, &str); 3] =
    [("all-ages", "All ages", "modest"), ("standard", "Standard", "teen"), ("mature-18", "Mature 18+", "mature")];

/// '`standard`' / 'mature-18 (standard | mature-18)' -> its first word, lowercased ("" if none).
pub fn rating_value(raw: &str) -> String {
    raw.replace('`', "").split_whitespace().next().unwrap_or("").to_lowercase()
}

/// The art level for a content_rating: modest / teen / mature (blank or unknown = standard = teen).
pub fn rating_art(raw: &str) -> &'static str {
    let v = rating_value(raw);
    RATINGS.iter().find(|r| r.0 == v).map_or("teen", |r| r.2)
}

/// content_rating as the campaign may run it (educational-genre.md): `genre_lens: educational` never runs mature-18
/// (or an unknown value) -- it reads as standard, or all-ages in `educational_mode: kids`. Else the raw value.
pub fn clamp_rating(camp: &[(String, String)]) -> String {
    let raw = map_get(camp, "content_rating").unwrap_or("");
    if rating_value(map_get(camp, "genre_lens").unwrap_or("")) == "educational" && !matches!(rating_value(raw).as_str(), "all-ages" | "standard") {
        return if rating_value(map_get(camp, "educational_mode").unwrap_or("")) == "kids" { "all-ages" } else { "standard" }.into();
    }
    raw.to_string()
}

/// The campaign's clamped content_rating ("" when the save names none).
pub fn campaign_rating(game_dir: &Path) -> String { clamp_rating(&md_fields(&game_dir.join("CAMPAIGN.md"))) }

/// A parsed markdown table row: header(lowercased)->cell, plus the raw trimmed line.
pub(crate) struct Row {
    cells: Vec<(String, String)>, // (header-or-colN, value)
    pub(crate) raw: String,
}
impl Row {
    /// (header, value) pairs in column order.
    pub(crate) fn pairs(&self) -> &[(String, String)] {
        &self.cells
    }
    pub(crate) fn get(&self, key: &str) -> Option<&str> {
        self.cells.iter().find(|(k, _)| k == key).map(|(_, v)| v.as_str())
    }
    /// md.pick: first non-empty value among the synonym names.
    pub(crate) fn pick(&self, names: &[&str]) -> Option<&str> {
        for n in names {
            if let Some(v) = self.get(n) {
                if !v.is_empty() {
                    return Some(v);
                }
            }
        }
        None
    }
}

pub(crate) fn read(path: &Path) -> Option<String> {
    crate::core::store::read_to_string(path).ok()
}

/// Split a `| a | b |` line into trimmed cells (mirrors md.mjs `cells`).
fn cells(line: &str) -> Vec<String> {
    let s = line.trim();
    let s = s.strip_prefix('|').unwrap_or(s);
    let s = s.strip_suffix('|').unwrap_or(s);
    s.split('|').map(|c| c.trim().to_string()).collect()
}

/// A separator row: starts with `|` and every cell is a `:?-+:?` rule.
fn is_sep(line: &str) -> bool {
    let s = line.trim();
    if !s.starts_with('|') {
        return false;
    }
    let cs = cells(s);
    !cs.is_empty() && cs.iter().all(|c| is_dash_rule(c))
}

fn is_dash_rule(c: &str) -> bool {
    // /^:?-{1,}:?$/  — optional leading colon, 1+ dashes, optional trailing colon.
    let b = c.as_bytes();
    let mut i = 0;
    if i < b.len() && b[i] == b':' {
        i += 1;
    }
    let dash_start = i;
    while i < b.len() && b[i] == b'-' {
        i += 1;
    }
    if i == dash_start {
        return false; // need at least one dash
    }
    if i < b.len() && b[i] == b':' {
        i += 1;
    }
    i == b.len()
}

/// parseTables: every markdown table row as a Row keyed by lowercased header.
pub(crate) fn parse_tables(text: &str) -> Vec<Row> {
    let mut rows = Vec::new();
    let lines: Vec<&str> = text.split('\n').map(|l| l.trim_end_matches('\r')).collect();
    let mut i = 0;
    while i < lines.len() {
        if !lines[i].trim().starts_with('|') {
            i += 1;
            continue;
        }
        let mut block: Vec<&str> = Vec::new();
        while i < lines.len() && lines[i].trim().starts_with('|') {
            block.push(lines[i]);
            i += 1;
        }
        let sep = block.iter().position(|l| is_sep(l));
        let (header, data): (Vec<String>, &[&str]) = match sep {
            None => (cells(block[0]), &block[1..]),
            Some(s) => {
                let hidx = if s >= 1 { s - 1 } else { 0 };
                (cells(block[hidx]), &block[s + 1..])
            }
        };
        let hdr: Vec<String> = header.iter().map(|h| h.to_lowercase()).collect();
        for l in data {
            if is_sep(l) {
                continue;
            }
            let c = cells(l);
            let mut cell_pairs = Vec::with_capacity(c.len());
            for (k, val) in c.iter().enumerate() {
                let key = hdr.get(k).cloned().unwrap_or_else(|| format!("col{k}"));
                cell_pairs.push((key, val.clone()));
            }
            rows.push(Row { cells: cell_pairs, raw: l.trim().to_string() });
        }
    }
    rows
}

/// colonFields: `key: value` lines outside tables/code-fences/headings/lists/quotes.
pub(crate) fn colon_fields(text: &str) -> Vec<(String, String)> {
    let mut out = Vec::new();
    let mut fenced = false;
    for raw in text.split('\n') {
        let line = raw.trim();
        if line.starts_with("```") {
            fenced = !fenced;
            continue;
        }
        if fenced
            || line.starts_with('|')
            || line.starts_with('#')
            || line.starts_with('-')
            || line.starts_with('>')
        {
            continue;
        }
        if let Some((k, v)) = parse_colon_line(line) {
            out.push((k, v));
        }
    }
    out
}

/// /^([A-Za-z][A-Za-z0-9_]*)\s*:\s*(.+?)\s*$/ , key lowercased.
fn parse_colon_line(line: &str) -> Option<(String, String)> {
    let b = line.as_bytes();
    if b.is_empty() || !b[0].is_ascii_alphabetic() {
        return None;
    }
    let mut i = 1;
    while i < b.len() && (b[i].is_ascii_alphanumeric() || b[i] == b'_') {
        i += 1;
    }
    let key = &line[..i];
    // optional whitespace, then ':'
    let mut j = i;
    while j < b.len() && (b[j] == b' ' || b[j] == b'\t') {
        j += 1;
    }
    if j >= b.len() || b[j] != b':' {
        return None;
    }
    j += 1;
    while j < b.len() && (b[j] == b' ' || b[j] == b'\t') {
        j += 1;
    }
    let val = line[j..].trim();
    if val.is_empty() {
        return None; // (.+?) requires at least one char
    }
    Some((key.to_lowercase(), val.to_string()))
}

/// stateFields: colon lines + a field/value table, in that order.
fn state_fields(game_dir: &Path) -> Vec<(String, String)> {
    md_fields(&game_dir.join("STATE.md"))
}

/// Colon lines + field/value table rows of any save .md (STATE, CAMPAIGN, CHARACTER).
pub(crate) fn md_fields(path: &Path) -> Vec<(String, String)> {
    md_fields_text(&read(path).unwrap_or_default())
}

/// md_fields over text already in hand (the game.db doc body).
pub(crate) fn md_fields_text(text: &str) -> Vec<(String, String)> {
    let mut out = colon_fields(text);
    for d in parse_tables(text) {
        if let (Some(k), Some(v)) = (d.pick(KEY), d.pick(VALUE)) {
            out.push((k.to_lowercase(), v.to_string()));
        }
    }
    out
}

/// stateMap: first-wins map of STATE fields (top of file wins).
pub(crate) fn state_map(game_dir: &Path) -> Vec<(String, String)> {
    let mut m: Vec<(String, String)> = Vec::new();
    for (k, v) in state_fields(game_dir) {
        if !m.iter().any(|(ek, _)| *ek == k) {
            m.push((k, v));
        }
    }
    m
}

pub(crate) fn map_get<'a>(m: &'a [(String, String)], key: &str) -> Option<&'a str> {
    m.iter().find(|(k, _)| k == key).map(|(_, v)| v.as_str())
}

pub(crate) struct TurnFile {
    pub(crate) num: i64,
    pub(crate) path: PathBuf,
    pub(crate) misnamed: bool,
}

/// listTurnFiles: every turn file under TURNS/ (incl book-*/). num=-1 for misnamed w/o digits.
pub(crate) fn list_turn_files(game_dir: &Path) -> Vec<TurnFile> {
    let base = game_dir.join("TURNS");
    let mut out = Vec::new();
    walk_turns(&base, &mut out);
    out
}

fn walk_turns(dir: &Path, out: &mut Vec<TurnFile>) {
    for (name, is_dir) in crate::core::store::list(dir) {
        let p = dir.join(&name);
        if is_dir {
            walk_turns(&p, out);
            continue;
        }
        // canonical: ^T?(\d{4})\.md$  (case-insensitive)
        if let Some(n) = canon_turn_num(&name) {
            out.push(TurnFile { num: n, path: p, misnamed: false });
        } else if ends_md(&name) && has_3_4_digit_run(&name) && !name.to_lowercase().contains("_summary") {
            let n = first_3_4_digit(&name).unwrap_or(-1);
            out.push(TurnFile { num: n, path: p, misnamed: true });
        }
    }
}

fn ends_md(name: &str) -> bool {
    name.to_lowercase().ends_with(".md")
}

/// ^T?(\d{4})\.md$ case-insensitive -> the 4-digit number.
fn canon_turn_num(name: &str) -> Option<i64> {
    let lower = name.to_lowercase();
    let stem = lower.strip_suffix(".md")?;
    let digits = stem.strip_prefix('t').unwrap_or(stem);
    if digits.len() == 4 && digits.bytes().all(|b| b.is_ascii_digit()) {
        digits.parse().ok()
    } else {
        None
    }
}

/// True if the name contains a run of 3 or 4 consecutive digits (/\d{3,4}/ presence).
fn has_3_4_digit_run(name: &str) -> bool {
    first_3_4_digit(name).is_some()
}

/// First 3-or-4 digit run captured as an int (matches JS /(\d{3,4})/ first match semantics).
fn first_3_4_digit(name: &str) -> Option<i64> {
    let b = name.as_bytes();
    let mut i = 0;
    while i < b.len() {
        if b[i].is_ascii_digit() {
            let start = i;
            while i < b.len() && b[i].is_ascii_digit() {
                i += 1;
            }
            let run = i - start;
            if run >= 3 {
                // JS regex /(\d{3,4})/ takes the first 3 or 4 chars (greedy up to 4) of this run.
                let take = run.min(4);
                return name[start..start + take].parse().ok();
            }
        } else {
            i += 1;
        }
    }
    None
}

/// asInt: first digit-run in the string as an int (/\d+/).
fn as_int(s: &str) -> Option<i64> {
    let b = s.as_bytes();
    let mut i = 0;
    while i < b.len() && !b[i].is_ascii_digit() {
        i += 1;
    }
    if i >= b.len() {
        return None;
    }
    let start = i;
    while i < b.len() && b[i].is_ascii_digit() {
        i += 1;
    }
    s[start..i].parse().ok()
}

/// turnNums: all T(\d{3,4}) matches in text.
fn turn_nums(text: &str) -> Vec<i64> {
    let mut out = Vec::new();
    let b = text.as_bytes();
    let mut i = 0;
    while i < b.len() {
        if (b[i] == b'T') && i + 1 < b.len() && b[i + 1].is_ascii_digit() {
            let start = i + 1;
            let mut j = start;
            while j < b.len() && b[j].is_ascii_digit() {
                j += 1;
            }
            let run = j - start;
            if (3..=4).contains(&run) && word_boundary_after(b, j) {
                if let Ok(n) = text[start..j].parse::<i64>() {
                    out.push(n);
                }
                i = j;
                continue;
            }
        }
        i += 1;
    }
    out
}

/// \b after the digits: JS treats a 5th digit as NOT a boundary (greedy \d{3,4} + \b fails
/// on T00001 because the 4-digit capture is followed by another digit). Accept end-of-string
/// or a non-word char (not [A-Za-z0-9_]).
fn word_boundary_after(b: &[u8], j: usize) -> bool {
    if j >= b.len() {
        return true;
    }
    let c = b[j];
    !(c.is_ascii_alphanumeric() || c == b'_')
}

/// TURN regex test: does the text contain a T(\d{3,4})\b token anywhere?
fn has_turn_token(text: &str) -> bool {
    !turn_nums(text).is_empty()
}

/// newestTag: max turn number in text, or None.
fn newest_tag(text: &str) -> Option<i64> {
    turn_nums(text).into_iter().max()
}

/// TURN_BRANCH: /T\d{3,4}\s*@([a-z0-9-]+)/  -> the branch tag of the FIRST match.
fn turn_branch(text: &str) -> Option<String> {
    let b = text.as_bytes();
    let mut i = 0;
    while i < b.len() {
        if b[i] == b'T' && i + 1 < b.len() && b[i + 1].is_ascii_digit() {
            let start = i + 1;
            let mut j = start;
            while j < b.len() && b[j].is_ascii_digit() {
                j += 1;
            }
            let run = j - start;
            if (3..=4).contains(&run) {
                // \s*
                let mut k = j;
                while k < b.len() && (b[k] as char).is_whitespace() {
                    k += 1;
                }
                if k < b.len() && b[k] == b'@' {
                    let bs = k + 1;
                    let mut be = bs;
                    while be < b.len()
                        && ((b[be] as char).is_ascii_lowercase()
                            || b[be].is_ascii_digit()
                            || b[be] == b'-')
                    {
                        be += 1;
                    }
                    if be > bs {
                        return Some(text[bs..be].to_string());
                    }
                }
            }
            i = j;
            continue;
        }
        i += 1;
    }
    None
}

// ---------------------------------------------------------------------------
// validate (validate.mjs)
// ---------------------------------------------------------------------------

const HARD_SINGLE: &[&str] = &[
    "world_date", "scene", "position", "save_revision", "absolute_day", "life_state",
    "engine_version", "active_branch", "last_turn", "open_decision", "equipped",
];
pub(crate) const ITEM_KINDS: &[&str] = &["armor", "consumable", "key", "misc", "outfit", "shield", "tool", "trinket", "weapon"];
const ITEM_SLOTS: &[&str] = &["accessory", "armor", "body", "both-hands", "head", "main-hand", "off-hand", "pack"];
const TREE_STATUS: &[&str] = &["owned", "available", "locked"];
const DESC_MAX: usize = 120;

/// ^(attr|sk|ab|sp):[a-z0-9][a-z0-9-]*(@\d+)?$
fn node_id_ok(id: &str) -> bool {
    let Some((pre, rest)) = id.split_once(':') else { return false };
    let (slug, tier) = match rest.split_once('@') {
        Some((s, t)) => (s, Some(t)),
        None => (rest, None),
    };
    ["attr", "sk", "ab", "sp"].contains(&pre)
        && slug.chars().next().map_or(false, |c| c.is_ascii_lowercase() || c.is_ascii_digit())
        && slug.chars().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '-')
        && tier.map_or(true, |t| !t.is_empty() && t.bytes().all(|b| b.is_ascii_digit()))
}

/// Light v-next checks (inventory-and-skill-tree.md): warnings only, absent columns are fine.
fn character_checks(text: &str, equipped: Option<&str>, warnings: &mut Vec<String>) {
    let mut warn = |what: &str, bad: Vec<String>, hint: &str| {
        if !bad.is_empty() {
            let show: Vec<&str> = bad.iter().take(3).map(|s| s.as_str()).collect();
            warnings.push(format!("CHARACTER.md: {} {what} (e.g. {}) — {hint}", bad.len(), show.join(", ")));
        }
    };
    let rows = parse_tables(text);
    let items: Vec<&Row> = rows.iter().filter(|r| r.get("item").is_some() && r.get("slot").is_some()).collect();
    let bad_item = |r: &Row| {
        let kind = r.get("kind").unwrap_or("").to_lowercase();
        let slot = r.get("slot").unwrap_or("").to_lowercase();
        (!kind.is_empty() && !ITEM_KINDS.contains(&kind.as_str())) || (!slot.is_empty() && !ITEM_SLOTS.contains(&slot.as_str()))
    };
    warn("item(s) with an unknown kind/slot",
         items.iter().filter(|r| bad_item(r)).map(|r| r.get("item").unwrap_or("").to_string()).collect(),
         &format!("kind: {}; slot: {}", ITEM_KINDS.join("|"), ITEM_SLOTS.join("|")));
    warn("skill-tree node(s) with a bad id/status",
         rows.iter().filter_map(|r| match (r.get("node"), r.get("status")) {
             (Some(n), Some(s)) if !node_id_ok(n) || !TREE_STATUS.contains(&s.to_lowercase().as_str()) => Some(n.to_string()),
             _ => None,
         }).collect(),
         "id attr:/sk:/ab:/sp:<slug>[@N], status owned|available|locked");
    warn(&format!("desc(s) over {DESC_MAX} chars"),
         rows.iter().filter(|r| r.get("desc").map_or(false, |d| d.chars().count() > DESC_MAX))
             .map(|r| r.pick(&["skill", "ability", "node", "item"]).unwrap_or("?").to_string()).collect(),
         "keep desc to one short line");
    if let (Some(eq), false) = (equipped, items.is_empty()) {
        let names: Vec<String> = items.iter().map(|r| r.get("item").unwrap_or("").to_lowercase()).collect();
        let bad: Vec<&str> = eq.split(';').filter_map(|p| p.split_once('=')).map(|(_, v)| v.trim())
            .filter(|v| !v.is_empty() && !names.contains(&v.to_lowercase())).collect();
        if !bad.is_empty() {
            let show: Vec<&str> = bad.iter().take(3).copied().collect();
            warnings.push(format!("STATE.equipped names item(s) not in CHARACTER.md Equipment (e.g. {})", show.join(", ")));
        }
    }
}
const FRESHNESS_GAP: i64 = 10;
pub const ENGINE_VERSION: &str = "0.11"; // migration-0-11.md: 0.10 saves migrate on Load (migrate.rs)
const PROVENANCE_FILES: &[&str] = &[
    "KNOWLEDGE.md", "JOURNAL.md", "WORLD.md", "RELATIONSHIPS.md", "NPCS.md", "FACTIONS.md",
    "GAZETTEER.md",
];
const KNOWN_CLASS: &[&str] = &["player-visible", "character-known", "actor-known", "gm-secret"];

pub struct Report {
    pub errors: Vec<String>,
    pub warnings: Vec<String>,
}

fn tid(n: i64) -> String {
    format!("T{:04}", n)
}

/// relative path with forward separators (matches Node `relative(gameDir, p)` display intent).
pub(crate) fn rel(game_dir: &Path, p: &Path) -> String {
    let s = p.strip_prefix(game_dir).unwrap_or(p).to_string_lossy().into_owned();
    s.replace('\\', "/")
}

fn truncate(s: &str, n: usize) -> String {
    s.chars().take(n).collect()
}

/// every T?NNNN.md anywhere under the game dir (to catch files OUTSIDE TURNS/).
fn all_numbered_files(game_dir: &Path, out: &mut Vec<PathBuf>) {
    for (name, is_dir) in crate::core::store::list(game_dir) {
        let p = game_dir.join(&name);
        if is_dir {
            all_numbered_files(&p, out);
        } else {
            let name = name.to_lowercase();
            // ^t?\d{4}\.md$
            if let Some(stem) = name.strip_suffix(".md") {
                let d = stem.strip_prefix('t').unwrap_or(stem);
                if d.len() == 4 && d.bytes().all(|b| b.is_ascii_digit()) {
                    out.push(p);
                }
            }
        }
    }
}

/// allowed: TURNS/NNNN.md or TURNS/book-NN/NNNN.md
fn canonical_turn_path(game_dir: &Path, p: &Path) -> bool {
    let r = rel(game_dir, p);
    let parts: Vec<&str> = r.split('/').collect();
    if parts.first() != Some(&"TURNS") {
        return false;
    }
    if parts.len() == 2 {
        return true;
    }
    if parts.len() == 3 && parts[1].to_lowercase().starts_with("book-") {
        return true;
    }
    false
}

/// DICE.md sources under book-*/ directories.
fn dice_books(game_dir: &Path) -> Vec<(PathBuf, String)> {
    let mut out = Vec::new();
    let books_root = game_dir.join("TURNS");
    {
        let mut names: Vec<String> = crate::core::store::list(&books_root)
            .into_iter()
            .filter(|e| e.1)
            .map(|e| e.0)
            .filter(|n| n.to_lowercase().contains("book-"))
            .collect();
        names.sort();
        for n in names {
            out.push((books_root.join(&n).join("DICE.md"), format!("TURNS/{n}/DICE.md")));
        }
    }
    out
}

pub fn validate(game_dir: &Path) -> Report {
    let mut errors: Vec<String> = Vec::new();
    let mut warnings: Vec<String> = Vec::new();

    // --- STATE fields (colon lines OR table) ---
    let pairs = state_fields(game_dir);
    // dup hard-single counts, preserving first-seen order (Object.entries order).
    let mut counts: Vec<(String, i64)> = Vec::new();
    for (k, _) in &pairs {
        if let Some(c) = counts.iter_mut().find(|(ck, _)| ck == k) {
            c.1 += 1;
        } else {
            counts.push((k.clone(), 1));
        }
    }
    for (k, n) in &counts {
        if *n > 1 && HARD_SINGLE.contains(&k.as_str()) {
            errors.push(format!("STATE.md: hard-single field '{k}' appears {n}x (one row per key)"));
        }
    }
    let field = |name: &str| -> Option<String> {
        pairs.iter().find(|(k, _)| k == name).map(|(_, v)| v.clone())
    };

    // --- turn files: canonical set, gaps, misfiled, last_turn, save_revision ---
    let turns = list_turn_files(game_dir);
    let mut nums: Vec<i64> =
        turns.iter().filter(|t| t.num > 0 && !t.misnamed).map(|t| t.num).collect();
    nums.sort();
    let hi = nums.last().copied().unwrap_or(0);

    for t in &turns {
        if t.misnamed {
            warnings.push(format!(
                "TURNS: misnamed turn-like file '{}' (expected NNNN.md)",
                rel(game_dir, &t.path)
            ));
        }
    }

    // misfiled: any NNNN.md outside TURNS/ or TURNS/book-NN/
    let mut numbered = Vec::new();
    all_numbered_files(game_dir, &mut numbered);
    for p in &numbered {
        if !canonical_turn_path(game_dir, p) {
            errors.push(format!("misfiled turn file outside TURNS/: {}", rel(game_dir, p)));
        }
    }

    // internal numbering gaps (turns are 1..N)
    let mut missing: Vec<i64> = Vec::new();
    for n in 1..=hi {
        if !nums.contains(&n) {
            missing.push(n);
        }
    }
    if !missing.is_empty() {
        let show: Vec<String> = missing.iter().take(12).map(|n| tid(*n)).collect();
        errors.push(format!(
            "turn numbering gaps ({}): {}{}",
            missing.len(),
            show.join(", "),
            if missing.len() > 12 { " …" } else { "" }
        ));
    }
    // duplicate turn numbers (consecutive equal in sorted list)
    let mut dup: Vec<i64> = Vec::new();
    for i in 1..nums.len() {
        if nums[i - 1] == nums[i] {
            dup.push(nums[i]);
        }
    }
    if !dup.is_empty() {
        let mut uniq: Vec<i64> = Vec::new();
        for n in &dup {
            if !uniq.contains(n) {
                uniq.push(*n);
            }
        }
        let s: Vec<String> = uniq.iter().map(|n| tid(*n)).collect();
        errors.push(format!("duplicate turn numbers: {}", s.join(", ")));
    }

    // --- save_revision / last_turn agreement ---
    let sv_raw = field("save_revision");
    let sv_numeric = sv_raw
        .as_deref()
        .map(|s| {
            let t = s.trim();
            !t.is_empty() && t.bytes().all(|b| b.is_ascii_digit())
        })
        .unwrap_or(false);
    match &sv_raw {
        None => errors.push("STATE.md: save_revision missing".into()),
        Some(v) if !sv_numeric => errors.push(format!(
            "STATE.md: save_revision is non-numeric ('{v}') — must equal the turn count"
        )),
        _ => {}
    }
    let lt = field("last_turn").as_deref().and_then(as_int);
    if let Some(lt) = lt {
        if hi > 0 && lt < hi {
            errors.push(format!(
                "STATE.last_turn {} lags highest turn file {} (STATE stopped saving each turn)",
                tid(lt),
                tid(hi)
            ));
        }
    }
    let sr = if sv_numeric { sv_raw.as_deref().and_then(as_int) } else { None };
    if let (Some(sr), Some(lt)) = (sr, lt) {
        if sr != lt {
            warnings.push(format!("save_revision {sr} != last_turn {lt} (A13: should match)"));
        }
    }
    if let Some(_lt) = lt {
        if hi > 0 && !nums.is_empty() && nums.len() as i64 != hi {
            warnings.push(format!(
                "turn file count {} != highest turn {} (gaps/misfiles present)",
                nums.len(),
                hi
            ));
        }
    }

    // --- engine_version gate ---
    let ev = field("engine_version");
    if let Some(ev) = &ev {
        if ev.trim().is_empty() {
            errors.push("STATE.md: engine_version present but blank (must be a version string)".into());
        } else if ev.trim() != ENGINE_VERSION {
            errors.push(format!(
                "engine_version '{ev}' != {ENGINE_VERSION} (RESUME-01: route to rpg-migrate, do not play)"
            ));
        }
    }

    // --- B6a: active_branch resolves to self/main or a known committed branch ---
    if let Some(ab) = field("active_branch") {
        let active = ab.trim();
        if !active.is_empty() && active != "main" {
            let mut seen: Vec<String> = vec!["main".to_string()];
            for t in &turns {
                if let Some(text) = read(&t.path) {
                    if let Some(m) = turn_branch(&text) {
                        if !seen.contains(&m) {
                            seen.push(m);
                        }
                    }
                }
            }
            if !seen.iter().any(|s| s == active) {
                errors.push(format!(
                    "STATE.md: active_branch '{active}' points to no committed branch (known: {})",
                    seen.join(", ")
                ));
            }
        }
    }

    // --- B6b: no cross-branch delta contamination ---
    for t in &turns {
        if t.num <= 0 || t.misnamed {
            continue;
        }
        let text = match read(&t.path) {
            Some(t) => t,
            None => continue,
        };
        // headerText = text up to the first `## ` section.
        let header_text = split_before_first_section(&text);
        let turn_branch_name = turn_branch(&header_text).unwrap_or_else(|| "main".to_string());
        for d in parse_tables(&text) {
            if let Some(bm) = turn_branch(&d.raw) {
                if bm != turn_branch_name {
                    errors.push(format!(
                        "{}: delta tagged branch '{}' under turn on branch '{}' (cross-branch contamination): {}",
                        rel(game_dir, &t.path),
                        bm,
                        turn_branch_name,
                        truncate(&d.raw, 60)
                    ));
                }
            }
        }
    }

    // --- provenance: every data row cites a turn id ---
    for name in PROVENANCE_FILES {
        if let Some(text) = read(&game_dir.join(name)) {
            for d in parse_tables(&text) {
                if !has_turn_token(&d.raw) {
                    errors.push(format!(
                        "{name}: row without [Tnnnn] provenance: {}",
                        truncate(&d.raw, 70)
                    ));
                }
            }
        }
    }

    // --- default-deny: KNOWLEDGE rows with absent/unknown class fail closed ---
    if let Some(text) = read(&game_dir.join("KNOWLEDGE.md")) {
        for d in parse_tables(&text) {
            let holder = d.pick(HOLDER);
            let fact = d.pick(FACT);
            if holder.is_none() || fact.is_none() {
                continue;
            }
            let cls = crate::core::records::ascii_text(d.pick(KLASS).unwrap_or("")).to_lowercase();
            if !KNOWN_CLASS.contains(&cls.as_str()) {
                errors.push(format!(
                    "KNOWLEDGE.md: row class '{}' not one of {} (default-deny → gm-secret): {}",
                    if cls.is_empty() { "(blank)".to_string() } else { cls },
                    KNOWN_CLASS.join("/"),
                    truncate(&d.raw, 60)
                ));
            }
        }
    }

    // --- freshness: JOURNAL/THREADS must track recently ---
    if let Some(lt) = lt {
        for name in ["JOURNAL.md", "THREADS.md"] {
            if let Some(text) = read(&game_dir.join(name)) {
                if let Some(nt) = newest_tag(&text) {
                    if lt - nt > FRESHNESS_GAP {
                        warnings.push(format!(
                            "{name}: newest tag {} lags last_turn {} by >{FRESHNESS_GAP} (tracking went dark)",
                            tid(nt),
                            tid(lt)
                        ));
                    }
                }
            }
        }
    }

    // --- THREADS open cap ---
    if let Some(text) = read(&game_dir.join("THREADS.md")) {
        let open = parse_tables(&text)
            .iter()
            .filter(|d| {
                let s = d.pick(&["status"]).unwrap_or("").to_lowercase();
                !s.is_empty()
                    && !(s.contains("resolved") || s.contains("retired") || s.contains("closed"))
            })
            .count();
        if open > 20 {
            warnings.push(format!(
                "THREADS.md: {open} open threads (>20 cap — merge/retire the stalest, see rpg-patchwork)"
            ));
        }
    }

    // --- DICE consistency: boilerplate lie + ordering + rng_cursor recount ---
    {
        let mut rows = 0i64;
        let mut ids: Vec<i64> = Vec::new();
        let mut sources: Vec<(PathBuf, String)> =
            vec![(game_dir.join("DICE.md"), "DICE.md".to_string())];
        sources.extend(dice_books(game_dir));
        for (abs, rel_name) in &sources {
            let text = match read(abs) {
                Some(t) => t,
                None => continue,
            };
            if contains_ci(&text, "no rolls committed yet") && has_roll_row(&text) {
                warnings.push(format!(
                    "{rel_name}: says \"No rolls committed yet\" but has roll rows (stale boilerplate)"
                ));
            }
            for line in text.split('\n') {
                if let Some(n) = roll_row_turn(line) {
                    rows += 1;
                    ids.push(n);
                }
            }
        }
        let out_of_order = ids.iter().enumerate().any(|(i, &n)| i > 0 && n < ids[i - 1]);
        if out_of_order {
            warnings
                .push("DICE: roll rows are not in turn order (append-only ledger should be monotonic)".into());
        }
        let cursor = field("rng_cursor").as_deref().and_then(as_int);
        if let Some(cursor) = cursor {
            if rows > 0 && cursor != rows {
                errors.push(format!(
                    "rng_cursor {cursor} != DICE row count {rows} (determinism drift; recount = row count)"
                ));
            }
        }
    }

    // --- HUD: numeric CAMPAIGN tracks but prose STATE tracks (game-ui-v2 §1.8) ---
    if let Some(st) = field("tracks") {
        let camp = md_fields(&game_dir.join("CAMPAIGN.md"));
        let has_max = map_get(&camp, "tracks").map_or(false, |v| !crate::ui::hud::campaign_maxes(v).is_empty());
        if has_max && !crate::ui::hud::parse_tracks(&st, "").iter().any(|t| t.value.is_some()) {
            let head: String = st.chars().take(40).collect();
            warnings.push(format!("STATE.tracks is prose ('{head}…') — write name=value (e.g. health=4) so the HUD can show it"));
        }
    }

    // --- content rating: one of the three values (ratings lane) ---
    let rv = rating_value(map_get(&md_fields(&game_dir.join("CAMPAIGN.md")), "content_rating").unwrap_or(""));
    if !rv.is_empty() && !RATINGS.iter().any(|r| r.0 == rv) {
        warnings.push(format!("CAMPAIGN.content_rating '{rv}' is not all-ages | standard | mature-18 (read as standard)"));
    }
    let cr = campaign_rating(game_dir);
    if !rv.is_empty() && rv != rating_value(&cr) {
        warnings.push(format!("CAMPAIGN.content_rating '{rv}' is above the educational lens's ceiling (read as {cr})"));
    }

    // --- inventory + skill tree (v-next CHARACTER/STATE columns; old saves without them pass) ---
    if let Some(text) = read(&game_dir.join("CHARACTER.md")) {
        character_checks(&text, field("equipped").as_deref(), &mut warnings);
    }

    // --- looks (world-looks): the apps draw from kind/look; a missing one is only a warning ---
    {
        use crate::memory::ftsindex::looks;
        let mut lw = |name: &str, what: &str, ids: Vec<String>, hint: &str| {
            if !ids.is_empty() {
                let show: Vec<&str> = ids.iter().take(3).map(|s| s.as_str()).collect();
                warnings.push(format!("{name}: {} {what} (e.g. {}) — {hint}", ids.len(), show.join(", ")));
            }
        };
        let has = |e: &looks::Entry, k: &str| e.fields.iter().any(|(ek, v)| ek == k && !v.is_empty());
        if let Some(text) = read(&game_dir.join("GAZETTEER.md")) {
            let ids = looks::entries(&text).into_iter()
                .filter(|e| !e.id.starts_with("npc:") && !(has(e, "kind") && has(e, "look")))
                .map(|e| e.id).collect();
            lw("GAZETTEER.md", "place(s) without kind/look", ids, "add kind + look so the apps can draw them");
        }
        if let Some(text) = read(&game_dir.join("FACTIONS.md")) {
            let ids = looks::entries(&text).into_iter()
                .filter(|e| !e.id.starts_with("npc:") && !has(e, "look"))
                .map(|e| e.id).collect();
            lw("FACTIONS.md", "faction(s) without look", ids, "add look (livery words)");
        }
        for rel_name in looks::npc_files(game_dir) {
            if let Some(text) = read(&game_dir.join(&rel_name)) {
                lw(&rel_name, "NPC card(s) without look", looks::card_ids_without_look(&text),
                   "add look (3-8 visual words)");
            }
        }
    }

    // --- strays (misfiled-turns): turn files outside every campaign folder — a TURNS/ at the project
    // root (parent of games/), or a games/ sibling with TURNS/ but no CAMPAIGN.md (a misspelt slug) ---
    let abs = fs::canonicalize(game_dir).unwrap_or_else(|_| game_dir.to_path_buf());
    if let Some(games) = abs.parent().filter(|g| {
        g.file_name().map_or(false, |n| n.to_string_lossy().eq_ignore_ascii_case("games"))
    }) {
        let root = games.parent().unwrap_or(games);
        let mut dirs = vec![root.join("TURNS")];
        for (name, is_dir) in crate::core::store::list(games) {
            let p = games.join(&name);
            if is_dir && !name.starts_with('.') && !crate::core::store::exists(&p.join("CAMPAIGN.md")) {
                dirs.push(p.join("TURNS"));
            }
        }
        let mut found = Vec::new();
        for d in &dirs {
            all_numbered_files(d, &mut found);
        }
        let mut stray: Vec<String> = found.iter().map(|p| rel(root, p)).collect();
        stray.sort();
        if !stray.is_empty() {
            let show: Vec<&str> = stray.iter().take(3).map(|s| s.as_str()).collect();
            warnings.push(format!(
                "misfiled turns: {} turn file(s) outside any campaign folder (e.g. {}) — written to the project root or a misspelt slug; they belong in games/<slug>/TURNS/",
                stray.len(), show.join(", ")
            ));
        }
    }

    Report { errors, warnings }
}

/// text.split(/^##\s/m)[0] — everything before the first `## ` section header (line-anchored).
fn split_before_first_section(text: &str) -> String {
    let mut out = String::new();
    for (i, line) in text.split('\n').enumerate() {
        // /^##\s/ : line begins with `##` followed by whitespace.
        let is_section = {
            let b = line.as_bytes();
            b.len() >= 3 && b[0] == b'#' && b[1] == b'#' && (b[2] as char).is_whitespace()
        };
        if is_section {
            break;
        }
        if i > 0 {
            out.push('\n');
        }
        out.push_str(line);
    }
    out
}

fn contains_ci(hay: &str, needle: &str) -> bool {
    hay.to_lowercase().contains(&needle.to_lowercase())
}

/// /^\s*-\s*\[?T\d/mi — a markdown list roll row starting with `- [T0001` or `- T0001`.
fn has_roll_row(text: &str) -> bool {
    text.split('\n').any(|l| roll_row_turn(l).is_some() || is_dash_t_line(l))
}

fn is_dash_t_line(line: &str) -> bool {
    // /^\s*-\s*\[?T\d/ (the boilerplate-lie check only needs T followed by a digit)
    let s = line.trim_start();
    let rest = match s.strip_prefix('-') {
        Some(r) => r.trim_start(),
        None => return false,
    };
    let rest = rest.strip_prefix('[').unwrap_or(rest);
    let b = rest.as_bytes();
    b.len() >= 2 && (b[0] == b'T' || b[0] == b't') && b[1].is_ascii_digit()
}

/// /^\s*-\s*\[?T(\d{3,4})\]?/ — roll row turn number (used for rows/ordering count).
fn roll_row_turn(line: &str) -> Option<i64> {
    let s = line.trim_start();
    let rest = s.strip_prefix('-')?.trim_start();
    let rest = rest.strip_prefix('[').unwrap_or(rest);
    let b = rest.as_bytes();
    if b.is_empty() || (b[0] != b'T' && b[0] != b't') {
        return None;
    }
    let start = 1;
    let mut j = start;
    while j < b.len() && b[j].is_ascii_digit() {
        j += 1;
    }
    let run = j - start;
    if (3..=4).contains(&run) {
        rest[start..j].parse().ok()
    } else {
        None
    }
}

// ---------------------------------------------------------------------------
// project.mjs — parseEnvelope / latestTurn / derive / compare
// ---------------------------------------------------------------------------

#[derive(Default)]
struct Envelope {
    num: i64,
    env: Vec<(String, String)>,
    close: Vec<(String, String)>,
}
impl Envelope {
    fn env_get(&self, k: &str) -> Option<&str> {
        self.env.iter().find(|(ek, _)| ek == k).map(|(_, v)| v.as_str())
    }
    fn close_get(&self, k: &str) -> Option<&str> {
        self.close.iter().find(|(ek, _)| ek == k).map(|(_, v)| v.as_str())
    }
}

/// parseEnvelope: split into `## section` blocks; pull colon-fields of envelope/close.
fn parse_envelope(text: &str, num: i64) -> Envelope {
    let mut sections: Vec<(String, Vec<String>)> = Vec::new();
    let mut cur: Option<usize> = None;
    for line in text.split('\n') {
        // /^##\s+(.+?)\s*$/
        if let Some(name) = parse_section_header(line) {
            sections.push((name.to_lowercase(), Vec::new()));
            cur = Some(sections.len() - 1);
            continue;
        }
        if let Some(c) = cur {
            sections[c].1.push(line.to_string());
        }
    }
    let text_of = |name: &str| -> String {
        sections
            .iter()
            .find(|(n, _)| n == name)
            .map(|(_, v)| v.join("\n"))
            .unwrap_or_default()
    };
    Envelope {
        num,
        env: colon_fields(&text_of("envelope")),
        close: colon_fields(&text_of("close")),
    }
}

/// /^##\s+(.+?)\s*$/  -> the trimmed section name.
fn parse_section_header(line: &str) -> Option<&str> {
    let b = line.as_bytes();
    if b.len() < 3 || b[0] != b'#' || b[1] != b'#' {
        return None;
    }
    if !(b[2] as char).is_whitespace() {
        return None;
    }
    let name = line[2..].trim();
    if name.is_empty() {
        None
    } else {
        Some(name)
    }
}

fn latest_turn(game_dir: &Path) -> Option<Envelope> {
    let turns: Vec<&TurnFile> = Vec::new();
    let _ = turns;
    let all = list_turn_files(game_dir);
    let top = all.iter().filter(|t| t.num > 0 && !t.misnamed).max_by_key(|t| t.num)?;
    let text = read(&top.path)?;
    Some(parse_envelope(&text, top.num))
}

struct Derived {
    last_turn: Option<i64>,
    save_revision: Option<i64>,
    world_date: Option<String>,
    position: Option<String>,
}

fn derive(game_dir: &Path) -> Derived {
    let turns: Vec<i64> = list_turn_files(game_dir)
        .into_iter()
        .filter(|t| t.num > 0 && !t.misnamed)
        .map(|t| t.num)
        .collect();
    let last = latest_turn(game_dir);
    let mut d = Derived {
        last_turn: if turns.is_empty() { None } else { Some(*turns.iter().max().unwrap()) },
        save_revision: None,
        world_date: None,
        position: None,
    };
    if let Some(last) = last {
        // save_revision: asInt(close.save_revision) ?? num
        d.save_revision =
            Some(last.close_get("save_revision").and_then(as_int).unwrap_or(last.num));
        d.world_date = last.env_get("world_time_after").map(|s| s.to_string());
        d.position = last.env_get("position").map(|s| s.to_string());
    }
    d
}

#[derive(Clone)]
pub struct Drift {
    pub field: String,
    pub state: String,   // actual STATE value, or "(missing)"
    pub derived: String, // derived value
}

pub fn compare(game_dir: &Path) -> Vec<Drift> {
    let d = derive(game_dir);
    let state = state_map(game_dir);
    let mut drift: Vec<Drift> = Vec::new();

    // int compare: asInt both sides.
    let mut cmp_int = |field: &str, derived: Option<i64>| {
        if let Some(derived) = derived {
            let actual = map_get(&state, field);
            let a = actual.and_then(as_int);
            if a != Some(derived) {
                drift.push(Drift {
                    field: field.to_string(),
                    state: actual.unwrap_or("(missing)").to_string(),
                    derived: derived.to_string(),
                });
            }
        }
    };
    cmp_int("last_turn", d.last_turn);
    cmp_int("save_revision", d.save_revision);

    let mut cmp_str = |field: &str, derived: Option<&str>| {
        if let Some(derived) = derived {
            let actual = map_get(&state, field);
            let a = actual.map(|s| s.trim().to_string());
            let e = derived.trim().to_string();
            if a.as_deref() != Some(e.as_str()) {
                drift.push(Drift {
                    field: field.to_string(),
                    state: actual.unwrap_or("(missing)").to_string(),
                    derived: derived.to_string(),
                });
            }
        }
    };
    cmp_str("world_date", d.world_date.as_deref());
    cmp_str("position", d.position.as_deref());
    drift
}

// ---------------------------------------------------------------------------
// preflight.mjs (structural-blocking half; famine/experience not ported)
// ---------------------------------------------------------------------------

pub struct Preflight {
    pub status: &'static str, // "blocked" | "review-required"
    pub structural_ready: bool,
    pub report: Report,
    pub drift: Vec<Drift>,
    pub required_review: Vec<(&'static str, &'static str)>, // (kind, action)
}

/// FIXED manual-review reminders (the famine/experience advisory layer is NOT ported;
/// these mirror the same genre-fidelity / scene / payoff / coverage reminder strings).
fn required_review() -> Vec<(&'static str, &'static str)> {
    vec![
        ("genre-fidelity", "Compare requested experience to enacted scenes and upcoming encounters; verify tags against behavior, not labels."),
        ("scene", "Check actual NPC initiative, distinct emotion, visible advancement, and the next unchosen HERO action."),
        ("payoff", "For an earned reward, show usable benefit now and cite every restriction; a keyword hit does not prove adequacy."),
        ("coverage", "Liveness (famine) and genre-coverage review is MANUAL in this build — read the relevant source rows/recent scenes; unknown is not a pass."),
    ]
}

pub fn preflight(game_dir: &Path) -> Preflight {
    let report = validate(game_dir);
    let drift = compare(game_dir);
    let blocked = !report.errors.is_empty() || !drift.is_empty();
    Preflight {
        status: if blocked { "blocked" } else { "review-required" },
        structural_ready: !blocked,
        report,
        drift,
        required_review: required_review(),
    }
}

// ---------------------------------------------------------------------------
// formatting (cli.mjs validate/preflight cases)
// ---------------------------------------------------------------------------

/// Human text for `validate` (matches cli.mjs: WARN/FAIL lines + summary).
pub fn validate_text(r: &Report) -> String {
    let mut out = String::new();
    for w in &r.warnings {
        out.push_str(&format!("WARN  {w}\n"));
    }
    for e in &r.errors {
        out.push_str(&format!("FAIL  {e}\n"));
    }
    if r.errors.is_empty() {
        out.push_str(&format!("OK  ({} warning(s))\n", r.warnings.len()));
    } else {
        out.push_str(&format!(
            "\n{} error(s), {} warning(s)\n",
            r.errors.len(),
            r.warnings.len()
        ));
    }
    out
}

/// JSON for `validate --json` (shape: {ok, errors, warnings}).
pub fn validate_json(r: &Report) -> String {
    let v = json!({
        "ok": r.errors.is_empty(),
        "errors": r.errors,
        "warnings": r.warnings,
    });
    serde_json::to_string_pretty(&v).unwrap()
}

/// Human text for `preflight` (matches cli.mjs: PREFLIGHT / FAIL / DRIFT / REVIEW lines).
pub fn preflight_text(p: &Preflight) -> String {
    let mut out = String::new();
    out.push_str(&format!("PREFLIGHT {}\n", p.status));
    for e in &p.report.errors {
        out.push_str(&format!("FAIL {e}\n"));
    }
    for d in &p.drift {
        out.push_str(&format!("DRIFT {}\n", d.field));
    }
    for (kind, action) in &p.required_review {
        out.push_str(&format!("REVIEW {kind}: {action}\n"));
    }
    out
}

/// JSON for `preflight --json`.
pub fn preflight_json(p: &Preflight) -> String {
    let drift: Vec<Value> = p
        .drift
        .iter()
        .map(|d| json!({"field": d.field, "state": d.state, "derived": d.derived}))
        .collect();
    let review: Vec<Value> = p
        .required_review
        .iter()
        .map(|(k, a)| json!({"kind": k, "action": a}))
        .collect();
    let v = json!({
        "status": p.status,
        "structuralReady": p.structural_ready,
        "structural": {
            "errors": p.report.errors,
            "warnings": p.report.warnings,
        },
        "projection": { "drift": drift },
        "requiredReview": review,
    });
    serde_json::to_string_pretty(&v).unwrap()
}

// ===========================================================================
// tests (ported from engine/test/selftest.mjs validate/compare/preflight asserts)
// ===========================================================================
#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::atomic::{AtomicU32, Ordering};

    fn tmp() -> PathBuf {
        static N: AtomicU32 = AtomicU32::new(0);
        let n = N.fetch_add(1, Ordering::SeqCst);
        let p = std::env::temp_dir().join(format!(
            "rpg-rs-selftest-{}-{}",
            std::process::id(),
            n
        ));
        let _ = fs::remove_dir_all(&p);
        fs::create_dir_all(&p).unwrap();
        p
    }
    fn w(dir: &Path, name: &str, body: &str) {
        let p = dir.join(name);
        if let Some(parent) = p.parent() {
            fs::create_dir_all(parent).unwrap();
        }
        fs::write(p, body).unwrap();
    }

    // --- md core ---
    #[test]
    fn md_core() {
        let tbl = "| field | value |\n|---|---|\n| save_revision | 12 |\n| last_turn | 0012 |\n";
        let rows = parse_tables(tbl);
        assert_eq!(rows.len(), 2);
        assert_eq!(rows[0].pick(KEY), Some("save_revision"));
        let colon = colon_fields("world_date: Year 1, Day 2\nsave_revision: 9\n# heading: nope\n");
        assert!(colon.iter().any(|(k, v)| k == "save_revision" && v == "9"));
        assert_eq!(colon_fields("# heading: nope").len(), 0);
        assert_eq!(as_int("patchwork-sync-7"), Some(7));
        assert_eq!(newest_tag("a [T0003] b T0009 c"), Some(9));
        // bare-dash data row is NOT a separator (M-5 regression)
        assert_eq!(
            parse_tables("| id | status |\n|---|---|\n| - | active |\n| x | open |\n").len(),
            2
        );
    }

    // --- clean save passes ---
    #[test]
    fn clean_save_passes() {
        let d = tmp();
        for n in 1..=3 {
            w(&d, &format!("TURNS/T000{n}.md"), &format!("# T000{n}\n"));
        }
        w(&d, "STATE.md", "save_revision: 3\nlast_turn: 0003\nengine_version: 0.11\n");
        w(
            &d,
            "KNOWLEDGE.md",
            "| owner | content | class | turn |\n|---|---|---|---|\n| npc:a | saw the gate | actor-known | T0002 |\n",
        );
        w(&d, "JOURNAL.md", "| event | turn |\n|---|---|\n| arrived | T0003 |\n");
        w(
            &d,
            "THREADS.md",
            "| id | status | hook | turn |\n|---|---|---|---|\n| x | open | hook | T0003 |\n",
        );
        let r = validate(&d);
        assert!(r.errors.is_empty(), "clean save errors: {:?}", r.errors);
    }

    // --- misfiled turns: project-root TURNS/ + misspelt-slug sibling are warned about, once ---
    #[test]
    fn stray_turns_outside_campaign_warned() {
        let proj = tmp();
        for rel_path in ["games/real-slug/TURNS/T0001.md", "games/real-slug/CAMPAIGN.md", "TURNS/T0007.md", "TURNS/T0009.md",
            "games/reel-slug/TURNS/0003.md", "games/other/CAMPAIGN.md", "games/other/TURNS/T0001.md",
            "games/.backups/real-slug/TURNS/T0001.md"] {
            w(&proj, rel_path, "# x");
        }
        let mis: Vec<String> = validate(&proj.join("games/real-slug")).warnings.into_iter()
            .filter(|w| w.starts_with("misfiled turns")).collect();
        assert_eq!(mis, vec!["misfiled turns: 3 turn file(s) outside any campaign folder (e.g. TURNS/T0007.md, TURNS/T0009.md, games/reel-slug/TURNS/0003.md) — written to the project root or a misspelt slug; they belong in games/<slug>/TURNS/".to_string()]);
        // no games/ parent -> the check stays silent
        assert!(!validate(&proj).warnings.iter().any(|w| w.contains("misfiled turns")));
    }

    // --- seeded bugs are caught ---
    #[test]
    fn seeded_bugs_caught() {
        let d = tmp();
        for n in [1, 2, 4] {
            w(&d, &format!("TURNS/T000{n}.md"), &format!("# T000{n}\n")); // gap at 3
        }
        w(&d, "nested/TURNS/T0005.md", "# misfiled\n"); // misfiled + gap view
        w(
            &d,
            "STATE.md",
            "save_revision: patchwork-sync-2\nlast_turn: 0002\nengine_version: 0.09\nworld_date: D1\nworld_date: D2\n",
        );
        w(
            &d,
            "KNOWLEDGE.md",
            "| owner | content | class | turn |\n|---|---|---|---|\n| npc:a | secret | mystery | T0002 |\n",
        );
        w(&d, "JOURNAL.md", "| event | turn |\n|---|---|\n| orphan row |\n");
        let r = validate(&d);
        let j = r.errors.join(" | ");
        assert!(j.contains("numbering gaps"), "gap: {j}");
        assert!(j.contains("misfiled turn file"), "misfiled: {j}");
        assert!(j.contains("hard-single field 'world_date'"), "dup key: {j}");
        assert!(j.contains("engine_version"), "version gate: {j}");
        assert!(j.contains("default-deny") || j.contains("not one of"), "bad class: {j}");
        assert!(j.contains("provenance"), "orphan row: {j}");
        assert!(j.contains("save_revision is non-numeric"), "non-numeric sr: {j}");
        assert!(r.errors.len() >= 6, "multiple errors: {}", r.errors.len());
    }

    // --- duplicate turn number ---
    #[test]
    fn duplicate_turn_number() {
        let d = tmp();
        w(&d, "TURNS/T0001.md", "# T0001\n");
        w(&d, "TURNS/book-01/T0001.md", "# T0001 dup\n");
        w(&d, "STATE.md", "save_revision: 1\nlast_turn: 0001\n");
        let r = validate(&d);
        assert!(
            r.errors.iter().any(|e| e.contains("duplicate turn numbers: T0001")),
            "{:?}",
            r.errors
        );
    }

    // --- missing save_revision ---
    #[test]
    fn missing_save_revision() {
        let d = tmp();
        w(&d, "TURNS/T0001.md", "# T0001\n");
        w(&d, "STATE.md", "last_turn: 0001\n");
        let r = validate(&d);
        assert!(r.errors.iter().any(|e| e == "STATE.md: save_revision missing"), "{:?}", r.errors);
    }

    // --- last_turn lag ---
    #[test]
    fn last_turn_lag() {
        let d = tmp();
        for n in 1..=3 {
            w(&d, &format!("TURNS/T000{n}.md"), "#\n");
        }
        w(&d, "STATE.md", "save_revision: 2\nlast_turn: 0002\n");
        let r = validate(&d);
        assert!(r.errors.iter().any(|e| e.contains("lags highest turn file")), "{:?}", r.errors);
    }

    // --- engine_version blank + mismatch ---
    #[test]
    fn engine_version_gate() {
        let d = tmp();
        w(&d, "TURNS/T0001.md", "#\n");
        w(&d, "STATE.md", "save_revision: 1\nlast_turn: 0001\nengine_version:   \n");
        // a blank value: parse_colon_line rejects empty, so STATE won't even hold engine_version;
        // test the mismatch branch explicitly with a bad version instead.
        let d2 = tmp();
        w(&d2, "TURNS/T0001.md", "#\n");
        w(&d2, "STATE.md", "save_revision: 1\nlast_turn: 0001\nengine_version: 0.09\n");
        let r = validate(&d2);
        assert!(
            r.errors.iter().any(|e| e.contains("engine_version '0.09' != 0.11")),
            "{:?}",
            r.errors
        );
        let _ = d;
    }

    // --- missing provenance ---
    #[test]
    fn missing_provenance() {
        let d = tmp();
        w(&d, "STATE.md", "save_revision: 0\nlast_turn: 0\n");
        w(&d, "WORLD.md", "| fact | turn |\n|---|---|\n| the sky is blue |\n");
        let r = validate(&d);
        assert!(r.errors.iter().any(|e| e.contains("without [Tnnnn] provenance")), "{:?}", r.errors);
    }

    // --- default-deny KNOWLEDGE class ---
    #[test]
    fn default_deny_class() {
        let d = tmp();
        w(&d, "STATE.md", "save_revision: 0\nlast_turn: 0\n");
        w(
            &d,
            "KNOWLEDGE.md",
            "| owner | content | class | turn |\n|---|---|---|---|\n| npc:x | a secret | wut | T0001 |\n",
        );
        let r = validate(&d);
        assert!(
            r.errors.iter().any(|e| e.contains("not one of") && e.contains("'wut'")),
            "{:?}",
            r.errors
        );
    }

    // --- inventory + skill tree: new format clean, old format clean, bad values warned ---
    #[test]
    fn validate_inventory_and_skill_tree() {
        let d = tmp();
        w(&d, "TURNS/T0001.md", "# T0001\n");
        let st = "save_revision: 1\nlast_turn: 0001\nengine_version: 0.11\n";
        let good = "## Skills\n| skill | rating | desc |\n|---|---|---|\n| lore | 5 | reads old scripts |\n\n\
            ## Equipment / resources\n| item | kind | slot | qty | note |\n|---|---|---|---|---|\n\
            | calipers | tool | main-hand | 1 | x |\n| watch | trinket | pack | 1 | y |\n\n\
            ## Skill tree\n| node | name | branch | kind | tier | requires | cost_dp | status | desc | since |\n\
            |---|---|---|---|---|---|---|---|---|---|\n\
            | ab:resonance-sense@2 | Resonance II | Clockwork | ability | 2 | ab:resonance-sense | 8 | available | z | T0001 |\n";
        w(&d, "STATE.md", &format!("{st}equipped: main-hand=calipers; off-hand=; body=\n"));
        w(&d, "CHARACTER.md", good);
        let r = validate(&d);
        assert!(r.errors.is_empty(), "{:?}", r.errors);
        assert!(!r.warnings.iter().any(|x| x.contains("CHARACTER.md") || x.contains("equipped")), "{:?}", r.warnings);
        w(&d, "CHARACTER.md", "## Equipment / resources\n| item | note |\n|---|---|\n| letter | quest |\n");
        w(&d, "STATE.md", st);
        assert!(!validate(&d).warnings.iter().any(|x| x.contains("CHARACTER.md")), "old format accepted");
        let long = "x".repeat(121);
        w(&d, "CHARACTER.md", &good.replace("| tool | main-hand", "| gadget | left-hand")
            .replace("| available |", "| bought |").replace("reads old scripts", &long));
        w(&d, "STATE.md", &format!("{st}equipped: main-hand=sword\nequipped: body=\n"));
        let r = validate(&d);
        let ws = r.warnings.join(" | ");
        assert!(ws.contains("unknown kind/slot (e.g. calipers)") && ws.contains("bad id/status") && ws.contains("over 120"), "{ws}");
        assert!(ws.contains("not in CHARACTER.md Equipment (e.g. sword)"), "{ws}");
        assert!(r.errors.iter().any(|e| e.contains("'equipped' appears 2x")), "{:?}", r.errors);
        assert!(node_id_ok("sp:gap-reading") && node_id_ok("attr:mind") && !node_id_ok("sk:") && !node_id_ok("xx:a") && !node_id_ok("ab:a@"));
    }

    // --- freshness staleness ---
    #[test]
    fn freshness_staleness() {
        let d = tmp();
        for n in 1..=20 {
            w(&d, &format!("TURNS/T{:04}.md", n), "#\n");
        }
        w(&d, "STATE.md", "save_revision: 20\nlast_turn: 0020\n");
        w(&d, "JOURNAL.md", "| event | turn |\n|---|---|\n| old | T0003 |\n");
        let r = validate(&d);
        assert!(
            r.warnings.iter().any(|x| x.contains("tracking went dark")),
            "{:?}",
            r.warnings
        );
    }

    // --- HUD prose-tracks warning (game-ui-v2 §1.8) ---
    #[test]
    fn prose_tracks_warn() {
        let d = tmp();
        w(&d, "STATE.md", "save_revision: 0\nlast_turn: 0\ntracks: alive; latest exact health unspecified\n");
        w(&d, "CAMPAIGN.md", "| field | value |\n|---|---|\n| tracks | health=5, stress=5 |\n");
        let r = validate(&d);
        let want = "STATE.tracks is prose ('alive; latest exact health unspecified…') — write name=value (e.g. health=4) so the HUD can show it";
        assert!(r.warnings.iter().any(|x| x == want), "{:?}", r.warnings);
        w(&d, "STATE.md", "save_revision: 0\nlast_turn: 0\ntracks: health=4\n");
        assert!(!validate(&d).warnings.iter().any(|x| x.contains("STATE.tracks")));
    }

    #[test]
    fn content_rating_values() {
        let d = tmp();
        w(&d, "STATE.md", "save_revision: 0\nlast_turn: 0\n");
        for (v, want) in [("standard", false), ("`all-ages`", false), ("mature-18 (standard | mature-18)", false), ("mature", true), ("teen", true)] {
            w(&d, "CAMPAIGN.md", &format!("| field | value |\n|---|---|\n| content_rating | {v} |\n"));
            assert_eq!(validate(&d).warnings.iter().any(|x| x.contains("content_rating")), want, "{v}");
        }
        let arts: Vec<&str> = ["all-ages", "", "Standard", "mature-18", "nonsense"].iter().map(|r| rating_art(r)).collect();
        assert_eq!(arts, ["modest", "teen", "teen", "mature", "teen"]);
        assert_eq!(crate::ai::suggest::rating_text("all-ages"), "All ages");
        // educational-genre.md: the educational lens never runs mature-18 (kids mode -> all-ages)
        let edu = |r: &str, m: &str| clamp_rating(&[("genre_lens".into(), "`educational`".into()), ("content_rating".into(), r.into()), ("educational_mode".into(), m.into())]);
        assert_eq!([edu("mature-18", ""), edu("mature-18", "kids"), edu("all-ages", ""), edu("standard", "kids"), edu("", "")],
                   ["standard", "all-ages", "all-ages", "standard", "standard"]);
        assert_eq!(clamp_rating(&[("genre_lens".into(), "horror".into()), ("content_rating".into(), "mature-18".into())]), "mature-18");
        w(&d, "CAMPAIGN.md", "| field | value |\n|---|---|\n| genre_lens | educational |\n| content_rating | mature-18 |\n");
        assert_eq!(campaign_rating(&d), "standard");
        assert!(validate(&d).warnings.iter().any(|x| x.contains("ceiling")));
    }

    // --- THREADS >20 open ---
    #[test]
    fn threads_over_cap() {
        let d = tmp();
        w(&d, "STATE.md", "save_revision: 0\nlast_turn: 0\n");
        let mut t = String::from("| id | status | turn |\n|---|---|---|\n");
        for n in 1..=21 {
            t.push_str(&format!("| t{n} | open | T0001 |\n"));
        }
        w(&d, "THREADS.md", &t);
        let r = validate(&d);
        assert!(r.warnings.iter().any(|x| x.contains("open threads (>20 cap")), "{:?}", r.warnings);
    }

    // --- rng_cursor drift ---
    #[test]
    fn rng_cursor_drift() {
        let d = tmp();
        w(&d, "STATE.md", "save_revision: 0\nlast_turn: 0\nrng_cursor: 5\n");
        w(
            &d,
            "DICE.md",
            "# dice\n- [T0001] d20 = 5\n- [T0002] d6 = 3\n- [T0003] d6 = 1\n",
        );
        let r = validate(&d);
        assert!(
            r.errors.iter().any(|e| e.contains("rng_cursor 5 != DICE row count 3")),
            "{:?}",
            r.errors
        );
    }

    // --- B6a dangling active_branch ---
    #[test]
    fn active_branch_dangling() {
        let d = tmp();
        w(&d, "TURNS/T0001.md", "# T0001\n");
        w(&d, "STATE.md", "save_revision: 1\nlast_turn: 0001\nactive_branch: ghost-fork\n");
        let r = validate(&d);
        assert!(
            r.errors.iter().any(|e| e.contains("active_branch 'ghost-fork' points to no committed branch")),
            "{:?}",
            r.errors
        );
        // valid once a turn commits on that branch
        w(&d, "TURNS/T0002.md", "# T0002 @ghost-fork\n");
        w(&d, "STATE.md", "save_revision: 2\nlast_turn: 0002\nactive_branch: ghost-fork\n");
        assert!(
            !validate(&d).errors.iter().any(|e| e.contains("points to no committed branch")),
        );
    }

    // --- B6b cross-branch contamination ---
    #[test]
    fn cross_branch_contamination() {
        let d = tmp();
        w(
            &d,
            "TURNS/T0001.md",
            "# T0001 @fork-1\n\n## Committed deltas\n| op | target | value |\n|---|---|---|\n| set | world | a fact [T0001 @fork-2] |\n",
        );
        w(&d, "STATE.md", "save_revision: 1\nlast_turn: 0001\n");
        assert!(validate(&d).errors.iter().any(|e| e.contains("cross-branch contamination")));
        // same-branch delta is clean
        w(
            &d,
            "TURNS/T0001.md",
            "# T0001 @fork-1\n\n## Committed deltas\n| op | target | value |\n|---|---|---|\n| set | world | a fact [T0001 @fork-1] |\n",
        );
        assert!(!validate(&d).errors.iter().any(|e| e.contains("cross-branch contamination")));
    }

    // --- empty save passes clean (B7) ---
    #[test]
    fn empty_save_clean() {
        let d = tmp();
        fs::create_dir_all(d.join("TURNS")).unwrap();
        w(&d, "STATE.md", "save_revision: 0\nlast_turn: 0\n");
        let r = validate(&d);
        assert!(r.errors.is_empty(), "{:?}", r.errors);
        assert!(r.warnings.is_empty(), "{:?}", r.warnings);
    }

    // --- parseEnvelope ---
    #[test]
    fn parse_envelope_fields() {
        let env = "# T0002\n\n## Envelope\nmode: DIALOGUE\nworld_time_after: Year 812, Day 7\nposition: Keep, entrance hall\n\n## Committed deltas\n| op | target | value |\n|---|---|---|\n| add | world | a fact [T0002] |\n\n## Close\nsave_revision: 2\n";
        let pe = parse_envelope(env, 2);
        assert_eq!(pe.env_get("world_time_after"), Some("Year 812, Day 7"));
        assert_eq!(pe.close_get("save_revision"), Some("2"));
        assert_eq!(pe.num, 2);
    }

    // --- compare: STATE-vs-log drift + clean ---
    #[test]
    fn compare_drift_and_clean() {
        let d = tmp();
        w(&d, "TURNS/T0001.md", "# T0001\n\n## Envelope\nworld_time_after: Year 812, Day 1\nposition: nursery\n\n## Close\nsave_revision: 1\n");
        w(&d, "TURNS/T0002.md", "# T0002\n\n## Envelope\nworld_time_after: Year 812, Day 7\nposition: Keep, entrance hall\n\n## Close\nsave_revision: 2\n");
        w(&d, "STATE.md", "last_turn: 0002\nsave_revision: sync-9\nworld_date: Year 812, Day 1\nposition: nursery\n");
        let drift = compare(&d);
        let fields: Vec<&str> = drift.iter().map(|x| x.field.as_str()).collect();
        assert!(fields.contains(&"world_date"), "{:?}", fields);
        assert!(fields.contains(&"position"), "{:?}", fields);
        assert!(fields.contains(&"save_revision"), "{:?}", fields);
        let dd = derive(&d);
        assert_eq!(dd.world_date.as_deref(), Some("Year 812, Day 7"));
        // matching STATE -> no drift
        w(&d, "STATE.md", "last_turn: 0002\nsave_revision: 2\nworld_date: Year 812, Day 7\nposition: Keep, entrance hall\n");
        assert_eq!(compare(&d).len(), 0);
    }

    // --- preflight: clean review-required, bad blocked, deterministic ---
    #[test]
    fn preflight_states() {
        let clean = tmp();
        for n in 1..=3 {
            w(&clean, &format!("TURNS/T000{n}.md"), &format!("# T000{n}\n"));
        }
        w(&clean, "STATE.md", "save_revision: 3\nlast_turn: 0003\nengine_version: 0.11\n");
        let pf = preflight(&clean);
        assert_eq!(pf.status, "review-required");
        assert!(pf.structural_ready);
        assert!(pf.required_review.iter().any(|(k, _)| *k == "payoff"));
        assert!(pf.required_review.iter().any(|(k, _)| *k == "coverage"));

        let bad = tmp();
        for n in [1, 2, 4] {
            w(&bad, &format!("TURNS/T000{n}.md"), "#\n");
        }
        w(&bad, "STATE.md", "save_revision: 2\nlast_turn: 0002\n");
        assert_eq!(preflight(&bad).status, "blocked");
    }
}
