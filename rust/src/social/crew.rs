//! The agent crew's building blocks (docs/features/agent-crew.md Part 2). Twin of python/rpgtui/social/crew.py, both read
//! python/rpgtui/data/crew.json; prompt bytes pinned by data/crew_vectors.json (`cargo test crew`).
//! Pure code, no model calls (engine::crew runs the turn plan with these).
use crate::core::pipeline::{self, fill};
use crate::core::records::{self, cells, py_dumps, py_str, tables, J};
use serde_json::{json, Value};
use std::collections::BTreeMap;
use std::path::Path;
use std::sync::OnceLock;

const DATA: &str = include_str!("../../../python/rpgtui/data/crew.json");
const TABLE_FILES: [&str; 4] = ["KNOWLEDGE.md", "RELATIONSHIPS.md", "THREADS.md", "JOURNAL.md"];
pub const HERO: &str = "@protagonist";
pub const NPC_KEYS: [&str; 8] = ["npc", "wants", "does", "says", "feels", "toward_hero", "hides", "pronouns"];

pub fn c() -> &'static Value {
    static C: OnceLock<Value> = OnceLock::new();
    C.get_or_init(|| crate::ai::prompts::resolve_tree(serde_json::from_str(DATA).expect("crew.json parses")))
}

pub fn text(k: &str) -> String {
    c()[k].as_str().unwrap_or("").to_string()
}

fn n(k: &str) -> usize {
    c()[k].as_u64().unwrap_or(0) as usize
}

pub fn idle_n(k: &str) -> i64 {
    c()["idle"][k].as_i64().unwrap_or(0)
}

pub fn cast_schema() -> Value {
    json!({"type": "object", "additionalProperties": false, "required": ["npcs"],
           "properties": {"npcs": {"type": "array", "items": c()["npc_schema"]}}})
}

/// standard | short | long (blank / anything else = standard). Twin: python crew.scene_length.
pub fn scene_length(v: &str) -> String {
    let v = v.trim().to_lowercase();
    if c()["scene_length"].get(&v).is_some() { v } else { "standard".into() }
}

/// The Scene Writer's length line for the player's setting ("" = the rules decide). Twin: python crew.length_note.
pub fn length_note(v: &str) -> String {
    c()["scene_length"][scene_length(v)].as_str().unwrap_or("").to_string()
}

/// small | medium | full (anything else = the default)
pub fn size(crew: &str) -> String {
    let v = crew.trim().to_lowercase();
    if c()["sizes"].get(&v).is_some() { v } else { text("default_size") }
}

fn read(root: &Path, rel: &str) -> String {
    let p = root.join(rel);
    if !crate::core::store::is_file(&p) {
        return String::new();
    }
    String::from_utf8_lossy(&crate::core::store::read(&p).unwrap_or_default()).replace("\r\n", "\n").replace('\r', "\n")
}

pub fn cap(t: &str, n: usize) -> String {
    let t = t.trim();
    if t.chars().count() <= n { t.to_string() } else { format!("{} …", t.chars().take(n).collect::<String>().trim_end()) }
}

// ---------------------------------------------------------------- the cast

fn card_id(ln: &str) -> Option<String> {
    // ##\s+(npc:[a-z0-9][a-z0-9-]*) on the stripped, lowered line
    let l = ln.trim().to_lowercase();
    let r = l.strip_prefix("##")?;
    let r2 = r.trim_start();
    if r2.len() == r.len() {
        return None;
    }
    let s = r2.strip_prefix("npc:")?;
    let id: String = s.chars().take_while(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || *c == '-').collect();
    (id.chars().next().is_some_and(|c| c != '-')).then(|| format!("npc:{id}"))
}

/// npc id -> card text: `## npc:<id>` sections of NPCS.md, then NPCS/<file>.md cards (one per file); first wins.
pub fn cards(root: &Path) -> Vec<(String, String)> {
    cards_with(&|rel: &str| read(root, rel), &npc_files(root))
}

/// The file names in NPCS/ (store order).
fn npc_files(root: &Path) -> Vec<String> {
    crate::core::store::list(&root.join("NPCS")).into_iter().filter(|(_, d)| !d).map(|(n, _)| n).collect()
}

/// 'npc-bo.md' -> 'bo' (None: not a .md file).
fn file_slug(name: &str) -> Option<String> {
    if !name.to_lowercase().ends_with(".md") {
        return None;
    }
    let stem = name.rfind('.').map_or(name, |i| &name[..i]).to_lowercase();
    let slug = stem.strip_prefix("npc-").unwrap_or(&stem);
    Some(slug.strip_prefix("npc_").unwrap_or(slug).to_string())
}

/// `cards` over a reader (records: this turn's pending writes) and the NPCS/ file names.
pub fn cards_with(read: &dyn Fn(&str) -> String, names: &[String]) -> Vec<(String, String)> {
    let mut out: Vec<(String, String)> = Vec::new();
    let add = |out: &mut Vec<(String, String)>, k: String, v: String| {
        if !out.iter().any(|(x, _)| *x == k) {
            out.push((k, v));
        }
    };
    let (mut cur, mut buf): (Option<String>, Vec<&str>) = (None, vec![]);
    let text = read("NPCS.md");
    for ln in text.split('\n') {
        if ln.starts_with("## ") {
            if let Some(c) = cur.take() {
                add(&mut out, c, buf.join("\n"));
            }
            cur = card_id(ln);
            buf = vec![ln];
        } else if cur.is_some() {
            buf.push(ln);
        }
    }
    if let Some(c) = cur {
        add(&mut out, c, buf.join("\n"));
    }
    for name in names {
        if let Some(slug) = file_slug(name) {
            add(&mut out, format!("npc:{slug}"), read(&format!("NPCS/{name}")));
        }
    }
    out
}

// ---------------------------------------------------------------- distinct NPCs (docs/features/distinct-npcs.md)

/// The 16 types in canonical order with each one's voice cue (crew.json `types`).
pub fn types() -> Vec<(String, String)> {
    c()["types"].as_array().into_iter().flatten()
        .map(|p| (p[0].as_str().unwrap_or("").to_string(), p[1].as_str().unwrap_or("").to_string())).collect()
}

/// (line index, raw value) of the card's first `type` row / `type:` line (bullets, bold, any case). Twin: py _type_line.
fn type_line(card: &str) -> Option<(usize, String)> {
    for (i, ln) in card.split('\n').enumerate() {
        let k = crate::core::tools::row_key(ln).unwrap_or_default();
        if k.trim_matches(|c: char| c == ' ' || c == '-' || c == '*').to_lowercase() == "type" {
            let cs = cells(ln);
            let v = if ln.trim_start().starts_with('|') && cs.len() > 1 { cs[1].clone() }
                else { ln.split_once(':').map_or(String::new(), |x| x.1.to_string()) };
            return Some((i, v.replace('*', "").trim().to_string()));
        }
    }
    None
}

/// The first whole-word [EI][SN][TF][JP] in `s` (py MBTI regex, \b, on the upper-cased value).
pub fn mbti(s: &str) -> String {
    let ch: Vec<char> = s.to_uppercase().chars().collect();
    let word = |c: char| c.is_alphanumeric() || c == '_';
    let sets = ["EI", "SN", "TF", "JP"];
    for i in 0..ch.len().saturating_sub(3) {
        if (0..4).all(|k| sets[k].contains(ch[i + k])) && (i == 0 || !word(ch[i - 1])) && ch.get(i + 4).map_or(true, |&c| !word(c)) {
            return ch[i..i + 4].iter().collect();
        }
    }
    String::new()
}

/// The card's personality type (one of the 16, upper case) or "".
pub fn type_of(card: &str) -> String {
    type_line(card).map_or(String::new(), |(_, v)| mbti(&v))
}

/// 'ISTJ (plain, exact, ...)' for the card's type, "" when it has none.
pub fn type_cue(card: &str) -> String {
    let t = type_of(card);
    types().into_iter().find(|(x, _)| *x == t).map_or(String::new(), |(x, cue)| format!("{x} ({cue})"))
}

/// Cast diversity: [(npc id, card)] in card order -> [[id, new type, reason]] for each card that needs one (pass 1
/// keeps a card's own type while it is among the least used; pass 2 gives the rest the least-used type first in
/// their seeded order, FNV-1a32 of "<id>:<type>"). Twin: python crew.assign_types.
pub fn assign_types(entries: &[(String, String)]) -> Vec<[String; 3]> {
    let ts: Vec<String> = types().into_iter().map(|x| x.0).collect();
    let (mut count, mut need, mut out) = (vec![0usize; ts.len()], Vec::new(), Vec::new());
    for (nid, card) in entries {
        let t = type_of(card);
        let low = count.iter().copied().min().unwrap_or(0);
        match ts.iter().position(|x| *x == t) {
            Some(i) if count[i] == low => count[i] += 1,
            _ => need.push((nid.clone(), if !t.is_empty() { format!("{t} taken") } else {
                match type_line(card) { Some((_, v)) if !v.is_empty() => format!("was {v}"), _ => "missing".into() }
            })),
        }
    }
    for (nid, why) in need {
        let low = count.iter().copied().min().unwrap_or(0);
        let Some(i) = (0..ts.len()).filter(|&i| count[i] == low)
            .min_by_key(|&i| (crate::ui::hud::fnv1a32(&format!("{nid}:{}", ts[i])), ts[i].clone())) else { break };
        count[i] += 1;
        out.push([nid, ts[i].clone(), why]);
    }
    out
}

/// The card with its type row set to `value` (in place; else after its last non-blank line). Twin: py set_type.
pub fn set_type(card: &str, value: &str) -> String {
    let mut lines: Vec<String> = card.split('\n').map(String::from).collect();
    let row = |l: &str| if l.trim_start().starts_with('|') { format!("| type | {value} |") } else { format!("type: {value}") };
    if let Some((i, _)) = type_line(card) {
        lines[i] = row(&lines[i]);
        return lines.join("\n");
    }
    let last = lines.iter().rposition(|l| !l.trim().is_empty()).unwrap_or(0);
    let add = row(&lines[last]);
    lines.insert(last + 1, add);
    lines.join("\n")
}

/// records' last step: every NPC card with no valid type or a taken one gets a free one with a provenance note.
/// -> [(file, new text, delta)]. Twin: python crew.type_fixes.
pub fn type_fixes_with(read: &dyn Fn(&str) -> String, names: &[String], turn: &str) -> Vec<(String, String, String)> {
    let cs = cards_with(read, names);
    let mut files: BTreeMap<String, String> = BTreeMap::new();
    let mut out: Vec<(String, String)> = Vec::new();
    for [nid, t, why] in assign_types(&cs) {
        let card = get(&cs, &nid).unwrap_or("").to_string();
        let new = set_type(&card, &format!("{t} (code {turn}; {why})"));
        let mut rel = "NPCS.md".to_string();
        let mut text = files.get(&rel).cloned().unwrap_or_else(|| read(&rel));
        if !(card.starts_with("## ") && text.contains(&card)) {
            let slug = nid.split_once(':').map_or("", |x| x.1);
            let Some(f) = names.iter().find(|f| file_slug(f).as_deref() == Some(slug)) else { continue };
            rel = format!("NPCS/{f}");
            text = files.get(&rel).cloned().unwrap_or_else(|| read(&rel));
            if !text.contains(&card) {
                continue;
            }
        }
        files.insert(rel.clone(), text.replacen(&card, &new, 1));
        out.push((rel.clone(), format!("{} {nid}.type | {t}", &rel[..rel.len() - 3])));
    }
    out.into_iter().map(|(rel, what)| (rel.clone(), files[&rel].clone(), what)).collect()
}

/// `type_fixes_with` on the files as they are on disk (vectors).
#[allow(dead_code)]
pub fn type_fixes(root: &Path, turn: &str) -> Vec<(String, String, String)> {
    type_fixes_with(&|rel: &str| read(root, rel), &npc_files(root), turn)
}

fn get<'a>(m: &'a [(String, String)], k: &str) -> Option<&'a str> {
    m.iter().find(|(x, _)| x == k).map(|(_, v)| v.as_str())
}

fn capitalize(w: &str) -> String {
    let mut cs = w.chars();
    cs.next().map_or(String::new(), |f| f.to_uppercase().collect::<String>() + &cs.as_str().to_lowercase())
}

/// The card's `| name | X |` row or `name: X` line, else the id humanised.
pub fn name(card: &str, nid: &str) -> String {
    for ln in card.split('\n') {
        let Some(r) = ln.strip_prefix('|') else { continue };
        let r = r.trim_start();
        if r.len() >= 4 && r[..4].eq_ignore_ascii_case("name") {
            if let Some(r) = r[4..].trim_start().strip_prefix('|') {
                let r = r.trim_start();
                if let Some(i) = r.find('|').filter(|i| *i > 0) {
                    return r[..i].trim().to_string();
                }
            }
        }
    }
    for ln in card.split('\n') {
        if ln.len() >= 5 && ln.is_char_boundary(5) && ln[..5].eq_ignore_ascii_case("name:") {
            let v = ln[5..].trim_start();
            if !v.is_empty() {
                return v.trim().to_string();
            }
        }
    }
    nid.split_once(':').map_or(nid, |(_, r)| r).split('-').map(capitalize).collect::<Vec<_>>().join(" ")
}

/// non-[a-z0-9] runs -> one space (python re.sub(r"[^a-z0-9]+", " ", s))
fn spaced(s: &str) -> String {
    let mut out = String::new();
    let mut gap = false;
    for ch in s.chars() {
        if ch.is_ascii_lowercase() || ch.is_ascii_digit() {
            out.push(ch);
            gap = false;
        } else if !gap {
            out.push(' ');
            gap = true;
        }
    }
    out
}

fn slug(s: &str) -> String {
    spaced(&s.to_lowercase()).trim().replace(' ', "-")
}

/// 'Jian Lian with sword' -> 'Jian Lian'; '' for groups ('training staff') and ids.
pub fn proper_name(seg: &str) -> String {
    let s = seg.trim();
    let mut cut = s.len();
    for (i, ch) in s.char_indices() {
        if "(;[,.".contains(ch) {
            cut = i;
            break;
        }
        if ch.is_whitespace() && (i == 0 || !s[..i].chars().last().is_some_and(char::is_whitespace)) {
            let rest = s[i..].trim_start();
            let hit = ["with", "and", "at", "in", "on", "near", "by"].iter().any(|w| {
                rest.strip_prefix(w).is_some_and(|r| r.chars().next().is_some_and(char::is_whitespace))
            });
            if hit {
                cut = i;
                break;
            }
        }
    }
    let s = s[..cut].trim();
    let ws: Vec<&str> = s.split_whitespace().collect();
    let ok = (1..=4).contains(&ws.len()) && ws.iter().all(|w| w.chars().next().is_some_and(char::is_uppercase)) && !s.contains(':') && !s.contains('@');
    if ok { s.to_string() } else { String::new() }
}

fn present_cast(root: &Path, present_raw: &[String]) -> Vec<(String, String)> {
    let known = cards(root);
    let names = if known.is_empty() { vec![] } else { crate::memory::graph::load_aliases(root).names };
    let look = |e: &str| crate::memory::ftsindex::look_for(root, e).ok().flatten().is_some();
    let npc_id = |seg: &str| -> String {
        if seg.contains(':') && look(seg) { return seg.to_string(); }
        let n = format!("npc:{seg}");
        if !seg.contains(' ') && look(&n) { return n; }
        let low = seg.to_lowercase();
        let ws: Vec<&str> = low.split_whitespace().collect();
        for n in (1..=ws.len()).rev() {
            let key = ws[..n].join(" ");
            if let Some((_, id)) = names.iter().find(|(a, id)| *a == key && id.starts_with("npc:")) { return id.clone(); }
        }
        format!("npc:{}", crate::art::wordread::toks(seg).join("-"))
    };
    let mut raw: Vec<String> = present_raw.to_vec();
    let all = present_raw.join(" ").to_lowercase();
    let mut i = 0;
    while let Some(k) = all[i..].find("npc:") {
        let s = i + k;
        let id: String = all[s + 4..].chars().take_while(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || *c == '-').collect();
        if id.chars().next().is_some_and(|c| c != '-') {
            raw.push(format!("npc:{id}"));
        }
        i = s + 4;
    }
    let (mut out, mut seen): (Vec<(String, String)>, Vec<String>) = (vec![], vec![]);
    for seg in &raw {
        let s = seg.trim().to_lowercase();
        let nid = if get(&known, &s).is_some() { s } else if !known.is_empty() { npc_id(seg.trim()) } else { String::new() };
        if let Some(card) = get(&known, &nid) {
            if !seen.contains(&nid) {
                seen.push(nid.clone());
                out.push((nid.clone(), name(card, &nid)));
            }
        } else {
            // a named character present without a card: still a cast member (npc_inputs builds a stand-in card)
            let nm = proper_name(seg);
            let sid = if nm.is_empty() { String::new() } else { format!("npc:{}", slug(&nm)) };
            if !sid.is_empty() && !seen.contains(&sid) && get(&known, &sid).is_none() {
                seen.push(sid.clone());
                out.push((sid, nm));
            }
        }
        if out.len() >= n("npc_max") {
            break;
        }
    }
    out
}

/// (npc id, display name) for each NPC present (carded, or a named character without a card), then each carded NPC
/// named in `mentioned` (the move + the last scene), max npc_max. Twin: python crew.cast.
pub fn cast(root: &Path, present_raw: &[String], mentioned: &str, position: &str, mv: &str) -> Vec<(String, String)> {
    let away = away_ids(root, position, mv); // full-4: an NPC placed in another settlement stays off the cast
    // companions with the hero (party::present) come first: each always gets its own agent
    let mut out: Vec<(String, String)> = crate::social::party::present(root).into_iter().take(n("npc_max")).collect();
    // then a ghost hero here (ghost-hero.md: its own agent, inputs from ghost::agent_input)
    let gh: Vec<(String, String)> = if crate::social::ghost::ghosts(root).is_empty() { vec![] } else {
        crate::social::ghost::present(root).into_iter().map(|[g, nm]| (g, nm)).filter(|x| out.iter().all(|(k, _)| *k != x.0)).collect()
    };
    out.extend(gh.into_iter().take(n("npc_max").saturating_sub(out.len())));
    let rest: Vec<(String, String)> = present_cast(root, present_raw).into_iter().filter(|x| out.iter().all(|(k, _)| *k != x.0) && !away.contains(&x.0)).collect();
    out.extend(rest.into_iter().take(n("npc_max").saturating_sub(out.len())));
    let low = format!(" {} ", spaced(&mentioned.to_lowercase()));
    for (nid, card) in cards(root) {
        if out.len() >= n("npc_max") {
            break;
        }
        let nm = name(&card, &nid);
        let keys = [nid.split_once(':').map_or("", |(_, r)| r).replace('-', " "), nm.to_lowercase()];
        let hit = keys.iter().filter(|k| !k.is_empty()).any(|k| low.contains(&format!(" {} ", spaced(k).trim())));
        if !out.iter().any(|(x, _)| *x == nid) && hit && !away.contains(&nid) {
            out.push((nid, nm));
        }
    }
    out
}

/// full-4: the settlement an NPC card's identity names ("Village Head of Reedmoor" -> village:reedmoor), from
/// (place id, place name, its settlement) rows: a place's full name, else a settlement's first name word. Twin:
/// python crew.home_of.
pub fn home_of(identity: &str, places: &[(String, String, String)]) -> String {
    let low = format!(" {} ", spaced(&identity.to_lowercase()));
    for (_, nm, sett) in places {
        let k = spaced(&nm.to_lowercase()).trim().to_string();
        if !sett.is_empty() && !k.is_empty() && low.contains(&format!(" {k} ")) {
            return sett.clone();
        }
    }
    for (pid, nm, sett) in places {
        let lw = nm.to_lowercase();
        let w: Vec<&str> = lw.split(|c: char| !c.is_ascii_alphanumeric()).filter(|x| !x.is_empty() && *x != "the" && *x != "of").collect();
        if pid == sett && w.first().is_some_and(|f| f.len() > 3 && low.contains(&format!(" {f} "))) {
            return sett.clone();
        }
    }
    String::new()
}

/// full-4: NPC ids whose card places them in another settlement than the hero's, not named in the player's move.
fn away_ids(root: &Path, position: &str, mv: &str) -> Vec<String> {
    use crate::world::world as w;
    let Some(save) = crate::core::store::save_of(root) else { return vec![] };
    let here = w::settlement(&save, &w::find(&save, &w::here(position)));
    if here.is_empty() {
        return vec![];
    }
    let rows: Vec<(String, String, String)> = {
        let c = save.con();
        let mut st = match c.prepare("SELECT id, name, level FROM place ORDER BY ord, id") { Ok(s) => s, Err(_) => return vec![] };
        let it = st.query_map([], |r| Ok((r.get::<_, String>(0)?, r.get::<_, String>(1)?, r.get::<_, String>(2)?)));
        it.map(|i| i.flatten().collect()).unwrap_or_default()
    };
    let places: Vec<(String, String, String)> = rows.into_iter()
        .map(|(pid, nm, lvl)| { let s = if lvl == "settlement" { pid.clone() } else { w::settlement(&save, &pid) }; (pid, nm, s) }).collect();
    let low = format!(" {} ", spaced(&mv.to_lowercase()));
    cards(root).into_iter().filter(|(nid, card)| {
        let ident = card.lines().find_map(|l| l.strip_prefix("identity:")).unwrap_or("");
        let home = home_of(ident, &places);
        let named = spaced(&name(card, nid).to_lowercase()).trim().to_string();
        !home.is_empty() && home != here && !(!named.is_empty() && low.contains(&format!(" {named} ")))
    }).map(|(nid, _)| nid).collect()
}

// ---------------------------------------------------------------- one NPC's slice of the save

fn rows_with(root: &Path, rel: &str, nid: &str, cols: &[&str]) -> Vec<String> {
    let text = read(root, rel);
    let lines: Vec<&str> = text.split('\n').collect();
    let mut out = Vec::new();
    for t in tables(&text) {
        let idx: Vec<usize> = cols.iter().filter_map(|c| t.col(c)).collect();
        if idx.is_empty() {
            continue;
        }
        let hits: Vec<String> = t.rows.iter().filter(|&&i| {
            let cs = cells(lines[i]);
            idx.iter().any(|&k| k < cs.len() && cs[k].to_lowercase() == nid)
        }).map(|&i| lines[i].to_string()).collect();
        if !hits.is_empty() {
            out.push(format!("| {} |", t.head.join(" | ")));
            out.extend(hits[hits.len().saturating_sub(n("rows_cap"))..].iter().cloned());
        }
    }
    out
}

#[derive(Clone, Debug, PartialEq)]
pub struct NpcIn {
    pub id: String,
    pub name: String,
    pub card: String,
    pub knows: String,
    pub rels: String,
    pub agenda: String,
}

impl NpcIn {
    fn vals(&self) -> [(&'static str, &str); 6] {
        [("id", &self.id), ("name", &self.name), ("card", &self.card), ("knows", &self.knows), ("rels", &self.rels), ("agenda", &self.agenda)]
    }
}

pub fn npc_inputs(root: &Path, nid: &str, nm: &str) -> NpcIn {
    let mut card = get(&cards(root), nid).unwrap_or("").to_string();
    if card.is_empty() && !nm.is_empty() {
        // no card: what the story records about them (class-filtered recall: never gm-secret)
        let lines = crate::memory::memory::facts_for(root, nm, nid, crate::memory::memory::MEM_MAX);
        card = if lines.is_empty() { format!("# {nm}\n(no card in the save yet)") } else {
            format!("# {nm}\n(no card in the save; what the story records about {nm}:)\n{}", lines.join("\n"))
        };
    }
    let knows = rows_with(root, "KNOWLEDGE.md", nid, &["owner", "holder", "who"]);
    let rels = rows_with(root, "RELATIONSHIPS.md", nid, &["source", "target", "a", "b", "from", "to"]);
    let mut agenda = String::new();
    if let Some(s) = crate::core::store::save_of(root) {
        let r = s.con().query_row("SELECT goal, plan, mood, updated_turn FROM agenda WHERE npc=?1", [nid], |r| {
            Ok((r.get::<_, Option<String>>(0)?, r.get::<_, Option<String>>(1)?, r.get::<_, Option<String>>(2)?, r.get::<_, Option<i64>>(3)?))
        });
        if let Ok((g, p, m, t)) = r {
            agenda = format!("goal: {}\nplan: {}\nmood: {}\n(as of T{:04})", g.unwrap_or_default(), p.unwrap_or_default(), m.unwrap_or_default(), t.unwrap_or(0));
        }
        // a companion knows it travels with the hero: its own PARTY row only
        let st = crate::core::records::state_map_text(&read(root, "STATE.md"));
        let tag = format!("({nid})");
        let mine: Vec<String> = crate::social::party::facts_lines(root, crate::core::records::turn_no(&st) as i64 + 1)
            .into_iter().filter(|l| l.contains(&tag)).collect();
        agenda = std::iter::once(agenda).chain(mine).filter(|x| !x.is_empty()).collect::<Vec<_>>().join("\n");
    }
    let mut c = cap(&card, n("card_cap"));
    let t = type_of(&card);
    if !t.is_empty() {
        // distinct-npcs.md: the type + its voice cue lead the card
        let cue = types().into_iter().find(|(x, _)| *x == t).map(|x| x.1).unwrap_or_default();
        c = format!("{}\n{c}", fill(&text("type_line"), &[("type", &t), ("cue", &cue)]));
    }
    NpcIn {
        id: nid.to_string(),
        name: name(&card, nid),
        card: if c.is_empty() { "(no card)".into() } else { c },
        knows: if knows.is_empty() { "(nothing recorded)".into() } else { knows.join("\n") },
        rels: if rels.is_empty() { "(none recorded)".into() } else { rels.join("\n") },
        agenda: if agenda.is_empty() { "(none yet)".into() } else { agenda },
    }
}

/// One NPC's intention (the npc_schema keys).
pub type Intent = BTreeMap<String, String>;

fn ig<'a>(i: &'a Intent, k: &str) -> &'a str {
    i.get(k).map_or("", String::as_str)
}

pub const PRONOUNS: [&str; 3] = ["she/her", "he/him", "they/them"];

/// A `pronouns:` / `gender:` line or `| pronouns |` row (py HAS_GENDER: ^[\s|*-]*(?:pronouns|gender)\b[\s*]*[:|], M, I).
pub fn has_gender(card: &str) -> bool {
    card.split('\n').any(|ln| {
        let l = ln.trim_start_matches(|c: char| c.is_whitespace() || "|*-".contains(c)).to_lowercase();
        ["pronouns", "gender"].iter().any(|w| {
            l.strip_prefix(w).is_some_and(|r| {
                if r.chars().next().is_some_and(|c| c.is_alphanumeric() || c == '_') {
                    return false;
                }
                r.trim_start_matches(|c: char| c.is_whitespace() || c == '*').starts_with([':', '|'])
            })
        })
    })
}

/// Backfill: an NPC whose card has no pronouns:/gender: line gets the one its own agent gave, in this turn's
/// transaction. Never overwrites a line; skips stand-in cards and cards this turn's changes already rewrite.
/// The hero is never touched (the player decides). Twin: crew.py pronoun_changes.
pub fn pronoun_changes(root: &Path, intents: &[Intent], changes: &[J]) -> Vec<J> {
    let (cs, mut touched, mut out) = (cards(root), std::collections::HashSet::new(), Vec::new());
    for c in changes {
        if matches!(c, J::Obj(_)) && matches!(c.get("op").map(py_str).as_deref(), Some("section" | "append")) {
            touched.insert(c.get("file").map(py_str).unwrap_or_default().replace('\\', "/").trim_matches('/').to_lowercase());
            if let Some(id) = card_id(&c.get("heading").map(py_str).unwrap_or_default()) {
                touched.insert(id);
            }
        }
    }
    let why = || ("why".to_string(), J::s("pronouns from the NPC's own agent"));
    for it in intents {
        let (nid, pro) = (ig(it, "npc"), ig(it, "pronouns").trim().to_lowercase());
        let Some(card) = get(&cs, nid) else { continue };
        if !PRONOUNS.contains(&pro.as_str()) || card.is_empty() || has_gender(card) || touched.contains(nid) {
            continue;
        }
        let lines: Vec<&str> = card.split('\n').collect();
        let last = lines.iter().rposition(|l| !l.trim().is_empty()).unwrap_or(0);
        let add = if lines[last].trim_start().starts_with('|') { format!("| pronouns | {pro} |") } else { format!("pronouns: {pro}") };
        if lines[0].starts_with("## ") && read(root, "NPCS.md").split('\n').any(|l| l == lines[0]) {
            let mut body: Vec<&str> = lines[1..last + 1].to_vec();
            body.push(&add);
            body.extend(&lines[last + 1..]);
            out.push(J::Obj(vec![("op".into(), J::s("section")), ("file".into(), J::s("NPCS.md")),
                                 ("heading".into(), J::s(lines[0].trim())), ("text".into(), J::s(&(body.join("\n") + "\n"))), why()]));
            continue;
        }
        let slug = nid.split_once(':').map_or("", |x| x.1);
        let f = crate::core::store::list(&root.join("NPCS")).into_iter().find(|(name, dir)| {
            let low = name.to_lowercase();
            let stem = name.rfind('.').map_or(name.as_str(), |i| &name[..i]).to_lowercase();
            let s = stem.strip_prefix("npc-").unwrap_or(&stem);
            !dir && low.ends_with(".md") && s.strip_prefix("npc_").unwrap_or(s) == slug
        });
        if let Some((f, _)) = f {
            if !touched.contains(&format!("npcs/{f}").to_lowercase()) {
                out.push(J::Obj(vec![("op".into(), J::s("append")), ("file".into(), J::s(&format!("NPCS/{f}"))),
                                     ("text".into(), J::s(&add)), why()]));
            }
        }
    }
    out
}

/// The cast's goals/plans/moods carry to the next turn (crew table in game.db, not an .md file).
pub fn save_agendas(root: &Path, intents: &[Intent], turn: u64) {
    let Some(s) = crate::core::store::save_of(root) else { return };
    let _ = s.tx(|c| {
        for it in intents {
            c.execute("INSERT INTO agenda(npc, goal, plan, mood, updated_turn) VALUES (?1,?2,?3,?4,?5) ON CONFLICT(npc) DO UPDATE \
                       SET goal=excluded.goal, plan=excluded.plan, mood=excluded.mood, updated_turn=excluded.updated_turn",
                      rusqlite::params![ig(it, "npc"), ig(it, "wants"), ig(it, "does"), ig(it, "feels"), turn as i64]).map_err(|e| e.to_string())?;
        }
        Ok(())
    });
}

// ---------------------------------------------------------------- prompts


/// The last scene block, its tail capped by crew.json `key` (token-cuts.md cut 10: last_scene_cap = NPC / cast agents,
/// idle_last_scene_cap = the idle wave). Twin: python _last(scene, key).
pub fn last_cap(scene: &str, key: &str) -> String {
    let s = scene.trim();
    let k = if key.is_empty() { usize::MAX } else { n(key) }; // "" = the whole scene (an NPC agent on a dramatic beat)
    let s: String = s.chars().skip(s.chars().count().saturating_sub(k)).collect();
    if s.is_empty() { String::new() } else { fill(pipeline::data()["last_scene"].as_str().unwrap_or(""), &[("scene", &s)]) }
}

fn msgs(role: &str, v: &[(&str, &str)]) -> Vec<Value> {
    let t = &c()["templates"][role];
    vec![json!({"role": "system", "content": fill(t["system"].as_str().unwrap_or(""), v)}),
         json!({"role": "user", "content": fill(t["user"].as_str().unwrap_or(""), v)})]
}

/// token-cuts.md cut 3: the CODE FACTS an NPC agent gets: the head + time lines (the first two), then only the lines
/// naming one of `who` [(id, name)] as a whole word. The Director and the Scene Writer still get every line. Twin: python npc_facts.
pub fn npc_facts(facts: &str, who: &[(String, String)]) -> String {
    if facts.is_empty() {
        return String::new();
    }
    let keys: Vec<String> = who.iter().flat_map(|(i, n)| [i.to_lowercase(), n.to_lowercase()]).filter(|k| !k.is_empty()).collect();
    let word = |b: u8| b.is_ascii_lowercase() || b.is_ascii_digit();
    let hit = |ln: &str| {
        let l = ln.to_lowercase();
        let b = l.as_bytes();
        keys.iter().any(|k| l.match_indices(k.as_str()).any(|(i, m)| (i == 0 || !word(b[i - 1])) && b.get(i + m.len()).map_or(true, |&c| !word(c))))
    };
    let lines: Vec<&str> = facts.split('\n').collect();
    lines.iter().take(2).copied().chain(lines.iter().skip(2).copied().filter(|l| hit(l))).collect::<Vec<_>>().join("\n")
}

/// token-cuts.md cut 1: the system is the role's rules + instructions only (the same bytes for every NPC agent): who
/// the agent is, its CODE FACTS lines and its slice go in the user message.
pub fn npc_messages(rules: &str, player: &str, last_scene: &str, inp: &NpcIn, facts: &str, whole: bool) -> Vec<Value> {
    let (schema, last) = (c()["npc_schema"].to_string(), last_cap(last_scene, if whole { "" } else { "last_scene_cap" }));
    let mut v: Vec<(&str, &str)> = vec![("rules", rules), ("schema", &schema), ("player", player), ("last_scene", &last), ("facts", facts)];
    v.extend(inp.vals());
    msgs("npc", &v)
}

pub fn cast_messages(rules: &str, player: &str, last_scene: &str, inps: &[NpcIn], facts: &str, whole: bool) -> Vec<Value> {
    let blocks = inps.iter().map(|i| format!("=== NPC {} ({}) ===\nCARD:\n{}\nKNOWS:\n{}\nRELATIONSHIPS:\n{}\nAGENDA:\n{}",
        i.name, i.id, i.card, i.knows, i.rels, i.agenda)).collect::<Vec<_>>().join("\n\n");
    let (schema, last) = (c()["npc_schema"].to_string(), last_cap(last_scene, if whole { "" } else { "last_scene_cap" }));
    msgs("cast", &[("rules", rules), ("schema", &schema), ("player", player), ("last_scene", &last), ("cast", &blocks), ("facts", facts)])
}

/// Each table file's header row(s) + its last row (or JOURNAL's last line), and an NPCS card heading example.
pub fn tables_text(root: &Path) -> String {
    let mut out: Vec<String> = Vec::new();
    for rel in TABLE_FILES {
        let text = read(root, rel);
        if text.is_empty() {
            continue;
        }
        let lines: Vec<&str> = text.split('\n').collect();
        let ts = tables(&text);
        if rel == "THREADS.md" && !ts.is_empty() { // the open rows, so the bookkeeping updates a thread this turn moves
            out.push(format!("THREADS.md open threads (a thread this turn moves: write its row again with the new status / last_touched):\n{}", threads_text(root)));
            continue;
        }
        if ts.is_empty() {
            let last = lines.iter().rev().find(|l| !l.trim().is_empty()).copied().unwrap_or("");
            out.push(format!("{rel} (append a line in the same shape as its last line): {}", last.trim().chars().take(300).collect::<String>()));
        }
        for t in ts.iter().take(3) {
            let sec = if t.section.is_empty() { String::new() } else { format!(" {}", t.section) };
            let lr = t.rows.last().map_or(String::new(), |&r| format!("\n  last row: {}", lines[r].trim().chars().take(300).collect::<String>()));
            out.push(format!("{rel}{sec}: {}{lr}", lines[t.start].trim()));
        }
    }
    if let Some(h) = read(root, "NPCS.md").split('\n').filter(|l| l.starts_with("## npc:")).last() {
        out.push(format!("NPCS.md card heading example: {}", h.trim()));
    }
    if out.is_empty() { "(no tables yet)".into() } else { out.join("\n") }
}

pub fn intents_text(intents: &[Intent]) -> String {
    if intents.is_empty() {
        return text("no_intents");
    }
    intents.iter().map(|i| {
        let mut s = format!("- {}: wants {}; does {}", ig(i, "npc"), ig(i, "wants"), ig(i, "does"));
        if !ig(i, "says").is_empty() { s += &format!("; says \"{}\"", ig(i, "says")); }
        // never the NPC's `hides` (paid run 12-16 narrated one): the scene cannot tell what it never reads
        s += &format!("; feels {}; toward the hero: {}", ig(i, "feels"), ig(i, "toward_hero"));
        s
    }).collect::<Vec<_>>().join("\n")
}

/// length: the player's scene-length note ("" = none), after the system prompt.
#[allow(clippy::too_many_arguments)]
/// focus: test 1b's "answer this from these facts" block for a recall question (focus_text), "" otherwise.
#[allow(clippy::too_many_arguments)]
pub fn scene_messages(rules: &str, player: &str, plan: &Value, intents: &[Intent], outcomes: &[Value], memory: &str, tables_text: &str,
                      length: &str, focus: &str) -> Vec<Value> {
    let d = pipeline::data();
    let (plan, it, outs) = (plan.to_string(), intents_text(intents), pipeline::outcomes_text(outcomes));
    let ops = text("ops");
    let mut m = msgs("scene", &[("rules", rules), ("formatting", d["formatting"].as_str().unwrap_or("")), ("ops", &ops), ("tables", tables_text),
                                ("player", player), ("plan", &plan), ("intents", &it), ("outcomes", &outs), ("memory", memory), ("focus", focus)]);
    if !length.is_empty() {
        m[0]["content"] = json!(format!("{}\n\n{length}", m[0]["content"].as_str().unwrap_or("")));
    }
    m
}

/// Any template from crew.json (world / heart / prep) with these values.
pub fn role_messages(role: &str, v: &[(&str, &str)]) -> Vec<Value> {
    msgs(role, v)
}

// ---------------------------------------------------------------- scene checks (test 1b: app-side, any model size)

fn toks(s: &str) -> Vec<String> {
    s.chars().map(|c| if c.is_alphanumeric() { c.to_lowercase().collect::<String>() } else { " ".into() }).collect::<String>()
        .split_whitespace().map(str::to_string).collect()
}

fn pre(w: &str, n: usize) -> String {
    w.chars().take(n).collect()
}

/// A line the prose checks ignore: a roll line, a heading / rule, a block marker, a referee note.
fn skip_line(ln: &str) -> bool {
    ["[", "#", "---", "@@"].iter().any(|p| ln.starts_with(p))
        || ln.trim_start_matches(['*', '_', ' ']).to_lowercase().starts_with("referee")
}

/// Sentence ends in text: each run of . ! ? … counts once.
fn sentences(t: &str) -> usize {
    let (mut n, mut prev) = (0, false);
    for ch in t.chars() {
        let end = ".!?…".contains(ch);
        if end && !prev { n += 1; }
        prev = end;
    }
    n
}

/// Story lines under scene_check.short_words words (roll lines, headings and referee notes skipped). Twin: python short_lines.
pub fn short_lines(prose: &str) -> usize {
    let k = c()["scene_check"]["short_words"].as_u64().unwrap_or(0) as usize;
    prose.split('\n').map(str::trim).filter(|l| !l.is_empty() && !skip_line(l) && l.split_whitespace().count() < k).count()
}

/// text with every quoted span (straight or curly quotes, never across a line) blanked out.
fn unquoted(t: &str) -> Vec<char> {
    let (mut out, mut q) = (Vec::new(), false);
    for ch in t.chars() {
        if "\"“”".contains(ch) {
            q = if ch == '"' { !q } else { ch == '“' };
            out.push(' ');
            continue;
        }
        if ch == '\n' { q = false; }
        out.push(if q { ' ' } else { ch });
    }
    out
}

/// The hero's name opening a sentence outside dialogue, then a lowercase word or 's ("Lin Yue doesn't answer.").
fn hero_subject(prose: &str, hero: &str) -> bool {
    let (t, h): (Vec<char>, Vec<char>) = (unquoted(prose), hero.chars().collect());
    if h.is_empty() || h.len() > t.len() { return false; }
    for i in 0..=t.len() - h.len() {
        if t[i..i + h.len()] != h[..] { continue; }
        let (mut j, k) = (i, i + h.len());
        while j > 0 && " \t*_—–-".contains(t[j - 1]) { j -= 1; }
        let at = |x: usize| t.get(k + x).copied();
        let poss = matches!(at(0), Some('\'') | Some('’')) && at(1) == Some('s');
        let verb = at(0) == Some(' ') && at(1).is_some_and(char::is_lowercase);
        if (j == 0 || ".!?…\n".contains(t[j - 1])) && (poss || verb) { return true; }
    }
    false
}

/// A bulleted ("- ", "* ", "• ", "+ ") or numbered ("1.", "2)", "**3.**") list line. Twin: python crew._list_item.
fn list_item(ln: &str) -> bool {
    let s = ln.trim();
    if ["- ", "* ", "• ", "+ "].iter().any(|p| s.starts_with(p)) { return true; }
    let s = s.trim_start_matches(['*', '_']);
    let k = s.chars().take_while(|c| c.is_ascii_digit()).count();
    k > 0 && k <= 2 && matches!(s[k..].chars().next(), Some('.') | Some(')'))
}

/// test 1c: the scene ends on a menu: 2+ list lines at the end of the story (roll / referee lines skipped), at most
/// one short line (menu_tail_words) after them. Twin: python crew.menu_tail.
/// paid run 12-16 (T2 /buy copied a T1 paragraph word for word): a paragraph whose 8-word windows are at least half
/// copies of the last scene's (leakguard::shingles) goes. Short paragraphs (under 8 words) always stay. A scene that is
/// mostly a copy is kept whole (dropping would leave the player almost nothing). Twin: python crew.drop_copied.
pub fn drop_copied(scene: &str, last: &str) -> String {
    use crate::memory::leakguard::shingles;
    if last.trim().is_empty() {
        return scene.to_string();
    }
    let seen = shingles(std::iter::once(&last.to_string()));
    let tidy = scene.split("\n\n").filter(|p| {
        let own = shingles(std::iter::once(&p.to_string()));
        own.is_empty() || 2 * own.intersection(&seen).count() < own.len()
    }).collect::<Vec<_>>().join("\n\n");
    if 2 * tidy.chars().count() >= scene.chars().count() { tidy } else { scene.to_string() }
}

pub fn menu_tail(prose: &str) -> bool {
    let mut lines: Vec<&str> = prose.split('\n').map(str::trim).filter(|l| !l.is_empty() && !skip_line(l)).collect();
    let tail = c()["scene_check"]["menu_tail_words"].as_u64().unwrap_or(0) as usize;
    if lines.len() >= 2 && !list_item(lines[lines.len() - 1]) && list_item(lines[lines.len() - 2])
        && (lines[lines.len() - 1].split_whitespace().count() <= tail || lines[lines.len() - 1].ends_with('?')) {
        lines.pop(); // full: a closing question paragraph ("What will you do?") still makes it a menu
    }
    lines.iter().rev().take_while(|l| list_item(l)).count() >= 2
}

/// test 1b: what a Scene Writer draft got wrong, in code (small models ignore the rule text): "fragments", "move",
/// "person", "menu" (test 1c: a trailing option list) ([] = fine or nothing written). Twin: python crew.scene_faults.
pub fn scene_faults(prose: &str, mv: &str, hero: &str, names: &[String]) -> Vec<String> {
    let k = &c()["scene_check"];
    let kn = |x: &str| k[x].as_u64().unwrap_or(0) as usize;
    let mut out = Vec::new();
    let lines: Vec<&str> = prose.split('\n').map(str::trim).collect();
    if !lines.iter().any(|l| !l.is_empty() && !skip_line(l)) { return out; }
    let (mut paras, mut cur): (Vec<String>, Vec<&str>) = (Vec::new(), Vec::new());
    for l in lines.iter().copied().chain(std::iter::once("")) {
        if l.is_empty() {
            if !cur.is_empty() { paras.push(cur.join(" ")); }
            cur.clear();
        } else if !skip_line(l) {
            cur.push(l);
        }
    }
    if short_lines(prose) > kn("short_max") || paras.iter().filter(|p| sentences(p) >= 2).count() < kn("paragraphs_min") {
        out.push("fragments".to_string());
    }
    let m = mv.split_whitespace().collect::<Vec<_>>().join(" ");
    if !m.is_empty() && !m.starts_with('/') {
        let pt: std::collections::HashSet<String> = toks(prose).into_iter().collect();
        let ml = format!(" {} ", toks(&m).join(" "));
        // a name's words of 3+ letters must show (a short name like "Bo": its own words)
        let miss = names.iter().map(|n| toks(n)).any(|nt| !nt.is_empty() && ml.contains(&format!(" {} ", nt.join(" "))) && {
            let long: Vec<&String> = nt.iter().filter(|w| w.chars().count() >= 3).collect();
            let ws: Vec<&String> = if long.is_empty() { nt.iter().collect() } else { long };
            !ws.iter().any(|w| pt.contains(*w))
        });
        let mut skip: std::collections::HashSet<String> = k["stop"].as_array().into_iter().flatten().filter_map(|v| v.as_str()).map(str::to_string).collect();
        skip.extend(toks(hero));
        skip.extend(names.iter().flat_map(|n| toks(n)));
        let mut want: Vec<String> = Vec::new();
        for w in toks(&m) {
            if w.chars().count() >= 4 && !skip.contains(&w) && !want.contains(&w) { want.push(w); }
        }
        let hit = want.iter().filter(|w| { let s = pre(w, 5); pt.iter().any(|t| t.starts_with(&s)) }).count();
        if miss || hit < kn("move_words_min").min(want.len()) {
            out.push("move".to_string());
        }
    }
    let h = hero.split_whitespace().collect::<Vec<_>>().join(" ");
    if !h.is_empty() && !["hero", "you"].contains(&h.to_lowercase().as_str()) && hero_subject(prose, &h) {
        out.push("person".to_string());
    }
    if menu_tail(prose) { out.push("menu".to_string()); } // test 1c: a trailing option menu steers the player
    // notes about the instructions / the user shown as the scene (a repair leak). Twin: python scene_faults
    let low = prose.to_lowercase();
    if k["meta"].as_array().into_iter().flatten().filter_map(|v| v.as_str()).any(|p| low.contains(p)) {
        out.push("meta".to_string());
    }
    out
}

/// The ONE repair ask for a bad draft (sent after the draft itself). Twin: python crew.fix_prompt.
pub fn fix_prompt(faults: &[String], mv: &str) -> String {
    let lines: Vec<String> = faults.iter().map(|f| c()["fix_lines"][f.as_str()].as_str().unwrap_or("").to_string()).collect();
    fill(&text("scene_fix"), &[("faults", &lines.join("\n")), ("player", mv)])
}

/// A memory / history question (crew.json recall_ask). Twin: python crew.recall_ask.
pub fn recall_ask(mv: &str) -> bool {
    let ml = format!(" {} ", toks(mv).join(" "));
    c()["recall_ask"].as_array().into_iter().flatten().filter_map(|v| v.as_str()).any(|p| ml.contains(&format!(" {p} ")))
}

/// What the hero can answer from: the hero's own KNOWLEDGE rows (newest first, never status false) then WORLD
/// player-visible facts; never gm-secret; ranked by the move's key words, recall_max of them. Twin: python crew.recall_facts.
pub fn recall_facts(root: &Path, mv: &str) -> Vec<String> {
    let stop: Vec<&str> = c()["scene_check"]["stop"].as_array().into_iter().flatten().filter_map(|v| v.as_str()).collect();
    let mut seen: Vec<String> = Vec::new();
    for w in toks(mv) { if !seen.contains(&w) { seen.push(w); } }
    let want: Vec<String> = seen.iter().filter(|w| w.chars().count() >= 4 && !stop.contains(&w.as_str())).map(|w| pre(w, 5)).collect();
    let mut cands: Vec<String> = Vec::new();
    for (rel, hero_only) in [("KNOWLEDGE.md", true), ("WORLD.md", false)] {
        let text = read(root, rel);
        let lines: Vec<&str> = text.split('\n').collect();
        for t in tables(&text) {
            let fc = ["content", "fact"].iter().find_map(|c| t.col(c));
            let oc = ["owner", "holder", "who"].iter().find_map(|c| t.col(c));
            let (Some(fc), Some(cc)) = (fc, t.col("class")) else { continue };
            if hero_only && oc.is_none() { continue; }
            let sc = t.col("status");
            let mut rows: Vec<Vec<String>> = t.rows.iter().map(|&i| cells(lines[i])).collect();
            if hero_only { rows.reverse(); }
            for cs in rows {
                let cell = |k: Option<usize>| k.and_then(|k| cs.get(k)).map(|s| s.trim().to_string()).unwrap_or_default();
                let cl = cell(Some(cc)).to_lowercase();
                if (cl != "player-visible" && cl != "character-known") || cell(Some(fc)).is_empty()
                    || (hero_only && cell(oc).to_lowercase() != HERO) || cell(sc).to_lowercase() == "false" { continue; }
                let f = cell(Some(fc)).split_whitespace().collect::<Vec<_>>().join(" ");
                if !cands.contains(&f) { cands.push(f); }
            }
        }
    }
    let score = |f: &str| { let ft = toks(f); want.iter().filter(|s| ft.iter().any(|t| t.starts_with(s.as_str()))).count() };
    let mut scored: Vec<(usize, String)> = cands.into_iter().map(|f| (score(&f), f)).collect();
    scored.sort_by(|a, b| b.0.cmp(&a.0)); // stable: ties keep their order (as python sorted)
    scored.into_iter().take(n("recall_max")).map(|x| x.1).collect()
}

/// The Scene Writer's "answer this from these facts" block for a recall question ("" otherwise). Twin: python focus_text.
pub fn focus_text(root: &Path, mv: &str) -> String {
    if !recall_ask(mv) { return String::new(); }
    let facts = recall_facts(root, mv);
    if facts.is_empty() { return String::new(); }
    let list: Vec<String> = facts.iter().map(|f| format!("- {f}")).collect();
    format!("\n{}\n", fill(&text("recall_answer"), &[("facts", &list.join("\n"))]))
}

// ---------------------------------------------------------------- replies

/// Every top-level JSON value that starts with { in the text (a fence or prose around it is ignored).
pub fn objects(t: &str) -> Vec<J> {
    let (mut out, mut i) = (Vec::new(), 0);
    while let Some(k) = t[i..].find('{') {
        i += k;
        match records::raw_decode(t, i) {
            Some((v, j)) => {
                out.push(v);
                i = j;
            }
            None => i += 1,
        }
    }
    out
}

fn intent(v: &J, nid: Option<&str>) -> Option<Intent> {
    if !matches!(v, J::Obj(_)) {
        return None;
    }
    let mut it: Intent = NPC_KEYS.iter().map(|k| {
        let s = v.get(k).filter(|x| x.truthy()).map(py_str).unwrap_or_default();
        (k.to_string(), s.split_whitespace().collect::<Vec<_>>().join(" "))
    }).collect();
    if let Some(n) = nid {
        it.insert("npc".into(), n.to_string());
    }
    let ok = !ig(&it, "npc").is_empty() && !(ig(&it, "does").is_empty() && ig(&it, "wants").is_empty() && ig(&it, "says").is_empty());
    ok.then_some(it)
}

pub fn parse_npc(t: &str, nid: &str) -> Option<Intent> {
    objects(t).iter().find_map(|v| intent(v, Some(nid)))
}

/// full-3: an NPC's words and deeds never carry a GM_SECRET hidden fact play has not revealed
/// (records::secret_leak_text): that line is dropped, the rest of the intention stays. Twin: python crew.scope_secrets.
pub fn scope_secrets(root: &Path, mut it: Intent) -> Intent {
    use crate::core::records::{hidden_facts, secret_hint, secret_leak_text};
    let (gm, facts) = (read(root, "GM_SECRET.md"), hidden_facts(root));
    for k in ["says", "does"] {
        if it.get(k).is_some_and(|v| !v.is_empty() && !(secret_leak_text(&gm, v).is_empty() && secret_hint(&facts, v).is_empty())) {
            it.insert(k.into(), String::new());
        }
    }
    it
}

/// full-3 (engine-fixes-2026-12-15.md): the Director's plan as the Scene Writer / narrator reads it. The Director reads
/// GM_SECRET, the call the player sees never does: a plan text that gives a hidden fact away (records::secret_leak_text)
/// or hints at it (records::secret_hint) is blanked, a list item dropped; the rest stays. Twin: python crew.scope_plan.
pub fn scope_plan(root: &Path, v: &Value) -> Value {
    fn walk(gm: &str, f: &[crate::core::records::Hidden], v: &Value) -> Value {
        match v {
            Value::Object(o) => Value::Object(o.iter().map(|(k, x)| (k.clone(), walk(gm, f, x))).collect()),
            Value::Array(a) => Value::Array(a.iter().map(|x| walk(gm, f, x)).filter(|x| x.as_str() != Some("")).collect()),
            Value::String(s) if !crate::core::records::secret_leak_text(gm, s).is_empty() || !crate::core::records::secret_hint(f, s).is_empty() => Value::String(String::new()),
            x => x.clone(),
        }
    }
    walk(&read(root, "GM_SECRET.md"), &crate::core::records::hidden_facts(root), v)
}

/// Prepared notes as the storyteller reads them (before referee::mask_unmet): a line that gives away or hints at a
/// hidden fact goes, here one of its names + one hidden word is enough; so does every off-screen move of a person a
/// hidden fact is about. Learned in play, the fact has no hidden words left and the lines come back. Twin: python scope_text.
pub fn scope_text(root: &Path, text: &str) -> String {
    use crate::core::records::{flat, hidden_facts, secret_hint_min, secret_leak_text};
    let (gm, f) = (read(root, "GM_SECRET.md"), hidden_facts(root));
    let secret = |l: &str| {
        let l = id_names(l);
        let who = l.strip_prefix("OFF-SCREEN ").map(|r| flat(r.split(':').next().unwrap_or(""))).unwrap_or_default();
        !who.trim().is_empty() && f.iter().any(|x| !x.3.is_empty() && flat(&x.0).starts_with(&who))
            || !secret_leak_text(&gm, &l).is_empty() || !secret_hint_min(&f, &l, 1).is_empty()
    };
    text.split('\n').filter(|l| !secret(l)).collect::<Vec<_>>().join("\n")
}

/// "npc:leo-finch" -> "Leo Finch" in a line.
fn id_names(line: &str) -> String {
    let mut parts = line.split("npc:");
    let mut out = parts.next().unwrap_or("").to_string();
    for p in parts {
        let end = p.find(|c: char| !(c.is_alphanumeric() || c == '-' || c == '_')).unwrap_or(p.len());
        out += &p[..end].split('-').map(|w| w.chars().take(1).flat_map(char::to_uppercase).chain(w.chars().skip(1)).collect::<String>()).collect::<Vec<_>>().join(" ");
        out += &p[end..];
    }
    out
}

/// A FILES text without its GM_SECRET.md part (the pipeline mode's narrator). Twin: python crew.no_secret_file.
pub fn no_secret_file(text: &str) -> String {
    let mut skip = false;
    text.split('\n').filter(|l| {
        if l.starts_with("----- ") { skip = l.contains("GM_SECRET.md"); }
        !skip
    }).collect::<Vec<_>>().join("\n")
}

/// scope_plan over the dice results (a roll's stakes named the culprit, 12-25) and the NPC intentions.
pub fn scope_outs(root: &Path, outs: &[Value]) -> Vec<Value> {
    scope_plan(root, &Value::Array(outs.to_vec())).as_array().cloned().unwrap_or_default()
}
/// One of a person who is not in the scene (STATE `present`) is read as an OFF-SCREEN note (scope_text): the missing
/// clerk's own agent wrote "freezes in the boathouse loft" (12-25). Twin: python crew.scope_intents.
pub fn scope_intents(root: &Path, xs: &[Intent]) -> Vec<Intent> {
    let here = crate::core::validate::state_map(root).iter().find(|(k, _)| *k == "present").map(|(_, v)| v.to_lowercase()).unwrap_or_default();
    let ok = |it: &Intent| {
        let id = ig(it, "npc").to_lowercase();
        let said = it.iter().filter(|(k, _)| k.as_str() != "npc").map(|(_, v)| v.replace('\n', " ")).collect::<Vec<_>>().join(" ");
        here.contains(&id) || !scope_text(root, &format!("OFF-SCREEN {id}: {said}")).is_empty()
    };
    use crate::core::records::{hidden_facts, secret_hint, secret_leak_text};
    let (gm, f) = (read(root, "GM_SECRET.md"), hidden_facts(root));
    xs.iter().filter(|it| ok(it)).map(|it| it.iter().map(|(k, v)| (k.clone(), if secret_leak_text(&gm, v).is_empty() && secret_hint(&f, v).is_empty() { v.clone() } else { String::new() })).collect()).collect()
}

/// medium crew: {"npcs":[...]} -> intents for the NPCs asked about (others dropped), in cast order.
pub fn parse_cast(t: &str, ids: &[String]) -> Vec<Intent> {
    let mut got: BTreeMap<String, Intent> = BTreeMap::new();
    for v in objects(t) {
        let xs = match v.get("npcs") { Some(J::Arr(a)) => a.clone(), _ => vec![v.clone()] };
        for x in xs {
            if let Some(mut it) = intent(&x, None) {
                let id = ig(&it, "npc").to_lowercase();
                if ids.contains(&id) && !got.contains_key(&id) {
                    it.insert("npc".into(), id.clone());
                    got.insert(id, it);
                }
            }
        }
    }
    ids.iter().filter_map(|i| got.get(i).cloned()).collect()
}

fn vstr(v: &Value) -> String {
    py_str(&J::from(v))
}

pub fn rolls_for_records(outcomes: &[Value]) -> Vec<Value> {
    outcomes.iter().map(|o| {
        let list = |k: &str| o[k].as_array().map_or(String::new(), |a| a.iter().map(vstr).collect::<Vec<_>>().join(","));
        let opp = J::from(&o["opp_dice"]).truthy();
        let dice = format!("[{}]{}", list("dice"), if opp { format!(" vs [{}]", list("opp_dice")) } else { String::new() });
        let target = if J::from(&o["opposed_by"]).truthy() { o["opp_total"].clone() } else { o["target"].clone() };
        let get = |k: &str| if o[k].is_null() { String::new() } else { vstr(&o[k]) }; // card / Pig steps: no actor / action
        let action = if J::from(&o["action"]).truthy() { vstr(&o["action"]) } else { get("expr") };
        json!({"check": format!("{}: {}", get("actor"), action), "dice": dice, "total": o["total"], "target": target, "degree": o["degree"]})
    }).collect()
}

pub fn saved_note(rep: &records::Report) -> String {
    let rej = rep.rejected.len();
    let r = if rej > 0 { fill(&text("rejected"), &[("n", &rej.to_string())]) } else { String::new() };
    fill(&text("saved"), &[("turn", &format!("T{:04}", rep.turn)), ("n", &rep.applied.len().to_string()), ("rejected", &r)])
}

// ---------------------------------------------------------------- idle wave (while the player reads)

/// crew.json idle[size]: (world: never|on_move|always, heart: score|hero|all, prep)
pub fn idle_mode(size: &str) -> (String, String, bool) {
    let m = &c()["idle"][size];
    (m["world"].as_str().unwrap_or("never").into(), m["heart"].as_str().unwrap_or("score").into(), m["prep"].as_bool().unwrap_or(false))
}

fn turn_of(heading: &str) -> i64 {
    heading.find("[T").and_then(|i| {
        let d: String = heading[i + 2..].chars().take_while(char::is_ascii_digit).collect();
        heading[i + 2 + d.len()..].starts_with(']').then(|| d.parse().ok()).flatten()
    }).unwrap_or(0)
}

/// NPCs with a card who are NOT in the scene, most recently touched first (card [Tnnnn]), max offscreen_max.
pub fn offscreen(root: &Path, present: &[String]) -> Vec<NpcIn> {
    let cs = cards(root);
    let mut ids: Vec<(i64, String)> = cs.iter().filter(|(n, _)| !present.contains(n))
        .map(|(n, c)| (-turn_of(c.split('\n').next().unwrap_or("")), n.clone())).collect();
    ids.sort_by_key(|x| x.0); // stable: ties keep card order (python sorted)
    ids.into_iter().take(idle_n("offscreen_max") as usize).map(|(_, n)| npc_inputs(root, &n, "")).collect()
}

/// A THREADS status that ends the thread (matched case-insensitively anywhere in the cell). Twin: python crew.CLOSED.
const CLOSED: [&str; 5] = ["resolv", "closed", "done", "retired", "complete"];

fn closed(status: &str) -> bool {
    let s = status.to_lowercase();
    CLOSED.iter().any(|w| s.contains(w))
}

pub fn threads_text(root: &Path) -> String {
    let text = read(root, "THREADS.md");
    let lines: Vec<&str> = text.split('\n').collect();
    let mut out = Vec::new();
    for t in tables(&text) {
        if t.col("id").is_none() {
            continue;
        }
        let si = t.col("status");
        let rows: Vec<String> = t.rows.iter().filter(|&&i| si.is_none_or(|si| !closed(&cells(lines[i]).get(si).cloned().unwrap_or_default())))
            .map(|&i| lines[i].to_string()).collect();
        if !rows.is_empty() {
            out.push(format!("| {} |", t.head.join(" | ")));
            out.extend(rows[rows.len().saturating_sub(n("rows_cap"))..].iter().cloned());
        }
    }
    if out.is_empty() { "(no open threads)".into() } else { out.join("\n") }
}

/// Lowercase a-z / 0-9 words joined by one space; anything else separates ("Tie‑gang" == "Tie Gang"). Twin: python
/// crew._plain.
fn plain(text: &str) -> String {
    text.to_lowercase().split(|c: char| !(c.is_ascii_lowercase() || c.is_ascii_digit())).filter(|w| !w.is_empty())
        .collect::<Vec<_>>().join(" ")
}

fn joiners() -> Vec<String> {
    c()["touch"]["joiners"].as_array().into_iter().flatten().filter_map(|x| x.as_str().map(String::from)).collect()
}

/// The Capitalised name runs of a thread's text, plain. A joiner (of / the / and) may sit inside a run ("Tower of Nine
/// Sorrows") but never starts or ends one ("The ..." loses it); a possessive 's is dropped; punctuation, a lowercase
/// word and an ALL-CAPS tag ("KARMA CHOICE") end a run. Tokens as python's [\w'’‐‑-]+|[^\w\s]. Twin: python
/// crew._name_runs.
fn name_runs(text: &str) -> Vec<String> {
    let j = joiners();
    let is_j = |w: &str| j.contains(&w.to_lowercase());
    let wordy = |ch: char| ch.is_alphanumeric() || "_'’\u{2010}\u{2011}-".contains(ch);
    let (mut toks, mut cur) = (Vec::new(), String::new());
    for ch in text.chars() {
        if wordy(ch) {
            cur.push(ch);
            continue;
        }
        if !cur.is_empty() { toks.push(std::mem::take(&mut cur)); }
        if !ch.is_whitespace() { toks.push(ch.to_string()); }
    }
    toks.extend([cur, ".".into()].into_iter().filter(|x| !x.is_empty())); // the "." closes the last run
    let (mut out, mut run): (Vec<String>, Vec<String>) = (vec![], vec![]);
    for tok in toks {
        let w = tok.strip_suffix("'s").or_else(|| tok.strip_suffix("’s")).unwrap_or(&tok).to_string();
        if (w.chars().next().is_some_and(char::is_uppercase) && w.chars().any(char::is_lowercase)) || (!run.is_empty() && is_j(&w)) {
            run.push(w);
            continue;
        }
        while run.last().is_some_and(|x| is_j(x)) { run.pop(); }
        while run.first().is_some_and(|x| is_j(x)) { run.remove(0); }
        if !run.is_empty() { out.push(plain(&run.join(" "))); }
        run.clear();
    }
    out
}

/// scene (" " + plain + " ") names the thread: a 2+ word run, or 2 consecutive words of one with no joiner in the pair,
/// or two different single-word runs of single_min+ letters (one alone is too common a word). Twin: python crew._named.
fn named(scene: &str, runs: &[String]) -> bool {
    let (j, min) = (joiners(), c()["touch"]["single_min"].as_u64().unwrap_or(4) as usize);
    let mut singles = std::collections::BTreeSet::new();
    for r in runs {
        let w: Vec<&str> = r.split_whitespace().collect();
        if w.len() == 1 {
            if w[0].len() >= min && scene.contains(&format!(" {} ", w[0])) { singles.insert(w[0]); }
        } else if scene.contains(&format!(" {r} "))
            || w.windows(2).any(|p| !j.iter().any(|x| x == p[0] || x == p[1]) && scene.contains(&format!(" {} {} ", p[0], p[1]))) {
            return true;
        }
    }
    singles.len() >= 2
}

/// Code bookkeeping (paid GUI round 1, engine-fixes-2026-12-15.md: THREADS.md never moved in a 10-turn game): each open
/// thread (latest row per id; status not CLOSED) the shown scene names (named, from its row's text) gets its row written
/// again unchanged; records fills last_touched with this commit's turn. A thread the GM's own requests already write
/// this turn is the GM's. -> row requests for this commit. Twin: python crew.touch_threads.
pub fn touch_threads(root: &Path, scene: &str, changes: &[J]) -> Vec<J> {
    let s = format!(" {} ", plain(scene));
    if s.trim().is_empty() {
        return vec![];
    }
    let mut gm = std::collections::BTreeSet::new();
    for c in changes.iter().map(records::alias) {
        let file = c.get("file").filter(|f| f.truthy()).map(py_str).unwrap_or_default().replace('\\', "/");
        if c.get("op").map(py_str).as_deref() == Some("row") && file.trim_matches('/').to_lowercase() == "threads.md" {
            for k in ["match", "values"] {
                if let Some(id) = c.get(k).and_then(|x| x.get("id")).filter(|x| x.truthy()) {
                    gm.insert(py_str(id).trim().to_lowercase());
                }
            }
        }
    }
    let text = read(root, "THREADS.md");
    let lines: Vec<&str> = text.split('\n').collect();
    let mut out = Vec::new();
    for t in tables(&text) {
        let (Some(ii), Some(si), Some(_)) = (t.col("id"), t.col("status"), records::turn_col(&t.head)) else { continue };
        let mut latest: Vec<(String, Vec<String>)> = Vec::new(); // python dict: first-seen order, the latest row wins
        for &i in &t.rows {
            let mut row = cells(lines[i]);
            if row.len() < t.head.len() { row.resize(t.head.len(), String::new()); }
            match latest.iter_mut().find(|(k, _)| *k == row[ii]) {
                Some(e) => e.1 = row,
                None => latest.push((row[ii].clone(), row)),
            }
        }
        for (tid, row) in latest {
            if tid.is_empty() || gm.contains(&tid.to_lowercase()) || closed(&row[si]) {
                continue;
            }
            let body: Vec<&str> = t.head.iter().zip(&row).filter(|(k, _)| *k != "id" && *k != "status").map(|(_, v)| v.as_str()).collect();
            if named(&s, &name_runs(&body.join(" | "))) {
                let id = || J::Obj(vec![("id".into(), J::s(&tid))]);
                let mut op = vec![("op".into(), J::s("row")), ("file".into(), J::s("THREADS.md")), ("match".into(), id()),
                                  ("values".into(), id()), ("why".into(), J::from(&c()["touch"]["why"]))];
                if !t.section.is_empty() { op.push(("table".into(), J::s(&t.section))); }
                out.push(J::Obj(op));
            }
        }
    }
    out
}

type Ev = (String, i64, String, String, String);

fn pending(root: &Path, upto: Option<i64>) -> Vec<Ev> {
    let Some(s) = crate::core::store::save_of(root) else { return vec![] };
    let c = s.con();
    let sql = "SELECT id, at, place, who, what FROM event WHERE state='pending' AND at <= ?1 ORDER BY at, id";
    let r = c.prepare(sql).and_then(|mut st| st.query_map([upto.unwrap_or(i64::MAX)], |r| {
        Ok((r.get(0)?, r.get::<_, Option<i64>>(1)?.unwrap_or(0), r.get::<_, Option<String>>(2)?.unwrap_or_default(),
            r.get::<_, Option<String>>(3)?.unwrap_or_default(), r.get::<_, Option<String>>(4)?.unwrap_or_default()))
    })?.collect::<Result<Vec<Ev>, _>>());
    r.unwrap_or_default()
}

pub fn events_text(root: &Path, turn: i64) -> String {
    let rows = pending(root, None);
    if rows.is_empty() {
        return "(none scheduled)".into();
    }
    rows.iter().map(|(i, a, p, who, w)| {
        let when = if *a > turn { format!(", in {} turns", a - turn) } else { ", DUE".into() };
        format!("- {i} (turn {a}{when}): {w} @ {p} ({who})")
    }).collect::<Vec<_>>().join("\n")
}

/// python int(v): an int, a float (truncated), an integer string, a bool
fn py_int(v: &J) -> Option<i64> {
    match v {
        J::Num(n) => n.as_i64().or_else(|| n.as_f64().filter(|f| f.is_finite()).map(|f| f as i64)),
        J::Bool(b) => Some(*b as i64),
        J::Str(s) => s.trim().parse().ok(),
        _ => None,
    }
}

pub fn schedule(root: &Path, events: Option<&J>, turn: i64) {
    let (Some(s), Some(J::Arr(evs))) = (crate::core::store::save_of(root), events) else { return };
    let hz = idle_n("event_horizon");
    let _ = s.tx(|c| {
        for e in evs.iter().filter(|e| matches!(e, J::Obj(_))) {
            let Some(n) = py_int(e.get("in_turns").unwrap_or(&J::Num(1.into()))) else { continue };
            let n = n.min(hz).max(1);
            // python re.sub(r"[^a-z0-9-]+", "-", id.lower())
            let (mut id, mut gap) = (String::new(), false);
            for ch in e.get("id").map_or(String::new(), py_str).to_lowercase().chars() {
                if ch.is_ascii_lowercase() || ch.is_ascii_digit() || ch == '-' {
                    id.push(ch);
                    gap = false;
                } else if !gap {
                    id.push('-');
                    gap = true;
                }
            }
            let id = id.trim_matches('-');
            let id = if id.is_empty() { format!("ev-{turn}-{n}") } else { id.to_string() };
            let sv = |k: &str| e.get(k).map_or(String::new(), py_str);
            c.execute("INSERT OR REPLACE INTO event(id, at, place, who, what, state) VALUES (?1,?2,?3,?4,?5,?6)",
                      rusqlite::params![id, turn + n, sv("place"), sv("who"), sv("what"), "pending"]).map_err(|e| e.to_string())?;
        }
        Ok(())
    });
}

/// Events whose turn has come: handed to this turn's Director, then marked fired. (id, place, who, what)
pub fn due_events(root: &Path, turn: i64, mark: bool) -> Vec<(String, String, String, String)> {
    let rows: Vec<_> = pending(root, Some(turn)).into_iter().map(|(i, _, p, who, w)| (i, p, who, w)).collect();
    if mark {
        fire_events(root, &rows.iter().map(|r| r.0.clone()).collect::<Vec<_>>());
    }
    rows
}

/// Mark turn-keyed events fired (the turn's commit; phase6-robustness.md). Twin: python fire_events.
pub fn fire_events(root: &Path, ids: &[String]) {
    if let (false, Some(s)) = (ids.is_empty(), crate::core::store::save_of(root)) {
        let _ = s.tx(|c| {
            for i in ids {
                c.execute("UPDATE event SET state='fired' WHERE id=?1", [i]).map_err(|e| e.to_string())?;
            }
            Ok(())
        });
    }
}

/// Drop the prep rows of `turn` and older (the turn's commit). Twin: python drop_prep.
pub fn drop_prep(root: &Path, turn: i64) {
    if let Some(s) = crate::core::store::save_of(root) {
        let _ = s.tx(|c| c.execute("DELETE FROM prep WHERE for_turn <= ?1", [turn]).map(|_| ()).map_err(|e| e.to_string()));
    }
}

pub fn put_prep(root: &Path, for_turn: i64, dept: &str, payload: &J) {
    if let Some(s) = crate::core::store::save_of(root) {
        let _ = s.tx(|c| c.execute("INSERT OR REPLACE INTO prep(for_turn, dept, payload) VALUES (?1,?2,?3)",
                                   rusqlite::params![for_turn, dept, py_dumps(payload)]).map(|_| ()).map_err(|e| e.to_string()));
    }
}

/// This turn's prep rows (dept -> payload); every row for this turn or older is consumed (stale = dropped).
pub fn take_prep(root: &Path, turn: i64, consume: bool) -> BTreeMap<String, J> {
    let Some(s) = crate::core::store::save_of(root) else { return BTreeMap::new() };
    let rows: Vec<(String, String)> = {
        let c = s.con();
        c.prepare("SELECT dept, payload FROM prep WHERE for_turn = ?1")
            .and_then(|mut st| st.query_map([turn], |r| Ok((r.get(0)?, r.get(1)?)))?.collect())
            .unwrap_or_default()
    };
    if consume {
        drop_prep(root, turn);
    }
    rows.into_iter().filter_map(|(d, p)| J::parse(&p).ok().map(|v| (d, v))).collect()
}

/// Shared turns for a pair (a < b), 0 when none.
pub fn together(root: &Path, a: &str, b: &str) -> i64 {
    crate::core::store::save_of(root).and_then(|s| s.con().query_row("SELECT turns FROM together WHERE a=?1 AND b=?2", [a, b], |r| r.get(0)).ok()).unwrap_or(0)
}

/// Count turns spent together for every pair in the scene (hero included); every heart_every-th shared turn a pair is
/// ready for a beat. mode hero: only the hero's pairs; all: NPC<->NPC too; score: count only. Twin: heart_pairs.
pub fn heart_pairs(root: &Path, present: &[String], turn: i64, mode: &str) -> Option<(String, String)> {
    let s = crate::core::store::save_of(root)?;
    let mut people: Vec<String> = present.to_vec();
    people.push(HERO.into());
    people.sort();
    people.dedup();
    let pairs: Vec<(String, String)> = (0..people.len()).flat_map(|i| (i + 1..people.len()).map({
        let p = &people;
        move |j| (p[i].clone(), p[j].clone())
    })).collect();
    let _ = s.tx(|c| {
        for (a, b) in &pairs {
            c.execute("INSERT INTO together(a, b, turns, last_turn) VALUES (?1,?2,1,?3) ON CONFLICT(a, b) DO UPDATE SET \
                       turns = turns + (CASE WHEN last_turn < excluded.last_turn THEN 1 ELSE 0 END), last_turn = excluded.last_turn",
                      rusqlite::params![a, b, turn]).map_err(|e| e.to_string())?;
        }
        Ok(())
    });
    if mode == "score" {
        return None;
    }
    let every = idle_n("heart_every").max(1);
    pairs.into_iter().filter_map(|(a, b)| {
        let n = together(root, &a, &b);
        (n % every == 0 && (mode == "all" || a == HERO || b == HERO)).then_some((n, a, b))
    }).max().map(|(_, a, b)| (a, b))
}

pub fn between(root: &Path, a: &str, b: &str) -> String {
    let rows: Vec<String> = rows_with(root, "RELATIONSHIPS.md", a, &["source", "target"]).into_iter()
        .filter(|r| r.to_lowercase().contains(b) || r.starts_with("| source")).collect();
    if rows.is_empty() { "(nothing recorded between them yet)".into() } else { rows.join("\n") }
}

/// The beat's small shifts as RELATIONSHIPS change requests, one per direction that has a row with those columns (an
/// NPC's side only: a row FROM the hero never moves). Twin: python heart_changes.
pub fn heart_changes(root: &Path, a: &str, b: &str, shift: &J) -> Vec<J> {
    let text = read(root, "RELATIONSHIPS.md");
    let lines: Vec<&str> = text.split('\n').collect();
    let mut out = Vec::new();
    for (src, dst) in [(a, b), (b, a)] {
        if src == HERO {
            continue;
        }
        for t in tables(&text) {
            let h = &t.head;
            let cols: Vec<&str> = ["trust", "affection", "tension"].into_iter()
                .filter(|c| t.col(c).is_some() && matches!(shift.get(c), Some(J::Num(_)))).collect();
            let (Some(si), Some(ti)) = (t.col("source"), t.col("target")) else { continue };
            if cols.is_empty() {
                continue;
            }
            let cell = |i: usize, k: usize| cells(lines[i]).get(k).cloned().unwrap_or_default().to_lowercase();
            let Some(&hit) = t.rows.iter().filter(|&&i| cell(i, si) == src && cell(i, ti) == dst).last() else { continue };
            let cs: Vec<(String, String)> = h.iter().cloned().zip(cells(lines[hit])).collect();
            let mut vals = Vec::new();
            for c in cols {
                let old = records::num(cs.iter().rev().find(|(k, _)| k == c).map(|(_, v)| v.as_str())).filter(|o| *o != 0.0).unwrap_or(0.0);
                let J::Num(d) = shift.get(c).unwrap() else { continue };
                let d = d.as_f64().unwrap_or(0.0).clamp(-0.2, 0.2);
                vals.push((c.to_string(), J::Str(format!("{:.2}", (old + d).clamp(0.0, 1.0)))));
            }
            out.push(J::Obj(vec![
                ("op".into(), J::s("row")), ("file".into(), J::s("RELATIONSHIPS.md")),
                ("match".into(), J::Obj(vec![("source".into(), J::s(src)), ("target".into(), J::s(dst))])),
                ("values".into(), J::Obj(vals)), ("why".into(), J::s("heart")),
            ]));
            break;
        }
    }
    out
}

/// The Director's view of what the idle wave prepared for this turn.
pub fn prep_text(prep: &BTreeMap<String, J>, due: &[(String, String, String, String)]) -> String {
    let mut out: Vec<String> = Vec::new();
    let s = |v: Option<&J>| v.map_or(String::new(), py_str);
    if let Some(w) = prep.get("world") {
        if w.get("world").is_some_and(J::truthy) {
            out.push(format!("WORLD: {}", s(w.get("world"))));
        }
        if let Some(J::Arr(os)) = w.get("offscreen") {
            for o in os {
                out.push(format!("OFF-SCREEN {}: {} (now at {})", s(o.get("npc")), s(o.get("does")), s(o.get("where"))));
            }
        }
    }
    for (i, p, who, what) in due {
        out.push(format!("EVENT DUE NOW {i}: {what} @ {p} ({who})"));
    }
    if let Some(hb) = prep.get("heart") {
        if hb.get("beat").is_some_and(J::truthy) && hb.get("kind") != Some(&J::s("none")) {
            let pair = match hb.get("pair") { Some(J::Arr(a)) => a.iter().map(py_str).collect::<Vec<_>>().join(" and "), _ => String::new() };
            out.push(format!("HEART ({}) between {pair}: {}", s(hb.get("kind")), s(hb.get("beat"))));
        }
    }
    if let Some(J::Arr(ps)) = prep.get("director").and_then(|d| d.get("pushes")) {
        out.extend(ps.iter().map(|p| format!("PREPARED PUSH: {}", py_str(p))));
    }
    if let Some(rf) = prep.get("referee") { // referee.md: code's nudges + the correction the app already showed
        if let Some(J::Arr(ps)) = rf.get("pushes") {
            out.extend(ps.iter().map(|p| format!("REFEREE: {}", py_str(p))));
        }
        if rf.get("say").is_some_and(J::truthy) {
            out.push(format!("REFEREE SAID (the app showed it as this scene's first line; continue from it): {}", s(rf.get("say"))));
        }
    }
    if let Some(J::Arr(ls)) = prep.get("smith").and_then(|x| x.get("lines")) { // skill-smith.md: a reached form renamed
        out.extend(ls.iter().map(py_str));
    }
    if out.is_empty() { String::new() } else { fill(&text("prep_block"), &[("text", &out.join("\n"))]) }
}

#[cfg(test)]
mod tests {
    use super::*;

    const VECTORS: &str = include_str!("../../../python/rpgtui/data/crew_vectors.json");

    /// 12-25 (new story): the off-screen notes showed the missing clerk's hiding place in seven scenes.
    #[test]
    fn offscreen_secret_person() {
        let g = std::env::temp_dir().join(format!("lboff-{}", std::process::id()));
        std::fs::create_dir_all(&g).unwrap();
        std::fs::write(g.join("GM_SECRET.md"), "## Hidden facts\n| fact | turn |\n|---|---|\n| Leo Finch is hiding in a disused boathouse on the West Quay, injured but alive. | T0000 |\n").unwrap();
        let t = "OFF-SCREEN npc:leo-finch: stifles a groan (now at a loft)\nOFF-SCREEN npc:pip: shivers (now at the alley)\nPREPARED PUSH: npc:leo-finch slips out of the boathouse\nPREPARED PUSH: npc:leo-finch is sorely missed";
        let keep = "OFF-SCREEN npc:pip: shivers (now at the alley)\nPREPARED PUSH: npc:leo-finch is sorely missed";
        assert_eq!(scope_text(&g, t), keep);
        let it = |n: &str| -> Intent { [("npc", n), ("does", "waits")].into_iter().map(|(k, v)| (k.into(), v.to_string())).collect() };
        std::fs::write(g.join("STATE.md"), "| field | value |\n|---|---|\n| present | @protagonist, npc:pip |\n").unwrap();
        assert_eq!(scope_intents(&g, &[it("npc:leo-finch"), it("npc:pip"), it("npc:mabel-quill")]).len(), 2);
        std::fs::write(g.join("STATE.md"), "| field | value |\n|---|---|\n| present | @protagonist, npc:leo-finch |\n").unwrap();
        assert_eq!(scope_intents(&g, &[it("npc:leo-finch")]).len(), 1, "found: he is in the scene");
        std::fs::write(g.join("KNOWLEDGE.md"), "| @protagonist | known | Leo Finch is hiding in a disused boathouse on the West Quay, injured but alive. | seen |\n").unwrap();
        assert!(scope_text(&g, "OFF-SCREEN npc:leo-finch: stifles a groan (now at a loft)").starts_with("OFF-SCREEN"), "learned in play");
        let _ = std::fs::remove_dir_all(&g);
    }

    #[test]
    fn drop_copied_and_no_hides() {
        // paid run 12-16, twin of python crew.check: a copied paragraph goes; a fresh one and a short echo stay
        let old = "The morning market breathes around you, steam baskets hissing and a smith's hammer ringing far off.";
        let new = "You pay.\n\nFat Bao winks at you, pockets the silver with a flourish and slides the warm jade slip across \
                   the plank, already calling to the next customer about plum silk.";
        assert_eq!(drop_copied(&format!("{new}\n\n{old}"), &format!("A.\n\n{old}")), new);
        assert_eq!(drop_copied(&format!("You pay.\n\n{old}"), &format!("A.\n\n{old}")), format!("You pay.\n\n{old}"));
        assert_eq!(drop_copied("Rain.\n\nRain.", "Rain."), "Rain.\n\nRain.");
        assert_eq!(drop_copied(old, ""), old);
        let it: Intent = [("npc", "npc:a"), ("wants", "x"), ("hides", "the cage")].into_iter().map(|(k, v)| (k.to_string(), v.to_string())).collect();
        assert!(!intents_text(&[it]).contains("the cage"));
    }

    #[test]
    fn crew_vectors() {
        let v: Value = serde_json::from_str(VECTORS).unwrap();
        let d = std::env::temp_dir().join(format!("lbcrew-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        for (rel, t) in v["files"].as_object().unwrap() {
            let p = d.join(rel);
            std::fs::create_dir_all(p.parent().unwrap()).unwrap();
            std::fs::write(&p, t.as_str().unwrap()).unwrap();
        }
        let e = &v["expect"];
        let s = |k: &str| v[k].as_str().unwrap().to_string();
        let (player, lastsc) = (s("player"), s("last_scene"));
        let present: Vec<String> = v["present"].as_array().unwrap().iter().map(|x| x.as_str().unwrap().to_string()).collect();
        let cast = cast(&d, &present, &format!("{player}\n{lastsc}"), "", "");
        assert_eq!(json!(cast.iter().map(|(a, b)| json!([a, b])).collect::<Vec<_>>()), e["cast"]);
        let inputs: Vec<NpcIn> = cast.iter().filter(|(n, _)| n != "npc:jian-lian").map(|(n, _)| npc_inputs(&d, n, "")).collect();
        let iv: Vec<Value> = inputs.iter().map(|i| json!({"id": i.id, "name": i.name, "card": i.card, "knows": i.knows, "rels": i.rels, "agenda": i.agenda})).collect();
        assert_eq!(json!(iv), e["inputs"]);
        // token-cuts.md cut 3: each agent's own CODE FACTS lines (python npc_facts, byte-identical)
        let facts = s("facts");
        let who: Vec<(String, String)> = inputs.iter().map(|i| (i.id.clone(), i.name.clone())).collect();
        let f0 = npc_facts(&facts, &who[..1]);
        assert_eq!(f0, e["npc_facts"].as_str().unwrap());
        assert_eq!(json!(npc_messages("RULES", &player, &lastsc, &inputs[0], &f0, false)), e["npc_messages"]);
        assert_eq!(json!(cast_messages("RULES", &player, &lastsc, &inputs, &npc_facts(&facts, &who), false)), e["cast_messages"]);
        let tb = tables_text(&d);
        assert_eq!(tb, e["tables"].as_str().unwrap());
        let intents: Vec<Intent> = serde_json::from_value(v["intents"].clone()).unwrap();
        assert_eq!(json!(scene_messages("RULES", &player, &v["plan"], &intents, &[], "MEMORY", &tb, "", "")), e["scene_messages"]);
        assert_eq!((scene_length(" Short "), scene_length(""), scene_length("huge"), length_note("")), ("short".into(), "standard".into(), "standard".into(), String::new()));
        let short = length_note("short");
        assert!(!short.is_empty() && scene_messages("R", "", &v["plan"], &[], &[], "", "", &short, "")[0]["content"].as_str().unwrap().ends_with(&format!("\n\n{short}")));
        assert_eq!(threads_text(&d), e["threads"].as_str().unwrap());
        assert_eq!(between(&d, "npc:ann", "npc:bo-renn"), e["between"].as_str().unwrap());
        let hc = heart_changes(&d, "npc:ann", "npc:bo-renn", &J::from(&v["shift"]));
        assert_eq!(json!(hc.iter().map(J::to_value).collect::<Vec<_>>()), e["heart_changes"]);
        let prep: BTreeMap<String, J> = v["prep"].as_object().unwrap().iter().map(|(k, x)| (k.clone(), J::from(x))).collect();
        let due: Vec<(String, String, String, String)> = v["due"].as_array().unwrap().iter()
            .map(|r| { let r: Vec<String> = r.as_array().unwrap().iter().map(|x| x.as_str().unwrap().to_string()).collect(); (r[0].clone(), r[1].clone(), r[2].clone(), r[3].clone()) }).collect();
        assert_eq!(prep_text(&prep, &due), e["prep_text"].as_str().unwrap());
        let off: Vec<String> = offscreen(&d, &cast.iter().map(|c| c.0.clone()).collect::<Vec<_>>()).into_iter().map(|o| o.id).collect();
        assert_eq!(json!(off), e["offscreen"]);
        let pro: Vec<Intent> = serde_json::from_value(v["pronouns"].clone()).unwrap();
        let touched: Vec<J> = v["touched"].as_array().unwrap().iter().map(J::from).collect();
        let pc = pronoun_changes(&d, &pro, &touched);
        assert_eq!(json!(pc.iter().map(J::to_value).collect::<Vec<_>>()), e["pronoun_changes"]);
        // distinct-npcs.md: missing / duplicate / not-a-type / all 16 used, then the fixture's own fixes
        let at: Vec<Value> = v["types"].as_array().unwrap().iter().map(|case| {
            let es: Vec<(String, String)> = case.as_array().unwrap().iter()
                .map(|x| (x[0].as_str().unwrap().to_string(), x[1].as_str().unwrap().to_string())).collect();
            json!(assign_types(&es))
        }).collect();
        assert_eq!(json!(at), e["assign_types"]);
        let tf: Vec<Value> = type_fixes(&d, "T0004").into_iter().map(|(a, b, c)| json!([a, b, c])).collect();
        assert_eq!(json!(tf), e["type_fixes"]);
        assert!(has_gender("x\n- **Pronouns:** she/her") && has_gender("| gender | f |") && !has_gender("genderless robes: grey"));
        // test 1b: the scene checks, the repair ask, recall questions and the focus block (python byte-identical)
        let strs = |x: &Value| x.as_array().unwrap().iter().map(|s| s.as_str().unwrap().to_string()).collect::<Vec<_>>();
        for (k, sc) in v["scenes"].as_array().unwrap().iter().enumerate() {
            let a = sc.as_array().unwrap();
            let (p, m, h) = (a[0].as_str().unwrap(), a[1].as_str().unwrap(), a[2].as_str().unwrap());
            assert_eq!(json!(scene_faults(p, m, h, &strs(&a[3]))), e["scene_faults"][k], "scene {k}");
            assert_eq!(json!(short_lines(p)), e["short_lines"][k], "short {k}");
        }
        let all: Vec<String> = ["fragments", "move", "person", "menu"].iter().map(|s| s.to_string()).collect();
        assert_eq!(fix_prompt(&all, v["scenes"][0][1].as_str().unwrap()), e["fix_prompt"].as_str().unwrap());
        let ra: Vec<bool> = strs(&v["recall"]).iter().map(|m| recall_ask(m)).collect();
        assert_eq!(json!(ra), e["recall_ask"]);
        assert_eq!(focus_text(&d.join("focus"), v["focus_move"].as_str().unwrap()), e["focus_text"].as_str().unwrap());
        // paid GUI round 1: open THREADS.md rows the shown scene names are touched by code (python crew.check's rows)
        assert_eq!(name_runs("KARMA CHOICE: a horned beast-child is caged in the Bone Kennels of the tower; Tie Gang will pay \
                              well for her. Free her (merit) or sell her (sin)."), ["bone kennels", "tie gang", "free"]);
        assert_eq!(name_runs("The Tower of Nine Sorrows waits near Emberfall: three floors, a bronze key, Wen the Ninth Sorrow \
                              and his inheritance."), ["tower of nine sorrows", "emberfall", "wen the ninth sorrow"]);
        let tt: Vec<Value> = v["touch_scenes"].as_array().unwrap().iter().map(|sc| {
            let ch: Vec<J> = sc[1].as_array().unwrap().iter().map(J::from).collect();
            json!(touch_threads(&d.join("touch"), sc[0].as_str().unwrap(), &ch).iter().map(J::to_value).collect::<Vec<_>>())
        }).collect();
        assert_eq!(json!(tt), e["touch_threads"]);
        let _ = std::fs::remove_dir_all(&d);
    }

    /// An NPC with no card gets its own and the player-visible facts, never what only someone else knows about it.
    #[test]
    fn no_card_npc_hears_no_secret() {
        let d = std::env::temp_dir().join(format!("lb-nocard-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(&d).unwrap();
        std::fs::write(d.join("KNOWLEDGE.md"), "# KNOWLEDGE\n\n| owner | status | content | source | class | turn |\n|---|---|---|---|---|---|\n\
            | npc:bo | known | Fen forged the harbor deed. | seen | character-known | T0001 |\n\
            | npc:fen | known | Fen owns a copper whistle. | seen | character-known | T0001 |\n\
            | @protagonist | known | Fen sells candles. | seen | player-visible | T0001 |\n").unwrap();
        let all = crate::memory::memory::facts(&d, "Fen", &["Fen".to_string()], "", 50).join("\n");
        assert!(all.contains("forged"), "control: the unfiltered recall does find it: {all}");
        let card = npc_inputs(&d, "npc:fen", "Fen").card;
        assert!(card.contains("whistle") && card.contains("candles") && !card.contains("forged"), "{card}");
        let _ = std::fs::remove_dir_all(&d);
    }

    #[test]
    fn crew_parse_and_names() {
        assert_eq!(size(" Medium "), "medium");
        assert_eq!(size(""), "full");
        let it = parse_npc(r#"noise {"npc":"x","wants":"gold","does":"draws","says":"","feels":"","toward_hero":"","hides":""}"#, "npc:bo").unwrap();
        assert_eq!(it["npc"], "npc:bo");
        assert!(parse_npc(r#"{"npc":"npc:bo"}"#, "npc:bo").is_none(), "an empty intention is no intention");
        let ids = vec!["npc:a".to_string(), "npc:b".to_string()];
        let got: Vec<String> = parse_cast("```json\n{\"npcs\":[{\"npc\":\"npc:b\",\"does\":\"x\"},{\"npc\":\"npc:z\",\"does\":\"y\"},{\"npc\":\"NPC:A\",\"wants\":\"w\"}]}\n```", &ids)
            .into_iter().map(|i| i["npc"].clone()).collect();
        assert_eq!(got, ids);
        assert_eq!(proper_name("Jian Lian with sword"), "Jian Lian");
        assert_eq!(proper_name("training staff at perimeter"), "");
        assert_eq!(proper_name("Old Tam (asleep)"), "Old Tam");
        assert_eq!(name("# Ann\nname: Ann Vey\n", "npc:ann"), "Ann Vey");
        assert_eq!(name("| name | Bo Renn |", "npc:bo"), "Bo Renn");
        assert_eq!(name("", "npc:old-tam"), "Old Tam");
    }
}
