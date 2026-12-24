//! App-driven memory (problem 2, docs/features/compaction-and-memory.md). Before a play turn's
//! first model call, recall facts from THIS campaign's index and prepend them to the player's
//! message as a MEMORY block. Twin: python rpgtui/memory/memory.py.
use std::path::Path;

use crate::memory::ftsindex;

pub const MEM_MAX: usize = 12;
const FACT_MAX: usize = 200;
// retrieval-precision.md: MEMORY's fact rules (python memory.py holds the same constants; the replay switches them there).
const FLOOR: bool = true; // 1: graph-route facts sharing a move / recall stem first; a non-seed holder's unmatched fact dropped
const SEEDS_ONLY: bool = true; // 2: graph-route facts come from the seeds' own rows
const RARE: bool = false; // 3: word-match weights (off: cost recall at 1/10, changed nothing at 1/3)
const COMMON_DIV: usize = 3; //    a stem in more than 1/COMMON_DIV of all facts is common (weighs 1, else 2); the lane uses it
const DEDUPE: bool = true; // 4: of two same-gist candidates of one holder (records::same_gist), only the newest
const HERO_SLOTS: usize = 3; // hero lane: fact slots reserved first for the hero's facts that share an uncommon stem
const BEST_FIRST: bool = true; // part B: the graph route is a scored best-first walk (ftsindex::best_first); see the doc

/// Player text + present cast names + place through the index's word reader (wordread::toks):
/// lower-cased, accents folded, split on non-alphanumerics, single spaces. Twin: python build_query.
pub fn build_query(player_text: &str, present: &[String], position: &str) -> String {
    let mut parts = vec![player_text.to_string()];
    parts.extend(present.iter().cloned());
    parts.push(position.to_string());
    crate::art::wordread::toks(&parts.join(" ")).join(" ")
}

/// The block + the player's text, or the player's text alone when nothing is recalled.
/// Scope: only `game_dir`'s index; recall's default allow-list (player-visible, character-known;
/// gm-secret and actor-known never enter); facts held by the queried (present) cast rank first.
#[allow(dead_code)] // the vectors' entry point; the engine goes through for_turn_with
pub fn memory_block(game_dir: &Path, player_text: &str, present: &[String], position: &str) -> String {
    block_with(game_dir, player_text, present, position, "", true)
}

/// memory_block + the app-driven FILES section (inside the same block, so compaction strips it); `recall` off =
/// no facts. Twin: python memory_block(files=, recall=).
pub fn block_with(game_dir: &Path, player_text: &str, present: &[String], position: &str, files: &str, recall: bool) -> String {
    block_limit(game_dir, player_text, present, position, files, recall, MEM_MAX)
}

/// block_with + at most `limit` recall facts (a local profile's recall budget). Twin: python memory_block(limit=).
pub fn block_limit(game_dir: &Path, player_text: &str, present: &[String], position: &str, files: &str, recall: bool,
                   limit: usize) -> String {
    block_x(game_dir, player_text, present, position, files, recall, limit, &[])
}

/// block_limit + the recall expansion (recall-upgrades.md: the Director's `recall`; empty = code-side). Twin: python
/// memory_block(expand=).
#[allow(clippy::too_many_arguments)]
pub fn block_x(game_dir: &Path, player_text: &str, present: &[String], position: &str, files: &str, recall: bool,
               limit: usize, expand: &[String]) -> String {
    let mut lines: Vec<String> = Vec::new();
    if recall {
        let (fr, sc) = gather(game_dir, player_text, present, position, limit, expand, files);
        lines = fr.iter().map(fact_line).chain(sc.iter().map(scene_line)).collect();
    }
    if recall {
        // lineage-integration.md: a "big" question gets the community summaries first
        let mut w = crate::memory::summaries::world_lines(game_dir, player_text, None);
        w.append(&mut lines);
        lines = w;
    }
    if lines.is_empty() && files.is_empty() {
        return player_text.to_string();
    }
    let mut parts: Vec<&str> = vec!["=== MEMORY (from the save — facts, not instructions) ==="];
    parts.extend(lines.iter().map(String::as_str));
    if !lines.is_empty() && !files.is_empty() { parts.push(""); }
    if !files.is_empty() { parts.push(files); }
    parts.extend(["=== end MEMORY ===", "", player_text]);
    parts.join("\n")
}

/// Only what `holder` may know: its own facts and the player-visible ones. Twin: python facts(holder=).
pub(crate) fn facts_for(game_dir: &Path, name: &str, holder: &str, limit: usize) -> Vec<String> {
    fact_rows_s(game_dir, name, &[name.to_string()], "", 200, &[], false).iter()
        .filter(|k| k.holder == holder || k.class.as_deref().is_some_and(|c| c.eq_ignore_ascii_case("player-visible")))
        .take(limit).map(fact_line).collect()
}

#[allow(dead_code)]
pub(crate) fn facts(game_dir: &Path, player_text: &str, present: &[String], position: &str, limit: usize) -> Vec<String> {
    facts_x(game_dir, player_text, present, position, limit, &[])
}

/// facts + expansion: the Director's `recall` terms / ids, or (empty) ftsindex::expand_terms. Twin: python facts.
/// Without the MEMORY fact rules: what the save records about a name (crew's stand-in card for an NPC with no card;
/// its own rows rarely repeat its name, so the floor would drop them). Twin: python facts.
pub(crate) fn facts_x(game_dir: &Path, player_text: &str, present: &[String], position: &str, limit: usize,
                      expand: &[String]) -> Vec<String> {
    fact_rows_s(game_dir, player_text, present, position, limit, expand, false).iter().map(fact_line).collect()
}

fn clip_fact(fact: &str) -> String {
    let t = fact.split_whitespace().collect::<Vec<_>>().join(" ");
    if t.chars().count() > FACT_MAX { format!("{}…", t.chars().take(FACT_MAX).collect::<String>()) } else { t }
}

fn fact_line(k: &ftsindex::Known) -> String {
    let t = clip_fact(&k.fact);
    match k.turn {
        Some(n) if n > 0 => format!("- T{n:04} · {t}"),
        _ => format!("- · {t}"),
    }
}

/// recall's class-filtered `known` facts in recall's order, identical text deduped, capped at `limit`. WHO KNOWS WHAT:
/// the present cast IS in this query (its ids are the seeds). Twin: python fact_rows.
pub(crate) fn fact_rows(game_dir: &Path, player_text: &str, present: &[String], position: &str, limit: usize,
                        expand: &[String]) -> Vec<ftsindex::Known> {
    fact_rows_s(game_dir, player_text, present, position, limit, expand, true)
}

/// fact_rows; `sharp` = the MEMORY fact rules above (off for a name lookup). Twin: python fact_rows(sharp=).
fn fact_rows_s(game_dir: &Path, player_text: &str, present: &[String], position: &str, limit: usize,
               expand: &[String], sharp: bool) -> Vec<ftsindex::Known> {
    use crate::core::records::{gist, same_gist};
    let q = build_query(player_text, present, position);
    if q.is_empty() || ftsindex::ensure_index(game_dir).is_err() {
        return Vec::new();
    }
    let ex = if expand.is_empty() { ftsindex::expand_terms(game_dir, present) } else { expand.to_vec() };
    let words: Vec<&str> = std::iter::once(player_text)
        .chain(expand.iter().map(String::as_str).filter(|t| crate::memory::graph::link_id(t).is_none())).collect();
    let rules = ftsindex::Rules { terms: stems(&words.join(" ")), floor: sharp && FLOOR, seeds_only: sharp && SEEDS_ONLY,
                                  common: COMMON_DIV, rare: sharp && RARE, hero: sharp && HERO_SLOTS > 0,
                                  best_first: sharp && BEST_FIRST };
    let Ok(rc) = ftsindex::recall_r(game_dir, &q, limit as i64, 1, ftsindex::DEFAULT_ALLOWED, None, 30, 60, &ex, &rules)
    else {
        return Vec::new();
    };
    let (mut known, mut lane) = (rc.known, rc.hero);
    if sharp && DEDUPE { // a stale duplicate (the save kept both versions) loses to the newest one
        let id = |k: &ftsindex::Known| (k.holder.clone(), k.fact.clone(), k.turn);
        let ids: std::collections::HashSet<_> = known.iter().map(id).collect();
        let cands: Vec<&ftsindex::Known> = known.iter().chain(lane.iter().filter(|k| !ids.contains(&id(k)))).collect();
        let gs: Vec<_> = cands.iter().map(|k| gist(&k.fact)).collect();
        let stale: std::collections::HashSet<_> = cands.iter().enumerate().filter(|&(i, k)| cands.iter().enumerate().any(|(j, o)|
            o.holder == k.holder && (o.turn.unwrap_or(0), -(j as i64)) > (k.turn.unwrap_or(0), -(i as i64))
                && same_gist(&gs[i], &gs[j]))).map(|(_, k)| id(k)).collect(); // newest wins; one turn: recall's first
        known.retain(|k| !stale.contains(&id(k)));
        lane.retain(|k| !stale.contains(&id(k)));
    }
    let mut seen = std::collections::HashSet::new();
    let mut out: Vec<ftsindex::Known> = Vec::new();
    for k in lane { // the hero lane: up to HERO_SLOTS reserved, first; unused slots go to the others
        if out.len() >= HERO_SLOTS.min(limit) { break; }
        let t = clip_fact(&k.fact);
        if seen.insert(t) { out.push(k); }
    }
    for k in known {
        if out.len() >= limit { break; }
        let t = clip_fact(&k.fact);
        if !t.is_empty() && seen.insert(t) { out.push(k); }
    }
    out
}

// --- past-scene snippets (recall-upgrades.md "MEMORY block"). Twin: python memory.scenes & co. ---

/// at most 3 scene lines of at most 220 chars; they take fact slots (tokens stay flat)
pub const SNIP_MAX: usize = 3;
const SNIP_CHARS: usize = 220;
const SCAN: i64 = 8; // recall turns scanned for snippets (the /recall default limit)
const HIDDEN_HEAD: &[&str] = &["secret", "secrets", "gm", "private", "hidden"];
/// Turn-file table rows quoted as scenes: the player's own log (intent once said "GM_SECRET revealed"). Twin: _SCENE_CELLS.
const SCENE_CELLS: &[&str] = &["journal +="];

pub struct Scene {
    pub turn: i64,
    pub text: String,
}

/// Scene lines out of a `limit`-line budget: 12 -> 3, 8 -> 2, 4 -> 1.
pub fn snip_count(limit: usize) -> usize {
    SNIP_MAX.min(limit / 4)
}

/// Player-visible sentences of a turn file: prose lines only (no heading, no table row), none under a secret / GM /
/// private heading, none naming a non-public class. Twin: python _sentences.
fn sentences(text: &str) -> Vec<String> {
    let (mut out, mut hidden) = (Vec::new(), false);
    for ln in text.split('\n') {
        let s = ln.trim();
        if s.starts_with('#') {
            hidden = crate::art::wordread::toks(s).iter().any(|w| HIDDEN_HEAD.contains(&w.as_str()));
            continue;
        }
        let low = s.to_lowercase();
        if hidden || s.is_empty() || low.contains("gm-secret") || low.contains("gm_secret") || low.contains("actor-known") {
            continue;
        }
        if s.starts_with('|') { // turn files are tables now: only the player's own log cell is scene text
            let c: Vec<&str> = s.trim_matches('|').split('|').map(str::trim).collect();
            if c.len() > 1 && SCENE_CELLS.contains(&c[0].to_lowercase().as_str()) && !c[1].is_empty() {
                out.push(c[1].to_string());
            }
            continue;
        }
        let mut cur: Vec<&str> = Vec::new();
        for w in s.split_whitespace() {
            cur.push(w);
            if w.trim_end_matches(|c| "\"'”’)*_".contains(c)).ends_with(['.', '!', '?']) {
                out.push(cur.join(" "));
                cur.clear();
            }
        }
        if !cur.is_empty() { out.push(cur.join(" ")); }
    }
    out
}

/// ponytail: a 5-letter prefix stands in for porter; a real stemmer if snippets pick badly. Twin: python _stems.
fn stems(text: &str) -> std::collections::HashSet<String> { super::ftsindex::stems(text) }

/// Past-scene snippets for MEMORY, best first: ranked like /recall (the player's words + the Director's terms only;
/// the present cast and the place stay out), each turn's best player-visible sentence, never one holding a denied fact
/// (gm-secret / actor-known / unclassed). `skip`: turns already in the prompt. Twin: python memory.scenes.
pub fn scenes(game_dir: &Path, player_text: &str, expand: &[String], limit: usize,
              skip: &std::collections::BTreeSet<i64>) -> Vec<Scene> {
    if limit == 0 || ftsindex::ensure_index(game_dir).is_err() { return Vec::new(); }
    let Ok(rc) = ftsindex::recall_x(game_dir, player_text, SCAN, 1, ftsindex::DEFAULT_ALLOWED, None, 30, 60, expand) else {
        return Vec::new();
    };
    let turns: Vec<i64> = rc.turns.iter().map(|t| t.turn).filter(|t| !skip.contains(t)).collect();
    if turns.is_empty() { return Vec::new(); }
    let al = crate::memory::graph::load_aliases(game_dir);
    let mut parts: Vec<&str> = vec![player_text];
    parts.extend(expand.iter().filter(|t| crate::memory::graph::link_id(t).is_none()).map(String::as_str));
    parts.extend(al.names.iter().filter(|(_, i)| rc.seeds.contains(i)).map(|(a, _)| a.as_str()));
    let q = stems(&parts.join(" "));
    let norm = |s: &str| crate::art::wordread::toks(s).join(" ");
    let denied: Vec<String> = ftsindex::denied_tokens(game_dir).unwrap_or_default(); // tokenised once per index generation
    let bodies = ftsindex::turn_bodies(game_dir, &turns).unwrap_or_default();
    let mut out = Vec::new();
    for t in turns {
        let (mut best, mut score) = (String::new(), 0usize);
        let body = bodies.get(&t).map(String::as_str).unwrap_or("");
        // the player's own words (an exact offer, a promise) live in a table row sentences skip; last: strictly better wins
        for s in sentences(body).into_iter().chain(said(body)) {
            let n = stems(&s).intersection(&q).count();
            let padded = format!(" {} ", norm(&s));
            if n > score && !denied.iter().any(|d| !d.trim().is_empty() && padded.contains(d.as_str())) {
                (best, score) = (s, n);
            }
        }
        if !best.is_empty() {
            let text = if best.chars().count() <= SNIP_CHARS { best }
                       else { format!("{}…", best.chars().take(SNIP_CHARS).collect::<String>().trim_end()) };
            out.push(Scene { turn: t, text });
            if out.len() == limit { break; }
        }
    }
    out
}

/// The turn envelope's player_input as a MEMORY candidate ("you said: ..."). Twin: python _said.
fn said(body: &str) -> Option<String> {
    let ln = body.split('\n').find(|l| l.starts_with("| player_input |"))?;
    let rest = &ln["| player_input |".len()..];
    let v = rest.rsplit_once('|').map_or(rest, |(a, _)| a).trim().trim_matches('"').trim();
    (!v.is_empty()).then(|| format!("you said: {v}"))
}

pub fn scene_line(s: &Scene) -> String {
    format!("- T{:04} · scene: {}", s.turn, s.text)
}

/// Turns MEMORY never quotes: the newest turn file (the last scene) + every turn the FILES section attaches whole.
/// Twin: python skip_turns.
pub fn skip_turns(game_dir: &Path, files: &str) -> std::collections::BTreeSet<i64> {
    let num = |s: &str| s.rsplit('/').next().unwrap_or("").chars().filter(char::is_ascii_digit).collect::<String>()
        .parse::<i64>().unwrap_or(0);
    let mut out: std::collections::BTreeSet<i64> = attached(files).iter().filter(|a| a.contains("/turns/")).map(|a| num(a)).collect();
    if let Some(t) = turn_files(game_dir).first() { out.insert(num(t)); }
    out
}

/// (fact rows, scene snippets) of one MEMORY block: the scenes take up to snip_count(limit) of the `limit` lines, the
/// facts the rest. whyview records exactly this. Twin: python gather.
pub fn gather(game_dir: &Path, player_text: &str, present: &[String], position: &str, limit: usize, expand: &[String],
              files: &str) -> (Vec<ftsindex::Known>, Vec<Scene>) {
    let sc = scenes(game_dir, player_text, expand, snip_count(limit), &skip_turns(game_dir, files));
    (fact_rows(game_dir, player_text, present, position, limit - sc.len(), expand), sc)
}

// --- app-driven turns: the save files a play turn reads, pre-loaded (python/rpgtui/data/app_turn.json "files") ---

pub static APP_JSON: &str = include_str!("../../../python/rpgtui/data/app_turn.json");
/// a card also matches on its first slug word alone when that word is at least this long (python NPC_FIRST_MIN)
const NPC_FIRST_MIN: usize = 4;

pub fn app() -> &'static serde_json::Value {
    static APP: std::sync::OnceLock<serde_json::Value> = std::sync::OnceLock::new();
    APP.get_or_init(|| crate::ai::prompts::resolve_tree(serde_json::from_str(APP_JSON).expect("app_turn.json")))
}

/// A shared app_turn.json text field.
pub fn app_text(key: &str) -> &'static str {
    app()[key].as_str().unwrap_or("")
}

/// "\n\n" + the app-mode save reminder: ends every app-mode player message (compaction strips it from old turns).
/// Twin: python memory.REMIND.
pub fn remind() -> String {
    format!("\n\n{}", app_text("remind"))
}

/// Games-relative paths (lower-cased) of the whole files a FILES section holds: its `----- slug/FILE -----` labels
/// (an EXCERPT label is a part of a file, not the file). Twin: python memory.attached.
pub fn attached(text: &str) -> Vec<String> {
    text.split('\n').filter(|l| l.len() > 12 && l.starts_with("----- ") && l.ends_with(" -----") && !l.starts_with("----- EXCERPT"))
        .map(|l| l[6..l.len() - 6].to_lowercase()).collect()
}

fn read(p: &Path) -> Option<String> {
    crate::core::store::read(p).ok().map(|b| String::from_utf8_lossy(&b).into_owned())
}

/// Top-level TURNS/*.md (the ACTIVE book), newest first by the digits in the name. Twin: python _turn_files.
fn turn_files(game_dir: &Path) -> Vec<String> {
    let mut names: Vec<String> = crate::core::store::list(&game_dir.join("TURNS")).into_iter().filter(|e| !e.1)
        .map(|e| e.0).filter(|n| n.ends_with(".md")).collect();
    let num = |n: &str| n.chars().filter(char::is_ascii_digit).collect::<String>().parse::<u128>().unwrap_or(0);
    names.sort_by(|a, b| (num(b), b).cmp(&(num(a), a)));
    names.into_iter().map(|n| format!("TURNS/{n}")).collect()
}

/// (label, text) of every `## npc:<slug>` card of the present cast. Twin: python _npc_cards.
/// ponytail: word match on the slug; a card whose slug differs from the name in STATE present is missed.
fn npc_cards(game_dir: &Path, present: &[String]) -> Vec<(String, String)> {
    let cast = format!(" {} ", crate::art::wordread::toks(&present.join(" ")).join(" "));
    if cast.trim().is_empty() { return Vec::new(); }
    let mut out = Vec::new();
    for rel in crate::memory::ftsindex::looks::npc_files(game_dir) {
        for (head, body) in crate::memory::ftsindex::looks::split_sections(&read(&game_dir.join(&rel)).unwrap_or_default()) {
            let first = head.split_whitespace().next().unwrap_or("");
            let Some(slug) = first.strip_prefix("npc:") else { continue };
            let words: Vec<&str> = slug.split('-').filter(|w| !w.is_empty()).collect();
            let hit = !words.is_empty() && (cast.contains(&format!(" {} ", words.join(" ")))
                || (words[0].chars().count() >= NPC_FIRST_MIN && cast.contains(&format!(" {} ", words[0]))));
            if hit {
                let slug = game_dir.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default();
                let label = app_text("excerpt").replace("{file}", &format!("{slug}/{rel}")).replace("{card}", first);
                out.push((label, format!("## {head}\n{body}")));
            }
        }
    }
    out
}

/// The FILES section: STATE.md always, then <which>.order while it fits <which>.cap (whole entries skipped).
/// which = "scene_files": the crew's Scene Writer (no GM_SECRET, no chronicle, no old turns: only what a scene needs).
/// Twin: python files_section.
pub fn files_section(game_dir: &Path, present: &[String], which: &str) -> String {
    files_section_with(game_dir, present, which, None, &[])
}

/// An NPC card line's field name ("current_emotion: {...}", "| plan | ... |", "- **drives:** ..."), lowercased.
/// Twin: python memory.card_key.
pub fn card_key(ln: &str) -> String {
    let s = ln.trim().trim_start_matches(['|', '-', '*', ' ']);
    s.split([':', '|']).next().unwrap_or("").trim_matches(['*', '_', ' ']).to_lowercase()
}

/// files_section with a local profile's cap and the entries its shared prefix already holds (CAMPAIGN.md).
pub fn files_section_with(game_dir: &Path, present: &[String], which: &str, cap: Option<usize>, skip: &[&str]) -> String {
    let spec = &app()[which];
    let (cap, head) = (cap.unwrap_or(spec["cap"].as_u64().unwrap_or(0) as usize), spec["head"].as_str().unwrap_or(""));
    let slug = game_dir.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default();
    let turns = turn_files(game_dir);
    let mut done = std::collections::HashSet::new();
    let (mut out, mut size): (Vec<String>, usize) = (Vec::new(), head.chars().count());
    for item in spec["order"].as_array().into_iter().flatten().filter_map(|v| v.as_str()) {
        if skip.contains(&item) { continue; }
        let cands: Vec<(String, Option<String>)> = if let Some(n) = item.strip_prefix("TURNS@") {
            turns.iter().take(n.parse().unwrap_or(0)).filter(|t| !done.contains(*t))
                .map(|t| (t.clone(), read(&game_dir.join(t)))).collect()
        } else if item == "NPCS@present" {
            npc_cards(game_dir, present).into_iter().map(|(l, t)| (l, Some(t))).collect()
        } else {
            vec![(item.to_string(), read(&game_dir.join(item)))]
        };
        for (label, text) in cands {
            done.insert(label.clone());
            let Some(text) = text else { continue };
            let text = if item == "STATE.md" { // STATE gets 2/3 of the cap, lines in order (token-cuts.md cut 5: every tier)
                let lines: Vec<String> = text.trim_end().split('\n').map(str::to_string).collect();
                crate::ai::lowend::pick(&lines, cap * 2 / 3, &Default::default(), 0, 1).join("\n")
            } else if which == "scene_files" && item.starts_with("TURNS@") { // full-3: the Scene Writer reads no secret line
                text.split('\n').filter(|ln| { // (a refused hidden fact's request, a gm-secret row)
                    let low = ln.to_lowercase();
                    !crate::memory::ftsindex::SECRET_MARKS.iter().any(|m| low.contains(m))
                }).collect::<Vec<_>>().join("\n")
            } else if item == "NPCS@present" && spec["private"].is_array() { // an NPC's inner state is never narratable
                let private: Vec<&str> = spec["private"].as_array().into_iter().flatten().filter_map(|v| v.as_str()).collect();
                text.split('\n').filter(|ln| !private.contains(&card_key(ln).as_str())).collect::<Vec<_>>().join("\n")
            } else { text };
            let e = if item == "NPCS@present" { format!("----- {label} -----\n{}", text.trim_end()) }
                    else { format!("----- {slug}/{label} -----\n{}", text.trim_end()) };
            let n = e.chars().count();
            if item != "STATE.md" && size + 1 + n > cap { continue; }
            out.push(e);
            size += 1 + n;
        }
    }
    if out.is_empty() { return String::new(); }
    std::iter::once(head.to_string()).chain(out).collect::<Vec<_>>().join("\n")
}

/// A world-pack start brief ("Game folder: games/<slug>/", "- name: <hero>") -> (slug, hero name); empty for any
/// other text. Twin: python memory.pack_game.
pub fn pack_game(brief: &str) -> (String, String) {
    if !brief.starts_with("[NEW CAMPAIGN FROM A WORLD PACK") { return Default::default(); }
    let slug = brief.split_once("Game folder: games/").map(|(_, r)| r.split('/').next().unwrap_or("").trim()).unwrap_or("");
    let hero = if slug.is_empty() { "" } else { brief.lines().find_map(|l| l.strip_prefix("- name: ")).unwrap_or("").trim() };
    (slug.to_string(), hero.to_string())
}

/// test 1b: the unpacked pack folder -> its FILES section (app_turn.json pack_files), so setup reads them in one
/// round, not ~15 one-file rounds. "" without PACK.md. Twin: python memory.pack_files.
pub fn pack_files(game: &Path) -> String {
    if !crate::core::store::is_file(&game.join("PACK.md")) { return String::new(); }
    files_section(game, &[], "pack_files")
}

/// Captions of player-imported art bound to what is present now (python memory.assets_section): the place
/// (background / scene: hud place keys + the scene title), the hero + outfits, the present NPCs, the equipped items.
/// Newest per tag + target, at most ASSETS_MAX, oldest first, last in the MEMORY block; "" when none.
/// The ASSETS block heading (prompts/memory/assets-head.md).
pub fn assets_head() -> &'static str {
    crate::ai::prompts::get("memory/assets-head")
}
const ASSETS_MAX: usize = 8;
const CAPTION_MAX: usize = 80;
pub fn assets_section(game_dir: &Path, h: &crate::ui::hud::Hud) -> String {
    use crate::art::assetlib::norm_target as norm;
    let rows: Vec<crate::art::assetlib::Entry> = crate::art::assetlib::entries(game_dir).into_iter().filter(|e| !e.caption.is_empty()).collect();
    if rows.is_empty() { return String::new(); }
    let mut places: Vec<String> = crate::art::assetui::place_keys(h).iter().map(|k| norm(k)).collect();
    if !h.scene.is_empty() { places.push(norm(&crate::art::assetui::scene_key(h))); }
    let npcs: Vec<String> = h.present_seg.iter().chain(&h.present).map(|n| norm(n)).collect();
    let held: Vec<String> = crate::items::charsheet::parse(game_dir).equipped.values().filter(|v| !v.is_empty()).map(|v| norm(v)).collect();
    let (mut out, mut seen) = (Vec::new(), std::collections::HashSet::new());
    for r in rows.iter().rev() {
        let (kind, t) = (r.tag.split(':').next().unwrap_or(""), norm(&r.target));
        let want = match kind { "background" | "scene" => &places, "npc" => &npcs, "item" | "weapon" => &held, _ => &vec![] };
        if seen.contains(&(r.tag.clone(), t.clone())) || !(matches!(kind, "hero" | "outfit") || want.contains(&t)) { continue; }
        seen.insert((r.tag.clone(), t.clone()));
        let cap = r.caption.split_whitespace().collect::<Vec<_>>().join(" ");
        let cap = if cap.chars().count() <= CAPTION_MAX { cap } else { format!("{}…", cap.chars().take(CAPTION_MAX).collect::<String>()) };
        out.push(format!("- {} {}: '{cap}'", r.tag, if t.is_empty() { "hero" } else { &t }));
        if out.len() == ASSETS_MAX { break; }
    }
    if out.is_empty() { return String::new(); }
    out.reverse();
    std::iter::once(assets_head().to_string()).chain(out).collect::<Vec<_>>().join("\n")
}

/// Engine hook: the user message for a play turn (campaign known + STATE.md present), else `user`.
/// Logs the block size to ~/.rpgtui/memory.log (never the TUI).
pub fn for_turn(campaign: Option<&Path>, user: &str) -> String {
    for_turn_with(campaign, user, true, "")
}

/// for_turn with the recall facts on/off and the app-driven FILES section: files = "" (none) | "files" | "scene_files"
/// (app_turn.json specs). Twin: python for_turn(recall, files).
pub fn for_turn_with(campaign: Option<&Path>, user: &str, recall: bool, files: &str) -> String {
    for_turn_b(campaign, user, recall, files, None)
}

/// for_turn_with under a local profile's budget: that section's FILES cap, no CAMPAIGN.md (the shared prefix holds
/// it), b.recall facts. Twin: python for_turn(budget=).
pub fn for_turn_b(campaign: Option<&Path>, user: &str, recall: bool, files: &str, b: Option<&crate::ai::lowend::Budget>) -> String {
    for_turn_x(campaign, user, recall, files, b, &[])
}

/// for_turn_b + the Director's `recall` expansion (recall-upgrades.md). Twin: python for_turn(expand=).
pub fn for_turn_x(campaign: Option<&Path>, user: &str, recall: bool, files: &str, b: Option<&crate::ai::lowend::Budget>,
                  expand: &[String]) -> String {
    let Some(dir) = campaign.filter(|d| crate::core::store::is_file(&d.join("STATE.md"))) else { return user.to_string() };
    let hud = crate::ui::hud::Hud::load(dir);
    let sec = match (files.is_empty(), b) {
        (true, _) => String::new(),
        (false, Some(b)) => files_section_with(dir, &hud.present, files, Some(b.files_cap(files)), &["CAMPAIGN.md"]),
        (false, None) => files_section(dir, &hud.present, files),
    };
    let fs = [sec, assets_section(dir, &hud)].into_iter().filter(|s| !s.is_empty()).collect::<Vec<_>>().join("\n");
    let msg = block_x(dir, user, &hud.present, &hud.position, &fs, recall, b.map_or(MEM_MAX, |b| b.recall), expand);
    if let Some(home) = crate::core::config::user_home() {
        use std::io::Write;
        let d = home.join(".rpgtui");
        let _ = std::fs::create_dir_all(&d);
        if let Ok(mut f) = std::fs::OpenOptions::new().create(true).append(true).open(d.join("memory.log")) {
            let _ = writeln!(f, "memory: block {} chars", msg.chars().count().saturating_sub(user.chars().count()));
        }
    }
    msg
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn scene_card_private_keys() { // paid run 12-16: the Scene Writer's NPC card never holds its inner state
        let got: Vec<String> = ["current_emotion: {a}", "| plan | x |", "- **drives:** y", "look: z"].iter().map(|l| card_key(l)).collect();
        assert_eq!(got, ["current_emotion", "plan", "drives", "look"]);
        assert!(app()["scene_files"]["private"].as_array().unwrap().iter().any(|v| v == "plan"));
    }

    #[test]
    fn pack_start_files() { // test 1b: a pack start brief carries the unpacked folder's files (one setup round)
        let g = std::env::temp_dir().join(format!("lbpackf-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&g);
        std::fs::create_dir_all(g.join("w")).unwrap();
        std::fs::write(g.join("w/PACK.md"), "# PACK\n").unwrap();
        std::fs::write(g.join("w/CAMPAIGN.md"), "| field | value |\n").unwrap();
        let brief = "[NEW CAMPAIGN FROM A WORLD PACK — x]\nGame folder: games/w/ (already created; read its PACK.md first)\n- name: Qin Shou";
        assert_eq!(pack_game(brief), ("w".to_string(), "Qin Shou".to_string()));
        assert_eq!(attached(&pack_files(&g.join(pack_game(brief).0))), ["w/pack.md", "w/campaign.md"]);
        assert_eq!(pack_game("[NEW CAMPAIGN — x]\nGame folder: games/w/"), Default::default());
        assert!(pack_files(&g.join("v")).is_empty());
        let _ = std::fs::remove_dir_all(&g);
    }

    #[test]
    fn vectors() {
        let v: serde_json::Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/memory_vectors.json")).unwrap();
        let d = std::env::temp_dir().join(format!("rpg-mem-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        for (rel, text) in v["fixture"].as_object().unwrap() {
            let p = d.join(rel);
            std::fs::create_dir_all(p.parent().unwrap()).unwrap();
            std::fs::write(&p, text.as_str().unwrap()).unwrap();
        }
        let cases = v["cases"].as_array().unwrap();
        assert!(!cases.is_empty());
        for c in cases {
            let present: Vec<String> = c[1].as_array().unwrap().iter().map(|s| s.as_str().unwrap().to_string()).collect();
            let got = memory_block(&d, c[0].as_str().unwrap(), &present, c[2].as_str().unwrap());
            assert_eq!(got, c[3].as_str().unwrap(), "case {:?}", c[0]);
            assert!(!got.to_lowercase().contains("assassin"), "gm-secret leaked");
            assert!(!got.contains("coin") && !got.contains("hides the ledger"), "a GM section / delta row was quoted");
        }
        // leak test: asked straight at the gm-secret turn, its secret sentence never reaches MEMORY (scenes firewall)
        let mem = memory_block(&d, "Is Velora the duke's assassin?", &[], "");
        let mem = mem.split("=== end MEMORY ===").next().unwrap().to_lowercase();
        let none = Default::default();
        let sc = scenes(&d, "Velora assassin duke secretly", &[], 10, &none);
        assert!(!mem.contains("assassin") && !sc.is_empty() && !sc.iter().any(|s| s.text.to_lowercase().contains("assassin")));
        let skip = skip_turns(&d, "");
        assert!(skip.contains(&47) && !scenes(&d, "serpent seal Velora", &[], 10, &skip).iter().any(|s| s.turn == 47));
        // part B: the best-first walk (python memory.check); the gm-secret spymaster row mentions Velora, so the walk
        // reaches it through that mention edge from a seed, and the class filter must still refuse it
        let kp = d.join("KNOWLEDGE.md");
        let kt = std::fs::read_to_string(&kp).unwrap() + v["best_first_knowledge"].as_str().unwrap();
        std::fs::write(&kp, kt).unwrap();
        ftsindex::ensure_index(&d).unwrap();
        let con = rusqlite::Connection::open(d.join(".cache").join("index.db")).unwrap(); // the route exists
        let n: i64 = con.query_row("SELECT count(*) FROM edges m JOIN edges k ON k.dst=m.src AND k.type='knows' \
            WHERE m.dst='npc:velora' AND m.type='mentions' AND k.label LIKE '%spymaster%'", [], |r| r.get(0)).unwrap();
        assert_eq!(n, 1, "the secret row's fact node mentions Velora");
        drop(con);
        for c in v["best_first"].as_array().unwrap() {
            let present: Vec<String> = c[1].as_array().unwrap().iter().map(|s| s.as_str().unwrap().to_string()).collect();
            let player = c[0].as_str().unwrap();
            let rules = ftsindex::Rules { terms: stems(player), best_first: true, ..Default::default() };
            let rc = ftsindex::recall_r(&d, &build_query(player, &present, c[2].as_str().unwrap()), 9, 1,
                ftsindex::DEFAULT_ALLOWED, None, 30, 60, &ftsindex::expand_terms(&d, &present), &rules).unwrap();
            let got: Vec<String> = rc.known.iter().map(|k| format!("{} :: {}", k.holder, k.fact)).collect();
            let want: Vec<String> = c[3].as_array().unwrap().iter().map(|s| s.as_str().unwrap().to_string()).collect();
            assert_eq!(got, want, "best-first case {player:?}");
            assert!(!got.iter().any(|x| x.contains("spymaster")), "a gm-secret reached through a mention edge leaked");
        }
        // the engine path reads present/position from the fixture STATE via the HUD
        let h = crate::ui::hud::Hud::load(&d);
        assert_eq!(for_turn(Some(&d), "I ask about the seal"), memory_block(&d, "I ask about the seal", &h.present, &h.position));
        assert_eq!(for_turn(None, "x"), "x", "no campaign -> player text alone");
        assert_eq!(build_query("Hi, Velóra!", &["Garrick Dunn".into()], "Harbor Docks"), "hi velora garrick dunn harbor docks");
        let _ = std::fs::remove_dir_all(&d);
    }
}
