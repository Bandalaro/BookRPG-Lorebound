//! Records — the crew's only writer (docs/features/agent-crew.md 2.2, 2.3). Twin of python/rpgtui/core/records.py; both
//! pinned by python/rpgtui/data/records_vectors.json (`cargo test records`).
//!
//! Agents never write files. They return short JSON change requests; `apply` validates each one against the save,
//! applies the valid ones in ONE transaction, writes the turn file (the skill's mechanical envelope) from what was
//! applied, advances STATE (last_turn, save_revision, rng_cursor) and refreshes the typed view. Rejected requests are
//! reported, never half-applied. See records.py for the op list.
//!
//! Change requests keep their JSON key order (`J`): python dicts do, and the turn file lists a row's values in the
//! order the agent wrote them. Writes go to an overlay first and are flushed in one store transaction at the end
//! (python: every write inside `with save.tx()`; the Rust store's connection lock is not reentrant).
use crate::core::tools::{patch_row, replace_section};
use serde::de::{Deserialize, Deserializer, MapAccess, SeqAccess, Visitor};
use serde_json::Value;
use std::collections::BTreeMap;
use std::path::Path;

pub const CLASSES: [&str; 3] = ["player-visible", "character-known", "gm-secret"];
const CLASS_ALIAS: [(&str, &str); 3] =
    [("actor-known", "character-known"), ("npc-known", "character-known"), ("hero-known", "character-known")];
const NOT_NAME: [&str; 16] = ["the", "a", "an", "he", "she", "it", "his", "her", "they", "their", "its", "this", "that", "in", "at", "of"];

/// Capitalised name phrases in a text ("Ninth Prince", "Helix Arcology"), lowercase, no leading article, no 's. Twin:
/// python records._names.
fn names(text: &str) -> Vec<String> {
    let word = |c: char| c.is_alphanumeric() || c == '_' || c == '\'' || c == '\u{2019}' || c == '-';
    let (mut out, mut cur): (Vec<String>, Vec<String>) = (vec![], vec![]);
    let flush = |cur: &mut Vec<String>, out: &mut Vec<String>| {
        let w: Vec<String> = cur.drain(..).map(|x| x.to_lowercase()).collect();
        let w: Vec<&String> = w.iter().skip_while(|x| NOT_NAME.contains(&x.as_str())).collect();
        let p = w.iter().map(|s| s.as_str()).collect::<Vec<_>>().join(" ");
        if !p.is_empty() && !out.contains(&p) {
            out.push(p);
        }
    };
    let mut rest = text;
    loop {
        let rest2 = rest.trim_start_matches(|c: char| !word(c));
        let gap = &rest[..rest.len() - rest2.len()];
        if !gap.chars().all(|c| c == ' ' || c == '\t') {
            flush(&mut cur, &mut out);
        }
        if rest2.is_empty() {
            break;
        }
        let n = rest2.find(|c: char| !word(c)).unwrap_or(rest2.len());
        let w = &rest2[..n];
        if w.starts_with(|c: char| c.is_ascii_uppercase()) {
            let w = w.strip_suffix("'s").or_else(|| w.strip_suffix("\u{2019}s")).unwrap_or(w);
            cur.push(w.to_string());
        } else {
            flush(&mut cur, &mut out);
        }
        rest = &rest2[n..];
    }
    flush(&mut cur, &mut out);
    out
}

/// full-3: the GM_SECRET hidden fact a text gives away ("" = none): it names two of the fact's name phrases (one
/// phrase inside the other counts). A hidden-facts row whose cells say "revealed" is out in play. Twin: python
/// records.secret_leak.
const NUMW: [&str; 21] = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven",
    "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty"];
const UNITS: [&str; 12] = ["day", "night", "week", "month", "year", "hour", "season", "century", "generation", "league", "mile", "li"];

/// (unit, number) for counted spans ("nine days", "3 years"); twin of records._qty.
fn qty(text: &str) -> Vec<(String, i64)> {
    let low = text.to_lowercase();
    let w: Vec<&str> = low.split(|c: char| c == ' ' || c == '-').collect();
    let mut out = vec![];
    for p in w.windows(2) {
        let a = p[0].trim_start_matches(|c: char| !c.is_ascii_alphanumeric());
        let n = NUMW.iter().position(|x| *x == a).map(|i| i as i64).or_else(|| {
            (a.starts_with(|c: char| c.is_ascii_digit()) && a.chars().all(|c| c.is_ascii_digit() || c == ','))
                .then(|| a.replace(',', "").parse().ok()).flatten()
        });
        let u: String = p[1].chars().take_while(|c| c.is_ascii_lowercase()).collect();
        let u = if u == "li" { u } else { u.trim_end_matches('s').to_string() };
        if let (Some(n), true) = (n, UNITS.contains(&u.as_str()) && p[1].len() >= u.len()) {
            out.push((u, n));
        }
    }
    out
}

/// full-5: the WORLD fact a hero KNOWLEDGE text contradicts ("" = none): a non-secret WORLD row sharing a 2+ word
/// name phrase with the text and giving another number for the same unit. Twin: python records.world_conflict_text.
pub fn world_conflict_text(world: &str, text: &str) -> String {
    let (have, q) = (names(text), qty(text));
    if q.is_empty() {
        return String::new();
    }
    for ln in world.lines() {
        if !ln.starts_with('|') || ln.contains("gm-secret") {
            continue;
        }
        let shared = names(ln).iter().any(|n| have.iter().any(|h| {
            let short = if n.len() <= h.len() { n } else { h };
            (h.contains(n.as_str()) || n.contains(h.as_str())) && short.contains(' ')
        }));
        if !shared {
            continue;
        }
        let wq = qty(ln);
        let clash = q.iter().any(|(u, _)| wq.iter().any(|(wu, _)| wu == u)
            && !q.iter().any(|(u2, n2)| u2 == u && wq.iter().any(|(wu, wn)| wu == u && wn == n2)));
        if clash {
            return ln.trim().trim_matches('|').split('|').map(str::trim).find(|c| c.chars().count() > 20).unwrap_or(ln.trim()).to_string();
        }
    }
    String::new()
}

const LEAK_STOP: [&str; 11] = ["i", "year", "month", "day", "week", "morning", "noon", "evening", "night", "today", "tomorrow"];

/// secret_leak's name phrases: names minus tiny tokens ("I"), stamps ("T0003", "Year 1207"), calendar words; a
/// possessive run stays one name (the fact's subject). Twin: python records._leak_names.
fn leak_names(text: &str) -> Vec<String> {
    let mut out: Vec<String> = vec![];
    for n in names(text) {
        let mut w: Vec<&str> = n.split(' ').filter(|x| !x.chars().any(|c| c.is_ascii_digit())).collect();
        while w.first().is_some_and(|x| NOT_NAME.contains(x) || LEAK_STOP.contains(x)) {
            w.remove(0);
        }
        if w.is_empty() || (w.len() == 1 && w[0].chars().count() < 3) {
            continue;
        }
        let p = w.join(" ");
        if !out.contains(&p) {
            out.push(p);
        }
    }
    out
}

pub fn secret_leak_text(gm: &str, text: &str) -> String {
    let have = leak_names(text);
    if have.len() < 2 {
        return String::new();
    }
    let words = gist(text);
    let lines: Vec<&str> = gm.split('\n').collect();
    for t in tables(gm) {
        let Some(fc) = t.col("fact") else { continue };
        for &i in &t.rows {
            let cs = cells(lines[i]);
            if cs.iter().any(|c| c.to_lowercase().contains("revealed")) {
                continue;
            }
            let fact = cs.get(fc).cloned().unwrap_or_default();
            let ns = leak_names(&fact);
            let hit: Vec<&String> = ns.iter().filter(|n| have.iter().any(|h| {
                let (n2, h2) = (format!(" {n} "), format!(" {h} "));
                n2.contains(&h2) || h2.contains(&n2)
            })).collect();
            // the fact's subject (first name run) is public in play: it plus one more name leaks only with the fact's
            // own content words; two other names always do
            let own: std::collections::BTreeSet<String> = gist(&fact).difference(&gist(&ns.join(" "))).cloned().collect();
            if hit.len() >= 2 && (hit.iter().filter(|n| **n != &ns[0]).count() >= 2 || words.intersection(&own).next().is_some()) {
                return fact;
            }
        }
    }
    String::new()
}
/// A hidden fact: (fact, its name phrases, its content words, those no public text has, names no public text has).
pub type Hidden = (String, Vec<String>, std::collections::BTreeSet<String>, std::collections::BTreeSet<String>, Vec<String>);

/// " lowercase words joined by one space ", no possessive 's.
pub(crate) fn flat(text: &str) -> String {
    let low = text.to_lowercase().replace('\u{2019}', "'");
    let ws: Vec<&str> = low.split(|c: char| !(c.is_alphanumeric() || c == '\'')).map(|w| w.strip_suffix("'s").unwrap_or(w))
        .flat_map(|w| w.split('\'')).filter(|w| !w.is_empty()).collect();
    format!(" {} ", ws.join(" "))
}

/// GM_SECRET's facts not revealed in play. Public = WORLD.md without gm-secret rows + the hero's KNOWLEDGE rows
/// (for a name also the people, places, factions and the sheet). Twin: python records.hidden_facts.
pub fn hidden_facts(root: &std::path::Path) -> Vec<Hidden> {
    let rd = |f: &str| crate::core::store::read_to_string(&root.join(f)).unwrap_or_default().replace("\r\n", "\n");
    let (gm, world, known) = (rd("GM_SECRET.md"), rd("WORLD.md"), rd("KNOWLEDGE.md"));
    let public = gist(&world.split('\n').filter(|l| !l.contains("gm-secret")).chain(known.split('\n').filter(|l| l.starts_with("| @protagonist")))
        .collect::<Vec<_>>().join(" "));
    let mut all: Vec<String> = known.split('\n').filter(|l| l.starts_with("| @protagonist")).map(String::from).collect();
    for f in ["WORLD.md", "NPCS.md", "GAZETTEER.md", "FACTIONS.md", "CHARACTER.md"] {
        all.extend(rd(f).split('\n').filter(|l| !l.contains("gm-secret")).map(String::from));
    }
    let seen = flat(&all.join(" "));
    let lines: Vec<&str> = gm.split('\n').collect();
    let mut out = Vec::new();
    for t in tables(&gm) {
        let Some(k) = t.col("fact") else { continue };
        for &i in &t.rows {
            let cs = cells(lines[i]);
            let Some(fact) = cs.get(k).filter(|_| !cs.iter().any(|c| c.to_lowercase().contains("revealed"))) else { continue };
            let names = leak_names(fact);
            let own: std::collections::BTreeSet<String> = gist(fact).difference(&gist(&names.join(" "))).cloned().collect();
            let hid = own.difference(&public).cloned().collect();
            let mut new = Vec::new();
            for n in names.iter().skip(1) {
                let f = flat(n);
                let w: Vec<&str> = f.split_whitespace().collect();
                for a in 0..w.len() {
                    for b in a + 2..=w.len() {
                        let x = w[a..b].join(" ");
                        if !seen.contains(&format!(" {x} ")) {
                            new.push(x);
                        }
                    }
                }
            }
            out.push((fact.clone(), names, own, hid, new));
        }
    }
    out
}

/// The hidden fact a plan / NPC text hints at in other words ("" = none): one of its names + 2 of its hidden words, or 3
/// hidden words. Stricter than secret_leak_text: only for what an AI hands the story's writer. Twin: python secret_hint.
pub fn secret_hint(facts: &[Hidden], text: &str) -> String { secret_hint_min(facts, text, 2) }

/// secret_hint where one of the fact's names + `least` hidden words are enough. Twin: python secret_hint(..., least).
pub fn secret_hint_min(facts: &[Hidden], text: &str, least: usize) -> String {
    let (have, words, fl) = (leak_names(text), gist(text), flat(text));
    facts.iter().find(|(_, names, _, hid, new)| {
        let n = words.intersection(hid).count();
        new.iter().any(|x| fl.contains(&format!(" {x} "))) || n >= 3 || n >= least && names.iter().any(|x| have.iter().any(|h| {
            let (a, b) = (format!(" {x} "), format!(" {h} "));
            a.contains(&b) || b.contains(&a)
        }))
    }).map(|f| f.0.clone()).unwrap_or_default()
}

/// The player's move digs at a fact still hidden: one of its names + one of its content words. Twin: python asks_secret.
pub fn asks_secret(facts: &[Hidden], mv: &str) -> bool {
    let (have, words, low) = (leak_names(mv), gist(mv), mv.to_lowercase());
    facts.iter().any(|(_, names, own, _, _)| words.intersection(own).next().is_some()
        && names.iter().any(|x| low.contains(x.as_str()) || have.iter().any(|h| format!(" {x} ").contains(&format!(" {h} ")))))
}

pub const OPS: [&str; 8] = ["stat", "field", "row", "section", "append", "item", "party", "link"];
const META: [&str; 5] = ["op", "file", "why", "match", "values"];

/// test 1c: op names models invent for a real op, mapped where the shape is unambiguous (live runs): recall /
/// knowledge -> a KNOWLEDGE.md row (owner @protagonist, class character-known by default), thread / add -> row,
/// state / update with key + value -> field, npc with heading + text -> section. Anything else is returned as is
/// (roll / practice / scene stay rejected). Twin: python records.alias (same key order).
pub fn alias(c: &J) -> J {
    let J::Obj(o) = c else { return c.clone() };
    let op = match c.get("op") { Some(J::Str(s)) => s.as_str(), _ => return c.clone() };
    if OPS.contains(&op) { return c.clone(); }
    let re = |new_op: &str, d: &str| {
        let mut o = o.clone();
        put(&mut o, "op", J::s(new_op));
        let f = match c.get("file") { Some(f) if f.truthy() => f.clone(), _ => J::s(d) };
        put(&mut o, "file", f);
        J::Obj(o)
    };
    match op {
        "recall" | "knowledge" => {
            let mut vals = vec![("owner".to_string(), J::s("@protagonist")), ("class".to_string(), J::s("character-known"))];
            let src: Vec<(String, J)> = match c.get("values") {
                Some(J::Obj(v)) => v.clone(),
                _ => o.iter().filter(|(k, _)| !META.contains(&k.as_str())).cloned().collect(),
            };
            for (k, v) in src { put(&mut vals, &k, v); }
            let mut out = vec![("op".to_string(), J::s("row")), ("file".to_string(), J::s("KNOWLEDGE.md")), ("values".to_string(), J::Obj(vals))];
            if let Some(w) = c.get("why") { out.push(("why".to_string(), w.clone())); }
            J::Obj(out)
        }
        "thread" | "add" if matches!(c.get("values"), Some(J::Obj(_))) => re("row", "THREADS.md"),
        "state" | "update" if c.has("key") && c.has("value") => re("field", "STATE.md"),
        "npc" if c.get("heading").is_some_and(J::truthy) && c.get("text").is_some_and(J::truthy) => re("section", "NPCS.md"),
        _ => c.clone(),
    }
}
const LINK_TEXT_MAX: usize = 80;
const TOP_FILES_EDITABLE: [&str; 3] = ["STATE.md", "CAMPAIGN.md", "CHARACTER.md"];
pub const CHANGES_MARK: &str = "@@CHANGES";

// ---------------------------------------------------------------- an order-keeping JSON value (python dict order)

#[derive(Clone, Debug, PartialEq)]
pub enum J {
    Null,
    Bool(bool),
    Num(serde_json::Number),
    Str(String),
    Arr(Vec<J>),
    Obj(Vec<(String, J)>),
}

/// dict[k] = v: replace in place (a dict keeps the first position), else append.
pub fn put(o: &mut Vec<(String, J)>, k: &str, v: J) {
    match o.iter_mut().find(|(x, _)| x == k) {
        Some(e) => e.1 = v,
        None => o.push((k.to_string(), v)),
    }
}

impl J {
    pub fn get(&self, k: &str) -> Option<&J> {
        match self {
            J::Obj(o) => o.iter().find(|(x, _)| x == k).map(|(_, v)| v),
            _ => None,
        }
    }
    pub fn has(&self, k: &str) -> bool {
        self.get(k).is_some()
    }
    pub fn s(v: &str) -> J {
        J::Str(v.to_string())
    }
    /// python truthiness
    pub fn truthy(&self) -> bool {
        match self {
            J::Null => false,
            J::Bool(b) => *b,
            J::Num(n) => n.as_f64().is_some_and(|f| f != 0.0),
            J::Str(s) => !s.is_empty(),
            J::Arr(a) => !a.is_empty(),
            J::Obj(o) => !o.is_empty(),
        }
    }
    /// python float(v): a number, a numeric string, a bool
    fn float(&self) -> Option<f64> {
        match self {
            J::Num(n) => n.as_f64(),
            J::Bool(b) => Some(*b as u8 as f64),
            J::Str(s) => s.trim().parse::<f64>().ok(),
            _ => None,
        }
    }
    #[allow(dead_code)]
    pub fn to_value(&self) -> Value {
        match self {
            J::Null => Value::Null,
            J::Bool(b) => Value::Bool(*b),
            J::Num(n) => Value::Number(n.clone()),
            J::Str(s) => Value::String(s.clone()),
            J::Arr(a) => Value::Array(a.iter().map(J::to_value).collect()),
            J::Obj(o) => Value::Object(o.iter().map(|(k, v)| (k.clone(), v.to_value())).collect()),
        }
    }
    pub fn parse(text: &str) -> Result<J, String> {
        serde_json::from_str(text).map_err(|e| e.to_string())
    }
}

impl From<&Value> for J {
    fn from(v: &Value) -> J {
        match v {
            Value::Null => J::Null,
            Value::Bool(b) => J::Bool(*b),
            Value::Number(n) => J::Num(n.clone()),
            Value::String(s) => J::Str(s.clone()),
            Value::Array(a) => J::Arr(a.iter().map(J::from).collect()),
            Value::Object(o) => J::Obj(o.iter().map(|(k, v)| (k.clone(), J::from(v))).collect()),
        }
    }
}

impl<'de> Deserialize<'de> for J {
    fn deserialize<D: Deserializer<'de>>(d: D) -> Result<J, D::Error> {
        struct V;
        impl<'de> Visitor<'de> for V {
            type Value = J;
            fn expecting(&self, f: &mut std::fmt::Formatter) -> std::fmt::Result {
                f.write_str("JSON")
            }
            fn visit_bool<E>(self, b: bool) -> Result<J, E> {
                Ok(J::Bool(b))
            }
            fn visit_i64<E>(self, n: i64) -> Result<J, E> {
                Ok(J::Num(n.into()))
            }
            fn visit_u64<E>(self, n: u64) -> Result<J, E> {
                Ok(J::Num(n.into()))
            }
            fn visit_f64<E>(self, n: f64) -> Result<J, E> {
                Ok(serde_json::Number::from_f64(n).map_or(J::Null, J::Num))
            }
            fn visit_str<E>(self, s: &str) -> Result<J, E> {
                Ok(J::Str(s.to_string()))
            }
            fn visit_string<E>(self, s: String) -> Result<J, E> {
                Ok(J::Str(s))
            }
            fn visit_unit<E>(self) -> Result<J, E> {
                Ok(J::Null)
            }
            fn visit_none<E>(self) -> Result<J, E> {
                Ok(J::Null)
            }
            fn visit_some<D: Deserializer<'de>>(self, d: D) -> Result<J, D::Error> {
                J::deserialize(d)
            }
            fn visit_seq<A: SeqAccess<'de>>(self, mut a: A) -> Result<J, A::Error> {
                let mut v = Vec::new();
                while let Some(x) = a.next_element()? {
                    v.push(x);
                }
                Ok(J::Arr(v))
            }
            fn visit_map<A: MapAccess<'de>>(self, mut a: A) -> Result<J, A::Error> {
                let mut o = Vec::new();
                while let Some((k, v)) = a.next_entry::<String, J>()? {
                    put(&mut o, &k, v);
                }
                Ok(J::Obj(o))
            }
        }
        d.deserialize_any(V)
    }
}

/// python repr(float)
pub fn py_float(f: f64) -> String {
    if !f.is_finite() {
        return if f.is_nan() { "nan".into() } else if f > 0.0 { "inf".into() } else { "-inf".into() };
    }
    let e = format!("{f:e}");
    let (m, x) = e.split_once('e').unwrap_or((&e, "0"));
    let x: i32 = x.parse().unwrap_or(0);
    if (-4..16).contains(&x) {
        let s = format!("{f}");
        if s.contains('.') { s } else { s + ".0" }
    } else {
        format!("{m}e{}{:02}", if x < 0 { '-' } else { '+' }, x.abs())
    }
}

fn py_num(n: &serde_json::Number) -> String {
    if n.is_f64() { py_float(n.as_f64().unwrap_or(0.0)) } else { n.to_string() }
}

/// python repr(str)
pub fn py_repr_str(s: &str) -> String {
    let q = if s.contains('\'') && !s.contains('"') { '"' } else { '\'' };
    let mut out = String::from(q);
    for ch in s.chars() {
        match ch {
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if c == q => { out.push('\\'); out.push(c) }
            c if (c as u32) < 0x20 || c as u32 == 0x7f => out.push_str(&format!("\\x{:02x}", c as u32)),
            c => out.push(c),
        }
    }
    out.push(q);
    out
}

/// python repr(v)
pub fn py_repr(v: &J) -> String {
    match v {
        J::Null => "None".into(),
        J::Bool(b) => if *b { "True".into() } else { "False".into() },
        J::Num(n) => py_num(n),
        J::Str(s) => py_repr_str(s),
        J::Arr(a) => format!("[{}]", a.iter().map(py_repr).collect::<Vec<_>>().join(", ")),
        J::Obj(o) => format!("{{{}}}", o.iter().map(|(k, v)| format!("{}: {}", py_repr_str(k), py_repr(v))).collect::<Vec<_>>().join(", ")),
    }
}

/// python str(v)
pub fn py_str(v: &J) -> String {
    match v {
        J::Str(s) => s.clone(),
        other => py_repr(other),
    }
}

/// python json.dumps(v, ensure_ascii=False, sort_keys=True) (", " / ": " separators)
pub fn py_dumps(v: &J) -> String {
    match v {
        J::Null => "null".into(),
        J::Bool(b) => b.to_string(),
        J::Num(n) => py_num(n),
        J::Str(s) => serde_json::to_string(s).unwrap_or_default(),
        J::Arr(a) => format!("[{}]", a.iter().map(py_dumps).collect::<Vec<_>>().join(", ")),
        J::Obj(o) => {
            let mut o: Vec<&(String, J)> = o.iter().collect();
            o.sort_by(|a, b| a.0.cmp(&b.0));
            format!("{{{}}}", o.iter().map(|(k, v)| format!("{}: {}", serde_json::to_string(k).unwrap_or_default(), py_dumps(v))).collect::<Vec<_>>().join(", "))
        }
    }
}

// ---------------------------------------------------------------- small table helpers (any column layout)

pub fn cells(line: &str) -> Vec<String> {
    let s = line.trim();
    let s = s.strip_prefix('|').unwrap_or(s);
    let s = s.strip_suffix('|').unwrap_or(s);
    s.split('|').map(|c| c.trim().to_string()).collect()
}

fn is_sep(line: &str) -> bool {
    let s = line.trim();
    s.starts_with('|') && s.replace('|', "").trim().chars().all(|c| "-: ".contains(c)) && s.contains('-')
}

/// One markdown table: lowercased header columns, header line index, row line indices, the '## ' heading above.
#[derive(Debug, Clone)]
pub struct Table {
    pub head: Vec<String>,
    pub start: usize,
    pub rows: Vec<usize>,
    pub section: String,
}

impl Table {
    pub fn col(&self, c: &str) -> Option<usize> {
        self.head.iter().position(|h| h == c)
    }
}

pub fn tables(text: &str) -> Vec<Table> {
    let lines: Vec<&str> = text.split('\n').collect();
    let (mut out, mut section, mut i) = (Vec::new(), String::new(), 0);
    while i < lines.len() {
        let ln = lines[i];
        if ln.starts_with("## ") {
            section = ln.trim().to_string();
        }
        if ln.trim().starts_with('|') && i + 1 < lines.len() && is_sep(lines[i + 1]) {
            let mut t = Table { head: cells(ln).iter().map(|c| c.to_lowercase()).collect(), start: i, rows: vec![], section: section.clone() };
            let mut j = i + 2;
            while j < lines.len() && lines[j].trim().starts_with('|') {
                t.rows.push(j);
                j += 1;
            }
            out.push(t);
            i = j;
            continue;
        }
        i += 1;
    }
    out
}

/// GM typography in ids/tags/classes -> ASCII: U+2010-2014 and U+2212 -> '-', NBSP -> space. Twin: python ascii_text.
pub fn ascii_text(s: &str) -> String {
    s.chars().map(|c| match c { '\u{2010}'..='\u{2014}' | '\u{2212}' => '-', '\u{a0}' => ' ', o => o }).collect()
}

/// ascii_text deep over a change (keys and strings). Twin: python ascii_text on dict/list/str.
pub fn ascii_j(v: &J) -> J {
    match v {
        J::Str(s) => J::Str(ascii_text(s)),
        J::Arr(a) => J::Arr(a.iter().map(ascii_j).collect()),
        J::Obj(o) => J::Obj(o.iter().map(|(k, x)| (ascii_text(k), ascii_j(x))).collect()),
        other => other.clone(),
    }
}

/// A file the GM writes: only its table rows are normalized (prose is left alone). Twin: python ascii_table.
pub fn ascii_table(text: &str) -> String {
    text.split('\n').map(|ln| if ln.trim_start().starts_with('|') { ascii_text(ln) } else { ln.to_string() }).collect::<Vec<_>>().join("\n")
}

/// One table cell: single line, no bare pipe.
pub fn clean(v: &str) -> String {
    v.split_whitespace().collect::<Vec<_>>().join(" ").replace('|', "/")
}

fn cleanj(v: &J) -> String {
    clean(&py_str(v))
}

fn row_line(head: &[String], get: impl Fn(&str) -> String) -> String {
    format!("| {} |", head.iter().map(|c| get(c)).collect::<Vec<_>>().join(" | "))
}

pub(crate) fn turn_col(head: &[String]) -> Option<String> {
    ["turn", "last_touched", "since"].iter().find(|c| head.iter().any(|h| h == *c)).map(|c| c.to_string())
}

fn take(s: &str, n: usize) -> String {
    s.chars().take(n).collect()
}

// ---------------------------------------------------------------- numbers

fn num_prefix(s: &str) -> Option<&str> {
    // -?\d+(?:\.\d+)? at the start
    let b = s.as_bytes();
    let mut i = usize::from(b.first() == Some(&b'-'));
    let d0 = i;
    while i < b.len() && b[i].is_ascii_digit() {
        i += 1;
    }
    if i == d0 {
        return None;
    }
    if i + 1 < b.len() && b[i] == b'.' && b[i + 1].is_ascii_digit() {
        i += 1;
        while i < b.len() && b[i].is_ascii_digit() {
            i += 1;
        }
    }
    Some(&s[..i])
}

pub fn num(v: Option<&str>) -> Option<f64> {
    let s = v?.trim().replace(',', "");
    num_prefix(&s).filter(|p| p.len() == s.len()).and_then(|p| p.parse().ok())
}

fn numj(v: Option<&J>) -> Option<f64> {
    v.and_then(|v| if *v == J::Null { None } else { num(Some(&py_str(v))) })
}

pub fn fmt(v: f64) -> String {
    if v.fract() == 0.0 && v.is_finite() {
        format!("{}", v as i64)
    } else {
        let s = format!("{v:.2}");
        s.trim_end_matches('0').trim_end_matches('.').to_string()
    }
}

/// STATE fields, first wins (python engine_native.state_map over text).
pub fn state_map_text(text: &str) -> Vec<(String, String)> {
    let mut m: Vec<(String, String)> = Vec::new();
    for (k, v) in crate::core::validate::md_fields_text(text) {
        if !m.iter().any(|(x, _)| *x == k) {
            m.push((k, v));
        }
    }
    m
}

fn sget<'a>(m: &'a [(String, String)], k: &str) -> Option<&'a str> {
    m.iter().find(|(x, _)| x == k).map(|(_, v)| v.as_str())
}

// ---------------------------------------------------------------- the unfinished hero (test 1c)

/// The leading number of a cell (python NUM.match: -?\d+(\.\d+)?).
fn lead_number(s: &str) -> Option<f64> {
    let c: Vec<char> = s.chars().collect();
    let mut i = usize::from(c.first() == Some(&'-'));
    let d0 = i;
    while i < c.len() && c[i].is_ascii_digit() { i += 1; }
    if i == d0 { return None; }
    if i + 1 < c.len() && c[i] == '.' && c[i + 1].is_ascii_digit() {
        i += 1;
        while i < c.len() && c[i].is_ascii_digit() { i += 1; }
    }
    c[..i].iter().collect::<String>().parse().ok()
}

/// test 1c code guard: play never runs on an unfinished hero. CHARACTER.md still an unlocked draft (LOCKED false)
/// with every attribute 0 -> the hero's role words (profession / role / class rows, skillatoms roles) pick a primary
/// (3) and a secondary (2) attribute, the rest get 1; the sheet is locked. "" when the sheet is fine (or missing),
/// else a note of what code set. Twin: python records.hero_fallback.
/// ponytail: a keyword spread, not a synthesis; the GM's own P4 (the setup brief) is the real path.
pub fn hero_fallback(root: &Path) -> String {
    use crate::power::skillatoms as sa;
    let f = Files { root, over: BTreeMap::new() };
    let text = f.read("CHARACTER.md");
    let mut lines: Vec<String> = text.split('\n').map(str::to_string).collect();
    let locked_at = lines.iter().position(|l| {
        let c = cells(l);
        l.starts_with('|') && c.len() >= 2 && c[0].eq_ignore_ascii_case("locked") && c[1].eq_ignore_ascii_case("false")
    });
    let Some(li) = locked_at else { return String::new() };
    let tbs = tables(&text);
    let Some(t) = tbs.iter().find(|t| t.head.len() >= 2 && t.head[..2] == ["attribute", "rating"]) else { return String::new() };
    if t.rows.is_empty() { return String::new(); }
    let rows: Vec<Vec<String>> = t.rows.iter().map(|&i| cells(&lines[i])).collect();
    let words: Vec<String> = rows.iter().filter(|c| !c.is_empty() && !c[0].is_empty()).map(|c| c[0].clone()).collect();
    if words.is_empty() || rows.iter().any(|c| c.len() > 1 && lead_number(&c[1]).is_some_and(|n| n != 0.0)) {
        return String::new();
    }
    let fields: Vec<Vec<String>> = tbs.iter().filter(|t2| t2.head.len() >= 2 && t2.head[..2] == ["field", "value"])
        .flat_map(|t2| t2.rows.iter().map(|&i| cells(&lines[i]))).filter(|c| c.len() > 1).collect();
    if !fields.iter().any(|c| c[0].to_lowercase() == "name" && !c[1].is_empty()) { // no name yet: a questionnaire still running
        return String::new();
    }
    let role = fields.iter().filter(|c| ["profession", "role", "class"].contains(&c[0].to_lowercase().as_str()))
        .map(|c| c[1].clone()).collect::<Vec<_>>().join(" ");
    let atoms: Vec<String> = sa::validate(&serde_json::json!(role.split_whitespace().collect::<Vec<_>>()))["atoms"]
        .as_array().into_iter().flatten().filter_map(|a| a.as_str().map(str::to_string)).collect();
    let mut got = sa::roles(&atoms);
    got.extend(["force".to_string(), "finesse".to_string()]);
    let camp = state_map_text(&f.read("CAMPAIGN.md"));
    let mut rm = crate::power::power::parse_roles(sget(&camp, "role_map").unwrap_or(""));
    if rm.as_object().is_none_or(|o| o.is_empty()) { rm = sa::role_map(&serde_json::json!(words)); } // CAMPAIGN.md first
    let word = |r: &str| rm[r].as_str().filter(|w| !w.is_empty()).map(str::to_string);
    let first = word(&got[0]).unwrap_or_else(|| words[0].clone());
    let second = got[1..].iter().filter_map(|r| word(r)).find(|w| *w != first)
        .or_else(|| words.iter().find(|w| **w != first).cloned()).unwrap_or_default();
    for (&i, c) in t.rows.iter().zip(&rows) {
        let score = if c[0] == first { 3 } else if c[0] == second { 2 } else { 1 };
        let mut cs = vec![c[0].clone(), score.to_string()];
        cs.extend(c.iter().skip(2).cloned());
        lines[i] = format!("| {} |", cs.join(" | "));
    }
    let l = &lines[li];
    let k = l.to_lowercase().find("locked").unwrap_or(0);
    let at = k + l.to_lowercase()[k..].find("false").unwrap_or(0);
    lines[li] = format!("{}true{}", &l[..at], &l[at + 5..]);
    if let Some(h) = lines.iter_mut().find(|l| l.starts_with("# CHARACTER") && l.contains("(draft)")) {
        let i = h.find("(draft)").unwrap_or(0);
        *h = format!("{}{}", h[..i].trim_end(), &h[i + 7..]);
    }
    let _ = crate::core::store::write(&root.join("CHARACTER.md"), lines.join("\n"));
    format!("{first} 3, {second} 2, the rest 1; CHARACTER.md locked")
}

// ---------------------------------------------------------------- the save, through an overlay

struct Files<'a> {
    root: &'a Path,
    over: BTreeMap<String, String>,
}

impl Files<'_> {
    fn read(&self, rel: &str) -> String {
        if let Some(t) = self.over.get(rel) {
            return t.clone();
        }
        let p = self.root.join(rel);
        if !crate::core::store::is_file(&p) {
            return String::new();
        }
        let b = crate::core::store::read(&p).unwrap_or_default();
        String::from_utf8_lossy(&b).replace("\r\n", "\n").replace('\r', "\n") // read_text: universal newlines
    }
    fn write(&mut self, rel: &str, text: String) {
        self.over.insert(rel.to_string(), text);
    }
}

type Rej = String;

fn path(rel: Option<&J>) -> Result<String, Rej> {
    let raw = rel.filter(|v| v.truthy()).map(py_str).unwrap_or_default();
    let rel = raw.replace('\\', "/");
    let rel = rel.trim().trim_start_matches('/').to_string();
    let parts: Vec<&str> = rel.split('/').filter(|p| !p.is_empty() && *p != ".").collect();
    if parts.is_empty() || parts.iter().any(|p| *p == ".." || p.starts_with('.')) || parts[0].contains(':') {
        return Err(format!("bad path: {}", py_repr_str(&rel)));
    }
    if !parts[parts.len() - 1].to_lowercase().ends_with(".md") {
        return Err(format!("not a save file: {}", py_repr_str(&rel)));
    }
    Ok(parts.join("/"))
}

/// A finite number of a sane size (NaN / infinity would poison the save). Twin: python records._usable.
fn usable(v: Option<f64>, what: &str) -> Result<(), Rej> {
    if v.is_some_and(|x| !(x.abs() < 1e12)) { Err(format!("{what}: not a usable number")) } else { Ok(()) }
}

/// Why a change request may not turn `old` into `new` (None = it may), whatever op it used: the turn files, the dice
/// ledger, the app's own STATE / CAMPAIGN fields, money below zero. Twin: python records.app_owned.
fn app_owned(rel: &str, old: &str, new: &str) -> Option<String> {
    let low = rel.to_lowercase();
    if low.starts_with("ledger/") || low.starts_with("turns/") {
        return Some(format!("{rel} is written by the app"));
    }
    let (name, keys): (&str, &[&str]) = match low.as_str() {
        "state.md" => ("STATE.md", &["last_turn", "save_revision", "rng_cursor"]),
        "campaign.md" => ("CAMPAIGN.md", &["rng_seed"]),
        _ => return None,
    };
    if rel != name {
        return Some(format!("{rel}: the file is {name}"));
    }
    let (a, b) = (state_map_text(old), state_map_text(new));
    for k in keys {
        let was = sget(&a, k).unwrap_or("");
        if !was.is_empty() && was != sget(&b, k).unwrap_or("") {
            return Some(format!("{k} is the app's"));
        }
    }
    if name == "STATE.md" {
        let ((key, had), (key2, has)) = (crate::world::needs::coins(&a), crate::world::needs::coins(&b));
        if !key.is_empty() && had.is_some() && (key2 != key || has.is_none()) {
            return Some(format!("{key}: the purse must stay a number"));
        }
        if !key2.is_empty() && has.is_some_and(|h| h < 0 && h < had.unwrap_or(0)) {
            return Some(format!("not enough {key2}: {} carried", had.unwrap_or(0)));
        }
        for field in ["tracks", "resources"] { // a whole-line rewrite: each meter it changes stays a number in 0..max
            let kept: Vec<&str> = sget(&a, field).unwrap_or("").split(',').map(str::trim).collect();
            for part in sget(&b, field).unwrap_or("").split(',').map(str::trim).filter(|p| !kept.contains(p)) {
                let v = part.split_once('=').map_or("", |(_, v)| v.trim());
                let word = v.to_lowercase();
                let word = word.trim_start_matches(['+', '-']).split('/').next().unwrap_or("").trim();
                let out = max_of(v).zip(num_prefix(v).and_then(|n| n.parse::<f64>().ok())).is_some_and(|(m, x)| x < 0.0 || x > m);
                if ["nan", "inf", "infinity"].contains(&word) || out {
                    return Some(format!("{part}: not a usable value"));
                }
            }
        }
    }
    None
}

fn stem(rel: &str) -> &str {
    &rel[..rel.len() - 3]
}

fn sval(c: &J, k: &str, default: &str) -> String {
    c.get(k).map_or(default.to_string(), py_str)
}

fn stat(f: &Files, c: &J) -> Result<(String, String), Rej> {
    let key = sval(c, "key", "").trim().to_lowercase();
    if key.is_empty() {
        return Err("stat: no key".into());
    }
    if !c.has("delta") && !c.has("set") {
        return Err(format!("stat {key}: needs delta or set"));
    }
    let bad = || format!("stat {key}: delta/set must be a number");
    // small models write "set": "coins - 3" for a spend: that is delta -3. Twin: python _stat
    let rel = (!c.has("delta")).then(|| c.get("set").map(py_str)).flatten().and_then(|s| {
        let t = s.trim();
        let rest = t.get(..key.len()).filter(|h| h.eq_ignore_ascii_case(&key)).map(|_| t[key.len()..].trim_start())?;
        let sign = match rest.chars().next()? { '-' => -1.0, '+' => 1.0, _ => return None };
        let n = rest[1..].trim();
        (!n.is_empty() && n.chars().all(|ch| ch.is_ascii_digit() || ch == '.')).then(|| n.parse::<f64>().ok()).flatten().map(|v| sign * v)
    });
    let delta = match (rel, c.get("delta")) { (Some(d), _) => Some(d), (None, Some(v)) => Some(v.float().ok_or_else(bad)?), _ => None };
    let setv = match c.get("set") { Some(_) if rel.is_some() => None, Some(v) => Some(v.float().ok_or_else(bad)?), None => None };
    // "grow": the bar's max rises (code ops only: a realm breakthrough, ascend.rs)
    let grow = match c.get("grow").filter(|v| v.truthy()) {
        Some(v) => v.float().ok_or_else(|| format!("stat {key}: grow must be a number"))?.max(0.0),
        None => 0.0,
    };
    for x in [delta, setv, Some(grow)] {
        usable(x, &format!("stat {key}"))?;
    }
    let state = f.read("STATE.md");
    let st = state_map_text(&state);
    let new_val = |old: f64, mx: Option<f64>| {
        let mut v = setv.unwrap_or_else(|| old + delta.unwrap_or(0.0));
        if let Some(m) = mx {
            v = v.min(m).max(0.0);
        }
        v
    };
    let is_new = c.get("new").is_some_and(J::truthy);
    if key == "dp" {
        let old = num(sget(&st, "dp"));
        if old.is_none() && !is_new {
            return Err("stat dp: STATE has no numeric dp".into());
        }
        let v = new_val(old.unwrap_or(0.0), None);
        return Ok((patch_row(&state, "dp", &fmt(v)), format!("STATE.dp | {} -> {}", old.map_or("-".into(), fmt), fmt(v))));
    }
    for (field, with_max) in [("tracks", true), ("resources", false)] {
        let mut parts: Vec<String> = sget(&st, field).unwrap_or("").split(',').map(|p| p.trim().to_string()).filter(|p| !p.is_empty()).collect();
        for i in 0..parts.len() {
            let part = parts[i].clone();
            let (name, rest) = part.split_once('=').unwrap_or((&part, ""));
            if name.trim().to_lowercase() != key {
                continue;
            }
            let Some(m) = num_prefix(rest.trim()) else {
                return Err(format!("stat {key}: {field} value {} is not a number", py_repr_str(rest.trim())));
            };
            let old: f64 = m.parse().unwrap_or(0.0);
            let mut mx = if with_max { max_of(rest) } else { None };
            let mut rest = rest.to_string();
            if let (Some(mv), Some((a, b)), true) = (mx, max_span(&rest), grow != 0.0) {
                mx = Some(mv + grow);
                rest = format!("{}{}{}", &rest[..a], fmt(mv + grow), &rest[b..]);
            }
            let v = new_val(old, mx);
            parts[i] = format!("{}={}", name.trim(), rest.trim().replacen(m, &fmt(v), 1));
            return Ok((patch_row(&state, field, &parts.join(", ")), format!("STATE.{field}.{} | {} -> {}", name.trim(), fmt(old), fmt(v))));
        }
    }
    if is_new {
        let mxv = c.get("max").filter(|m| **m != J::Null);
        let field = if mxv.is_some() { "tracks" } else { "resources" };
        let mut v = setv.or(delta).unwrap_or(0.0);
        if let Some(m) = mxv {
            let mx = m.float().ok_or_else(|| format!("stat {key}: max must be a number"))?;
            usable(Some(mx), &format!("stat {key}"))?;
            if mx <= 0.0 {
                return Err(format!("stat {key}: max must be above 0"));
            }
            v = v.min(mx).max(0.0);
        }
        let mut cell = format!("{key}={}", fmt(v));
        if let Some(m) = mxv {
            cell += &format!("/{}", fmt(m.float().ok_or_else(|| format!("stat {key}: max must be a number"))?));
        }
        let cur = sget(&st, field).unwrap_or("");
        let val = format!("{}{cell}", if cur.trim().is_empty() { "" } else { ", " });
        return Ok((patch_row(&state, field, &format!("{cur}{val}")), format!("STATE.{field}.{key} | added {cell}")));
    }
    Err(format!("stat {key}: not in STATE tracks/resources/dp (set \"new\": true to add it)"))
}

/// \s*-?\d+(\.\d+)?\s*/\s*(\d+(\.\d+)?) at the start of `rest` -> the max
/// The byte span of the max in "v/max" (max_of's number).
fn max_span(rest: &str) -> Option<(usize, usize)> {
    let s = rest.trim_start();
    let a = num_prefix(s)?;
    let t = s[a.len()..].trim_start().strip_prefix('/')?.trim_start();
    let b = num_prefix(t).filter(|b| !b.starts_with('-'))?;
    let st = b.as_ptr() as usize - rest.as_ptr() as usize;
    Some((st, st + b.len()))
}

fn max_of(rest: &str) -> Option<f64> {
    let s = rest.trim_start();
    let a = num_prefix(s)?;
    let s = s[a.len()..].trim_start().strip_prefix('/')?.trim_start();
    let b = num_prefix(s).filter(|b| !b.starts_with('-'))?;
    b.parse().ok()
}

fn field(f: &Files, c: &J) -> Result<(String, String, String), Rej> {
    let rel = path(Some(c.get("file").unwrap_or(&J::s("STATE.md"))))?;
    if !TOP_FILES_EDITABLE.contains(&rel.as_str()) {
        return Err(format!("field: {rel} is not a field/value file ({})", TOP_FILES_EDITABLE.join(", ")));
    }
    let key = sval(c, "key", "").trim().to_string();
    let Some(value) = c.get("value").filter(|_| !key.is_empty()) else { return Err("field: needs key and value".into()) };
    if rel == "STATE.md" && ["last_turn", "save_revision", "rng_cursor"].contains(&key.to_lowercase().as_str()) {
        return Err(format!("field: {key} is the app's (Records keeps it)"));
    }
    if rel == "STATE.md" && key.to_lowercase() == "equipped" { // B4b: worn gear must be carried (the bag)
        let owned: Vec<String> = crate::items::charsheet::parse(f.root).items.iter().map(|i| i.item.to_lowercase()).collect();
        let bad: Vec<String> = py_str(value).split(';').filter_map(|p| p.split_once('=')).map(|x| x.1.trim().to_string())
            .filter(|n| !n.is_empty() && !owned.contains(&n.to_lowercase())).collect();
        if !bad.is_empty() {
            return Err(format!("field: equipped names {}, not carried (buy, take or loot it first)", bad.join(", ")));
        }
    }
    let mut text = f.read(&rel);
    if text.is_empty() {
        text = "| field | value |\n|---|---|\n".into();
    }
    let v = cleanj(value);
    Ok((rel.clone(), patch_row(&text, &key, &v), format!("{}.{key} | -> {}", stem(&rel), take(&v, 120))))
}

const HERO_IDS: &[&str] = &["@protagonist", "@hero", "hero", "protagonist"];
const SAME_STOP: &[&str] = &["that", "this", "with", "from", "have", "were", "they", "their", "there", "them", "into",
                             "your", "about", "still", "been", "will", "which", "when", "where", "what"];

/// Content words of a fact, 5-letter prefixes (a cheap stem). Twin: records.py _gist.
pub(crate) fn gist(text: &str) -> std::collections::BTreeSet<String> {
    text.to_lowercase().split(|c: char| !(c.is_ascii_lowercase() || c.is_ascii_digit()))
        .filter(|w| w.len() >= 4 && !SAME_STOP.contains(w)).map(|w| w.chars().take(5).collect()).collect()
}

/// Two facts' gists say the same fact: >= 3 shared content words covering at least half of the shorter. The write
/// guard (same_fact) and MEMORY's read-time dedupe (memory::fact_rows) both use it. Twin: records.py same_gist.
pub(crate) fn same_gist(a: &std::collections::BTreeSet<String>, b: &std::collections::BTreeSet<String>) -> bool {
    let n = a.intersection(b).count();
    n >= 3 && n * 2 >= a.len().min(b.len())
}

/// The player asks about their own memory: such a turn may not rewrite a saved fact. Twin: records.py recall_turn.
pub fn recall_turn(player: &str) -> bool {
    let low = player.to_lowercase();
    let words: Vec<&str> = low.split(|c: char| !(c.is_alphanumeric() || c == '_')).collect();
    words.iter().any(|w| ["remember", "recall", "recollect", "remind"].contains(w))
        || (player.contains('?') && words.iter().any(|w| ["i", "my", "me", "mine"].contains(w)))
}

/// The hero's saved KNOWLEDGE fact a new one restates or updates -> (its column, its text): >= 3 shared content words
/// covering at least half of the shorter fact (best overlap, then the newest row). Twin: records.py same_fact.
pub fn same_fact(text: &str, fact: &str) -> Option<(String, String)> {
    use crate::core::validate::{FACT, HOLDER, KLASS};
    let new = gist(fact);
    let (mut best, mut score) = (None, (0usize, 0.0f64));
    let lines: Vec<&str> = text.split('\n').collect();
    for t in tables(text) {
        let h = &t.head;
        let at = |names: &[&str]| names.iter().find_map(|n| h.iter().position(|x| x == n));
        let (Some(hc), Some(fc)) = (at(HOLDER), at(FACT)) else { continue };
        let kc = at(KLASS);
        for &i in &t.rows {
            let cs = cells(lines[i]);
            if fc >= cs.len() || !HERO_IDS.contains(&cs.get(hc).map(String::as_str).unwrap_or(""))
                || kc.map_or(false, |k| cs.get(k).map(String::as_str) == Some("gm-secret")) {
                continue;
            }
            let old = gist(&cs[fc]);
            let n = new.intersection(&old).count();
            let s = (n, n as f64 / old.len().max(1) as f64);
            if same_gist(&new, &old) && (s.0 > score.0 || (s.0 == score.0 && s.1 >= score.1)) {
                best = Some((h[fc].clone(), cs[fc].clone()));
                score = s;
            }
        }
    }
    best
}

fn row(f: &Files, c: &J, turn: &str, player: &str) -> Result<(String, String, String), Rej> {
    let rel = path(c.get("file"))?;
    let mut values: Vec<(String, J)> = Vec::new();
    if let Some(J::Obj(o)) = c.get("values") {
        for (k, v) in o {
            put(&mut values, &k.trim().to_lowercase(), v.clone());
        }
    }
    let mut mtch: Vec<(String, J)> = Vec::new();
    if let Some(J::Obj(o)) = c.get("match") {
        for (k, v) in o {
            put(&mut mtch, &k.trim().to_lowercase(), J::Str(py_str(v).trim().to_string()));
        }
    }
    if values.is_empty() {
        return Err(format!("row {rel}: no values"));
    }
    if let Some((_, cl)) = values.iter_mut().find(|(k, _)| k == "class") {
        // full: class names models write for a real class (the 1c recall alias, now for every KNOWLEDGE row)
        let low = py_str(cl).trim().to_lowercase();
        if let Some((_, to)) = CLASS_ALIAS.iter().find(|(a, _)| *a == low) {
            *cl = J::Str(to.to_string());
        } else if !CLASSES.contains(&py_str(cl).trim()) { // a made-up class lost the fact: keep it, never leak it. Twin: _row
            let to = if ["secret", "gm", "hidden"].iter().any(|w| low.contains(w)) { "gm-secret" } else { "character-known" };
            *cl = J::Str(to.into());
        }
    }
    if rel == "JOURNAL.md" { // full-3: a journal kept as a table holds no hidden fact either (append). Twin: _row
        let leak = secret_leak_text(&f.read("GM_SECRET.md"), &values.iter().map(|(_, v)| py_str(v)).collect::<Vec<_>>().join(" "));
        if !leak.is_empty() {
            return Err(format!("row {rel}: that is a gm-secret not revealed in play ({})", leak.chars().take(60).collect::<String>()));
        }
    }
    if rel == "KNOWLEDGE.md" {
        let get = |k: &str| values.iter().find(|(x, _)| x == k).map(|(_, v)| py_str(v).trim().to_string());
        let owner = get("owner").unwrap_or_else(|| "@protagonist".into());
        if get("class").as_deref() != Some("gm-secret") && ["@protagonist", "@hero", "hero", "protagonist"].contains(&owner.as_str()) {
            let all = values.iter().map(|(_, v)| py_str(v)).collect::<Vec<_>>().join(" ");
            let leak = secret_leak_text(&f.read("GM_SECRET.md"), &all);
            if !leak.is_empty() { // full-3: the hero learns a hidden fact only when play reveals it, never by a write
                return Err(format!("row {rel}: that is a gm-secret not revealed in play ({})", leak.chars().take(60).collect::<String>()));
            }
            let clash = world_conflict_text(&f.read("WORLD.md"), &all);
            if !clash.is_empty() { // full-5: the world's canon wins over a mis-told number
                return Err(format!("row {rel}: contradicts the world fact ({})", clash.chars().take(80).collect::<String>()));
            }
        }
    }
    if let Some((_, cl)) = values.iter().find(|(k, _)| k == "class") {
        if !CLASSES.contains(&py_str(cl).trim()) {
            return Err(format!("row {rel}: class must be one of {}", CLASSES.join(", ")));
        }
    }
    // write guard (research-pilot.md): a fact the hero already holds is superseded in place (latest state wins), and
    // a turn that only asks the hero's memory may not rewrite it. Twin: records.py _row.
    if rel == "KNOWLEDGE.md" && mtch.is_empty() {
        let get = |k: &str| values.iter().find(|(x, _)| x == k).map(|(_, v)| py_str(v).trim().to_string());
        let owner = get("owner").filter(|s| !s.is_empty()).unwrap_or_else(|| "@protagonist".into());
        let fk = crate::core::validate::FACT.iter().find(|k| get(k).map_or(false, |v| !v.is_empty())).map(|k| k.to_string());
        if get("class").as_deref() != Some("gm-secret") && HERO_IDS.contains(&owner.as_str()) {
            if let Some(fk) = fk {
                let fact = values.iter().find(|(x, _)| *x == fk).map(|(_, v)| py_str(v)).unwrap_or_default();
                if let Some((col, old)) = same_fact(&f.read(&rel), &fact) {
                    if recall_turn(player) {
                        return Err(format!("row {rel}: a recall turn restates a saved fact, it does not change it ({})",
                                           old.chars().take(60).collect::<String>()));
                    }
                    if col != fk {
                        let i = values.iter().position(|(x, _)| *x == fk).unwrap();
                        let (_, v) = values.remove(i);
                        values.push((col.clone(), v));
                    }
                    mtch.push((col, J::Str(old)));
                }
            }
        }
    }
    let mut text = f.read(&rel);
    // the table this row needs (a heading + header), made once, here only (twin: records.py _row)
    let create = c.get("create").filter(|v| v.truthy()).map(py_str).unwrap_or_default();
    if !create.is_empty() && !tables(&text).iter().any(|t| mtch.iter().chain(values.iter()).all(|(k, _)| t.head.contains(k))) {
        if !text.is_empty() && !text.ends_with('\n') {
            text.push('\n');
        }
        text.push_str(&create);
    }
    if text.is_empty() {
        if !mtch.is_empty() {
            return Err(format!("row {rel}: no such file to update"));
        }
        // a new campaign has no KNOWLEDGE.md / THREADS.md yet: start the table with this row's columns (+ turn)
        let mut cols: Vec<String> = values.iter().map(|(k, _)| k.clone()).collect();
        if turn_col(&cols).is_none() {
            cols.push("turn".into());
        }
        let file = rel.rsplit('/').next().unwrap_or(&rel);
        let st = file.rfind('.').map_or(file, |i| &file[..i]).to_uppercase();
        text = format!("# {st}\n\n| {} |\n|{}\n", cols.join(" | "), "---|".repeat(cols.len()));
    }
    // the table that has every match column and the most value columns; value columns it lacks are dropped (noted)
    let fits = |t: &Table| values.iter().filter(|(k, _)| t.head.contains(k)).count();
    let mut cands: Vec<Table> = tables(&text).into_iter()
        .filter(|t| mtch.iter().all(|(k, _)| t.head.contains(k)) && fits(t) > 0).collect();
    if let Some(tb) = c.get("table").filter(|t| t.truthy()) {
        let tb = py_str(tb).trim().to_lowercase();
        cands.retain(|t| t.section.to_lowercase() == tb);
    }
    let mut best: Option<Table> = None;
    for t in cands {
        if best.as_ref().map_or(true, |b| fits(&t) > fits(b)) {
            best = Some(t);
        }
    }
    let Some(t) = best else {
        let mut want: Vec<String> = values.iter().chain(mtch.iter()).map(|(k, _)| k.clone()).collect();
        want.sort();
        want.dedup();
        return Err(format!("row {rel}: no table with columns {}", want.join(", ")));
    };
    let dropped: Vec<String> = values.iter().filter(|(k, _)| !t.head.contains(k)).map(|(k, _)| k.clone()).collect();
    values.retain(|(k, _)| t.head.contains(k));
    let mut lines: Vec<String> = text.split('\n').map(String::from).collect();
    let tc = turn_col(&t.head);
    if let Some(tc) = &tc {
        if !values.iter().any(|(k, _)| k == tc) {
            values.push((tc.clone(), J::s(turn)));
        }
    }
    let mut what;
    if !mtch.is_empty() {
        let hit: Vec<usize> = t.rows.iter().copied().filter(|&i| {
            let cs = cells(&lines[i]);
            mtch.iter().all(|(k, v)| t.col(k).is_some_and(|ix| ix < cs.len() && J::Str(cs[ix].clone()) == *v))
        }).collect();
        let Some(&i) = hit.last() else {
            return Err(format!("row {rel}: no row matching {}", py_repr(&J::Obj(mtch))));
        };
        let mut old: Vec<(String, J)> = Vec::new();
        for (h, cv) in t.head.iter().zip(cells(&lines[i])) {
            put(&mut old, h, J::Str(cv));
        }
        for (k, v) in &values {
            put(&mut old, k, v.clone());
        }
        lines[i] = row_line(&t.head, |c| old.iter().find(|(k, _)| k == c).map_or(String::new(), |(_, v)| cleanj(v)));
        what = format!("{} row {} | updated", stem(&rel), mtch.iter().map(|(k, v)| format!("{k}={}", py_str(v))).collect::<Vec<_>>().join(", "));
    } else {
        let at = t.rows.last().map_or(t.start + 2, |r| r + 1);
        lines.insert(at, row_line(&t.head, |c| values.iter().find(|(k, _)| k == c).map_or(String::new(), |(_, v)| cleanj(v))));
        let desc: Vec<String> = values.iter().filter(|(k, _)| Some(k) != tc.as_ref()).map(|(k, v)| format!("{k}={}", py_str(v))).collect();
        what = format!("{} += | {}", stem(&rel), take(&clean(&desc.join("; ")), 160));
    }
    if !dropped.is_empty() {
        what += &format!(" (dropped columns: {})", dropped.join(", "));
    }
    Ok((rel, lines.join("\n"), what))
}

/// recall-upgrades.md: a LINKS.md row (text | id | turn); the same phrase + id again is a no-op. Twin: records.py _link.
fn link(f: &Files, c: &J, turn: &str) -> Result<(String, String, String), Rej> {
    let raw = c.get("id");
    let Some(lid) = raw.filter(|v| v.truthy()).map(py_str).and_then(|v| crate::memory::graph::link_id(&v)) else {
        return Err(format!("link: id must be one entity id like loc:old-bridge or npc:the-ferryman (got {})",
                           py_repr(raw.unwrap_or(&J::Null))));
    };
    let text = c.get("text").filter(|v| v.truthy()).map_or(String::new(), cleanj);
    if crate::memory::graph::link_alias(&text).is_empty() || text.chars().count() > LINK_TEXT_MAX {
        return Err(format!("link: text must be 3..{LINK_TEXT_MAX} chars"));
    }
    let old = f.read("LINKS.md");
    let lines: Vec<&str> = old.split('\n').collect();
    let want = [text.to_lowercase(), lid.clone()];
    if tables(&old).iter().any(|t| t.head.len() >= 2 && t.head[..2] == ["text", "id"]
        && t.rows.iter().any(|&i| cells(lines[i]).iter().take(2).map(|x| x.to_lowercase()).eq(want.iter().cloned()))) {
        return Ok((String::new(), String::new(), format!("LINKS | {text} = {lid} | already linked")));
    }
    let mut req = vec![("file".to_string(), J::s("LINKS.md")),
                       ("values".to_string(), J::Obj(vec![("text".into(), J::s(&text)), ("id".into(), J::s(&lid))]))];
    if old.is_empty() {
        req.push(("create".into(), J::s("# LINKS\n\n| text | id | turn |\n|---|---|---|\n")));
    }
    let (rel, new, _) = row(f, &J::Obj(req), turn, "")?;
    Ok((rel, new, format!("LINKS += | {text} = {lid}")))
}

fn section(f: &Files, c: &J) -> Result<(String, String, String), Rej> {
    let rel = path(c.get("file"))?;
    let heading = sval(c, "heading", "").trim().to_string();
    if !heading.starts_with("## ") {
        return Err(format!("section {rel}: heading must start with '## '"));
    }
    let text = replace_section(&f.read(&rel), &heading, &sval(c, "text", ""));
    Ok((rel.clone(), text, format!("{} {heading} | written", stem(&rel))))
}

fn append(f: &Files, c: &J) -> Result<(String, String, String), Rej> {
    let rel = path(c.get("file"))?;
    let add = sval(c, "text", "");
    if add.trim().is_empty() {
        return Err(format!("append {rel}: empty text"));
    }
    // full-3: the hero's journal holds what play revealed, never a GM_SECRET hidden fact (as KNOWLEDGE rows). Twin: _append
    let leak = if rel == "JOURNAL.md" { secret_leak_text(&f.read("GM_SECRET.md"), &add) } else { String::new() };
    if !leak.is_empty() {
        return Err(format!("append {rel}: that is a gm-secret not revealed in play ({})", leak.chars().take(60).collect::<String>()));
    }
    let old = f.read(&rel);
    let sep = if old.is_empty() || old.ends_with('\n') { "" } else { "\n" };
    let text = format!("{old}{sep}{}\n", add.trim_end_matches('\n'));
    // JOURNAL's line is what MEMORY quotes as a scene: at 120 it lost the stash's new place. Twin: records.py _append.
    let cap = if rel == "JOURNAL.md" { 400 } else { 120 };
    Ok((rel.clone(), text, format!("{} += | {}", stem(&rel), take(&clean(&add), cap))))
}

fn item(f: &Files, c: &J) -> Result<(String, String, String), Rej> {
    let name = clean(&sval(c, "name", ""));
    if name.is_empty() {
        return Err("item: no name".into());
    }
    let text = f.read("CHARACTER.md");
    let Some(t) = tables(&text).into_iter().find(|t| t.head.iter().any(|h| h == "item")) else {
        return Err("item: CHARACTER.md has no item table".into());
    };
    let mut lines: Vec<String> = text.split('\n').map(String::from).collect();
    let col = t.col("item").unwrap_or(0);
    let hit: Vec<usize> = t.rows.iter().copied().filter(|&i| {
        let cs = cells(&lines[i]);
        cs.len() > col && cs[col].to_lowercase() == name.to_lowercase()
    }).collect();
    let ch = "CHARACTER.md".to_string();
    let Some(&i) = hit.first() else {
        if !c.get("new").is_some_and(J::truthy) {
            return Err(format!("item {name}: not carried (set \"new\": true to add it)"));
        }
        let qty = match c.get("qty") { Some(q) => numj(Some(q)), None => Some(1.0) };
        let Some(qty) = qty.filter(|q| *q > 0.0) else { return Err(format!("item {name}: a new item needs qty >= 1")) };
        // live 12-16: an unknown kind ("manual") maps (trade item_kinds) or is misc (python records._item)
        let kind = sval(c, "kind", "misc").trim().to_lowercase();
        let kind = if crate::core::validate::ITEM_KINDS.contains(&kind.as_str()) { kind } else {
            crate::social::trade::d()["item_kinds"][kind.as_str()].as_str().unwrap_or("misc").to_string()
        };
        let row: Vec<(String, String)> = vec![
            ("item".into(), name.clone()), ("qty".into(), fmt(qty)), ("kind".into(), kind),
            ("slot".into(), sval(c, "slot", "pack")), ("note".into(), sval(c, "note", "")),
        ];
        let at = t.rows.last().map_or(t.start + 2, |r| r + 1);
        lines.insert(at, row_line(&t.head, |k| row.iter().find(|(x, _)| x == k).map_or(String::new(), |(_, v)| clean(v))));
        return Ok((ch, lines.join("\n"), format!("CHARACTER.items | + {name} x{}", fmt(qty))));
    };
    let mut row: Vec<(String, String)> = Vec::new();
    for (h, v) in t.head.iter().zip(cells(&lines[i])) {
        match row.iter_mut().find(|(k, _)| k == h) {
            Some(e) => e.1 = v,
            None => row.push((h.clone(), v)),
        }
    }
    let rget = |row: &Vec<(String, String)>, k: &str| row.iter().find(|(x, _)| x == k).map(|(_, v)| v.clone());
    let rset = |row: &mut Vec<(String, String)>, k: &str, v: String| match row.iter_mut().find(|(x, _)| x == k) {
        Some(e) => e.1 = v,
        None => row.push((k.to_string(), v)),
    };
    let mut what: Vec<String> = Vec::new();
    if let Some(q) = c.get("qty") {
        let d = q.float().ok_or_else(|| format!("item {name}: qty must be a number"))?;
        usable(Some(d), &format!("item {name}"))?;
        let old = num(Some(&rget(&row, "qty").unwrap_or_else(|| "1".into()))).filter(|o| *o != 0.0).unwrap_or(1.0);
        let new = old + d;
        if new < 0.0 {
            return Err(format!("item {name}: only {} carried, cannot use {}", fmt(old), fmt(-d)));
        }
        if new == 0.0 {
            lines.remove(i);
            return Ok((ch, lines.join("\n"), format!("CHARACTER.items | - {name} (gone)")));
        }
        if t.head.iter().any(|h| h == "qty") {
            rset(&mut row, "qty", fmt(new));
        }
        what.push(format!("qty {} -> {}", fmt(old), fmt(new)));
    }
    if let Some(slot) = c.get("slot").filter(|s| s.truthy()) {
        if !t.head.iter().any(|h| h == "slot") {
            return Err(format!("item {name}: the item table has no slot column"));
        }
        what.push(format!("slot {} -> {}", rget(&row, "slot").unwrap_or_default(), py_str(slot)));
        rset(&mut row, "slot", cleanj(slot));
    }
    let note = c.get("note").filter(|n| n.truthy());
    if let Some(n) = note {
        rset(&mut row, "note", cleanj(n));
    }
    if what.is_empty() && note.is_none() {
        return Err(format!("item {name}: nothing to change"));
    }
    lines[i] = row_line(&t.head, |k| clean(&rget(&row, k).unwrap_or_default()));
    let w = if what.is_empty() { "note".to_string() } else { what.join("; ") };
    Ok((ch, lines.join("\n"), format!("CHARACTER.items.{name} | {w}")))
}

// ---------------------------------------------------------------- turn file

pub fn turn_no(st: &[(String, String)]) -> u64 {
    let s = sget(st, "last_turn").unwrap_or("");
    let d: String = s.chars().skip_while(|c| !c.is_ascii_digit()).take_while(|c| c.is_ascii_digit()).collect();
    d.parse().unwrap_or(0)
}

/// The next turn number and its file: after STATE last_turn AND every turn file already there (append-only log);
/// TNNNN.md when the newest top-level turn file uses the T prefix, else NNNN.md. Twin: python next_turn.
pub fn next_turn(root: &Path, st: &[(String, String)]) -> (u64, String) {
    let mut turns: Vec<(u64, String)> = crate::core::store::list(&root.join("TURNS")).into_iter().filter(|(_, d)| !d).filter_map(|(n, _)| {
        let s = n.strip_suffix(".md")?;
        let s = s.strip_prefix(['T', 't']).unwrap_or(s);
        if s.is_empty() || !s.bytes().all(|b| b.is_ascii_digit()) {
            return None;
        }
        Some((s.parse().ok()?, n.clone()))
    }).collect();
    turns.sort();
    let n = turns.iter().map(|t| t.0).chain([turn_no(st)]).max().unwrap_or(0) + 1;
    let pre = if turns.last().is_some_and(|t| t.1.starts_with(['T', 't'])) { "T" } else { "" };
    (n, format!("TURNS/{pre}{n:04}.md"))
}

fn ctx_s(ctx: &Value, k: &str) -> Option<String> {
    let v = J::from(ctx.get(k)?);
    v.truthy().then(|| py_str(&v))
}

fn envelope(n: u64, ctx: &Value, deltas: &[String], rejected: &[(String, String)]) -> String {
    let q = |v: &str| format!("\"{}\"", clean(v).replace('"', "'"));
    let mut out: Vec<String> = vec![format!("# T{n:04}"), "".into(), "## Envelope".into(), "| field | value |".into(), "|---|---|".into()];
    for k in ["world_date_before", "mode", "player_input", "intent", "authorized_scope"] {
        if let Some(v) = ctx_s(ctx, k) {
            let v = if k == "player_input" || k == "world_date_before" { q(&v) } else { clean(&v) };
            out.push(format!("| {k} | {v} |"));
        }
    }
    let rolls = ctx.get("rolls").and_then(Value::as_array).cloned().unwrap_or_default();
    if !rolls.is_empty() {
        out.extend(["".into(), "## Resolution".into(), "| check | dice | total | target | degree |".into(), "|---|---|---|---|---|".into()]);
        for r in &rolls {
            let cs: Vec<String> = ["check", "dice", "total", "target", "degree"].iter()
                .map(|k| r.get(*k).map_or(String::new(), |v| cleanj(&J::from(v)))).collect();
            out.push(format!("| {} |", cs.join(" | ")));
        }
    }
    out.extend(["".into(), "## Committed deltas".into(), "| target | change | reason |".into(), "|---|---|---|".into()]);
    out.extend(deltas.iter().map(|d| format!("| {d} |")));
    if !rejected.is_empty() {
        out.extend(["".into(), "## Rejected requests".into(), "| request | why |".into(), "|---|---|".into()]);
        out.extend(rejected.iter().map(|(a, b)| format!("| {} | {} |", take(&clean(a), 160), clean(b))));
    }
    if let Some(w) = ctx_s(ctx, "world_date_after") {
        out.extend(["".into(), "## Close".into(), "| field | value |".into(), "|---|---|".into(), format!("| world_date_after | {} |", q(&w))]);
    }
    out.join("\n") + "\n"
}

// ---------------------------------------------------------------- apply

#[derive(Debug, Clone, PartialEq)]
pub struct Report {
    pub turn: u64,
    pub path: String,
    pub applied: Vec<J>,
    pub rejected: Vec<(String, String)>,
}

impl Report {
    #[allow(dead_code)]
    pub fn to_value(&self) -> Value {
        serde_json::json!({"turn": self.turn, "path": self.path, "applied": self.applied.iter().map(J::to_value).collect::<Vec<_>>(),
                           "rejected": self.rejected.iter().map(|(a, b)| serde_json::json!([a, b])).collect::<Vec<_>>()})
    }
}

/// The turn worked out against the save, nothing written yet: (rel -> new text, report).
pub fn plan(root: &Path, changes: &[J], ctx: &Value) -> (BTreeMap<String, String>, Report) {
    plan_turn(root, changes, ctx, true)
}

/// `plan`; turn_file=false (pipeline turns: BOOKKEEP already wrote this turn): the requests go to the CURRENT turn, no
/// turn file and no last_turn / save_revision / rng_cursor advance (world_date / absolute_day still patched).
pub fn plan_turn(root: &Path, changes: &[J], ctx: &Value, turn_file: bool) -> (BTreeMap<String, String>, Report) {
    let mut f = Files { root, over: BTreeMap::new() };
    let st = state_map_text(&f.read("STATE.md"));
    let (n, turn_rel) = if turn_file { next_turn(root, &st) } else { (turn_no(&st), String::new()) };
    let turn = format!("T{n:04}");
    let mut ctx = ctx.as_object().cloned().unwrap_or_default();
    // no stray quotes: a GM-written world_date is stored quoted ("\"Year 1207, ...\"")
    ctx.entry("world_date_before").or_insert_with(|| Value::String(sget(&st, "world_date").unwrap_or("").trim().trim_matches(['"', '\'']).trim().to_string()));
    ctx.entry("mode").or_insert_with(|| Value::String("PLAY".into()));
    let ctx = Value::Object(ctx);
    let (mut applied, mut deltas) = (Vec::new(), Vec::new());
    // refused before apply (practice.guard): listed too
    let mut rejected: Vec<(String, String)> = ctx.get("rejected").and_then(Value::as_array).into_iter().flatten()
        .map(|r| (py_str(&J::from(&r[0])), py_str(&J::from(&r[1])))).collect();
    for c in changes {
        let c = &alias(&ascii_j(c)); // typography -> ASCII first (python ascii_text), then test 1c: invented op names
        let op = c.get("op").and_then(|o| if let J::Str(s) = o { Some(s.as_str()) } else { None }).filter(|o| OPS.contains(o));
        let r = match op {
            None => Err(format!("unknown op {} (ops: {})", py_repr(if matches!(c, J::Obj(_)) { c.get("op").unwrap_or(&J::Null) } else { c }), OPS.join(", "))),
            Some("stat") => stat(&f, c).map(|(t, w)| ("STATE.md".to_string(), t, w)),
            Some("field") => field(&f, c),
            Some("row") => row(&f, c, &turn, ctx.get("player_input").and_then(Value::as_str).unwrap_or("")),
            Some("section") => section(&f, c),
            Some("link") => link(&f, c, &turn),
            Some("append") => append(&f, c),
            // party-companions.md: its own table (+ PARTY.md), in this transaction; no file here
            Some("party") => crate::social::party::apply_op(root, &c.to_value(), n as i64).map(|t| (String::new(), String::new(), format!("PARTY | {t}"))),
            Some(_) => item(&f, c),
        };
        let r = r.and_then(|(rel, text, what)| match (!rel.is_empty()).then(|| app_owned(&rel, &f.read(&rel), &text)).flatten() {
            Some(why) => Err(format!("{}: {why}", op.unwrap_or(""))),
            None => Ok((rel, text, what)),
        });
        match r {
            Ok((rel, text, what)) => {
                if !rel.is_empty() {
                    f.write(&rel, text);
                }
                applied.push(c.clone());
                let why = c.get("why").map_or(String::new(), cleanj);
                deltas.push(format!("{what} | {}", if why.is_empty() { op.unwrap_or("") } else { &why }));
            }
            Err(e) => rejected.push((py_dumps(c), e)),
        }
    }
    // distinct-npcs.md: every NPC card ends the commit with its own free type (cards seen through this turn's writes)
    let mut names: Vec<String> = crate::core::store::list(&root.join("NPCS")).into_iter().filter(|(_, d)| !d).map(|(n, _)| n).collect();
    for k in f.over.keys() {
        if let Some(nm) = k.strip_prefix("NPCS/").filter(|nm| !nm.contains('/') && !names.iter().any(|x| x == nm)) {
            names.push(nm.to_string());
        }
    }
    let fixes = crate::social::crew::type_fixes_with(&|rel: &str| f.read(rel), &names, &turn);
    for (rel, text, what) in fixes {
        f.write(&rel, text);
        deltas.push(format!("{what} | code: cast diversity"));
    }
    if turn_file {
        f.write(&turn_rel, envelope(n, &ctx, &deltas, &rejected));
    }
    let mut state = f.read("STATE.md");
    if state.is_empty() {
        state = "| field | value |\n|---|---|\n".into();
    }
    if turn_file {
        state = patch_row(&state, "last_turn", &turn);
        let rev = num(sget(&state_map_text(&f.read("STATE.md")), "save_revision")).unwrap_or(0.0);
        state = patch_row(&state, "save_revision", &fmt(rev + 1.0));
        if let Some(cur) = ctx.get("rng_cursor").filter(|v| !v.is_null()) {
            let n = cur.as_i64().or_else(|| cur.as_f64().map(|f| f as i64)).unwrap_or(0);
            state = patch_row(&state, "rng_cursor", &n.to_string());
        }
    }
    if let Some(w) = ctx_s(&ctx, "world_date_after") {
        state = patch_row(&state, "world_date", &clean(&w));
    }
    match ctx.get("absolute_day") { // the code clock's day (code-clock-2a.md): the .md carries the minute
        None | Some(Value::Null) => {}
        Some(Value::String(s)) if s.is_empty() => {}
        Some(d) => state = patch_row(&state, "absolute_day", &clean(&py_str(&J::from(d)))),
    }
    f.write("STATE.md", state);
    (f.over, Report { turn: n, path: turn_rel, applied, rejected })
}

/// Write a planned turn inside an open store transaction (+ the typed view).
pub fn write_on(c: &rusqlite::Connection, files: &BTreeMap<String, String>) -> Result<(), String> {
    for (rel, text) in files {
        crate::core::store::put_on(c, rel, text.as_bytes(), None)?;
    }
    crate::core::store::derive_on(c)
}

/// Validate + apply a turn's change requests, write its turn file, advance STATE; one transaction on a game.db
/// campaign (plain folders: file by file, for tests and tools). ctx: player_input, intent, mode, rolls [{check, dice,
/// total, target, degree}], rng_cursor, world_date_after. Twin: python records.apply.
pub fn apply(root: &Path, changes: &[J], ctx: &Value) -> Result<Report, String> {
    apply_to(root, changes, ctx, true)
}

/// `apply` with python's turn_file flag (false = onto the current turn: see plan_turn).
pub fn apply_to(root: &Path, changes: &[J], ctx: &Value, turn_file: bool) -> Result<Report, String> {
    let sealed = crate::pack::legacy::writable(root); // legacy-ironman.md: a sealed run (dead / retired) is a read-only memorial
    if !sealed.is_empty() {
        let st = state_map_text(&crate::core::store::read_to_string(&root.join("STATE.md")).unwrap_or_default());
        return Ok(Report { turn: turn_no(&st), path: String::new(), applied: vec![],
            rejected: changes.iter().map(|c| (py_dumps(c), sealed.clone())).collect() });
    }
    if turn_file { // test 1c: the first Records turn freezes the setup-time world (/pack: code only)
        let st = state_map_text(&crate::core::store::read_to_string(&root.join("STATE.md")).unwrap_or_default());
        if next_turn(root, &st).0 >= 1 { crate::pack::worldpack::snapshot(root); }
    }
    match crate::core::store::save_of(root) {
        // one transaction: the plan's party ops write their own table while planning (python: run() inside tx)
        Some(save) => save.turn(|| {
            let (files, rep) = plan_turn(root, changes, ctx, turn_file);
            save.tx(|c| write_on(c, &files))?;
            Ok(rep)
        }),
        None => {
            let (files, rep) = plan_turn(root, changes, ctx, turn_file);
            for (rel, text) in &files {
                let p = root.join(rel);
                if let Some(d) = p.parent() {
                    std::fs::create_dir_all(d).map_err(|e| e.to_string())?;
                }
                std::fs::write(&p, text.as_bytes()).map_err(|e| e.to_string())?;
            }
            Ok(rep)
        }
    }
}

// ---------------------------------------------------------------- the hidden change list at the end of a scene

/// The first JSON value at byte `i` of `s` and the byte after it (python JSONDecoder.raw_decode).
pub fn raw_decode(s: &str, i: usize) -> Option<(J, usize)> {
    let mut it = serde_json::Deserializer::from_str(&s[i..]).into_iter::<J>();
    match it.next() {
        Some(Ok(v)) => Some((v, i + it.byte_offset())),
        _ => None,
    }
}

/// Every {...} with an "op" that decodes on its own, in order (nested objects stay inside their parent).
fn salvage(s: &str) -> Vec<J> {
    let (mut out, mut i) = (Vec::new(), 0);
    while let Some(k) = s[i..].find('{') {
        i += k;
        match raw_decode(s, i) {
            Some((v, j)) if v.has("op") => {
                out.push(v);
                i = j;
            }
            _ => i += 1,
        }
    }
    out
}

/// The text the stream filter captured from "@@CHANGES" on -> (change requests, error). The JSON list may sit in a
/// ``` fence and may end with @@END; anything else is an error string (the caller asks once for a corrected list).
/// The JSON error text is serde's (python: json's msg + char position).
pub fn parse_changes(block: &str) -> (Vec<J>, String) {
    let mut s = block.trim();
    if let Some(r) = s.strip_prefix(CHANGES_MARK) {
        s = r;
    }
    let s = s.split("@@END").next().unwrap_or("").trim();
    // full-1: any lead-in the model put between the mark and the list (`, **, :, a ```json fence) is not the list
    let s = &s[s.find(['[', '{']).unwrap_or(s.len())..];
    let s = s.trim_end().trim_end_matches('`').trim();
    if s.is_empty() {
        return (vec![], String::new());
    }
    let v = match J::parse(s) {
        Ok(v) => v,
        Err(e) => {
            // one bad comma must not lose the whole turn: keep every change object that decodes on its own
            let got = salvage(s);
            if !got.is_empty() {
                return (got, String::new());
            }
            return (vec![], format!("the @@CHANGES list is not valid JSON: {e}"));
        }
    };
    let v = match v.get("changes") {
        Some(J::Arr(a)) => J::Arr(a.clone()),
        _ => v,
    };
    match v {
        J::Arr(a) => (a, String::new()),
        _ => (vec![], "the @@CHANGES block must be a JSON list of change requests".into()),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::path::PathBuf;

    const VECTORS: &str = include_str!("../../../python/rpgtui/data/records_vectors.json");

    fn tmp(tag: &str) -> PathBuf {
        let d = std::env::temp_dir().join(format!("lbrec-{tag}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(&d).unwrap();
        d
    }

    fn put_files(d: &Path, files: &J) {
        let J::Obj(o) = files else { panic!() };
        for (rel, t) in o {
            let p = d.join(rel);
            std::fs::create_dir_all(p.parent().unwrap()).unwrap();
            std::fs::write(&p, py_str(t).as_bytes()).unwrap();
        }
    }

    fn all_md(d: &Path, base: &Path, out: &mut BTreeMap<String, String>) {
        for e in std::fs::read_dir(d).unwrap().flatten() {
            let p = e.path();
            if p.is_dir() {
                all_md(&p, base, out);
            } else if p.extension().is_some_and(|x| x == "md") {
                let rel = p.strip_prefix(base).unwrap().to_string_lossy().replace('\\', "/");
                out.insert(rel, String::from_utf8(std::fs::read(&p).unwrap()).unwrap());
            }
        }
    }

    #[test]
    fn records_vectors() {
        let v = J::parse(VECTORS).unwrap();
        let Some(J::Arr(cases)) = v.get("cases") else { panic!() };
        for (k, case) in cases.iter().enumerate() {
            let d = tmp(&format!("v{k}"));
            put_files(&d, case.get("files").unwrap());
            let J::Arr(ch) = case.get("changes").unwrap() else { panic!() };
            let ctx = case.get("ctx").map_or(Value::Null, J::to_value);
            let rep = apply(&d, ch, &ctx).unwrap();
            let mut got = BTreeMap::new();
            all_md(&d, &d, &mut got);
            let want: BTreeMap<String, String> = match case.get("expect_files").unwrap() {
                J::Obj(o) => o.iter().map(|(k, v)| (k.clone(), py_str(v))).collect(),
                _ => panic!(),
            };
            for (rel, t) in &want {
                assert_eq!(got.get(rel), Some(t), "{k} {rel}");
            }
            assert_eq!(got.len(), want.len(), "{k}");
            assert_eq!(rep.to_value(), case.get("expect_report").unwrap().to_value(), "{k}");
            let _ = std::fs::remove_dir_all(&d);
        }
    }

    #[test]
    fn records_parse_changes_and_tables() {
        let heads: Vec<Vec<String>> = tables("x\n| a | b |\n|---|---|\n| 1 | 2 |\n\n## H\n| c |\n|---|\n").into_iter().map(|t| t.head).collect();
        assert_eq!(heads, vec![vec!["a".to_string(), "b".into()], vec!["c".to_string()]]);
        let (c, e) = parse_changes("@@CHANGES\n```json\n[{\"op\":\"stat\",\"key\":\"hp\",\"delta\":-1}]\n```\n@@END\n");
        assert_eq!((c.len(), e.as_str()), (1, ""));
        assert_eq!(c[0].to_value(), serde_json::json!({"op": "stat", "key": "hp", "delta": -1}));
        assert_eq!(parse_changes("@@CHANGES\n@@END"), (vec![], String::new()));
        assert_eq!(parse_changes("@@CHANGES`**:\n```json\n[{\"op\":\"foe\"}]\n```").0.len(), 1);
        let gm = "## Hidden facts\n| fact | turn |\n|---|---|\n| The Dead Fixer's Memory Chip holds the face of the missing Ninth Prince: he is alive in Helix Arcology. | T0000 |\n";
        assert!(!secret_leak_text(gm, "Whisper Li's rumor: the Ninth Prince may be beneath Helix Arcology's spindle").is_empty());
        assert!(secret_leak_text(gm, "The Hollow Saint wants a chip from the Helix Arcology").is_empty());
        assert!(secret_leak_text(&gm.replace("T0000", "T0040 revealed"), "the Ninth Prince is in Helix Arcology").is_empty());
        // live 2026-12-16 (python records._check twin): ordinary lines are no leak; a real one is
        let gm = "## Hidden facts\n| fact | turn |\n|---|---|\n| Lady Qiao Wen is the Hollow Saint's informant; her plum silk hides a grey ash brand on her wrist. | T0000 |\n| Fat Bao's Cloudstep Jade Slip is real, stolen from Cloudpeak's library by Whisper Li two years ago. | T0000 |\n| The Sunken Sect did not drown by accident: in Year 977 Sect Mistress Lan Shui cracked the Nine Sorrows seal to steal its power. | T0000 |\n";
        for line in ["T0003 · Year 1207 · 1/1 · 08:20 - Bought the Cloudstep Jade Slip from merchant Fat Bao for 78 taels; I learned it is a Cloudpeak Sect breathing manual.",
                     "T0005 - Offered three silver for the brocade court robe; Fat Bao refused and revealed its purpose for Lord Qiao Wen's reception. I left.",
                     "T0006 · Year 1207 · 1/3 · 12:20 · Arrived in Emberfall after two hungry days on the Cinder Road; the Tower of Nine Sorrows' third floor is sealed.",
                     "[T0009] A cloaked knife-fighter ambushed me outside the forge. I fought to disarm him but failed, taking a graze."] {
            assert!(secret_leak_text(gm, line).is_empty(), "{line}");
        }
        assert!(secret_leak_text(gm, "Lady Qiao Wen is the Hollow Saint's informant, I am sure.").starts_with("Lady Qiao"));
        assert!(!secret_leak_text(gm, "Studied the Cloudstep Jade Slip, stolen from Cloudpeak's library by the thief Whisper Li.").is_empty());
        assert!(parse_changes("@@CHANGES\n[1,").1.starts_with("the @@CHANGES"));
        assert_eq!(parse_changes("@@CHANGES {\"changes\": []}"), (vec![], String::new()));
        assert!(parse_changes("@@CHANGES {\"x\": 1}").1.contains("must be a JSON list"));
        let (c, e) = parse_changes("@@CHANGES
[{\"op\":\"stat\",\"key\":\"hp\",\"delta\":-1} {\"op\":\"append\",\"file\":\"J.md\",\"text\":\"x\"},{\"op\":\"row\",\"file\":\"K.md\",\"values\":{\"a\":\"1\"}},{\"op\":\"item\",\"na");
        assert_eq!(e, "");
        assert_eq!(J::Arr(c).to_value(), serde_json::json!([{"op": "stat", "key": "hp", "delta": -1}, {"op": "append", "file": "J.md", "text": "x"},
            {"op": "row", "file": "K.md", "values": {"a": "1"}}]));
        assert_eq!(py_float(1.5), "1.5");
        assert_eq!(py_float(3.0), "3.0");
        assert_eq!(py_float(1e-5), "1e-05");
        assert_eq!(py_float(1e16), "1e+16");
        assert_eq!(py_repr_str("it's"), "\"it's\"");
    }

    #[test]
    fn records_hero_fallback() { // test 1c (python records._check twin)
        let w = tmp("hero");
        std::fs::write(w.join("CAMPAIGN.md"), "| field | value |\n|---|---|\n| role_map | force=Martial Might, finesse=Footwork, mind=Comprehension |\n").unwrap();
        let ch = "# CHARACTER — Lin Yue (draft)\n\n## Header\n| field | value |\n|---|---|\n| LOCKED | false |\n\n## Identity\n| field | value |\n|---|---|\n| name | Lin Yue |\n| profession | outer disciple with a borrowed sword |\n\n## Attributes\n| attribute | rating |\n|---|---|\n| Martial Might | 0 |\n| Footwork | 0 |\n| Comprehension | 0 |\n";
        std::fs::write(w.join("CHARACTER.md"), ch).unwrap();
        assert_eq!(hero_fallback(&w), "Martial Might 3, Footwork 2, the rest 1; CHARACTER.md locked");
        let got = std::fs::read_to_string(w.join("CHARACTER.md")).unwrap();
        assert_eq!(got, ch.replace(" (draft)", "").replace("| LOCKED | false |", "| LOCKED | true |").replace("| Martial Might | 0 |", "| Martial Might | 3 |")
            .replace("| Footwork | 0 |", "| Footwork | 2 |").replace("| Comprehension | 0 |", "| Comprehension | 1 |"));
        assert_eq!(hero_fallback(&w), "", "locked now: never twice");
        let _ = std::fs::remove_dir_all(&w);
    }

    #[test]
    fn records_journal_secret_guard() { // engine-fixes-2026-12-15.md (python records._check twin)
        let w = tmp("journal");
        std::fs::write(w.join("STATE.md"), "| field | value |\n|---|---|\n| tracks | hp=3/5 |\n").unwrap();
        std::fs::write(w.join("GM_SECRET.md"), "## Hidden facts\n| fact | turn |\n|---|---|\n| Fat Bao's Cloudstep Jade Slip is real, stolen from Cloudpeak's library by Whisper Li. | T0000 |\n").unwrap();
        let leak = "Studied the Cloudstep Jade Slip, stolen from Cloudpeak's library by the thief Whisper Li.";
        let ch: Vec<J> = [serde_json::json!({"op": "append", "file": "JOURNAL.md", "text": leak}),
                          serde_json::json!({"op": "row", "file": "JOURNAL.md", "values": {"line": leak}}),
                          serde_json::json!({"op": "append", "file": "JOURNAL.md", "text": "Bought the Cloudstep Jade Slip from Fat Bao."})]
            .iter().map(J::from).collect();
        let rep = apply(&w, &ch, &serde_json::json!({})).unwrap();
        let why: Vec<&str> = rep.rejected.iter().map(|(_, y)| y.split(':').next().unwrap_or("")).collect();
        assert_eq!(why, vec!["append JOURNAL.md", "row JOURNAL.md"]);
        assert!(!std::fs::read_to_string(w.join("JOURNAL.md")).unwrap().contains("Whisper") && rep.applied.len() == 1);
        let _ = std::fs::remove_dir_all(&w);
    }

    #[test]
    fn records_first_turn_snapshots_world() { // test 1c (python records._check twin)
        let w = tmp("snap");
        std::fs::create_dir_all(&w).unwrap();
        std::fs::write(w.join("CAMPAIGN.md"), "# CAMPAIGN — X\n| tone | calm |\n").unwrap();
        std::fs::write(w.join("STATE.md"), "| field | value |\n|---|---|\n| last_turn | T0000 |\n").unwrap();
        apply(&w, &[J::parse(r#"{"op":"field","file":"CAMPAIGN.md","key":"tone","value":"grim"}"#).unwrap()], &Value::Null).unwrap();
        assert_eq!(std::fs::read_to_string(w.join(crate::pack::worldpack::GENESIS).join("CAMPAIGN.md")).unwrap(), "# CAMPAIGN — X\n| tone | calm |\n");
        assert!(std::fs::read_to_string(w.join("CAMPAIGN.md")).unwrap().contains("grim"));
        let _ = std::fs::remove_dir_all(&w);
    }

    #[test]
    fn records_game_db_transaction() {
        let v = J::parse(VECTORS).unwrap();
        let Some(J::Arr(cases)) = v.get("cases") else { panic!() };
        let case = &cases[0];
        let d = tmp("db");
        let src = d.join("src");
        std::fs::create_dir_all(&src).unwrap();
        put_files(&src, case.get("files").unwrap());
        let save = crate::core::store::import_folder(&src, Some(&d.join("db"))).unwrap();
        let J::Arr(ch) = case.get("changes").unwrap() else { panic!() };
        let ctx = case.get("ctx").unwrap().to_value();
        let rep = apply(&save.dir, ch, &ctx).unwrap();
        assert_eq!(rep.to_value(), case.get("expect_report").unwrap().to_value());
        let J::Obj(want) = case.get("expect_files").unwrap() else { panic!() };
        for (rel, t) in want {
            assert_eq!(crate::core::store::read_to_string(&save.dir.join(rel)).unwrap(), py_str(t).replace("\r\n", "\n"), "{rel}");
        }
        let hp: f64 = save.con().query_row("SELECT value FROM stat WHERE key='health'", [], |r| r.get(0)).unwrap();
        assert_eq!(hp, 3.0);
        assert!(!d.join("db").join("TURNS").exists(), "Records writes game.db, not the folder");
        // a failure inside the transaction rolls the whole turn back
        let before = crate::core::store::dump_hash(&save).unwrap();
        let (files, _) = plan(&save.dir, &[J::parse(r#"{"op":"stat","key":"health","delta":-1}"#).unwrap()], &Value::Null);
        let r: Result<(), String> = save.tx(|c| {
            write_on(c, &files)?;
            Err("boom".into())
        });
        assert!(r.is_err());
        assert_eq!(crate::core::store::dump_hash(&save).unwrap(), before);
        crate::core::store::close_under(&d);
        let _ = std::fs::remove_dir_all(&d);
    }
}

/// 12-25: a paraphrased secret is a hint, and a question about one is known as such (python records self-check twin).
#[cfg(test)]
mod hint_tests {
    use super::*;

    #[test]
    fn secret_hints_and_questions() {
        let d = std::env::temp_dir().join(format!("lbhint-{}", std::process::id()));
        std::fs::create_dir_all(&d).unwrap();
        std::fs::write(d.join("GM_SECRET.md"), "## Hidden facts\n| fact | turn |\n|---|---|\n\
| Lady Qiao Wen is the Hollow Saint's informant; her plum silk hides a grey ash brand on her wrist. | T0000 |\n\
| Fat Bao's Cloudstep Jade Slip is real, stolen from Cloudpeak's library by Whisper Li two years ago. | T0000 |\n\
| The Sunken Sect did not drown by accident: in Year 977 Sect Mistress Lan Shui cracked the Nine Sorrows seal to steal its power. | T0000 |\n").unwrap();
        let f = hidden_facts(&d);
        assert_eq!(f.len(), 3);
        assert!(secret_hint(&f, "Qiao Wen covers a grey brand on her wrist").starts_with("Lady Qiao"));
        for ok in ["Lady Qiao Wen pours the tea and smiles", "Fat Bao praises his Cloudstep Jade Slip"] {
            assert_eq!(secret_hint(&f, ok), "", "{ok}");
        }
        assert!(secret_hint(&f, "They say Lan Shui did it.").starts_with("The Sunken") && secret_hint(&f, "Fat Bao's Cloudstep Jade Slip gleams.").is_empty());
        assert!(asks_secret(&f, "I ask Fat Bao what Lady Qiao Wen hides under her sleeves."));
        assert!(asks_secret(&f, "I ask who really sank the Sunken Sect and whether it was an accident."));
        assert!(!asks_secret(&f, "I greet Lady Qiao Wen.") && !asks_secret(&f, "I walk to the market."));
        let _ = std::fs::remove_dir_all(&d);
    }
}
