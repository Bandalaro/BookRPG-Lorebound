//! THE word reader + the hashing and faction colours both art kits share — twin of
//! assets/pixel/src/wordread.py and livery.py (the contract is the docstring of wordread.py and
//! docs/features/npc-generator.md § Tokenizer). Integer / ASCII logic only, no regex, no Unicode
//! tables beyond the fold file. Data: assets/pixel/words/ (fold.txt and stop.txt are byte copies
//! of the app's looks_fold.txt / looks_stop.txt), embedded.
use std::collections::{HashMap, HashSet};
use std::sync::OnceLock;

struct Tables {
    stop: HashSet<&'static str>,
    fold: HashMap<char, &'static str>,
    neg: HashSet<String>,
    soft: HashSet<String>,
    measure: HashSet<String>,
    phrases: HashMap<String, Vec<String>>, // key = its base tokens joined by ' '
    maxlen: usize,
}

fn lines(src: &'static str) -> impl Iterator<Item = &'static str> {
    src.split('\n').map(str::trim).filter(|l| !l.is_empty() && !l.starts_with('#'))
}

fn tables() -> &'static Tables {
    static T: OnceLock<Tables> = OnceLock::new();
    T.get_or_init(|| {
        let stop: HashSet<&str> = lines(include_str!("../../../python/rpgtui/data/looks_stop.txt")).flat_map(|l| l.split(' ')).filter(|w| !w.is_empty()).collect();
        let mut fold = HashMap::new();
        for ln in lines(include_str!("../../../python/rpgtui/data/looks_fold.txt")) {
            let (to, chars) = ln.split_once(' ').unwrap_or((ln, ""));
            for ch in chars.chars().filter(|c| *c != ' ') { fold.entry(ch).or_insert(to); }
        }
        let p: serde_json::Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/kits/words/phrases.json")).expect("phrases.json");
        let set = |k: &str| -> HashSet<String> { p[k].as_array().map_or(HashSet::new(), |a| a.iter().filter_map(|v| v.as_str().map(String::from)).collect()) };
        let mut t = Tables { stop, fold, neg: set("neg"), soft: set("soft"), measure: set("measure"), phrases: HashMap::new(), maxlen: 1 };
        for (k, v) in p["phrases"].as_object().expect("phrases") {
            let key: Vec<String> = base_with(&t, k).into_iter().filter(|w| !conj(w)).collect();
            t.maxlen = t.maxlen.max(key.len());
            t.phrases.insert(key.join(" "), v.as_str().unwrap_or("").split_whitespace().map(String::from).collect());
        }
        t
    })
}

fn toks_with(t: &Tables, text: &str) -> Vec<String> {
    let (mut out, mut cur) = (vec![], String::new());
    let mut buf = [0u8; 4];
    for ch in text.chars() {
        if ('\u{300}'..='\u{36f}').contains(&ch) { continue; }
        let folded: &str = match t.fold.get(&ch) { Some(s) => s, None => ch.encode_utf8(&mut buf) };
        for c in folded.chars() {
            let c = c.to_ascii_lowercase();
            if c.is_ascii_lowercase() || c.is_ascii_digit() { cur.push(c); } else if !cur.is_empty() { out.push(std::mem::take(&mut cur)); }
        }
    }
    if !cur.is_empty() { out.push(cur); }
    out
}

fn conj(w: &str) -> bool { matches!(w, "or" | "nor" | "and") }

/// Step 4: negators and list words stay ("and" only right before a kept word that is no negator).
fn base_with(t: &Tables, text: &str) -> Vec<String> {
    let tk = toks_with(t, text);
    let kept = |w: &String| w.len() >= 3 && !t.stop.contains(w.as_str());
    (0..tk.len()).filter(|&i| {
        let w = &tk[i];
        t.neg.contains(w) || w == "or" || w == "nor" || kept(w)
            || (w == "and" && tk.get(i + 1).map_or(false, |n| kept(n) && !t.neg.contains(n)))
    }).map(|i| tk[i].clone()).collect()
}

/// Split a string after every possessive -> [(piece, its last word is an owner)]. A possessive is a letter
/// or digit, an apostrophe (' or U+2019), "s", then no letter or digit.
fn owners(s: &str) -> Vec<(String, bool)> {
    let c: Vec<char> = s.chars().collect();
    let (mut out, mut start, mut i, n) = (vec![], 0usize, 1usize, c.len());
    while i + 1 < n {
        if (c[i] == '\'' || c[i] == '\u{2019}') && (c[i + 1] == 's' || c[i + 1] == 'S') && c[i - 1].is_alphanumeric()
            && !(i + 2 < n && c[i + 2].is_alphanumeric()) {
            out.push((c[start..i].iter().collect(), true));
            start = i + 2;
            i = start;
        }
        i += 1;
    }
    out.push((c[start.min(n)..].iter().collect(), false));
    out
}

/// Raw tokens (steps 1-3). Same as looks::toks.
pub fn toks(text: &str) -> Vec<String> { toks_with(tables(), text) }

/// toks, minus tokens shorter than 3 and stop words. Same as looks::tokenize.
pub fn tokenize(text: &str) -> Vec<String> {
    let t = tables();
    toks_with(t, text).into_iter().filter(|w| w.len() >= 3 && !t.stop.contains(w.as_str())).collect()
}

/// tokenize() that keeps the negators (steps 1-4).
pub fn base(text: &str) -> Vec<String> { base_with(tables(), text) }

/// tokenize() over a list of strings (the kits' `words()`).
pub fn words(texts: &[&str]) -> Vec<String> { texts.iter().flat_map(|s| tokenize(s)).collect() }

/// A negator, a list word ("or" / "nor"; a kept "and"), or (words, is_phrase, is_owner).
#[derive(Clone, Debug, PartialEq)]
pub enum Term { Neg, Or, And, Words(Vec<String>, bool, bool) }

fn strip_es(w: &str) -> Option<&str> { w.strip_suffix("es").filter(|c| !c.is_empty()) }
fn strip_s(w: &str) -> Option<&str> { w.strip_suffix('s').filter(|c| !c.is_empty()) }

/// The longest phrase starting at b[i] -> (its words, index after it, colour tokens stepped over).
fn phrase<'a>(t: &'a Tables, b: &[String], i: usize, colour: Option<&dyn Fn(&str) -> bool>) -> Option<(&'a Vec<String>, usize, Vec<String>)> {
    for n in (1..=t.maxlen).rev() {
        let (mut win, mut skipped, mut j): (Vec<&str>, Vec<String>, usize) = (vec![], vec![], i);
        while j < b.len() && win.len() < n && !t.neg.contains(&b[j]) {
            if !win.is_empty() && colour.map_or(false, |c| c(&b[j])) { skipped.push(b[j].clone()); } else if !conj(&b[j]) { win.push(&b[j]); }
            j += 1;
        }
        if win.len() < n || (n == 1 && !skipped.is_empty()) { continue; }
        let last = win[n - 1];
        for cand in [Some(last), strip_es(last), strip_s(last)].into_iter().flatten() {
            let mut key = win[..n - 1].join(" ");
            if n > 1 { key.push(' '); }
            key.push_str(cand);
            if let Some(v) = t.phrases.get(&key) { return Some((v, j, skipped)); }
        }
    }
    None
}

/// Step 5. `texts` = one or more strings; a phrase never spans two of them. colour(token) -> bool:
/// the kit's colour words, which a phrase may step over. own = a possessive ends its string and
/// marks its term as an owner.
pub fn terms(texts: &[&str], colour: Option<&dyn Fn(&str) -> bool>, own: bool) -> Vec<Term> {
    let t = tables();
    let mut out = vec![];
    for s0 in texts {
        let pieces = if own { owners(s0) } else { vec![(s0.to_string(), false)] };
        for (s, owner) in pieces {
            let b = base_with(t, &s);
            let (mut i, first) = (0, out.len());
            while i < b.len() {
                if t.neg.contains(&b[i]) {
                    out.push(Term::Neg);
                } else if conj(&b[i]) {
                    out.push(if b[i] == "and" { Term::And } else { Term::Or });
                } else if let Some((ws, j, skipped)) = phrase(t, &b, i, colour) {
                    out.extend(skipped.into_iter().map(|c| Term::Words(vec![c], false, false)));
                    out.push(Term::Words(ws.clone(), true, false));
                    i = j;
                    continue;
                } else {
                    out.push(Term::Words(vec![b[i].clone()], false, false));
                }
                i += 1;
            }
            if owner && out.len() > first && toks_with(t, &s).last().is_some_and(|l| b.last() == Some(l)) {
                if let Some(Term::Words(_, _, o)) = out.last_mut() { *o = true; }
            }
        }
    }
    out
}

/// The words after phrases; negators, list words and '-words' left out (for lookups that are not tag lookups).
pub fn plain(texts: &[&str]) -> Vec<String> {
    terms(texts, None, false).into_iter().filter_map(|t| if let Term::Words(ws, _, _) = t { Some(ws) } else { None })
        .flatten().filter(|w| !w.starts_with('-')).collect()
}

/// exact, then syn, then the same without a trailing "es", then without a trailing "s".
pub fn lookup(w: &str, exact: &dyn Fn(&str) -> bool, syn: &HashMap<String, String>) -> Option<String> {
    for c in [Some(w).filter(|c| !c.is_empty()), strip_es(w), strip_s(w)].into_iter().flatten() {
        if exact(c) { return Some(c.to_string()); }
        if let Some(t) = syn.get(c) { return Some(t.clone()); }
    }
    None
}

/// Steps 6b / 6c, for a person's own words: `things` (owners keep only these; loose tags before one are
/// dropped), `bound` (tag -> the head tags it needs beside it), `loose` (build words).
pub struct Own<'a> {
    pub things: &'a HashSet<String>,
    pub bound: &'a HashMap<String, Vec<String>>,
    pub loose: &'a HashSet<String>,
}

/// One resolved term of read(): a negator, a list word, or its tags (tag, is "-word", soft).
enum R { Neg, Or, And, Tags(Vec<(String, bool, bool)>) }

/// Steps 5-9 -> (tags in order, repeats kept; removed tags). `colours` empty = the kit has none;
/// `amb` is given for world text only.
pub fn read(texts: &[&str], exact: &HashSet<String>, syn: &HashMap<String, String>, stop: &HashSet<String>,
            colours: &HashSet<String>, amb: Option<&HashSet<String>>) -> (Vec<String>, Vec<String>) {
    read_own(texts, exact, syn, stop, colours, amb, None)
}

pub fn read_own(texts: &[&str], exact: &HashSet<String>, syn: &HashMap<String, String>, stop: &HashSet<String>,
                colours: &HashSet<String>, amb: Option<&HashSet<String>>, own: Option<&Own>) -> (Vec<String>, Vec<String>) {
    let t = tables();
    let look = |w: &str| lookup(w, &|c| exact.contains(c), syn);
    let is_colour = |w: &str| look(w).map_or(false, |g| colours.contains(&g));
    let (mut rs, mut meas): (Vec<R>, HashSet<usize>) = (vec![], HashSet::new());
    for term in terms(texts, if colours.is_empty() { None } else { Some(&is_colour) }, own.is_some()) {
        let (ws, phrase, owner) = match term {
            Term::Neg => { rs.push(R::Neg); continue }
            Term::Or => { rs.push(R::Or); continue }
            Term::And => { rs.push(R::And); continue }
            Term::Words(ws, p, o) => (ws, p, o),
        };
        if !phrase && stop.contains(&ws[0]) { continue; }
        let got: Vec<(String, bool, bool)> = ws.iter().filter_map(|w| {
            look(w.trim_start_matches('-')).filter(|g| !(owner && own.map_or(false, |o| !o.things.contains(g))))
                .map(|g| (g, w.starts_with('-'), !phrase && t.soft.contains(w)))
        }).collect();
        if !phrase && (ws[0].bytes().all(|b| b.is_ascii_digit()) || t.measure.contains(&ws[0])) { meas.insert(rs.len()); }
        rs.push(R::Tags(got));
    }
    // the term next to rs[i] on side d (colour terms skipped); None at a negator / list word / end
    let next = |rs: &[R], i: usize, d: i64| -> Option<usize> {
        let mut j = i as i64 + d;
        loop {
            if j < 0 || j >= rs.len() as i64 { return None; }
            match &rs[j as usize] {
                R::Tags(g) if !g.is_empty() && g.iter().all(|(t, _, _)| colours.contains(t)) => j += d,
                R::Tags(_) => return Some(j as usize),
                _ => return None,
            }
        }
    };
    let has = |rs: &[R], j: Option<usize>, tags: &dyn Fn(&str) -> bool| -> bool {
        j.map_or(false, |j| matches!(&rs[j], R::Tags(g) if g.iter().any(|(t, m, _)| !m && tags(t))))
    };
    let (mut out, mut no, mut armed, mut miss): (Vec<(String, bool)>, Vec<String>, bool, u32) = (vec![], vec![], false, 0);
    let (mut chain, mut since): (bool, Vec<String>) = (false, vec![]);
    for i in 0..rs.len() {
        let got = match &rs[i] {
            R::Neg => { armed = true; miss = 0; chain = false; continue }
            r @ (R::Or | R::And) => { // a list word: the negation goes on
                if chain && (matches!(r, R::Or) || since.is_empty()) {
                    for g in &since { if !no.contains(g) { no.push(g.clone()); } }
                    armed = true;
                    miss = 0;
                }
                chain = false;
                continue;
            }
            R::Tags(g) => g,
        };
        let mut got: Vec<(String, bool, bool)> = got.clone();
        if let Some(o) = own { // 6c: is the word about a thing beside it?
            let (nx, pv) = (next(&rs, i, 1), next(&rs, i, -1));
            got.retain(|(g, minus, _)| {
                if *minus { return true; }
                if let Some(heads) = o.bound.get(g) {
                    let head = |t: &str| heads.iter().any(|h| h == t);
                    let unknown_next = nx.map_or(false, |j| matches!(&rs[j], R::Tags(x) if x.is_empty()));
                    if !(has(&rs, nx, &head) || (!unknown_next && has(&rs, pv, &head))) { return false; }
                }
                !(o.loose.contains(g) && ((i > 0 && meas.contains(&(i - 1))) || has(&rs, nx, &|t| o.things.contains(t))))
            });
        }
        if armed {
            if got.is_empty() {
                miss += 1;
                armed = miss < 2;
            } else if got.iter().any(|(g, _, _)| !colours.contains(g)) {
                // python: no += [t ... if t not in no] -- the list is built before `no` grows
                let add: Vec<String> = got.iter().filter(|(g, _, _)| !colours.contains(g) && !no.contains(g)).map(|(g, _, _)| g.clone()).collect();
                no.extend(add);
                armed = false;
                chain = true;
                since.clear();
            }
            continue; // colours after a negator go with what it removes
        }
        if chain {
            if !got.is_empty() && !got.iter().any(|(_, m, _)| *m) {
                since.extend(got.iter().filter(|(g, _, _)| !colours.contains(g)).map(|(g, _, _)| g.clone()));
            } else {
                chain = false;
            }
        }
        for (g, minus, soft) in got {
            if minus { if !no.contains(&g) { no.push(g); } } else { out.push((g, soft)); }
        }
    }
    out.retain(|(g, _)| !no.contains(g));
    if let Some(amb) = amb.filter(|a| !a.is_empty()) {
        let mut hard: HashMap<&str, u32> = HashMap::new();
        for (g, s) in &out { if amb.contains(g) && !s { *hard.entry(g.as_str()).or_insert(0) += 1; } }
        if let Some(top) = hard.values().copied().max() {
            let keep: Vec<bool> = out.iter().map(|(g, _)| !amb.contains(g) || hard.get(g.as_str()).copied().unwrap_or(0) * 3 >= top).collect();
            let mut k = keep.into_iter();
            out.retain(|_| k.next().unwrap());
        }
    }
    (out.into_iter().map(|(g, _)| g).collect(), no)
}

// ------------------------------------------------------------------------------------ hashing
pub use crate::ui::hud::fnv1a32;

/// murmur3 finaliser.
pub fn fmix32(mut h: u32) -> u32 {
    h ^= h >> 16;
    h = h.wrapping_mul(0x85EB_CA6B);
    h ^= h >> 13;
    h = h.wrapping_mul(0xC2B2_AE35);
    h ^ (h >> 16)
}

/// Stateless per-trait random: fmix32(fnv1a32("<seed>:<key>")).
pub fn roll(seed: u32, key: &str) -> u32 { fmix32(fnv1a32(&format!("{seed}:{key}"))) }

/// fnv1a32("world|id") — NPC, place and faction seeds.
pub fn seed_of(world_key: &str, id: &str) -> u32 { fnv1a32(&format!("{world_key}|{id}")) }

// ------------------------------------------------------------------------------------ livery.py
pub const LIVERY: [&str; 18] = ["#a8242e", "#d84a2a", "#d8862a", "#c8a030", "#6a7a2a", "#2f7a3a", "#2a8a7a", "#1e6a7a", "#4a9ad8",
    "#2a4a9a", "#3a2f7a", "#7a3aa8", "#b03a8a", "#d87a9a", "#e8e4d8", "#1e1e28", "#7a7a86", "#6a4a30"];
pub const ACCENT: [&str; 6] = ["#f0ece0", "#e8c040", "#16141c", "#d82a3a", "#3ad0e0", "#c8ccd8"];
const COLOUR_WORDS: [(&str, usize); 52] = [("red", 0), ("crimson", 0), ("blood", 0), ("ruby", 0), ("scarlet", 1), ("vermilion", 1),
    ("orange", 2), ("amber", 2), ("ember", 2), ("yellow", 3), ("golden", 3), ("olive", 4), ("moss", 4), ("green", 5), ("emerald", 5),
    ("jade", 6), ("teal", 7), ("sea", 7), ("azure", 8), ("sky", 8), ("cyan", 8), ("blue", 9), ("sapphire", 9), ("cobalt", 9),
    ("indigo", 10), ("midnight", 10), ("violet", 11), ("purple", 11), ("magenta", 12), ("plum", 12), ("pink", 13), ("rose", 13),
    ("white", 14), ("ivory", 14), ("pale", 14), ("frost", 14), ("snow", 14), ("black", 15), ("shadow", 15), ("obsidian", 15),
    ("night", 15), ("grey", 16), ("gray", 16), ("iron", 16), ("steel", 16), ("ash", 16), ("stone", 16), ("brown", 17), ("bronze", 17),
    ("copper", 17), ("rust", 17), ("wood", 17)];
const ACCENT_WORDS: [(&str, usize); 18] = [("white", 0), ("ivory", 0), ("pearl", 0), ("gold", 1), ("golden", 1), ("sun", 1), ("brass", 1),
    ("black", 2), ("onyx", 2), ("red", 3), ("crimson", 3), ("cyan", 4), ("neon", 4), ("glass", 4), ("silver", 5), ("steel", 5),
    ("chrome", 5), ("moon", 5)];

pub fn hex_rgb(h: &str) -> (u8, u8, u8) {
    let h = h.trim_start_matches('#');
    let c = |i: usize| h.get(i..i + 2).and_then(|s| u8::from_str_radix(s, 16).ok()).unwrap_or(0);
    (c(0), c(2), c(4))
}

fn lum(hx: &str) -> i32 {
    let (r, g, b) = hex_rgb(hx);
    (r as i32 * 3 + g as i32 * 6 + b as i32) / 10
}

/// Faction colours (primary, secondary, accent) as '#rrggbb'. `words` = lowercase tokens of the
/// faction's name / description, in order; colour words in them override the hash.
pub fn colours(seed: u32, words: &[String]) -> [&'static str; 3] {
    let find = |tab: &[(&str, usize)], w: &str| tab.iter().find(|(k, _)| *k == w).map(|(_, v)| *v);
    let n = LIVERY.len();
    let mut i = roll(seed, "c1") as usize % n;
    let mut j = (i + 3 + roll(seed, "c2") as usize % (n - 6)) % n;
    let mut k = roll(seed, "c3") as usize % ACCENT.len();
    let (mut named, mut first): (Vec<usize>, Option<&str>) = (vec![], None);
    for w in words {
        if let Some(c) = find(&COLOUR_WORDS, w).filter(|c| !named.contains(c)) {
            named.push(c);
            first = first.or(Some(w));
        }
    }
    if let Some(&c) = named.first() {
        if j == c { j = i; }
        i = c;
        if named.len() > 1 { j = named[1]; }
    }
    if let Some(f) = words.iter().filter(|w| Some(w.as_str()) != first).find_map(|w| find(&ACCENT_WORDS, w)) { k = f; }
    for _ in 0..ACCENT.len() { // words may name a clashing accent: still bumped
        if (lum(ACCENT[k]) - lum(LIVERY[i])).abs() >= 70 { break; }
        k = (k + 1) % ACCENT.len();
    }
    [LIVERY[i], LIVERY[j], ACCENT[k]]
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::Value;

    fn strs(v: &Value) -> Vec<String> { v.as_array().unwrap().iter().map(|x| x.as_str().unwrap().to_string()).collect() }

    /// assets/pixel/words/test_vectors.json: toks, tokenize, base, terms, plain for every line.
    #[test]
    fn words_vectors() {
        let doc: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/kits/words/test_vectors.json")).unwrap();
        let cases = doc["cases"].as_array().unwrap();
        assert!(cases.len() >= 9);
        for c in cases {
            let t = c["text"].as_str().unwrap();
            assert_eq!(toks(t), strs(&c["toks"]), "toks {t}");
            assert_eq!(tokenize(t), strs(&c["tokenize"]), "tokenize {t}");
            assert_eq!(base(t), strs(&c["base"]), "base {t}");
            // the file writes a negator as null, a list word as "|" / "&", a term as its words
            let want: Vec<String> = c["terms"].as_array().unwrap().iter().map(|x| x.to_string()).collect();
            let got: Vec<String> = terms(&[t], None, false).into_iter().map(|x| match x {
                Term::Neg => "null".to_string(), Term::Or => "\"|\"".to_string(), Term::And => "\"&\"".to_string(),
                Term::Words(w, _, _) => serde_json::to_string(&w).unwrap(),
            }).collect();
            assert_eq!(got, want, "terms {t}");
            assert_eq!(plain(&[t]), strs(&c["plain"]), "plain {t}");
        }
    }

    /// wordread.py demo() and livery.py __main__, line for line.
    #[test]
    fn demo() {
        let v = |a: &[&str]| a.iter().map(|s| s.to_string()).collect::<Vec<_>>();
        assert_eq!(toks("Straße déjà"), v(&["strasse", "deja"]));
        assert_eq!(base("a long coat and no hat, without it"), v(&["long", "coat", "no", "hat", "without"]));
        assert_eq!(terms(&["long", "coat"], None, false), vec![Term::Words(v(&["long"]), false, false), Term::Words(v(&["coat"]), false, false)], "a phrase never spans two strings");
        assert_eq!(base("no hat or cloak, without hat and scarf and a cane"), v(&["no", "hat", "or", "cloak", "without", "hat", "and", "scarf", "cane"]));
        assert_eq!(owners("a fighter's build, the boss\u{2019}s hat. It's 'so' Jones'"), vec![("a fighter".to_string(), true), (" build, the boss".to_string(), true), (" hat. It".to_string(), true), (" 'so' Jones'".to_string(), false)]);
        assert_eq!(terms(&["a fighter's lean build"], None, true)[0], Term::Words(v(&["fighter"]), false, true));
        assert_eq!(plain(&["Bare-headed at the train station"]), v(&["station", "train"]));
        let ex: HashSet<String> = v(&["hat", "coat", "trenchcoat", "scarf", "red", "castle", "modern", "beard"]).into_iter().collect();
        let syn: HashMap<String, String> = [("tram", "modern"), ("fantasy", "castle"), ("keep", "castle")].iter().map(|(a, b)| (a.to_string(), b.to_string())).collect();
        let (col, stop): (HashSet<String>, HashSet<String>) = (v(&["red"]).into_iter().collect(), HashSet::new());
        let amb: HashSet<String> = v(&["castle", "modern"]).into_iter().collect();
        let rd = |t: &str, a: bool| read(&[t], &ex, &syn, &stop, &col, a.then_some(&amb));
        assert_eq!(rd("a long coat, no hat", false), (v(&["trenchcoat", "coat"]), v(&["hat"])));
        assert_eq!(rd("a long red coat; red long coats", false), (v(&["red", "trenchcoat", "coat", "red", "trenchcoat", "coat"]), vec![]));
        assert_eq!(rd("no long red coat, a hat", false), (v(&["hat"]), v(&["trenchcoat", "coat"])));
        assert_eq!(rd("hat. Later: without his usual red scarf, hats", false), (v(&["hat", "hat"]), v(&["scarf"])));
        assert_eq!(rd("no fixed abode, hat", false), (v(&["hat"]), vec![]), "two unknown words end a negation");
        assert_eq!(rd("bare-headed, a hat, clean shaven", false), (vec![], v(&["hat", "beard"])));
        assert_eq!(rd("modern fantasy with trams", true), (v(&["modern", "modern"]), vec![]));
        assert_eq!(rd("a fantasy", true), (v(&["castle"]), vec![]), "a bare genre word still counts when alone");
        assert_eq!(rd("trams trams trams trams, one keep", true).0, v(&["modern"; 4]));
        assert_eq!(rd("trams and a keep", true).0, v(&["modern", "castle"]));
        // negation over a list; owners; bound and loose adjectives
        assert_eq!(rd("no hat or beard, a scarf", false), (v(&["scarf"]), v(&["hat", "beard"])));
        assert_eq!(rd("no hat or red scarf, a coat", false), (v(&["coat"]), v(&["hat", "scarf"])));
        assert_eq!(rd("without hat and scarf; coat", false), (v(&["coat"]), v(&["hat", "scarf"])));
        assert_eq!(rd("no hat and a scarf", false), (v(&["scarf"]), v(&["hat"])));
        assert_eq!(rd("no hat, scarf or coat", false), (vec![], v(&["hat", "scarf", "coat"])));
        assert_eq!(rd("no hat, a scarf and coat", false), (v(&["scarf", "coat"]), v(&["hat"])));
        let ex2: HashSet<String> = ex.iter().cloned().chain(v(&["long", "hair", "guard", "heavy", "female"])).collect();
        let mut syn2 = syn.clone();
        syn2.extend([("fighter".to_string(), "guard".to_string()), ("mother".to_string(), "female".to_string())]);
        let things: HashSet<String> = v(&["hat", "coat", "scarf", "hair", "beard"]).into_iter().collect();
        let bound: HashMap<String, Vec<String>> = [("long".to_string(), v(&["hair", "beard"]))].into_iter().collect();
        let loose: HashSet<String> = v(&["heavy"]).into_iter().collect();
        let own = Own { things: &things, bound: &bound, loose: &loose };
        let r2 = |t: &str| read_own(&[t], &ex2, &syn2, &stop, &col, None, Some(&own)).0;
        assert_eq!(r2("a fighter's build, her mother's hair, the hat's brim, a guard"), v(&["hair", "hat", "guard"]));
        assert_eq!(r2("long red hair; hair worn long; hair, long legs; a long scarf"), v(&["long", "red", "hair", "hair", "long", "hair", "scarf"]));
        assert_eq!(r2("a heavy red coat, a heavy guard, heavy"), v(&["red", "coat", "heavy", "guard", "heavy"]));
        assert_eq!(r2("176 cm heavy; six feet heavy; a 40 year old heavy guard"), v(&["heavy", "guard"]));
        assert_eq!(read(&["a fighter's long legs"], &ex2, &syn2, &stop, &HashSet::new(), None).0, v(&["guard", "long"]), "off unless the kit asks");
        // ONE shipped copy of the kit data: python/rpgtui/data/kits (embedded here, read there). In the dev tree
        // the bake output (assets/pixel/) must be that copy, byte for byte - a stale bake fails here.
        let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("..");
        if root.join("assets/pixel/words").is_dir() {
            // the app's npc atlas is packed (pxb/1 token atlas); the bake is hex: same doc once unpacked
            let (bake, app) = (root.join("assets/pixel/npc/atlas.json"), root.join("python/rpgtui/data/kits/npc/atlas"));
            let mut doc: Value = serde_json::from_slice(&std::fs::read(app.with_extension("json")).unwrap()).unwrap();
            let raw = crate::art::artbin::inflate(&std::fs::read(app.with_extension("bin")).unwrap()).unwrap();
            let toks: Vec<String> = serde_json::from_value(doc["tokens"].take()).unwrap();
            for p in doc["parts"].as_object_mut().unwrap().values_mut() {
                for node in p.as_object_mut().unwrap().values_mut().filter(|n| n.get("px").is_some()) { // image nodes: rows*, rows*_f / _m
                    let px = serde_json::from_value(node["px"].take()).ok();
                    node["rows"] = crate::art::artbin::image(px, &[], &raw).iter().map(|r| r.iter().map(|&b| toks[b as usize].as_str()).collect::<String>()).collect();
                    node.as_object_mut().unwrap().remove("px");
                }
            }
            for k in ["tokens", "pxb"] { doc.as_object_mut().unwrap().remove(k); }
            assert!(serde_json::from_slice::<Value>(&std::fs::read(bake).unwrap()).unwrap() == doc, "npc/atlas.json: run port_npckit.py + pack_art.py");
            for f in ["npc/vocab.json", "npc/test_vectors.json", "rooms/atlas.json", "rooms/vocab.json", "rooms/test_vectors.json", "words/phrases.json", "words/test_vectors.json"] {
                assert!(std::fs::read(root.join("assets/pixel").join(f)).unwrap() == std::fs::read(root.join("python/rpgtui/data/kits").join(f)).unwrap(), "{f}: run assets/pixel/src/port_npckit.py + port_roomkit.py");
            }
            for (a, b) in [("fold.txt", "looks_fold.txt"), ("stop.txt", "looks_stop.txt")] {
                assert!(std::fs::read(root.join("assets/pixel/words").join(a)).unwrap() == std::fs::read(root.join("python/rpgtui/data").join(b)).unwrap(), "{a}");
            }
        } else {
            eprintln!("wordread: bake parity skipped (no assets/pixel/words)");
        }
        // livery.py
        let s = seed_of("wuxia", "Azure Cloud Sect");
        assert_eq!(colours(s, &v(&["azure", "cloud", "sect"]))[0], LIVERY[8]);
        let c = colours(s, &v(&["black", "gold"]));
        assert_eq!((c[0], c[2]), (LIVERY[15], ACCENT[1]));
        for x in 0..400 {
            let c = colours(x, &[]);
            assert!(c[0] != c[1] && (lum(c[2]) - lum(c[0])).abs() >= 70, "{x}");
        }
    }
}
