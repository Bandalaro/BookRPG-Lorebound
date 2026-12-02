//! Community summaries (docs/features/world-lineage.md §7): one short summary per region / faction / arc. Code clusters
//! the index graph deterministically (place tree + faction membership seeds, label propagation over social +
//! co-mention edges, sorted order, ties -> the smallest label); a cluster whose members / turns change (sig) is dirty
//! and the idle wave asks for a new summary; inputs are knows-scoped. Truth = the `summary` table in game.db,
//! SUMMARIES.md its .md copy. Tuning: python/rpgtui/data/summaries.json. Twin: python rpgtui/memory/summaries.py
//! (vectors data/summaries_vectors.json).
#![allow(dead_code)] // integration wires the callers (idle wave / recall)
use rusqlite::types::Value as S;
use rusqlite::Connection;
use serde_json::{json, Map, Value};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet};
use std::path::Path;
use std::sync::OnceLock;

fn d() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/summaries.json")).expect("summaries.json"))
}

fn s(k: &str) -> String { d()[k].as_str().unwrap_or("").to_string() }
fn n(k: &str) -> i64 { d()[k].as_i64().unwrap_or(0) }
fn strs(v: &Value) -> Vec<String> { v.as_array().into_iter().flatten().filter_map(|x| x.as_str().map(String::from)).collect() }
fn st(v: &Value, k: &str) -> String { v[k].as_str().unwrap_or("").to_string() }
fn vs(v: &Value) -> String { v.as_str().unwrap_or("").to_string() }
fn iv(v: &Value, k: &str) -> i64 { v[k].as_i64().unwrap_or(0) }
fn fill(t: &str, v: &Value) -> String {
    v.as_object().into_iter().flatten()
        .fold(t.to_string(), |a, (k, x)| a.replace(&format!("{{{k}}}"), &x.as_str().map(String::from).unwrap_or_else(|| x.to_string())))
}
fn clean_n(raw: &str, max: usize) -> String {
    let one = raw.split_whitespace().collect::<Vec<_>>().join(" ").replace('|', "/");
    one.chars().take(max).collect::<String>().trim().to_string()
}

const COLS: [&str; 10] = ["id", "kind", "label", "members", "sig", "last_turn", "turns", "text", "state", "asked"];
const INTS: [&str; 2] = ["last_turn", "turns"];

// ---------------------------------------------------------------- clustering (pure)

fn region(look: &BTreeMap<String, [String; 4]>, pid: &str) -> String {
    let par = |x: &str| look.get(x).map(|l| l[2].clone()).unwrap_or_default();
    let mut chain = vec![pid.to_string()];
    let mut p = par(pid);
    while !p.is_empty() && !chain.contains(&p) {
        chain.push(p.clone());
        p = par(&p);
    }
    let k = n("place_depth") as usize;
    if chain.len() > k { chain[chain.len() - 1 - k].clone() } else { chain[0].clone() }
}

/// Pure: nodes [[id, kind, label]], edges [[src, dst, type, turn]], looks [[id, kind, faction, parent, label]] ->
/// clusters [{id, kind, seed, label, members, turns, last_turn, sig}] sorted by id ("<kind>|<seed>").
pub fn cluster(nodes: &[Value], edges: &[Value], looks: &[Value]) -> Vec<Value> {
    let ids: BTreeSet<String> = nodes.iter().map(|x| vs(&x[0])).collect();
    let (kinds, fk, hero) = (strs(&d()["entity_kinds"]), strs(&d()["faction_kinds"]), s("hero"));
    let ent: Vec<String> = ids.iter().filter(|i| kinds.iter().any(|k| k == crate::memory::graph::node_kind(i)) && **i != hero).cloned().collect();
    // look: id -> [kind, faction, parent, label]
    let look: BTreeMap<String, [String; 4]> = looks.iter().map(|r| (vs(&r[0]), [vs(&r[1]), vs(&r[2]), vs(&r[3]), vs(&r[4])])).collect();
    let name: BTreeMap<String, String> = nodes.iter().map(|x| { let l = vs(&x[2]); (vs(&x[0]), if l.is_empty() { vs(&x[0]) } else { l }) }).collect();
    let nm = |x: &str| name.get(x).cloned().unwrap_or_else(|| x.to_string());
    let llabel = |x: &str| look.get(x).map(|l| l[3].clone()).unwrap_or_default();
    let (mut seeds, mut labels): (BTreeMap<String, String>, BTreeMap<String, String>) = (BTreeMap::new(), BTreeMap::new());
    for i in &ent {
        let k = crate::memory::graph::node_kind(i);
        let fac = look.get(i).map(|l| l[1].clone()).unwrap_or_default();
        if k == "place" {
            let r = region(&look, i);
            let lb = if llabel(&r).is_empty() { nm(&r) } else { llabel(&r) };
            seeds.insert(i.clone(), format!("place|{r}"));
            labels.insert(format!("place|{r}"), lb);
        } else if fk.iter().any(|x| x == k) {
            let lb = if llabel(i).is_empty() { nm(i) } else { llabel(i) };
            seeds.insert(i.clone(), format!("faction|{i}"));
            labels.insert(format!("faction|{i}"), lb);
        } else if k == "thread" {
            seeds.insert(i.clone(), format!("arc|{i}"));
            labels.insert(format!("arc|{i}"), nm(i));
        } else if !fac.is_empty() {
            let f = if ids.contains(&fac) { fac.clone() } else { format!("faction:{}", crate::social::ghost::slug(&fac)) };
            seeds.insert(i.clone(), format!("faction|{f}"));
            let lb = if !llabel(&f).is_empty() { llabel(&f) } else if name.contains_key(&f) { nm(&f) } else { fac.clone() };
            labels.entry(format!("faction|{f}")).or_insert(lb);
        }
    }
    let mut adj: BTreeMap<String, BTreeMap<String, i64>> = ent.iter().map(|i| (i.clone(), BTreeMap::new())).collect();
    let add = |adj: &mut BTreeMap<String, BTreeMap<String, i64>>, a: &str, b: &str, w: i64| {
        if adj.contains_key(a) && adj.contains_key(b) && a != b {
            *adj.get_mut(a).unwrap().entry(b.to_string()).or_insert(0) += w;
            *adj.get_mut(b).unwrap().entry(a.to_string()).or_insert(0) += w;
        }
    };
    let mut doc: BTreeMap<String, Vec<String>> = BTreeMap::new();
    for e in edges {
        let (src, dst, typ) = (vs(&e[0]), vs(&e[1]), vs(&e[2]));
        if typ == "social" {
            add(&mut adj, &src, &dst, n("w_social"));
        } else if typ == "mentions" && adj.contains_key(&dst) {
            doc.entry(src).or_default().push(dst);
        }
    }
    for ds in doc.values() {
        let ds: Vec<String> = ds.iter().cloned().collect::<BTreeSet<_>>().into_iter().collect();
        if ds.len() as i64 <= n("co_cap") {
            for x in 0..ds.len() {
                for y in x + 1..ds.len() {
                    add(&mut adj, &ds[x], &ds[y], n("w_mention"));
                }
            }
        }
    }
    let mut lab = seeds.clone();
    for _ in 0..n("rounds") {
        let mut changed = false;
        for i in &ent {
            if seeds.contains_key(i) {
                continue;
            }
            let mut tally: BTreeMap<String, i64> = BTreeMap::new();
            for (nb, w) in &adj[i] {
                if let Some(l) = lab.get(nb) {
                    *tally.entry(l.clone()).or_insert(0) += w;
                }
            }
            if let Some((best, _)) = tally.iter().min_by(|a, b| (-a.1, a.0).cmp(&(-b.1, b.0))) {
                if lab.get(i) != Some(best) {
                    lab.insert(i.clone(), best.clone());
                    changed = true;
                }
            }
        }
        if !changed {
            break;
        }
    }
    let mut groups: BTreeMap<String, Vec<String>> = BTreeMap::new();
    for i in &ent {
        if let Some(l) = lab.get(i) {
            groups.entry(l.clone()).or_default().push(i.clone());
        }
    }
    let mut out = vec![];
    for (cid, ms) in groups {
        if (ms.len() as i64) < n("min_members") {
            continue;
        }
        let turns: Vec<i64> = edges.iter().filter(|e| e[2] == "mentions" && ms.contains(&vs(&e[1])))
            .filter_map(|e| if e[3].is_boolean() { None } else { e[3].as_i64() }).collect::<BTreeSet<_>>().into_iter().collect();
        let (kind, seed) = cid.split_once('|').map(|(a, b)| (a.to_string(), b.to_string())).unwrap_or_default();
        let sig = hex::encode(Sha256::digest(serde_json::to_string(&json!([ms, turns])).unwrap_or_default().as_bytes()))[..16].to_string();
        let label = labels.get(&cid).cloned().unwrap_or_else(|| seed.clone());
        out.push(json!({"id": cid, "kind": kind, "seed": seed, "label": label, "members": ms, "turns": turns,
                        "last_turn": turns.last().copied().unwrap_or(0), "sig": sig}));
    }
    out
}

fn words(text: &str, quote: bool) -> Vec<String> {
    text.to_lowercase().split(|c: char| !(c.is_ascii_lowercase() || c.is_ascii_digit() || (quote && c == '\'')))
        .filter(|w| !w.is_empty()).map(String::from).collect()
}

/// Pure: a "big" question (history, politics, the whole realm...) that wants community summaries in recall.
pub fn big(query: &str) -> bool {
    let q = format!(" {} ", words(query, true).join(" "));
    strs(&d()["big_words"]).iter().any(|w| q.contains(&format!(" {w} ")))
}

/// Pure, knows-scoped: facts [[holder, fact, class]] the hero may know that name a member of the cluster.
pub fn facts_for(c: &Value, knows: &[Value], names: &Value) -> Vec<String> {
    let allowed = strs(&d()["allowed"]);
    let keys: Vec<String> = strs(&c["members"]).iter().flat_map(|m| [m.clone(), st(names, m)])
        .filter(|k| k.chars().count() >= 3).map(|k| k.to_lowercase()).collect();
    let mut out: Vec<String> = vec![];
    for k in knows {
        let (holder, fact, cls) = (vs(&k[0]), vs(&k[1]), vs(&k[2]));
        let ok = cls == "player-visible" || (holder == s("hero") && allowed.contains(&cls));
        if ok && !fact.is_empty() && keys.iter().any(|x| fact.to_lowercase().contains(x.as_str())) && !out.contains(&fact) {
            out.push(fact);
        }
    }
    let skip = out.len().saturating_sub(n("facts_max") as usize);
    out.split_off(skip)
}

/// Pure: summaries for a question (seeds shared, then words named, then the freshest). -> [{id, kind, label, text}].
pub fn match_(rs: &[Value], query: &str, seeds: &[String], limit: i64) -> Vec<Value> {
    let stop = strs(&d()["stop"]);
    let q: BTreeSet<String> = words(query, false).into_iter().filter(|w| !stop.contains(w)).collect();
    let sd: BTreeSet<&String> = seeds.iter().collect();
    let mut scored: Vec<((i64, i64, i64, String), &Value)> = vec![];
    for r in rs {
        if st(r, "text").is_empty() {
            continue;
        }
        let ms: Vec<String> = serde_json::from_str(r["members"].as_str().filter(|x| !x.is_empty()).unwrap_or("[]")).unwrap_or_default();
        let hit = ms.iter().collect::<BTreeSet<_>>().intersection(&sd).count() as i64;
        let mw: BTreeSet<String> = words(&format!("{} {}", st(r, "label"), ms.join(" ")), false).into_iter().collect();
        let w = q.intersection(&mw).count() as i64;
        if hit != 0 || w != 0 {
            scored.push(((-hit, -w, -iv(r, "last_turn"), st(r, "id")), r));
        }
    }
    scored.sort_by(|a, b| a.0.cmp(&b.0));
    scored.into_iter().take(limit.max(0) as usize).map(|(_, r)| json!({"id": r["id"], "kind": r["kind"], "label": r["label"], "text": r["text"]})).collect()
}

// ---------------------------------------------------------------- the index (read-only) + the summary table

fn input_of(body: &str) -> String {
    for ln in body.split('\n') {
        let cs: Vec<&str> = ln.split('|').map(str::trim).collect();
        if cs.len() >= 4 && cs[0].is_empty() && cs[1] == "player_input" {
            let v = cs[2];
            let v = v.strip_prefix('"').unwrap_or(v);
            return v.strip_suffix('"').unwrap_or(v).trim().to_string();
        }
    }
    String::new()
}

/// The index graph rows the pure functions read: {nodes, edges, looks, knows, moves {turn: the player's words}}.
pub fn load(root: &Path) -> Value {
    let _ = crate::memory::ftsindex::ensure_index(root);
    let Ok(con) = Connection::open(root.join(".cache").join("index.db")) else { return json!({"nodes": [], "edges": [], "looks": [], "knows": [], "moves": {}}) };
    let q = |sql: &str, k: usize| -> Vec<Value> {
        let Ok(mut st_) = con.prepare(sql) else { return vec![] };
        let v: Vec<Value> = st_.query_map([], |r| {
            (0..k).map(|i| Ok(match r.get_ref(i)? {
                rusqlite::types::ValueRef::Null => Value::Null,
                rusqlite::types::ValueRef::Integer(x) => json!(x),
                rusqlite::types::ValueRef::Real(x) => json!(x),
                rusqlite::types::ValueRef::Text(t) | rusqlite::types::ValueRef::Blob(t) => json!(String::from_utf8_lossy(t)),
            })).collect::<rusqlite::Result<Vec<Value>>>().map(Value::Array)
        }).and_then(|x| x.collect::<rusqlite::Result<Vec<Value>>>()).unwrap_or_default();
        v
    };
    let mut moves = Map::new();
    for r in q("SELECT turn, body FROM docs WHERE turn IS NOT NULL ORDER BY turn", 2) {
        let w = input_of(r[1].as_str().unwrap_or(""));
        if !w.is_empty() {
            moves.insert(r[0].to_string(), json!(clean_n(&w, 300)));
        }
    }
    json!({"nodes": q("SELECT id, kind, label FROM nodes ORDER BY id", 3),
           "edges": q("SELECT src, dst, type, turn FROM edges WHERE type IN ('social', 'mentions') ORDER BY id", 4),
           "looks": q("SELECT id, kind, faction, parent, label FROM looks ORDER BY id", 5),
           "knows": q("SELECT src, label, cls FROM edges WHERE type='knows' ORDER BY turn, id", 3), "moves": moves})
}

pub fn ensure_schema(c: &Connection) {
    if c.query_row("SELECT 1 FROM sqlite_master WHERE type='table' AND name='summary'", [], |_| Ok(())).is_ok() {
        return;
    }
    let cs: Vec<String> = COLS.iter().map(|x| format!("{x} {}", if INTS.contains(x) { "INTEGER" } else { "TEXT" })).collect();
    let _ = c.execute_batch(&format!("CREATE TABLE IF NOT EXISTS summary ({}, PRIMARY KEY (id))", cs.join(", ")));
    let body: Option<Vec<u8>> = c.query_row("SELECT body FROM doc WHERE path=?1", [s("doc")], |r| r.get(0)).ok();
    for r in parse_doc(&body.map(|b| String::from_utf8_lossy(&b).into_owned()).unwrap_or_default()) {
        let _ = ins(c, &r, "INSERT OR REPLACE");
    }
}

fn ins(c: &Connection, r: &Value, verb: &str) -> rusqlite::Result<usize> {
    let vals: Vec<S> = COLS.iter().map(|k| if INTS.contains(k) { S::Integer(iv(r, k)) } else { S::Text(st(r, k)) }).collect();
    c.execute(&format!("{verb} INTO summary({}) VALUES ({})", COLS.join(", "), vec!["?"; COLS.len()].join(", ")), rusqlite::params_from_iter(vals))
}

pub fn render_doc(rs: &[Value]) -> String {
    let mut out = format!("{}\n| {} |\n|{}\n", s("doc_head"), COLS.join(" | "), "---|".repeat(COLS.len()));
    let mut v: Vec<&Value> = rs.iter().collect();
    v.sort_by_key(|r| st(r, "id"));
    for r in v {
        out += &format!("| {} |\n", COLS.iter().map(|k| crate::world::lineage::cell(&r[*k])).collect::<Vec<_>>().join(" | "));
    }
    out
}

pub fn parse_doc(text: &str) -> Vec<Value> {
    let mut out = vec![];
    for line in text.split('\n') {
        let t = line.trim();
        if !(t.starts_with('|') && t.ends_with('|') && t.len() > 1) {
            continue;
        }
        let c: Vec<String> = t[1..t.len() - 1].split('|').map(|x| x.trim().to_string()).collect();
        if c.len() != COLS.len() || c.iter().zip(COLS.iter()).all(|(a, b)| a == b) || c.concat().chars().all(|ch| "-: ".contains(ch)) {
            continue;
        }
        let m: Map<String, Value> = COLS.iter().zip(c.iter()).map(|(k, x)| (k.to_string(), crate::world::lineage::uncell(x, INTS.contains(k)))).collect();
        out.push(Value::Object(m));
    }
    out
}

pub fn rows(root: &Path) -> Vec<Value> {
    let Some(sv) = crate::core::store::save_of(root) else { return vec![] };
    sv.tx(|c| {
        ensure_schema(c);
        let mut q = c.prepare(&format!("SELECT {} FROM summary ORDER BY id", COLS.join(", "))).map_err(|e| e.to_string())?;
        let v = q.query_map([], |r| {
            let mut m = Map::new();
            for (i, k) in COLS.iter().enumerate() {
                let x = if INTS.contains(k) { json!(r.get::<_, Option<i64>>(i)?.unwrap_or(0)) } else { json!(r.get::<_, Option<String>>(i)?.unwrap_or_default()) };
                m.insert(k.to_string(), x);
            }
            Ok(Value::Object(m))
        }).and_then(|x| x.collect::<Result<Vec<_>, _>>()).map_err(|e| e.to_string());
        v
    }).unwrap_or_default()
}

fn put(root: &Path, rs: &[Value]) {
    let Some(sv) = crate::core::store::save_of(root) else { return };
    let _ = sv.tx(|c| {
        ensure_schema(c);
        c.execute("DELETE FROM summary", []).map_err(|e| e.to_string())?;
        for r in rs {
            ins(c, r, "INSERT").map_err(|e| e.to_string())?;
        }
        crate::core::store::put_on(c, &s("doc"), render_doc(rs).as_bytes(), None)
    });
}

// ---------------------------------------------------------------- refresh, the idle wave's jobs, answers

fn arr(g: &Value, k: &str) -> Vec<Value> { g[k].as_array().cloned().unwrap_or_default() }

/// Re-cluster the index; new / changed clusters are dirty, vanished ones dropped. -> {clusters, dirty, gone}.
pub fn refresh(root: &Path, g: Option<&Value>) -> Value {
    if crate::core::store::save_of(root).is_none() {
        return json!({"clusters": 0, "dirty": [], "gone": []});
    }
    let loaded;
    let g = match g { Some(x) => x, None => { loaded = load(root); &loaded } };
    let cs = cluster(&arr(g, "nodes"), &arr(g, "edges"), &arr(g, "looks"));
    let old: BTreeMap<String, Value> = rows(root).into_iter().map(|r| (st(&r, "id"), r)).collect();
    let mut out = vec![];
    for c in &cs {
        let id = st(c, "id");
        let o = old.get(&id);
        let same = o.map_or(false, |o| st(o, "sig") == st(c, "sig"));
        out.push(json!({"id": id, "kind": c["kind"], "label": c["label"], "members": serde_json::to_string(&c["members"]).unwrap_or_default(),
            "sig": c["sig"], "last_turn": c["last_turn"], "turns": c["turns"].as_array().map_or(0, |a| a.len()),
            "text": o.map_or(String::new(), |o| st(o, "text")), "state": if same { st(o.unwrap(), "state") } else { "dirty".into() },
            "asked": o.map_or(String::new(), |o| st(o, "asked"))}));
    }
    put(root, &out);
    let ids: BTreeSet<String> = cs.iter().map(|c| st(c, "id")).collect();
    json!({"clusters": cs.len(), "dirty": out.iter().filter(|r| r["state"] == "dirty").map(|r| r["id"].clone()).collect::<Vec<_>>(),
           "gone": old.keys().filter(|k| !ids.contains(*k)).cloned().collect::<Vec<_>>()})
}

/// The idle wave: the freshest dirty clusters (at most `budget`), marked asked (see summaries.py jobs()).
pub fn jobs(root: &Path, budget: i64, g: Option<&Value>) -> Vec<Value> {
    if crate::core::store::save_of(root).is_none() || budget <= 0 {
        return vec![];
    }
    let loaded;
    let g = match g { Some(x) => x, None => { loaded = load(root); &loaded } };
    refresh(root, Some(g));
    let mut rs = rows(root);
    let mut pick: Vec<usize> = (0..rs.len()).filter(|&i| rs[i]["state"] == "dirty").collect();
    pick.sort_by_key(|&i| (-iv(&rs[i], "last_turn"), -iv(&rs[i], "turns"), st(&rs[i], "id")));
    pick.truncate(budget as usize);
    if pick.is_empty() {
        return vec![];
    }
    let nodes = arr(g, "nodes");
    let names: Map<String, Value> = nodes.iter().map(|x| { let l = vs(&x[2]); (vs(&x[0]), json!(if l.is_empty() { vs(&x[0]) } else { l })) }).collect();
    let names = Value::Object(names);
    let cs: BTreeMap<String, Value> = cluster(&nodes, &arr(g, "edges"), &arr(g, "looks")).into_iter().map(|c| (st(&c, "id"), c)).collect();
    let nm = |m: &str| { let x = st(&names, m); if x.is_empty() { m.to_string() } else { x } };
    let or = |v: Vec<String>, none: &str| if v.is_empty() { s(none) } else { v.iter().map(|x| format!("- {x}")).collect::<Vec<_>>().join("\n") };
    let mut out = vec![];
    for i in pick {
        let Some(c) = cs.get(&st(&rs[i], "id")) else { continue };
        let facts = facts_for(c, &arr(g, "knows"), &names);
        let mv: Vec<String> = c["turns"].as_array().into_iter().flatten().filter_map(|t| g["moves"].get(t.to_string()).and_then(|x| x.as_str()).map(String::from)).collect();
        let mv = mv[mv.len().saturating_sub(n("moves_max") as usize)..].to_vec();
        let members: Vec<String> = strs(&c["members"]).iter().take(n("members_max") as usize).map(|m| nm(m)).collect();
        let kind = st(c, "kind");
        let kw = d()["kind_words"][kind.as_str()].as_str().map(String::from).unwrap_or(kind);
        let old = st(&rs[i], "text");
        rs[i]["state"] = json!("asked");
        rs[i]["asked"] = rs[i]["sig"].clone();
        out.push(json!({"id": rs[i]["id"], "sig": rs[i]["sig"], "prompt": s("prompt"), "vars": {
            "kind": kw, "label": c["label"], "members": members.join(", "), "facts": or(facts, "facts_none"), "moves": or(mv, "moves_none"),
            "old": if old.is_empty() { s("old_none") } else { old }, "words": d()["words"]}}));
    }
    put(root, &rs);
    out
}

/// Panics until make_promptpack.py has sealed prompts/summaries/cluster.md (integration).
pub fn prompt(job: &Value) -> String { fill(crate::ai::prompts::get(&st(job, "prompt")), &job["vars"]) }

/// The answer {summary} -> stored (fresh, or still dirty when the cluster changed meanwhile). -> {id, stored, state}.
pub fn apply(root: &Path, job: &Value, ai: &Value) -> Value {
    let mut rs = rows(root);
    let id = job["id"].clone();
    let Some(i) = rs.iter().position(|r| r["id"] == id) else { return json!({"id": id, "stored": false, "state": "gone"}) };
    let text = if ai.is_object() { clean_n(ai["summary"].as_str().unwrap_or(""), n("text_max") as usize) } else { String::new() };
    if !text.is_empty() {
        rs[i]["text"] = json!(text);
    }
    let fresh = !text.is_empty() && rs[i]["sig"] == job["sig"];
    rs[i]["state"] = json!(if fresh { "fresh" } else { "dirty" });
    put(root, &rs);
    json!({"id": rs[i]["id"], "stored": !text.is_empty(), "state": rs[i]["state"]})
}

/// Recall hook (integration: for big(query) questions, add these above the turn snippets).
pub fn summaries_for(root: &Path, query: &str, seeds: Option<&[String]>, limit: Option<i64>) -> Vec<Value> {
    let own;
    let seeds = match seeds {
        Some(x) => x,
        None => { own = crate::memory::graph::extract_entities(query, &crate::memory::graph::load_aliases(root)); &own[..] }
    };
    match_(&rows(root), query, seeds, limit.unwrap_or(n("limit")))
}

/// The "World so far" block recall puts above its turn snippets / the MEMORY facts: only for big(query) and only
/// clusters that have a summary. -> [] or [head, line...].
pub fn world_lines(root: &Path, query: &str, seeds: Option<&[String]>) -> Vec<String> {
    if !big(query) {
        return vec![];
    }
    let rs = summaries_for(root, query, seeds, None);
    if rs.is_empty() {
        return vec![];
    }
    std::iter::once(s("world_head")).chain(rs.iter().map(|r| fill(&s("world_line"), r))).collect()
}

#[cfg(test)]
mod tests {
    use super::*;
    const V: &str = include_str!("../../../python/rpgtui/data/summaries_vectors.json");

    #[test]
    fn summaries_vectors() {
        let v: Value = serde_json::from_str(V).unwrap();
        let a = |c: &Value, i: usize| c[i].as_array().cloned().unwrap_or_default();
        for c in v["cluster"].as_array().unwrap() {
            assert_eq!(json!(cluster(&a(c, 0), &a(c, 1), &a(c, 2))), c[3], "{c}");
        }
        for c in v["big"].as_array().unwrap() {
            assert_eq!(json!(big(c[0].as_str().unwrap())), c[1], "{c}");
        }
        for c in v["facts_for"].as_array().unwrap() {
            assert_eq!(json!(facts_for(&c[0], &a(c, 1), &c[2])), c[3], "{c}");
        }
        for c in v["match"].as_array().unwrap() {
            assert_eq!(json!(match_(&a(c, 0), c[1].as_str().unwrap(), &strs(&c[2]), c[3].as_i64().unwrap())), c[4], "{c}");
        }
    }

    #[test]
    fn summaries_scenario() {
        let v: Value = serde_json::from_str(V).unwrap();
        let w = &v["want"];
        let g = &v["scenario"]["graph"];
        let base = std::env::temp_dir().join(format!("lb_summaries_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&base);
        let dir = base.join("vale");
        let sv = crate::core::store::Save::open(&dir).unwrap();
        let chk = |k: &str, got: Value| assert_eq!(got, w[k], "{k}");
        chk("refresh", refresh(&dir, Some(g)));
        let jb = jobs(&dir, 2, Some(g));
        chk("jobs", json!(jb));
        chk("jobs_again", json!(jobs(&dir, 2, Some(g))));
        chk("apply", apply(&dir, &jb[0], &json!({"summary": "The Iron Hand  holds | the pass."})));
        chk("apply_bad", apply(&dir, &jb[1], &json!("not json")));
        let mut g2 = g.clone();
        let e0 = g["edges"][0][1].clone();
        g2["edges"].as_array_mut().unwrap().push(json!(["turn:9", e0, "mentions", 9]));
        chk("refresh2", refresh(&dir, Some(&g2)));
        chk("for_query", json!(summaries_for(&dir, "how goes the war", Some(&Vec::<String>::new()[..]), None)));
        chk("for_seeds", json!(summaries_for(&dir, "", Some(&["npc:dorn".to_string()][..]), None)));
        chk("doc", json!(String::from_utf8(sv.get(&s("doc")).unwrap()).unwrap()));
        let rs = rows(&dir);
        sv.con().execute_batch("DROP TABLE summary").unwrap();
        chk("reimport", json!(rows(&dir) == rs));
        sv.close();
        drop(sv);
        crate::core::store::rm_tree(&base);
    }
}
