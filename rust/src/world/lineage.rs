//! World lineage (docs/features/world-lineage.md): a world that passes through many hands. A pack carries its ledger
//! (LINEAGE.md): one CHAPTER per run (fact_run) + a history star schema (facts: run, beat, death, deed, change,
//! whatif; dims: hero, place, faction, era). append_chapter at export; timeline + start_at(date) at import (settled
//! runs' deltas applied, mid-story heroes walk again as ghosts, future runs hidden / rewound); branch_import turns
//! another branch's differences into ripple seeds; schedule plans the idle wave's ghost AI calls (ghost::tick stays
//! the only firer / rewriter). Truth = the tables in game.db; LINEAGE.md their .md copy. Tuning + text:
//! python/rpgtui/data/lineage.json. Twin: python rpgtui/world/lineage.py (vectors data/lineage_vectors.json).
#![allow(dead_code)] // integration wires the callers (export / import screen / idle wave / /lineage)
use crate::core::records::{self, J};
use rusqlite::types::{Value as S, ValueRef};
use rusqlite::Connection;
use serde_json::{json, Map, Value};
use std::collections::{BTreeMap, BTreeSet, HashMap};
use std::path::Path;
use std::sync::OnceLock;

fn d() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/lineage.json")).expect("lineage.json"))
}

fn s(k: &str) -> String { d()[k].as_str().unwrap_or("").to_string() }
/// a lineage.json text (screens.YearScreen labels)
pub fn text(k: &str) -> &'static str { d()[k].as_str().unwrap_or("") }
fn n(k: &str) -> i64 { d()[k].as_i64().unwrap_or(0) }
fn sc(k: &str) -> i64 { d()["sched"][k].as_i64().unwrap_or(0) }
fn strs(v: &Value) -> Vec<String> { v.as_array().into_iter().flatten().filter_map(|x| x.as_str().map(String::from)).collect() }
fn st(v: &Value, k: &str) -> String { v[k].as_str().unwrap_or("").to_string() }
fn iv(v: &Value, k: &str) -> i64 { v[k].as_i64().unwrap_or(0) }
fn open_id() -> String { s("open_id") }
fn fill(t: &str, v: &[(&str, String)]) -> String { v.iter().fold(t.to_string(), |a, (k, x)| a.replace(&format!("{{{k}}}"), x)) }
/// python ghost._txt(v, n): one clean line, no '|', at most n chars.
fn clean_n(raw: &str, max: usize) -> String {
    let one = raw.split_whitespace().collect::<Vec<_>>().join(" ").replace('|', "/");
    one.chars().take(max).collect::<String>().trim().to_string()
}
fn clean(raw: &str) -> String { clean_n(raw, 300) }
fn js(v: &Value) -> String { serde_json::to_string(v).unwrap_or_default() }
fn read(root: &Path, rel: &str) -> String {
    let p = root.join(rel);
    if crate::core::store::is_file(&p) {
        crate::core::store::read(&p).map(|b| String::from_utf8_lossy(&b).into_owned()).unwrap_or_default()
    } else {
        String::new()
    }
}
fn push(a: &mut Value, v: Value) {
    if let Some(x) = a.as_array_mut() {
        x.push(v);
    }
}
fn rows<'a>(t: &'a Value, name: &str) -> Vec<&'a Value> { t[name].as_array().map(|a| a.iter().collect()).unwrap_or_default() }

/// (table, columns, integer columns, primary key)
const TABLES: [(&str, &[&str], &[&str], &[&str]); 10] = [
    ("fact_run", &["id", "ord", "parent", "hero", "start", "end", "fate", "era", "summary", "story", "compact", "baked", "via"],
     &["ord", "start", "end", "compact", "baked"], &["id"]),
    ("fact_beat", &["run", "id", "at", "place", "who", "what", "public", "needs", "effects"], &["at", "public"], &["run", "id"]),
    ("fact_death", &["run", "who", "at", "place", "cause"], &["at"], &["run", "who"]),
    ("fact_deed", &["run", "ord", "text"], &["ord"], &["run", "ord"]),
    ("fact_change", &["run", "ord", "file", "heading", "before", "after"], &["ord"], &["run", "ord"]),
    ("fact_whatif", &["run", "ghost", "hero", "fate", "was", "now", "changes"], &[], &["run", "ghost"]),
    ("dim_hero", &["id", "name", "alias", "card", "goal", "legend"], &[], &["id"]),
    ("dim_place", &["id", "name", "parent"], &[], &["id"]),
    ("dim_faction", &["id", "name"], &[], &["id"]),
    ("dim_era", &["id", "start", "end"], &["start", "end"], &["id"]),
];
const BY_RUN: [&str; 5] = ["fact_beat", "fact_death", "fact_deed", "fact_change", "fact_whatif"];

// ---------------------------------------------------------------- the ledger as .md (pure)

/// A table cell: ints plain, text JSON-escaped (newlines and '|' as JSON escapes) so it reads back exactly.
pub fn cell(v: &Value) -> String {
    if let Some(i) = v.as_i64() {
        return i.to_string();
    }
    let t = v.as_str().unwrap_or("");
    let q = serde_json::to_string(t).unwrap_or_default();
    q[1..q.len() - 1].replace('|', "\\u007c")
}

pub fn uncell(c: &str, is_int: bool) -> Value {
    if is_int {
        let b = c.strip_prefix('-').unwrap_or(c);
        return json!(if !b.is_empty() && b.chars().all(|x| x.is_ascii_digit()) { c.parse::<i64>().unwrap_or(0) } else { 0 });
    }
    serde_json::from_str::<String>(&format!("\"{c}\"")).map(Value::String).unwrap_or_else(|_| json!(c))
}

pub fn empty() -> Value { Value::Object(TABLES.iter().map(|t| (t.0.to_string(), json!([]))).collect()) }

/// Pure: the ledger -> LINEAGE.md (rows sorted by primary key).
pub fn render_doc(t: &Value) -> String {
    let mut out = s("doc_head");
    for (name, cols, ints, pk) in TABLES {
        out += &format!("\n## {name}\n| {} |\n|{}\n", cols.join(" | "), "---|".repeat(cols.len()));
        let mut rs = rows(t, name);
        let key = |r: &Value| -> Vec<String> {
            pk.iter().map(|k| if ints.contains(k) { format!("{:020}", iv(r, k)) } else { r[*k].as_str().map(String::from).unwrap_or_else(|| r[*k].to_string()) }).collect()
        };
        rs.sort_by_key(|r| key(r));
        for r in rs {
            let cs: Vec<String> = cols.iter().map(|c| {
                let v = r.get(*c).cloned().unwrap_or(if ints.contains(c) { json!(0) } else { json!("") });
                cell(&v)
            }).collect();
            out += &format!("| {} |\n", cs.join(" | "));
        }
    }
    out
}

/// Pure: LINEAGE.md -> the ledger {table: [row objects]}.
pub fn parse_doc(text: &str) -> Value {
    let mut t = empty();
    let mut cur: Option<&(&str, &[&str], &[&str], &[&str])> = None;
    for line in text.split('\n') {
        if let Some(h) = line.strip_prefix("## ") {
            cur = TABLES.iter().find(|x| x.0 == h.trim());
            continue;
        }
        let Some(tb) = cur else { continue };
        if !line.starts_with('|') {
            continue;
        }
        let ln = line.trim();
        let c: Vec<String> = if ln.ends_with('|') && ln.len() >= 2 { ln[1..ln.len() - 1].split('|').map(|x| x.trim().to_string()).collect() } else { vec![] };
        if c.len() != tb.1.len() || c.iter().zip(tb.1.iter()).all(|(a, b)| a == b) || c.concat().chars().all(|ch| "-: ".contains(ch)) {
            continue;
        }
        let row: Map<String, Value> = tb.1.iter().zip(c.iter()).map(|(k, x)| (k.to_string(), uncell(x, tb.2.contains(k)))).collect();
        push(&mut t[tb.0], Value::Object(row));
    }
    t
}

// ---------------------------------------------------------------- game.db + LINEAGE.md

/// The lineage tables; a save without them (new, or imported from .md / a pack) fills them from LINEAGE.md.
pub fn ensure_schema(c: &Connection) {
    if c.query_row("SELECT 1 FROM sqlite_master WHERE type='table' AND name='fact_run'", [], |_| Ok(())).is_ok() {
        return;
    }
    for (name, cols, ints, pk) in TABLES {
        let cs: Vec<String> = cols.iter().map(|x| format!("{x} {}", if ints.contains(x) { "INTEGER" } else { "TEXT" })).collect();
        let _ = c.execute_batch(&format!("CREATE TABLE IF NOT EXISTS {name} ({}, PRIMARY KEY ({}))", cs.join(", "), pk.join(", ")));
    }
    let body: Option<Vec<u8>> = c.query_row("SELECT body FROM doc WHERE path=?1", [s("doc")], |r| r.get(0)).ok();
    insert(c, &parse_doc(&body.map(|b| String::from_utf8_lossy(&b).into_owned()).unwrap_or_default()));
}

fn sqlv(v: Option<&Value>) -> S {
    match v {
        Some(Value::Number(x)) => S::Integer(x.as_i64().unwrap_or(0)),
        Some(Value::String(x)) => S::Text(x.clone()),
        Some(Value::Bool(b)) => S::Integer(*b as i64),
        _ => S::Null,
    }
}

fn insert(c: &Connection, t: &Value) {
    for (name, cols, _, _) in TABLES {
        let sql = format!("INSERT OR REPLACE INTO {name}({}) VALUES ({})", cols.join(", "), vec!["?"; cols.len()].join(", "));
        for r in rows(t, name) {
            let _ = c.execute(&sql, rusqlite::params_from_iter(cols.iter().map(|k| sqlv(r.get(*k)))));
        }
    }
}

fn jv(r: ValueRef) -> Value {
    match r {
        ValueRef::Null => Value::Null,
        ValueRef::Integer(x) => json!(x),
        ValueRef::Real(x) => json!(x),
        ValueRef::Text(t) | ValueRef::Blob(t) => json!(String::from_utf8_lossy(t)),
    }
}

/// The whole ledger of this save (a plain folder: parsed from LINEAGE.md).
pub fn tables(root: &Path) -> Value {
    let Some(sv) = crate::core::store::save_of(root) else { return parse_doc(&read(root, &s("doc"))) };
    sv.tx(|c| {
        ensure_schema(c);
        let mut out = Map::new();
        for (name, cols, _, pk) in TABLES {
            let mut q = c.prepare(&format!("SELECT {} FROM {name} ORDER BY {}", cols.join(", "), pk.join(", "))).map_err(|e| e.to_string())?;
            let rs: Vec<Value> = q.query_map([], |r| {
                let mut m = Map::new();
                for (i, k) in cols.iter().enumerate() {
                    m.insert(k.to_string(), jv(r.get_ref(i)?));
                }
                Ok(Value::Object(m))
            }).and_then(|x| x.collect::<Result<Vec<_>, _>>()).map_err(|e| e.to_string())?;
            out.insert(name.to_string(), Value::Array(rs));
        }
        Ok(Value::Object(out))
    }).unwrap_or_else(|_| empty())
}

/// Replace the ledger (one transaction) + rewrite LINEAGE.md. ponytail: whole-ledger rewrite (a few hundred rows).
fn save(root: &Path, t: &Value) {
    let Some(sv) = crate::core::store::save_of(root) else { return };
    let _ = sv.tx(|c| {
        ensure_schema(c);
        for (name, ..) in TABLES {
            c.execute(&format!("DELETE FROM {name}"), []).map_err(|e| e.to_string())?;
        }
        insert(c, t);
        crate::core::store::put_on(c, &s("doc"), render_doc(t).as_bytes(), None)
    });
}

// ---------------------------------------------------------------- the tree (pure)

fn run_of<'a>(t: &'a Value, id: &str) -> Option<&'a Value> { rows(t, "fact_run").into_iter().find(|r| st(r, "id") == id) }

/// The run this world continues from: the open run, else the newest own chapter (not merged from a branch).
pub fn head(t: &Value) -> String {
    let rs = rows(t, "fact_run");
    if rs.iter().any(|r| st(r, "id") == open_id()) {
        return open_id();
    }
    let own: Vec<&Value> = rs.iter().copied().filter(|r| st(r, "via").is_empty()).collect();
    let pool = if own.is_empty() { rs } else { own };
    pool.into_iter().max_by(|a, b| (iv(a, "ord"), st(a, "id")).cmp(&(iv(b, "ord"), st(b, "id")))).map(|r| st(r, "id")).unwrap_or_default()
}

/// The ancestor chain of `top` (default: head), oldest first.
pub fn line(t: &Value, top: Option<&str>) -> Vec<Value> {
    let mut x = top.map(String::from).unwrap_or_else(|| head(t));
    let mut out: Vec<Value> = vec![];
    while let Some(r) = run_of(t, &x) {
        if out.iter().any(|o| st(o, "id") == x) {
            break;
        }
        out.push(r.clone());
        x = st(r, "parent");
    }
    out.reverse();
    out
}

/// Pure: the head line's runs at a start date -> settled / mid / future (see lineage.py split()).
pub fn split(t: &Value, date: i64) -> Value {
    let mut out = json!({"settled": [], "mid": [], "future": []});
    for r in line(t, None) {
        let id = st(&r, "id");
        if id == open_id() {
            continue;
        }
        let k = if iv(&r, "end") <= date { "settled" } else if iv(&r, "start") > date { "future" } else { "mid" };
        push(&mut out[k], json!(id));
    }
    out
}

/// Pure: all but the newest `keep` chapters keep beats + summary + deltas; their story goes, deeds are capped.
pub fn compact_rows(t: &mut Value, keep: i64) -> Vec<String> {
    let mut old: Vec<(i64, String)> = rows(t, "fact_run").iter().filter(|r| st(r, "id") != open_id()).map(|r| (iv(r, "ord"), st(r, "id"))).collect();
    old.sort_by_key(|x| x.0);
    let cut = if keep == 0 { old.len() } else { old.len().saturating_sub(keep as usize) };
    let mut out = vec![];
    for (_, id) in old.into_iter().take(cut) {
        let Some(r) = t["fact_run"].as_array_mut().and_then(|a| a.iter_mut().find(|r| st(r, "id") == id)) else { continue };
        if iv(r, "compact") != 0 {
            continue;
        }
        r["story"] = json!("");
        r["compact"] = json!(1);
        let mut ds: Vec<Value> = rows(t, "fact_deed").into_iter().filter(|x| st(x, "run") == id).cloned().collect();
        ds.sort_by_key(|x| iv(x, "ord"));
        let mut keep_: Vec<Value> = rows(t, "fact_deed").into_iter().filter(|x| st(x, "run") != id).cloned().collect();
        keep_.extend(ds.into_iter().take(n("compact_deeds") as usize));
        t["fact_deed"] = Value::Array(keep_);
        out.push(id);
    }
    out
}

fn sections(text: &str) -> Vec<(String, String)> {
    let mut out: Vec<(String, Vec<String>)> = vec![];
    let mut cur: Option<usize> = None;
    for ln in text.split('\n') {
        if ln.starts_with("## ") {
            let h = ln.trim_end().to_string();
            let i = match out.iter().position(|(x, _)| *x == h) {
                Some(i) => { out[i].1.clear(); i }
                None => { out.push((h, vec![])); out.len() - 1 }
            };
            cur = Some(i);
        } else if let Some(i) = cur {
            out[i].1.push(ln.to_string());
        }
    }
    out.into_iter().map(|(h, b)| (h, b.join("\n").trim_matches('\n').to_string())).collect()
}

/// Pure: the '## ' sections of a world file that are new or changed -> [[heading, before, after]] (before "" = new).
pub fn section_diff(old: &str, new: &str) -> Vec<[String; 3]> {
    let a = sections(old);
    sections(new).into_iter().filter_map(|(h, t)| {
        let was = a.iter().find(|(x, _)| *x == h).map(|(_, b)| b.clone());
        if was.as_deref() == Some(t.as_str()) { None } else { Some([h, was.unwrap_or_default(), t]) }
    }).collect()
}

/// Pure: their head line vs ours -> {ancestor, theirs, events} (see lineage.py branch_diff()).
pub fn branch_diff(ours: &Value, theirs: &Value) -> Value {
    let mine: Vec<String> = line(ours, None).iter().map(|r| st(r, "id")).collect();
    let tl = line(theirs, None);
    let anc = tl.iter().rev().map(|r| st(r, "id")).find(|x| mine.contains(x)).unwrap_or_default();
    let after = |ln: &[Value], a: &str| -> Vec<Value> {
        if a.is_empty() { ln.to_vec() } else { ln.iter().position(|r| st(r, "id") == a).map(|i| ln[i + 1..].to_vec()).unwrap_or_default() }
    };
    let new = after(&tl, &anc);
    let new_ids: BTreeSet<String> = new.iter().map(|r| st(r, "id")).collect();
    let ours_after: BTreeSet<String> = if anc.is_empty() { mine.iter().cloned().collect() } else { after(&line(ours, None), &anc).iter().map(|r| st(r, "id")).collect() };
    let net = |t: &Value, runs: &BTreeSet<String>| -> Vec<((String, String), (String, String))> {
        let o: HashMap<String, i64> = rows(t, "fact_run").iter().map(|r| (st(r, "id"), iv(r, "ord"))).collect();
        let mut cs: Vec<&Value> = rows(t, "fact_change").into_iter().filter(|c| runs.contains(&st(c, "run"))).collect();
        cs.sort_by_key(|c| (o.get(&st(c, "run")).copied().unwrap_or(0), iv(c, "ord")));
        let mut out: Vec<((String, String), (String, String))> = vec![];
        for c in cs {
            let k = (st(c, "file"), st(c, "heading"));
            let v = (st(c, "after"), st(c, "run"));
            match out.iter().position(|(x, _)| *x == k) {
                Some(i) => out[i].1 = v,
                None => out.push((k, v)),
            }
        }
        out
    };
    let hero: HashMap<String, String> = rows(theirs, "fact_run").iter().map(|r| (st(r, "id"), st(r, "hero"))).collect();
    let hn = |run: &str| hero.get(run).cloned().unwrap_or_else(|| run.to_string());
    let (mine_net, their_net) = (net(ours, &ours_after), net(theirs, &new_ids));
    let mut events = vec![];
    for ((f, h), (txt, run)) in their_net {
        if mine_net.iter().find(|(k, _)| k.0 == f && k.1 == h).map(|(_, v)| v.0.clone()) != Some(txt.clone()) {
            events.push(json!({"op": "section", "file": f, "heading": h, "text": txt,
                               "why": fill(&s("why_change"), &[("hero", hn(&run)), ("heading", h.clone())])}));
        }
    }
    let dead_here: BTreeSet<String> = rows(ours, "fact_death").iter().map(|x| st(x, "who")).collect();
    let mut ds: Vec<&Value> = rows(theirs, "fact_death");
    ds.sort_by_key(|x| (iv(x, "at"), st(x, "who")));
    for x in ds {
        if new_ids.contains(&st(x, "run")) && !dead_here.contains(&st(x, "who")) {
            events.push(json!({"op": "death", "npc": x["who"], "place": x["place"],
                               "why": fill(&s("why_death"), &[("hero", hn(&st(x, "run"))), ("who", st(x, "who"))])}));
        }
    }
    json!({"ancestor": anc, "theirs": new.iter().map(|r| st(r, "id")).collect::<Vec<_>>(), "events": events})
}

// ---------------------------------------------------------------- export: append this run's chapter

pub fn ghost_id(run: &str) -> String { format!("{}{}", crate::social::ghost::key("id_prefix"), crate::social::ghost::slug(run)) }

fn genesis_changes(root: &Path) -> Vec<[String; 4]> {
    let g = root.join(".genesis");
    if !crate::core::store::is_dir(&g) {
        return vec![];
    }
    let skip = strs(&d()["delta_skip"]);
    let mut names: Vec<String> = crate::core::store::list(&g).into_iter().filter(|(nm, dir)| !dir && nm.ends_with(".md")).map(|(nm, _)| nm).collect();
    names.sort();
    let mut out = vec![];
    for name in names.into_iter().filter(|x| !skip.contains(x)) {
        let old = crate::core::store::read(&g.join(&name)).map(|b| String::from_utf8_lossy(&b).into_owned()).unwrap_or_default();
        for [h, a, b] in section_diff(&old, &read(root, &name)) {
            out.push([name.clone(), h, a, b]);
        }
    }
    out
}

/// Hand-back: what became of each ghost hero in this run (its fate beat now + the beats the hero bent).
fn whatif(root: &Path, run: &str) -> Vec<Value> {
    let mut out = vec![];
    for g in crate::social::ghost::ghosts(root) {
        let gid = st(&g, "id");
        let (f, vs) = (crate::social::ghost::fate(root, &gid), crate::social::ghost::versions(root, &gid, false));
        if f.as_object().map_or(true, |m| m.is_empty()) && vs.is_empty() {
            continue;
        }
        let ch: Vec<Value> = vs.iter().take(n("whatif_max") as usize).map(|x| json!({"was": x["was"], "now": x["now"], "cause": x["cause"]})).collect();
        out.push(json!({"run": run, "ghost": gid, "hero": g["name"], "fate": st(&f, "state"), "was": st(&f, "was"), "now": st(&f, "now"),
                        "changes": js(&json!(ch))}));
    }
    out
}

fn retain(t: &mut Value, name: &str, f: impl Fn(&Value) -> bool) {
    if let Some(a) = t[name].as_array_mut() {
        a.retain(|r| f(r));
    }
}

fn max_ord(t: &Value) -> i64 { rows(t, "fact_run").iter().map(|r| iv(r, "ord")).max().unwrap_or(0).max(0) }

/// Export / pack hook: write (or refresh) this run's chapter, then compact (see lineage.py append_chapter()).
pub fn append_chapter(root: &Path, alias: &str, fate: &str, rec: Option<&Value>, summary: &str) -> Value {
    let Some(sv) = crate::core::store::save_of(root) else { return json!({"error": s("err_db")}) };
    let null = Value::Null;
    let rec = rec.unwrap_or(&null);
    let info = crate::pack::legacy::info(root);
    let mut t = tables(root);
    let get = |k: &str| info.get(k).cloned().unwrap_or_default();
    let rid = [get("id"), st(rec, "id")].into_iter().find(|x| !x.is_empty())
        .unwrap_or_else(|| format!("run-{}", rows(&t, "fact_run").len() + 1));
    let old = run_of(&t, &rid).or_else(|| run_of(&t, &open_id())).cloned();
    let now = crate::core::clock::now(root);
    let parent = old.as_ref().map_or_else(|| head(&t), |o| st(o, "parent"));
    let born = get("born");
    let start = old.as_ref().map_or_else(|| born.trim().parse::<i64>().unwrap_or(0), |o| iv(o, "start"));
    let fate = [fate.to_string(), st(rec, "fate"), get("state"), "alive".into()].into_iter().find(|x| !x.is_empty()).unwrap_or_default();
    let hero = if st(rec, "hero").is_empty() { crate::pack::legacy::hero_name(root) } else { st(rec, "hero") };
    let chron: Vec<String> = read(root, "CHRONICLE.md").split('\n').filter(|l| l.trim().starts_with('-'))
        .map(|l| l.trim_matches(|c| c == '-' || c == ' ').trim().to_string()).collect();
    let pick = [summary.to_string(), st(rec, "legend"), chron.last().cloned().unwrap_or_default()].into_iter().find(|x| !x.is_empty()).unwrap_or_default();
    let summ = clean_n(&pick, n("summary_max") as usize);
    let era = sv.meta("world_era").unwrap_or_default();
    let ord = old.as_ref().map_or_else(|| max_ord(&t) + 1, |o| iv(o, "ord"));
    let (rid_, op) = (rid.clone(), open_id());
    for name in BY_RUN {
        retain(&mut t, name, |r| st(r, "run") != rid_ && st(r, "run") != op);
    }
    retain(&mut t, "dim_hero", |r| st(r, "id") != rid_ && st(r, "id") != op);
    retain(&mut t, "fact_run", |r| st(r, "id") != rid_ && st(r, "id") != op);
    let story: String = crate::social::ghost::story_doc(root, if rec.is_null() { None } else { Some(rec) }).chars().take(n("story_max") as usize).collect();
    push(&mut t["fact_run"], json!({"id": rid, "ord": ord, "parent": parent, "hero": hero, "start": start, "end": now, "fate": fate,
                                    "era": era, "summary": summ, "story": story, "compact": 0, "baked": 0, "via": ""}));
    for (i, [f, h, a, b]) in genesis_changes(root).into_iter().enumerate() {
        push(&mut t["fact_change"], json!({"run": rid, "ord": i, "file": f, "heading": h, "before": a, "after": b}));
    }
    for (i, x) in crate::pack::legacy::deeds(root).into_iter().enumerate() {
        push(&mut t["fact_deed"], json!({"run": rid, "ord": i, "text": clean(&x)}));
    }
    let gone: BTreeSet<String> = rows(&t, "fact_death").iter().map(|x| st(x, "who")).collect();
    let mut dead: Vec<String> = strs(&crate::social::ghost::live(root)["dead"]).into_iter().filter(|w| !gone.contains(w)).collect();
    if strs(&d()["gone_fates"]).contains(&fate) {
        dead.push(hero.clone());
    }
    let mut seen = BTreeSet::new();
    for w in dead {
        if seen.insert(w.clone()) {
            push(&mut t["fact_death"], json!({"run": rid, "who": w, "at": now, "place": "", "cause": ""}));
        }
    }
    for w in whatif(root, &rid) {
        push(&mut t["fact_whatif"], w);
    }
    let alias = if clean(alias).is_empty() { s("alias_default") } else { clean(alias) };
    let card: String = read(root, "CHARACTER.md").trim().chars().take(n("card_max") as usize).collect();
    push(&mut t["dim_hero"], json!({"id": rid, "name": hero, "alias": alias, "card": card, "goal": clean(&st(rec, "unfinished")),
                                    "legend": clean(&st(rec, "legend"))}));
    let got = sv.tx(|c| {
        let q2 = |sql: &str| -> Result<Vec<(String, String, String)>, String> {
            let mut q = c.prepare(sql).map_err(|e| e.to_string())?;
            let v = q.query_map([], |r| {
                let g = |i: usize| r.get::<_, Option<String>>(i).map(|x| x.unwrap_or_default());
                Ok((g(0)?, g(1)?, g(2)?))
            }).and_then(|x| x.collect::<Result<Vec<_>, _>>()).map_err(|e| e.to_string());
            v
        };
        let places = q2("SELECT id, name, parent FROM place")?;
        crate::social::trade::ensure_schema(c);
        let facs = q2("SELECT key, name, '' FROM standing")?;
        Ok((places, facs))
    });
    let (places, facs) = got.unwrap_or_default();
    let upsert = |t: &mut Value, name: &str, row: Value| {
        let id = st(&row, "id");
        match t[name].as_array().and_then(|a| a.iter().position(|r| st(r, "id") == id)) {
            Some(i) => t[name][i] = row,
            None => push(&mut t[name], row),
        }
    };
    for (a, b, p) in places {
        upsert(&mut t, "dim_place", json!({"id": a, "name": b, "parent": p}));
    }
    for (a, b, _) in facs {
        let nm = if b.is_empty() { a.clone() } else { b };
        upsert(&mut t, "dim_faction", json!({"id": a, "name": nm}));
    }
    let mut eras: Vec<Value> = vec![];
    for r in rows(&t, "fact_run") {
        let e = st(r, "era");
        if e.is_empty() || st(r, "id") == open_id() {
            continue;
        }
        match eras.iter().position(|x| st(x, "id") == e) {
            Some(i) => {
                let (a, b) = (iv(&eras[i], "start").min(iv(r, "start")), iv(&eras[i], "end").max(iv(r, "end")));
                eras[i]["start"] = json!(a);
                eras[i]["end"] = json!(b);
            }
            None => eras.push(json!({"id": e, "start": r["start"], "end": r["end"]})),
        }
    }
    t["dim_era"] = Value::Array(eras);
    let comp = compact_rows(&mut t, n("full_runs"));
    save(root, &t);
    let cnt = |name: &str| rows(&t, name).iter().filter(|r| st(r, "run") == rid).count();
    json!({"run": rid, "parent": parent, "changes": cnt("fact_change"), "deaths": cnt("fact_death"), "whatif": cnt("fact_whatif"),
           "compacted": comp})
}

/// After a lineage ghost's extraction pass: keep its ORIGINAL beats in fact_beat (absolute minutes). -> rows stored.
pub fn record_beats(root: &Path, gid: &str) -> usize {
    let mut t = tables(root);
    let Some(run) = rows(&t, "fact_run").iter().map(|r| st(r, "id")).find(|r| ghost_id(r) == gid) else { return 0 };
    if rows(&t, "fact_beat").iter().any(|b| st(b, "run") == run) {
        return 0;
    }
    let bs: Vec<Value> = crate::social::ghost::beats(root, Some(gid)).into_iter().filter(|b| st(b, "src").is_empty()).collect();
    for b in &bs {
        push(&mut t["fact_beat"], json!({"run": run, "id": b["id"], "at": b["at"], "place": b["place"], "who": js(&b["who"]),
                                         "what": b["what"], "public": (b["public"] == true) as i64, "needs": js(&b["needs"]),
                                         "effects": js(&b["effects"])}));
    }
    save(root, &t);
    bs.len()
}

// ---------------------------------------------------------------- import: the timeline + the start year

/// The import screen: every chapter, oldest start first, with what-ifs (src = a .lbworld pack or a game folder).
pub fn timeline(src: &Path) -> Vec<Value> {
    let (t, cal) = if src.extension().map_or(false, |e| e == "lbworld") {
        let doc = crate::pack::worldpack::read(src).ok();
        let text = doc.as_ref().and_then(|x| x["files"][&s("doc")].as_str().map(String::from)).unwrap_or_default();
        (parse_doc(&text), None)
    } else {
        (tables(src), crate::core::store::save_of(src).map(|_| crate::core::clock::calendar(src)))
    };
    let on: BTreeSet<String> = line(&t, None).iter().map(|r| st(r, "id")).collect();
    let heroes: HashMap<String, Value> = rows(&t, "dim_hero").iter().map(|h| (st(h, "id"), (*h).clone())).collect();
    let mut rs = rows(&t, "fact_run");
    rs.sort_by_key(|r| (iv(r, "start"), iv(r, "ord")));
    let mut wf = rows(&t, "fact_whatif");
    wf.sort_by_key(|w| st(w, "ghost"));
    let mut out = vec![];
    for r in rs {
        let id = st(r, "id");
        if id == open_id() {
            continue;
        }
        let txt = |k: &str| cal.as_ref().map_or(String::new(), |c| crate::core::clock::render(iv(r, k), c));
        out.push(json!({"id": id, "hero": r["hero"], "alias": heroes.get(&id).map_or(String::new(), |h| st(h, "alias")),
            "parent": r["parent"], "start": r["start"], "end": r["end"], "fate": r["fate"], "summary": r["summary"],
            "line": on.contains(&id), "via": r["via"], "compact": iv(r, "compact") != 0, "start_text": txt("start"), "end_text": txt("end"),
            "whatif": wf.iter().filter(|w| st(w, "run") == id)
                .map(|w| json!({"ghost": w["ghost"], "hero": w["hero"], "fate": w["fate"], "was": w["was"], "now": w["now"]})).collect::<Vec<_>>()}));
    }
    out
}

/// Pure: a run's stored beats from `date` on, in the AI form ghost::load_beats takes (see lineage.py ai_beats()).
pub fn ai_beats(rs: &[Value], gid: &str, date: i64, dm: i64) -> Vec<Value> {
    let gs = format!("{}-", crate::social::ghost::gs(gid));
    let strip = |x: &str| x.strip_prefix(gs.as_str()).unwrap_or(x).to_string();
    let mut keep: Vec<&Value> = rs.iter().filter(|b| iv(b, "at") >= date).collect();
    keep.sort_by_key(|b| (iv(b, "at"), st(b, "id")));
    let ids: BTreeSet<String> = keep.iter().map(|b| st(b, "id")).collect();
    let parse = |x: &Value| -> Value { serde_json::from_str(x.as_str().filter(|v| !v.is_empty()).unwrap_or("[]")).unwrap_or(json!([])) };
    keep.iter().map(|b| {
        let needs: Vec<Value> = parse(&b["needs"]).as_array().cloned().unwrap_or_default().into_iter()
            .filter(|nd| nd["kind"] != "beat" || ids.contains(&st(nd, "beat")))
            .map(|nd| if nd["kind"] == "beat" { json!({"beat": strip(&st(&nd, "beat"))}) } else { nd }).collect();
        let off = iv(b, "at") - date;
        json!({"id": strip(&st(b, "id")), "day": off / dm, "hour": off % dm / 60, "where": b["place"], "who": parse(&b["who"]),
               "what": b["what"], "public": iv(b, "public") != 0, "needs": needs, "effects": parse(&b["effects"])})
    }).collect()
}

/// A run's hero walks this world as a ghost (its LEGENDS.md card + ghost row). -> the ghost id ("" if refused).
fn attach(root: &Path, r: &Value, hero: &Value) -> String {
    let gid = ghost_id(&st(r, "id"));
    let ld = crate::social::ghost::key("legends_doc");
    let old = read(root, &ld);
    if crate::social::ghost::section(&old, &format!("## {gid}")).is_empty() {
        let head = if old.is_empty() { crate::social::ghost::legends_head() } else { old.trim_end_matches('\n').to_string() + "\n" };
        let goal = if st(hero, "goal").is_empty() { "-".to_string() } else { st(hero, "goal") };
        let card = fill(&crate::social::ghost::key("legend_card"), &[("id", gid.clone()), ("hero", st(r, "hero")), ("goal", goal), ("card", st(hero, "card"))]);
        let _ = crate::core::store::write(&root.join(&ld), head + &card);
    }
    let legend = if st(hero, "legend").is_empty() { st(r, "summary") } else { st(hero, "legend") };
    let story = if st(r, "story").is_empty() { st(r, "summary") } else { st(r, "story") };
    let got = crate::social::ghost::attach(root, &gid, &st(r, "hero"), &st(hero, "goal"), &legend, &story, "lineage");
    if got["ghost"].is_string() { gid } else { String::new() }
}

fn set_baked(t: &mut Value, id: &str, v: i64) {
    if let Some(r) = t["fact_run"].as_array_mut().and_then(|a| a.iter_mut().find(|r| st(r, "id") == id)) {
        r["baked"] = json!(v);
    }
}

/// The player picked the start date (import screen). -> {settled, mid, future, ghosts, extract, applied, reverted,
/// rejected} or {error} (see lineage.py start_at()).
pub fn start_at(root: &Path, date: i64) -> Value {
    if crate::core::store::save_of(root).is_none() {
        return json!({"error": s("err_db")});
    }
    let mut t = tables(root);
    if run_of(&t, &open_id()).is_some() {
        return json!({"error": s("err_open")});
    }
    let sp = split(&t, date);
    let (settled, mid, future) = (strs(&sp["settled"]), strs(&sp["mid"]), strs(&sp["future"]));
    let changes = |t: &Value, rid: &str| -> Vec<Value> {
        let mut cs: Vec<Value> = rows(t, "fact_change").into_iter().filter(|c| st(c, "run") == rid).cloned().collect();
        cs.sort_by_key(|c| iv(c, "ord"));
        cs
    };
    let (mut ops, mut rev, mut app) = (vec![], vec![], vec![]);
    let mut back: Vec<Value> = mid.iter().chain(future.iter()).filter_map(|x| run_of(&t, x)).filter(|r| iv(r, "baked") != 0).cloned().collect();
    back.sort_by_key(|r| -iv(r, "ord"));
    for r in back {
        let rid = st(&r, "id");
        let why = fill(&s("why_revert"), &[("run", rid.clone()), ("hero", st(&r, "hero"))]);
        for c in changes(&t, &rid).into_iter().rev() {
            ops.push(json!({"op": "section", "file": c["file"], "heading": c["heading"], "text": c["before"], "why": why}));
        }
        set_baked(&mut t, &rid, 0);
        rev.push(rid);
    }
    for rid in settled.iter().filter(|x| run_of(&t, x).map_or(false, |r| iv(r, "baked") == 0)).cloned().collect::<Vec<_>>() {
        let why = fill(&s("why_apply"), &[("run", rid.clone()), ("hero", run_of(&t, &rid).map_or(String::new(), |r| st(r, "hero")))]);
        for c in changes(&t, &rid) {
            ops.push(json!({"op": "section", "file": c["file"], "heading": c["heading"], "text": c["after"], "why": why}));
        }
        set_baked(&mut t, &rid, 1);
        app.push(rid);
    }
    let mut rej: Vec<Value> = vec![];
    if !ops.is_empty() {
        let js_ops: Vec<J> = ops.iter().map(J::from).collect();
        match records::apply_to(root, &js_ops, &json!({}), false) {
            Ok(rep) => rej.extend(rep.rejected.into_iter().map(|(a, b)| json!([a, b]))),
            Err(e) => rej.push(json!(["lineage", e])),
        }
    }
    crate::core::clock::set_now(root, date);
    let heroes: HashMap<String, Value> = rows(&t, "dim_hero").iter().map(|h| (st(h, "id"), (*h).clone())).collect();
    let dm = crate::core::clock::day_minutes(&crate::core::clock::calendar(root));
    let gone = strs(&d()["gone_fates"]);
    let (mut out_g, mut extract) = (vec![], vec![]);
    let walkers: Vec<String> = mid.iter().cloned()
        .chain(settled.iter().filter(|x| run_of(&t, x).map_or(false, |r| !gone.contains(&st(r, "fate")))).cloned()).collect();
    for rid in walkers {
        let Some(r) = run_of(&t, &rid).cloned() else { continue };
        let gid = attach(root, &r, heroes.get(&rid).unwrap_or(&Value::Null));
        if gid.is_empty() {
            continue;
        }
        out_g.push(gid.clone());
        if mid.contains(&rid) {
            let bs: Vec<Value> = rows(&t, "fact_beat").into_iter().filter(|b| st(b, "run") == rid).cloned().collect();
            if bs.is_empty() {
                extract.push(gid);
            } else {
                let got = crate::social::ghost::load_beats(root, &gid, &json!({"beats": ai_beats(&bs, &gid, date, dm)}));
                for e in got["errors"].as_array().into_iter().flatten() {
                    rej.push(json!([format!("{gid}:{}", e[0].as_str().unwrap_or("")), e[1]]));
                }
            }
        } else if let Some(sv) = crate::core::store::save_of(root) {
            // a living legend (settled run): no beats, never the extraction pass (its story already happened)
            let mut asked: Vec<String> = sv.meta("ghost_asked").unwrap_or_default().split(',').filter(|x| !x.is_empty()).map(String::from).collect();
            if !asked.contains(&gid) {
                asked.push(gid);
            }
            let _ = sv.set_meta("ghost_asked", Some(asked.join(",").as_str()));
        }
    }
    let last = settled.iter().filter_map(|x| run_of(&t, x)).max_by_key(|r| (iv(r, "end"), iv(r, "ord"))).map(|r| st(r, "id")).unwrap_or_default();
    let ord = max_ord(&t) + 1;
    push(&mut t["fact_run"], json!({"id": open_id(), "ord": ord, "parent": last, "hero": "", "start": date, "end": date, "fate": "open",
                                    "era": "", "summary": "", "story": "", "compact": 0, "baked": 0, "via": ""}));
    save(root, &t);
    json!({"settled": settled, "mid": mid, "future": future, "ghosts": out_g, "extract": extract, "applied": app, "reverted": rev,
           "rejected": rej})
}

// ---------------------------------------------------------------- branches meeting (butterfly)

/// Another branch of this world: its differences become ripple seeds; its chapters join our tree as a side branch.
pub fn branch_import(root: &Path, path: &Path) -> Value {
    let doc = match crate::pack::worldpack::read(path) {
        Ok(x) => x,
        Err(e) => return json!({"error": e}),
    };
    let theirs = parse_doc(doc["files"][&s("doc")].as_str().unwrap_or(""));
    if rows(&theirs, "fact_run").is_empty() {
        return json!({"error": s("err_pack")});
    }
    let mut t = tables(root);
    let diff = branch_diff(&t, &theirs);
    let have: BTreeSet<String> = rows(&t, "fact_run").iter().map(|r| st(r, "id")).collect();
    let top = max_ord(&t);
    let mut new: Vec<Value> = rows(&theirs, "fact_run").into_iter().filter(|r| !have.contains(&st(r, "id")) && st(r, "id") != open_id()).cloned().collect();
    new.sort_by_key(|r| iv(r, "ord"));
    let via = clean(doc.get("name").and_then(|v| v.as_str()).unwrap_or(""));
    let via = if via.is_empty() { "branch".to_string() } else { via };
    let ids: BTreeSet<String> = new.iter().map(|r| st(r, "id")).collect();
    for (i, mut r) in new.into_iter().enumerate() {
        r["ord"] = json!(top + i as i64 + 1);
        r["via"] = json!(via);
        r["baked"] = json!(0);
        push(&mut t["fact_run"], r);
    }
    for name in BY_RUN.iter().chain(["dim_hero"].iter()) {
        let key = if *name == "dim_hero" { "id" } else { "run" };
        for x in rows(&theirs, name) {
            if ids.contains(&st(x, key)) {
                push(&mut t[*name], x.clone());
            }
        }
    }
    save(root, &t);
    let turn = records::turn_no(&records::state_map_text(&read(root, "STATE.md"))) as i64;
    let ev: Vec<Value> = diff["events"].as_array().cloned().unwrap_or_default();
    let rip = if ev.is_empty() { json!({"code_ops": [], "queued": [], "news": [], "rejected": []}) } else { crate::world::ripple::on_commit(root, &ev, turn) };
    let mut out = diff;
    out["ripple"] = rip;
    out
}

// ---------------------------------------------------------------- the ghost scheduler (idle wave)

/// Pure: which ghosts get an AI call this wave (see lineage.py plan()). -> {cast, jobs, queued, replay}.
pub fn plan(cands: &[Value], budget: i64) -> Value {
    let mut out = json!({"cast": [], "jobs": [], "queued": [], "replay": []});
    let mut jobs: Vec<Value> = vec![];
    for c in cands {
        let present = c["present"] == true;
        if present {
            push(&mut out["cast"], c["ghost"].clone());
        }
        if c["diverged"].as_array().map_or(true, |a| a.is_empty()) {
            if iv(c, "pending") != 0 {
                push(&mut out["replay"], c["ghost"].clone());
            }
            continue;
        }
        let m = iv(c, "public") * sc("public") + iv(c, "hidden") * sc("hidden") + if present { sc("present") } else { 0 };
        let cl = sc("close_min").max(100 - sc("close_step") * iv(c, "dist"));
        let rc = sc("recent_min").max(100 - sc("recent_day") * iv(c, "wait"));
        let w = iv(c, "waited");
        jobs.push(json!({"ghost": c["ghost"], "beats": c["diverged"], "priority": (m * cl * rc).div_euclid(10000) + w * sc("age_wave"),
                         "magnitude": m, "closeness": cl, "recency": rc, "waited": w, "order": c["order"], "prompt": "ghost/rewrite"}));
    }
    jobs.sort_by_key(|j| (-iv(j, "priority"), iv(j, "order"), st(j, "ghost")));
    let b = budget.max(0) as usize;
    let q = jobs.split_off(b.min(jobs.len()));
    out["jobs"] = Value::Array(jobs);
    out["queued"] = Value::Array(q);
    out
}

/// Pure: ghost-vs-ghost conflicts; the original chronology decides who acts first (see lineage.py conflicts()).
pub fn conflicts(bs: &[Value], order: &Value) -> Vec<Value> {
    let pend: Vec<&Value> = bs.iter().filter(|b| b["state"] == "pending").collect();
    let free = sc("order_free");
    let key = |b: &Value| (order[st(b, "ghost").as_str()].as_i64().unwrap_or(free), st(b, "ghost"), iv(b, "at"));
    let mut out: BTreeMap<(String, String), Value> = BTreeMap::new();
    for x in &pend {
        let touch = format!("{} {}", js(&x["effects"]), strs(&x["who"]).join(" ")).to_lowercase();
        for y in &pend {
            if x["ghost"] == y["ghost"] {
                continue;
            }
            let hit = y["needs"].as_array().into_iter().flatten()
                .any(|nd| crate::social::ghost::subjects(nd).iter().any(|s_| s_.chars().count() >= 3 && touch.contains(&s_.to_lowercase())));
            if !hit {
                continue;
            }
            let (first, later) = if key(x) <= key(y) { (x, y) } else { (y, x) };
            out.insert((st(later, "id"), st(first, "id")),
                       json!({"beat": later["id"], "ghost": later["ghost"], "first": first["id"], "first_ghost": first["ghost"]}));
        }
    }
    out.into_values().collect()
}

/// ghost id -> original chronology: its lineage run's ord, else after every run (by arrival).
fn order(root: &Path) -> Value {
    let t = tables(root);
    let by: HashMap<String, i64> = rows(&t, "fact_run").iter().map(|r| (ghost_id(&st(r, "id")), iv(r, "ord"))).collect();
    let mut out = Map::new();
    for (i, g) in crate::social::ghost::ghosts(root).iter().enumerate() {
        let gid = st(g, "id");
        let o = by.get(&gid).copied().unwrap_or(sc("order_free") + i as i64);
        out.insert(gid, json!(o));
    }
    Value::Object(out)
}

/// The live inputs of plan(): one per ghost hero.
pub fn candidates(root: &Path) -> Vec<Value> {
    let Some(sv) = crate::core::store::save_of(root) else { return vec![] };
    let (now, dm) = (crate::core::clock::now(root), crate::core::clock::day_minutes(&crate::core::clock::calendar(root)));
    let here = crate::social::ghost::here_chain(root).into_iter().next().unwrap_or_default();
    let ord = order(root);
    let present: BTreeSet<String> = crate::social::ghost::present(root).into_iter().map(|[g, _]| g).collect();
    let mut out = vec![];
    for g in crate::social::ghost::ghosts(root) {
        let gid = st(&g, "id");
        let bs = crate::social::ghost::beats(root, Some(&gid));
        let div: Vec<&Value> = bs.iter().filter(|b| b["state"] == "diverged").collect();
        let nxt = bs.iter().find(|b| b["state"] == "pending" || b["state"] == "diverged");
        let dist = match nxt {
            Some(b) if !here.is_empty() => crate::world::ripple::distance(&sv, &here, &st(b, "place")),
            _ => sc("unknown_steps"),
        };
        out.push(json!({"ghost": gid, "order": ord[gid.as_str()], "diverged": div.iter().map(|b| b["id"].clone()).collect::<Vec<_>>(),
            "public": div.iter().filter(|b| b["public"] == true).count(), "hidden": div.iter().filter(|b| b["public"] != true).count(),
            "pending": bs.iter().filter(|b| b["state"] == "pending").count(), "present": present.contains(&gid), "dist": dist,
            "wait": nxt.map_or(0, |b| (iv(b, "at") - now).max(0) / dm)}));
    }
    out
}

/// The idle wave's ghost plan: plan(candidates) + conflicts (see lineage.py schedule()).
pub fn schedule(root: &Path, budget: i64) -> Value {
    let sv = crate::core::store::save_of(root);
    let waits: Value = sv.as_ref().and_then(|s_| s_.meta(&s("waits_meta"))).and_then(|x| serde_json::from_str(&x).ok()).unwrap_or(json!({}));
    let mut cs = candidates(root);
    for c in cs.iter_mut() {
        c["waited"] = json!(waits[st(c, "ghost").as_str()].as_i64().unwrap_or(0));
    }
    let mut out = plan(&cs, budget);
    if let Some(sv) = &sv {
        // BTreeMap -> sorted keys; serde_json::to_string = compact separators (python sort_keys + (",", ":"))
        let m: BTreeMap<String, i64> = out["queued"].as_array().into_iter().flatten().map(|j| (st(j, "ghost"), iv(j, "waited") + 1)).collect();
        let _ = sv.set_meta(&s("waits_meta"), Some(js(&json!(m)).as_str()));
    }
    out["conflicts"] = if crate::core::store::save_of(root).is_some() { json!(conflicts(&crate::social::ghost::beats(root, None), &order(root))) } else { json!([]) };
    out
}

/// Pure: the import screen's start dates from timeline() (see lineage.py start_choices()). -> [{label, date}].
pub fn start_choices(tl: &[Value], alias: &str) -> Vec<Value> {
    let on: Vec<&Value> = tl.iter().filter(|r| r["line"] == true).collect();
    if on.is_empty() {
        return vec![];
    }
    let t = |r: &Value, k: &str| { let x = st(r, &format!("{k}_text")); if x.is_empty() { r[k].to_string() } else { x } };
    let mut out = vec![];
    for r in &on {
        out.push(json!({"label": fill(&s("pick_start"), &[("hero", st(r, "hero")), ("date", t(r, "start"))]), "date": r["start"]}));
        if iv(r, "end") - iv(r, "start") > 1 {
            out.push(json!({"label": fill(&s("pick_mid"), &[("hero", st(r, "hero"))]), "date": (iv(r, "start") + iv(r, "end")).div_euclid(2)}));
        }
    }
    let mine: BTreeSet<String> = tl.iter().filter(|r| !alias.is_empty() && st(r, "alias") == alias).map(|r| ghost_id(&st(r, "id"))).collect();
    for r in &on {
        for w in r["whatif"].as_array().into_iter().flatten().filter(|w| mine.contains(&st(w, "ghost"))) {
            out.push(json!({"label": fill(&s("pick_whatif"), &[("hero", st(w, "hero")), ("in_hero", st(r, "hero")), ("date", t(r, "end"))]),
                            "date": r["end"]}));
        }
    }
    // python max(): the first maximum wins on a tie
    let last = on.iter().fold(on[0], |a, r| if (iv(r, "end"), iv(r, "start")) > (iv(a, "end"), iv(a, "start")) { r } else { a });
    out.push(json!({"label": fill(&s("pick_after"), &[("date", t(last, "end"))]), "date": last["end"]}));
    out
}

/// Pure: every fact_whatif row (+ in_run / in_hero / end) in /lineage view order — the numbers of `/lineage letter <n>`.
pub fn whatifs(t: &Value) -> Vec<Value> {
    let mut ws: Vec<Value> = rows(t, "fact_whatif").into_iter().filter_map(|w| {
        let r = run_of(t, &st(w, "run"))?;
        let mut x = w.clone();
        x["in_run"] = w["run"].clone();
        x["in_hero"] = r["hero"].clone();
        x["end"] = r["end"].clone();
        x["_k"] = json!([iv(r, "start"), iv(r, "ord")]);
        Some(x)
    }).collect();
    ws.sort_by_key(|w| (w["_k"][0].as_i64().unwrap_or(0), w["_k"][1].as_i64().unwrap_or(0), st(w, "ghost")));
    for w in ws.iter_mut() {
        w.as_object_mut().map(|o| o.remove("_k"));
    }
    ws
}

/// Pure: a fact_whatif row -> the vars of prompts/lineage/whatif.md (the friend's hand-back letter).
pub fn whatif_vars(w: &Value) -> Vec<(&'static str, String)> {
    let ch: Vec<Value> = serde_json::from_str(w["changes"].as_str().filter(|x| !x.is_empty()).unwrap_or("[]")).unwrap_or_default();
    let lines: Vec<String> = ch.iter().map(|c| format!("- {} -> {}{}", st(c, "was"), st(c, "now"),
        if st(c, "cause").is_empty() { String::new() } else { format!(" ({})", st(c, "cause")) })).collect();
    let dash = |x: String| if x.is_empty() { "-".to_string() } else { x };
    vec![("hero", st(w, "hero")), ("was", dash(st(w, "was"))), ("now", dash(st(w, "now"))), ("fate", dash(st(w, "fate"))),
         ("changes", dash(lines.join("\n")))]
}

/// Panics until make_promptpack.py has sealed prompts/lineage/whatif.md (integration).
pub fn whatif_prompt(w: &Value) -> String { fill(crate::ai::prompts::get("lineage/whatif"), &whatif_vars(w)) }

// ---------------------------------------------------------------- /lineage

/// The /lineage panel: view + the numbered letters (python app /lineage PanelScreen text).
pub fn panel_text(root: &Path) -> String {
    let ws = whatifs(&tables(root));
    let mut out = view(root);
    if !ws.is_empty() {
        out += "\n\nLetters (what became of a hero here):\n";
        out += &ws.iter().enumerate().map(|(i, w)| format!("  /lineage letter {}  —  {} in {}'s run", i + 1, st(w, "hero"), st(w, "in_hero")))
            .collect::<Vec<_>>().join("\n");
    }
    out
}

/// A pack argument: a path, else games/packs/<name>[.lbworld] (python RPGEngine._pack_arg; /ghost import + /lineage import).
pub fn pack_arg(games: &Path, name: &str) -> std::path::PathBuf {
    let name = name.trim().trim_matches('"');
    let (packs, p) = (games.join("packs"), std::path::PathBuf::from(name));
    if crate::core::store::is_file(&p) {
        return p;
    }
    [packs.join(name), packs.join(format!("{name}.lbworld"))].into_iter().find(|x| crate::core::store::is_file(x)).unwrap_or(p)
}

/// /lineage import <pack> | /lineage letter <n> (python RPGEngine.lineage_cmd). `ask(prompt, keep)` = the engine's
/// ask_store (one JSON ask, one retry with keep's errors). Ok = the card; Err = the error / `usage`.
pub fn lineage_cmd(root: &Path, games: &Path, arg: &str, usage: &str, ask: impl FnOnce(&str, &dyn Fn(&str) -> Vec<String>)) -> Result<String, String> {
    let w: Vec<&str> = arg.trim().splitn(2, char::is_whitespace).collect();
    let verb = w.first().map(|x| x.to_lowercase()).unwrap_or_default();
    let rest = w.get(1).map(|x| x.trim()).unwrap_or("");
    if verb == "import" && !rest.is_empty() {
        let r = branch_import(root, &pack_arg(games, rest));
        if let Some(e) = r["error"].as_str() {
            return Err(e.to_string());
        }
        let mut rej = r["ripple"]["rejected"].as_array().map_or(0, |a| a.len());
        let news: Vec<J> = crate::world::ripple::due_news(root, None).iter().map(J::from).collect();
        if !news.is_empty() {
            rej += records::apply_to(root, &news, &json!({}), false).map_or(news.len(), |rep| rep.rejected.len());
        }
        let anc = st(&r, "ancestor");
        return Ok(format!("Another branch of this world meets yours (common past: {}). {} differences travel as news; owners will \
                           react. /lineage shows the branch.{}", if anc.is_empty() { "none" } else { &anc },
                          r["events"].as_array().map_or(0, |a| a.len()),
                          if rej > 0 { format!(" ({rej} news items refused by the save's rules.)") } else { String::new() }));
    }
    if verb == "letter" && !rest.is_empty() && rest.chars().all(|c| c.is_ascii_digit()) {
        let ws = whatifs(&tables(root));
        let n: usize = rest.parse().unwrap_or(0);
        if n < 1 || n > ws.len() {
            return Err(format!("no what-if {n} (there are {})", ws.len()));
        }
        let got = std::cell::RefCell::new(None::<String>);
        let keep = |text: &str| -> Vec<String> {
            let ai = crate::social::crew::objects(text).into_iter().map(|j| j.to_value())
                .find(|v| v["letter"].as_str().map_or(false, |x| !x.is_empty()));
            match ai {
                Some(v) => { *got.borrow_mut() = Some(clean_n(v["letter"].as_str().unwrap_or(""), 1200)); vec![] }
                None => vec!["no JSON object with \"letter\"".to_string()],
            }
        };
        ask(&whatif_prompt(&ws[n - 1]), &keep);
        return got.into_inner().ok_or_else(|| "no reply".to_string());
    }
    Err(usage.to_string())
}

pub fn view(root: &Path) -> String {
    let tl = timeline(root);
    if tl.is_empty() {
        return s("view_none");
    }
    let mut lines = vec![s("view_head")];
    for r in tl {
        let or_num = |k: &str, n_: &str| if st(&r, k).is_empty() { r[n_].to_string() } else { st(&r, k) };
        lines.push(fill(&s("view_run"), &[("mark", s(if r["line"] == true { "line_mark" } else { "branch_mark" })), ("hero", st(&r, "hero")),
            ("alias", if st(&r, "alias").is_empty() { "-".into() } else { st(&r, "alias") }), ("start", or_num("start_text", "start")),
            ("end", or_num("end_text", "end")), ("fate", st(&r, "fate")), ("compact", if r["compact"] == true { s("view_compact") } else { String::new() })]));
        if !st(&r, "summary").is_empty() {
            lines.push(format!("    {}", st(&r, "summary")));
        }
        for w in r["whatif"].as_array().into_iter().flatten() {
            lines.push(fill(&s("view_whatif"), &[("ghost", st(w, "ghost")), ("hero", st(w, "hero")), ("fate", st(w, "fate")),
                                                 ("was", st(w, "was")), ("now", st(w, "now"))]));
        }
    }
    lines.join("\n")
}

#[cfg(test)]
mod tests {
    use super::*;
    const V: &str = include_str!("../../../python/rpgtui/data/lineage_vectors.json");

    #[test]
    fn lineage_vectors() {
        let v: Value = serde_json::from_str(V).unwrap();
        let l = &v["scenario"]["ledger"];
        let cases = |k: &str| v[k].as_array().unwrap().clone();
        for c in cases("cell") {
            let x = cell(&c[0]);
            assert_eq!(json!([x, uncell(&x, c[0].is_i64())]), c[1], "{c}");
        }
        for c in cases("section_diff") {
            assert_eq!(json!(section_diff(c[0].as_str().unwrap(), c[1].as_str().unwrap())), c[2], "{c}");
        }
        for c in cases("split") {
            assert_eq!(split(l, c[0].as_i64().unwrap()), c[1], "{c}");
        }
        for c in cases("head") {
            assert_eq!(json!([head(&c[0]), line(&c[0], None).iter().map(|r| st(r, "id")).collect::<Vec<_>>()]), c[1], "{c}");
        }
        for c in cases("compact") {
            let mut t = c[0].clone();
            let got = compact_rows(&mut t, c[1].as_i64().unwrap());
            assert_eq!(json!([got, t]), c[2], "{c}");
        }
        for c in cases("branch_diff") {
            assert_eq!(branch_diff(&c[0], &c[1]), c[2], "{c}");
        }
        for c in cases("ai_beats") {
            let rs = c[0].as_array().unwrap();
            assert_eq!(json!(ai_beats(rs, c[1].as_str().unwrap(), c[2].as_i64().unwrap(), c[3].as_i64().unwrap())), c[4], "{c}");
        }
        for c in cases("plan") {
            assert_eq!(plan(c[0].as_array().unwrap(), c[1].as_i64().unwrap()), c[2], "{c}");
        }
        for c in cases("start_choices") {
            assert_eq!(json!(start_choices(c[0].as_array().unwrap(), c[1].as_str().unwrap_or(""))), c[2], "{c}");
        }
        let p = cases("plan");
        let aged = plan(p.last().unwrap()[0].as_array().unwrap(), p.last().unwrap()[1].as_i64().unwrap());
        assert_eq!(aged["jobs"].as_array().unwrap().iter().map(|j| st(j, "ghost")).collect::<Vec<_>>(), ["npc:legend-d", "npc:legend-b"]);
        for c in cases("conflicts") {
            assert_eq!(json!(conflicts(c[0].as_array().unwrap(), &c[1])), c[2], "{c}");
        }
        for c in cases("doc") {
            let r = render_doc(&c[0]);
            assert_eq!(json!([r, parse_doc(&r) == c[0]]), c[1], "{c}");
        }
    }

    #[test]
    fn lineage_scenario() {
        let v: Value = serde_json::from_str(V).unwrap();
        let (sc_, w) = (&v["scenario"], &v["want"]);
        let base = std::env::temp_dir().join(format!("lb_lineage_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&base);
        let dir = base.join("vale");
        let sv = crate::core::store::Save::open(&dir).unwrap();
        assert!(crate::world::world::store_world(&sv, &v["world"], None).unwrap().is_empty());
        sv.set_meta("world_era", Some("medieval")).unwrap();
        for (name, text) in sc_["files"].as_object().unwrap() {
            crate::core::store::write(&dir.join(name), text.as_str().unwrap()).unwrap();
        }
        sv.put(&s("doc"), render_doc(&sc_["ledger"]).as_bytes(), None).unwrap();
        let (date, step) = (sc_["date"].as_i64().unwrap(), sc_["step"].as_i64().unwrap());
        let chk = |k: &str, got: Value| assert_eq!(got, w[k], "{k}");
        chk("timeline", json!(timeline(&dir)));
        chk("split", split(&tables(&dir), date));
        chk("start", start_at(&dir, date));
        chk("start_again", start_at(&dir, date));
        let npcs = read(&dir, "NPCS.md");
        chk("npcs", json!(npcs));
        crate::core::store::write(&dir.join(".genesis").join("NPCS.md"), &npcs).unwrap();
        chk("ghosts", json!(crate::social::ghost::ghosts(&dir)));
        chk("beats", json!(crate::social::ghost::beats(&dir, None)));
        crate::core::clock::set_now(&dir, date + step);
        chk("tick", crate::social::ghost::tick(&dir));
        chk("schedule", schedule(&dir, 1));
        let hc: Vec<J> = sc_["hero_changes"].as_array().unwrap().iter().map(J::from).collect();
        records::apply(&dir, &hc, &json!({"player_input": "I settle it."})).unwrap();
        chk("tick2", crate::social::ghost::tick(&dir));
        chk("schedule2", schedule(&dir, 1));
        let pack = base.join("branch.lbworld");
        std::fs::write(&pack, hex::decode(v["pack_hex"].as_str().unwrap()).unwrap()).unwrap();
        chk("branch", branch_import(&dir, &pack));
        let leg = crate::pack::legacy::d();
        let fields = strs(&leg["fields"]);
        let vals = [("id", "run-3".to_string()), ("state", "alive".to_string()), ("born", date.to_string())];
        let body: String = fields.iter().map(|k| format!("| {k} | {} |\n", vals.iter().find(|(x, _)| x == k).map_or(String::new(), |(_, v)| v.clone()))).collect();
        crate::core::store::write(&dir.join(leg["doc"].as_str().unwrap_or("LEGACY.md")), leg["doc_head"].as_str().unwrap_or("").to_string() + &body).unwrap();
        chk("chapter", append_chapter(&dir, "Wren's player", "", None, "Wren kept the bridge."));
        chk("record_beats", json!(record_beats(&dir, &ghost_id("run-2"))));
        chk("record_again", json!(record_beats(&dir, &ghost_id("run-2"))));
        chk("view", json!(view(&dir)));
        chk("doc", json!(String::from_utf8(sv.get(&s("doc")).unwrap()).unwrap()));
        let t = tables(&dir);
        let drops: String = TABLES.iter().map(|x| format!("DROP TABLE {};", x.0)).collect();
        sv.con().execute_batch(&drops).unwrap();
        chk("reimport", json!(tables(&dir) == t));
        sv.close();
        drop(sv);
        crate::core::store::rm_tree(&base);
    }
}
