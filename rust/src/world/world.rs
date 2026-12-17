//! Era world genesis (docs/features/era-world.md, code-clock.md Part 2): the AI fills an era template's slots as JSON,
//! code validates it, stores the place tree / offices / services, fills far-place stubs on first visit and keeps prices
//! fair. Templates + prompt text: python/rpgtui/data/eras.json. Twin: python/rpgtui/world/world.py (parity:
//! data/world_vectors.json).
//!
//! Truth = the save doc WORLDTREE.md (top level, so world packs and the .md save carry it); the game.db tables
//! place / office / service are its view, refreshed by `derive_on` (store::derive_on calls it).
#![allow(dead_code)] // the app wiring (New Game genesis, first-visit fill, CODE FACTS) lands in the integration step

use crate::core::store::{put_on, tx_on, Res, Save};
use rusqlite::{params, Connection, OptionalExtension};
use serde_json::{json, Map, Value};
use std::collections::{HashMap, HashSet};
use std::sync::OnceLock;

pub const DOC: &str = "WORLDTREE.md";
const ORDER: [&str; 5] = ["top", "realm", "domain", "settlement", "place"];
const P_COLS: [&str; 11] = ["id", "level", "kind", "parent", "name", "size", "gov", "house", "relations", "state", "since"];
const O_COLS: [&str; 3] = ["place", "title", "npc"];
const S_COLS: [&str; 4] = ["place", "service", "tier", "price"];

fn d() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| crate::ai::prompts::resolve_tree(serde_json::from_str(include_str!("../../../python/rpgtui/data/eras.json")).expect("eras.json")))
}

fn strs(v: &Value) -> Vec<String> {
    v.as_array().map(|a| a.iter().filter_map(|x| x.as_str().map(String::from)).collect()).unwrap_or_default()
}

fn rels() -> Vec<String> {
    strs(&d()["relations"])
}

pub fn default_era() -> &'static str {
    d()["default"].as_str().unwrap_or("medieval")
}

/// Python `_s`: a trimmed string value, else "".
fn gs(p: &Value, k: &str) -> String {
    p.get(k).and_then(|x| x.as_str()).map(|x| x.trim().to_string()).unwrap_or_default()
}

fn vs(x: &Value) -> String {
    x.as_str().map(|x| x.trim().to_string()).unwrap_or_default()
}

fn is_stub(p: &Value) -> bool {
    p.get("stub") == Some(&Value::Bool(true))
}

fn slug_ok(s: &str) -> bool {
    let mut b = s.bytes();
    matches!(b.next(), Some(c) if c.is_ascii_lowercase() || c.is_ascii_digit())
        && b.all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == b'_' || c == b'-')
}

/// `[a-z][a-z0-9_]*:[a-z0-9][a-z0-9_-]*`
pub fn id_ok(s: &str) -> bool {
    let Some((pre, slug)) = s.split_once(':') else { return false };
    let mut b = pre.bytes();
    matches!(b.next(), Some(c) if c.is_ascii_lowercase())
        && b.all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == b'_')
        && slug_ok(slug)
}

fn npc_ok(s: &str) -> bool {
    s.strip_prefix("npc:").map_or(false, slug_ok)
}

// ---------------------------------------------------------------- templates

/// The era's template; "a+b" blends b into a (kinds, titles, sizes, services, governments added; a's coin and prices
/// win). None on an unknown era.
pub fn template(era: &str) -> Option<Value> {
    let keys: Vec<&str> = era.split('+').map(str::trim).filter(|k| !k.is_empty()).collect();
    let eras = &d()["eras"];
    let mut t = eras.get(*keys.first()?)?.clone();
    t["key"] = json!(keys.join("+"));
    for k in &keys[1..] {
        let b = eras.get(*k)?;
        let label = format!("{} + {}", t["label"].as_str().unwrap_or(""), b["label"].as_str().unwrap_or(""));
        t["label"] = json!(label);
        add_missing(&mut t["governments"], &b["governments"]);
        let n = t["levels"].as_array().map_or(0, |a| a.len()).min(b["levels"].as_array().map_or(0, |a| a.len()));
        for i in 0..n {
            add_missing(&mut t["levels"][i]["kinds"], &b["levels"][i]["kinds"]);
            add_missing(&mut t["levels"][i]["titles"], &b["levels"][i]["titles"]);
        }
        for s in b["sizes"].as_array().cloned().unwrap_or_default() {
            let at = t["sizes"].as_array().and_then(|a| a.iter().position(|x| x[0] == s[0]));
            match at {
                Some(i) => add_missing(&mut t["sizes"][i][2], &s[2]),
                None => t["sizes"].as_array_mut().unwrap().push(s),
            }
        }
        if let (Some(ts), Some(bs)) = (t["services"].as_object_mut(), b["services"].as_object()) {
            for (name, v) in bs {
                ts.entry(name.clone()).or_insert_with(|| v.clone());
            }
        }
    }
    Some(t)
}

fn add_missing(a: &mut Value, b: &Value) {
    let add: Vec<Value> = b.as_array().map(|x| x.to_vec()).unwrap_or_default();
    if let Some(arr) = a.as_array_mut() {
        for x in add {
            if !arr.contains(&x) {
                arr.push(x);
            }
        }
    }
}

/// An era's lens words (eras.json), for hud::world_era.
pub fn era_lens(era: &str) -> Vec<String> { strs(&d()["eras"][era]["lens"]) }

/// Genre lens / brief -> era key: most lens-word hits wins, ties go to the earlier era; none = the default. The
/// runner-up with at least half the winner's hits -> a blend "a+b".
pub fn pick_era(text: &str) -> String {
    let mut low = String::from(" ");
    let mut gap = false;
    for c in text.to_lowercase().chars() {
        if c.is_ascii_lowercase() || c.is_ascii_digit() {
            low.push(c);
            gap = false;
        } else if !gap {
            low.push(' ');
            gap = true;
        }
    }
    low.push(' ');
    let mut hits: Vec<(usize, usize, String)> = Vec::new();
    for (i, k) in strs(&d()["order"]).into_iter().enumerate() {
        let n: usize = strs(&d()["eras"][&k]["lens"]).iter().map(|w| low.matches(&format!(" {w} ")).count()).sum();
        if n > 0 {
            hits.push((n, i, k));
        }
    }
    hits.sort_by(|a, b| b.0.cmp(&a.0).then(a.1.cmp(&b.1)));
    match hits.len() {
        0 => default_era().to_string(),
        1 => hits[0].2.clone(),
        _ if hits[1].0 * 2 >= hits[0].0 => format!("{}+{}", hits[0].2, hits[1].2),
        _ => hits[0].2.clone(),
    }
}

fn levels(t: &Value) -> Vec<Value> {
    t["levels"].as_array().cloned().unwrap_or_default()
}

fn level(t: &Value, key: &str) -> Option<Value> {
    levels(t).into_iter().find(|l| l["key"] == key)
}

fn size_row(t: &Value, size: &str) -> Option<Value> {
    t["sizes"].as_array()?.iter().find(|s| s[0] == size).cloned()
}

fn size_names(t: &Value) -> Vec<String> {
    t["sizes"].as_array().map(|a| a.iter().map(|s| vs(&s[0])).collect()).unwrap_or_default()
}

/// JSON schema of the genesis object for this era (enums from the template).
pub fn genesis_schema(era: &str) -> Option<Value> {
    let t = template(era)?;
    let mut kinds: Vec<String> = Vec::new();
    for l in levels(&t) {
        for k in strs(&l["kinds"]) {
            if !kinds.contains(&k) {
                kinds.push(k);
            }
        }
    }
    let mut services: Vec<String> = t["sizes"].as_array().unwrap().iter().flat_map(|s| strs(&s[2])).collect();
    services.sort();
    services.dedup();
    let idp = "^[a-z][a-z0-9_]*:[a-z0-9][a-z0-9_-]*$";
    let place = json!({"type": "object", "required": ["id", "level", "kind", "name"],
        "properties": {"id": {"type": "string", "pattern": idp},
                       "level": {"enum": levels(&t).iter().map(|l| l["key"].clone()).collect::<Vec<_>>()},
                       "kind": {"enum": kinds},
                       "parent": {"type": "string"},
                       "name": {"type": "string", "minLength": 1},
                       "gov": {"enum": t["governments"].clone()},
                       "house": {"type": "string"},
                       "size": {"enum": size_names(&t)},
                       "services": {"type": "array", "items": {"enum": services}},
                       "relations": {"type": "object", "additionalProperties": {"enum": rels()}},
                       "stub": {"type": "boolean"}}});
    let office = json!({"type": "object", "required": ["place", "title", "npc"],
        "properties": {"place": {"type": "string"}, "title": {"type": "string", "minLength": 1},
                       "npc": {"type": "string", "pattern": "^npc:[a-z0-9][a-z0-9_-]*$"}}});
    Some(json!({"type": "object", "required": ["era", "home", "places", "offices"],
        "properties": {"era": {"const": t["key"].clone()}, "home": {"type": "string"},
                       "places": {"type": "array", "minItems": 1, "items": place},
                       "offices": {"type": "array", "items": office}}}))
}

fn fill(s: &str, v: &[(&str, String)]) -> String {
    let mut s = s.to_string();
    for (k, x) in v {
        s = s.replace(&format!("{{{k}}}"), x);
    }
    s
}

/// The one-call genesis prompt: whole map named, home deep, far places stubbed.
pub fn genesis_prompt(era: &str, brief: &str) -> Option<String> {
    let t = template(era)?;
    let lv: Vec<String> = levels(&t)
        .iter()
        .map(|l| {
            let min = l["min"].as_i64().unwrap_or(0);
            let titles = strs(&l["titles"]);
            format!("- {} = {}: {}", vs(&l["key"]), vs(&l["label"]), strs(&l["kinds"]).join(", "))
                + &if min != 0 { format!("; min {min}") } else { String::new() }
                + &if titles.is_empty() { String::new() } else { format!("; titles {}", titles.join(", ")) }
        })
        .collect();
    let sizes: Vec<String> = t["sizes"].as_array().unwrap().iter().map(|s| format!("- {}: {}", vs(&s[0]), strs(&s[2]).join(", "))).collect();
    let brief = if brief.trim().is_empty() { "(see the campaign setup above)".to_string() } else { brief.trim().to_string() };
    Some(fill(
        d()["prompt"].as_str().unwrap_or(""),
        &[("era", vs(&t["key"])), ("label", vs(&t["label"])), ("coin", vs(&t["coin"])),
          ("governments", strs(&t["governments"]).join(", ")), ("levels", lv.join("\n")), ("sizes", sizes.join("\n")),
          ("brief", brief)],
    ))
}

// ---------------------------------------------------------------- validation

type By<'a> = HashMap<String, &'a Value>;

/// pid and its ancestors, nearest first (stops at an unknown parent or a loop).
fn chain(by: &By, pid: &str) -> Vec<String> {
    let mut out: Vec<String> = Vec::new();
    let mut pid = pid.to_string();
    while let Some(p) = by.get(&pid) {
        if out.contains(&pid) {
            break;
        }
        out.push(pid.clone());
        pid = gs(p, "parent");
    }
    out
}

fn up(by: &By, pid: &str, lvl: &str) -> String {
    chain(by, pid).into_iter().find(|c| gs(by[c], "level") == lvl).unwrap_or_default()
}

fn ord(l: &str) -> Option<usize> {
    ORDER.iter().position(|x| *x == l)
}

/// Check a genesis object against its era template. (ok, errors); errors are plain lines the AI can fix.
pub fn validate(data: &Value, era: Option<&str>) -> (bool, Vec<String>) {
    let Some(obj) = data.as_object() else { return (false, vec!["genesis is not a JSON object".into()]) };
    let era = era.filter(|e| !e.is_empty()).map(String::from).unwrap_or_else(|| gs(data, "era"));
    let Some(t) = template(&era) else {
        return (false, vec![format!("unknown era '{era}' (one of {})", strs(&d()["order"]).join(", "))]);
    };
    let places = match obj.get("places").and_then(|p| p.as_array()) {
        Some(p) if !p.is_empty() => p,
        _ => return (false, vec!["places: missing or empty".into()]),
    };
    let mut errs: Vec<String> = Vec::new();
    let empty = Vec::new();
    let offices = match obj.get("offices") {
        None | Some(Value::Null) => &empty,
        Some(Value::Array(a)) => a,
        Some(_) => {
            errs.push("offices: not a list".into());
            &empty
        }
    };
    let mut by: By = HashMap::new();
    let mut seq: Vec<String> = Vec::new();
    for (i, p) in places.iter().enumerate() {
        if !p.is_object() {
            errs.push(format!("places[{i}]: not an object"));
            continue;
        }
        let pid = gs(p, "id");
        if !id_ok(&pid) {
            errs.push(format!("places[{i}]: bad id '{pid}' (lowercase prefix:slug)"));
        } else if by.contains_key(&pid) {
            errs.push(format!("{pid}: duplicate id"));
        } else {
            by.insert(pid.clone(), p);
            seq.push(pid);
        }
    }
    let govs = strs(&t["governments"]);
    let rl = rels();
    for pid in &seq {
        let p = by[pid];
        let (lvl, kind, parent) = (gs(p, "level"), gs(p, "kind"), gs(p, "parent"));
        let Some(l) = level(&t, &lvl) else {
            errs.push(format!("{pid}: unknown level '{lvl}' ({})", ORDER.join(", ")));
            continue;
        };
        let kinds = strs(&l["kinds"]);
        if !kinds.contains(&kind) {
            errs.push(format!("{pid}: kind '{kind}' is not a {lvl} of this era ({})", kinds.join(", ")));
        }
        if gs(p, "name").is_empty() {
            errs.push(format!("{pid}: no name"));
        }
        if lvl == "top" {
            if !parent.is_empty() {
                errs.push(format!("{pid}: a top-level place has no parent"));
            }
        } else if !by.contains_key(&parent) {
            errs.push(format!("{pid}: parent '{parent}' not found"));
        } else if ord(&gs(by[&parent], "level")).map_or(true, |a| a >= ord(&lvl).unwrap_or(0)) {
            errs.push(format!("{pid}: parent '{parent}' is not above it"));
        }
        let gov = gs(p, "gov");
        if !gov.is_empty() && !govs.contains(&gov) {
            errs.push(format!("{pid}: gov '{gov}' is not one of {}", govs.join(", ")));
        }
        if !is_stub(p) && lvl == "settlement" {
            let size = gs(p, "size");
            match size_row(&t, &size) {
                None => errs.push(format!("{pid}: size '{size}' is not one of {}", size_names(&t).join(", "))),
                Some(row) => match p.get("services") {
                    None | Some(Value::Null) => {}
                    Some(Value::Array(sv)) => {
                        let allowed = strs(&row[2]);
                        for x in sv {
                            if !allowed.contains(&vs(x)) {
                                errs.push(format!("{pid}: service '{}' does not fit a {size} ({})", vs(x), allowed.join(", ")));
                            }
                        }
                    }
                    Some(_) => errs.push(format!("{pid}: services is not a list")),
                },
            }
        }
        match p.get("relations") {
            None | Some(Value::Null) => {}
            Some(Value::Object(rel)) => {
                for (k, v) in rel {
                    if !by.contains_key(k) {
                        errs.push(format!("{pid}: relation to unknown '{k}'"));
                    } else if !rl.contains(&vs(v)) {
                        errs.push(format!("{pid}: relation '{}' is not one of {}", vs(v), rl.join(", ")));
                    }
                }
            }
            Some(_) => errs.push(format!("{pid}: relations is not an object")),
        }
    }
    let mut held: HashSet<String> = HashSet::new();
    for (i, o) in offices.iter().enumerate() {
        if !o.is_object() {
            errs.push(format!("offices[{i}]: not an object"));
            continue;
        }
        let (place, npc) = (gs(o, "place"), gs(o, "npc"));
        if !by.contains_key(&place) {
            errs.push(format!("offices[{i}]: place '{place}' not found"));
            continue;
        }
        if gs(o, "title").is_empty() {
            errs.push(format!("offices[{i}]: no title"));
        }
        if !npc_ok(&npc) {
            errs.push(format!("offices[{i}]: npc '{npc}' is not an npc: id"));
        }
        held.insert(place);
    }
    for l in levels(&t) {
        let n = seq.iter().filter(|p| gs(by[*p], "level") == vs(&l["key"])).count() as i64;
        let min = l["min"].as_i64().unwrap_or(0);
        if n < min {
            errs.push(format!("needs at least {min} {} ({}), got {n}", vs(&l["label"]), vs(&l["key"])));
        }
    }
    let home = gs(data, "home");
    let (mut home_realm, mut home_domain) = (String::new(), String::new());
    if !by.contains_key(&home) || gs(by[&home], "level") != "settlement" {
        errs.push(format!("home: '{home}' is not a settlement"));
    } else {
        for c in chain(&by, &home) {
            if is_stub(by[&c]) {
                errs.push(format!("home: '{c}' on the home chain is a stub"));
            }
        }
        home_realm = up(&by, &home, "realm");
        home_domain = up(&by, &home, "domain");
    }
    for pid in &seq {
        let p = by[pid];
        let lvl = gs(p, "level");
        let Some(l) = level(&t, &lvl) else { continue };
        let stub = is_stub(p);
        let deep = (lvl == "domain" && !home_realm.is_empty() && up(&by, pid, "realm") == home_realm)
            || (lvl == "settlement" && !home_domain.is_empty() && up(&by, pid, "domain") == home_domain);
        if deep && stub {
            errs.push(format!("{pid}: in the home {}, so it cannot be a stub", if lvl == "domain" { "realm" } else { "domain" }));
        }
        if l["office"].as_bool().unwrap_or(false) && (lvl == "realm" || !stub) && !held.contains(pid) {
            errs.push(format!("{pid}: a {} needs a ruler office (title + npc)", vs(&l["label"])));
        }
    }
    (errs.is_empty(), errs)
}

// ---------------------------------------------------------------- the doc (truth) and its rows

type Row = Vec<String>; // cells in P_COLS / O_COLS / S_COLS order

fn cell(x: &str) -> String {
    x.replace('|', "/").split_whitespace().collect::<Vec<_>>().join(" ")
}

fn rel_text(rel: Option<&Value>) -> String {
    rel.and_then(|r| r.as_object()).map_or(String::new(), |m| m.iter().map(|(k, v)| format!("{k}={}", vs(v))).collect::<Vec<_>>().join("; "))
}

fn scale(base: i64, pct: i64) -> i64 {
    ((base * pct + 50) / 100).max(1)
}

/// A validated genesis (places, offices) -> place / office / service rows (prices from the era table x size).
fn rows(places: &[Value], offices: &[Value], t: &Value, since: &str) -> (Vec<Row>, Vec<Row>, Vec<Row>) {
    let (mut ps, mut os, mut ss) = (Vec::new(), Vec::new(), Vec::new());
    for p in places {
        let stub = is_stub(p);
        let size = if stub { String::new() } else { gs(p, "size") };
        ps.push(vec![gs(p, "id"), gs(p, "level"), gs(p, "kind"), gs(p, "parent"), gs(p, "name"), size.clone(), gs(p, "gov"),
                     gs(p, "house"), rel_text(p.get("relations")), (if stub { "stub" } else { "locked" }).into(), since.into()]);
        let Some(row) = size_row(t, &size).filter(|_| gs(p, "level") == "settlement") else { continue };
        let want: Vec<String> = match p.get("services") {
            None | Some(Value::Null) => strs(&row[2]),
            Some(v) => v.as_array().map(|a| a.iter().map(vs).collect()).unwrap_or_default(),
        };
        let pct = row[1].as_i64().unwrap_or(100);
        let mut seen: Vec<String> = Vec::new();
        for sv in want {
            let Some(def) = t["services"].get(&sv) else { continue };
            if seen.contains(&sv) {
                continue;
            }
            seen.push(sv.clone());
            for tier in def["tiers"].as_array().cloned().unwrap_or_default() {
                ss.push(vec![gs(p, "id"), sv.clone(), vs(&tier[0]), scale(tier[1].as_i64().unwrap_or(0), pct).to_string()]);
            }
        }
    }
    for o in offices {
        let r = vec![gs(o, "place"), gs(o, "title"), gs(o, "npc")];
        if !os.contains(&r) {
            os.push(r);
        }
    }
    (ps, os, ss)
}

pub fn render(era: &str, home: &str, places: &[Row], offices: &[Row], services: &[Row]) -> String {
    let coin = template(era).map(|t| vs(&t["coin"])).unwrap_or_else(|| "coins".into());
    let mut out: Vec<String> = vec![
        "# WORLDTREE — the world's place tree, kept by the app's code [T0000]".into(),
        "Validated against the era template (data/eras.json); change it through the app, not by hand.".into(),
        String::new(),
        format!("era: {}", cell(era)),
        format!("home: {}", cell(home)),
        String::new(),
    ];
    let mut table = |title: String, cols: &[&str], rows: &[Row]| {
        out.push(title);
        out.push(format!("| {} |", cols.join(" | ")));
        out.push(format!("|{}", "---|".repeat(cols.len())));
        for r in rows {
            out.push(format!("| {} |", r.iter().map(|c| cell(c)).collect::<Vec<_>>().join(" | ")));
        }
        out.push(String::new());
    };
    table("## Places".into(), &P_COLS, places);
    table("## Offices".into(), &O_COLS, offices);
    table(format!("## Services ({coin})"), &S_COLS, services);
    out.join("\n")
}

pub struct World {
    pub era: String,
    pub home: String,
    pub places: Vec<Row>,
    pub offices: Vec<Row>,
    pub services: Vec<Row>,
}

pub fn parse(text: &str) -> World {
    let mut w = World { era: String::new(), home: String::new(), places: vec![], offices: vec![], services: vec![] };
    let mut sec = "";
    for line in text.replace("\r\n", "\n").split('\n') {
        let s = line.trim();
        if s.starts_with("era:") && sec.is_empty() {
            w.era = s[4..].trim().to_string();
        } else if s.starts_with("home:") && sec.is_empty() {
            w.home = s[5..].trim().to_string();
        } else if let Some(h) = s.strip_prefix("## ") {
            let h = h.to_lowercase();
            sec = ["places", "offices", "services"].into_iter().find(|k| h.starts_with(k)).unwrap_or("");
        } else if !sec.is_empty() && s.starts_with('|') {
            let mut cells: Vec<String> = s.trim_matches('|').split('|').map(|c| c.trim().to_string()).collect();
            if cells[0] == "id" || cells[0] == "place" || cells[0].trim_matches(|c| c == '-' || c == ':' || c == ' ').is_empty() {
                continue;
            }
            let (n, dst) = match sec {
                "places" => (P_COLS.len(), &mut w.places),
                "offices" => (O_COLS.len(), &mut w.offices),
                _ => (S_COLS.len(), &mut w.services),
            };
            cells.resize(cells.len().max(n), String::new());
            cells.truncate(n);
            dst.push(cells);
        }
    }
    w
}

// ---------------------------------------------------------------- the store

fn doc_on(c: &Connection) -> Option<String> {
    let b: Vec<u8> = c.query_row("SELECT body FROM doc WHERE path=?1", [DOC], |r| r.get(0)).optional().ok().flatten()?;
    Some(String::from_utf8_lossy(&b).into_owned())
}

fn e<E: std::fmt::Display>(x: E) -> String {
    x.to_string()
}

/// Refresh place / office / service from WORLDTREE.md (store::derive_on calls this inside its transaction).
pub fn derive_on(c: &Connection) -> Res<()> {
    tx_on(c, |c| {
        for t in ["place", "office", "service"] {
            c.execute(&format!("DELETE FROM {t}"), []).map_err(e)?;
        }
        c.execute("DELETE FROM meta WHERE k IN ('world_era', 'world_home')", []).map_err(e)?;
        let Some(text) = doc_on(c) else { return Ok(()) };
        let w = parse(&text);
        c.execute("INSERT INTO meta(k,v) VALUES ('world_era', ?1), ('world_home', ?2)", params![w.era, w.home]).map_err(e)?;
        let mut ruler: HashMap<&str, &str> = HashMap::new();
        for o in &w.offices {
            ruler.entry(&o[0]).or_insert(&o[2]);
        }
        for (i, p) in w.places.iter().enumerate() {
            c.execute(
                "INSERT OR REPLACE INTO place(id, ord, level, kind, parent, name, size, ruler_npc, gov, house, relations, state, since) \
                 VALUES (?1,?2,?3,?4,?5,?6,?7,?8,?9,?10,?11,?12,?13)",
                params![p[0], i as i64, p[1], p[2], p[3], p[4], p[5], ruler.get(p[0].as_str()).copied().unwrap_or(""), p[6], p[7], p[8], p[9], p[10]],
            )
            .map_err(e)?;
        }
        for (i, o) in w.offices.iter().enumerate() {
            c.execute("INSERT OR REPLACE INTO office(place, ord, title, npc) VALUES (?1,?2,?3,?4)", params![o[0], i as i64, o[1], o[2]]).map_err(e)?;
        }
        for (i, s) in w.services.iter().enumerate() {
            let n: i64 = if !s[3].is_empty() && s[3].bytes().all(|b| b.is_ascii_digit()) { s[3].parse().unwrap_or(0) } else { 0 };
            c.execute("INSERT OR REPLACE INTO service(place, ord, service, tier, price) VALUES (?1,?2,?3,?4,?5)", params![s[0], i as i64, s[1], s[2], n])
                .map_err(e)?;
        }
        Ok(())
    })
}

fn write(save: &Save, w: &World) -> Res<()> {
    let text = render(&w.era, &w.home, &w.places, &w.offices, &w.services);
    save.tx(|c| {
        put_on(c, DOC, text.as_bytes(), None)?;
        derive_on(c)
    })
}

fn load(save: &Save) -> World {
    parse(&save.get(DOC).map(|b| String::from_utf8_lossy(&b).into_owned()).unwrap_or_default())
}

/// A text from eras.json (genesis_ask, fill_retry, locked_note): python `world.D[k]`.
pub fn text(k: &str) -> &'static str {
    d()[k].as_str().unwrap_or("")
}

/// A committed turn exists (STATE last_turn >= 1): genesis is over, only fill_stub may change the tree.
pub fn started(save: &Save) -> bool {
    let p = save.dir.join("STATE.md");
    crate::core::store::is_file(&p) && crate::core::records::turn_no(&crate::core::validate::state_map(&save.dir)) >= 1
}

/// Validate + store a genesis object (replaces the world). Only at genesis: once a turn is committed the tree is
/// locked (era-world.md, must fix at integration) and only fill_stub changes it. Returns the errors (empty = stored).
pub fn store_world(save: &Save, data: &Value, era: Option<&str>) -> Res<Vec<String>> {
    if started(save) {
        return Ok(vec![d()["locked_note"].as_str().unwrap_or("").to_string()]);
    }
    let (ok, errs) = validate(data, era);
    if !ok {
        return Ok(errs);
    }
    let era = era.filter(|e| !e.is_empty()).map(String::from).unwrap_or_else(|| gs(data, "era"));
    let t = template(&era).ok_or("unknown era")?;
    let empty = Vec::new();
    let (places, offices, services) =
        rows(data["places"].as_array().unwrap_or(&empty), data["offices"].as_array().unwrap_or(&empty), &t, "T0000");
    write(save, &World { era: vs(&t["key"]), home: gs(data, "home"), places, offices, services })?;
    Ok(vec![])
}

#[derive(Debug, Clone, PartialEq)]
pub struct Place {
    pub id: String,
    pub level: String,
    pub kind: String,
    pub parent: String,
    pub name: String,
    pub size: String,
    pub ruler_npc: String,
    pub gov: String,
    pub house: String,
    pub relations: String,
    pub state: String,
    pub since: String,
}

pub fn place(save: &Save, pid: &str) -> Option<Place> {
    save.con()
        .query_row(
            "SELECT id, level, kind, parent, name, size, ruler_npc, gov, house, relations, state, since FROM place WHERE id=?1",
            [pid],
            |r| {
                let g = |i: usize| r.get::<_, Option<String>>(i).map(|x| x.unwrap_or_default());
                Ok(Place { id: g(0)?, level: g(1)?, kind: g(2)?, parent: g(3)?, name: g(4)?, size: g(5)?, ruler_npc: g(6)?,
                           gov: g(7)?, house: g(8)?, relations: g(9)?, state: g(10)?, since: g(11)? })
            },
        )
        .optional()
        .ok()
        .flatten()
}

/// The place row if it is an unfilled stub, else None.
pub fn stub(save: &Save, pid: &str) -> Option<Place> {
    place(save, pid).filter(|p| p.state == "stub")
}

pub fn locked(save: &Save, pid: &str) -> bool {
    place(save, pid).map_or(false, |p| p.state == "locked")
}

pub fn world_era(save: &Save) -> String {
    save.meta("world_era").filter(|x| !x.is_empty()).unwrap_or_else(|| default_era().into())
}

pub fn fill_prompt(save: &Save, pid: &str) -> String {
    let Some(r) = stub(save, pid) else { return String::new() };
    let Some(t) = template(&world_era(save)) else { return String::new() };
    let label = level(&t, &r.level).map(|l| vs(&l["label"])).unwrap_or_else(|| r.level.clone());
    let pname = place(save, &r.parent).map(|p| p.name).unwrap_or_else(|| r.parent.clone());
    fill(
        d()["fill_prompt"].as_str().unwrap_or(""),
        &[("id", r.id.clone()), ("name", r.name.clone()), ("kind", r.kind.clone()), ("level", r.level.clone()), ("label", label),
          ("parent", r.parent.clone()), ("parent_name", pname), ("era", vs(&t["key"])), ("coin", vs(&t["coin"])),
          ("sizes", size_names(&t).join(", "))],
    )
}

fn as_genesis(w: &World) -> Vec<Value> {
    w.places
        .iter()
        .map(|p| {
            let mut g = Map::new();
            for (i, k) in ["id", "level", "kind", "parent", "name"].iter().enumerate() {
                g.insert(k.to_string(), json!(p[i]));
            }
            g.insert("gov".into(), json!(p[6]));
            g.insert("house".into(), json!(p[7]));
            g.insert("stub".into(), json!(p[9] == "stub"));
            if !p[5].is_empty() {
                g.insert("size".into(), json!(p[5]));
                let mut sv: Vec<String> = Vec::new();
                for s in &w.services {
                    if s[0] == p[0] && !sv.contains(&s[1]) {
                        sv.push(s[1].clone());
                    }
                }
                g.insert("services".into(), json!(sv));
            }
            let rel: Map<String, Value> =
                p[8].split("; ").filter_map(|kv| kv.split_once('=')).map(|(k, v)| (k.to_string(), json!(v))).collect();
            g.insert("relations".into(), Value::Object(rel));
            Value::Object(g)
        })
        .collect()
}

/// Fill a stub on first visit: {place: {...}, places: [children], offices: [...]}; then it is locked. Returns the
/// errors (empty = stored).
pub fn fill_stub(save: &Save, pid: &str, data: &Value, turn: u32) -> Res<Vec<String>> {
    let mut w = load(save);
    let Some(cur) = w.places.iter().find(|p| p[0] == pid).cloned() else { return Ok(vec![format!("{pid}: no such place")]) };
    if cur[9] != "stub" {
        return Ok(vec![format!("{pid}: locked (already filled)")]);
    }
    let Some(mut p) = data.get("place").filter(|p| p.is_object()).cloned() else { return Ok(vec!["fill: needs {place: {...}}".into()]) };
    p["stub"] = json!(false);
    if [(0, "id"), (1, "level"), (2, "kind"), (4, "name"), (3, "parent")].iter().any(|(i, k)| gs(&p, k) != cur[*i]) {
        return Ok(vec![format!("{pid}: a fill keeps the stub's id, level, kind, name and parent")]);
    }
    let list = |k: &str| match data.get(k) {
        None | Some(Value::Null) => Some(vec![]),
        Some(Value::Array(a)) => Some(a.clone()),
        _ => None,
    };
    let (Some(kids), Some(new_off)) = (list("places"), list("offices")) else { return Ok(vec!["fill: places and offices are lists".into()]) };
    let mut merged: Vec<Value> = as_genesis(&w).into_iter().map(|g| if gs(&g, "id") == pid { p.clone() } else { g }).collect();
    merged.extend(kids.iter().cloned());
    let mut all_off: Vec<Value> = w.offices.iter().map(|o| json!({"place": o[0], "title": o[1], "npc": o[2]})).collect();
    all_off.extend(new_off.iter().cloned());
    let mut errs = validate(&json!({"era": w.era, "home": w.home, "places": merged, "offices": all_off}), Some(&w.era)).1;
    let mut by: By = HashMap::new();
    for g in merged.iter().filter(|g| g.is_object()) {
        by.insert(gs(g, "id"), g);
    }
    let kid_ids: Vec<String> = kids.iter().filter(|k| k.is_object()).map(|k| gs(k, "id")).collect();
    for kid in &kid_ids {
        if !kid.is_empty() && !chain(&by, kid).iter().skip(1).any(|c| c == pid) {
            errs.push(format!("{kid}: not inside {pid}"));
        }
    }
    for o in new_off.iter().filter(|o| o.is_object()) {
        let at = gs(o, "place");
        if at != pid && !kid_ids.contains(&at) {
            errs.push(format!("fill office for '{at}' is outside {pid}"));
        }
    }
    if !errs.is_empty() {
        return Ok(errs);
    }
    let t = template(&w.era).ok_or("unknown era")?;
    let mut new_places = vec![p];
    new_places.extend(kids);
    let (np, no, ns) = rows(&new_places, &new_off, &t, &format!("T{turn:04}"));
    for q in w.places.iter_mut() {
        if q[0] == pid {
            *q = np[0].clone();
        }
    }
    w.places.extend(np[1..].iter().cloned());
    for o in no {
        if !w.offices.contains(&o) {
            w.offices.push(o);
        }
    }
    w.services.extend(ns);
    write(save, &w)?;
    Ok(vec![])
}

// ---------------------------------------------------------------- queries

pub(crate) fn chain_rows(save: &Save, pid: &str) -> Vec<Place> {
    let mut out: Vec<Place> = Vec::new();
    let mut r = place(save, pid);
    while let Some(p) = r {
        if out.iter().any(|x| x.id == p.id) {
            break;
        }
        r = if p.parent.is_empty() { None } else { place(save, &p.parent) };
        out.push(p);
    }
    out
}

pub(crate) fn settlement(save: &Save, pid: &str) -> String {
    chain_rows(save, pid).into_iter().find(|r| r.level == "settlement").map(|r| r.id).unwrap_or_default()
}

/// (service, tier, base price) at the place's settlement (the place itself or its nearest settlement above).
pub fn services_at(save: &Save, place: &str) -> Vec<(String, String, i64)> {
    let sid = settlement(save, place);
    let c = save.con();
    let rows = c
        .prepare("SELECT service, tier, price FROM service WHERE place=?1 ORDER BY ord")
        .and_then(|mut s| s.query_map([sid], |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?)))?.collect());
    rows.unwrap_or_default()
}

/// What the hero pays here: the stored price (era base x settlement size) x standing (-1..1 -> +25% .. -25%).
/// None if the service / tier is not offered here.
pub fn price(save: &Save, place: &str, service: &str, tier: &str, standing: f64) -> Option<i64> {
    let hit = services_at(save, place).into_iter().find(|(s, t, _)| s == service && t == tier)?.2;
    let pct = (standing.clamp(-1.0, 1.0) * 100.0) as i64;
    Some(((hit * (10000 - 25 * pct) + 5000) / 10000).max(1))
}

/// CODE FACTS lines for the scene's place: where it sits in the tree, who holds each level, services + prices.
pub fn facts_lines(save: &Save, place: &str) -> Vec<String> {
    let chain = chain_rows(save, place);
    if chain.is_empty() {
        return vec![];
    }
    let t = template(&world_era(save)).or_else(|| template(default_era())).unwrap();
    let path: Vec<String> = chain
        .iter()
        .map(|r| format!("{} ({}{})", r.name, r.kind, if !r.size.is_empty() && r.size != r.kind { format!(", {}", r.size) } else { String::new() }))
        .collect();
    let mut out = vec![format!("World: {} · era {}", path.join(" < "), vs(&t["key"]))];
    let mut held: Vec<String> = Vec::new();
    {
        let c = save.con();
        for r in &chain {
            let offs: Vec<(String, String)> = c
                .prepare("SELECT title, npc FROM office WHERE place=?1 ORDER BY ord")
                .and_then(|mut s| s.query_map([&r.id], |x| Ok((x.get(0)?, x.get(1)?)))?.collect())
                .unwrap_or_default();
            if !offs.is_empty() {
                held.push(format!("{}: {}", r.name, offs.iter().map(|(a, b)| format!("{a} {b}")).collect::<Vec<_>>().join(", ")));
            }
        }
    }
    if !held.is_empty() {
        out.push(format!("Held by: {}", held.join("; ")));
    }
    if chain[0].state == "stub" {
        out.push(format!("{} is an unfilled stub: fill it (world fill prompt) before describing it", chain[0].name));
    }
    let sv = services_at(save, place);
    if !sv.is_empty() {
        let sname = place_name(save, &settlement(save, place));
        let mut by: Vec<(String, Vec<String>)> = Vec::new();
        for (s, tier, p) in sv {
            match by.iter_mut().find(|(k, _)| *k == s) {
                Some((_, v)) => v.push(format!("{tier} {p}")),
                None => by.push((s, vec![format!("{tier} {p}")])),
            }
        }
        let parts: Vec<String> = by
            .iter()
            .map(|(s, v)| format!("{}: {}", t["services"].get(s).map(|x| vs(&x["label"])).unwrap_or_else(|| s.clone()), v.join(", ")))
            .collect();
        out.push(format!("Services at {sname} ({}, before standing): {}", vs(&t["coin"]), parts.join("; ")));
    }
    out
}

fn place_name(save: &Save, pid: &str) -> String {
    place(save, pid).map(|p| p.name).unwrap_or_default()
}

/// STATE.md `position` -> the place key: `location=` (else the first pair's value, else the whole text), tags off.
pub fn here(position: &str) -> String {
    let p = crate::ui::hud::strip_tags(position).trim().to_string();
    if !p.contains('=') {
        return p;
    }
    let pairs: Vec<(String, String)> =
        p.split(',').filter_map(|kv| kv.split_once('=')).map(|(k, v)| (k.trim().to_lowercase(), v.trim().to_string())).collect();
    let loc = pairs.iter().rev().find(|(k, _)| k == "location").map(|(_, v)| v.clone()).unwrap_or_default();
    if loc.is_empty() { pairs[0].1.clone() } else { loc }
}

/// A place id from an id or a name (case-insensitive), else the one place the key fuzzily names (fuzzy_place);
/// "" if the tree has no such place.
pub fn find(save: &Save, key: &str) -> String {
    let c = save.con();
    let hit: Option<String> =
        c.query_row("SELECT id FROM place WHERE id=?1 OR lower(name)=lower(?1) ORDER BY id<>?1 , ord LIMIT 1", [key], |r| r.get(0)).optional().ok().flatten();
    if let Some(id) = hit {
        return id;
    }
    let rows: Vec<[String; 4]> = c
        .prepare("SELECT id, name, kind, level FROM place ORDER BY ord, id")
        .and_then(|mut st| {
            st.query_map([], |r| {
                let g = |i: usize| r.get::<_, Option<String>>(i).map(Option::unwrap_or_default);
                Ok([g(0)?, g(1)?, g(2)?, g(3)?])
            })?
            .collect()
        })
        .unwrap_or_default();
    fuzzy_place(key, &rows)
}

const STOP: [&str; 11] = ["the", "a", "an", "of", "and", "at", "in", "on", "to", "near", "by"];

/// Content words of a place key / name / id ("loc:lanshan-market" -> lanshan, market).
fn pwords(s: &str) -> Vec<String> {
    let s = s.to_lowercase();
    let s = match s.split_once(':') {
        Some((a, b)) if !a.contains(' ') => b.to_string(),
        _ => s,
    };
    s.split(|c: char| !(c.is_ascii_lowercase() || c.is_ascii_digit())).filter(|w| !w.is_empty() && !STOP.contains(w)).map(String::from).collect()
}

/// Edit distance <= 1 (ASCII words).
fn lev1(a: &str, b: &str) -> bool {
    let (a, b) = (a.as_bytes(), b.as_bytes());
    if a.len().abs_diff(b.len()) > 1 {
        return false;
    }
    let mut i = 0;
    while i < a.len().min(b.len()) && a[i] == b[i] {
        i += 1;
    }
    let tail = |x: &[u8], k: usize| x.get(k..).unwrap_or(&[]).to_vec();
    tail(a, i + 1) == tail(b, i + 1) || tail(a, i) == tail(b, i + 1) || tail(a, i + 1) == tail(b, i)
}

fn wsim(a: &str, b: &str) -> bool {
    let n = a.len().min(b.len());
    a == b || (n >= 4 && (a.starts_with(b) || b.starts_with(a))) || (n >= 5 && lev1(a, b))
}

/// The place id a drifted key names: places = [id, name, kind, level]. Twin of python world.fuzzy_place.
pub fn fuzzy_place(key: &str, places: &[[String; 4]]) -> String {
    let kw = pwords(key);
    if kw.is_empty() {
        return String::new();
    }
    let generic: HashSet<String> = places.iter().flat_map(|p| pwords(&format!("{} {}", p[2], p[3]))).collect();
    let (mut best, mut best_id, mut tie) = (0usize, String::new(), false);
    for p in places {
        let pw: Vec<String> = pwords(&p[1]).into_iter().chain(pwords(&p[0])).collect();
        let hit: Vec<&String> = kw.iter().filter(|k| pw.iter().any(|w| wsim(k, w))).collect();
        if 2 * hit.len() < kw.len() || hit.iter().all(|k| generic.contains(*k)) {
            continue;
        }
        // full: 'lanshan-city' -> the city, not its market
        let sc = 2 * hit.len() + usize::from(pwords(&p[2]).iter().any(|w| kw.contains(w)));
        if sc > best {
            (best, best_id, tie) = (sc, p[0].clone(), false);
        } else if sc == best {
            tie = true;
        }
    }
    if tie { String::new() } else { best_id }
}

/// clock::register(world::fact): facts_lines for the hero's current place (STATE.md position) as "- " lines.
pub fn fact(root: &std::path::Path) -> String {
    let Some(save) = crate::core::store::save_of(root) else { return String::new() };
    let state = crate::core::store::read_to_string(&root.join("STATE.md")).unwrap_or_default().replace("\r\n", "\n");
    let rows = crate::core::validate::md_fields_text(&state);
    let pos = rows.iter().find(|(k, _)| k == "position").map(|(_, v)| v.as_str()).unwrap_or("");
    let pid = find(&save, &here(pos));
    let mut lines = if pid.is_empty() { vec![] } else { facts_lines(&save, &pid) };
    if !lines.is_empty() {
        let gaz = crate::core::store::read_to_string(&root.join("GAZETTEER.md")).unwrap_or_default();
        let reg = region_line(&save, &pid, &gaz);
        if !reg.is_empty() {
            lines.push(reg);
        }
    }
    match lines.split_first() {
        None => String::new(),
        Some((a, rest)) => std::iter::once(format!("- {a}")).chain(rest.iter().map(|x| format!("  {x}"))).collect::<Vec<_>>().join("\n"),
    }
}

/// GAZETTEER.md "- <id> — … | look: <words> [Tnnnn]" lines -> (id, words), first one per id wins. Twin: world.py _looks.
fn looks(text: &str) -> HashMap<String, String> {
    let mut out: HashMap<String, String> = HashMap::new();
    for ln in text.lines() {
        let s = ln.trim();
        let Some(body) = s.strip_prefix("- ") else { continue };
        let Some((_, after)) = s.split_once("| look:") else { continue };
        let Some(pid) = body.split_whitespace().next() else { continue };
        let mut look = after.split('|').next().unwrap_or("").trim().to_string();
        if look.ends_with(']') {
            if let Some(i) = look.rfind('[') {
                look = look[..i].trim().to_string();
            }
        }
        if !look.is_empty() {
            out.entry(pid.to_lowercase()).or_insert(look);
        }
    }
    out
}

/// CODE FACTS (REGION-01): the place's realm with its GAZETTEER looks, and the other realms whose flavour stays out
/// (a wuxia market never gets the neighbouring concession's holo-ads). "" when no realm sits above the place.
/// Twin: world.py region_line.
pub fn region_line(save: &Save, pid: &str, gazetteer: &str) -> String {
    let chain = chain_rows(save, pid);
    let Some(ri) = chain.iter().position(|r| r.level == "realm") else { return String::new() };
    let realm = &chain[ri];
    let others: Vec<String> = save
        .con()
        .prepare("SELECT name FROM place WHERE level='realm' AND id<>?1 ORDER BY ord, id")
        .and_then(|mut s| s.query_map([&realm.id], |x| x.get(0))?.collect())
        .unwrap_or_default();
    let lk = looks(gazetteer);
    let here_look = chain[..ri].iter().find_map(|r| lk.get(&r.id.to_lowercase()).cloned()).unwrap_or_default();
    let mut out = format!("Region: {} ({})", realm.name, realm.kind);
    if let Some(l) = lk.get(&realm.id.to_lowercase()) {
        out += &format!(", look: {l}");
    }
    if !here_look.is_empty() {
        out += &format!("; here: {here_look}");
    }
    out += " — describe this place with this region's own look, tech and customs only";
    if !others.is_empty() {
        out += &format!("; the flavour of {} belongs there, not here", others.join(", "));
    }
    out
}

// ---------------------------------------------------------------- tests (parity with world.py)

#[cfg(test)]
mod tests {
    use super::*;
    use crate::core::store;
    use std::path::PathBuf;

    const V: &str = include_str!("../../../python/rpgtui/data/world_vectors.json");

    fn tmp(name: &str) -> PathBuf {
        let d = std::env::temp_dir().join(format!("lbworld-{}-{name}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(&d).unwrap();
        d
    }

    fn sv(v: &Value) -> Vec<String> {
        strs(v)
    }

    fn sample(v: &Value) -> Value {
        v["validate"][0]["data"].clone()
    }

    #[test]
    fn world_vectors_templates_and_validate() {
        let v: Value = serde_json::from_str(V).unwrap();
        for (txt, want) in v["pick"].as_object().unwrap() {
            assert_eq!(pick_era(txt), want.as_str().unwrap(), "pick {txt:?}");
        }
        assert_eq!(genesis_schema("medieval").unwrap(), v["schema_medieval"]);
        use sha2::{Digest, Sha256};
        assert_eq!(hex::encode(Sha256::digest(genesis_prompt("wuxia", "a sect boy").unwrap().as_bytes())), v["prompt_sha"].as_str().unwrap());
        assert_eq!(sv(&template("wuxia+modern").unwrap()["levels"][3]["kinds"]), sv(&v["blend_kinds"]));
        for c in v["validate"].as_array().unwrap() {
            assert_eq!(validate(&c["data"], None).1, sv(&c["errors"]), "case {}", c["name"]);
        }
    }

    #[test]
    fn world_vectors_store_fill_prices() {
        let v: Value = serde_json::from_str(V).unwrap();
        let dir = tmp("store");
        let s = store::Save::open(&dir.join("g")).unwrap();
        assert!(store_world(&s, &sample(&v), None).unwrap().is_empty());
        assert_eq!(String::from_utf8(s.get(DOC).unwrap()).unwrap(), v["doc"].as_str().unwrap());
        assert_eq!(facts_lines(&s, "loc:tankard"), sv(&v["facts_tankard"]));
        assert_eq!(facts_lines(&s, "city:ostburg"), sv(&v["facts_ostburg_stub"]));
        // REGION-01 twin of world.py REGION_TANKARD
        let gaz = "- country:valdmark — x | look: grey keeps, rye [T0000]\n- loc:tankard — y | look: low beams";
        assert_eq!(
            region_line(&s, "loc:tankard", gaz),
            "Region: Valdmark (kingdom), look: grey keeps, rye; here: low beams — describe this place with this region's own look, tech and customs only; the flavour of Ostmark belongs there, not here"
        );
        assert_eq!(fill_prompt(&s, "city:ostburg"), v["fill_prompt"].as_str().unwrap());
        for row in v["prices"].as_array().unwrap() {
            let got = price(&s, row[0].as_str().unwrap(), row[1].as_str().unwrap(), row[2].as_str().unwrap(), row[3].as_f64().unwrap());
            assert_eq!(got, row[4].as_i64(), "{row}");
        }
        let got: Vec<Value> = services_at(&s, "city:greyhold").into_iter().map(|(a, b, c)| json!([a, b, c])).collect();
        assert_eq!(Value::Array(got), v["services_greyhold"]);
        let fill_data = |size: &str| -> Value {
            if size == "bad" {
                json!({"place": {"id": "city:ostburg", "level": "settlement", "kind": "city", "parent": "country:ostmark",
                                 "name": "Ostburg", "size": "village", "services": ["guild"]}})
            } else {
                json!({"place": {"id": "city:ostburg", "level": "settlement", "kind": "city", "parent": "country:ostmark",
                                 "name": "Ostburg", "size": "town", "services": ["lodging", "smith"]},
                       "places": [{"id": "loc:ost-gate", "level": "place", "kind": "gate", "parent": "city:ostburg", "name": "Iron Gate"}],
                       "offices": [{"place": "city:ostburg", "title": "Burgomaster", "npc": "npc:kell"}]})
            }
        };
        assert_eq!(fill_stub(&s, "city:ostburg", &fill_data("bad"), 7).unwrap(), sv(&v["fill_errors_bad"]));
        assert_eq!(fill_stub(&s, "village:fenwick", &fill_data("ok"), 7).unwrap(), sv(&v["fill_errors_locked"]));
        assert!(stub(&s, "city:ostburg").is_some() && !locked(&s, "city:ostburg"));
        assert!(fill_stub(&s, "city:ostburg", &fill_data("ok"), 7).unwrap().is_empty());
        assert!(stub(&s, "city:ostburg").is_none() && locked(&s, "city:ostburg") && locked(&s, "loc:ost-gate"));
        assert_eq!(String::from_utf8(s.get(DOC).unwrap()).unwrap(), v["doc_filled"].as_str().unwrap());
        assert_eq!(facts_lines(&s, "loc:ost-gate"), sv(&v["facts_gate"]));
        for h in v["here"].as_array().unwrap() {
            assert_eq!(find(&s, &here(h[0].as_str().unwrap())), h[1].as_str().unwrap(), "{h}");
        }
        // .md round trip: export -> import re-derives the tables from WORLDTREE.md
        let before: Vec<Option<Place>> = ["city:ostburg", "village:fenwick", "loc:ost-gate"].iter().map(|p| place(&s, p)).collect();
        store::export(&s, Some(&dir.join("out"))).unwrap();
        let b = store::import_folder(&dir.join("out"), Some(&dir.join("b"))).unwrap();
        let after: Vec<Option<Place>> = ["city:ostburg", "village:fenwick", "loc:ost-gate"].iter().map(|p| place(&b, p)).collect();
        assert_eq!(before, after);
        assert_eq!(services_at(&b, "village:fenwick"), services_at(&s, "village:fenwick"));
        s.put("STATE.md", b"| field | value |\n|---|---|\n| last_turn | T0001 |\n", None).unwrap();
        assert_eq!(store_world(&s, &sample(&v), None).unwrap(), [text("locked_note")], "no genesis after the first committed turn");
        s.close();
        b.close();
        drop((s, b));
        let _ = std::fs::remove_dir_all(&dir);
    }
}
