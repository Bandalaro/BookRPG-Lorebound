//! graph.rs — deterministic knowledge/relationship graph over a campaign's Markdown save.
//! Native Rust mirror of python/rpgtui/memory/graph.py, which ports+extends the skill's
//! engine/lib/graph.mjs (build_graph/knows firewall) with the Phase 2/3 edge derivation.
//!
//! Entities are explicit id tokens (@protagonist, npc:elias-renn, tower:001, thread:x), so
//! latent edges come from deterministic id-mention extraction (hand-rolled scanner, no regex
//! dep — matching validate.rs's style) plus alias/display-name resolution. Everything is
//! byte-reproducible so the golden rebuild still holds. READ-ONLY.
//!
//! Fact ids are content-addressed with SHA-256 (sha2 is already a crate dep) so the Node,
//! Python, and Rust implementations agree on the same graph.

use crate::core::validate::{map_get, parse_tables, read, state_map, FACT, FROM, HOLDER, KLASS, TO};
use sha2::{Digest, Sha256};
use std::path::Path;

pub(crate) const KNOWN_CLASS: &[&str] =
    &["player-visible", "character-known", "actor-known", "gm-secret"];

// Entity id prefixes (longest-first for the scanner so 'location' isn't shadowed by 'loc').
const KINDS: &[&str] = &[
    "location", "region", "faction", "guild", "event", "party", "tower", "thread", "place",
    "title", "clan", "room", "area", "zone", "item", "rune", "team", "npc", "org", "god", "loc",
];
const PLACE_PREFIXES: &[&str] = &["loc", "room", "area", "zone", "place", "location", "region"];
// The PC actor aliases; every other @token is a position marker unless it aliases a known npc.
const PC: &[&str] = &["protagonist", "player"];
// common/ambiguous words a display-name alias must never be
const NAME_STOP: &[&str] =
    &["the", "and", "for", "you", "his", "her", "him", "she", "was", "are", "day", "one", "two",
      "red", "ash", "ors", "sae"];

fn is_kind(p: &str) -> bool {
    KINDS.contains(&p)
}

pub(crate) fn node_kind(id: &str) -> &'static str {
    if let Some(slug) = id.strip_prefix('@') {
        return if PC.contains(&slug) { "actor" } else { "place" };
    }
    let pre = id.split_once(':').map(|(p, _)| p).unwrap_or("");
    match pre {
        "npc" => "actor",
        "fact" => "fact",
        "turn" => "turn",
        p if PLACE_PREFIXES.contains(&p) => "place",
        p if is_kind(p) => kind_static(p),
        _ => "other",
    }
}

// return the matching &'static str for a known prefix (so node_kind can yield 'static)
fn kind_static(p: &str) -> &'static str {
    KINDS.iter().find(|k| **k == p).copied().unwrap_or("other")
}

/// Lowercase, strip leading articles (the/a/an), collapse whitespace — the lexical firewall
/// norm (port of graph.mjs normalizeQuery) and the basis of the content-addressed fact id.
/// Byte-for-byte the Python `re.sub(r"\b(the|a|an)\b", " ", s, flags=re.ASCII)` then ASCII
/// whitespace collapse + trim: an article is a whole ASCII word, so "A-2149" loses its "a"
/// (splitting on whitespace instead gave different fact ids than Python on 603 real facts).
pub(crate) fn normalize_fact(fact: &str) -> String {
    let lower = fact.to_lowercase();
    let b = lower.as_bytes();
    let mut out: Vec<u8> = Vec::with_capacity(b.len());
    let mut i = 0;
    while i < b.len() {
        if i == 0 || !is_word_byte(b[i - 1]) {
            let hit = ["the", "an", "a"].iter().find(|w| {
                b[i..].starts_with(w.as_bytes()) && b.get(i + w.len()).map_or(true, |c| !is_word_byte(*c))
            });
            if let Some(w) = hit {
                out.push(b' ');
                i += w.len();
                continue;
            }
        }
        out.push(b[i]);
        i += 1;
    }
    // only ASCII bytes were replaced, so this is still valid UTF-8
    let s = String::from_utf8(out).unwrap_or_default();
    s.split([' ', '\t', '\n', '\r', '\x0b', '\x0c']).filter(|w| !w.is_empty()).collect::<Vec<_>>().join(" ")
}

pub(crate) fn fact_id(content: &str) -> String {
    let mut h = Sha256::new();
    h.update(normalize_fact(content).as_bytes());
    let hex = hex::encode(h.finalize());
    format!("fact:{}", &hex[..12])
}

// ---------------------------------------------------------------------------
// aliases — npc ids + display names, for mention canonicalization
// ---------------------------------------------------------------------------

#[derive(Clone)]
pub(crate) struct Aliases {
    pub npc_ids: std::collections::HashSet<String>,
    /// (alias_lowercased, canonical_id), longest-first
    pub names: Vec<(String, String)>,
}

impl Aliases {
    pub fn empty() -> Self {
        Aliases { npc_ids: Default::default(), names: Vec::new() }
    }
}

/// What load_aliases reads. Twin: graph.py ALIAS_FILES.
const ALIAS_FILES: [&str; 5] = ["NPCS.md", "CHARACTER.md", "TOWERS.md", "FACTIONS.md", "LINKS.md"];

type AliasSig = Vec<Option<(f64, u64)>>;
static ALIASES: std::sync::OnceLock<std::sync::Mutex<std::collections::HashMap<std::path::PathBuf, (AliasSig, f64, Aliases)>>> =
    std::sync::OnceLock::new();

fn now_secs() -> f64 {
    std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_secs_f64()).unwrap_or(0.0)
}

/// load_aliases_uncached, cached per game dir while its source files keep their mtime + size (fts-traversal-2026-12.md
/// j: it was parsed 4x per MEMORY block). Trusted only once every source is older than the load by 2 s (racy-clean
/// rule: a same-size rewrite in the same clock tick reloads). Twin: graph.py load_aliases.
pub(crate) fn load_aliases(game_dir: &Path) -> Aliases {
    use crate::core::store::{file_len, modified};
    let sig: AliasSig = ALIAS_FILES.iter().map(|n| {
        let p = game_dir.join(n);
        let m = modified(&p)?.duration_since(std::time::UNIX_EPOCH).ok()?.as_secs_f64();
        Some((m, file_len(&p)?))
    }).collect();
    let cache = ALIASES.get_or_init(Default::default);
    if let Some((s, at, al)) = cache.lock().unwrap_or_else(|e| e.into_inner()).get(game_dir) {
        if *s == sig && sig.iter().flatten().all(|(m, _)| *m < at - 2.0) { return al.clone(); }
    }
    let at = now_secs();
    let al = load_aliases_uncached(game_dir);
    cache.lock().unwrap_or_else(|e| e.into_inner()).insert(game_dir.to_path_buf(), (sig, at, al.clone()));
    al
}

fn load_aliases_uncached(game_dir: &Path) -> Aliases {
    use std::collections::HashMap;
    let mut npc_ids = std::collections::HashSet::new();
    let mut full: HashMap<String, String> = HashMap::new();
    let mut first_count: HashMap<String, i32> = HashMap::new();
    let mut first_map: HashMap<String, String> = HashMap::new();

    let text = read(&game_dir.join("NPCS.md")).unwrap_or_default();
    // split into sections on lines starting with "## " (mirror /^##\s+/m)
    for sec in split_sections(&text) {
        let nid = sec.lines().next().unwrap_or("").trim()
            .split_whitespace().next().unwrap_or("").to_string();
        if !nid.starts_with("npc:") {
            continue;
        }
        npc_ids.insert(nid.clone());
        // card form 'identity: Lady Qiao Wen, 48, …' (the name is the part before , ; ( |); tables come first
        let card: Option<String> = sec.lines().find(|ln| ln.trim().to_lowercase().starts_with("identity:"))
            .map(|ln| ln.splitn(2, ':').nth(1).unwrap_or("").split(|c| ",;(|".contains(c)).next().unwrap_or("").to_string());
        let ident = parse_tables(&sec).iter()
            .find(|d| d.get("field").map(|s| s.eq_ignore_ascii_case("identity")).unwrap_or(false))
            .map(|d| d.get("value").unwrap_or("").to_string())
            .or(card);
        if let Some(v) = ident {
            let name = v.split(';').next().unwrap_or("").trim().to_lowercase();
            if !name.is_empty() && !NAME_STOP.contains(&name.as_str()) {
                full.insert(name.clone(), nid.clone());
                let tok = name.split_whitespace().next().unwrap_or("").to_string();
                if tok.len() >= 3 && !NAME_STOP.contains(&tok.as_str()) {
                    *first_count.entry(tok.clone()).or_insert(0) += 1;
                    first_map.insert(tok, nid.clone());
                }
            }
        }
    }

    let mut names: Vec<(String, String)> = full.iter().map(|(k, v)| (k.clone(), v.clone())).collect();
    for (tok, cnt) in &first_count {
        if *cnt == 1 && !full.contains_key(tok) {
            names.push((tok.clone(), first_map[tok].clone()));
        }
    }

    // protagonist name from CHARACTER.md
    let ctext = read(&game_dir.join("CHARACTER.md")).unwrap_or_default();
    for d in parse_tables(&ctext) {
        if d.get("field").map(|s| s.eq_ignore_ascii_case("name")).unwrap_or(false) {
            let pname = d.get("value").unwrap_or("").trim().to_lowercase();
            if !pname.is_empty() {
                names.push((pname.clone(), "@protagonist".to_string()));
                let first = pname.split_whitespace().next().unwrap_or("").to_string();
                if first.len() >= 3 && !NAME_STOP.contains(&first.as_str()) {
                    names.push((first, "@protagonist".to_string()));
                }
            }
            break;
        }
    }

    // Tower + faction display names → catalogue id (tower:007 <- "Hammerfall",
    // guild:afterlight <- "Afterlight"). Conservative: skip any name that word-overlaps an
    // existing alias of a different id (clan "Vale" vs npc "Dorian Vale"). Dropping overlaps
    // keeps the per-alias matcher equivalent to a non-overlapping finditer — the invariant that
    // keeps the Python and Rust indexes byte-identical. Mirror of graph.py _add_catalog.
    let mut add_catalog = |path: &str, id_key: &str, name_key: &str, names: &mut Vec<(String, String)>| {
        let t = read(&game_dir.join(path)).unwrap_or_default();
        for d in parse_tables(&t) {
            let cid = d.get(id_key).unwrap_or("").trim().to_string();
            let pre = cid.split_once(':').map(|(p, _)| p).unwrap_or("");
            if pre.is_empty() || pre == "npc" {
                continue;
            }
            let nm = d.get(name_key).unwrap_or("").trim().to_lowercase();
            if nm.is_empty() || NAME_STOP.contains(&nm.as_str()) {
                continue;
            }
            if names.iter().any(|(n, _)| n == &nm) {
                continue;
            }
            if names.iter().any(|(onm, oid)| *oid != cid && (word_in(onm, &nm) || word_in(&nm, onm))) {
                continue;
            }
            names.push((nm, cid));
        }
    };
    add_catalog("TOWERS.md", "id", "name", &mut names);
    add_catalog("FACTIONS.md", "id", "organization", &mut names);
    // recall-upgrades.md: LINKS.md (the commit's `link` requests), same overlap rule. Twin: graph.py load_aliases.
    for d in parse_tables(&read(&game_dir.join("LINKS.md")).unwrap_or_default()) {
        let (Some(lid), nm) = (link_id(d.get("id").unwrap_or("")), link_alias(d.get("text").unwrap_or(""))) else { continue };
        if nm.is_empty() || NAME_STOP.contains(&nm.as_str()) || names.iter().any(|(n, _)| n == &nm) {
            continue;
        }
        if names.iter().any(|(onm, oid)| *oid != lid && (word_in(onm, &nm) || word_in(&nm, onm))) {
            continue;
        }
        names.push((nm, lid));
    }

    names.sort_by(|a, b| b.0.len().cmp(&a.0.len()).then(a.0.cmp(&b.0)));
    names.dedup();
    Aliases { npc_ids, names }
}

/// `needle` occurs in `hay` on word boundaries (ASCII \\b, matching graph.py _word_in).
fn word_in(hay: &str, needle: &str) -> bool {
    if needle.is_empty() {
        return false;
    }
    let hb = hay.as_bytes();
    let nl = needle.len();
    let mut from = 0;
    while let Some(pos) = hay[from..].find(needle) {
        let s = from + pos;
        let e = s + nl;
        let before = s == 0 || !is_word_byte(hb[s - 1]);
        let after = e >= hb.len() || !is_word_byte(hb[e]);
        if before && after {
            return true;
        }
        from = s + 1;
        if from >= hay.len() {
            break;
        }
    }
    false
}

/// Split markdown into the text following each `## ` heading (mirror /^##\s+/m .slice(1)).
fn split_sections(text: &str) -> Vec<String> {
    let mut out = Vec::new();
    let mut cur: Option<String> = None;
    for line in text.split('\n') {
        if let Some(rest) = line.strip_prefix("## ") {
            if let Some(s) = cur.take() {
                out.push(s);
            }
            cur = Some(format!("{rest}\n"));
        } else if let Some(s) = cur.as_mut() {
            s.push_str(line);
            s.push('\n');
        }
    }
    if let Some(s) = cur {
        out.push(s);
    }
    out
}

/// A LINKS.md / `link` request id: one whole entity id (kind:slug of a known kind, or @protagonist). Twin: graph.py.
pub(crate) fn link_id(v: &str) -> Option<String> {
    let t = v.trim().to_lowercase();
    let ok = scan_ids(&t) == [t.clone()] && (t.contains(':') || PC.contains(&&t[1..]));
    ok.then_some(t)
}

/// The alias a linked phrase is matched by: lower-cased, spaces collapsed, a leading the/a/an dropped; "" under 3
/// chars. Twin: graph.py link_alias.
pub(crate) fn link_alias(v: &str) -> String {
    let t = v.to_lowercase().split_whitespace().collect::<Vec<_>>().join(" ");
    let t = ["the ", "a ", "an "].iter().find_map(|a| t.strip_prefix(a)).unwrap_or(&t).to_string();
    if t.chars().count() >= 3 { t } else { String::new() }
}

pub(crate) fn canon_id(tok: &str, aliases: &Aliases) -> String {
    if let Some(slug) = tok.strip_prefix('@') {
        if PC.contains(&slug) {
            return "@protagonist".to_string();
        }
        let npc = format!("npc:{slug}");
        if aliases.npc_ids.contains(&npc) {
            return npc;
        }
    }
    tok.to_string()
}

// ---------------------------------------------------------------------------
// entity extraction — hand-rolled findall of the id grammar + name resolution
// ---------------------------------------------------------------------------

fn is_slug_byte(c: u8) -> bool {
    c.is_ascii_lowercase() || c.is_ascii_digit() || c == b'-'
}

/// Raw id tokens in text (findall semantics, no boundaries — matches the Python regex):
/// `@[a-z][a-z0-9-]+` and `<kind>:[a-z0-9][a-z0-9-]*`.
fn scan_ids(text: &str) -> Vec<String> {
    // Byte-only comparisons (the save has multibyte chars like '—'); tokens are pure ASCII so
    // building a String from the matched byte range is always valid UTF-8.
    let b = text.as_bytes();
    let n = b.len();
    let mut out = Vec::new();
    let emit = |b: &[u8], s: usize, e: usize, out: &mut Vec<String>| {
        out.push(String::from_utf8_lossy(&b[s..e]).into_owned());
    };
    let mut i = 0;
    while i < n {
        // @token: @ + [a-z][a-z0-9-]+  (>= 2 chars after @)
        if b[i] == b'@' && i + 1 < n && b[i + 1].is_ascii_lowercase() {
            let mut j = i + 1;
            while j < n && is_slug_byte(b[j]) {
                j += 1;
            }
            if j - (i + 1) >= 2 {
                emit(b, i, j, &mut out);
                i = j;
                continue;
            }
        }
        // kind:slug — try each prefix (KINDS is longest-first)
        let mut matched = false;
        for k in KINDS {
            let kb = k.as_bytes();
            let kl = kb.len();
            if i + kl + 1 < n
                && &b[i..i + kl] == kb
                && b[i + kl] == b':'
                && (b[i + kl + 1].is_ascii_lowercase() || b[i + kl + 1].is_ascii_digit())
            {
                let mut e = i + kl + 1;
                while e < n && is_slug_byte(b[e]) {
                    e += 1;
                }
                emit(b, i, e, &mut out);
                i = e;
                matched = true;
                break;
            }
        }
        if matched {
            continue;
        }
        i += 1;
    }
    out
}

fn is_word_byte(c: u8) -> bool {
    c.is_ascii_alphanumeric() || c == b'_'
}

/// Sorted unique canonical entity ids in text. With aliases, @tokens canonicalize and display
/// names (Nella, Rian) resolve to ids — the big coverage win (turn prose names the cast, not ids).
pub(crate) fn extract_entities(text: &str, aliases: &Aliases) -> Vec<String> {
    let mut set: std::collections::BTreeSet<String> = std::collections::BTreeSet::new();
    for t in scan_ids(text) {
        set.insert(canon_id(&t, aliases));
    }
    if !aliases.names.is_empty() {
        let low = text.to_lowercase();
        let lb = low.as_bytes();
        for (alias, id) in &aliases.names {
            // word-boundary substring search (set-equivalent to the Python finditer)
            let ab = alias.as_bytes();
            if ab.is_empty() {
                continue;
            }
            let mut from = 0;
            while let Some(pos) = low[from..].find(alias.as_str()) {
                let s = from + pos;
                let e = s + ab.len();
                let before_ok = s == 0 || !is_word_byte(lb[s - 1]);
                let after_ok = e >= lb.len() || !is_word_byte(lb[e]);
                if before_ok && after_ok {
                    set.insert(id.clone());
                    break;
                }
                from = s + 1;
                if from >= low.len() {
                    break;
                }
            }
        }
    }
    set.into_iter().collect()
}

// ---------------------------------------------------------------------------
// build_graph / knows — in-memory firewall port of graph.mjs (deterministic)
// ---------------------------------------------------------------------------

pub struct KnowRow {
    pub holder: String,
    pub fact: String,
    pub class: String,
    pub branch: String,
}
pub struct RelRow {
    pub from: String,
    pub to: String,
}
pub struct Graph {
    pub active_branch: String,
    pub nodes: Vec<String>,
    pub knows: Vec<KnowRow>,
    pub relationships: Vec<RelRow>,
}

fn turn_branch(raw: &str) -> Option<String> {
    // /T\d{3,4}\s*@([a-z0-9-]+)/
    let b = raw.as_bytes();
    let n = b.len();
    let mut i = 0;
    while i < n {
        if b[i] == b'T' {
            let mut j = i + 1;
            while j < n && b[j].is_ascii_digit() {
                j += 1;
            }
            if (3..=4).contains(&(j - i - 1)) {
                let mut k = j;
                while k < n && (b[k] == b' ' || b[k] == b'\t') {
                    k += 1;
                }
                if k < n && b[k] == b'@' {
                    let s = k + 1;
                    let mut e = s;
                    while e < n && (b[e].is_ascii_lowercase() || b[e].is_ascii_digit() || b[e] == b'-') {
                        e += 1;
                    }
                    if e > s {
                        return Some(raw[s..e].to_string());
                    }
                }
            }
            i = j;
        } else {
            i += 1;
        }
    }
    None
}

fn class_or_secret(c: &str) -> String {
    let lc = c.to_lowercase();
    if KNOWN_CLASS.contains(&lc.as_str()) { lc } else { "gm-secret".to_string() }
}

pub fn build_graph(game_dir: &Path) -> Graph {
    let aliases = load_aliases(game_dir);
    let mut nodes: std::collections::BTreeSet<String> = Default::default();
    let mut knows = Vec::new();
    let mut relationships = Vec::new();

    let ktext = read(&game_dir.join("KNOWLEDGE.md")).unwrap_or_default();
    for d in parse_tables(&ktext) {
        let (Some(holder), Some(fact)) = (d.pick(HOLDER), d.pick(FACT)) else { continue };
        let holder = canon_id(holder, &aliases);
        let branch = turn_branch(&d.raw).unwrap_or_else(|| "main".to_string());
        let class = class_or_secret(d.pick(KLASS).unwrap_or(""));
        nodes.insert(holder.clone());
        knows.push(KnowRow { holder, fact: fact.to_string(), class, branch });
    }

    let rtext = read(&game_dir.join("RELATIONSHIPS.md")).unwrap_or_default();
    for d in parse_tables(&rtext) {
        let (Some(a), Some(b)) = (d.pick(FROM), d.pick(TO)) else { continue };
        let a = canon_id(a, &aliases);
        let b = canon_id(b, &aliases);
        nodes.insert(a.clone());
        nodes.insert(b.clone());
        relationships.push(RelRow { from: a, to: b });
    }

    let sm = state_map(game_dir);
    let active = map_get(&sm, "active_branch").unwrap_or("main").trim();
    let active = if active.is_empty() { "main" } else { active }.to_string();
    Graph { active_branch: active, nodes: nodes.into_iter().collect(), knows, relationships }
}

/// Substring firewall: does `holder` own a committed knowledge row matching `fact`?
pub fn knows(g: &Graph, holder: &str, fact: &str) -> bool {
    let f = normalize_fact(fact);
    let h = holder.to_lowercase();
    g.knows.iter().any(|e| e.holder.to_lowercase() == h && normalize_fact(&e.fact).contains(&f))
}

// ---------------------------------------------------------------------------
// derive_edges — per-file deterministic edge rows that ftsindex persists
// ---------------------------------------------------------------------------

#[derive(Clone)]
pub struct Edge {
    pub src: String,
    pub dst: String,
    pub etype: String,       // knows | social | mentions
    pub turn: Option<i64>,
    pub cls: Option<String>, // knowledge class on 'knows'
    pub attrs: Option<String>, // JSON weights on 'social'
    pub label: Option<String>, // fact display text on 'knows'
}

fn turn_of(raw: &str) -> Option<i64> {
    // first T?\d{3,4} in the row
    let b = raw.as_bytes();
    let n = b.len();
    let mut i = 0;
    while i < n {
        let c = b[i];
        if c == b'T' && i + 1 < n && b[i + 1].is_ascii_digit() {
            let s = i + 1;
            let mut j = s;
            while j < n && b[j].is_ascii_digit() {
                j += 1;
            }
            if (3..=4).contains(&(j - s)) {
                return raw[s..j].parse().ok();
            }
            i = j;
        } else if c.is_ascii_digit() {
            let s = i;
            let mut j = s;
            while j < n && b[j].is_ascii_digit() {
                j += 1;
            }
            if (3..=4).contains(&(j - s)) {
                return raw[s..j].parse().ok();
            }
            i = j;
        } else {
            i += 1;
        }
    }
    None
}

fn edge(src: &str, dst: &str, etype: &str, turn: Option<i64>, cls: Option<String>,
        attrs: Option<String>, label: Option<String>) -> Edge {
    Edge { src: src.to_string(), dst: dst.to_string(), etype: etype.to_string(),
           turn, cls, attrs, label }
}

pub(crate) fn derive_edges(rel: &str, turn: Option<i64>, text: &str, aliases: &Aliases) -> Vec<Edge> {
    let name = rel.rsplit('/').next().unwrap_or(rel);
    let mut out: Vec<Edge> = Vec::new();

    match name {
        "KNOWLEDGE.md" => {
            for d in parse_tables(text) {
                let (Some(holder), Some(fact)) = (d.pick(HOLDER), d.pick(FACT)) else { continue };
                let holder = canon_id(holder, aliases);
                let fid = fact_id(fact);
                let cls = class_or_secret(d.pick(KLASS).unwrap_or(""));
                let t = turn_of(&d.raw);
                let label: String = fact.split_whitespace().collect::<Vec<_>>().join(" ")
                    .chars().take(120).collect();
                out.push(edge(&holder, &fid, "knows", t, Some(cls), None, Some(label)));
                for ent in extract_entities(fact, aliases) {
                    if ent != holder {
                        out.push(edge(&fid, &ent, "mentions", t, None, None, None));
                    }
                }
            }
        }
        "RELATIONSHIPS.md" => {
            for d in parse_tables(text) {
                let (Some(a), Some(b)) = (d.pick(FROM), d.pick(TO)) else { continue };
                let a = canon_id(a, aliases);
                let b = canon_id(b, aliases);
                let attrs = social_attrs(&d);
                out.push(edge(&a, &b, "social", turn_of(&d.raw), None, attrs, None));
            }
        }
        "THREADS.md" => {
            for d in parse_tables(text) {
                let Some(tid) = d.get("id").filter(|s| !s.is_empty()) else { continue };
                let tid = tid.to_string();
                let t = turn_of(&d.raw);
                for ent in extract_entities(&d.raw, aliases) {
                    if ent != tid {
                        out.push(edge(&tid, &ent, "mentions", t, None, None, None));
                    }
                }
            }
        }
        "LINKS.md" => {
            // recall-upgrades.md: the linked turn mentions the id (label = the phrase)
            for d in parse_tables(text) {
                let (Some(lid), Some(t)) = (link_id(d.get("id").unwrap_or("")), turn_of(d.get("turn").unwrap_or(""))) else { continue };
                let label: String = d.get("text").unwrap_or("").split_whitespace().collect::<Vec<_>>().join(" ").chars().take(120).collect();
                out.push(edge(&format!("turn:{t:04}"), &canon_id(&lid, aliases), "mentions", Some(t), None, None,
                              (!label.is_empty()).then_some(label)));
            }
        }
        _ => {
            if let Some(tn) = turn {
                let src = format!("turn:{tn:04}");
                for ent in extract_entities(text, aliases) {
                    out.push(edge(&src, &ent, "mentions", Some(tn), None, None, None));
                }
            }
        }
    }

    out.sort_by(|a, b| {
        a.etype.cmp(&b.etype)
            .then(a.src.cmp(&b.src))
            .then(a.dst.cmp(&b.dst))
            .then(a.turn.unwrap_or(-1).cmp(&b.turn.unwrap_or(-1)))
    });
    out
}

/// EVERY column of the row but from/to/turn (so a table with its own columns, e.g.
/// `type:strength` or an event ledger, keeps them), empty cells dropped, as compact JSON with
/// sorted keys. Byte-identical to graph.py attrs_json. A repeated header keeps its last cell.
fn social_attrs(d: &crate::core::validate::Row) -> Option<String> {
    let mut map: std::collections::BTreeMap<&str, &str> = Default::default();
    for (k, v) in d.pairs() {
        if !FROM.contains(&k.as_str()) && !TO.contains(&k.as_str()) && k != "turn" && k != "_row" {
            map.insert(k, v);
        }
    }
    map.retain(|_, v| !v.is_empty());
    if map.is_empty() {
        return None;
    }
    Some(serde_json::to_string(&map).unwrap_or_default())
}

// ===========================================================================
// tests (mirror python/rpgtui/memory/graph.py demo())
// ===========================================================================
#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::atomic::{AtomicU32, Ordering};

    fn tmp() -> std::path::PathBuf {
        static N: AtomicU32 = AtomicU32::new(0);
        let n = N.fetch_add(1, Ordering::SeqCst);
        let p = std::env::temp_dir().join(format!("rpg-graph-{}-{}", std::process::id(), n));
        let _ = std::fs::remove_dir_all(&p);
        std::fs::create_dir_all(&p).unwrap();
        p
    }
    fn w(d: &Path, name: &str, body: &str) {
        std::fs::write(d.join(name), body).unwrap();
    }

    #[test]
    fn node_kinds() {
        assert_eq!(node_kind("@protagonist"), "actor");
        assert_eq!(node_kind("@loc"), "place");
        assert_eq!(node_kind("@room-307"), "place");
        assert_eq!(node_kind("npc:x"), "actor");
        assert_eq!(node_kind("tower:003"), "tower");
        assert_eq!(node_kind("loc:merrow-house"), "place");
        assert_eq!(node_kind("fact:abc"), "fact");
        assert_eq!(node_kind("turn:0042"), "turn");
    }

    #[test]
    fn scan_ignores_times() {
        let a = Aliases::empty();
        let e = extract_entities("At 06:12 npc:elias-renn met near tower:003.", &a);
        assert!(e.contains(&"npc:elias-renn".to_string()), "{e:?}");
        assert!(e.contains(&"tower:003".to_string()), "{e:?}");
        assert!(!e.iter().any(|x| x.contains("06") || x.contains("12")), "no time token: {e:?}");
    }

    #[test]
    fn firewall_and_facts() {
        let d = tmp();
        w(&d, "KNOWLEDGE.md",
          "| owner | content | class | turn |\n|---|---|---|---|\n\
           | npc:elias-renn | The raven over tower:003 is an omen. | actor-known | T0007 |\n\
           | @protagonist | The raven over tower:003 is an omen. | gm-secret | T0008 |\n");
        w(&d, "RELATIONSHIPS.md",
          "## Directed social edges\n| source | target | trust | affection | turn |\n\
           |---|---|---|---|---|\n| @protagonist | npc:elias-renn | 0.64 | 0 | T0007 |\n");
        w(&d, "STATE.md", "active_branch: main\n");

        let g = build_graph(&d);
        assert!(g.nodes.contains(&"npc:elias-renn".to_string()));
        assert!(knows(&g, "npc:elias-renn", "raven over tower:003"));
        assert!(!knows(&g, "npc:mira-solis", "raven"));

        let a = Aliases::empty();
        let ke = derive_edges("KNOWLEDGE.md", None, &std::fs::read_to_string(d.join("KNOWLEDGE.md")).unwrap(), &a);
        let knows_e: Vec<&Edge> = ke.iter().filter(|e| e.etype == "knows").collect();
        assert_eq!(knows_e.len(), 2);
        assert_eq!(knows_e[0].dst, knows_e[1].dst, "identical fact shares node (sha256)");
        assert!(ke.iter().any(|e| e.etype == "mentions" && e.dst == "tower:003"));

        let re = derive_edges("RELATIONSHIPS.md", None, &std::fs::read_to_string(d.join("RELATIONSHIPS.md")).unwrap(), &a);
        let soc: Vec<&Edge> = re.iter().filter(|e| e.etype == "social").collect();
        assert_eq!(soc.len(), 1);
        let attrs = soc[0].attrs.as_ref().unwrap();
        assert_eq!(attrs, r#"{"affection":"0","trust":"0.64"}"#, "compact, sorted keys");
        // every non-key column is kept (not a fixed list), empty cells dropped, the turn left out
        let led = derive_edges("RELATIONSHIPS.md", None,
            "| from | to | type:strength | note | turn |\n|---|---|---|---|---|\n\
             | npc:a | npc:b | [material:med] |  | T0003 |\n\
             | npc:b | npc:a |  |  | T0003 |\n", &a);
        assert_eq!(led[0].attrs.as_deref(), Some(r#"{"type:strength":"[material:med]"}"#));
        assert_eq!((led[0].turn, led[1].attrs.as_deref()), (Some(3), None));
    }

    #[test]
    fn fact_norm() {
        // an article is a whole ASCII word, also when glued to punctuation (mirror of graph.py)
        assert_eq!(normalize_fact("The  draft A-2149 is an\tomen, a sign"), "draft -2149 is omen, sign");
        assert_eq!(normalize_fact("Athena and thea, a café"), "athena and thea, café");
        assert_eq!(fact_id("The raven is an omen"), fact_id("raven   is omen"));
    }

    #[test]
    fn turn_mentions_and_aliases() {
        let d = tmp();
        w(&d, "NPCS.md", "## npc:nella-saye [T0000]\n| field | value |\n|---|---|\n\
                          | identity | Nella Saye; age 16; artifactor |\n");
        w(&d, "CHARACTER.md", "| field | value |\n|---|---|\n| name | Rian Voss |\n");
        let al = load_aliases(&d);
        assert_eq!(canon_id("@nella-saye", &al), "npc:nella-saye");
        assert_eq!(canon_id("@loc", &al), "@loc");
        assert_eq!(canon_id("@player", &al), "@protagonist");
        let e = extract_entities("Nella met Rian near tower:003.", &al);
        assert!(e.contains(&"npc:nella-saye".to_string()), "name->id: {e:?}");
        assert!(e.contains(&"@protagonist".to_string()), "PC name: {e:?}");

        // tower + faction display names resolve to their catalogue id, and an ambiguous name
        // that word-overlaps an npc (clan "Vale" vs npc "Dorian Vale") is dropped.
        w(&d, "TOWERS.md", "## Catalogue\n| id | name | obj |\n|---|---|---|\n\
                            | tower:007 | Hammerfall | brace presses |\n");
        w(&d, "FACTIONS.md", "| id | organization | leader |\n|---|---|---|\n\
                              | guild:afterlight | Afterlight | npc:vera-kells |\n\
                              | clan:vale | Vale | npc:garrick-vale |\n");
        let al = load_aliases(&d);
        assert_eq!(extract_entities("He climbed Hammerfall for the Afterlight guild.", &al),
                   vec!["guild:afterlight".to_string(), "tower:007".to_string()]);
        assert!(al.names.iter().any(|(n, i)| n == "vale" && i == "clan:vale"), "unambiguous Vale");
        w(&d, "NPCS.md", "## npc:nella-saye [T0000]\n| field | value |\n|---|---|\n\
                          | identity | Nella Saye; age 16 |\n\
                          ## npc:dorian-vale [T0000]\n| field | value |\n|---|---|\n\
                          | identity | Dorian Vale; age 17 |\n");
        let al2 = load_aliases(&d);
        assert!(!al2.names.iter().any(|(n, _)| n == "vale"), "ambiguous Vale dropped");
        assert_eq!(extract_entities("Dorian Vale trained today.", &al2),
                   vec!["npc:dorian-vale".to_string()]);

        let tf = derive_edges("TURNS/T0042.md", Some(42),
            "At 06:12 npc:elias-renn met @protagonist near tower:003.", &Aliases::empty());
        assert!(tf.iter().all(|e| e.src == "turn:0042"));
        let dsts: std::collections::HashSet<&str> = tf.iter().map(|e| e.dst.as_str()).collect();
        assert_eq!(dsts, ["npc:elias-renn", "@protagonist", "tower:003"].into_iter().collect());

        // LINKS.md (recall-upgrades.md): ids checked, phrases become aliases, the linked turn mentions the id
        assert_eq!(link_id(" NPC:Key-Crone ").as_deref(), Some("npc:key-crone"));
        assert_eq!(link_id("@player").as_deref(), Some("@player"));
        assert!(link_id("ferry").is_none() && link_id("@tankard").is_none() && link_id("npc:a b").is_none());
        assert_eq!((link_alias("The  Old Crossing").as_str(), link_alias("an").as_str()), ("old crossing", ""));
        let lt = "| text | id | turn |\n|---|---|---|\n| the old crossing | loc:old-bridge | T0012 |\n| Dorian | npc:x | T0001 |\n";
        w(&d, "LINKS.md", lt);
        let al3 = load_aliases(&d);
        assert!(al3.names.iter().any(|(n, i)| n == "old crossing" && i == "loc:old-bridge"));
        assert!(al3.names.iter().any(|(n, i)| n == "dorian" && i == "npc:dorian-vale"), "a taken alias stays");
        assert_eq!(extract_entities("We met at the old crossing.", &al3), vec!["loc:old-bridge".to_string()]);
        let le: Vec<(String, String, Option<String>)> = derive_edges("LINKS.md", None, lt, &al3).into_iter()
            .map(|e| (e.src, e.dst, e.label)).collect();
        assert_eq!(le, [("turn:0001".into(), "npc:x".into(), Some("Dorian".into())),
                        ("turn:0012".into(), "loc:old-bridge".into(), Some("the old crossing".into()))]);
    }
}
