//! looks.rs — how places, factions, people, the hero and the setting LOOK, derived from the save.
//! Native Rust mirror of python/rpgtui/art/looks.py: the two must produce byte-identical rows, so
//! every rule is plain ASCII/token logic and the three tables are the SAME files Python reads
//! (python/rpgtui/data/looks_*.txt, embedded here with include_str!).
//!
//! Pure logic, no database: derive_all(game_dir) returns the rows ftsindex stores in `looks`.
//! Declared from ftsindex.rs (`#[path]`), so main.rs needs no change until the UI is wired.
//! Spec: docs/features/world-looks.md.

use crate::core::validate::{colon_fields, parse_tables, read, KEY, VALUE};
use sha2::{Digest, Sha256};
use std::collections::{HashMap, HashSet};
use std::path::Path;
use std::sync::OnceLock;

const STOP_TXT: &str = include_str!("../../../python/rpgtui/data/looks_stop.txt");
const KINDS_TXT: &str = include_str!("../../../python/rpgtui/data/looks_kinds.txt");
const FOLD_TXT: &str = include_str!("../../../python/rpgtui/data/looks_fold.txt");

/// id prefixes that name a place, never a membership (loc:glasshouse is where someone is)
const PLACE_PRE: &[&str] = &["loc", "room", "area", "zone", "place", "location", "region", "city",
                             "country", "continent", "tower"];
/// Files that list places, first wins. GAZETTEER and TOWERS are place catalogues (every non-npc
/// id is a place). WORLD.md is the registry of ALL entities, so only PLACE_PRE ids count there.
const PLACE_FILES: &[&str] = &["GAZETTEER.md", "TOWERS.md", "WORLD.md"];
/// a faction name right after one of these is not a membership ("future Afterlight")
const NEG: &[&str] = &["future", "former", "ex", "not", "non", "anti", "rival", "against"];
const PARENT_COLS: &[&str] = &["parent", "country", "city", "region", "within", "in"];
const PLACE_SKIP: &[&str] =
    &["id", "kind", "look", "owner", "parent", "provenance", "place", "name"];

fn lines(txt: &'static str) -> Vec<&'static str> {
    txt.split('\n').map(|l| l.trim()).filter(|l| !l.is_empty() && !l.starts_with('#')).collect()
}

struct Tables {
    stop: HashSet<&'static str>,
    fold: HashMap<char, &'static str>,
    kw: HashMap<&'static str, &'static str>, // keyword -> place kind
    kinds: Vec<&'static str>,                // the list the skill picks `kind:` from
}

fn tables() -> &'static Tables {
    static T: OnceLock<Tables> = OnceLock::new();
    T.get_or_init(|| {
        let stop = lines(STOP_TXT).into_iter()
            .flat_map(|l| l.split(' ')).filter(|w| !w.is_empty()).collect();
        let mut fold = HashMap::new();
        for l in lines(FOLD_TXT) {
            let (to, chars) = l.split_once(' ').unwrap_or((l, ""));
            for ch in chars.chars().filter(|c| *c != ' ') {
                fold.entry(ch).or_insert(to);
            }
        }
        let mut kw = HashMap::new();
        let mut kinds = Vec::new();
        for l in lines(KINDS_TXT) {
            let (kind, kws) = l.split_once(':').unwrap_or((l, ""));
            let kind = kind.trim();
            kinds.push(kind);
            kw.entry(kind).or_insert(kind);
            for w in kws.split(' ').filter(|w| !w.is_empty()) {
                kw.entry(w).or_insert(kind);
            }
        }
        kinds.push("other");
        Tables { stop, fold, kw, kinds }
    })
}

/// The place-kind list (data table order, then "other").
#[allow(dead_code)] // for the UI wiring that comes later
pub(crate) fn kinds() -> &'static [&'static str] {
    &tables().kinds
}

// ----------------------------- tokenizer -----------------------------

/// Raw tokens: fold accents (data table), ASCII-lowercase, split on [^a-z0-9]+.
/// Combining marks U+0300..U+036F are dropped, so a decomposed 'é' still folds to 'e'.
pub(crate) fn toks(text: &str) -> Vec<String> {
    let t = tables();
    let mut out: Vec<String> = Vec::new();
    let mut cur = String::new();
    let push = |c: char, cur: &mut String, out: &mut Vec<String>| {
        let c = c.to_ascii_lowercase();
        if c.is_ascii_lowercase() || c.is_ascii_digit() {
            cur.push(c);
        } else if !cur.is_empty() {
            out.push(std::mem::take(cur));
        }
    };
    for ch in text.chars() {
        if ('\u{300}'..='\u{36F}').contains(&ch) {
            continue;
        }
        match t.fold.get(&ch) {
            Some(s) => s.chars().for_each(|c| push(c, &mut cur, &mut out)),
            None => push(ch, &mut cur, &mut out),
        }
    }
    if !cur.is_empty() {
        out.push(cur);
    }
    out
}

/// THE tokenizer the art kits match against: toks(), drop len<3, drop stopwords.
/// No synonyms, no plural stripping — the kits do that at match time.
pub(crate) fn tokenize(text: &str) -> Vec<String> {
    let t = tables();
    toks(text).into_iter().filter(|w| w.len() >= 3 && !t.stop.contains(w.as_str())).collect()
}

fn low_or_digit(c: u8) -> bool {
    c.is_ascii_lowercase() || c.is_ascii_digit()
}

/// `prefix:slug` entity id: [a-z][a-z0-9_]*:[a-z0-9][a-z0-9_-]*
pub(crate) fn is_id(s: &str) -> bool {
    let b = s.as_bytes();
    let p = match s.find(':') {
        Some(p) if p >= 1 && p + 1 < b.len() => p,
        _ => return false,
    };
    let (pre, slug) = (&b[..p], &b[p + 1..]);
    pre[0].is_ascii_lowercase()
        && pre.iter().all(|&c| low_or_digit(c) || c == b'_')
        && low_or_digit(slug[0])
        && slug.iter().all(|&c| low_or_digit(c) || c == b'-' || c == b'_')
}

pub(crate) fn ws_split(s: &str) -> Vec<&str> {
    s.split([' ', '\t', '\r', '\n']).filter(|w| !w.is_empty()).collect()
}

pub(crate) fn strip_punct(w: &str) -> &str {
    w.trim_matches(|c: char| !c.is_ascii_alphanumeric())
}

fn first_id(value: &str) -> Option<String> {
    ws_split(value).into_iter().map(strip_punct).find(|t| is_id(t)).map(str::to_string)
}

/// Drop what is never a visual word: [T0007]-style provenance, entity ids, @tokens.
pub(crate) fn clean(text: &str) -> String {
    let b = text.as_bytes();
    let mut out = String::with_capacity(text.len());
    let mut i = 0;
    let mut from = 0; // start of the pending literal run (always on a char boundary)
    while i < b.len() {
        if b[i] == b'[' && i + 2 < b.len() && b[i + 1] == b'T' && b[i + 2].is_ascii_digit() {
            if let Some(j) = text[i..].find(']') {
                out.push_str(&text[from..i]);
                out.push(' ');
                i += j + 1;
                from = i;
                continue;
            }
        }
        i += 1;
    }
    out.push_str(&text[from..]);
    ws_split(&out).into_iter()
        .filter(|w| !w.starts_with('@') && !is_id(strip_punct(w)))
        .collect::<Vec<_>>().join(" ")
}

fn is_turn_tok(t: &str) -> bool {
    let b = t.as_bytes();
    (b.len() == 4 || b.len() == 5) && b[0] == b't' && b[1..].iter().all(|c| c.is_ascii_digit())
}

/// looks.words: tokenize(clean(text)), turn tags dropped, de-duplicated in first-seen order.
pub(crate) fn words(text: &str) -> String {
    let mut seen: Vec<String> = Vec::new();
    for t in tokenize(&clean(text)) {
        if !is_turn_tok(&t) && !seen.contains(&t) {
            seen.push(t);
        }
    }
    seen.join(" ")
}

/// Index of the first place the token run `needle` occurs in `hay`, else None.
pub(crate) fn seq_in(hay: &[String], needle: &[String]) -> Option<usize> {
    let n = needle.len();
    if n == 0 || n > hay.len() {
        return None;
    }
    (0..=hay.len() - n).find(|&i| hay[i..i + n] == *needle)
}

fn digits(t: &str) -> bool {
    t.bytes().all(|c| c.is_ascii_digit())
}

/// Tokens for matching a place name against position text: toks() without the possessive 's'
/// and articles ("Nella's room" == nella-room), numbers without leading zeros (007 == 7).
pub(crate) fn match_toks(text: &str) -> Vec<String> {
    toks(text).into_iter()
        .filter(|t| !["s", "the", "a", "an"].contains(&t.as_str()))
        .map(|t| {
            if !digits(&t) {
                return t;
            }
            let z = t.trim_start_matches('0');
            if z.is_empty() { "0".to_string() } else { z.to_string() }
        })
        .collect()
}

/// Token run `nd` occurs in `hay`. loose: the last needle token (4+ letters) may be a prefix
/// of the hay token, so "room" finds "rooms".
fn run_in(hay: &[String], nd: &[String], loose: bool) -> bool {
    let n = nd.len();
    if n == 0 || n > hay.len() {
        return false;
    }
    let last = &nd[n - 1];
    (0..=hay.len() - n).any(|i| {
        let h = &hay[i + n - 1];
        hay[i..i + n - 1] == nd[..n - 1]
            && (h == last || (loose && last.len() >= 4 && h.starts_with(last.as_str())))
    })
}

fn is_slug(t: &str) -> bool {
    t.len() >= 3 && t.bytes().all(|c| low_or_digit(c) || c == b'-' || c == b'_')
}

/// A STATE `position` text -> the best known place id, or None. `places` = (id, label) in id
/// order. First rule that hits wins; inside a rule the first/longest place wins:
///   1. an id / @slug / `location=slug` token: the exact id, else the same slug or the id
///      spelled with its prefix folded in (loc:tower-007 == tower:007 == tower-7);
///   2. a place name (label, slug, or prefix+slug) as a run of words in the text, longest;
///   3. the same with a plural-tolerant last word;
///   4. every word of a 2+ word place name somewhere in the text, longest;
///   5. the position's first clause as a run of words inside a place name, shortest name.
/// ponytail: word heuristics, no fuzzy scoring; a miss is None and the fix is an id in STATE.
pub(crate) fn resolve_place(places: &[(String, String)], position_text: &str) -> Option<String> {
    let text: String = position_text.chars()
        .map(|c| if "=,;(){}[]\"'".contains(c) { ' ' } else { c }).collect();
    let ws = ws_split(&text);
    // (id, label tokens, slug tokens, prefix+slug tokens)
    let info: Vec<(&str, Vec<String>, Vec<String>, Vec<String>)> = places.iter()
        .map(|(pid, label)| (pid.as_str(), match_toks(label), match_toks(slug_of(pid)), match_toks(pid)))
        .collect();

    for (i, w) in ws.iter().enumerate() {
        // 1. id tokens, in text order
        let t = strip_punct(w);
        let forms: Vec<Vec<String>> = if w.starts_with('@') {
            vec![match_toks(t)]
        } else if is_id(t) {
            if places.iter().any(|(pid, _)| pid == t) {
                return Some(t.to_string());
            }
            vec![match_toks(slug_of(t)), match_toks(t)]
        } else if i > 0 && strip_punct(ws[i - 1]) == "location" && is_slug(t) {
            vec![match_toks(t)]
        } else {
            continue;
        };
        for (pid, _, st, it) in &info {
            if forms.iter().any(|f| !f.is_empty() && (f == st || f == it)) {
                return Some(pid.to_string());
            }
        }
    }

    let ok = |nd: &[String]| joined_len(nd) >= 3 && !nd.iter().all(|t| digits(t));
    let tt = match_toks(&text);
    for rule in [2, 3, 4] {
        // 2-4. a place name in the text
        let mut best: Option<&str> = None;
        let mut best_key = (0usize, 0usize);
        for (pid, lt, st, it) in &info {
            for nd in [lt, st, it] {
                let key = (nd.len(), joined_len(nd));
                if !ok(nd) || key <= best_key {
                    continue;
                }
                let hit = if rule == 4 {
                    nd.len() >= 2 && nd.iter().all(|t| tt.contains(t))
                } else {
                    run_in(&tt, nd, rule == 3)
                };
                if hit {
                    best = Some(pid);
                    best_key = key;
                }
            }
        }
        if best.is_some() {
            return best.map(str::to_string);
        }
    }

    // 5. the text inside a place name
    let mut clause = position_text;
    for key in ["location=", "location:"] {
        if let Some(p) = clause.find(key) {
            clause = &clause[p + key.len()..];
            break;
        }
    }
    clause = clause.trim_start_matches([' ', '{']);
    if let Some(i) = clause.find([',', ';', '.', '[', '(', '}']) {
        clause = &clause[..i];
    }
    let ct = match_toks(clause.rsplit('=').next().unwrap_or(""));
    let mut best: Option<(&str, usize)> = None;
    if ok(&ct) && joined_len(&ct) >= 4 {
        for (pid, lt, st, _) in &info {
            for hay in [lt, st] {
                if run_in(hay, &ct, false) && best.map_or(true, |(_, n)| hay.len() < n) {
                    best = Some((pid, hay.len()));
                }
            }
        }
    }
    best.map(|b| b.0.to_string())
}

pub(crate) fn slug_of(id: &str) -> &str {
    id.split_once(':').map(|(_, s)| s).unwrap_or(id)
}

fn title(slug: &str) -> String {
    slug.replace('_', "-").split('-').filter(|w| !w.is_empty())
        .map(|w| {
            let mut c = w.chars();
            let f = c.next().map(|x| x.to_ascii_uppercase()).unwrap_or(' ');
            format!("{f}{}", c.as_str())
        })
        .collect::<Vec<_>>().join(" ")
}

/// Display name = text before the first ',' or ';'.
fn cut(name: &str) -> String {
    match name.find([',', ';']) {
        Some(i) => name[..i].trim().to_string(),
        None => name.trim().to_string(),
    }
}

fn joined_len(t: &[String]) -> usize {
    t.iter().map(|w| w.len()).sum()
}

// ----------------------------- md entries -----------------------------

type Fields = Vec<(String, String)>;

fn fget<'a>(f: &'a Fields, key: &str) -> &'a str {
    f.iter().find(|(k, _)| k == key).map(|(_, v)| v.as_str()).unwrap_or("")
}

/// First non-empty of several fields ("" when none).
fn fany<'a>(f: &'a Fields, keys: &[&str]) -> &'a str {
    keys.iter().map(|k| fget(f, k)).find(|v| !v.is_empty()).unwrap_or("")
}

pub(crate) struct Entry {
    pub id: String,
    pub fields: Fields,
    desc: String,
    indent: i64, // -1 for table rows
    heading: String,
}

fn flush(block: &mut Vec<&str>, heading: &str, out: &mut Vec<Entry>) {
    for d in parse_tables(&block.join("\n")) {
        let mut fields: Fields = Vec::new();
        for (k, v) in d.pairs() {
            match fields.iter_mut().find(|(ek, _)| ek == k) {
                Some(e) => e.1 = v.clone(), // duplicate header: last value, first position
                None => fields.push((k.clone(), v.clone())),
            }
        }
        let id = fget(&fields, "id").trim_matches(['`', '*']).to_string();
        if is_id(&id) {
            out.push(Entry { id, fields, desc: String::new(), indent: -1, heading: heading.to_string() });
        }
    }
    block.clear();
}

/// Every id-keyed entry of a GAZETTEER/FACTIONS file, in file order, from BOTH shapes:
/// table rows with an `id` column, and `- prefix:slug — text | key: value | ...` bullets.
pub(crate) fn entries(text: &str) -> Vec<Entry> {
    let mut out: Vec<Entry> = Vec::new();
    let mut heading = String::new();
    let mut block: Vec<&str> = Vec::new();
    for raw in text.split('\n') {
        let line = raw.strip_suffix('\r').unwrap_or(raw);
        let s = line.trim();
        if s.starts_with('|') {
            block.push(line);
            continue;
        }
        if !block.is_empty() {
            flush(&mut block, &heading, &mut out);
        }
        if s.starts_with('#') {
            heading = s.trim_start_matches('#').trim().to_string();
            continue;
        }
        if !(s.starts_with("- ") || s.starts_with("* ")) {
            continue;
        }
        let rest = s[2..].trim();
        let tok = match ws_split(rest).first() {
            Some(t) => *t,
            None => continue,
        };
        let id = tok.trim_matches(['`', '*']);
        if !is_id(id) {
            continue;
        }
        let segs: Vec<&str> = rest[tok.len()..].split('|').collect();
        let mut fields: Fields = Vec::new();
        for seg in &segs[1..] {
            let p = match seg.find(':') {
                Some(p) if p >= 1 => p,
                _ => continue,
            };
            let k = seg[..p].trim();
            let ok = !k.is_empty() && k.len() <= 24
                && k.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'_' || c == b' ' || c == b'-');
            let k = k.to_ascii_lowercase();
            if ok && !fields.iter().any(|(ek, _)| *ek == k) {
                fields.push((k, seg[p + 1..].trim().to_string()));
            }
        }
        out.push(Entry {
            id: id.to_string(),
            fields,
            desc: segs[0].trim().trim_start_matches(['—', '–', '-', ':', ' ']).trim().to_string(),
            indent: (line.len() - line.trim_start_matches([' ', '\t']).len()) as i64,
            heading: heading.clone(),
        });
    }
    if !block.is_empty() {
        flush(&mut block, &heading, &mut out);
    }
    out
}

/// First-wins field map of a card/file: `key: value` lines, then field|value table rows.
/// Empty values never shadow a later one.
pub(crate) fn fields_of(text: &str) -> Fields {
    let mut m: Fields = Vec::new();
    for (k, v) in colon_fields(text) {
        if !v.is_empty() && !m.iter().any(|(ek, _)| *ek == k) {
            m.push((k, v));
        }
    }
    for d in parse_tables(text) {
        let k = d.pick(KEY).unwrap_or("").to_lowercase();
        let v = d.pick(VALUE).unwrap_or("");
        if !k.is_empty() && !v.is_empty() && !m.iter().any(|(ek, _)| *ek == k) {
            m.push((k, v.to_string()));
        }
    }
    m
}

/// (heading, body) for each `## ` section.
pub(crate) fn split_sections(text: &str) -> Vec<(String, String)> {
    let mut out = Vec::new();
    let mut head: Option<String> = None;
    let mut body: Vec<&str> = Vec::new();
    for raw in text.split('\n') {
        let line = raw.strip_suffix('\r').unwrap_or(raw);
        if let Some(h) = line.strip_prefix("## ") {
            if let Some(hd) = head.take() {
                out.push((hd, body.join("\n")));
            }
            head = Some(h.trim().to_string());
            body.clear();
        } else if head.is_some() {
            body.push(line);
        }
    }
    if let Some(hd) = head {
        out.push((hd, body.join("\n")));
    }
    out
}

fn file_names(dir: &Path) -> Vec<String> {
    let mut v: Vec<String> = crate::core::store::list(dir).into_iter().filter(|e| !e.1).map(|e| e.0).collect();
    v.sort();
    v
}

/// NPC card files, repo-relative: NPCS.md, NPCS_*.md, NPCS/*.md (sorted within each group).
pub(crate) fn npc_files(game_dir: &Path) -> Vec<String> {
    let mut out = Vec::new();
    if crate::core::store::is_file(&game_dir.join("NPCS.md")) {
        out.push("NPCS.md".to_string());
    }
    out.extend(file_names(game_dir).into_iter().filter(|n| n.starts_with("NPCS_") && n.ends_with(".md")));
    out.extend(file_names(&game_dir.join("NPCS")).into_iter()
        .filter(|n| n.ends_with(".md")).map(|n| format!("NPCS/{n}")));
    out
}

fn card_id(head: &str) -> Option<&str> {
    ws_split(head).first().copied().filter(|p| p.starts_with("npc:") && is_id(p))
}

/// Ids of `## npc:` cards with no look — the validator's NPC check.
pub(crate) fn card_ids_without_look(text: &str) -> Vec<String> {
    split_sections(text).iter()
        .filter_map(|(head, body)| {
            card_id(head).filter(|_| fget(&fields_of(body), "look").is_empty()).map(str::to_string)
        })
        .collect()
}

// ----------------------------- place kind -----------------------------

fn vote(ts: &[String]) -> Option<&'static str> {
    let kw = &tables().kw;
    let mut tally: Vec<(&'static str, usize, usize)> = Vec::new(); // kind, count, first index
    for (i, t) in ts.iter().enumerate() {
        if let Some(k) = kw.get(t.as_str()) {
            match tally.iter_mut().find(|(ek, _, _)| ek == k) {
                Some(e) => e.1 += 1,
                None => tally.push((k, 1, i)),
            }
        }
    }
    // most hits; ties go to the kind seen first
    tally.into_iter().max_by(|a, b| a.1.cmp(&b.1).then(b.2.cmp(&a.2))).map(|e| e.0)
}

/// place_kind for a place with no `kind:`. Order: id prefix, the name's head noun (word before
/// 'of', else the last word), keyword vote over the description, vote over the name.
/// ponytail: keyword heuristic, misses are NULL; the real fix is the GM writing kind:.
pub(crate) fn infer_kind(pid: &str, label: &str, prose: &str) -> Option<&'static str> {
    let kw = &tables().kw;
    let pre = pid.split(':').next().unwrap_or("");
    if let Some(k) = kw.get(pre) {
        return Some(k);
    }
    let nt: Vec<String> = toks(label).into_iter()
        .filter(|t| !t.bytes().all(|c| c.is_ascii_digit())).collect();
    if let Some(last) = nt.last() {
        let head = match nt.iter().position(|t| t == "of") {
            Some(i) if i > 0 => &nt[i - 1],
            _ => last,
        };
        if let Some(k) = kw.get(head.as_str()) {
            return Some(k);
        }
    }
    vote(&toks(&clean(prose))).or_else(|| vote(&nt))
}

pub(crate) fn explicit_kind(value: &str) -> Option<&'static str> {
    let t = toks(&clean(value));
    let first = t.first()?;
    Some(tables().kinds.iter().copied().find(|k| k == first).unwrap_or("other"))
}

// ----------------------------- derivation -----------------------------

#[derive(Debug, Clone, PartialEq, Eq)]
pub(crate) struct Look {
    pub id: String,
    pub kind: String,
    pub place_kind: Option<String>,
    pub words: String,
    pub faction: Option<String>,
    pub parent: Option<String>,
    pub label: Option<String>,
    pub src: String,
    pub file: String,
    pub text: String,
}

/// looks.text: the RAW source of `words` for the art kits (negators and repeats kept).
/// Each fragment clean()ed (provenance, ids, @tokens out), empty ones dropped, joined by LF.
pub(crate) fn raw_text(frags: &[&str]) -> String {
    frags.iter().map(|f| clean(f)).filter(|c| !c.is_empty()).collect::<Vec<_>>().join("\n")
}

/// prose = the fragments the words come from, in that order.
fn row(id: &str, kind: &str, place_kind: Option<&str>, look: &str, prose: &[&str],
       faction: Option<String>, parent: Option<String>, label: Option<String>, file: &str) -> Look {
    let mut w = words(look);
    let mut src = "look";
    let mut text = raw_text(&[look]);
    if w.is_empty() {
        w = words(&prose.join(" "));
        src = "prose";
        text = raw_text(prose);
    }
    Look {
        id: id.to_string(), kind: kind.to_string(), place_kind: place_kind.map(str::to_string),
        words: w, faction, parent, label, src: src.to_string(), file: file.to_string(), text,
    }
}

/// = npc/vocab.json `about`: who a person is, never drawn
const WHO: [&str; 4] = ["pronouns", "gender", "identity", "expression"];

/// A person's looks.text + its `pronouns:` / `gender:` / `identity:` / `expression:` lines (cleaned):
/// the NPC kit reads who the person is from them (no seeded beard on a woman) and never draws them.
fn who(mut r: Look, f: &Fields) -> Look {
    for k in WHO {
        let c = clean(fget(f, k));
        if !c.is_empty() {
            if !r.text.is_empty() { r.text.push('\n'); }
            r.text += &format!("{k}: {c}");
        }
    }
    r
}

struct Place {
    row: Look,
    owner: String,
}

fn derive_places(text: &str, file: &str) -> Vec<Place> {
    let ents: Vec<Entry> = entries(text).into_iter()
        .filter(|e| !e.id.starts_with("npc:"))
        .filter(|e| file != "WORLD.md" || PLACE_PRE.contains(&e.id.split(':').next().unwrap_or("")))
        .collect();
    let ids: Vec<&str> = ents.iter().map(|e| e.id.as_str()).collect();
    let mut out = Vec::new();
    let mut stack: Vec<(i64, &str)> = Vec::new();
    let mut prev_heading: Option<&str> = None;
    for e in &ents {
        let f = &e.fields;
        if e.indent < 0 || prev_heading != Some(e.heading.as_str()) {
            stack.clear();
        }
        prev_heading = Some(e.heading.as_str());
        let mut label = cut(fany(f, &["place", "name"]));
        if label.is_empty() {
            label = title(slug_of(&e.id));
        }
        let frags: Vec<&str> = if e.indent < 0 {
            f.iter()
                .filter(|(k, v)| !PLACE_SKIP.contains(&k.as_str()) && !v.is_empty()
                    && first_id(v).as_deref() != Some(v.trim()))
                .map(|(_, v)| v.as_str()).collect()
        } else {
            vec![e.desc.as_str()]
        };
        let prose = frags.join(" ");
        let mut parent: Option<String> = None;
        for col in PARENT_COLS {
            let v = fget(f, col);
            if v.is_empty() {
                continue;
            }
            parent = first_id(v);
            if parent.is_none() {
                let key = toks(&clean(v)).join("-");
                parent = ids.iter().find(|i| slug_of(i) == key).map(|i| i.to_string());
            }
            if parent.is_some() {
                break;
            }
        }
        if e.indent >= 0 {
            while stack.last().map_or(false, |(ind, _)| *ind >= e.indent) {
                stack.pop();
            }
            if parent.is_none() {
                parent = stack.last().map(|(_, id)| id.to_string());
            }
            stack.push((e.indent, e.id.as_str()));
        }
        if parent.is_none() {
            // nesting by heading: "## Larkspur districts and sites" -> city:larkspur
            let ht = toks(&e.heading);
            let mut best = 0;
            for c in &ids {
                let ct = toks(slug_of(c));
                if *c != e.id && ct.len() > best && joined_len(&ct) >= 3 && seq_in(&ht, &ct).is_some() {
                    parent = Some(c.to_string());
                    best = ct.len();
                }
            }
        }
        if parent.as_deref() == Some(e.id.as_str()) {
            parent = None;
        }
        let kind = explicit_kind(fget(f, "kind")).or_else(|| infer_kind(&e.id, &label, &prose));
        out.push(Place {
            row: row(&e.id, "place", kind, fget(f, "look"), &frags, None, parent, Some(label), file),
            owner: fget(f, "owner").to_string(),
        });
    }
    out
}

/// A NAME-ONLY gazetteer (no ids): every heading of level 2+ and every `- **Name:** text` bullet
/// is a place with the synthesized id `loc:<toks(name) joined by '-'>`. The ids live in the DB
/// only; the save is never written. Parent = the enclosing heading's place. A heading's prose =
/// the plain lines under it (tables and bold bullets excluded); a repeated name adds its lines
/// to the first one. Used only when the file has no id-keyed place.
fn derive_named_places(text: &str, file: &str) -> Vec<Place> {
    struct N { id: String, label: String, parent: Option<String>, frags: Vec<String> }
    fn add(rows: &mut Vec<N>, stack: &[(usize, String)], name: &str, frags: Vec<String>) -> Option<usize> {
        let label = clean(name).trim().trim_end_matches(':').trim().to_string();
        let slug = toks(&label).join("-");
        if slug.is_empty() {
            return None;
        }
        let id = format!("loc:{slug}");
        let at = match rows.iter().position(|r| r.id == id) {
            Some(i) => i,
            None => {
                let parent = stack.last().map(|(_, p)| p.clone()).filter(|p| *p != id);
                rows.push(N { id, label, parent, frags: Vec::new() });
                rows.len() - 1
            }
        };
        rows[at].frags.extend(frags);
        Some(at)
    }
    let mut rows: Vec<N> = Vec::new();
    let mut stack: Vec<(usize, String)> = Vec::new();
    let mut cur: Option<usize> = None;
    for raw in text.split('\n') {
        let s = raw.trim();
        if s.starts_with('#') {
            let name = s.trim_start_matches('#');
            let level = s.len() - name.len();
            while stack.last().map_or(false, |(l, _)| *l >= level) {
                stack.pop();
            }
            cur = if level >= 2 { add(&mut rows, &stack, name, Vec::new()) } else { None };
            if let Some(i) = cur {
                stack.push((level, rows[i].id.clone()));
            }
            continue;
        }
        if s.is_empty() || s.starts_with('|') {
            continue;
        }
        if s.starts_with("- ") || s.starts_with("* ") {
            let rest = s[2..].trim();
            if rest.starts_with("**") {
                if let Some(end) = rest[2..].find("**").map(|e| e + 2).filter(|e| *e > 2) {
                    let desc = rest[end + 2..].trim_start_matches([' ', ':', '\u{2014}', '\u{2013}', '-']).trim();
                    add(&mut rows, &stack, &rest[2..end], vec![desc.to_string()]);
                    continue;
                }
            }
        }
        if let Some(i) = cur {
            rows[i].frags.push(s.to_string());
        }
    }
    rows.into_iter().map(|r| {
        let frags: Vec<&str> = r.frags.iter().map(String::as_str).collect();
        let kind = infer_kind(&r.id, &r.label, &frags.join(" "));
        Place { row: row(&r.id, "place", kind, "", &frags, None, r.parent, Some(r.label), file), owner: String::new() }
    }).collect()
}

struct Faction {
    row: Look,
    seat: String,
    leader: Option<String>,
}

fn derive_factions(text: &str, file: &str) -> Vec<Faction> {
    let mut out = Vec::new();
    for e in entries(text) {
        if e.id.starts_with("npc:") {
            continue;
        }
        let f = &e.fields;
        let raw = fany(f, &["organization", "name", "faction"]);
        let mut label = cut(raw);
        if label.is_empty() {
            label = title(slug_of(&e.id));
        }
        let mut parts: Vec<&str> = vec![raw];
        parts.extend(f.iter().filter(|(k, _)| k.contains("function") || k.contains("description"))
            .map(|(_, v)| v.as_str()));
        parts.push(&e.desc);
        out.push(Faction {
            row: row(&e.id, "faction", None, fget(f, "look"), &parts, None, None, Some(label), file),
            seat: fget(f, "seat").to_string(),
            leader: first_id(fany(f, &["leader", "head"])),
        });
    }
    out
}

/// A faction/place named by id, by slug, or by its label -> the id of a known row.
fn name_to_id(value: &str, rows: &[&Look]) -> Option<String> {
    let mut value = value.to_string();
    if let Some(t) = first_id(&value) {
        if rows.iter().any(|r| r.id == t) {
            return Some(t);
        }
        value = slug_of(&t).to_string();
    }
    let vt = toks(&clean(&value));
    if vt.is_empty() {
        return None;
    }
    rows.iter()
        .find(|r| toks(slug_of(&r.id)) == vt || toks(r.label.as_deref().unwrap_or("")) == vt)
        .map(|r| r.id.clone())
}

/// Faction named in an identity line (after the person's name).
/// ponytail: text heuristic for old saves; `faction:` on the card is the real answer.
fn membership(rest: &str, factions: &[&Look]) -> Option<String> {
    for w in ws_split(rest) {
        // an id token: guild:afterlight, house:merrow
        let t = strip_punct(w);
        if is_id(t) && !PLACE_PRE.contains(&t.split(':').next().unwrap_or("")) && !t.starts_with("npc:") {
            if let Some(r) = factions.iter().find(|r| r.id == t || slug_of(&r.id) == slug_of(t)) {
                return Some(r.id.clone());
            }
        }
    }
    let rt = toks(&clean(rest));
    let mut best: Option<(&str, usize, usize)> = None; // id, at, needle len
    for r in factions {
        // the organization's name in prose
        let nd = toks(r.label.as_deref().unwrap_or(""));
        if joined_len(&nd) < 3 {
            continue;
        }
        let at = match seq_in(&rt, &nd) {
            Some(at) if !(at > 0 && NEG.contains(&rt[at - 1].as_str())) => at,
            _ => continue,
        };
        if best.map_or(true, |(_, b_at, b_len)| at < b_at || (at == b_at && nd.len() > b_len)) {
            best = Some((&r.id, at, nd.len()));
        }
    }
    best.map(|b| b.0.to_string())
}

fn after_name(identity: &str) -> &str {
    identity.find([',', ';']).map(|i| &identity[i + 1..]).unwrap_or("")
}

fn starts_ci(s: &str, prefix: &str) -> bool {
    s.len() >= prefix.len() && s.as_bytes()[..prefix.len()].eq_ignore_ascii_case(prefix.as_bytes())
}

/// First paragraph under the `# <section>` heading (any level), skipping a `look:` line.
fn first_para(text: &str, section: &str) -> String {
    let mut on = false;
    let mut got: Vec<&str> = Vec::new();
    for raw in text.split('\n') {
        let s = raw.trim();
        if s.starts_with('#') {
            if on {
                break;
            }
            on = s.trim_start_matches('#').trim().eq_ignore_ascii_case(section);
            continue;
        }
        if !on {
            continue;
        }
        if s.is_empty() {
            if !got.is_empty() {
                break;
            }
            continue;
        }
        if starts_ci(s, "look:") {
            continue;
        }
        got.push(s);
    }
    got.join(" ")
}

pub(crate) fn source_files(game_dir: &Path) -> Vec<String> {
    let mut out: Vec<String> = ["CAMPAIGN.md", "CHARACTER.md"].iter().chain(PLACE_FILES).chain(&[crate::world::world::DOC, "FACTIONS.md"])
        .filter(|n| crate::core::store::is_file(&game_dir.join(n))).map(|n| n.to_string()).collect();
    out.extend(npc_files(game_dir));
    out
}

/// Changes when any looks source file or any data table changes -> looks are re-derived.
pub(crate) fn fingerprint(game_dir: &Path) -> String {
    let mut h = Sha256::new();
    for txt in [STOP_TXT, KINDS_TXT, FOLD_TXT] {
        for ln in lines(txt) {
            h.update(ln.as_bytes());
            h.update(b"\n");
        }
    }
    for rel in source_files(game_dir) {
        let data = match crate::core::store::read(&game_dir.join(&rel)) {
            Ok(d) => d,
            Err(_) => continue,
        };
        h.update(rel.as_bytes());
        h.update(b"\0");
        h.update(hex::encode(Sha256::digest(&data)).as_bytes());
        h.update(b"\n");
    }
    hex::encode(h.finalize())
}

struct Card {
    id: String,
    f: Fields,
    identity: String,
    label: String,
    file: String,
}

/// Every looks row for a save, unique by id (first wins: world, hero, places, factions, npcs),
/// sorted by id. Cross-file links (seat -> owner, membership) are resolved here.
pub(crate) fn derive_all(game_dir: &Path) -> Vec<Look> {
    let mut head_rows: Vec<Look> = Vec::new();

    if let Some(camp) = read(&game_dir.join("CAMPAIGN.md")) {
        let f = fields_of(&camp);
        let prose = [fget(&f, "setting"), fget(&f, "genre")];
        head_rows.push(row("world", "world", None, fget(&f, "look"), &prose, None, None, None, "CAMPAIGN.md"));
    }
    if let Some(ch) = read(&game_dir.join("CHARACTER.md")) {
        let f = fields_of(&ch);
        let name = fget(&f, "name").trim();
        head_rows.push(who(row("@protagonist", "hero", None, fget(&f, "look"), &[&first_para(&ch, "appearance")],
                               None, None, (!name.is_empty()).then(|| name.to_string()), "CHARACTER.md"), &f));
    }

    let mut places: Vec<Place> = Vec::new();
    let mut named: Vec<Place> = Vec::new();
    for name in PLACE_FILES {
        let text = read(&game_dir.join(name)).unwrap_or_default();
        let got = derive_places(&text, name);
        if *name == "GAZETTEER.md" && got.is_empty() {
            named = derive_named_places(&text, name);
        }
        for pr in got {
            if !places.iter().any(|p| p.row.id == pr.row.id) {
                places.push(pr);
            }
        }
    }
    let mut seen: Vec<String> = places.iter().map(|p| p.row.id.clone()).collect();
    // name-only gazetteer: a real id with the same slug wins (first in file order); parents follow
    let real: Vec<String> = places.iter().map(|p| p.row.id.clone()).collect();
    let real_of = |slug: &str| real.iter().find(|i| slug_of(i) == slug).cloned();
    for mut pr in named {
        if let Some(p) = pr.row.parent.as_deref().and_then(|p| real_of(slug_of(p))) {
            pr.row.parent = Some(p);
        }
        if real_of(slug_of(&pr.row.id)).is_none() {
            places.push(pr);
        }
    }
    // era-world.md: the code-kept world tree (WORLDTREE.md Places table); ids the GM's place files list win
    for p in crate::world::world::parse(&read(&game_dir.join(crate::world::world::DOC)).unwrap_or_default()).places {
        if p.len() < 6 || !is_id(&p[0]) || seen.contains(&p[0]) {
            continue;
        }
        seen.push(p[0].clone());
        let kind = explicit_kind(&p[2]).or_else(|| infer_kind(&p[0], &p[4], &format!("{} {}", p[2], p[5])));
        let label = Some(cut(&p[4])).filter(|x| !x.is_empty()).unwrap_or_else(|| title(slug_of(&p[0])));
        let parent = Some(p[3].clone()).filter(|x| !x.is_empty());
        places.push(Place { row: row(&p[0], "place", kind, "", &[p[2].as_str(), p[5].as_str()], None, parent, Some(label), crate::world::world::DOC),
                            owner: String::new() });
    }
    let mut factions = derive_factions(&read(&game_dir.join("FACTIONS.md")).unwrap_or_default(), "FACTIONS.md");

    let mut seated: Vec<(String, Vec<String>)> = Vec::new();
    {
        let prow: Vec<&Look> = places.iter().map(|p| &p.row).collect();
        for fr in factions.iter_mut() {
            let seat = name_to_id(&fr.seat, &prow);
            if let Some(s) = &seat {
                match seated.iter_mut().find(|(k, _)| k == s) {
                    Some(e) => e.1.push(fr.row.id.clone()),
                    None => seated.push((s.clone(), vec![fr.row.id.clone()])),
                }
            }
            fr.row.parent = seat;
        }
    }
    let frow: Vec<&Look> = factions.iter().map(|f| &f.row).collect();
    for pr in places.iter_mut() {
        // explicit owner wins; else the ONE faction seated here (2+ seats = shared ground, no owner)
        if !pr.owner.is_empty() {
            pr.row.faction = name_to_id(&pr.owner, &frow).or_else(|| first_id(&pr.owner));
        }
        if pr.row.faction.is_none() {
            if let Some((_, v)) = seated.iter().find(|(k, _)| *k == pr.row.id) {
                if v.len() == 1 {
                    pr.row.faction = Some(v[0].clone());
                }
            }
        }
    }

    let mut leader_of: Vec<(&str, &str)> = Vec::new();
    for fr in &factions {
        if let Some(ld) = &fr.leader {
            if !leader_of.iter().any(|(k, _)| k == ld) {
                leader_of.push((ld, &fr.row.id));
            }
        }
    }

    let mut cards: Vec<Card> = Vec::new();
    let mut loose: Vec<(String, String)> = Vec::new(); // Appearance: lines outside any card
    for rel in npc_files(game_dir) {
        for (head, body) in split_sections(&read(&game_dir.join(&rel)).unwrap_or_default()) {
            let f = fields_of(&body);
            if let Some(id) = card_id(&head) {
                let identity = fget(&f, "identity").to_string();
                let mut label = cut(&clean(&identity));
                if label.is_empty() {
                    label = title(slug_of(id));
                }
                cards.push(Card { id: id.to_string(), f, identity, label, file: rel.clone() });
            } else if !fget(&f, "appearance").is_empty() {
                loose.push((head, fget(&f, "appearance").to_string()));
            }
        }
    }
    let label_toks: Vec<Vec<String>> = cards.iter().map(|c| toks(&c.label)).collect();
    let first_n = |tok: &str| label_toks.iter().filter(|lt| lt.first().map_or(false, |t| t == tok)).count();
    let mut extra: Vec<(&str, &str)> = Vec::new();
    for (head, text) in &loose {
        // "## Nella: ..." -> npc:nella-saye
        let ht = toks(head);
        let mut owner: Option<&str> = None;
        let mut best = 0;
        for (c, lt) in cards.iter().zip(&label_toks) {
            if lt.len() > best && seq_in(&ht, lt).is_some() {
                owner = Some(&c.id);
                best = lt.len();
            }
        }
        if owner.is_none() {
            owner = cards.iter().zip(&label_toks)
                .find(|(_, lt)| lt.first().map_or(false, |t| t.len() >= 3 && first_n(t) == 1 && ht.contains(t)))
                .map(|(c, _)| c.id.as_str());
        }
        if let Some(o) = owner {
            if !extra.iter().any(|(k, _)| *k == o) {
                extra.push((o, text));
            }
        }
    }
    let mut npc_rows: Vec<Look> = Vec::new();
    for c in &cards {
        let rest = after_name(&c.identity);
        let fac_field = fget(&c.f, "faction");
        let fac = if !fac_field.is_empty() {
            name_to_id(fac_field, &frow).or_else(|| first_id(fac_field))
        } else {
            leader_of.iter().find(|(k, _)| *k == c.id).map(|(_, v)| v.to_string())
                .or_else(|| membership(rest, &frow))
        };
        let own = fget(&c.f, "appearance");
        let prose = if !own.is_empty() {
            own
        } else {
            extra.iter().find(|(k, _)| *k == c.id).map(|(_, v)| *v).filter(|v| !v.is_empty()).unwrap_or(rest)
        };
        npc_rows.push(who(row(&c.id, "npc", None, fget(&c.f, "look"), &[prose], fac, None,
                              Some(c.label.clone()), &c.file), &c.f));
    }

    let mut out: Vec<Look> = Vec::new();
    let all = head_rows.into_iter()
        .chain(places.iter().map(|p| p.row.clone()))
        .chain(factions.iter().map(|f| f.row.clone()))
        .chain(npc_rows);
    for r in all {
        if !out.iter().any(|e| e.id == r.id) {
            out.push(r);
        }
    }
    out.sort_by(|a, b| a.id.cmp(&b.id));
    out
}

// ===========================================================================
// tests (mirror python/rpgtui/art/looks.py demo())
// ===========================================================================
#[cfg(test)]
pub(crate) mod tests {
    use super::*;
    use std::path::PathBuf;
    use std::sync::atomic::{AtomicU32, Ordering};

    fn tmp() -> PathBuf {
        static N: AtomicU32 = AtomicU32::new(0);
        let n = N.fetch_add(1, Ordering::SeqCst);
        let p = std::env::temp_dir().join(format!("rpg-looks-{}-{}", std::process::id(), n));
        let _ = std::fs::remove_dir_all(&p);
        std::fs::create_dir_all(&p).unwrap();
        p
    }

    /// The fixture the Python and Rust tests share (python/rpgtui/art/looks.py seed_demo).
    pub(crate) fn seed(g: &Path) {
        let w = |name: &str, body: &str| std::fs::write(g.join(name), body).unwrap();
        w("CAMPAIGN.md", "| field | value |\n|---|---|\n| genre | canal noir |\n| setting | A foggy port city |\n");
        w("CHARACTER.md", "| field | value |\n|---|---|\n| name | Vess Oren |\n\n## Appearance\n\
look: black braid, scarred cheek, oilskin coat\n\nTall and tired.\n");
        w("GAZETTEER.md", "# GAZETTEER\n\
- country:valdmark — northern kingdom, rival of Ostmark [T0000]\n  \
- city:greyhold — capital, seat of house:varn | kind: city | look: grey granite walls, slate roofs [T0000]\n    \
- loc:tankard — The Gilded Tankard, a smoky alehouse | owner: house:renn [T0000]\n");
        w("FACTIONS.md", "# FACTIONS\n\
- house:varn | rank: Duke (major) | seat: greyhold | head: npc:duke-aldric | look: grey long coats, silver crane emblem [T0000]\n\
- house:renn | rank: Baron (minor) | seat: fenwick | head: npc:baron-tove [T0000]\n");
        w("NPCS.md", "# NPCS\n## npc:duke-aldric  [T0000]\n\
identity: Duke Aldric Varn, 54, lord of Greyhold, house:varn\n\
look: iron-grey beard, heavy fur mantle, signet ring\nfaction: house:varn\n\n\
## npc:mira  [T0000]\nidentity: Mira Holt, 30, former Renn courier, now Varn scout\n\n\
## Mira: notes [T0003]\nAppearance: red scarf, freckles.\n");
    }

    #[test]
    fn tokenizer() {
        assert_eq!(tokenize("Café-fog, the ELECTRIC trams; of ab"), ["cafe", "fog", "electric", "trams"]);
        assert_eq!(toks("Straße déjà"), ["strasse", "deja"]);
        assert_eq!(toks("e\u{301}a"), ["ea"]);
        assert_eq!(words("grey long coats, silver crane emblem [T0000] loc:x grey"),
                   "grey long coats silver crane emblem");
        assert!(is_id("npc:duke-aldric") && !is_id("06:12") && !is_id("Appearance:"));
    }

    #[test]
    fn kind_inference() {
        assert_eq!(infer_kind("loc:a", "Temple of Ash", ""), Some("temple"));
        assert_eq!(infer_kind("loc:a", "Harbor General", "Emergency wards and rehabilitation"), Some("hospital"));
        assert_eq!(infer_kind("city:x", "X", "a tavern"), Some("city"));
        assert_eq!(infer_kind("loc:a", "The Gilded Tankard", "nothing telling"), None);
        assert_eq!(explicit_kind("Tavern"), Some("tavern"));
        assert_eq!(explicit_kind("spaceport"), Some("other"));
        assert!(kinds().contains(&"snowfield") && kinds().last() == Some(&"other"));
    }

    /// Real STATE positions of every test save (+ a few synthetic) -> place. The cases file is
    /// the one python -m rpgtui.art.looks reads, so both resolvers answer the same on all of them.
    #[test]
    fn resolve_positions() {
        let mut places: Vec<(String, String)> = Vec::new();
        let (mut n, mut hit) = (0, 0);
        for ln in include_str!("../../../python/rpgtui/data/position_cases.txt").split('\n') {
            let f: Vec<&str> = ln.split('\t').collect();
            if ln.starts_with("== ") {
                places.clear();
            } else if f[0] == "place" {
                places.push((f[1].to_string(), f[2].to_string()));
            } else if f[0] == "case" {
                places.sort();
                let got = resolve_place(&places, f[2]).unwrap_or_else(|| "-".to_string());
                assert_eq!(got, f[1], "position {:?}", f[2]);
                n += 1;
                hit += (got != "-") as i32;
            }
        }
        assert!(n >= 29 && hit >= 14, "{hit}/{n}");
        assert_eq!(match_toks("Nella's Room 007, the 0"), ["nella", "room", "7", "0"]);
    }

    /// Name-only gazetteer: the same text and rows as python/rpgtui/art/looks.py NAMED_DEMO / NAMED_WANT.
    #[test]
    fn named_places() {
        let text = "# GAZETTEER\n\n## The Aetherian Continent [T1491]\nOld trade roads, no single kingdom. [T1491]\n\n\
                    ### Kingdom of Astrelia [T0000; clarified T1491]\nCentral kingdom.\n- a plain bullet\n\n\
                    ## Kingdom of Astrelia [T0000]\nNo hat, no crown: white-stone walls.\n\n\
                    ### Caelan's Hidden Practice Facility [T0218]\n| a | b |\n\n\
                    - **Veyr March:** storm-walled eastern territory; seat at Blackglass Keep. [T0000]\n\
                    * **Temple of Ash** \u{2014} grey shrine\n- **:** nothing\n";
        let got = derive_named_places(text, "GAZETTEER.md");
        let got: Vec<(&str, &str, Option<&str>, Option<&str>, &str)> = got.iter()
            .map(|p| (p.row.id.as_str(), p.row.label.as_deref().unwrap(), p.row.parent.as_deref(),
                      p.row.place_kind.as_deref(), p.row.text.as_str()))
            .collect();
        assert_eq!(got, [
            ("loc:the-aetherian-continent", "The Aetherian Continent", None, Some("street"),
             "Old trade roads, no single kingdom."),
            ("loc:kingdom-of-astrelia", "Kingdom of Astrelia", Some("loc:the-aetherian-continent"), Some("country"),
             "Central kingdom.\n- a plain bullet\nNo hat, no crown: white-stone walls."),
            ("loc:caelan-s-hidden-practice-facility", "Caelan's Hidden Practice Facility",
             Some("loc:kingdom-of-astrelia"), None, ""),
            ("loc:veyr-march", "Veyr March", Some("loc:caelan-s-hidden-practice-facility"), None,
             "storm-walled eastern territory; seat at Blackglass Keep."),
            ("loc:temple-of-ash", "Temple of Ash", Some("loc:caelan-s-hidden-practice-facility"), Some("temple"),
             "grey shrine"),
        ]);
    }

    #[test]
    fn derive_seed() {
        let g = tmp();
        seed(&g);
        let rows = derive_all(&g);
        let get = |id: &str| rows.iter().find(|r| r.id == id).unwrap_or_else(|| panic!("row {id}"));
        assert_eq!((get("world").src.as_str(), get("world").words.as_str()), ("prose", "foggy port city canal noir"));
        let hero = get("@protagonist");
        assert_eq!(hero.words, "black braid scarred cheek oilskin coat");
        assert_eq!((hero.label.as_deref(), hero.kind.as_str()), (Some("Vess Oren"), "hero"));
        let gh = get("city:greyhold");
        assert_eq!((gh.src.as_str(), gh.place_kind.as_deref(), gh.parent.as_deref()),
                   ("look", Some("city"), Some("country:valdmark")));
        assert_eq!(gh.words, "grey granite walls slate roofs");
        assert_eq!(gh.faction.as_deref(), Some("house:varn"), "the one faction seated here owns it");
        let tk = get("loc:tankard");
        assert_eq!((tk.parent.as_deref(), tk.faction.as_deref()), (Some("city:greyhold"), Some("house:renn")));
        assert_eq!((tk.place_kind.as_deref(), tk.src.as_str()), (Some("tavern"), "prose"));
        assert_eq!(get("country:valdmark").place_kind.as_deref(), Some("country"));
        assert_eq!((get("house:varn").parent.as_deref(), get("house:varn").src.as_str()), (Some("city:greyhold"), "look"));
        assert_eq!((get("house:renn").parent.as_deref(), get("house:renn").src.as_str()), (None, "prose"));
        let da = get("npc:duke-aldric");
        assert_eq!((da.faction.as_deref(), da.label.as_deref(), da.src.as_str()),
                   (Some("house:varn"), Some("Duke Aldric Varn"), "look"));
        let mi = get("npc:mira");
        assert_eq!((mi.words.as_str(), mi.src.as_str()), ("red scarf freckles", "prose"));
        assert_eq!(mi.faction.as_deref(), Some("house:varn"), "'former Renn' skipped, 'Varn scout' taken");
        assert_eq!(derive_all(&g), rows, "pure");
        assert_eq!((gh.text.as_str(), mi.text.as_str()), ("grey granite walls, slate roofs", "red scarf, freckles.\nidentity: Mira Holt, 30, former Renn courier, now Varn scout"));
        assert_eq!(get("world").text, "A foggy port city\ncanal noir", "prose fragments, LF-joined");
        assert_eq!(tk.text, "The Gilded Tankard, a smoky alehouse");
        assert_eq!(card_ids_without_look(&read(&g.join("NPCS.md")).unwrap()), ["npc:mira"]);
        let fp = fingerprint(&g);
        std::fs::write(g.join("FACTIONS.md"), "# FACTIONS\n").unwrap();
        assert_ne!(fingerprint(&g), fp);
    }
}
