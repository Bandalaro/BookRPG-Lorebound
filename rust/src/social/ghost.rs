//! Ghost hero (docs/features/ghost-hero.md, Phase 4). The hero of an earlier run (a Hall of Fame legend in its New
//! Game+ world, or a friend's exported pack: async multiplayer) walks the new world as an NPC with its own agent and
//! FOLLOWS ITS PAST: the old story, condensed by one AI pass into BEATS on the code clock. Code fires due beats whose
//! needs hold (effects = Records ops; the ghost joins the cast when the hero is there) and checks every pending beat
//! against the live world: a contradicted need = DIVERGED (which hero act, which turn). The ghost's agent rewrites or
//! drops diverged beats in the idle wave; later beats touching their subjects are flagged for review.
//! Truth = `ghost` + `ghost_beat` in game.db, GHOST.md their .md copy. Tuning + text: python/rpgtui/data/ghost.json.
//! Twin: python rpgtui/social/ghost.py (vectors data/ghost_vectors.json); python dicts are JSON values here.
#![allow(dead_code)] // integration wires the callers (engine / screens / crew)
use crate::core::records::{self, J};
use rusqlite::{Connection, Row};
use serde_json::{json, Map, Value};
use std::path::Path;
use std::sync::OnceLock;

fn d() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/ghost.json")).expect("ghost.json"))
}

fn tiers() -> &'static Vec<(i64, String)> {
    static T: OnceLock<Vec<(i64, String)>> = OnceLock::new();
    T.get_or_init(|| {
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/trade.json")).expect("trade.json");
        v["tiers"].as_array().into_iter().flatten().map(|t| (t[0].as_i64().unwrap_or(0), t[1].as_str().unwrap_or("").to_string())).collect()
    })
}

pub(crate) fn legends_head() -> String {
    static L: OnceLock<String> = OnceLock::new();
    L.get_or_init(|| {
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/legacy.json")).expect("legacy.json");
        v["legends_head"].as_str().unwrap_or("").to_string()
    }).clone()
}

fn s(k: &str) -> String { d()[k].as_str().unwrap_or("").to_string() }
/// A ghost.json text (python `ghost.D[k]`) for the integration callers (engine / worldpack).
pub fn key(k: &str) -> String { s(k) }
fn n(k: &str) -> i64 { d()[k].as_i64().unwrap_or(0) }
fn why(k: &str) -> String { d()["why"][k].as_str().unwrap_or("").to_string() }
fn strs(v: &Value) -> Vec<String> { v.as_array().into_iter().flatten().filter_map(|x| x.as_str().map(String::from)).collect() }

const GCOLS: [&str; 6] = ["id", "name", "goal", "legend", "t0", "source"];
const BCOLS: [&str; 16] = ["id", "ord", "ghost", "at", "place", "who", "what", "public", "needs", "effects", "state", "reason",
                           "cause", "src", "fired", "seen"];
const SQL: [&str; 2] = [
    "CREATE TABLE IF NOT EXISTS ghost (id TEXT PRIMARY KEY, name TEXT, goal TEXT, legend TEXT, t0 INTEGER, source TEXT)",
    "CREATE TABLE IF NOT EXISTS ghost_beat (id TEXT PRIMARY KEY, ord INTEGER, ghost TEXT, at INTEGER, place TEXT, who TEXT, \
what TEXT, public INTEGER, needs TEXT, effects TEXT, state TEXT, reason TEXT, cause TEXT, src TEXT, fired INTEGER, seen INTEGER)",
];

fn hero() -> String { s("hero") }

// ---------------------------------------------------------------- small helpers

/// python `_txt(str, n)`: whitespace collapsed, '|' -> '/', at most n characters.
fn clean_n(raw: &str, max: usize) -> String {
    let one = raw.split_whitespace().collect::<Vec<_>>().join(" ").replace('|', "/");
    one.chars().take(max).collect::<String>().trim().to_string()
}

fn clean(raw: &str) -> String { clean_n(raw, n("text_max") as usize) }

/// python `_txt(v)`: strings only (anything else = "").
fn txt(v: &Value) -> String { v.as_str().map(clean).unwrap_or_default() }

/// python str(v) of a JSON value.
fn pystr(v: &Value) -> String { records::py_str(&J::from(v)) }

/// python re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
pub(crate) fn slug(raw: &str) -> String {
    let (mut id, mut gap) = (String::new(), false);
    for ch in raw.to_lowercase().chars() {
        if ch.is_ascii_lowercase() || ch.is_ascii_digit() {
            id.push(ch);
            gap = false;
        } else if !gap {
            id.push('-');
            gap = true;
        }
    }
    id.trim_matches('-').to_string()
}

/// python json.dumps(v, ensure_ascii=False, sort_keys=True, separators=(",", ":")) (serde_json maps are sorted).
fn js(v: &Value) -> String { serde_json::to_string(v).unwrap_or_default() }

fn fill(t: &str, v: &[(&str, String)]) -> String {
    v.iter().fold(t.to_string(), |acc, (k, x)| acc.replace(&format!("{{{k}}}"), x))
}

fn read(root: &Path, rel: &str) -> String {
    let p = root.join(rel);
    if crate::core::store::is_file(&p) {
        crate::core::store::read(&p).map(|b| String::from_utf8_lossy(&b).into_owned()).unwrap_or_default()
    } else {
        String::new()
    }
}

fn int(v: &Value) -> Option<i64> { if v.is_boolean() { None } else { v.as_i64() } }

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

fn st(v: &Value, k: &str) -> String { v[k].as_str().unwrap_or("").to_string() }

/// AI JSON made safe for a table cell: every string one clean line (no '|'), other scalars kept.
fn tree(v: &Value) -> Value {
    match v {
        Value::Object(o) => Value::Object(o.iter().map(|(k, x)| (k.clone(), tree(x))).collect()),
        Value::Array(a) => Value::Array(a.iter().map(tree).collect()),
        Value::String(x) => Value::String(clean(x)),
        x => x.clone(),
    }
}

/// `| k | v |` rows -> {k: v} ('-' = empty), first wins.
pub fn table(text: &str) -> Map<String, Value> {
    let mut out = Map::new();
    for line in text.split('\n') {
        let c: Vec<String> = line.trim().trim_matches('|').split('|').map(|x| x.trim().to_string()).collect();
        if line.starts_with('|') && c.len() == 2 && c[0] != "field" && !c[0].is_empty() && !c[0].starts_with('-') && !out.contains_key(&c[0]) {
            out.insert(c[0].clone(), json!(if c[1] == "-" { "" } else { c[1].as_str() }));
        }
    }
    out
}

fn tget(t: &Map<String, Value>, k: &str) -> String { t.get(k).and_then(|v| v.as_str()).unwrap_or("").to_string() }

/// The first `| key | value |` row or `key: value` line of a card whose key is one of keys.
fn card_get(card: &str, keys: &[String]) -> String {
    for line in card.split('\n') {
        let t = line.trim();
        if t.starts_with('|') {
            let c = records::cells(t);
            if c.len() >= 2 && keys.contains(&c[0].to_lowercase()) {
                return c[1].clone();
            }
        } else if let Some((k, v)) = t.split_once(':') {
            if keys.contains(&k.trim().to_lowercase()) {
                return v.trim().to_string();
            }
        }
    }
    String::new()
}

/// The '## ' section whose heading line is exactly `head` (heading included), "" if none.
pub(crate) fn section(text: &str, head: &str) -> String {
    let (mut out, mut on) = (Vec::new(), false);
    for line in text.split('\n') {
        if line.starts_with("## ") {
            if on {
                break;
            }
            on = line.trim() == head;
        }
        if on {
            out.push(line);
        }
    }
    out.join("\n").trim_matches('\n').to_string()
}

pub(crate) fn gs(gid: &str) -> String { gid.split_once(':').map_or(gid, |(_, b)| b).to_string() }

fn beat_ref(gid: &str, x: &Value) -> String {
    let x = txt(x);
    let pre = format!("{}-", gs(gid));
    if x.starts_with(&pre) { x } else if slug(&x).is_empty() { String::new() } else { format!("{pre}{}", slug(&x)) }
}

fn is_sep(line: &str) -> bool {
    let t = line.trim();
    t.starts_with('|') && t.replace('|', "").trim().chars().all(|c| "-: ".contains(c)) && t.contains('-')
}

fn digits(x: &str) -> bool { !x.is_empty() && x.chars().all(|c| c.is_ascii_digit()) }

fn sint(x: &str) -> Option<i64> { if digits(x.trim_start_matches('-')) { x.parse().ok() } else { None } }

/// `[Tt]?(\d+)\.md` -> the number.
fn turn_file(name: &str) -> Option<i64> {
    let t = name.strip_suffix(".md")?;
    let t = t.strip_prefix(['T', 't']).unwrap_or(t);
    if digits(t) { t.parse().ok() } else { None }
}

// ---------------------------------------------------------------- the tables + GHOST.md

fn sqlv(v: &Value) -> rusqlite::types::Value {
    use rusqlite::types::Value as S;
    match v {
        Value::Null => S::Null,
        Value::Bool(b) => S::Integer(*b as i64),
        Value::Number(x) => x.as_i64().map_or(S::Null, S::Integer),
        Value::String(x) => S::Text(x.clone()),
        x => S::Text(js(x)),
    }
}

/// Create the ghost tables; a save without them (new, or just imported from .md) fills them from GHOST.md.
pub fn ensure_schema(c: &Connection) {
    if c.query_row("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ghost_beat'", [], |_| Ok(())).is_ok() {
        return;
    }
    for q in SQL {
        let _ = c.execute_batch(q);
    }
    let body: Option<Vec<u8>> = c.query_row("SELECT body FROM doc WHERE path=?1", [s("doc")], |r| r.get(0)).ok();
    let body = body.map(|b| String::from_utf8_lossy(&b).into_owned()).unwrap_or_default();
    use rusqlite::types::Value as S;
    let num = |x: &str| sint(x).map_or(S::Null, S::Integer);
    for line in body.split('\n') {
        if !line.starts_with('|') {
            continue;
        }
        let cs: Vec<String> = line.trim().trim_matches('|').split('|').map(|x| x.trim().to_string()).collect();
        let t = |x: &String| S::Text(x.clone());
        if cs.len() == GCOLS.len() && sint(&cs[4]).is_some() {
            let row = vec![t(&cs[0]), t(&cs[1]), t(&cs[2]), t(&cs[3]), num(&cs[4]), t(&cs[5])];
            let _ = c.execute(&format!("INSERT OR REPLACE INTO ghost({}) VALUES (?,?,?,?,?,?)", GCOLS.join(", ")), rusqlite::params_from_iter(row));
        } else if cs.len() == BCOLS.len() && digits(&cs[1]) && sint(&cs[3]).is_some() {
            let z = |x: &str| match num(x) { S::Null => S::Integer(0), v => v };
            let mut row = vec![t(&cs[0]), num(&cs[1]), t(&cs[2]), num(&cs[3])];
            row.extend(cs[4..7].iter().map(t));
            row.push(z(&cs[7]));
            row.extend(cs[8..14].iter().map(t));
            row.push(num(&cs[14]));
            row.push(z(&cs[15]));
            let _ = c.execute(&format!("INSERT OR REPLACE INTO ghost_beat({}) VALUES ({})", BCOLS.join(", "), vec!["?"; 16].join(",")),
                              rusqlite::params_from_iter(row));
        }
    }
}

fn rows_text(c: &Connection, sql: &str, ncol: usize) -> crate::core::store::Res<String> {
    let mut q = c.prepare(sql).map_err(|e| e.to_string())?;
    let lines: Vec<String> = q.query_map([], |r| {
        (0..ncol).map(|i| Ok(match r.get_ref(i)? {
            rusqlite::types::ValueRef::Null => String::new(),
            rusqlite::types::ValueRef::Integer(x) => x.to_string(),
            rusqlite::types::ValueRef::Real(x) => x.to_string(),
            rusqlite::types::ValueRef::Text(t) | rusqlite::types::ValueRef::Blob(t) => String::from_utf8_lossy(t).into_owned(),
        })).collect::<rusqlite::Result<Vec<String>>>().map(|cs| format!("| {} |\n", cs.join(" | ")))
    }).and_then(|x| x.collect()).map_err(|e| e.to_string())?;
    Ok(lines.concat())
}

/// Rewrite GHOST.md from the tables (inside the caller's transaction).
fn save_doc_on(c: &Connection) -> crate::core::store::Res<()> {
    let g = rows_text(c, &format!("SELECT {} FROM ghost ORDER BY t0, id", GCOLS.join(", ")), GCOLS.len())?;
    let b = rows_text(c, &format!("SELECT {} FROM ghost_beat ORDER BY ghost, ord", BCOLS.join(", ")), BCOLS.len())?;
    crate::core::store::put_on(c, &s("doc"), format!("{}{g}{}{b}", s("doc_head"), s("beats_head")).as_bytes(), None)
}

fn b_of(r: &Row) -> rusqlite::Result<Value> {
    let t = |i: usize| r.get::<_, Option<String>>(i).map(|x| x.unwrap_or_default());
    let i = |k: usize| r.get::<_, Option<i64>>(k);
    let arr = |x: String| serde_json::from_str::<Value>(if x.is_empty() { "[]" } else { &x }).unwrap_or(json!([]));
    Ok(json!({"id": t(0)?, "ord": i(1)?.unwrap_or(0), "ghost": t(2)?, "at": i(3)?.unwrap_or(0), "place": t(4)?, "who": arr(t(5)?),
              "what": t(6)?, "public": i(7)?.unwrap_or(0) != 0, "needs": arr(t(8)?), "effects": arr(t(9)?), "state": t(10)?,
              "reason": t(11)?, "cause": t(12)?, "src": t(13)?, "fired": i(14)?, "seen": i(15)?.unwrap_or(0) != 0}))
}

fn query(root: &Path, sql: &str, args: &[&dyn rusqlite::ToSql], f: fn(&Row) -> rusqlite::Result<Value>) -> Vec<Value> {
    let Some(sv) = crate::core::store::save_of(root) else { return vec![] };
    sv.tx(|c| {
        ensure_schema(c);
        let mut q = c.prepare(sql).map_err(|e| e.to_string())?;
        let v = q.query_map(args, f).and_then(|x| x.collect::<Result<Vec<_>, _>>()).map_err(|e| e.to_string());
        v
    }).unwrap_or_default()
}

fn g_of(r: &Row) -> rusqlite::Result<Value> {
    let t = |i: usize| r.get::<_, Option<String>>(i).map(|x| x.unwrap_or_default());
    Ok(json!({"id": t(0)?, "name": t(1)?, "goal": t(2)?, "legend": t(3)?, "t0": r.get::<_, Option<i64>>(4)?, "source": t(5)?}))
}

/// Every ghost hero of this world: {id, name, goal, legend, t0, source}.
pub fn ghosts(root: &Path) -> Vec<Value> {
    query(root, &format!("SELECT {} FROM ghost ORDER BY t0, id", GCOLS.join(", ")), &[], g_of)
}

pub fn ghost(root: &Path, gid: &str) -> Option<Value> {
    ghosts(root).into_iter().find(|g| g["id"] == gid)
}

/// A ghost's beats (all ghosts' when gid is None), in time order.
pub fn beats(root: &Path, gid: Option<&str>) -> Vec<Value> {
    match gid {
        Some(g) => query(root, &format!("SELECT {} FROM ghost_beat WHERE ghost=?1 ORDER BY at, ord", BCOLS.join(", ")), &[&g], b_of),
        None => query(root, &format!("SELECT {} FROM ghost_beat ORDER BY at, ord", BCOLS.join(", ")), &[], b_of),
    }
}

fn set(root: &Path, bid: &str, kv: &[(&str, Value)]) {
    if let Some(sv) = crate::core::store::save_of(root) {
        let _ = sv.tx(|c| {
            for (k, x) in kv {
                c.execute(&format!("UPDATE ghost_beat SET {k}=?1 WHERE id=?2"), rusqlite::params![sqlv(x), bid]).map_err(|e| e.to_string())?;
            }
            save_doc_on(c)
        });
    }
}

fn insert(root: &Path, bs: &mut [Value]) {
    let Some(sv) = crate::core::store::save_of(root) else { return };
    let _ = sv.tx(|c| {
        ensure_schema(c);
        let o: i64 = c.query_row("SELECT COALESCE(MAX(ord), -1) + 1 FROM ghost_beat", [], |r| r.get(0)).map_err(|e| e.to_string())?;
        for (i, b) in bs.iter_mut().enumerate() {
            b["ord"] = json!(o + i as i64);
            let row: Vec<rusqlite::types::Value> = BCOLS.iter().map(|k| sqlv(&b[*k])).collect();
            c.execute(&format!("INSERT INTO ghost_beat({}) VALUES ({})", BCOLS.join(", "), vec!["?"; 16].join(",")),
                      rusqlite::params_from_iter(row)).map_err(|e| e.to_string())?;
        }
        save_doc_on(c)
    });
}

// ---------------------------------------------------------------- the world's refs + the live world

/// What a beat may name: places [[id, name]], npcs (card ids, office holders, routines, ghosts), quests, factions.
pub fn refs(root: &Path, gid: &str) -> Value {
    let mut out = json!({"places": [], "npcs": [], "quests": [], "factions": [], "ghost": gid});
    let Some(sv) = crate::core::store::save_of(root) else { return out };
    let got = sv.tx(|c| {
        ensure_schema(c);
        crate::social::trade::ensure_schema(c);
        let col = |sql: &str, k: usize| -> crate::core::store::Res<Vec<Vec<String>>> {
            let mut q = c.prepare(sql).map_err(|e| e.to_string())?;
            let v = q.query_map([], |r| (0..k).map(|i| r.get::<_, Option<String>>(i).map(|x| x.unwrap_or_default())).collect::<rusqlite::Result<Vec<String>>>())
                .and_then(|x| x.collect::<Result<Vec<_>, _>>()).map_err(|e| e.to_string());
            v
        };
        Ok((col("SELECT id, name FROM place ORDER BY ord, id", 2)?,
            col("SELECT npc FROM office UNION SELECT npc FROM routine UNION SELECT id FROM ghost", 1)?,
            col("SELECT name FROM standing ORDER BY name", 1)?))
    });
    let Ok((places, npcs, factions)) = got else { return out };
    let mut ids: Vec<String> = npcs.into_iter().map(|r| r[0].trim().to_lowercase()).collect();
    ids.extend(crate::social::crew::cards(root).into_iter().map(|(k, _)| k.trim().to_lowercase()));
    ids.retain(|x| !x.is_empty());
    ids.sort();
    ids.dedup();
    out["places"] = json!(places);
    out["npcs"] = json!(ids);
    out["factions"] = json!(factions.into_iter().map(|r| r[0].clone()).collect::<Vec<_>>());
    out["quests"] = json!(crate::world::quests::log(root).iter().map(|q| q["id"].clone()).collect::<Vec<_>>());
    out
}

fn place_of(rf: &Value, key: &Value) -> String {
    let k = txt(key);
    if k.is_empty() {
        return String::new();
    }
    let ps = rf["places"].as_array().cloned().unwrap_or_default();
    ps.iter().find(|p| p[0].as_str() == Some(k.as_str()))
        .or_else(|| ps.iter().find(|p| p[1].as_str().unwrap_or("").to_lowercase() == k.to_lowercase()))
        .and_then(|p| p[0].as_str()).unwrap_or("").to_string()
}

fn resolve(sv: &crate::core::store::Save, x: &str) -> String {
    let f = crate::world::world::find(sv, x);
    if f.is_empty() { x.trim().to_lowercase() } else { f }
}

fn state(root: &Path) -> Vec<(String, String)> { records::state_map_text(&read(root, "STATE.md")) }

fn sget(m: &[(String, String)], k: &str) -> String { m.iter().find(|(x, _)| x == k).map(|(_, v)| v.clone()).unwrap_or_default() }

/// The hero's place id and its parents up to (and including) the first settlement: 'here' for a beat.
pub fn here_chain(root: &Path) -> Vec<String> {
    let Some(sv) = crate::core::store::save_of(root) else { return vec![] };
    let pid = crate::world::world::find(&sv, &crate::world::world::here(&sget(&state(root), "position")));
    let mut out: Vec<String> = vec![];
    let mut cur = if pid.is_empty() { None } else { crate::world::world::place(&sv, &pid) };
    while let Some(p) = cur {
        if out.contains(&p.id) {
            break;
        }
        out.push(p.id.clone());
        if p.level == "settlement" {
            return out;
        }
        cur = if p.parent.is_empty() { None } else { crate::world::world::place(&sv, &p.parent) };
    }
    out.truncate(1);
    out
}

/// The world as the needs see it (see ghost.py live()).
pub fn live(root: &Path) -> Value {
    let hk: Vec<String> = read(root, "KNOWLEDGE.md").split('\n').filter(|l| l.contains(&hero())).map(|l| l.to_lowercase()).collect();
    let mut out = json!({"items": [], "dead": [], "where": {}, "places": {}, "standing": {}, "quests": {}, "beats": {}, "succ": {},
                         "here": here_chain(root), "trust": trusts(root), "hero_knows": hk.join(" ")});
    let ch = read(root, "CHARACTER.md");
    if let Some(t) = records::tables(&ch).into_iter().find(|t| t.head.iter().any(|h| h == "item")) {
        let lines: Vec<&str> = ch.split('\n').collect();
        let col = t.col("item").unwrap_or(0);
        let mut items: Vec<String> = t.rows.iter().filter_map(|&i| records::cells(lines[i]).get(col).cloned())
            .filter(|x| !x.is_empty()).map(|x| x.to_lowercase()).collect();
        items.sort();
        items.dedup();
        out["items"] = json!(items);
    }
    let mut cards = crate::social::crew::cards(root);
    cards.sort();
    let (dw, lk, wk) = (strs(&d()["dead_words"]), strs(&d()["life_keys"]), strs(&d()["where_keys"]));
    let dead: Vec<String> = cards.iter().filter(|(_, c)| {
        let w: String = card_get(c, &lk).split_whitespace().collect::<Vec<_>>().join(" ").to_lowercase()
            .chars().take_while(|x| x.is_ascii_lowercase()).collect();
        !w.is_empty() && dw.contains(&w)
    }).map(|(k, _)| k.clone()).collect();
    out["dead"] = json!(dead);
    let Some(sv) = crate::core::store::save_of(root) else { return out };
    let mut wh: Map<String, Value> = Map::new();
    let mut add = |k: String, v: String| {
        let e = wh.entry(k).or_insert_with(|| json!([]));
        if let Some(a) = e.as_array_mut() {
            a.push(json!(v));
        }
    };
    for (nid, card) in &cards {
        let loc = card_get(card, &wk);
        if !loc.is_empty() {
            add(nid.clone(), resolve(&sv, &loc));
        }
    }
    for r in crate::world::almanac::routines(root, None) {
        let (np, pl) = (st(&r, "npc"), st(&r, "place"));
        if !np.is_empty() && !pl.is_empty() {
            add(np.to_lowercase(), resolve(&sv, &pl));
        }
    }
    out["where"] = Value::Object(wh);
    let got = sv.tx(|c| {
        crate::social::trade::ensure_schema(c);
        let mut q = c.prepare("SELECT id, ruler_npc, state FROM place").map_err(|e| e.to_string())?;
        let places: Vec<(String, String, String)> = q.query_map([], |r| {
            let g = |i: usize| r.get::<_, Option<String>>(i).map(|x| x.unwrap_or_default());
            Ok((g(0)?, g(1)?, g(2)?))
        }).and_then(|x| x.collect::<Result<Vec<_>, _>>()).map_err(|e| e.to_string())?;
        let mut q = c.prepare("SELECT key, value FROM standing").map_err(|e| e.to_string())?;
        let stand: Vec<(String, i64)> = q.query_map([], |r| Ok((r.get::<_, Option<String>>(0)?.unwrap_or_default(), r.get::<_, Option<i64>>(1)?.unwrap_or(0))))
            .and_then(|x| x.collect::<Result<Vec<_>, _>>()).map_err(|e| e.to_string())?;
        Ok((places, stand))
    });
    if let Ok((places, stand)) = got {
        out["places"] = Value::Object(places.into_iter().map(|(a, b, c)| (a, json!({"ruler": b.to_lowercase(), "state": c.to_lowercase()}))).collect());
        out["standing"] = Value::Object(stand.into_iter().map(|(a, b)| (a, json!(b))).collect());
    }
    out["quests"] = Value::Object(crate::world::quests::log(root).into_iter().map(|q| (st(&q, "id"), q["state"].clone())).collect());
    for b in beats(root, None) {
        out["beats"][st(&b, "id")] = b["state"].clone();
        if !st(&b, "src").is_empty() {
            out["succ"][st(&b, "src")] = b["id"].clone();
        }
    }
    out
}

/// RELATIONSHIPS.md trust "a|b" -> 0-100 (the last row wins). ponytail: the same walk as ripple::trust (one pair there).
fn trusts(root: &Path) -> Value {
    let text = read(root, "RELATIONSHIPS.md");
    let lines: Vec<&str> = text.split('\n').collect();
    let mut out = Map::new();
    for tb in records::tables(&text) {
        let (Some(si), Some(ti), Some(ri)) = (tb.col("source"), tb.col("target"), tb.col("trust")) else { continue };
        for &r in &tb.rows {
            let mut c = records::cells(lines[r]);
            c.resize(c.len() + tb.head.len(), String::new());
            if let Some(v) = records::num(Some(&c[ri])) {
                out.insert(format!("{}|{}", c[si].to_lowercase(), c[ti].to_lowercase()),
                           json!(if v <= 1.0 { (v * 100.0 + 0.5) as i64 } else { v as i64 }));
            }
        }
    }
    Value::Object(out)
}

// ---------------------------------------------------------------- a beat: validation + its needs

fn has(n: &Value, k: &str) -> bool { n.get(k).is_some() }

fn lower_txt(v: &Value) -> String { txt(v).to_lowercase() }

/// One AI precondition -> its stored form (also a valid input).
pub(crate) fn need(rf: &Value, nd: &Value, known: &[String]) -> Result<Value, String> {
    let gid = st(rf, "ghost");
    if !nd.is_object() {
        return Err("an object".into());
    }
    let mut npcs = strs(&rf["npcs"]);
    npcs.push(gid.clone());
    if has(nd, "beat") {
        let x = beat_ref(&gid, &nd["beat"]);
        return if known.contains(&x) { Ok(json!({"kind": "beat", "beat": x})) } else { Err(format!("beat '{x}' is not an earlier beat")) };
    }
    if has(nd, "relation") || nd["kind"] == "relation" {
        // the ghost's own ties: an ally still loyal, a rival still hostile (trust 0-100); stored form {a, b} too
        let pair = if has(nd, "relation") { nd["relation"].clone() } else { json!([nd["a"], nd["b"]]) };
        let ab: Vec<String> = match pair.as_array() {
            Some(a) if a.len() == 2 => a.iter().map(lower_txt).collect(),
            _ => vec![String::new(), String::new()],
        };
        let (lo, hi) = (nd.get("min").map_or(Some(0), int), nd.get("max").map_or(Some(100), int));
        if !ab.iter().all(|x| npcs.contains(x) || *x == hero()) || ab[0] == ab[1] {
            return Err("relation: two different npcs (or the ghost / the hero)".into());
        }
        return match (lo, hi) {
            (Some(a), Some(b)) if 0 <= a && a <= b && b <= 100 => Ok(json!({"kind": "relation", "a": ab[0], "b": ab[1], "min": a, "max": b})),
            _ => Err("relation: min <= max, whole numbers 0-100".into()),
        };
    }
    if has(nd, "secret") {
        // something only the ghost knows: broken once the hero knows it
        let x = txt(&nd["secret"]);
        return if x.is_empty() { Err("secret: a few words".into()) } else { Ok(json!({"kind": "secret", "secret": x})) };
    }
    if has(nd, "npc") {
        let nid = lower_txt(&nd["npc"]);
        if !npcs.contains(&nid) {
            return Err(format!("npc '{nid}' is not an NPC of this world"));
        }
        if has(nd, "at") {
            let pid = place_of(rf, &nd["at"]);
            return if pid.is_empty() { Err(format!("at '{}': no such place", clean(&pystr(&nd["at"])))) } else {
                Ok(json!({"kind": "at", "npc": nid, "at": pid}))
            };
        }
        return match nd.get("alive") {
            None => Ok(json!({"kind": "alive", "npc": nid, "alive": true})),
            Some(Value::Bool(b)) => Ok(json!({"kind": "alive", "npc": nid, "alive": b})),
            _ => Err("alive: true/false".into()),
        };
    }
    if has(nd, "item") {
        let name = txt(&nd["item"]);
        let ow = lower_txt(&nd["owner"]);
        let owner = if ow == hero() || npcs.contains(&ow) { ow } else { "world".into() }; // the ghost's own blade, an npc's, or loose
        return if name.is_empty() { Err("item: a name".into()) } else { Ok(json!({"kind": "item", "item": name, "owner": owner})) };
    }
    if has(nd, "faction") {
        let key = lower_txt(&nd["faction"]);
        if key.is_empty() {
            return Err("faction: a name".into());
        }
        let ts = tiers();
        let (lo, hi) = if has(nd, "tier") {
            let Some(i) = ts.iter().position(|(_, nm)| nd["tier"].as_str() == Some(nm.as_str())) else {
                return Err(format!("tier: one of {}", ts.iter().map(|t| t.1.as_str()).collect::<Vec<_>>().join(", ")));
            };
            (ts[i].0, if i + 1 < ts.len() { ts[i + 1].0 - 1 } else { n("faction_max") })
        } else {
            let lo = nd.get("min").map_or(Some(n("faction_min")), int);
            let hi = nd.get("max").map_or(Some(n("faction_max")), int);
            match (lo, hi) {
                (Some(a), Some(b)) if a <= b => (a, b),
                _ => return Err("faction: min <= max, whole numbers (or a tier)".into()),
            }
        };
        return Ok(json!({"kind": "faction", "faction": key, "min": lo, "max": hi}));
    }
    if has(nd, "place") {
        let pid = place_of(rf, &nd["place"]);
        let (ruler, stt) = (lower_txt(&nd["ruler"]), lower_txt(&nd["state"]));
        if pid.is_empty() {
            return Err(format!("place '{}': no such place", clean(&pystr(&nd["place"]))));
        }
        return if ruler.is_empty() && stt.is_empty() { Err("place: needs a ruler or a state".into()) } else {
            Ok(json!({"kind": "place", "place": pid, "ruler": ruler, "state": stt}))
        };
    }
    if has(nd, "quest") {
        let qid = txt(&nd["quest"]);
        let sts: Vec<String> = match &nd["state"] {
            Value::String(x) => vec![x.clone()],
            Value::Array(a) => a.iter().filter_map(|x| x.as_str().map(String::from)).collect(),
            _ => vec![],
        }.into_iter().map(|x| clean(&x)).filter(|x| !x.is_empty()).map(|x| x.to_lowercase()).collect();
        if !strs(&rf["quests"]).contains(&qid) {
            return Err(format!("quest '{qid}' is not in the quest log"));
        }
        return if sts.is_empty() { Err("quest: a state (or a list)".into()) } else { Ok(json!({"kind": "quest", "quest": qid, "state": sts})) };
    }
    Err("one of npc / item / faction / place / quest / beat / relation / secret".into())
}

fn effect(rf: &Value, e: &Value) -> Result<Value, String> {
    if !e.is_object() {
        return Err("an object".into());
    }
    let ops = strs(&d()["effect_ops"]);
    let op = e["op"].as_str().unwrap_or("");
    if !e["op"].is_string() || !ops.iter().any(|x| x == op) {
        return Err(format!("op must be one of {}", ops.join(", ")));
    }
    if op == "npc" {
        let nid = lower_txt(&e["npc"]);
        if !strs(&rf["npcs"]).contains(&nid) {
            return Err(format!("npc '{nid}' is not an NPC of this world"));
        }
        let Some(m) = e["set"].as_object().filter(|m| !m.is_empty() && m.values().all(|v| v.is_string())) else {
            return Err("set: {field: text}".into());
        };
        let set: Map<String, Value> = m.iter().map(|(k, v)| (clean(k).to_lowercase(), json!(txt(v)))).collect();
        return Ok(json!({"op": "npc", "npc": nid, "set": set}));
    }
    let raw = e.get("file").filter(|v| !falsy(v)).map(pystr).unwrap_or_default();
    let f = raw.replace('\\', "/").trim().trim_start_matches('/').to_lowercase();
    if strs(&d()["effect_deny"]).contains(&f) || f.starts_with(&(s("story_dir").to_lowercase() + "/")) {
        return Err(format!("{} is not the ghost's to write", pystr(e.get("file").unwrap_or(&Value::Null))));
    }
    Ok(tree(e))
}

/// Pure: an AI beat {id, day, hour?, where, who?, what, public?, needs?, effects?} -> (stored beat or null, errors).
pub fn validate(rf: &Value, b: &Value, t0: i64, day_min: i64, known: &[String]) -> (Value, Vec<String>) {
    if !b.is_object() {
        return (Value::Null, vec!["beat: needs a JSON object".into()]);
    }
    let (mut errs, gid) = (Vec::<String>::new(), st(rf, "ghost"));
    let bs = slug(&txt(&b["id"]));
    if bs.is_empty() {
        errs.push("id: required".into());
    }
    let day = int(&b["day"]);
    let hour = match b.get("hour") { None => Some(n("hour_default")), Some(v) => int(v) };
    if day.map_or(true, |x| x < 0) {
        errs.push("day: whole days after the start (0 = the first day)".into());
    }
    if hour.map_or(true, |h| !(0..=23).contains(&h)) {
        errs.push("hour: 0-23".into());
    }
    let wh = place_of(rf, &b["where"]);
    if wh.is_empty() {
        errs.push(format!("where: '{}' is not a place of this world", clean(&pystr(b.get("where").unwrap_or(&Value::Null)))));
    }
    let npcs = strs(&rf["npcs"]);
    let who: Vec<String> = match &b["who"] {
        x if falsy(x) => vec![],
        Value::Array(a) => a.iter().filter(|w| w.is_string()).map(lower_txt).collect(),
        _ => {
            errs.push("who: a list of npc ids".into());
            vec![]
        }
    };
    for w in &who {
        if !npcs.contains(w) && *w != gid {
            errs.push(format!("who: '{w}' is not an NPC of this world"));
        }
    }
    let what = txt(&b["what"]);
    if what.is_empty() {
        errs.push("what: required".into());
    }
    let mut lists: Vec<Vec<Value>> = vec![];
    for key in ["needs", "effects"] {
        let cap = n(&format!("{key}_max")) as usize;
        let v = match &b[key] {
            x if falsy(x) => vec![],
            Value::Array(a) if a.len() <= cap => a.clone(),
            _ => {
                errs.push(format!("{key}: a list of at most {cap}"));
                vec![]
            }
        };
        let mut got = vec![];
        for (i, x) in v.iter().enumerate() {
            match if key == "needs" { need(rf, x, known) } else { effect(rf, x) } {
                Ok(y) => got.push(y),
                Err(e) => errs.push(format!("{key}[{}]: {e}", i + 1)),
            }
        }
        lists.push(got);
    }
    if !errs.is_empty() {
        return (Value::Null, errs);
    }
    let who: Vec<String> = who.into_iter().take(n("who_max") as usize).collect();
    (json!({"id": format!("{}-{bs}", gs(&gid)), "ord": 0, "ghost": gid, "at": t0 + day.unwrap_or(0) * day_min + hour.unwrap_or(0) * 60,
            "place": wh, "who": who, "what": what, "public": b["public"] == true, "needs": lists[0], "effects": lists[1],
            "state": "pending", "reason": "", "cause": "", "src": "", "fired": null, "seen": false}), vec![])
}

/// What a need is about (for the hero's-cause search and the effect -> precondition links).
pub fn subjects(nd: &Value) -> Vec<String> {
    match nd["kind"].as_str().unwrap_or("") {
        "alive" | "at" => vec![st(nd, "npc")],
        "item" => vec![st(nd, "item")],
        "faction" => vec![st(nd, "faction")],
        "place" => vec![st(nd, "place"), st(nd, "ruler")],
        "quest" => vec![st(nd, "quest")],
        "relation" => vec![st(nd, "a"), st(nd, "b")],
        _ => vec![],
    }
}

fn beat_state(lv: &Value, x: &str) -> String {
    let (mut x, mut seen) = (x.to_string(), vec![]);
    while lv["beats"][x.as_str()] == "rewritten" && lv["succ"].get(&x).is_some() && !seen.contains(&x) {
        seen.push(x.clone());
        x = st(&lv["succ"], &x);
    }
    lv["beats"][x.as_str()].as_str().unwrap_or("dropped").to_string()
}

fn has_str(v: &Value, x: &str) -> bool { v.as_array().map_or(false, |a| a.iter().any(|y| y.as_str() == Some(x))) }

/// Pure: "" = the need holds, "wait" = not yet (an earlier beat pending), else why it is broken (see ghost.py).
pub fn broken(nd: &Value, lv: &Value, due: bool) -> String {
    let k = nd["kind"].as_str().unwrap_or("");
    let npc = st(nd, "npc");
    let alive = nd["alive"].as_bool().unwrap_or(true);
    if matches!(k, "alive" | "at") && alive && has_str(&lv["dead"], &npc) {
        return fill(&why("npc_dead"), &[("npc", npc)]);
    }
    let item = st(nd, "item");
    if k == "item" && st(nd, "owner") != hero() && has_str(&lv["items"], &item.to_lowercase()) {
        return fill(&why("item_taken"), &[("item", item)]);
    }
    if k == "secret" {
        let x = st(nd, "secret");
        if lv["hero_knows"].as_str().unwrap_or("").contains(&x.to_lowercase()) {
            return fill(&why("secret_out"), &[("secret", x)]);
        }
    }
    if k == "beat" {
        let b = st(nd, "beat");
        return match beat_state(lv, &b).as_str() {
            "done" => String::new(),
            "dropped" => fill(&why("beat_gone"), &[("beat", b)]),
            _ => "wait".into(),
        };
    }
    if !due {
        return String::new();
    }
    if k == "alive" && !alive && !has_str(&lv["dead"], &npc) {
        return fill(&why("npc_alive"), &[("npc", npc)]);
    }
    if k == "at" {
        let w = &lv["where"][npc.as_str()];
        if w.as_array().map_or(false, |a| !a.is_empty()) && !has_str(w, &st(nd, "at")) {
            return fill(&why("npc_moved"), &[("npc", npc), ("place", st(nd, "at"))]);
        }
    }
    if k == "item" && st(nd, "owner") == hero() && !has_str(&lv["items"], &item.to_lowercase()) {
        return fill(&why("item_lost"), &[("item", item)]);
    }
    if k == "faction" {
        let f = st(nd, "faction");
        let v = lv["standing"][f.as_str()].as_i64().unwrap_or(0);
        let (lo, hi) = (nd["min"].as_i64().unwrap_or(0), nd["max"].as_i64().unwrap_or(0));
        if v < lo || v > hi {
            return fill(&why("faction"), &[("faction", f), ("value", v.to_string()), ("min", lo.to_string()), ("max", hi.to_string())]);
        }
    }
    if k == "place" {
        let p = &lv["places"][st(nd, "place").as_str()];
        let (have_r, have_s) = (st(p, "ruler"), st(p, "state"));
        let (want_r, want_s) = (st(nd, "ruler"), st(nd, "state"));
        if !want_r.is_empty() && have_r != want_r {
            return fill(&why("ruler"), &[("place", st(nd, "place")), ("have", if have_r.is_empty() { "no one".into() } else { have_r }), ("want", want_r)]);
        }
        if !want_s.is_empty() && have_s != want_s {
            return fill(&why("place_state"), &[("place", st(nd, "place")), ("have", if have_s.is_empty() { "-".into() } else { have_s }), ("want", want_s)]);
        }
    }
    if k == "relation" {
        if let Some(t) = lv["trust"][format!("{}|{}", st(nd, "a"), st(nd, "b")).as_str()].as_i64() {
            let (lo, hi) = (nd["min"].as_i64().unwrap_or(0), nd["max"].as_i64().unwrap_or(100));
            if t < lo || t > hi {
                return fill(&why("relation"), &[("a", st(nd, "a")), ("b", st(nd, "b")), ("have", t.to_string()), ("min", lo.to_string()),
                                                 ("max", hi.to_string())]);
            }
        }
    }
    if k == "quest" {
        let q = st(nd, "quest");
        let have = st(&lv["quests"], &q);
        if !has_str(&nd["state"], &have) {
            return fill(&why("quest"), &[("quest", q), ("have", if have.is_empty() { "gone".into() } else { have })]);
        }
    }
    String::new()
}

/// Pure: weighted diverged / rewritten / dropped beats per original beat, %, capped 100.
pub fn drift_of(bs: &[Value]) -> i64 {
    let orig = bs.iter().filter(|b| st(b, "src").is_empty()).count() as i64;
    let w: i64 = bs.iter().map(|b| d()["weights"][st(b, "state").as_str()].as_i64().unwrap_or(0)).sum();
    (w * 100 / orig.max(1)).min(100)
}

/// The newest hero turn (TURNS/ committed deltas) that touched one of the subjects: "T0012: <target> (<change>)".
/// ponytail: scans the last cause_scan turn files per divergence; a subject index if long campaigns feel it.
fn cause(root: &Path, subs: &[String]) -> String {
    let subs: Vec<String> = subs.iter().filter(|x| x.chars().count() >= 3 && **x != hero()).map(|x| x.to_lowercase()).collect(); // the hero is in every turn
    let dir = root.join("TURNS");
    if subs.is_empty() || !crate::core::store::is_dir(&dir) {
        return String::new();
    }
    let mut files: Vec<(i64, String)> = crate::core::store::list(&dir).into_iter().filter(|(_, is_dir)| !is_dir)
        .filter_map(|(nm, _)| turn_file(&nm).map(|k| (k, nm))).collect();
    files.sort_by_key(|(k, _)| -k);
    for (k, nm) in files.iter().take(n("cause_scan") as usize) {
        let mut on = false;
        for ln in read(root, &format!("TURNS/{nm}")).split('\n') {
            if ln.starts_with("## ") {
                on = ln.trim() == "## Committed deltas";
                continue;
            }
            if !(on && ln.trim().starts_with('|') && !is_sep(ln)) {
                continue;
            }
            let c = records::cells(ln);
            if !c.is_empty() && c[0] != "target" && subs.iter().any(|x| ln.to_lowercase().contains(x.as_str())) {
                return clean(&format!("T{k:04}: {} ({})", c[0], c.get(1).cloned().unwrap_or_default()));
            }
        }
    }
    String::new()
}

// ---------------------------------------------------------------- bringing a ghost in

fn tail_chars(t: &str, k: usize) -> String {
    let cs: Vec<char> = t.chars().collect();
    cs[cs.len().saturating_sub(k)..].iter().collect()
}

/// GHOST_STORY.md for a finished / exported run (integration: worldpack::build + legacy::enshrine put it in the pack).
pub fn story_doc(root: &Path, rec: Option<&Value>) -> String {
    let none = json!({});
    let rec = rec.unwrap_or(&none);
    let born = crate::pack::legacy::info(root).get("born").and_then(|x| sint(x.trim()));
    let cal = crate::core::clock::calendar(root);
    let days = int(&rec["days"]).or_else(|| born.map(|b| (crate::core::clock::now(root) - b).max(0) / crate::core::clock::day_minutes(&cal)));
    let or = |x: String| if x.is_empty() { "-".to_string() } else { x };
    let h = txt(&rec["hero"]);
    let mut out = fill(&s("story_head"), &[("hero", if h.is_empty() { crate::pack::legacy::hero_name(root) } else { h }),
        ("goal", or(txt(&rec["unfinished"]))), ("legend", or(txt(&rec["legend"]))), ("days", days.map_or("?".into(), |x| x.to_string()))]);
    out += &format!("\n## Chronicle\n{}\n", tail_chars(read(root, "CHRONICLE.md").trim(), n("chronicle_cap") as usize));
    out += "\n## Quests\n";
    for q in crate::world::quests::log(root) {
        let stt = st(&q, "state");
        if stt == "done" || stt == "failed" {
            out += &format!("- {stt}: {} ({}, {})\n", st(&q, "title"), or(st(&q, "giver")), or(st(&q, "place")));
        }
    }
    let mut names: Vec<String> = crate::core::store::list(&root.join("TURNS")).into_iter().filter(|(_, dr)| !dr).map(|(x, _)| x).collect();
    names.sort();
    let mut moves = vec![];
    for nm in names {
        let Some(k) = turn_file(&nm) else { continue };
        let said = card_get(&read(root, &format!("TURNS/{nm}")), &["player_input".to_string()]);
        let said = said.trim_matches('"');
        if !said.is_empty() {
            moves.push(format!("- T{k:04}: {}\n", clean(said)));
        }
    }
    let skip = moves.len().saturating_sub(n("moves_max") as usize);
    out + "\n## Moves\n" + &moves[skip..].concat()
}

/// A ghost enters this world now (t0 = the clock): its row + its story (GHOSTS/<id>.md). -> {ghost, t0} / {error}.
pub fn attach(root: &Path, gid: &str, name: &str, goal: &str, legend: &str, story: &str, source: &str) -> Value {
    let Some(sv) = crate::core::store::save_of(root) else { return json!({"error": s("err_db")}) };
    if ghost(root, gid).is_some() {
        return json!({"error": fill(&s("err_exists"), &[("id", gid.to_string())])});
    }
    let t0 = crate::core::clock::now(root);
    let _ = sv.tx(|c| {
        ensure_schema(c);
        c.execute(&format!("INSERT INTO ghost({}) VALUES (?1,?2,?3,?4,?5,?6)", GCOLS.join(", ")),
                  rusqlite::params![gid, clean(name), clean(goal), clean(legend), t0, source]).map_err(|e| e.to_string())?;
        crate::core::store::put_on(c, &format!("{}/{}.md", s("story_dir"), gs(gid)), story.as_bytes(), None)?;
        save_doc_on(c)
    });
    json!({"ghost": gid, "t0": t0})
}

fn add_legends(root: &Path, old: &str, sec: &str) {
    let head = if old.is_empty() { legends_head() } else { old.trim_end_matches('\n').to_string() + "\n" };
    let _ = crate::core::store::write(&root.join(s("legends_doc")), head + sec);
}

/// New Game+: the hall record's hero becomes a ghost (story = the pack's GHOST_STORY.md, else from the record).
pub fn attach_legend(root: &Path, rec: &Value) -> Value {
    let gid = format!("{}{}", s("id_prefix"), st(rec, "id"));
    let or = |x: String| if x.is_empty() { "-".to_string() } else { x };
    let mut story = read(root, &s("story_doc"));
    if story.is_empty() {
        story = fill(&s("story_head"), &[("hero", st(rec, "hero")), ("goal", or(st(rec, "unfinished"))), ("legend", or(txt(&rec["legend"]))),
                                         ("days", int(&rec["days"]).map_or("?".into(), |x| x.to_string()))]) + "\n## Deeds\n";
        for x in strs(&rec["deeds"]).into_iter().chain(strs(&rec["notable"])) {
            story += &format!("- {x}\n");
        }
    }
    let old = read(root, &s("legends_doc"));
    if section(&old, &format!("## {gid}")).is_empty() {
        add_legends(root, &old, &crate::pack::legacy::legend_section(rec));
    }
    let leg = if st(rec, "legend").is_empty() { st(rec, "remembered") } else { st(rec, "legend") };
    attach(root, &gid, &st(rec, "hero"), &st(rec, "unfinished"), &leg, &story, "legend")
}

/// Async multiplayer: a friend's exported pack -> its hero walks THIS world as a ghost. -> {ghost, t0} or {error}.
pub fn import_pack(root: &Path, path: &Path) -> Value {
    let doc = match crate::pack::worldpack::read(path) {
        Ok(x) => x,
        Err(e) => return json!({"error": e}),
    };
    let files = doc.get("files").cloned().unwrap_or(Value::Null);
    let story = st(&files, &s("story_doc"));
    if story.trim().is_empty() {
        return json!({"error": s("err_story")});
    }
    let f = table(&story);
    let h = clean(&tget(&f, "hero"));
    let hero_n = if h.is_empty() { "the stranger".to_string() } else { h };
    let sl = slug(&hero_n);
    let base = format!("{}{}", s("id_prefix"), if sl.is_empty() { "hero".into() } else { sl });
    let old = read(root, &s("legends_doc"));
    let (mut gid, mut k) = (base.clone(), 2);
    while ghost(root, &gid).is_some() || !section(&old, &format!("## {gid}")).is_empty() {
        gid = format!("{base}-{k}");
        k += 1;
    }
    let card: String = st(&files, "FORMER_HERO.md").trim().chars().take(n("card_cap") as usize).collect();
    let goal = tget(&f, "goal");
    add_legends(root, &old, &fill(&s("legend_card"), &[("id", gid.clone()), ("hero", hero_n.clone()),
        ("goal", if goal.is_empty() { "-".into() } else { goal.clone() }), ("card", card)]));
    attach(root, &gid, &hero_n, &goal, &tget(&f, "legend"), &story, "pack")
}

fn ids(bs: &[Value]) -> Vec<String> { bs.iter().map(|b| st(b, "id")).collect() }

/// The extraction pass's JSON {beats: [...]} -> validated + stored. -> {stored: [ids], errors: [[label, why]]} or {error}.
pub fn load_beats(root: &Path, gid: &str, ai: &Value) -> Value {
    let Some(g) = ghost(root, gid) else { return json!({"error": fill(&s("err_none"), &[("id", gid.to_string())])}) };
    let items = if ai.is_object() { ai["beats"].clone() } else { ai.clone() };
    let items: Vec<Value> = items.as_array().map(|a| a.iter().take(n("max_beats") as usize).cloned().collect()).unwrap_or_default();
    let (rf, dm) = (refs(root, gid), crate::core::clock::day_minutes(&crate::core::clock::calendar(root)));
    let mut known = ids(&beats(root, Some(gid)));
    let (mut out, mut errs): (Vec<Value>, Vec<Value>) = (vec![], vec![]);
    let t0 = g["t0"].as_i64().unwrap_or(0);
    for (i, b) in items.iter().enumerate() {
        let (got, mut e) = validate(&rf, b, t0, dm, &known);
        if !got.is_null() && known.contains(&st(&got, "id")) {
            e = vec![format!("id: '{}' is taken", st(&got, "id"))];
        }
        if !e.is_empty() {
            let label = b["id"].as_str().map(String::from).unwrap_or_else(|| format!("#{}", i + 1));
            errs.push(json!([label, e.join("; ")]));
            continue;
        }
        known.push(st(&got, "id"));
        out.push(got);
    }
    if !out.is_empty() {
        insert(root, &mut out);
    }
    json!({"stored": ids(&out), "errors": errs})
}

// ---------------------------------------------------------------- every turn: replay + the butterfly check

fn npc_op(root: &Path, e: &Value) -> Option<Value> {
    let card = crate::social::crew::cards(root).into_iter().find(|(k, _)| *k == st(e, "npc")).map(|(_, c)| c).unwrap_or_default();
    let (head, body) = card.split_once('\n').unwrap_or((card.as_str(), ""));
    if !head.starts_with("## ") {
        return None; // ponytail: cards in NPCS/<file>.md are not patched (no Records op for a card file's rows)
    }
    let mut body = body.to_string();
    for (k, v) in e["set"].as_object().into_iter().flatten() {
        body = crate::core::tools::patch_row(&body, k, v.as_str().unwrap_or(""));
    }
    Some(json!({"file": "NPCS.md", "heading": head.trim(), "op": "section", "text": body}))
}

/// A firing beat's Records ops: its effects (npc sugar -> the card's section) + what the ghost (and a witness) knows.
fn ops(root: &Path, b: &Value, seen: bool) -> (Vec<Value>, Vec<Value>) {
    let why = format!("ghost beat {} (ghost, code)", st(b, "id"));
    let (mut out, mut rej) = (vec![], vec![]);
    for e in b["effects"].as_array().into_iter().flatten() {
        let op = if e["op"] == "npc" { npc_op(root, e) } else { Some(e.clone()) };
        let Some(mut op) = op else {
            rej.push(json!([records::py_dumps(&J::from(e)), format!("{}: no card section in NPCS.md", st(e, "npc"))]));
            continue;
        };
        if falsy(&op["why"]) {
            op["why"] = json!(why);
        }
        out.push(op);
    }
    let mut owners = vec![st(b, "ghost")];
    if seen {
        owners.push(hero());
    }
    for o in owners {
        out.push(json!({"file": "KNOWLEDGE.md", "op": "row", "values": {"class": "character-known", "content": b["what"], "owner": o}, "why": why}));
    }
    (out, rej)
}

/// After the turn's clock advance (and Records commit): diverge broken pending beats (with the hero's act that broke
/// them), then fire the due beats whose needs hold. -> {fired, diverged, cast, rejected} (see ghost.py tick()).
pub fn tick(root: &Path) -> Value {
    let mut out = json!({"fired": [], "diverged": [], "cast": [], "rejected": []});
    if crate::core::store::save_of(root).is_none() || ghosts(root).is_empty() {
        return out;
    }
    let (now, mut lv) = (crate::core::clock::now(root), live(root));
    for b in beats(root, None).into_iter().filter(|b| b["state"] == "pending") {
        let at = b["at"].as_i64().unwrap_or(0);
        let due = at <= now;
        let needs = b["needs"].as_array().cloned().unwrap_or_default();
        let res: Vec<String> = needs.iter().map(|nd| broken(nd, &lv, due)).collect();
        let id = st(&b, "id");
        if let Some((r, nd)) = res.iter().zip(needs.iter()).find(|(r, _)| !r.is_empty() && r.as_str() != "wait") {
            let c = cause(root, &subjects(nd));
            set(root, &id, &[("state", json!("diverged")), ("reason", json!(r)), ("cause", json!(c))]);
            lv["beats"][id.as_str()] = json!("diverged");
            push(&mut out["diverged"], json!({"id": id, "ghost": b["ghost"], "reason": r, "cause": c}));
            if !c.is_empty() {
                // the ghost remembers the stranger who bent its path (its rewrites come from this)
                let row = json!({"file": "KNOWLEDGE.md", "op": "row", "why": format!("ghost {id} (code)"),
                                 "values": {"class": "character-known", "owner": b["ghost"],
                                            "content": clean(&fill(&s("remember"), &[("hero", hero()), ("cause", c.clone()), ("reason", r.clone())]))}});
                match records::apply_to(root, &[J::from(&row)], &json!({}), false) {
                    Ok(rep) => for (a, w) in rep.rejected { push(&mut out["rejected"], json!([a, w])) },
                    Err(e) => push(&mut out["rejected"], json!([id, e])),
                }
            }
            continue;
        }
        if !due || res.iter().any(|r| r == "wait") {
            continue;
        }
        let seen = has_str(&lv["here"], &st(&b, "place"));
        let (os, rej) = ops(root, &b, seen);
        let js_ops: Vec<J> = os.iter().map(J::from).collect();
        let rep = records::apply_to(root, &js_ops, &json!({}), false);
        set(root, &id, &[("state", json!("done")), ("fired", json!(now)), ("seen", json!(seen as i64))]);
        push(&mut out["fired"], json!({"id": id, "ghost": b["ghost"], "seen": seen, "what": b["what"], "place": b["place"]}));
        for r in rej {
            push(&mut out["rejected"], r);
        }
        match rep {
            Ok(rep) => for (a, w) in rep.rejected { push(&mut out["rejected"], json!([a, w])) },
            Err(e) => push(&mut out["rejected"], json!([id, e])),
        }
        if seen && !has_str(&out["cast"], &st(&b, "ghost")) {
            push(&mut out["cast"], b["ghost"].clone());
        }
        lv = live(root); // its effects may break (or free) the beats after it
    }
    out
}

fn push(a: &mut Value, v: Value) {
    if let Some(x) = a.as_array_mut() {
        x.push(v);
    }
}

/// The ghost agent's answer for its diverged beats {rewrites: [{id, beat} | {id, drop: true} | {id, keep: true}]}
/// -> {rewritten, dropped, kept, flagged, errors} (see ghost.py apply_rewrites()).
pub fn apply_rewrites(root: &Path, gid: &str, ai: &Value) -> Value {
    let Some(g) = ghost(root, gid) else { return json!({"error": fill(&s("err_none"), &[("id", gid.to_string())])}) };
    let items = if ai.is_object() { ai["rewrites"].clone() } else { ai.clone() };
    let mut out = json!({"rewritten": [], "dropped": [], "kept": [], "flagged": [], "errors": []});
    let (rf, dm, now) = (refs(root, gid), crate::core::clock::day_minutes(&crate::core::clock::calendar(root)), crate::core::clock::now(root));
    let t0 = g["t0"].as_i64().unwrap_or(0);
    let mut bs = beats(root, Some(gid));
    let mut changed: Vec<Value> = vec![];
    for (i, r) in items.as_array().cloned().unwrap_or_default().iter().enumerate() {
        let bid = if r.is_object() { beat_ref(gid, &r["id"]) } else { String::new() };
        let Some(ix) = bs.iter().position(|b| st(b, "id") == bid && b["state"] == "diverged") else {
            let label = if bid.is_empty() { format!("#{}", i + 1) } else { bid };
            push(&mut out["errors"], json!([label, "not a diverged beat of this ghost"]));
            continue;
        };
        if r["drop"] == true {
            set(root, &bid, &[("state", json!("dropped"))]);
            bs[ix]["state"] = json!("dropped");
            push(&mut out["dropped"], json!(bid));
            changed.push(bs[ix].clone());
        } else if r["keep"] == true {
            let lv = live(root);
            let due = bs[ix]["at"].as_i64().unwrap_or(0) <= now;
            let bad: Vec<String> = bs[ix]["needs"].as_array().into_iter().flatten().map(|nd| broken(nd, &lv, due))
                .filter(|x| !x.is_empty() && x != "wait").collect();
            if let Some(b0) = bad.first() {
                push(&mut out["errors"], json!([bid, format!("still broken: {b0}")]));
                continue;
            }
            set(root, &bid, &[("state", json!("pending")), ("reason", json!("")), ("cause", json!(""))]);
            bs[ix]["state"] = json!("pending");
            push(&mut out["kept"], json!(bid));
        } else {
            let (mut got, e) = validate(&rf, &r["beat"], t0, dm, &ids(&bs));
            if !e.is_empty() {
                push(&mut out["errors"], json!([bid, e.join("; ")]));
                continue;
            }
            let mut k = 1;
            while bs.iter().any(|b| st(b, "id") == format!("{bid}-r{k}")) {
                k += 1;
            }
            got["id"] = json!(format!("{bid}-r{k}"));
            got["src"] = json!(bid);
            let mut one = vec![got];
            insert(root, &mut one);
            set(root, &bid, &[("state", json!("rewritten"))]);
            bs[ix]["state"] = json!("rewritten");
            push(&mut out["rewritten"], one[0]["id"].clone());
            changed.push(bs[ix].clone());
            bs.push(one.remove(0));
        }
    }
    let th = if ai.is_object() { ai["toward_hero"].clone() } else { Value::Null };
    if th.is_object() && !txt(&th["feeling"]).is_empty() {
        // gratitude / grudge / trust / fear toward the hero
        let tr = int(&th["trust"]).filter(|t| (0..=100).contains(t)).unwrap_or(50);
        let feel = clean_n(th["feeling"].as_str().unwrap_or(""), 40);
        let why_ = format!("ghost {gid} (toward the hero)");
        let ops = [json!({"file": "KNOWLEDGE.md", "op": "row", "why": why_, "values": {"class": "character-known", "owner": gid,
                          "content": fill(&s("feel_row"), &[("feeling", feel.clone()), ("hero", hero()), ("trust", tr.to_string())])}}),
                   json!({"file": "RELATIONSHIPS.md", "op": "row", "why": why_, "values": {"source": gid, "target": hero(), "trust": tr.to_string()}})];
        let js_ops: Vec<J> = ops.iter().map(J::from).collect();
        match records::apply_to(root, &js_ops, &json!({}), false) {
            Ok(rep) => for (a, w) in rep.rejected { push(&mut out["errors"], json!([a, w])) },
            Err(e) => push(&mut out["errors"], json!(["toward_hero", e])),
        }
        out["feeling"] = json!({"feeling": feel, "trust": tr});
    }
    for x in &changed {
        let touch = format!("{} {}", js(&x["effects"]), strs(&x["who"]).join(" ")).to_lowercase();
        let xid = st(x, "id");
        let xat = x["at"].as_i64().unwrap_or(0);
        let mut order: Vec<usize> = (0..bs.len()).collect();
        order.sort_by_key(|&i| (bs[i]["at"].as_i64().unwrap_or(0), bs[i]["ord"].as_i64().unwrap_or(0)));
        for i in order {
            let y = &bs[i];
            if y["state"] != "pending" || st(y, "src") == xid || y["at"].as_i64().unwrap_or(0) < xat {
                continue;
            }
            let ns = y["needs"].as_array().cloned().unwrap_or_default();
            let dep = ns.iter().any(|nd| nd["kind"] == "beat" && st(nd, "beat") == xid)
                || ns.iter().any(|nd| subjects(nd).iter().any(|sj| sj.chars().count() >= 3 && touch.contains(&sj.to_lowercase())));
            if dep {
                let w = fill(&why("review"), &[("beat", xid.clone()), ("state", st(x, "state"))]);
                let yid = st(y, "id");
                set(root, &yid, &[("state", json!("diverged")), ("reason", json!(w)), ("cause", json!(""))]);
                bs[i]["state"] = json!("diverged");
                push(&mut out["flagged"], json!(yid));
            }
        }
    }
    out
}

// ---------------------------------------------------------------- what the world, the hero and the ghost see

fn names(root: &Path) -> Map<String, Value> {
    refs(root, "")["places"].as_array().into_iter().flatten()
        .map(|p| (p[0].as_str().unwrap_or("").to_string(), p[1].clone())).collect()
}

fn pname(nm: &Map<String, Value>, pid: &str) -> String {
    nm.get(pid).and_then(|v| v.as_str()).map(String::from).unwrap_or_else(|| pid.to_string())
}

fn date(m: &Value, cal: &crate::core::clock::Cal) -> String {
    m.as_i64().map_or("?".into(), |x| crate::core::clock::render(x, cal))
}

fn done_sorted(bs: &[Value]) -> Vec<Value> {
    let mut v: Vec<Value> = bs.iter().filter(|b| b["state"] == "done").cloned().collect();
    v.sort_by_key(|b| (b["fired"].as_i64().unwrap_or(i64::MIN), b["ord"].as_i64().unwrap_or(0)));
    v
}

/// [ghost id, name] of each ghost the hero is with now (integration: these join crew::cast; inputs from agent_input).
pub fn present(root: &Path) -> Vec<[String; 2]> {
    let (now, here) = (crate::core::clock::now(root), here_chain(root));
    let mut out = vec![];
    for g in ghosts(root) {
        let done = done_sorted(&beats(root, Some(&st(&g, "id"))));
        if let Some(l) = done.last() {
            if l["seen"] == true && here.contains(&st(l, "place")) && now - l["fired"].as_i64().unwrap_or(0) <= n("linger") {
                out.push([st(&g, "id"), st(&g, "name")]);
            }
        }
    }
    out
}

/// The hero's acts that turned a ghost off its old path (for /why + /ghost): {ghost, beat, cause, what}.
pub fn changes(root: &Path) -> Vec<Value> {
    let mut bs = beats(root, None);
    bs.sort_by_key(|b| b["ord"].as_i64().unwrap_or(0));
    bs.iter().filter(|b| !st(b, "cause").is_empty()).map(|b| json!({"ghost": b["ghost"], "beat": b["id"], "cause": b["cause"],
        "what": if b["public"] == true || b["seen"] == true { b["what"].clone() } else { json!("") }})).collect()
}

fn or_dash(x: String) -> String { if x.is_empty() { "-".into() } else { x } }

/// CODE FACTS (clock::register at integration): each ghost, drift, last seen, HERE, the next public beat, the hero's
/// recent deeds that turned it.
pub fn facts_lines(root: &Path) -> String {
    if crate::core::store::save_of(root).is_none() || ghosts(root).is_empty() {
        return String::new();
    }
    let (cal, nm) = (crate::core::clock::calendar(root), names(root));
    let here_ids: Vec<String> = present(root).into_iter().map(|[a, _]| a).collect();
    let (mut lines, ch) = (vec![], changes(root));
    for g in ghosts(root) {
        let (gid, name) = (st(&g, "id"), st(&g, "name"));
        let bs = beats(root, Some(&gid));
        lines.push(fill(&s("fact_ghost"), &[("name", name.clone()), ("id", gid.clone()), ("goal", or_dash(st(&g, "goal"))),
                                           ("drift", drift_of(&bs).to_string())]));
        let done = done_sorted(&bs);
        if here_ids.contains(&gid) {
            lines.push(fill(&s("fact_here"), &[("name", name.clone()), ("what", st(done.last().unwrap_or(&Value::Null), "what"))]));
        }
        let known: Vec<&Value> = done.iter().filter(|b| b["seen"] == true || b["public"] == true).collect();
        lines.push(match known.last() {
            Some(k) => fill(&s("fact_seen"), &[("name", name.clone()), ("place", pname(&nm, &st(k, "place"))), ("when", date(&k["fired"], &cal))]),
            None => fill(&s("fact_unseen"), &[("name", name.clone())]),
        });
        if let Some(x) = bs.iter().find(|b| b["state"] == "pending" && b["public"] == true) {
            lines.push(fill(&s("fact_next"), &[("name", name.clone()), ("place", pname(&nm, &st(x, "place"))), ("date", date(&x["at"], &cal)),
                                              ("what", st(x, "what"))]));
        }
        let mine: Vec<&Value> = ch.iter().filter(|c| c["ghost"] == gid.as_str()).collect();
        for c in &mine[mine.len().saturating_sub(n("recent_max") as usize)..] {
            let w = st(c, "what");
            lines.push(fill(&s("fact_changed"), &[("cause", st(c, "cause")), ("name", name.clone()),
                ("what", if w.is_empty() { String::new() } else { fill(&s("fact_changed_what"), &[("what", w)]) })]));
        }
    }
    lines.join("\n")
}

/// Original vs now (/ghost, lineage hand-back): each ORIGINAL beat the world bent, beside its current version and the
/// hero's act that bent it: {beat, was, now, state, cause, reason}. known_only = only what the hero could know.
pub fn versions(root: &Path, gid: &str, known_only: bool) -> Vec<Value> {
    let bs = beats(root, Some(gid));
    let succ = |id: &str| bs.iter().find(|b| st(b, "src") == id);
    let vis = |x: &Value| if !known_only || x["public"] == true || x["seen"] == true { st(x, "what") } else { s("view_hidden") };
    let mut orig: Vec<&Value> = bs.iter().filter(|b| st(b, "src").is_empty()).collect();
    orig.sort_by_key(|b| b["ord"].as_i64().unwrap_or(0));
    let mut out = vec![];
    for b in orig {
        let (mut cur, mut seen) = (b, Vec::<String>::new());
        while cur["state"] == "rewritten" && !seen.contains(&st(cur, "id")) {
            let Some(nx) = succ(&st(cur, "id")) else { break };
            seen.push(st(cur, "id"));
            cur = nx;
        }
        let same = std::ptr::eq(cur, b);
        if same && (b["state"] == "pending" || b["state"] == "done") {
            continue;
        }
        let now = if same { d()["now_word"][st(b, "state").as_str()].as_str().map(String::from).unwrap_or_else(|| st(b, "state")) } else { vis(cur) };
        let cause = if st(b, "cause").is_empty() { st(cur, "cause") } else { st(b, "cause") };
        out.push(json!({"beat": st(b, "id"), "was": vis(b), "now": now, "state": cur["state"], "cause": cause, "reason": st(b, "reason")}));
    }
    out
}

/// The ghost's FATE beat (id "<ghost>-fate-...", the latest) now: {beat, was, now, state}; {} when it has none.
pub fn fate(root: &Path, gid: &str) -> Value {
    let pre = format!("{}-{}", gs(gid), s("fate_prefix"));
    let bs = beats(root, Some(gid));
    let Some(b) = bs.iter().filter(|b| st(b, "src").is_empty() && st(b, "id").starts_with(&pre))
        .max_by_key(|b| (b["at"].as_i64().unwrap_or(0), b["ord"].as_i64().unwrap_or(0))) else { return json!({}) };
    match versions(root, gid, false).into_iter().find(|x| x["beat"] == b["id"]) {
        Some(v) => json!({"beat": b["id"], "was": b["what"], "now": v["now"], "state": v["state"]}),
        None => json!({"beat": b["id"], "was": b["what"], "now": b["what"], "state": b["state"]}),
    }
}

/// /ghost: what the hero knows of each ghost (no hidden beats).
pub fn view(root: &Path) -> String {
    let gs_ = ghosts(root);
    if gs_.is_empty() {
        return s("view_none");
    }
    let (cal, nm, ch) = (crate::core::clock::calendar(root), names(root), changes(root));
    let mut lines = vec![s("view_head")];
    for g in gs_ {
        let gid = st(&g, "id");
        let bs = beats(root, Some(&gid));
        let done = done_sorted(&bs);
        lines.push(fill(&s("view_ghost"), &[("name", st(&g, "name")), ("id", gid.clone()), ("goal", or_dash(st(&g, "goal"))),
            ("drift", drift_of(&bs).to_string()), ("done", done.len().to_string()),
            ("pending", bs.iter().filter(|b| b["state"] == "pending").count().to_string())]));
        let known: Vec<&Value> = done.iter().filter(|b| b["seen"] == true || b["public"] == true).collect();
        if let Some(k) = known.last() {
            lines.push(fill(&s("view_where"), &[("where", pname(&nm, &st(k, "place")))]));
        }
        for b in &known {
            lines.push(fill(&s("view_deed"), &[("date", date(&b["fired"], &cal)), ("what", st(b, "what")), ("place", pname(&nm, &st(b, "place")))]));
        }
        if let Some(x) = bs.iter().find(|b| b["state"] == "pending" && b["public"] == true) {
            lines.push(fill(&s("view_next"), &[("date", date(&x["at"], &cal)), ("what", st(x, "what")), ("place", pname(&nm, &st(x, "place")))]));
        }
        for c in ch.iter().filter(|c| c["ghost"] == gid.as_str()) {
            let w = st(c, "what");
            lines.push(fill(&s("view_change"), &[("cause", st(c, "cause")), ("what", format!(": {}", if w.is_empty() { s("view_hidden") } else { w }))]));
        }
        for x in versions(root, &gid, true) {
            let c = st(&x, "cause");
            let cz = if c.is_empty() { String::new() } else { fill(&s("view_was_cause"), &[("cause", c)]) };
            lines.push(fill(&s("view_was"), &[("was", st(&x, "was")), ("now", st(&x, "now")), ("cause", cz)]));
        }
    }
    lines.join("\n")
}

/// The world remembers the ghost (data only; integration feeds codex::add + LEGENDS.md).
pub fn remembered(root: &Path, gid: &str) -> Value {
    let Some(g) = ghost(root, gid) else { return json!({"codex": [], "rumours": [], "legend_facts": []}) };
    let (cal, nm, bs) = (crate::core::clock::calendar(root), names(root), beats(root, Some(gid)));
    let name = st(&g, "name");
    let seen: Vec<Value> = done_sorted(&bs).into_iter().filter(|b| b["public"] == true || b["seen"] == true).collect();
    let all: Vec<String> = seen.iter().map(|b| fill(&s("rumour"), &[("name", name.clone()), ("what", st(b, "what")),
        ("place", pname(&nm, &st(b, "place"))), ("date", date(&b["fired"], &cal))])).collect();
    let rumours = all[all.len().saturating_sub(n("rumours_max") as usize)..].to_vec();
    let epitaph = card_get(&section(&read(root, &s("legends_doc")), &format!("## {gid}")), &["epitaph".to_string()]);
    let mut secs = vec![];
    if !st(&g, "legend").is_empty() {
        secs.push(json!({"text": g["legend"], "keys": [name.clone()]}));
    }
    if !epitaph.is_empty() && !bs.is_empty() {
        secs.push(json!({"text": fill(&s("statue"), &[("name", name.clone()), ("place", pname(&nm, &st(&bs[0], "place"))), ("epitaph", epitaph)]),
                         "keys": [name.clone(), "statue"]}));
    }
    secs.extend(rumours.iter().map(|r| json!({"text": r, "keys": [name.clone()]})));
    secs.truncate(n("codex_max") as usize);
    let codex = if secs.is_empty() { json!([]) } else { json!([{"id": format!("codex:{}", gs(gid)), "kind": "lore", "title": name.clone(), "sections": secs}]) };
    let facts: Vec<String> = seen.iter().map(|b| fill(&s("legend_fact"), &[("date", date(&b["fired"], &cal)), ("name", name.clone()),
        ("what", st(b, "what")), ("place", pname(&nm, &st(b, "place")))])).collect();
    json!({"codex": codex, "rumours": rumours, "legend_facts": facts})
}

/// The ghost's own Cast agent inputs (crew::npc_inputs shape): its LEGENDS card, what IT knows, its relations, and an
/// agenda = its goal + the next beat of its old path + what it has lived.
pub fn agent_input(root: &Path, gid: &str) -> crate::social::crew::NpcIn {
    let g = ghost(root, gid).unwrap_or_else(|| json!({"name": gid, "goal": ""}));
    let mut inp = crate::social::crew::npc_inputs(root, gid, "");
    let (cal, nm, bs) = (crate::core::clock::calendar(root), names(root), beats(root, Some(gid)));
    let card = section(&read(root, &s("legends_doc")), &format!("## {gid}"));
    let lived: Vec<String> = done_sorted(&bs).iter().map(|b| st(b, "what")).collect();
    let lived = lived[lived.len().saturating_sub(3)..].join("; ");
    let plan = bs.iter().find(|b| b["state"] == "pending")
        .map(|b| format!("{} at {}: {}", date(&b["at"], &cal), pname(&nm, &st(b, "place")), st(b, "what"))).unwrap_or_else(|| s("agenda_none"));
    let c = crate::social::crew::cap(&card, n("card_cap") as usize);
    inp.name = st(&g, "name");
    inp.card = if c.is_empty() { "(no card)".into() } else { c };
    inp.agenda = fill(&s("agenda"), &[("goal", or_dash(st(&g, "goal"))), ("plan", plan), ("lived", or_dash(lived))]);
    inp
}

/// A stored beat in the form the AI writes (day / hour after t0) — also valid input to validate().
fn ai_beat(b: &Value, t0: i64, dm: i64) -> Value {
    let off = (b["at"].as_i64().unwrap_or(0) - t0).max(0);
    json!({"id": b["id"], "day": off / dm, "hour": off % dm / 60, "where": b["place"], "who": b["who"], "what": b["what"],
           "public": b["public"], "needs": b["needs"], "effects": b["effects"]})
}

fn world_vars(root: &Path, gid: &str) -> Value {
    let rf = refs(root, gid);
    let m = n("refs_max") as usize;
    let list = |k: &str, sep: &str| or_dash(strs(&rf[k]).into_iter().take(m).collect::<Vec<_>>().join(sep));
    let places: Vec<String> = rf["places"].as_array().into_iter().flatten().take(m)
        .map(|p| format!("- {} = {}", p[0].as_str().unwrap_or(""), p[1].as_str().unwrap_or(""))).collect();
    json!({"places": or_dash(places.join("\n")), "npcs": list("npcs", ", "), "quests": list("quests", ", "), "factions": list("factions", ", "),
           "tiers": tiers().iter().map(|t| t.1.as_str()).collect::<Vec<_>>().join(", "), "max_beats": n("max_beats"),
           "needs_max": n("needs_max"), "effects_max": n("effects_max"), "id": gid})
}

/// The extraction pass's facts (prompts/ghost/extract.md): the old story + this world's refs.
pub fn extract_vars(root: &Path, gid: &str) -> Value {
    let g = ghost(root, gid).unwrap_or(Value::Null);
    let mut v = world_vars(root, gid);
    v["hero"] = g["name"].clone();
    v["goal"] = json!(or_dash(st(&g, "goal")));
    v["start"] = json!(crate::core::clock::render(g["t0"].as_i64().unwrap_or(0), &crate::core::clock::calendar(root)));
    v["story"] = json!(or_dash(read(root, &format!("{}/{}.md", s("story_dir"), gs(gid))).trim().to_string()));
    v
}

/// The ghost agent's rewrite pass (prompts/ghost/rewrite.md): ONLY what the ghost knows.
pub fn rewrite_vars(root: &Path, gid: &str) -> Value {
    let g = ghost(root, gid).unwrap_or(Value::Null);
    let cal = crate::core::clock::calendar(root);
    let (dm, bs, now) = (crate::core::clock::day_minutes(&cal), beats(root, Some(gid)), crate::core::clock::now(root));
    let t0 = g["t0"].as_i64().unwrap_or(0);
    let lines = |stt: &str, f: &dyn Fn(&Value) -> String| or_dash(bs.iter().filter(|b| b["state"] == stt).map(f).collect::<Vec<_>>().join("\n"));
    let mut v = world_vars(root, gid);
    v["hero"] = g["name"].clone();
    v["goal"] = json!(or_dash(st(&g, "goal")));
    v["now"] = json!(crate::core::clock::render(now, &cal));
    v["now_day"] = json!((now - t0).max(0) / dm);
    v["card"] = json!(or_dash(section(&read(root, &s("legends_doc")), &format!("## {gid}"))));
    v["lived"] = json!(lines("done", &|b: &Value| format!("- {}: {}", date(&b["fired"], &cal), st(b, "what"))));
    v["diverged"] = json!(lines("diverged", &|b: &Value| format!("- {}\n  no longer fits: {}", js(&ai_beat(b, t0, dm)), st(b, "reason"))));
    v["ahead"] = json!(lines("pending", &|b: &Value| format!("- {}", js(&ai_beat(b, t0, dm)))));
    let met: Vec<String> = bs.iter().filter(|b| !st(b, "cause").is_empty()).map(|b| format!("- {}: {}", st(b, "cause"), st(b, "reason"))).collect();
    v["met"] = json!(if met.is_empty() { s("met_none") } else { met.join("\n") });
    v
}

fn vars_fill(t: &str, v: &Value) -> String {
    let pairs: Vec<(String, String)> = v.as_object().into_iter().flatten()
        .map(|(k, x)| (k.clone(), x.as_str().map(String::from).unwrap_or_else(|| x.to_string()))).collect();
    let refs: Vec<(&str, String)> = pairs.iter().map(|(k, x)| (k.as_str(), x.clone())).collect();
    fill(t, &refs)
}

/// Panics until make_promptpack.py has sealed prompts/ghost/extract.md (integration).
pub fn extract_prompt(root: &Path, gid: &str) -> String { vars_fill(crate::ai::prompts::get("ghost/extract"), &extract_vars(root, gid)) }

/// Panics until make_promptpack.py has sealed prompts/ghost/rewrite.md (integration).
pub fn rewrite_prompt(root: &Path, gid: &str) -> String { vars_fill(crate::ai::prompts::get("ghost/rewrite"), &rewrite_vars(root, gid)) }

/// AI change requests Records must refuse: writes to GHOST.md / GHOST_STORY.md / GHOSTS/ (code keeps them).
pub fn guard(changes: &[J]) -> Vec<(String, String)> {
    let own = [s("doc").to_lowercase(), s("story_doc").to_lowercase()];
    let dir = s("story_dir").to_lowercase() + "/";
    let mut out = Vec::new();
    for c in changes {
        if !matches!(c, J::Obj(_)) {
            continue;
        }
        let raw = c.get("file").filter(|v| v.truthy()).map(records::py_str).unwrap_or_default();
        let f = raw.replace('\\', "/").trim().trim_start_matches('/').to_lowercase();
        if !f.is_empty() && (own.contains(&f) || f.starts_with(&dir)) {
            out.push((records::py_dumps(c), format!("{raw} is kept by code (ghost)")));
        }
    }
    out
}

// ---------------------------------------------------------------- tests (parity with ghost.py)

#[cfg(test)]
mod tests {
    use super::*;
    const V: &str = include_str!("../../../python/rpgtui/data/ghost_vectors.json");

    #[test]
    fn ghost_vectors() {
        let v: Value = serde_json::from_str(V).unwrap();
        for c in v["broken"].as_array().unwrap() {
            assert_eq!(json!(broken(&c[0], &c[1], c[2].as_bool().unwrap())), c[3], "{c}");
        }
        for c in v["validate"].as_array().unwrap() {
            let (b, e) = validate(&c[0], &c[1], c[2].as_i64().unwrap(), c[3].as_i64().unwrap(), &strs(&c[4]));
            assert_eq!(json!([b, e]), c[5], "{c}");
        }
        for c in v["drift"].as_array().unwrap() {
            assert_eq!(json!(drift_of(c[0].as_array().unwrap())), c[1], "{c}");
        }
        for c in v["table"].as_array().unwrap() {
            assert_eq!(Value::Object(table(c[0].as_str().unwrap())), c[1], "{c}");
        }
    }

    #[test]
    fn ghost_scenario() {
        let v: Value = serde_json::from_str(V).unwrap();
        let (sc, w) = (&v["scenario"], &v["want"]);
        let base = std::env::temp_dir().join(format!("lb_ghost_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&base);
        let dir = base.join("vale");
        let save = crate::core::store::Save::open(&dir).unwrap();
        assert!(crate::world::world::store_world(&save, &v["world"], None).unwrap().is_empty());
        for (name, text) in sc["files"].as_object().unwrap() {
            crate::core::store::write(&dir.join(name), text.as_str().unwrap()).unwrap();
        }
        let t0 = sc["t0"].as_i64().unwrap();
        let step = sc["step"].as_i64().unwrap();
        crate::core::clock::set_now(&dir, t0);
        let pack = base.join("friend.lbworld");
        std::fs::write(&pack, hex::decode(v["pack_hex"].as_str().unwrap()).unwrap()).unwrap();
        let chk = |k: &str, got: Value| assert_eq!(got, w[k], "{k}");
        let imp = import_pack(&dir, &pack);
        chk("import", imp.clone());
        chk("import_bad", import_pack(&dir, &base.join("nope.lbworld")));
        let gid = st(&imp, "ghost");
        chk("refs", refs(&dir, &gid));
        chk("extract_vars", extract_vars(&dir, &gid));
        chk("load", load_beats(&dir, &gid, &sc["beats"]));
        chk("tick0", tick(&dir));
        crate::core::clock::set_now(&dir, t0 + step);
        chk("tick1", tick(&dir));
        chk("present", json!(present(&dir)));
        let a = agent_input(&dir, &gid);
        chk("agent", json!({"id": a.id, "name": a.name, "card": a.card, "knows": a.knows, "rels": a.rels, "agenda": a.agenda}));
        let hc: Vec<J> = sc["hero_changes"].as_array().unwrap().iter().map(J::from).collect();
        chk("hero_turn", records::apply(&dir, &hc, &json!({"player_input": "I settle it."})).unwrap().to_value());
        chk("tick2", tick(&dir));
        chk("facts", json!(facts_lines(&dir)));
        chk("rewrite_vars", rewrite_vars(&dir, &gid));
        chk("rewrites", apply_rewrites(&dir, &gid, &sc["rewrites"]));
        crate::core::clock::set_now(&dir, t0 + step * 3);
        chk("tick3", tick(&dir));
        let bs = beats(&dir, Some(&gid));
        chk("beats", json!(bs));
        chk("drift", json!(drift_of(&bs)));
        chk("facts2", json!(facts_lines(&dir)));
        chk("view", json!(view(&dir)));
        chk("changes", json!(changes(&dir)));
        chk("story", json!(story_doc(&dir, None)));
        chk("remembered", remembered(&dir, &gid));
        chk("legend", attach_legend(&dir, &sc["legend"]));
        chk("legend_again", attach_legend(&dir, &sc["legend"]));
        chk("ghosts", json!(ghosts(&dir)));
        let gj: Vec<J> = sc["guard"].as_array().unwrap().iter().map(J::from).collect();
        chk("guard", json!(guard(&gj).into_iter().map(|(a, b)| json!([a, b])).collect::<Vec<_>>()));
        chk("doc", json!(String::from_utf8(save.get(&s("doc")).unwrap()).unwrap()));
        chk("legends", json!(read(&dir, &s("legends_doc"))));
        chk("knowledge", json!(read(&dir, "KNOWLEDGE.md")));
        chk("npcs", json!(read(&dir, "NPCS.md")));
        save.con().execute_batch("DROP TABLE ghost; DROP TABLE ghost_beat").unwrap();
        chk("reimport", json!(json!(beats(&dir, Some(&gid))) == w["beats"]));
        save.close();
        drop(save);
        crate::core::store::rm_tree(&base);
    }

    /// Core vision (python ghost._vision): save the mentor, steal the sword, befriend, learn the secret.
    #[test]
    fn ghost_vision() {
        let v: Value = serde_json::from_str(V).unwrap();
        let (sc, w) = (&v["vision"], &v["vision_want"]);
        let base = std::env::temp_dir().join(format!("lb_ghost_vision_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&base);
        let dir = base.join("vale");
        let save = crate::core::store::Save::open(&dir).unwrap();
        assert!(crate::world::world::store_world(&save, &v["world"], None).unwrap().is_empty());
        let mut files = v["scenario"]["files"].as_object().unwrap().clone();
        for (k, x) in sc["files"].as_object().unwrap() {
            files.insert(k.clone(), x.clone());
        }
        for (name, text) in &files {
            crate::core::store::write(&dir.join(name), text.as_str().unwrap()).unwrap();
        }
        let (t0, step) = (sc["t0"].as_i64().unwrap(), sc["step"].as_i64().unwrap());
        crate::core::clock::set_now(&dir, t0);
        let gid = st(sc, "ghost");
        let chk = |k: &str, got: Value| assert_eq!(got, w[k], "{k}");
        chk("attach", attach(&dir, &gid, "Ash", "avenge the mentor", "", "story", "pack"));
        chk("load", load_beats(&dir, &gid, &sc["beats"]));
        for (i, ch) in sc["acts"].as_array().unwrap().iter().enumerate() {
            let js_: Vec<J> = ch.as_array().unwrap().iter().map(J::from).collect();
            records::apply(&dir, &js_, &json!({"player_input": format!("act {i}")})).unwrap();
            chk(&format!("tick_act{i}"), tick(&dir));
        }
        crate::core::clock::set_now(&dir, t0 + step * 3);
        chk("tick_later", tick(&dir));
        chk("rewrite_vars_met", rewrite_vars(&dir, &gid)["met"].clone());
        chk("rewrites", apply_rewrites(&dir, &gid, &sc["rewrites"]));
        crate::core::clock::set_now(&dir, t0 + step * 6);
        chk("tick_end", tick(&dir));
        chk("versions", json!(versions(&dir, &gid, true)));
        chk("versions_all", json!(versions(&dir, &gid, false)));
        chk("fate", fate(&dir, &gid));
        let states: Map<String, Value> = beats(&dir, Some(&gid)).iter().map(|b| (st(b, "id"), b["state"].clone())).collect();
        chk("states", Value::Object(states));
        chk("knowledge", json!(read(&dir, "KNOWLEDGE.md")));
        chk("view", json!(view(&dir)));
        save.close();
        drop(save);
        crate::core::store::rm_tree(&base);
    }
}
