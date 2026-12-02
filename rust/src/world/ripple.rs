//! World ripple — the butterfly effect for the whole world (docs/features/world-ripple.md). One dependency web: every
//! dynamic thing (open quests, ghost beats, timed events, NPC agendas, festivals, merchant stock, companions, hired
//! staff, holdings, arena foes, + anything `register`ed) declares what it DEPENDS ON with ghost.rs's need vocabulary
//! (+ `skill`, `price`, `relation`, kept here). A committed change hits every dependent whose need subject it names;
//! the hit's MAGNITUDE (op / words x the subject's importance) decays per hop and per place-tree step. A broken need
//! with a code answer applies at once and ripples on; judgement goes to the idle wave as one AI job per owner (scoped
//! to what it knows), released when the NEWS reaches it on the clock. Ghost beats are only logged: ghost::tick owns them.
//! Truth = ripple_dep / ripple_log / ripple_news in game.db; RIPPLE.md their .md copy. Tuning + text:
//! python/rpgtui/data/ripple.json. Twin: python rpgtui/world/ripple.py (vectors data/ripple_vectors.json).
#![allow(dead_code)] // integration wires the callers (engine commit hook / idle wave / journal tab)
use crate::core::records::{self, J};
use rusqlite::types::{Value as S, ValueRef};
use rusqlite::Connection;
use serde_json::{json, Map, Value};
use std::collections::{BTreeSet, HashMap};
use std::path::Path;
use std::sync::OnceLock;

pub(crate) fn d() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/ripple.json")).expect("ripple.json"))
}

fn max_rank() -> i64 {
    static M: OnceLock<i64> = OnceLock::new();
    *M.get_or_init(|| {
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/practice.json")).expect("practice.json");
        v["ranks"].as_array().map_or(0, |a| a.len() as i64 - 1)
    })
}

fn s(k: &str) -> String { d()[k].as_str().unwrap_or("").to_string() }
fn n(k: &str) -> i64 { d()[k].as_i64().unwrap_or(0) }
fn strs(v: &Value) -> Vec<String> { v.as_array().into_iter().flatten().filter_map(|x| x.as_str().map(String::from)).collect() }
fn hero() -> String { s("hero") }
fn st(v: &Value, k: &str) -> String { v[k].as_str().unwrap_or("").to_string() }
fn has(v: &Value, k: &str) -> bool { v.get(k).is_some() }

const DCOLS: [&str; 7] = ["owner_kind", "owner_id", "subject", "need", "place", "label", "src"];
const LCOLS: [&str; 15] = ["id", "turn", "at", "hop", "parent", "subject", "owner_kind", "owner_id", "magnitude", "kind", "state",
                           "why", "cause", "place", "public"];
const NCOLS: [&str; 6] = ["id", "log", "who", "at", "state", "content"];
const SQL: [&str; 3] = [
    "CREATE TABLE IF NOT EXISTS ripple_dep (owner_kind TEXT, owner_id TEXT, subject TEXT, need TEXT, place TEXT, label TEXT, \
src TEXT, PRIMARY KEY (owner_kind, owner_id, subject, need))",
    "CREATE TABLE IF NOT EXISTS ripple_log (id INTEGER PRIMARY KEY, turn INTEGER, at INTEGER, hop INTEGER, parent INTEGER, \
subject TEXT, owner_kind TEXT, owner_id TEXT, magnitude INTEGER, kind TEXT, state TEXT, why TEXT, cause TEXT, place TEXT, public INTEGER)",
    "CREATE TABLE IF NOT EXISTS ripple_news (id INTEGER PRIMARY KEY, log INTEGER, who TEXT, at INTEGER, state TEXT, content TEXT)",
];
/// (table, doc heading key, columns, integer column indexes, ORDER BY)
const MIRROR: [(&str, &str, &[&str], &[usize], &str); 3] = [
    ("ripple_dep", "doc_deps", &DCOLS, &[], "owner_kind, owner_id, subject, need"),
    ("ripple_log", "doc_log", &LCOLS, &[0, 1, 2, 3, 4, 8, 14], "id"),
    ("ripple_news", "doc_news", &NCOLS, &[0, 1, 3], "id"),
];

// ---------------------------------------------------------------- small helpers (python ghost._txt / _fill / _js ...)

fn clean_n(raw: &str, max: usize) -> String {
    let one = raw.split_whitespace().collect::<Vec<_>>().join(" ").replace('|', "/");
    one.chars().take(max).collect::<String>().trim().to_string()
}
fn clean(raw: &str) -> String { clean_n(raw, n("text_max") as usize) }
/// python `_txt(v)`: strings only (anything else = "").
fn txt(v: &Value) -> String { v.as_str().map(clean).unwrap_or_default() }
fn pystr(v: &Value) -> String { records::py_str(&J::from(v)) }
fn js(v: &Value) -> String { serde_json::to_string(v).unwrap_or_default() }
fn int(v: &Value) -> Option<i64> { if v.is_boolean() { None } else { v.as_i64() } }
fn fill(t: &str, v: &[(&str, String)]) -> String {
    v.iter().fold(t.to_string(), |acc, (k, x)| acc.replace(&format!("{{{k}}}"), x))
}
fn digits(x: &str) -> bool { !x.is_empty() && x.chars().all(|c| c.is_ascii_digit()) }

fn falsy(v: &Value) -> bool {
    match v {
        Value::Null => true,
        Value::Bool(b) => !b,
        Value::String(x) => x.is_empty(),
        Value::Number(x) => x.as_f64() == Some(0.0),
        Value::Array(a) => a.is_empty(),
        Value::Object(o) => o.is_empty(),
    }
}

/// python `a or b or ...`: the first truthy value (else the last).
fn first<'a>(c: &'a Value, keys: &[&str]) -> &'a Value {
    keys.iter().map(|k| &c[*k]).find(|v| !falsy(v)).unwrap_or(&c[*keys.last().unwrap()])
}

fn read(root: &Path, rel: &str) -> String {
    let p = root.join(rel);
    if crate::core::store::is_file(&p) {
        crate::core::store::read(&p).map(|b| String::from_utf8_lossy(&b).into_owned()).unwrap_or_default()
    } else {
        String::new()
    }
}

fn npc_char(b: u8) -> bool { b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'_' || b == b'-' }

/// python NPC.fullmatch: npc:[a-z0-9][a-z0-9_-]*
fn is_npc(x: &str) -> bool {
    x.strip_prefix("npc:").map_or(false, |r| {
        let b = r.as_bytes();
        !b.is_empty() && (b[0].is_ascii_lowercase() || b[0].is_ascii_digit()) && b.iter().all(|&c| npc_char(c))
    })
}

/// python NPC.findall (leftmost, non-overlapping).
fn npc_all(text: &str) -> Vec<String> {
    let b = text.as_bytes();
    let (mut out, mut i) = (vec![], 0);
    while i < b.len() {
        if b[i..].starts_with(b"npc:") && i + 4 < b.len() && (b[i + 4].is_ascii_lowercase() || b[i + 4].is_ascii_digit()) {
            let mut j = i + 5;
            while j < b.len() && npc_char(b[j]) {
                j += 1;
            }
            out.push(String::from_utf8_lossy(&b[i..j]).into_owned());
            i = j;
        } else {
            i += 1;
        }
    }
    out
}

/// AI JSON made safe for a table cell: every string one clean line (no '|'), other scalars kept.
fn tree(v: &Value) -> Value {
    match v {
        Value::Object(o) => Value::Object(o.iter().map(|(k, x)| (k.clone(), tree(x))).collect()),
        Value::Array(a) => Value::Array(a.iter().map(tree).collect()),
        Value::String(x) => Value::String(clean(x)),
        x => x.clone(),
    }
}

/// The first `| key | value |` row or `key: value` line of a card whose key is one of keys (= ghost card_get).
fn card_get(card: &str, keys: &[&str]) -> String {
    for line in card.split('\n') {
        let t = line.trim();
        if t.starts_with('|') {
            let c = records::cells(t);
            if c.len() >= 2 && keys.contains(&c[0].to_lowercase().as_str()) {
                return c[1].clone();
            }
        } else if let Some((k, v)) = t.split_once(':') {
            if keys.contains(&k.trim().to_lowercase().as_str()) {
                return v.trim().to_string();
            }
        }
    }
    String::new()
}

/// python records._num: a plain number cell -> f64.
fn num(v: &str) -> Option<f64> {
    let x = v.trim().replace(',', "");
    let body = x.strip_prefix('-').unwrap_or(&x);
    let (a, b) = body.split_once('.').map_or((body, None), |(a, b)| (a, Some(b)));
    if digits(a) && b.map_or(true, digits) { x.parse().ok() } else { None }
}

// ---------------------------------------------------------------- the tables + RIPPLE.md

/// The ripple tables; a save without them (new, or just imported from .md) fills them from RIPPLE.md.
pub fn ensure_schema(c: &Connection) {
    if c.query_row("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ripple_log'", [], |_| Ok(())).is_ok() {
        return;
    }
    for q in SQL {
        let _ = c.execute_batch(q);
    }
    let body: Option<Vec<u8>> = c.query_row("SELECT body FROM doc WHERE path=?1", [s("doc")], |r| r.get(0)).ok();
    let body = body.map(|b| String::from_utf8_lossy(&b).into_owned()).unwrap_or_default();
    let mut table: Option<&(&str, &str, &[&str], &[usize], &str)> = None;
    for line in body.split('\n') {
        if let Some(m) = MIRROR.iter().find(|m| line.trim() == s(m.1).trim().split('\n').next().unwrap_or("")) {
            table = Some(m);
        }
        let cs: Vec<String> = line.trim().trim_matches('|').split('|').map(|x| x.trim().to_string()).collect();
        let Some(t) = table else { continue };
        if !(line.starts_with('|') && cs.len() == t.2.len()) || cs[0] == t.2[0] || cs.concat().chars().all(|ch| "-: ".contains(ch)) {
            continue;
        }
        if t.3.iter().all(|&i| digits(cs[i].trim_start_matches('-'))) {
            let row: Vec<S> = cs.iter().enumerate()
                .map(|(i, x)| if t.3.contains(&i) { S::Integer(x.parse().unwrap_or(0)) } else { S::Text(x.clone()) }).collect();
            let _ = c.execute(&format!("INSERT OR REPLACE INTO {}({}) VALUES ({})", t.0, t.2.join(", "), vec!["?"; cs.len()].join(", ")),
                              rusqlite::params_from_iter(row));
        }
    }
}

/// Rewrite RIPPLE.md from the tables (inside the caller's transaction).
fn save_doc_on(c: &Connection) -> crate::core::store::Res<()> {
    let mut out = s("doc_head");
    for (t, head, cols, _, order) in MIRROR {
        out += &s(head);
        let mut q = c.prepare(&format!("SELECT {} FROM {t} ORDER BY {order}", cols.join(", "))).map_err(|e| e.to_string())?;
        let rows: Vec<String> = q.query_map([], |r| {
            (0..cols.len()).map(|i| Ok(match r.get_ref(i)? {
                ValueRef::Null => String::new(),
                ValueRef::Integer(x) => x.to_string(),
                ValueRef::Real(x) => x.to_string(),
                ValueRef::Text(t) | ValueRef::Blob(t) => String::from_utf8_lossy(t).split_whitespace().collect::<Vec<_>>().join(" ").replace('|', "/"),
            })).collect::<rusqlite::Result<Vec<String>>>().map(|cs| format!("| {} |\n", cs.join(" | ")))
        }).and_then(|x| x.collect()).map_err(|e| e.to_string())?;
        out += &rows.concat();
    }
    crate::core::store::put_on(c, &s("doc"), out.as_bytes(), None)
}

fn jv(r: ValueRef) -> Value {
    match r {
        ValueRef::Null => Value::Null,
        ValueRef::Integer(x) => json!(x),
        ValueRef::Real(x) => json!(x),
        ValueRef::Text(t) | ValueRef::Blob(t) => json!(String::from_utf8_lossy(t)),
    }
}

/// Rows as JSON values (the ripple tables ensured).
fn q(root: &Path, sql: &str, args: Vec<S>) -> Vec<Vec<Value>> {
    let Some(sv) = crate::core::store::save_of(root) else { return vec![] };
    sv.tx(|c| {
        ensure_schema(c);
        let mut st = c.prepare(sql).map_err(|e| e.to_string())?;
        let k = st.column_count();
        let v = st.query_map(rusqlite::params_from_iter(args), |r| (0..k).map(|i| Ok(jv(r.get_ref(i)?))).collect::<rusqlite::Result<Vec<Value>>>())
            .and_then(|x| x.collect::<Result<Vec<_>, _>>()).map_err(|e| e.to_string());
        v
    }).unwrap_or_default()
}

/// Run [(sql, args)] in one transaction, rewrite RIPPLE.md; -> the last insert rowid after each.
fn x(root: &Path, stmts: Vec<(String, Vec<S>)>) -> Vec<i64> {
    let Some(sv) = crate::core::store::save_of(root) else { return vec![] };
    sv.tx(|c| {
        ensure_schema(c);
        let mut ids = vec![];
        for (sql, a) in stmts {
            c.execute(&sql, rusqlite::params_from_iter(a)).map_err(|e| e.to_string())?;
            ids.push(c.last_insert_rowid());
        }
        save_doc_on(c)?;
        Ok(ids)
    }).unwrap_or_default()
}

fn t(x: &str) -> S { S::Text(x.to_string()) }
fn i(x: i64) -> S { S::Integer(x) }

// ---------------------------------------------------------------- needs: ghost's vocabulary + skill / price / relation

fn who_of(rf: &Value, v: &Value) -> String {
    let x = txt(v).to_lowercase();
    if x == hero() || strs(&rf["npcs"]).contains(&x) { x } else { String::new() }
}

fn range(nd: &Value, lo: i64, hi: i64) -> Option<(i64, i64)> {
    let a = if has(nd, "min") { int(&nd["min"]) } else { Some(lo) };
    let b = if has(nd, "max") { int(&nd["max"]) } else { Some(hi) };
    match (a, b) {
        (Some(a), Some(b)) if a <= b => Some((a, b)),
        _ => None,
    }
}

/// One need (AI or stored form) -> its stored form (see ripple.py need()).
pub fn need(rf: &Value, nd: &Value, known: &[String]) -> Result<Value, String> {
    if !nd.is_object() {
        return Err("an object".into());
    }
    let k = st(nd, "kind");
    if has(nd, "skill") || k == "skill" {
        let tag = crate::power::ladder::canon(first(nd, &["skill", "tag"]).as_str().unwrap_or(""));
        let rank = if has(nd, "rank") { int(&nd["rank"]) } else { Some(1) };
        let who = if has(nd, "who") { who_of(rf, &nd["who"]) } else { hero() };
        if tag.is_empty() {
            return Err("skill: a tag from the skill ladder".into());
        }
        let Some(rank) = rank.filter(|r| (0..=max_rank()).contains(r)) else { return Err(format!("rank: 0-{}", max_rank())) };
        return if who.is_empty() { Err("who: an npc or the hero".into()) } else { Ok(json!({"kind": "skill", "tag": tag, "rank": rank, "who": who})) };
    }
    if has(nd, "price") || k == "price" {
        let pv = first(nd, &["price", "ware"]);
        let ware = if pv.is_string() { txt(pv) } else { String::new() };
        let mid = txt(&nd["merchant"]).to_lowercase();
        let r = range(nd, 0, n("price_max"));
        if ware.is_empty() || !is_npc(&mid) {
            return Err("price: a ware and its merchant (npc id)".into());
        }
        return r.map(|(a, b)| json!({"kind": "price", "ware": ware, "merchant": mid, "min": a, "max": b}))
            .ok_or_else(|| "price: min <= max, whole numbers".to_string());
    }
    if has(nd, "relation") || k == "relation" {
        let ab = if has(nd, "relation") { nd["relation"].clone() } else { json!([nd["a"], nd["b"]]) };
        let ab: Vec<String> = match ab.as_array() {
            Some(a) if a.len() == 2 => a.iter().map(|x| who_of(rf, x)).collect(),
            _ => vec![String::new(), String::new()],
        };
        let r = range(nd, 0, 100);
        if ab.iter().any(|x| x.is_empty()) || ab[0] == ab[1] {
            return Err("relation: two different npcs (or the hero)".into());
        }
        return r.map(|(a, b)| json!({"kind": "relation", "a": ab[0], "b": ab[1], "min": a, "max": b}))
            .ok_or_else(|| "relation: min <= max, whole numbers 0-100".to_string());
    }
    if has(nd, "beat") {
        // a full beat id (ghost::need would prefix the ghost's slug)
        let b = txt(&nd["beat"]);
        return if known.contains(&b) { Ok(json!({"kind": "beat", "beat": b})) } else { Err(format!("beat '{b}' is not an earlier beat")) };
    }
    // must-fix at integration: ghost.rs `fn need` -> `pub(crate) fn need` (python imports ghost._need)
    crate::social::ghost::need(rf, nd, known).map_err(|e| if e.starts_with("one of") { s("err_need") } else { e })
}

/// What a need is about (lowercase): ghost::subjects + beat / skill / price / relation.
pub fn subjects(nd: &Value) -> Vec<String> {
    let out = match st(nd, "kind").as_str() {
        "beat" => vec![st(nd, "beat")],
        "skill" => vec![st(nd, "tag")],
        "price" => vec![st(nd, "ware"), st(nd, "merchant")],
        "relation" => vec![st(nd, "a"), st(nd, "b")],
        _ => crate::social::ghost::subjects(nd),
    };
    out.into_iter().filter(|x| !x.is_empty()).map(|x| x.to_lowercase()).collect()
}

/// RELATIONSHIPS.md trust a -> b (the last row), as 0-100.
fn trust(root: &Path, a: &str, b: &str) -> Option<i64> {
    let text = read(root, "RELATIONSHIPS.md");
    let lines: Vec<&str> = text.split('\n').collect();
    let mut out = None;
    for tb in records::tables(&text) {
        let (Some(si), Some(ti), Some(ri)) = (tb.col("source"), tb.col("target"), tb.col("trust")) else { continue };
        for &r in &tb.rows {
            let mut c = records::cells(lines[r]);
            c.resize(c.len() + tb.head.len(), String::new());
            if let Some(v) = num(&c[ri]) {
                if c[si].to_lowercase() == a && c[ti].to_lowercase() == b {
                    out = Some(if v <= 1.0 { (v * 100.0 + 0.5) as i64 } else { v as i64 });
                }
            }
        }
    }
    out
}

/// ghost::live + what this module's needs read: skill ranks, ware prices, trust.
pub fn live(root: &Path, needs: &[Value]) -> Value {
    let mut lv = crate::social::ghost::live(root);
    let (mut sk, mut pr, mut tr) = (Map::new(), Map::new(), Map::new());
    for nd in needs {
        match st(nd, "kind").as_str() {
            "skill" => {
                let who = st(nd, "who");
                let actor = if who == hero() { String::new() } else { who.clone() };
                sk.insert(format!("{who}|{}", st(nd, "tag")), crate::power::ladder::level(root, &st(nd, "tag"), &actor)["rank"].clone());
            }
            "price" => {
                let ware = st(nd, "ware").to_lowercase();
                let p = crate::social::trade::stock(root, &st(nd, "merchant"), None).into_iter()
                    .find(|w| st(w, "name").to_lowercase() == ware).map_or(Value::Null, |w| w["price"].clone());
                pr.insert(format!("{}|{ware}", st(nd, "merchant")), p);
            }
            "relation" => {
                tr.insert(format!("{}|{}", st(nd, "a"), st(nd, "b")), json!(trust(root, &st(nd, "a"), &st(nd, "b"))));
            }
            _ => {}
        }
    }
    lv["skill"] = Value::Object(sk);
    lv["price"] = Value::Object(pr);
    lv["trust"] = Value::Object(tr);
    lv
}

/// Pure: "" = the need holds now, else why not (ghost::broken with due = now; "wait" counts as holding).
pub fn broken(nd: &Value, lv: &Value) -> String {
    let w = |k: &str| d()["why"][k].as_str().unwrap_or("").to_string();
    let g = |k: &str| match &nd[k] { Value::String(x) => x.clone(), v => v.to_string() };
    match st(nd, "kind").as_str() {
        "skill" => {
            let have = lv["skill"][format!("{}|{}", st(nd, "who"), st(nd, "tag"))].as_i64().unwrap_or(0);
            if have < nd["rank"].as_i64().unwrap_or(0) {
                fill(&w("skill"), &[("who", g("who")), ("tag", g("tag")), ("rank", g("rank")), ("have", have.to_string())])
            } else {
                String::new()
            }
        }
        "price" => {
            let p = &lv["price"][format!("{}|{}", st(nd, "merchant"), st(nd, "ware").to_lowercase())];
            let Some(p) = p.as_i64() else { return fill(&w("price_gone"), &[("merchant", g("merchant")), ("ware", g("ware"))]) };
            if nd["min"].as_i64().unwrap_or(0) <= p && p <= nd["max"].as_i64().unwrap_or(0) {
                String::new()
            } else {
                fill(&w("price"), &[("ware", g("ware")), ("merchant", g("merchant")), ("min", g("min")), ("max", g("max")), ("have", p.to_string())])
            }
        }
        "relation" => match lv["trust"][format!("{}|{}", st(nd, "a"), st(nd, "b"))].as_i64() {
            Some(v) if v < nd["min"].as_i64().unwrap_or(0) || v > nd["max"].as_i64().unwrap_or(0) =>
                fill(&w("relation"), &[("a", g("a")), ("b", g("b")), ("min", g("min")), ("max", g("max")), ("have", v.to_string())]),
            _ => String::new(),
        },
        _ => {
            let r = crate::social::ghost::broken(nd, lv, true);
            if r == "wait" { String::new() } else { r }
        }
    }
}

// ---------------------------------------------------------------- the dependency index

fn ins_dep(row: [String; 7]) -> (String, Vec<S>) {
    (format!("INSERT OR REPLACE INTO ripple_dep({}) VALUES (?,?,?,?,?,?,?)", DCOLS.join(", ")), row.iter().map(|x| t(x)).collect())
}

/// Something dynamic declares what it depends on (see ripple.py register()). -> {stored, errors [[#i, why]]}.
pub fn register(root: &Path, owner_kind: &str, owner_id: &str, needs: &Value, place: &str, label: &str) -> Value {
    let Some(sv) = crate::core::store::save_of(root) else { return json!({"stored": 0, "errors": [["-", s("err_db")]]}) };
    let rf = crate::social::ghost::refs(root, "");
    let known: Vec<String> = crate::social::ghost::beats(root, None).iter().map(|b| st(b, "id")).collect();
    let pid = if place.is_empty() { String::new() } else { crate::world::world::find(&sv, place) };
    let (mut rows, mut errs) = (vec![], vec![]);
    for (k, nd) in needs.as_array().into_iter().flatten().take(n("needs_max") as usize).enumerate() {
        let got = need(&rf, nd, &known);
        let subs = got.as_ref().map(subjects).unwrap_or_default();
        let e = match &got {
            Err(e) => e.clone(),
            Ok(_) if subs.is_empty() => s("err_subject"),
            Ok(_) => String::new(),
        };
        if !e.is_empty() {
            errs.push(json!([format!("#{}", k + 1), e]));
            continue;
        }
        let g = js(got.as_ref().unwrap());
        rows.extend(subs.into_iter().map(|x| ins_dep([owner_kind.into(), owner_id.into(), x, g.clone(), pid.clone(), clean(label), "reg".into()])));
    }
    let stored = rows.len();
    x(root, rows);
    json!({"stored": stored, "errors": errs})
}

pub fn unregister(root: &Path, owner_kind: &str, owner_id: &str) -> usize {
    let k = q(root, "SELECT 1 FROM ripple_dep WHERE owner_kind=?1 AND owner_id=?2", vec![t(owner_kind), t(owner_id)]).len();
    if k > 0 {
        x(root, vec![("DELETE FROM ripple_dep WHERE owner_kind=?1 AND owner_id=?2".into(), vec![t(owner_kind), t(owner_id)])]);
    }
    k
}

type Dep = (String, String, String, Value, String, String); // owner_kind, owner_id, subject, need, place, label

fn strings(c: &Connection, sql: &str) -> Result<Vec<Vec<String>>, String> {
    let mut st = c.prepare(sql).map_err(|e| e.to_string())?;
    let k = st.column_count();
    let v = st.query_map([], |r| (0..k).map(|i| Ok(match r.get_ref(i)? {
        ValueRef::Null => String::new(),
        ValueRef::Integer(x) => x.to_string(),
        ValueRef::Real(x) => x.to_string(),
        ValueRef::Text(t) | ValueRef::Blob(t) => String::from_utf8_lossy(t).into_owned(),
    })).collect::<rusqlite::Result<Vec<String>>>()).and_then(|x| x.collect()).map_err(|e| e.to_string());
    v
}

/// (owner_kind, owner_id, need, place, label) of everything already in the world's tables.
fn world_deps(root: &Path) -> Vec<(String, String, Value, String, String)> {
    let Some(sv) = crate::core::store::save_of(root) else { return vec![] };
    let cards: HashMap<String, String> = crate::social::crew::cards(root).into_iter().collect();
    let got = sv.tx(|c| {
        crate::world::quests::ensure_schema(c);
        crate::world::almanac::ensure_schema(c);
        crate::social::trade::ensure_schema(c);
        crate::world::housing::ensure_schema(c);
        crate::games::arena::ensure_schema(c);
        let _ = crate::social::party::ensure_schema(c);
        crate::social::ghost::ensure_schema(c);
        let has_ev = c.query_row("SELECT 1 FROM sqlite_master WHERE type='table' AND name='timed_event'", [], |_| Ok(())).is_ok();
        Ok([
            strings(c, "SELECT id, parent, ruler_npc FROM place")?,
            strings(c, "SELECT id, giver, place, title FROM quest WHERE state IN ('offered', 'accepted') ORDER BY ord")?,
            strings(c, "SELECT id, needs, place, what FROM ghost_beat WHERE state='pending' ORDER BY at, ord")?,
            if has_ev { strings(c, "SELECT id, who, place, what FROM timed_event WHERE state='pending' ORDER BY at, id")? } else { vec![] },
            strings(c, "SELECT npc, goal, plan FROM agenda ORDER BY npc")?,
            strings(c, "SELECT id, place, title FROM almanac ORDER BY ord")?,
            strings(c, "SELECT id, place, name FROM merchant ORDER BY ord")?,
            strings(c, "SELECT npc, quest, name FROM party WHERE status IN ('joined', 'away') ORDER BY npc")?,
            strings(c, "SELECT s.holding, s.npc, h.place, s.name FROM staff s LEFT JOIN holding h ON h.id = s.holding ORDER BY s.holding, s.ord")?,
            strings(c, "SELECT id, place, name FROM holding ORDER BY ord")?,
            strings(c, "SELECT id, house, name FROM arena_foe ORDER BY ord")?,
        ])
    });
    let Ok([place, quest, beat, event, agenda, fest, merch, comp, staff, hold, foe]) = got else { return vec![] };
    let place: HashMap<String, (String, String)> = place.into_iter().map(|r| (r[0].clone(), (r[1].clone(), r[2].clone()))).collect();
    let npc_place = |nid: &str| {
        let loc = card_get(cards.get(nid).map_or("", |c| c.as_str()), &["location", "where", "place"]);
        if loc.is_empty() { String::new() } else { crate::world::world::find(&sv, &loc) }
    };
    let alive = |nid: &str| json!({"kind": "alive", "npc": nid, "alive": true});
    let ruled = |pid: &str| {
        let (mut pid, mut seen) = (pid.to_string(), vec![]);
        while let Some((parent, ruler)) = place.get(&pid).filter(|_| !seen.contains(&pid)) {
            seen.push(pid.clone());
            if !ruler.is_empty() {
                return Some(json!({"kind": "place", "place": pid, "ruler": ruler.to_lowercase(), "state": ""}));
            }
            pid = parent.clone();
        }
        None
    };
    let mut out = vec![];
    let mut add = |k: &str, id: &str, nd: Value, p: &str, lb: &str| out.push((k.to_string(), id.to_string(), nd, p.to_string(), lb.to_string()));
    for r in &quest {
        if is_npc(&r[1].to_lowercase()) {
            add("quest", &r[0], alive(&r[1].to_lowercase()), &r[2], &r[3]);
        }
    }
    for r in &beat {
        let ns: Value = serde_json::from_str(if r[1].is_empty() { "[]" } else { &r[1] }).unwrap_or(json!([]));
        for nd in ns.as_array().into_iter().flatten() {
            add("beat", &r[0], nd.clone(), &r[2], &r[3]);
        }
    }
    for r in &event {
        for x in npc_all(&r[1].to_lowercase()) {
            add("event", &r[0], alive(&x), &r[2], &r[3]);
        }
    }
    for r in &agenda {
        let mut seen: Vec<String> = vec![];
        for x in npc_all(&format!("{} {}", r[1], r[2]).to_lowercase()) {
            if x != r[0] && !seen.contains(&x) {
                seen.push(x.clone());
                add("agenda", &r[0], alive(&x), &npc_place(&r[0]), &card_get(cards.get(&r[0]).map_or("", |c| c.as_str()), &["name"]));
            }
        }
    }
    for r in &fest {
        if let Some(nd) = ruled(&r[1]) {
            add("festival", &r[0], nd, &r[1], &r[2]);
        }
    }
    for r in &merch {
        add("stock", &r[0], alive(&r[0]), &r[1], &r[2]);
    }
    for r in &comp {
        add("companion", &r[0], alive(&r[0]), &npc_place(&r[0]), &r[2]);
        if !r[1].is_empty() {
            add("companion", &r[0], json!({"kind": "quest", "quest": r[1], "state": ["offered", "accepted"]}), &npc_place(&r[0]), &r[2]);
        }
    }
    for r in &staff {
        add("staff", &format!("{}/{}", r[0], r[1]), alive(&r[1].to_lowercase()), &r[2], &r[3]);
    }
    for r in &hold {
        if let Some(nd) = ruled(&r[1]) {
            add("holding", &r[0], nd, &r[1], &r[2]);
        }
    }
    for r in &foe {
        if !r[1].is_empty() {
            add("foe", &r[0], json!({"kind": "faction", "faction": r[1].to_lowercase(), "min": -100, "max": 100}), "", &r[2]);
        }
    }
    out
}

/// Rebuild the world part of the index (src 'world') from the live tables; registered rows stay. -> rows.
/// ponytail: a full rebuild per commit (a few SELECTs); incremental if metrics ever show it.
pub fn index_from_world(root: &Path) -> usize {
    if crate::core::store::save_of(root).is_none() {
        return 0;
    }
    let rows: BTreeSet<[String; 7]> = world_deps(root).into_iter()
        .flat_map(|(k, id, nd, p, lb)| subjects(&nd).into_iter().map(move |x| [k.clone(), id.clone(), x, js(&nd), p.clone(), clean(&lb), "world".into()]))
        .collect();
    let k = rows.len();
    let mut st = vec![("DELETE FROM ripple_dep WHERE src='world'".to_string(), vec![])];
    st.extend(rows.into_iter().map(ins_dep));
    x(root, st);
    k
}

fn vs(v: &Value) -> String { v.as_str().unwrap_or("").to_string() }

pub fn deps(root: &Path) -> Vec<Dep> {
    q(root, "SELECT owner_kind, owner_id, subject, need, place, label FROM ripple_dep ORDER BY subject, owner_kind, owner_id, need", vec![])
        .into_iter()
        .map(|r| (vs(&r[0]), vs(&r[1]), vs(&r[2]), serde_json::from_str(&vs(&r[3])).unwrap_or(Value::Null), vs(&r[4]), vs(&r[5])))
        .collect()
}

// ---------------------------------------------------------------- the walk (hops, magnitude, decay, reactions, news)

fn chain(sv: &crate::core::store::Save, pid: &str) -> Vec<String> {
    let (mut out, mut cur) = (vec![], if pid.is_empty() { None } else { crate::world::world::place(sv, pid) });
    while let Some(p) = cur {
        if out.contains(&p.id) {
            break;
        }
        out.push(p.id.clone());
        cur = if p.parent.is_empty() { None } else { crate::world::world::place(sv, &p.parent) };
    }
    out
}

/// Steps on the place tree between two places (up to the common ancestor and down); unknown = unknown_steps.
pub fn distance(sv: &crate::core::store::Save, a: &str, b: &str) -> i64 {
    let (ca, cb) = (chain(sv, a), chain(sv, b));
    if ca.is_empty() || cb.is_empty() {
        return n("unknown_steps");
    }
    for (k, x) in ca.iter().enumerate() {
        if let Some(j) = cb.iter().position(|y| y == x) {
            return (k + j) as i64;
        }
    }
    (ca.len() + cb.len()) as i64
}

/// A committed change in a few words (the journal's "your act").
fn says(c: &Value) -> String {
    let w = first(c, &["heading", "name", "key", "npc", "id", "merchant"]);
    let what = if falsy(w) { String::new() } else { pystr(w).trim_start_matches('#').trim().to_string() };
    let v0 = first(c, &["text", "value", "to", "state", "act"]);
    let v0 = if falsy(v0) { String::new() } else { pystr(v0) };
    let mut v = v0.split('\n').filter(|ln| !ln.trim().trim_matches('|').trim().is_empty())
        .map(|ln| ln.trim().trim_matches('|').split('|').map(str::trim).filter(|x| !x.is_empty()).collect::<Vec<_>>().join(": "))
        .collect::<Vec<_>>().join("; "); // a card's '| k | v |' rows read as 'k: v'
    if let Some(o) = c["values"].as_object() {
        v = o.iter().map(|(k, x)| format!("{k}={}", pystr(x))).collect::<Vec<_>>().join("; ");
    }
    let op = if has(c, "op") { pystr(&c["op"]) } else { String::new() };
    let s0 = if !what.is_empty() && !v.is_empty() { format!("{what}: {v}") } else if !what.is_empty() { what } else if !v.is_empty() { v } else { op };
    clean_n(&s0, n("says_max") as usize)
}

#[derive(Clone)]
struct Seed { text: String, op: String, says: String, hop: i64, cap: Option<i64>, place: String, parent: Option<i64>, cause: String,
              owner: Option<(String, String)> }

fn seed(c: &Value, hop: i64, cap: Option<i64>, place: &str, parent: Option<i64>, cause: &str, owner: Option<(String, String)>) -> Seed {
    Seed { text: js(c).to_lowercase(), op: if has(c, "op") { pystr(&c["op"]) } else { String::new() }, says: says(c), hop, cap,
           place: place.to_string(), parent, cause: cause.to_string(), owner }
}

fn base(sd: &Seed) -> i64 {
    let words: BTreeSet<&str> = sd.text.split(|ch: char| !ch.is_ascii_lowercase()).filter(|w| !w.is_empty()).collect();
    let mut m = d()["op_magnitude"][sd.op.as_str()].as_i64().unwrap_or(n("op_default"));
    for e in d()["words"].as_array().into_iter().flatten() {
        if strs(&e[0]).iter().any(|w| words.contains(w.as_str())) {
            m = m.max(e[1].as_i64().unwrap_or(0));
        }
    }
    m
}

fn skind(nd: &Value, subj: &str, offices: &[String]) -> String {
    let k = st(nd, "kind");
    if k == "place" && subj == st(nd, "ruler") {
        return "ruler".into();
    }
    if k == "alive" || k == "at" {
        return if offices.iter().any(|o| o == subj) { "ruler".into() } else { "npc".into() };
    }
    k
}

fn code_op(act: &str, oid: &str, why: &str) -> Value {
    match act {
        "quest_fail" => json!({"op": "quest", "id": oid, "to": "failed", "why": why}),
        "event_cancel" => json!({"op": "event", "id": oid, "state": "cancelled", "why": why}),
        "stock_close" => json!({"op": "stock", "merchant": oid, "qty": 0, "why": why}),
        "staff_leave" => {
            let (h, np) = oid.split_once('/').unwrap_or((oid, ""));
            json!({"op": "staff", "holding": h, "npc": np, "why": why})
        }
        _ => json!({"op": "party", "act": "leave", "npc": oid, "by": "hero", "why": why}),
    }
}

/// Apply code reactions through their owners (quests::move, the clock's events, the merchant's wares, housing::fire,
/// Records for party ops). -> refusals [[op, why]].
pub fn apply_code(root: &Path, ops: &[Value]) -> Vec<Value> {
    let mut rej = vec![];
    let Some(sv) = crate::core::store::save_of(root) else { return rej };
    for op in ops {
        let err = match st(op, "op").as_str() {
            "quest" => st(&crate::world::quests::r#move(root, &st(op, "id"), &st(op, "to")), "error"),
            // must-fix at integration: clock.rs `fn save_events_on` -> pub(crate) (python calls clock._save_events)
            "event" => sv.tx(|c| {
                c.execute("UPDATE timed_event SET state=?1 WHERE id=?2 AND state='pending'", rusqlite::params![st(op, "state"), st(op, "id")])
                    .map_err(|e| e.to_string())?;
                crate::core::clock::save_events_on(c)
            }).err().unwrap_or_default(),
            // must-fix at integration: trade.rs `fn save_doc` -> pub(crate) (python calls trade._save_doc)
            "stock" => sv.tx(|c| {
                crate::social::trade::ensure_schema(c);
                c.execute("UPDATE ware SET qty=0, max_qty=0 WHERE merchant=?1", [st(op, "merchant")]).map_err(|e| e.to_string())?;
                crate::social::trade::save_doc(c)
            }).err().unwrap_or_default(),
            "staff" => st(&crate::world::housing::fire(root, &st(op, "holding"), &st(op, "npc")), "error"),
            _ => {
                match records::apply_to(root, &[J::from(op)], &json!({}), false) {
                    Ok(rep) => rej.extend(rep.rejected.into_iter().map(|(a, b)| json!([a, b]))),
                    Err(e) => rej.push(json!([js(op), e])),
                }
                String::new()
            }
        };
        if !err.is_empty() {
            rej.push(json!([js(op), err]));
        }
    }
    rej
}

fn empty_walk() -> Value { json!({"code_ops": [], "queued": [], "news": [], "rejected": []}) }

fn push(a: &mut Value, v: Value) {
    if let Some(x) = a.as_array_mut() {
        x.push(v);
    }
}

/// The subject as a whole id / word in the text: npc:bo never hits npc:bob (no [a-z0-9_-] either side). Twin: _hits.
pub fn hits(subj: &str, text: &str) -> bool {
    let b = text.as_bytes();
    let w = |c: u8| c.is_ascii_lowercase() || c.is_ascii_digit() || c == b'_' || c == b'-';
    text.match_indices(subj).any(|(i, _)| (i == 0 || !w(b[i - 1])) && b.get(i + subj.len()).map_or(true, |&c| !w(c)))
}

/// Hop by hop: hit the dependents each seed's text names, strongest first; code reactions apply now and seed the next
/// hop, AI reactions queue (capped), news is put on the road.
fn walk(root: &Path, mut seeds: Vec<Seed>, turn: i64) -> Value {
    let mut out = empty_walk();
    let Some(sv) = crate::core::store::save_of(root) else { return out };
    let now = crate::core::clock::now(root);
    let speed = d()["news_speed"][sv.meta("world_era").unwrap_or_default().as_str()].as_i64().unwrap_or(n("news_default"));
    let hero_at = crate::social::ghost::here_chain(root).into_iter().next().unwrap_or_default();
    let offices: Vec<String> = q(root, "SELECT npc FROM office", vec![]).iter().map(|r| vs(&r[0]).to_lowercase()).collect();
    let mut news_n = 0;
    let log = |hop: i64, parent: i64, subj: &str, kind: &str, oid: &str, m: i64, rk: &str, state: &str, why: &str, cause: &str, place: &str, public: bool| {
        x(root, vec![(format!("INSERT INTO ripple_log({}) VALUES ({})", LCOLS[1..].join(", "), vec!["?"; 14].join(", ")),
                      vec![i(turn), i(now), i(hop), i(parent), t(subj), t(kind), t(oid), i(m), t(rk), t(state), t(why), t(cause), t(place), i(public as i64)])])
            .first().copied().unwrap_or(0)
    };
    let mut news = |out: &mut Value, lid: i64, who: &str, steps: i64, content: &str| {
        if news_n >= n("max_news") {
            return;
        }
        news_n += 1;
        let at = now + steps * speed;
        x(root, vec![("INSERT INTO ripple_news(log, who, at, state, content) VALUES (?1,?2,?3,?4,?5)".into(),
                      vec![i(lid), t(who), i(at), t("pending"), t(&clean(content))])]);
        push(&mut out["news"], json!({"log": lid, "who": who, "at": at}));
    };
    while !seeds.is_empty() {
        index_from_world(root);
        let dp = deps(root);
        let needs: Vec<Value> = dp.iter().map(|x| x.3.clone()).collect();
        let lv = live(root, &needs);
        let mut best: HashMap<(String, String), (i64, usize, usize)> = HashMap::new(); // -> (m, dep index, seed index)
        for (si, sd) in seeds.iter().enumerate() {
            if sd.hop + 1 > n("max_hops") {
                continue;
            }
            let b = base(sd);
            for (di, (kind, oid, subj, nd, place, _)) in dp.iter().enumerate() {
                let key = (kind.clone(), oid.clone());
                if subj.chars().count() < 3 || !hits(subj, &sd.text) || sd.owner.as_ref() == Some(&key) {
                    continue;
                }
                let mut m = b * d()["importance"][skind(nd, subj, &offices).as_str()].as_i64().unwrap_or(0) / 100;
                m = sd.cap.map_or(m, |c| m.min(c)) * n("hop_keep") / 100;
                for _ in 0..distance(&sv, &sd.place, place) {
                    m = m * n("step_keep") / 100;
                }
                if m >= n("min_magnitude") && best.get(&key).map_or(true, |h| m > h.0) {
                    best.insert(key, (m, di, si));
                }
            }
        }
        let mut hits: Vec<(i64, usize, usize)> = best.into_values().collect();
        hits.sort_by(|a, b| (-a.0, &dp[a.1].0, &dp[a.1].1).cmp(&(-b.0, &dp[b.1].0, &dp[b.1].1)));
        let (mut nxt, mut queued, mut roots): (Vec<Seed>, i64, HashMap<usize, i64>) = (vec![], 0, HashMap::new());
        for (m, di, si) in hits {
            let (kind, oid, subj, nd, place, label) = &dp[di];
            let sd = &seeds[si];
            let why_b = broken(nd, &lv);
            let act = if why_b.is_empty() { String::new() } else { st(&d()["code"][kind.as_str()], &st(nd, "kind")) };
            let rk = if kind == "beat" { "ghost" } else if !act.is_empty() { "code" } else if m >= n("ai_min") { "ai" } else { "" };
            if rk == "ai" {
                let open = q(root, "SELECT id, magnitude FROM ripple_log WHERE kind='ai' AND state IN ('queued', 'asked') AND owner_kind=?1 \
AND owner_id=?2 ORDER BY id", vec![t(kind), t(oid)]);
                if let Some(r) = open.first() {
                    // already waiting for its answer: it only grows stronger
                    if m > r[1].as_i64().unwrap_or(0) {
                        x(root, vec![("UPDATE ripple_log SET magnitude=?1 WHERE id=?2".into(), vec![i(m), i(r[0].as_i64().unwrap_or(0))])]);
                    }
                    continue;
                }
                queued += 1;
            }
            if rk.is_empty() || (rk == "ai" && queued > n("max_queue")) {
                continue;
            }
            let parent = match sd.parent {
                Some(p) => p,
                None => *roots.entry(si).or_insert_with(|| log(0, 0, "", "act", &hero(), base(sd), "act", "done", &sd.says, &sd.cause, &sd.place, true)),
            };
            let owner = if label.is_empty() { oid.clone() } else { label.clone() };
            let reason = if why_b.is_empty() { fill(&d()["why"]["touched"].as_str().unwrap_or(""), &[("what", sd.says.clone())]) } else { why_b.clone() };
            let tmpl = if rk == "code" { d()["code_why"][act.as_str()].as_str().unwrap_or("").to_string() } else { s(&format!("{rk}_why")) };
            let why = clean(&fill(&tmpl, &[("owner", owner), ("reason", reason)]));
            let public = strs(&d()["public_kinds"]).contains(kind);
            let at_place = if place.is_empty() { sd.place.clone() } else { place.clone() };
            let lid = log(sd.hop + 1, parent, subj, kind, oid, m, rk, if rk == "ai" { "queued" } else { "done" }, &why, &sd.cause, &at_place, public);
            if public {
                news(&mut out, lid, &hero(), distance(&sv, &at_place, &hero_at), &why);
            }
            if rk == "ai" {
                news(&mut out, lid, oid, distance(&sv, &sd.place, place), &fill(&s("news_text"), &[("what", sd.says.clone())]));
                push(&mut out["queued"], json!({"id": lid, "owner_kind": kind, "owner_id": oid, "why": why, "magnitude": m, "hop": sd.hop + 1}));
            } else if rk == "code" {
                let op = code_op(&act, oid, &why);
                push(&mut out["code_ops"], op.clone());
                for r in apply_code(root, &[op.clone()]) {
                    push(&mut out["rejected"], r);
                }
                nxt.push(seed(&op, sd.hop + 1, Some(m), &at_place, Some(lid), &sd.cause, Some((kind.clone(), oid.clone()))));
            }
        }
        seeds = nxt;
    }
    out
}

/// The Records commit hook: the hero's committed changes (hop 0) -> {code_ops (applied now), queued (AI jobs for the
/// idle wave), news (who learns when), rejected}.
pub fn on_commit(root: &Path, changes: &[Value], turn: i64) -> Value {
    if crate::core::store::save_of(root).is_none() {
        return empty_walk();
    }
    let here = crate::social::ghost::here_chain(root).into_iter().next().unwrap_or_default();
    let cause = format!("T{turn:04}");
    walk(root, changes.iter().filter(|c| c.is_object()).map(|c| seed(c, 0, None, &here, None, &cause, None)).collect(), turn)
}

/// News whose time has come is known now: -> KNOWLEDGE row ops (Records) for the NPCs and the hero it reached.
pub fn due_news(root: &Path, now: Option<i64>) -> Vec<Value> {
    if crate::core::store::save_of(root).is_none() {
        return vec![];
    }
    let now = now.unwrap_or_else(|| crate::core::clock::now(root));
    let rows = q(root, "SELECT id, who, content FROM ripple_news WHERE state='pending' AND at <= ?1 ORDER BY at, id", vec![i(now)]);
    if !rows.is_empty() {
        x(root, rows.iter().map(|r| ("UPDATE ripple_news SET state='known' WHERE id=?1".to_string(), vec![i(r[0].as_i64().unwrap_or(0))])).collect());
    }
    rows.iter().filter(|r| vs(&r[1]) == hero() || is_npc(&vs(&r[1])))
        .map(|r| json!({"file": "KNOWLEDGE.md", "op": "row", "values": {"owner": r[1], "content": r[2], "class": "character-known"}, "why": "ripple news"}))
        .collect()
}

// ---------------------------------------------------------------- the idle wave: AI reactions, in parallel

fn entry(root: &Path, lid: i64) -> Option<Value> {
    q(root, &format!("SELECT {} FROM ripple_log WHERE id=?1", LCOLS.join(", ")), vec![i(lid)]).into_iter().next()
        .map(|r| Value::Object(LCOLS.iter().map(|k| k.to_string()).zip(r).collect()))
}

/// The strongest queued AI reactions whose news has reached their owner (at most `budget`), marked asked; one model
/// call each, run concurrently (see ripple.py wave()).
pub fn wave(root: &Path, budget: i64) -> Vec<Value> {
    let rows = q(root, "SELECT id FROM ripple_log l WHERE kind='ai' AND state='queued' AND NOT EXISTS (SELECT 1 FROM ripple_news n \
WHERE n.log = l.id AND n.who = l.owner_id AND n.state='pending') ORDER BY magnitude DESC, id LIMIT ?1", vec![i(budget.max(0))]);
    if rows.is_empty() {
        return vec![];
    }
    let ids: Vec<i64> = rows.iter().map(|r| r[0].as_i64().unwrap_or(0)).collect();
    x(root, ids.iter().map(|&l| ("UPDATE ripple_log SET state='asked' WHERE id=?1".to_string(), vec![i(l)])).collect());
    let (cal, now) = (crate::core::clock::calendar(root), crate::core::clock::now(root));
    let mut jobs = vec![];
    for lid in ids {
        let Some(e) = entry(root, lid) else { continue };
        let (k, oid) = (st(&e, "owner_kind"), st(&e, "owner_id"));
        let mine = q(root, "SELECT need, label FROM ripple_dep WHERE owner_kind=?1 AND owner_id=?2 ORDER BY subject, need", vec![t(&k), t(&oid)]);
        let label = mine.iter().map(|r| vs(&r[1])).find(|x| !x.is_empty()).unwrap_or_else(|| oid.clone());
        let (record, knows) = if strs(&d()["npc_kinds"]).contains(&k) {
            let inp = crate::social::crew::npc_inputs(root, &oid, "");
            (format!("{}\n{}", inp.card, inp.agenda), inp.knows)
        } else {
            let mut uniq: Vec<String> = vec![];
            for r in &mine {
                if !uniq.contains(&vs(&r[0])) {
                    uniq.push(vs(&r[0]));
                }
            }
            (format!("{label}\n{}", uniq.iter().map(|x| format!("- depends on: {x}")).collect::<Vec<_>>().join("\n")), "-".to_string())
        };
        let notes: Vec<String> = q(root, "SELECT content FROM ripple_news WHERE who=?1 AND state='known' ORDER BY at, id", vec![t(&oid)])
            .iter().map(|r| format!("- {}", vs(&r[0]))).collect();
        let tail = &notes[notes.len().saturating_sub(n("notes_max") as usize)..];
        let rec = record.trim();
        jobs.push(json!({"id": lid, "owner_kind": k, "owner_id": oid, "hop": e["hop"], "magnitude": e["magnitude"], "why": e["why"],
            "prompt": s("prompt"),
            "vars": {"owner": label, "id": oid, "kind": k, "record": if rec.is_empty() { "-" } else { rec }, "knows": knows,
                     "notes": if tail.is_empty() { "-".to_string() } else { tail.join("\n") }, "why": e["why"],
                     "now": crate::core::clock::render(now, &cal), "changes_max": n("changes_max"),
                     "files": strs(&d()["react_files"]).join(", "), "needs_max": n("needs_max"), "need_kinds": s("need_kinds"),
                     "agenda": if strs(&d()["npc_kinds"]).contains(&k) { "yes" } else { "no" }}}));
    }
    jobs
}

/// Needs make_promptpack.py to have sealed prompts/ripple/react.md (integration).
pub fn prompt(job: &Value) -> String {
    let mut out = crate::ai::prompts::get(job["prompt"].as_str().unwrap_or("")).to_string();
    for (k, v) in job["vars"].as_object().into_iter().flatten() {
        out = out.replace(&format!("{{{k}}}"), &pystr(v));
    }
    out
}

/// One owner's answer {changes, agenda?, needs?, note?} -> validated + applied onto the current turn, its needs
/// re-registered, the next hop walked (see ripple.py apply_reaction()). -> {id, applied, rejected, needs, next} | {error}.
pub fn apply_reaction(root: &Path, job: &Value, ai: &Value) -> Value {
    let e = job["id"].as_i64().and_then(|l| entry(root, l));
    let Some(e) = e.filter(|e| st(e, "state") == "asked" && st(e, "kind") == "ai") else {
        let id = if job.is_object() { pystr(&job["id"]) } else { "?".into() };
        return json!({"error": fill(&s("err_job"), &[("id", id)])});
    };
    let (k, oid, lid) = (st(&e, "owner_kind"), st(&e, "owner_id"), e["id"].as_i64().unwrap_or(0));
    x(root, vec![("UPDATE ripple_log SET state='answered' WHERE id=?1".into(), vec![i(lid)])]);
    if !ai.is_object() {
        return json!({"id": lid, "applied": [], "rejected": [["-", s("err_ai")]], "needs": {"stored": 0, "errors": []}, "next": empty_walk()});
    }
    let npc_kind = strs(&d()["npc_kinds"]).contains(&k);
    let files = strs(&d()["react_files"]);
    let ops_ok = strs(&d()["react_ops"]);
    let items: Vec<Value> = ai["changes"].as_array().cloned().unwrap_or_default();
    let cap = n("changes_max") as usize;
    let mut rej: Vec<Value> = items.iter().skip(cap).map(|c| json!([js(c), s("err_over").replace("{max}", &cap.to_string())])).collect();
    let mut ops: Vec<Value> = vec![];
    for c in items.iter().take(cap) {
        let f = if c.is_object() && !falsy(&c["file"]) { pystr(&c["file"]).replace('\\', "/").trim().trim_start_matches('/').to_lowercase() } else { String::new() };
        let canon = files.iter().find(|x| x.to_lowercase() == f);
        if !c.is_object() || !c["op"].as_str().map_or(false, |o| ops_ok.iter().any(|x| x == o)) {
            rej.push(json!([js(c), fill(&s("err_op"), &[("ops", ops_ok.join(", "))])]));
        } else if canon.is_none() {
            let shown = if has(c, "file") { pystr(&c["file"]) } else { "None".into() };
            rej.push(json!([js(c), fill(&s("err_file"), &[("file", shown), ("files", files.join(", "))])]));
        } else if f == "knowledge.md" && !npc_kind {
            rej.push(json!([js(c), s("err_knows")]));
        } else {
            let mut c2 = tree(c);
            c2["file"] = json!(canon.unwrap());
            c2["why"] = json!(format!("ripple {lid} ({oid})"));
            if f == "knowledge.md" && c2["values"].is_object() {
                c2["values"]["owner"] = json!(oid);
            }
            ops.push(c2);
        }
    }
    let mut applied: Vec<Value> = vec![];
    if !ops.is_empty() {
        let js_ops: Vec<J> = ops.iter().map(J::from).collect();
        match records::apply_to(root, &js_ops, &json!({}), false) {
            Ok(rep) => {
                applied = rep.applied.iter().map(|a| a.to_value()).collect();
                rej.extend(rep.rejected.into_iter().map(|(a, b)| json!([a, b])));
            }
            Err(er) => rej.push(json!(["-", er])),
        }
    }
    let ag = &ai["agenda"];
    if npc_kind && ag.is_object() {
        if let Some(sv) = crate::core::store::save_of(root) {
            let turn = records::turn_no(&records::state_map_text(&read(root, "STATE.md"))) as i64;
            let _ = sv.tx(|c| {
                c.execute("INSERT INTO agenda(npc, goal, plan, mood, updated_turn) VALUES (?1,?2,?3,?4,?5) ON CONFLICT(npc) DO UPDATE \
SET goal=excluded.goal, plan=excluded.plan, mood=excluded.mood, updated_turn=excluded.updated_turn",
                          rusqlite::params![oid, txt(&ag["goal"]), txt(&ag["plan"]), txt(&ag["mood"]), turn]).map_err(|e| e.to_string())
            });
        }
    }
    let reg = if ai["needs"].is_array() { register(root, &k, &oid, &ai["needs"], &st(&e, "place"), "") } else { json!({"stored": 0, "errors": []}) };
    let seeds: Vec<Seed> = applied.iter().map(|c| seed(c, e["hop"].as_i64().unwrap_or(0), e["magnitude"].as_i64(), &st(&e, "place"), Some(lid),
                                                         &st(&e, "cause"), Some((k.clone(), oid.clone())))).collect();
    let nxt = walk(root, seeds, e["turn"].as_i64().unwrap_or(0));
    json!({"id": lid, "applied": applied, "rejected": rej, "needs": reg, "next": nxt})
}

// ---------------------------------------------------------------- what the hero sees

/// The Ripples tab (and /why): each act of the hero that rippled, with ONLY the consequences the hero has heard of.
/// -> [{cause, act, chain [..], text}], oldest first.
pub fn journal(root: &Path) -> Vec<Value> {
    let es: Vec<Value> = q(root, &format!("SELECT {} FROM ripple_log ORDER BY id", LCOLS.join(", ")), vec![]).into_iter()
        .map(|r| Value::Object(LCOLS.iter().map(|k| k.to_string()).zip(r).collect())).collect();
    let known: Vec<i64> = q(root, "SELECT log FROM ripple_news WHERE who=?1 AND state='known'", vec![t(&hero())]).iter()
        .filter_map(|r| r[0].as_i64()).collect();
    let mut kids: HashMap<i64, Vec<&Value>> = HashMap::new();
    for e in &es {
        kids.entry(e["parent"].as_i64().unwrap_or(0)).or_default().push(e);
    }
    let mut out = vec![];
    for r in es.iter().filter(|e| e["hop"] == 0) {
        let mut chain: Vec<String> = vec![];
        let mut stack: Vec<&Value> = kids.get(&r["id"].as_i64().unwrap_or(0)).cloned().unwrap_or_default().into_iter().rev().collect();
        while let Some(e) = stack.pop() {
            let id = e["id"].as_i64().unwrap_or(0);
            if known.contains(&id) {
                chain.push(st(e, "why"));
            }
            stack.extend(kids.get(&id).cloned().unwrap_or_default().into_iter().rev());
        }
        if !chain.is_empty() {
            let text = fill(&s("journal_line"), &[("cause", st(r, "cause")), ("act", st(r, "why")), ("chain", chain.join(" -> "))]);
            out.push(json!({"cause": r["cause"], "act": r["why"], "chain": chain, "text": text}));
        }
    }
    out
}

/// CODE FACTS (clock::register at integration): the newest ripples the hero knows of.
pub fn facts_lines(root: &Path) -> String {
    let j = journal(root);
    if j.is_empty() {
        return String::new();
    }
    let mut lines = vec![s("facts_head")];
    lines.extend(j[j.len().saturating_sub(n("facts_max") as usize)..].iter().map(|x| format!("- {}", st(x, "text"))));
    lines.join("\n")
}

// ---------------------------------------------------------------- tests (the shared vectors; written, not run yet)

#[cfg(test)]
mod tests {
    use super::*;
    const V: &str = include_str!("../../../python/rpgtui/data/ripple_vectors.json");

    #[test]
    fn ripple_vectors() {
        let v: Value = serde_json::from_str(V).unwrap();
        let rf = &v["refs"];
        for c in v["need"].as_array().unwrap() {
            let got = match need(rf, &c[0], &strs(&c[1])) { Ok(x) => json!([x, ""]), Err(e) => json!([null, e]) };
            assert_eq!(got, c[2], "{c}");
        }
        for c in v["broken"].as_array().unwrap() {
            assert_eq!(json!(broken(&c[0], &c[1])), c[2], "{c}");
        }
        for c in v["subjects"].as_array().unwrap() {
            assert_eq!(json!(subjects(&c[0])), c[1], "{c}");
        }
        for c in v["says"].as_array().unwrap() {
            assert_eq!(json!(says(&c[0])), c[1], "{c}");
        }
        for c in v["base"].as_array().unwrap() {
            assert_eq!(json!(base(&seed(&c[0], 0, None, "", None, "T0001", None))), c[1], "{c}");
        }
    }

    #[test]
    fn ripple_scenario() {
        let v: Value = serde_json::from_str(V).unwrap();
        let (sc, w) = (&v["scenario"], &v["want"]);
        let base_dir = std::env::temp_dir().join(format!("lb_ripple_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&base_dir);
        let dir = base_dir.join("vale");
        let save = crate::core::store::Save::open(&dir).unwrap();
        assert!(crate::world::world::store_world(&save, &v["world"], None).unwrap().is_empty());
        save.set_meta("world_era", Some("medieval")).unwrap();
        for (name, text) in sc["files"].as_object().unwrap() {
            crate::core::store::write(&dir.join(name), text.as_str().unwrap()).unwrap();
        }
        let (t0, step) = (sc["t0"].as_i64().unwrap(), sc["step"].as_i64().unwrap());
        crate::core::clock::set_now(&dir, t0);
        let chk = |k: &str, got: Value| assert_eq!(got, w[k], "{k}");
        let offer = crate::world::quests::offer(&dir, &sc["quest"]);
        let qid = st(&offer["quest"], "id");
        chk("offer", json!(qid));
        chk("schedule", json!(crate::core::clock::schedule(&dir, sc["events"].as_array().unwrap(), None)));
        save.tx(|c| {
            for a in sc["agendas"].as_array().unwrap() {
                c.execute("INSERT INTO agenda(npc, goal, plan, mood, updated_turn) VALUES (?1,?2,?3,?4,0)",
                          rusqlite::params![vs(&a[0]), vs(&a[1]), vs(&a[2]), vs(&a[3])]).map_err(|e| e.to_string())?;
            }
            Ok(())
        }).unwrap();
        let join: Vec<J> = sc["join"].as_array().unwrap().iter().map(J::from).collect();
        let rep = records::apply_to(&dir, &join, &json!({}), false).unwrap();
        chk("join", json!(rep.rejected.iter().map(|(a, b)| json!([a, b])).collect::<Vec<_>>()));
        chk("register", register(&dir, "rumour", "rumour:mill", &sc["rumour_needs"], "loc:tankard", "the mill rumour"));
        chk("index", json!(index_from_world(&dir)));
        chk("deps", json!(deps(&dir).into_iter().map(|(a, b, c, nd, p, l)| json!([a, b, c, nd, p, l])).collect::<Vec<_>>()));
        let hc: Vec<J> = sc["hero_changes"].as_array().unwrap().iter().map(J::from).collect();
        let rep = records::apply(&dir, &hc, &json!({"player_input": "I settle it."})).unwrap();
        chk("commit", on_commit(&dir, sc["hero_changes"].as_array().unwrap(), rep.turn as i64));
        chk("quest_state", crate::world::quests::get(&dir, &qid).unwrap()["state"].clone());
        let news_now = due_news(&dir, None);
        chk("news_now", json!(news_now));
        let nj: Vec<J> = news_now.iter().map(J::from).collect();
        records::apply_to(&dir, &nj, &json!({}), false).unwrap();
        crate::core::clock::set_now(&dir, t0 + step);
        chk("news_later", json!(due_news(&dir, None)));
        let budget = sc["budget"].as_i64().unwrap();
        let wv = wave(&dir, budget);
        chk("wave", json!(wv));
        chk("wave_again", json!(wave(&dir, budget)));
        chk("react", apply_reaction(&dir, &wv[0], &sc["answer"]));
        chk("react_again", apply_reaction(&dir, &wv[0], &sc["answer"]));
        chk("journal", json!(journal(&dir)));
        chk("facts", json!(facts_lines(&dir)));
        chk("unregister", json!(unregister(&dir, "rumour", "rumour:mill")));
        chk("doc", json!(String::from_utf8(save.get(&s("doc")).unwrap()).unwrap()));
        let rows = q(&dir, "SELECT * FROM ripple_log ORDER BY id", vec![]);
        save.con().execute_batch("DROP TABLE ripple_dep; DROP TABLE ripple_log; DROP TABLE ripple_news").unwrap();
        chk("reimport", json!(q(&dir, "SELECT * FROM ripple_log ORDER BY id", vec![]) == rows));
        save.close();
        drop(save);
        crate::core::store::rm_tree(&base_dir);
    }
}
