//! Dungeons + travel (docs/features/dungeons-travel.md, Phase 3 wave 2). The AI outlines a dungeon at discovery
//! (theme, boss, floors of named rooms, key-locked rooms); each room is a stub the AI fills on first entry, then
//! locked. Code keeps cleared flags + keys and pays loot as Records ops. Travel: the AI declares routes (time + danger
//! 0-3); a trip spends the time (x 100 / speed_pct: the mount hook) on the code clock, ticks needs, eats rations and
//! rolls seeded road encounters (danger x dial); fast travel only to known places; `stir` prices the AI's own
//! surprise (harm only through a roll). Truth = tables dungeon / room / route (ensure_schema), EXPLORE.md their .md
//! copy. Tuning + text: python/rpgtui/data/explore.json. Twin: python rpgtui/world/explore.py (vectors
//! data/explore_vectors.json); results python returns as dicts are JSON values here.
#![allow(dead_code)] // integration wires the callers (engine / crew / main)
use rusqlite::types::Value as SqlV;
use rusqlite::{Connection, ToSql};
use serde_json::{json, Value};
use std::collections::{BTreeMap, BTreeSet};
use std::path::Path;
use std::sync::OnceLock;

pub(crate) fn d() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/explore.json")).expect("explore.json"))
}

pub const DOC: &str = "EXPLORE.md";
const T: [(&str, &[&str]); 3] = [
    ("dungeon", &["id", "place", "name", "theme", "boss", "floors", "state", "since"]),
    ("room", &["id", "dungeon", "floor", "num", "name", "key", "final", "state", "cleared", "contents", "since"]),
    ("route", &["a", "b", "name", "minutes", "danger", "walked", "since"]),
];
const INTS: [&str; 8] = ["floor", "num", "final", "cleared", "minutes", "danger", "walked", "since"];
const ROOM_KEYS: [&str; 4] = ["foes", "traps", "items", "keys"]; // python: data room_max order

fn cols(t: &str) -> &'static [&'static str] {
    T.iter().find(|x| x.0 == t).map(|x| x.1).unwrap_or(&[])
}
fn js_empty(k: &str) -> Option<&'static str> {
    match k { "floors" => Some("[]"), "contents" => Some("{}"), _ => None }
}
fn n(k: &str) -> i64 { d()[k].as_i64().unwrap_or(0) }
fn s(k: &str) -> String { d()[k].as_str().unwrap_or("").to_string() }
fn strs(v: &Value) -> Vec<String> { v.as_array().into_iter().flatten().filter_map(|x| x.as_str().map(String::from)).collect() }

// ---------------------------------------------------------------- small helpers

/// One clean line: whitespace collapsed, '|' -> '/', at most text_max characters (python `_txt`).
fn txt(v: &Value) -> String {
    let raw = match v {
        Value::String(x) => x.clone(),
        Value::Number(x) if x.is_i64() => x.to_string(),
        _ => return String::new(),
    };
    let one = raw.split_whitespace().collect::<Vec<_>>().join(" ").replace('|', "/");
    one.chars().take(n("text_max") as usize).collect::<String>().trim().to_string()
}

/// python re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
fn slug(raw: &str) -> String {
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

fn text_of(v: &Value) -> String {
    match v { Value::String(x) => x.clone(), x => x.to_string() }
}

fn fill(t: &str, v: &[(&str, String)]) -> String {
    v.iter().fold(t.to_string(), |acc, (k, x)| acc.replace(&format!("{{{k}}}"), x))
}

/// A list of non-empty texts -> (texts cut to cap, was cut); None when v is not such a list. null = [].
fn texts(v: &Value, cap: usize) -> (Option<Vec<String>>, bool) {
    match v {
        Value::Null => (Some(vec![]), false),
        Value::Array(a) if a.iter().all(|x| !txt(x).is_empty()) => (Some(a.iter().take(cap).map(txt).collect()), a.len() > cap),
        _ => (None, false),
    }
}

fn state(root: &Path) -> Vec<(String, String)> {
    let p = root.join("STATE.md");
    if crate::core::store::is_file(&p) { crate::core::records::state_map_text(&crate::core::store::read_to_string(&p).unwrap_or_default()) } else { vec![] }
}

fn get_f<'a>(m: &'a [(String, String)], k: &str) -> &'a str {
    m.iter().find(|(x, _)| x == k).map(|(_, v)| v.as_str()).unwrap_or("")
}

/// (world::here of STATE position, its `road=` value).
pub(crate) fn pos(root: &Path) -> (String, String) {
    let st = state(root);
    let p = get_f(&st, "position");
    let road = p.split(',').filter_map(|x| x.split_once('=')).filter(|(_, v)| !v.is_empty())
        .filter(|(k, _)| k.trim().to_lowercase() == "road").last().map(|(_, v)| v.trim().to_string()).unwrap_or_default();
    (crate::world::world::here(p), road)
}

fn tmpl(root: &Path) -> Value {
    let def = crate::world::world::text("default");
    let era = crate::core::store::save_of(root).and_then(|s| s.meta("world_era")).filter(|e| !e.is_empty()).unwrap_or_else(|| def.into());
    crate::world::world::template(&era).or_else(|| crate::world::world::template(def)).unwrap_or(Value::Null)
}

pub(crate) fn name(root: &Path, pid: &str) -> String {
    crate::core::store::save_of(root).filter(|_| !pid.is_empty()).and_then(|sv| crate::world::world::place(&sv, pid))
        .map(|p| p.name).unwrap_or_else(|| pid.to_string())
}

fn find(root: &Path, key: &str) -> String {
    match crate::core::store::save_of(root) { Some(sv) if !key.is_empty() => crate::world::world::find(&sv, key), _ => String::new() }
}

// ---------------------------------------------------------------- the tables + their .md copy

fn sql(t: &str) -> String {
    let c: Vec<String> = cols(t).iter().map(|c| format!("{c} {}{}", if INTS.contains(c) { "INTEGER" } else { "TEXT" },
                                                         if *c == "id" { " PRIMARY KEY" } else { "" })).collect();
    format!("CREATE TABLE IF NOT EXISTS {t} (ord INTEGER, {})", c.join(", "))
}

fn parse_doc(text: &str) -> BTreeMap<String, Vec<Vec<SqlV>>> {
    let mut out: BTreeMap<String, Vec<Vec<SqlV>>> = T.iter().map(|(t, _)| (t.to_string(), vec![])).collect();
    let mut sec = String::new();
    for line in text.split('\n') {
        if let Some(h) = line.strip_prefix("## ") {
            sec = h.trim().to_string();
            continue;
        }
        let c: Vec<String> = line.trim().trim_matches('|').split('|').map(|x| x.trim().to_string()).collect();
        let cs = cols(&sec);
        if cs.is_empty() || !line.trim().starts_with('|') || c.len() != cs.len() || c.iter().zip(cs).all(|(a, b)| a.as_str() == *b)
            || c.iter().all(|x| x.chars().all(|ch| ch == '-')) {
            continue;
        }
        let row = cs.iter().zip(&c).map(|(k, x)| if INTS.contains(k) {
            let y = x.trim_start_matches('-');
            if !y.is_empty() && y.chars().all(|ch| ch.is_ascii_digit()) { x.parse::<i64>().map_or(SqlV::Null, SqlV::Integer) } else { SqlV::Null }
        } else { SqlV::Text(x.clone()) }).collect();
        if let Some(v) = out.get_mut(&sec) {
            v.push(row);
        }
    }
    out
}

/// Create the three tables; a save without them (new, or just imported from .md) fills them from EXPLORE.md.
pub fn ensure_schema(c: &Connection) {
    if c.query_row("SELECT 1 FROM sqlite_master WHERE type='table' AND name='route'", [], |_| Ok(())).is_ok() {
        return;
    }
    let body: Option<Vec<u8>> = c.query_row("SELECT body FROM doc WHERE path=?1", [DOC], |r| r.get(0)).ok();
    let rows = parse_doc(&body.map(|b| String::from_utf8_lossy(&b).into_owned()).unwrap_or_default());
    for (t, cs) in T {
        let _ = c.execute_batch(&sql(t));
        for (i, r) in rows[t].iter().enumerate() {
            let mut ps = vec![SqlV::Integer(i as i64)];
            ps.extend(r.iter().cloned());
            let _ = c.execute(&format!("INSERT OR REPLACE INTO {t}(ord, {}) VALUES ({})", cs.join(", "), vec!["?"; cs.len() + 1].join(", ")),
                              rusqlite::params_from_iter(ps));
        }
    }
}

/// Rewrite EXPLORE.md from the tables (inside the caller's transaction).
fn save_doc_on(c: &Connection) -> crate::core::store::Res<()> {
    let mut out = s("doc_head");
    for (t, cs) in T {
        let mut st = c.prepare(&format!("SELECT {} FROM {t} ORDER BY ord", cs.join(", "))).map_err(|e| e.to_string())?;
        let lines: Vec<String> = st.query_map([], |r| {
            (0..cs.len()).map(|i| Ok(match r.get_ref(i)? {
                rusqlite::types::ValueRef::Null => String::new(),
                rusqlite::types::ValueRef::Integer(x) => x.to_string(),
                rusqlite::types::ValueRef::Real(x) => x.to_string(),
                rusqlite::types::ValueRef::Text(b) | rusqlite::types::ValueRef::Blob(b) => String::from_utf8_lossy(b).into_owned(),
            })).collect::<rusqlite::Result<Vec<String>>>().map(|x| format!("| {} |\n", x.join(" | ")))
        }).and_then(|x| x.collect()).map_err(|e| e.to_string())?;
        out += &format!("\n## {t}\n\n| {} |\n|{}\n{}", cs.join(" | "), "---|".repeat(cs.len()), lines.concat());
    }
    crate::core::store::put_on(c, DOC, out.as_bytes(), None)
}

fn row_of(t: &str, r: &rusqlite::Row) -> rusqlite::Result<Value> {
    let mut m = serde_json::Map::new();
    for (i, k) in cols(t).iter().enumerate() {
        let v = if INTS.contains(k) { json!(r.get::<_, Option<i64>>(i)?) } else {
            let x = r.get::<_, Option<String>>(i)?.unwrap_or_default();
            match js_empty(k) {
                Some(e) => serde_json::from_str(if x.is_empty() { e } else { &x }).unwrap_or(Value::Null),
                None => json!(x),
            }
        };
        m.insert(k.to_string(), v);
    }
    Ok(Value::Object(m))
}

pub(crate) fn rows(root: &Path, t: &str, wh: &str, args: &[&dyn ToSql]) -> Vec<Value> {
    let Some(sv) = crate::core::store::save_of(root) else { return vec![] };
    sv.tx(|c| {
        ensure_schema(c);
        let mut st = c.prepare(&format!("SELECT {} FROM {t} {wh} ORDER BY ord", cols(t).join(", "))).map_err(|e| e.to_string())?;
        let v = st.query_map(args, |r| row_of(t, r)).and_then(|x| x.collect::<Result<Vec<_>, _>>()).map_err(|e| e.to_string());
        v
    }).unwrap_or_default()
}

fn sqlv(k: &str, v: &Value) -> SqlV {
    if js_empty(k).is_some() {
        return SqlV::Text(v.to_string());
    }
    match v { Value::Null => SqlV::Null, Value::Number(x) => x.as_i64().map_or(SqlV::Null, SqlV::Integer), x => SqlV::Text(text_of(x)) }
}

fn insert_on(c: &Connection, t: &str, r: &Value) -> crate::core::store::Res<()> {
    let o: i64 = c.query_row(&format!("SELECT COALESCE(MAX(ord), -1) + 1 FROM {t}"), [], |x| x.get(0)).map_err(|e| e.to_string())?;
    let cs = cols(t);
    let mut ps = vec![SqlV::Integer(o)];
    ps.extend(cs.iter().map(|k| sqlv(k, &r[*k])));
    c.execute(&format!("INSERT INTO {t}(ord, {}) VALUES ({})", cs.join(", "), vec!["?"; cs.len() + 1].join(", ")),
              rusqlite::params_from_iter(ps)).map(|_| ()).map_err(|e| e.to_string())
}

fn set(root: &Path, t: &str, wh: &str, args: &[&str], kv: &[(&str, Value)]) {
    if let Some(sv) = crate::core::store::save_of(root) {
        let _ = sv.tx(|c| {
            for (k, x) in kv {
                let mut ps = vec![sqlv(k, x)];
                ps.extend(args.iter().map(|a| SqlV::Text(a.to_string())));
                c.execute(&format!("UPDATE {t} SET {k}=? WHERE {wh}"), rusqlite::params_from_iter(ps)).map_err(|e| e.to_string())?;
            }
            save_doc_on(c)
        });
    }
}

// ---------------------------------------------------------------- dungeons

/// A dungeon + its rooms (in floor / room order).
pub fn dungeon(root: &Path, did: &str) -> Option<Value> {
    rows(root, "dungeon", "WHERE id=?1", &[&did]).into_iter().next().map(|mut x| {
        x["rooms"] = json!(rows(root, "room", "WHERE dungeon=?1", &[&did]));
        x
    })
}

pub fn room(root: &Path, rid: &str) -> Option<Value> {
    rows(root, "room", "WHERE id=?1", &[&rid]).into_iter().next()
}

/// The AI's outline at discovery -> stored dungeon + room stubs (python explore.discover). -> {dungeon (with rooms)
/// or null, errors, notes}; errors = nothing stored.
pub fn discover(root: &Path, p: &Value) -> Value {
    if !p.is_object() {
        return json!({"dungeon": null, "errors": ["dungeon: needs a JSON object"], "notes": []});
    }
    let mut errs: Vec<String> = vec![];
    let (nm, theme, boss) = (txt(&p["name"]), txt(&p["theme"]), txt(&p["boss"]));
    for (k, v) in [("name", &nm), ("theme", &theme), ("boss", &boss)] {
        if v.is_empty() {
            errs.push(format!("{k}: required"));
        }
    }
    let pl = { let x = txt(&p["place"]); if x.is_empty() { pos(root).0 } else { x } };
    let pid = find(root, &pl);
    if pid.is_empty() {
        errs.push(format!("place: '{pl}' is not a world place (the entrance must be in the world tree)"));
    }
    let empty = vec![];
    let fl = match p["floors"].as_array() {
        Some(a) if (1..=n("max_floors") as usize).contains(&a.len()) => a,
        _ => {
            errs.push(format!("floors: a list of 1-{} floors", n("max_floors")));
            &empty
        }
    };
    let (mut floors, mut rooms): (Vec<String>, Vec<Value>) = (vec![], vec![]);
    for (i, x) in fl.iter().enumerate() {
        let f = i as i64 + 1;
        let rs = match x["rooms"].as_array() {
            Some(a) if (1..=n("max_rooms") as usize).contains(&a.len()) => a,
            _ => {
                errs.push(format!("floor {f}: rooms = a list of 1-{} rooms", n("max_rooms")));
                continue;
            }
        };
        let fname = txt(&x["name"]);
        floors.push(if fname.is_empty() { format!("Floor {f}") } else { fname });
        for (j, r) in rs.iter().enumerate() {
            let k = j as i64 + 1;
            let (rn, key) = if r.is_object() { (txt(&r["name"]), txt(&r["key"])) } else { (txt(r), String::new()) };
            if rn.is_empty() {
                errs.push(format!("floor {f} room {k}: needs a name"));
            }
            if !key.is_empty() && f == 1 && k == 1 {
                errs.push("the entrance room (floor 1, room 1) can't be locked".into());
            }
            rooms.push(json!({"floor": f, "num": k, "name": rn, "key": key}));
        }
    }
    let sv = crate::core::store::save_of(root);
    let Some(sv) = sv.filter(|_| errs.is_empty()) else {
        return json!({"dungeon": null, "errors": errs, "notes": []});
    };
    let now = crate::core::clock::now(root);
    let raw = txt(&p["id"]);
    let raw = raw.rsplit(':').next().unwrap_or("");
    let base = format!("dungeon:{}", [slug(raw), slug(&nm)].into_iter().find(|x| !x.is_empty()).unwrap_or_else(|| "d".into()));
    let last = rooms.len();
    let did = sv.tx(|c| {
        ensure_schema(c);
        let (mut did, mut k) = (base.clone(), 2);
        while c.query_row("SELECT 1 FROM dungeon WHERE id=?1", [&did], |_| Ok(())).is_ok() {
            did = format!("{base}-{k}");
            k += 1;
        }
        insert_on(c, "dungeon", &json!({"id": did, "place": pid, "name": nm, "theme": theme, "boss": boss, "floors": floors,
                                        "state": "open", "since": now}))?;
        let short = did.split_once(':').map(|x| x.1).unwrap_or("").to_string();
        for (i, r) in rooms.iter().enumerate() {
            let mut r = r.clone();
            r["id"] = json!(format!("room:{short}-{}-{}", r["floor"], r["num"]));
            r["dungeon"] = json!(did);
            r["final"] = json!((i + 1 == last) as i64);
            r["state"] = json!("stub");
            r["cleared"] = json!(0);
            r["contents"] = json!({});
            r["since"] = json!(now);
            insert_on(c, "room", &r)?;
        }
        save_doc_on(c)?;
        Ok(did)
    }).unwrap_or_default();
    json!({"dungeon": dungeon(root, &did), "errors": [], "notes": []})
}

fn carried(root: &Path) -> Vec<String> {
    crate::items::charsheet::parse(root).items.iter().map(|i| i.item.to_lowercase()).collect()
}

/// The hero steps into a room: a key-locked room needs its key carried. -> {id, fill (a stub: room_prompt +
/// fill_room first), ops (Records: position), note} or {error}.
pub fn enter(root: &Path, rid: &str) -> Value {
    let Some(r) = room(root, rid) else { return json!({"error": format!("{rid}: no such room")}) };
    let key = text_of(&r["key"]);
    if !key.is_empty() && !carried(root).contains(&key.to_lowercase()) {
        return json!({"error": format!("{rid}: locked, needs the key '{key}' carried")});
    }
    let dg = dungeon(root, &text_of(&r["dungeon"])).unwrap_or(Value::Null);
    let stub = r["state"] == "stub";
    let note = fill(&s(if stub { "enter_stub" } else { "enter_note" }), &[
        ("room", text_of(&r["name"])), ("dungeon", text_of(&dg["name"])), ("floor", r["floor"].to_string()),
        ("cleared", if r["cleared"].as_i64().unwrap_or(0) != 0 { " (cleared)".into() } else { String::new() })]);
    json!({"id": rid, "fill": stub, "note": note,
           "ops": [{"op": "field", "file": "STATE.md", "key": "position", "value": format!("location={rid}")}]})
}

/// The AI fills a stub room on first entry: {desc, foes, traps, items, keys}; then it is locked. The boss room
/// always holds the boss. -> {id, contents, errors, notes}; errors = nothing stored.
pub fn fill_room(root: &Path, rid: &str, data: &Value) -> Value {
    let bad = |e: Vec<String>, notes: Vec<String>| json!({"id": rid, "contents": null, "errors": e, "notes": notes});
    let r = match room(root, rid) {
        None => return bad(vec![format!("{rid}: no such room")], vec![]),
        Some(r) if r["state"] != "stub" => return bad(vec![format!("{rid}: locked (already filled)")], vec![]),
        Some(r) => r,
    };
    if !data.is_object() {
        return bad(vec!["room: needs a JSON object".into()], vec![]);
    }
    let (mut errs, mut notes): (Vec<String>, Vec<String>) = (vec![], vec![]);
    let mut c = serde_json::Map::new();
    let desc = txt(&data["desc"]);
    if desc.is_empty() {
        errs.push("desc: required".into());
    }
    c.insert("desc".into(), json!(desc));
    for k in ROOM_KEYS {
        let cap = d()["room_max"][k].as_i64().unwrap_or(0);
        match texts(&data[k], cap as usize) {
            (None, _) => errs.push(format!("{k}: a list of short texts")),
            (Some(v), cut) => {
                if cut {
                    notes.push(format!("{k} cut to {cap}"));
                }
                c.insert(k.into(), json!(v));
            }
        }
    }
    if !errs.is_empty() {
        return bad(errs, notes);
    }
    let boss = dungeon(root, &text_of(&r["dungeon"])).map(|x| text_of(&x["boss"])).unwrap_or_default();
    let foes = strs(&c["foes"]);
    if r["final"].as_i64().unwrap_or(0) != 0 && !foes.iter().any(|x| x.to_lowercase() == boss.to_lowercase()) {
        c.insert("foes".into(), json!([vec![boss.clone()], foes].concat()));
        notes.push(format!("the boss {boss} waits here"));
    }
    let c = Value::Object(c);
    set(root, "room", "id=?", &[rid], &[("contents", c.clone()), ("state", json!("filled"))]);
    json!({"id": rid, "contents": c, "errors": [], "notes": notes})
}

/// The hero cleared a filled room: flag it, pay its loot + keys (Records item ops); the boss room clears the
/// dungeon. -> {id, ops, dungeon_cleared, note} or {error}.
pub fn clear(root: &Path, rid: &str) -> Value {
    let r = match room(root, rid) {
        None => return json!({"error": format!("{rid}: no such room")}),
        Some(r) if r["state"] != "filled" => return json!({"error": format!("{rid}: not filled yet")}),
        Some(r) if r["cleared"].as_i64().unwrap_or(0) != 0 => return json!({"error": format!("{rid}: already cleared")}),
        Some(r) => r,
    };
    let dg = dungeon(root, &text_of(&r["dungeon"])).unwrap_or(Value::Null);
    let why = format!("found in {} ({}; explore, code)", text_of(&r["name"]), text_of(&dg["name"]));
    let (items, keys) = (strs(&r["contents"]["items"]), strs(&r["contents"]["keys"]));
    let mut ops: Vec<Value> = items.iter().map(|x| json!({"op": "item", "name": x, "qty": 1, "new": true, "kind": "loot", "why": why})).collect();
    ops.extend(keys.iter().map(|x| json!({"op": "item", "name": x, "qty": 1, "new": true, "kind": "key", "why": why})));
    set(root, "room", "id=?", &[rid], &[("cleared", json!(1))]);
    let got = [items, keys].concat();
    let mut note = fill(&s("cleared_note"), &[("room", text_of(&r["name"])),
        ("loot", if got.is_empty() { String::new() } else { format!(" Found: {}.", got.join(", ")) })]);
    let fin = r["final"].as_i64().unwrap_or(0) != 0;
    if fin {
        set(root, "dungeon", "id=?", &[text_of(&dg["id"]).as_str()], &[("state", json!("cleared"))]);
        note += &fill(&s("boss_note"), &[("boss", text_of(&dg["boss"])), ("dungeon", text_of(&dg["name"]))]);
    }
    json!({"id": rid, "ops": ops, "dungeon_cleared": fin, "note": note})
}

// ---------------------------------------------------------------- routes

fn danger(v: &Value, notes: &mut Vec<String>) -> i64 {
    let words = strs(&d()["danger_words"]);
    if let Some(i) = v.as_str().and_then(|x| words.iter().position(|w| *w == x.trim().to_lowercase())) {
        return i as i64;
    }
    let Some(x) = v.as_i64() else {
        notes.push(format!("danger set to {}", n("danger_default")));
        return n("danger_default");
    };
    let dd = x.clamp(0, n("danger_max"));
    if dd != x {
        notes.push(format!("danger {x} -> {dd}"));
    }
    dd
}

/// The AI declares a road between two world places: {from (default: here), to, time, danger, name?}. A known route is
/// locked. -> {route or null, errors, notes}.
pub fn add_route(root: &Path, p: &Value) -> Value {
    if !p.is_object() {
        return json!({"route": null, "errors": ["route: needs a JSON object"], "notes": []});
    }
    let (mut errs, mut notes): (Vec<String>, Vec<String>) = (vec![], vec![]);
    let mut ends = vec![];
    for k in ["from", "to"] {
        let x = { let y = txt(&p[k]); if y.is_empty() && k == "from" { origin(root) } else { y } };
        let pid = find(root, &x);
        if pid.is_empty() {
            errs.push(format!("{k}: '{x}' is not a world place"));
        }
        ends.push(pid);
    }
    if !ends[0].is_empty() && ends[0] == ends[1] {
        errs.push("from and to are the same place".into());
    }
    let tm = &p["time"];
    let m = match tm.as_i64() {
        Some(x) => Some(x),
        None if tm.is_null() || tm.as_str() == Some("") => None,
        None => crate::core::clock::parse_duration(&text_of(tm), &crate::core::clock::calendar(root)),
    };
    let m = m.unwrap_or(0);
    if m <= 0 {
        errs.push(format!("time: can't read '{}' (try: 3 hours, 2 days)", txt(tm)));
    }
    let dg = danger(&p["danger"], &mut notes);
    ends.sort();
    let (a, b) = (ends[0].clone(), ends[1].clone());
    if errs.is_empty() && !rows(root, "route", "WHERE a=?1 AND b=?2", &[&a, &b]).is_empty() {
        errs.push(format!("route {a} - {b}: already known (locked)"));
    }
    let Some(sv) = crate::core::store::save_of(root).filter(|_| errs.is_empty()) else {
        return json!({"route": null, "errors": errs, "notes": notes});
    };
    let r = json!({"a": a, "b": b, "name": txt(&p["name"]), "minutes": m, "danger": dg, "walked": 0, "since": crate::core::clock::now(root)});
    let _ = sv.tx(|c| {
        ensure_schema(c);
        insert_on(c, "route", &r)?;
        save_doc_on(c)
    });
    json!({"route": r, "errors": [], "notes": notes})
}

/// Where a trip starts: the world place here, or the dungeon's entrance when the hero is in one of its rooms.
pub(crate) fn origin(root: &Path) -> String {
    origin_at(root, None)
}

/// origin at `position` (a STATE position text; None = the hero's own). Twin: python explore._origin(root, position).
pub(crate) fn origin_at(root: &Path, position: Option<&str>) -> String {
    let h = position.map_or_else(|| pos(root).0, crate::world::world::here);
    if h.starts_with("room:") {
        if let Some(r) = room(root, &h) {
            return dungeon(root, &text_of(&r["dungeon"])).map(|x| text_of(&x["place"])).unwrap_or_default();
        }
    }
    find(root, &h)
}

/// Known routes touching a place (default: here), each with `to` = the other end.
pub fn routes(root: &Path, place: Option<&str>) -> Vec<Value> {
    let pid = place.filter(|x| !x.is_empty()).map(String::from).unwrap_or_else(|| origin(root));
    rows(root, "route", "WHERE a=?1 OR b=?1", &[&pid]).into_iter().map(|mut r| {
        r["to"] = if r["a"] == pid.as_str() { r["b"].clone() } else { r["a"].clone() };
        r
    }).collect()
}

/// Places fast travel may reach: home, here, and both ends of every walked route (sorted).
pub fn known(root: &Path) -> Vec<String> {
    let home = crate::core::store::save_of(root).and_then(|sv| sv.get(crate::world::world::DOC))
        .map(|b| crate::world::world::parse(&String::from_utf8_lossy(&b)).home).unwrap_or_default();
    let mut set: BTreeSet<String> = [home, origin(root)].into_iter().collect();
    set.extend(visited(root));
    for r in rows(root, "route", "WHERE walked > 0", &[]) {
        set.insert(text_of(&r["a"]));
        set.insert(text_of(&r["b"]));
    }
    set.into_iter().filter(|x| !x.is_empty()).collect()
}

/// Places the hero has stood in (meta explore_visited, written by note_visit).
fn visited(root: &Path) -> Vec<String> {
    crate::core::store::save_of(root).and_then(|s| s.meta("explore_visited")).unwrap_or_default()
        .split(',').filter(|x| !x.is_empty()).map(String::from).collect()
}

/// B6: the place the hero stands in joins the visited set, however the turn moved them (narration, a scene move, a
/// road). engine records() calls it after each saved turn, so the pack-start place counts too.
pub fn note_visit(root: &Path) {
    let here = origin(root);
    let mut have = visited(root);
    if here.is_empty() || have.contains(&here) { return; }
    if let Some(sv) = crate::core::store::save_of(root) {
        have.push(here);
        let _ = sv.set_meta("explore_visited", Some(have.join(",").as_str()));
    }
}

/// Shortest route chain a -> b (Dijkstra by minutes; ties: lower place id first). [] = unreachable. A place inside
/// another uses the roads of the places around it, at both ends and any depth: a free step up the place tree, never up
/// to a place holding both ends (a road is still needed). Only real routes come back (the free steps are not legs).
/// Twin: python explore._path.
fn path(root: &Path, a: &str, b: &str) -> Vec<Value> {
    let chain = |x: &str| -> Vec<String> {
        let c: Vec<String> = crate::core::store::save_of(root)
            .map(|sv| crate::world::world::chain_rows(&sv, x).into_iter().map(|p| p.id).collect()).unwrap_or_default();
        if c.is_empty() { vec![x.to_string()] } else { c }
    };
    let (ca, cb) = (chain(a), chain(b));
    let mut rs = rows(root, "route", "", &[]);
    for (c, o) in [(&ca, &cb), (&cb, &ca)] {
        for w in c.windows(2).filter(|w| !o.contains(&w[1])) {
            rs.push(json!({"a": w[0], "b": w[1], "minutes": 0, "up": 1}));
        }
    }
    let mut nodes: BTreeSet<String> = rs.iter().flat_map(|r| [text_of(&r["a"]), text_of(&r["b"])]).collect();
    nodes.insert(a.to_string());
    let (mut dist, mut prev, mut done) = (BTreeMap::from([(a.to_string(), 0i64)]), BTreeMap::<String, (String, Value)>::new(), BTreeSet::new());
    loop {
        let mut cur: Option<String> = None;
        for x in &nodes {
            if let (Some(dx), false) = (dist.get(x), done.contains(x)) {
                if cur.as_ref().map_or(true, |c| *dx < dist[c]) {
                    cur = Some(x.clone());
                }
            }
        }
        let Some(cur) = cur.filter(|c| c != b) else { break };
        done.insert(cur.clone());
        for r in &rs {
            let (ra, rb) = (text_of(&r["a"]), text_of(&r["b"]));
            if cur != ra && cur != rb {
                continue;
            }
            let nxt = if ra == cur { rb } else { ra };
            let nd = dist[&cur] + r["minutes"].as_i64().unwrap_or(0);
            if dist.get(&nxt).map_or(true, |x| nd < *x) {
                dist.insert(nxt.clone(), nd);
                prev.insert(nxt, (cur.clone(), r.clone()));
            }
        }
    }
    let (mut out, mut at) = (vec![], b.to_string());
    while let Some((cur, r)) = prev.get(&at) {
        if r.get("up").is_none() {
            let mut leg = r.clone();
            leg["from"] = json!(cur);
            leg["to"] = json!(at);
            out.insert(0, leg);
        }
        at = cur.clone();
    }
    if at == a && b != a { out } else { vec![] }
}

/// A leg's road minutes; the first leg toward road0 (STATE position road=: the hero stopped on it) is half done.
/// Shared by travel and road_minutes. Twin: python explore._left.
fn left(r: &Value, i: usize, road0: &str) -> i64 {
    let m = r["minutes"].as_i64().unwrap_or(0);
    if i == 0 && r["to"] == road0 { m / 2 } else { m }
}

/// Travel time a -> b along known roads (path legs, travel's per-leg rounding at the clamped speed); 0 = no road.
/// road0 = the road the hero stopped on (left: half done, as travel). engine's travel-time floor: a saved move between
/// two places a road joins takes at least this long. Twin: python explore.road_minutes.
pub fn road_minutes(root: &Path, a: &str, b: &str, speed_pct: i64, road0: &str) -> i64 {
    if a.is_empty() || b.is_empty() || a == b {
        return 0;
    }
    let fx = |h: &str, b: i64| crate::power::skillfx::vali(root, h, b, None);
    let speed = speed_pct.min(fx("explore.speed_max", n("speed_max"))).max(fx("explore.speed_min", n("speed_min")));
    path(root, a, b).iter().enumerate().map(|(i, r)| ((left(r, i, road0) * 100 + speed - 1) / speed).max(1)).sum()
}

/// The travel-time floor's line (shown after the scene, the turn's clock row, the next CODE FACTS): road = the road's
/// minutes a -> b, spent = what the turn itself took; the clock already moved on. Twin: python explore.floor_note.
pub fn floor_note(root: &Path, a: &str, b: &str, road: i64, spent: i64) -> String {
    let cal = crate::core::clock::calendar(root);
    let span = |m: i64| crate::core::clock::span_text(m, &cal);
    fill(&s("floor_note"), &[("tag", s("floor_tag")), ("from", name(root, a)), ("to", name(root, b)), ("road", span(road)),
        ("spent", span(spent)), ("added", span(road - spent)),
        ("date", crate::core::clock::render(crate::core::clock::now(root), &cal))])
}

/// /why: the travel-time floor lines code recorded in a turn file's deltas (default: the last turn). Twin: python
/// explore.floor_lines.
pub fn floor_lines(root: &Path, turn: Option<i64>) -> Vec<String> {
    let n = turn.unwrap_or_else(|| crate::core::records::turn_no(&state(root)) as i64);
    let rd = |p: String| crate::core::store::read_to_string(&root.join(p)).unwrap_or_default();
    let text = Some(rd(format!("TURNS/{n:04}.md"))).filter(|t| !t.is_empty()).unwrap_or_else(|| rd(format!("TURNS/T{n:04}.md")));
    let tag = s("floor_tag");
    text.split('\n').map(crate::core::records::cells).filter(|c| c.len() > 2 && c[2].starts_with(&tag)).map(|c| c[2].clone()).collect()
}

fn seed_cursor(root: &Path, seed: Option<u32>, cursor: Option<u32>) -> (u32, u32) {
    let seed = seed.unwrap_or_else(|| crate::games::diceledger::seed_of(root));
    let cursor = cursor.unwrap_or_else(|| {
        let st = state(root);
        let c = get_f(&st, "rng_cursor").trim();
        if !c.is_empty() && c.chars().all(|x| x.is_ascii_digit()) { c.parse().unwrap_or(0) } else { 0 }
    });
    (seed, cursor)
}

fn roll(root: &Path, action: &str, stakes: &str, target: i64, cap: i64, seed: u32, cursor: u32) -> Value {
    let luck = crate::social::karma::tilt(root, "luck");   // karma.md: event luck, +-1 at band 2+
    let plan = json!({"checks": [{"actor": "road", "action": action, "stakes": stakes, "capability": cap, "situational": luck,
        "target": target, "opposed_by": "", "opp_capability": 0, "opp_situational": 0}]});
    crate::core::pipeline::roll_checks(&plan, seed, cursor).into_iter().next().unwrap_or(Value::Null)
}

/// Eat up to `want` carried rations through needs::eat (hunger drops). -> (eaten, Records ops, one per item).
fn rations(root: &Path, want: i64) -> (i64, Vec<Value>) {
    let words = strs(&d()["ration_words"]);
    let (mut eaten, mut ops) = (0, vec![]);
    for it in crate::items::charsheet::parse(root).items {
        let low = it.item.to_lowercase();
        if !words.iter().any(|w| low.contains(w.as_str())) {
            continue;
        }
        let mut k = 0;
        while eaten < want && k < it.qty && crate::world::needs::eat(root, &it.item, None, 0.0).get("error").is_none() {
            k += 1;
            eaten += 1;
        }
        if k > 0 {
            ops.push(json!({"op": "item", "name": it.item, "qty": -k, "why": "rations on the road (explore, code)"}));
        }
    }
    (eaten, ops)
}

/// A trip from here to a world place along known routes (python explore.travel). speed_pct = the mount hook (100 on
/// foot, 200 = twice as fast; clamped). -> {from, to, legs, planned, minutes, arrived, at, road, encounter, rolls
/// (pipeline outcomes for diceledger::append), drawn, cursor, rations, short, hunger, fatigue, ops, note} or {error}.
pub fn travel(root: &Path, to: &str, speed_pct: i64, seed: Option<u32>, cursor: Option<u32>, level: Option<&str>, capability: i64) -> Value {
    let a = origin(root);
    if a.is_empty() {
        return json!({"error": "the hero is not at a world place"});
    }
    let b = find(root, &txt(&json!(to)));
    if b.is_empty() || b == a {
        return json!({"error": format!("'{to}' is not another world place")});
    }
    let pth = path(root, &a, &b);
    if pth.is_empty() {
        return json!({"error": format!("no known route from {} to {} (the AI can add one)", name(root, &a), name(root, &b))});
    }
    if pth.len() > 1 && !known(root).contains(&b) {
        return json!({"error": format!("fast travel goes only to places the hero has been; {} is not one yet", name(root, &b))});
    }
    let fx = |h: &str, b: i64| crate::power::skillfx::vali(root, h, b, None);
    let speed = speed_pct.min(fx("explore.speed_max", n("speed_max"))).max(fx("explore.speed_min", n("speed_min")));
    let (seed, cursor) = seed_cursor(root, seed, cursor);
    let lv = level.unwrap_or_else(|| crate::world::difficulty::read(root));
    let (mut legs, mut rolls, mut cum, mut stop, mut enc): (Vec<Value>, Vec<Value>, i64, Option<i64>, String) = (vec![], vec![], 0, None, String::new());
    let road0 = pos(root).1;
    for (i, r) in pth.iter().enumerate() {
        let lm = ((left(r, i, &road0) * 100 + speed - 1) / speed).max(1); // going on after a stop: half done
        let dg = r["danger"].as_i64().unwrap_or(0);
        let mut result = String::new();
        if dg > 0 {
            let tgt = crate::world::difficulty::adjust_target(fx("explore.danger_target", d()["danger_target"][dg as usize].as_i64().unwrap_or(0)), lv);
            let o = roll(root, &format!("the road to {}", name(root, &text_of(&r["to"]))), "safe passage or an encounter", tgt,
                         capability, seed, cursor + crate::core::pipeline::drawn(&rolls));
            result = d()["roll_result"][o["degree"].as_str().unwrap_or("")].as_str().unwrap_or("quiet").to_string();
            rolls.push(o);
        }
        legs.push(json!({"from": r["from"], "to": r["to"], "minutes": lm, "danger": dg, "result": result}));
        if !result.is_empty() && result != "quiet" {
            (stop, enc) = (Some(cum + lm / 2), result);
            break;
        }
        cum += lm;
    }
    let planned = stop.unwrap_or(cum);
    let shift = lead_int(get_f(&state(root), SHIFT)).unwrap_or(0); // a skill's travel-time effect (apply_system), used up now
    let planned = if planned != 0 { (planned + shift).max(1) } else { planned };
    let (t0, cal) = (crate::core::clock::now(root), crate::core::clock::calendar(root));
    let kind = if planned <= n("local_max") { "travel_local" } else { "travel_far" };
    let res = match crate::core::clock::pass_time(root, &planned.max(1).to_string(), kind) {
        Ok(p) => p,
        Err(e) => return json!({"error": e}),
    };
    let used = res.minutes;
    crate::world::needs::tick(root, t0, t0 + used);
    let (mut at, mut road, mut cum) = (a.clone(), String::new(), 0);
    for leg in &legs {
        let lm = leg["minutes"].as_i64().unwrap_or(0);
        let quiet = matches!(leg["result"].as_str(), Some("") | Some("quiet"));
        if quiet && cum + lm <= used - shift { // the shift is not distance
            cum += lm;
            at = text_of(&leg["to"]);
            let mut xy = [text_of(&leg["from"]), at.clone()];
            xy.sort();
            let w = rows(root, "route", "WHERE a=?1 AND b=?2", &[&xy[0], &xy[1]]).first().and_then(|r| r["walked"].as_i64()).unwrap_or(0);
            set(root, "route", "a=? AND b=?", &[xy[0].as_str(), xy[1].as_str()], &[("walked", json!(w + 1))]);
        } else {
            road = text_of(&leg["to"]);
            break;
        }
    }
    if road.is_empty() { // every road walked: the steps down the place tree to the goal are free
        at = b.clone();
    }
    let mut want = used.div_euclid(fx("explore.ration_every", n("ration_every")).max(1));
    want -= want * crate::power::ladder::efficiency(root, d()["skills"]["travel"]["rations"].as_str().unwrap_or(""), "") / 100;   // skill-ladder.md: survive
    let (eaten, rops) = rations(root, want);
    let v = crate::world::needs::values(root);
    let via = if pth.len() > 1 {
        fill(&s("via"), &[("via", pth[..pth.len() - 1].iter().map(|x| name(root, &text_of(&x["to"]))).collect::<Vec<_>>().join(", "))])
    } else { String::new() };
    let encn = match rolls.last().filter(|_| !enc.is_empty()) {
        Some(h) => fill(&s(&format!("enc_{enc}")), &[("road", name(root, &road)), ("total", h["total"].to_string()), ("target", h["target"].to_string())]),
        None => String::new(),
    };
    let mut rn = if eaten > 0 { fill(&s("rations_note"), &[("n", eaten.to_string())]) } else { String::new() };
    if want > eaten {
        rn += &fill(&s("short_note"), &[("n", (want - eaten).to_string())]);
    }
    let note = fill(&s("travel_note"), &[
        ("from", name(root, &a)), ("to", name(root, &b)), ("via", via),
        ("spent", crate::core::clock::span_text(used, &cal)),
        ("mode", if speed != 100 { fill(&s("mode"), &[("speed", speed.to_string())]) } else { String::new() }),
        ("where", fill(&s(if road.is_empty() { "arrived" } else { "on_road" }), &[("at", name(root, &at)), ("road", name(root, &road))])),
        ("enc", encn), ("rations", rn), ("hunger", crate::world::needs::stage_name("hunger", v.hunger)),
        ("fatigue", crate::world::needs::stage_name("fatigue", v.fatigue))]) + "\n" + &res.note; // live 12-16: words, never meter numbers
    let posv = if road.is_empty() { format!("location={at}") } else { format!("location={at}, road={road}") };
    let drawn = crate::core::pipeline::drawn(&rolls);
    let mut ops = vec![json!({"op": "field", "file": "STATE.md", "key": "position", "value": posv})];
    ops.extend(rops);
    if shift != 0 {
        ops.push(json!({"op": "field", "file": "STATE.md", "key": SHIFT, "value": "0"}));
    }
    json!({"from": a, "to": b, "legs": legs, "planned": planned, "minutes": used, "arrived": at == b, "at": at, "road": road,
           "encounter": enc, "rolls": rolls, "drawn": drawn, "cursor": cursor + drawn, "rations": eaten, "short": want - eaten,
           "hunger": v.hunger, "fatigue": v.fatigue, "note": note, "ops": ops})
}

/// STATE field: minutes the next trip gains (+) or saves (-), set by a skill use.
pub const SHIFT: &str = "travel_shift";

/// python needs._int: the first -?\d+ in the text.
fn lead_int(s: &str) -> Option<i64> {
    let b = s.as_bytes();
    let i = b.iter().position(|c| c.is_ascii_digit())?;
    let st = if i > 0 && b[i - 1] == b'-' { i - 1 } else { i };
    let e = b[i..].iter().position(|c| !c.is_ascii_digit()).map_or(b.len(), |k| i + k);
    s[st..e].parse().ok()
}

/// skillfx.md must-fix 5: a skill use's travel op (sizes clamped by the skill's envelope): minutes -> the next trip
/// takes that many minutes more / less (STATE travel_shift, used up by travel); distance / reach -> the known routes
/// up to that many hops from here are named. -> {ops, note} / {story}.
pub fn apply_system(root: &Path, op: &Value) -> Value {
    let mins = crate::power::skillfx::sys_n(op, &["minutes", "duration"], 0);
    let hops = crate::power::skillfx::sys_n(op, &["distance", "reach"], 0);
    if mins == 0 && hops == 0 {
        return json!({"story": true});
    }
    let (mut ops, mut notes) = (vec![], vec![]);
    if mins != 0 {
        let total = lead_int(get_f(&state(root), SHIFT)).unwrap_or(0) + mins;
        ops.push(json!({"op": "field", "file": "STATE.md", "key": SHIFT, "value": total.to_string(), "why": "skillfx travel"}));
        notes.push(crate::power::skillfx::sys_text("sys_travel", &[("minutes", &format!("{total:+}"))]));
    }
    if hops > 0 {
        let o = origin(root);
        let (mut seen, mut edge) = (BTreeSet::from([o.clone()]), vec![o.clone()]);
        for _ in 0..hops {
            edge = edge.iter().flat_map(|p| routes(root, Some(p))).map(|r| text_of(&r["to"])).filter(|t| !seen.contains(t)).collect();
            seen.extend(edge.iter().cloned());
        }
        let mut names: Vec<String> = seen.iter().filter(|x| **x != o).map(|x| name(root, x)).collect();
        names.sort();
        let list = if names.is_empty() { "-".to_string() } else { names.join(", ") };
        notes.push(crate::power::skillfx::sys_text("sys_reach", &[("n", &hops.to_string()), ("list", &list)]));
    }
    json!({"ops": ops, "note": notes.join(" ")})
}

/// The AI's own surprise on the road / in a dungeon: {what, harm (bool)} (python explore.stir). Harmful = a seeded
/// roll decides hurt / grazed / avoided; at most one harmful stir per stir_every minutes. -> {what, harm, roll, drawn,
/// cursor, result, note} or {error}.
pub fn stir(root: &Path, p: &Value, seed: Option<u32>, cursor: Option<u32>, level: Option<&str>, capability: i64) -> Value {
    let what = txt(&p["what"]);
    if !p.is_object() || what.is_empty() {
        return json!({"error": "stir: needs {what, harm}"});
    }
    let (seed, cursor) = seed_cursor(root, seed, cursor);
    if p["harm"].as_bool() != Some(true) {
        return json!({"what": what, "harm": false, "roll": null, "drawn": 0, "cursor": cursor, "result": "none",
                      "note": fill(&s("stir_none"), &[("what", what.clone())])});
    }
    let now = crate::core::clock::now(root);
    let sv = crate::core::store::save_of(root);
    let last = sv.as_ref().and_then(|x| x.meta("explore_stir")).filter(|x| !x.is_empty() && x.chars().all(|c| c.is_ascii_digit()))
        .and_then(|x| x.parse::<i64>().ok());
    if let Some(l) = last.filter(|l| now - l < n("stir_every")) {
        return json!({"error": fill(&s("stir_wait"), &[("span", crate::core::clock::span_text(l + n("stir_every") - now, &crate::core::clock::calendar(root)))])});
    }
    let dg = routes(root, None).iter().filter_map(|r| r["danger"].as_i64()).fold(1, i64::max);
    let lv = level.unwrap_or_else(|| crate::world::difficulty::read(root));
    let tgt = crate::world::difficulty::adjust_target(crate::power::skillfx::vali(root, "explore.danger_target", d()["danger_target"][dg as usize].as_i64().unwrap_or(0), None), lv);
    let o = roll(root, &format!("stirred: {what}"), "harm or none", tgt, capability, seed, cursor);
    let result = d()["stir_result"][o["degree"].as_str().unwrap_or("")].as_str().unwrap_or("avoided").to_string();
    if let Some(x) = &sv {
        let _ = x.set_meta("explore_stir", Some(now.to_string().as_str()));
    }
    let k = o["dice"].as_array().map_or(0, |x| x.len()) as u32;
    let note = fill(&s("stir_roll"), &[("what", what.clone()), ("total", o["total"].to_string()), ("target", o["target"].to_string()),
                                       ("result", result.clone())]);
    json!({"what": what, "harm": true, "roll": o, "drawn": k, "cursor": cursor + k, "result": result, "note": note})
}

// ---------------------------------------------------------------- CODE FACTS + prompts

fn room_label(r: &Value) -> String {
    let key = text_of(&r["key"]);
    format!("{} \"{}\"{}{}", r["num"], text_of(&r["name"]), if key.is_empty() { String::new() } else { format!(" [locked: {key}]") },
            if r["cleared"].as_i64().unwrap_or(0) != 0 { " [cleared]" } else { "" })
}

fn sum_cleared(rs: &[Value]) -> i64 {
    rs.iter().map(|x| x["cleared"].as_i64().unwrap_or(0)).sum()
}

/// CODE FACTS provider (integration: `clock::register(explore::facts_lines)`): the room the hero is in (or the
/// dungeons at this place), the road the hero is on, and the known roads from here.
pub fn facts_lines(root: &Path) -> String {
    if crate::core::store::save_of(root).is_none() {
        return String::new();
    }
    let ((h, road), mut lines) = (pos(root), vec![]);
    if let Some(r) = room(root, &h).filter(|_| h.starts_with("room:")) {
        let dg = dungeon(root, &text_of(&r["dungeon"])).unwrap_or(Value::Null);
        let rs = dg["rooms"].as_array().cloned().unwrap_or_default();
        let fl = r["floor"].as_i64().unwrap_or(0);
        let ways: Vec<String> = rs.iter().filter(|x| x["id"] != r["id"] && {
            let xf = x["floor"].as_i64().unwrap_or(0);
            xf == fl || (xf == fl + 1 && x["num"].as_i64() == Some(1))
        }).map(|x| {
            let xf = x["floor"].as_i64().unwrap_or(0);
            (if xf != fl { format!("floor {xf} room ") } else { "room ".to_string() }) + &room_label(x)
        }).collect();
        let floors = strs(&dg["floors"]);
        let state = if r["state"] == "stub" { s("fact_stub") } else if r["cleared"].as_i64().unwrap_or(0) != 0 { "cleared".into() } else { "not cleared".into() };
        lines.push(fill(&s("fact_room"), &[
            ("dungeon", text_of(&dg["name"])), ("theme", text_of(&dg["theme"])), ("boss", text_of(&dg["boss"])),
            ("state", text_of(&dg["state"])), ("floor", fl.to_string()), ("floors", floors.len().to_string()),
            ("floor_name", floors.get((fl - 1).max(0) as usize).cloned().unwrap_or_default()), ("num", r["num"].to_string()),
            ("room", text_of(&r["name"])), ("room_state", state), ("cleared", sum_cleared(&rs).to_string()),
            ("total", rs.len().to_string()), ("exits", if ways.is_empty() { "-".into() } else { ways.join("; ") })]));
        if r["state"] == "filled" {
            let c = &r["contents"];
            let mut kv = vec![("desc", text_of(&c["desc"]))];
            kv.extend(ROOM_KEYS.iter().map(|k| { let x = strs(&c[*k]).join(", "); (*k, if x.is_empty() { "-".to_string() } else { x }) }));
            lines.push(fill(&s("fact_contents"), &kv));
        }
        return lines.join("\n");
    }
    let here = origin(root);
    for dg in rows(root, "dungeon", "WHERE place=?1", &[&here]) {
        let did = text_of(&dg["id"]);
        let rs = rows(root, "room", "WHERE dungeon=?1", &[&did]);
        lines.push(fill(&s("fact_dungeon"), &[
            ("place", name(root, &here)), ("name", text_of(&dg["name"])), ("theme", text_of(&dg["theme"])),
            ("state", text_of(&dg["state"])), ("cleared", sum_cleared(&rs).to_string()), ("total", rs.len().to_string()),
            ("entrance", rs.first().map(|x| text_of(&x["id"])).unwrap_or_default())]));
    }
    if !road.is_empty() {
        lines.push(fill(&s("fact_road"), &[("at", name(root, &here)), ("road", name(root, &road))]));
    }
    let rs = routes(root, Some(here.as_str()));
    if !rs.is_empty() {
        let cal = crate::core::clock::calendar(root);
        let words = strs(&d()["danger_words"]);
        let list: Vec<String> = rs.iter().map(|x| format!("{} ({}, {}{})", name(root, &text_of(&x["to"])),
            crate::core::clock::span_text(x["minutes"].as_i64().unwrap_or(0), &cal),
            words.get(x["danger"].as_i64().unwrap_or(0) as usize).cloned().unwrap_or_default(),
            if x["walked"].as_i64().unwrap_or(0) != 0 { ", walked" } else { "" })).collect();
        lines.push(fill(&s("fact_routes"), &[("at", name(root, &here)), ("routes", list.join("; "))]));
    }
    lines.join("\n")
}

fn prompt(id: &str, root: &Path, extra: Vec<(&str, String)>) -> String {
    let h = name(root, &origin(root));
    let mut kv = vec![("era", text_of(&tmpl(root)["key"])), ("here", if h.is_empty() { "-".into() } else { h })];
    kv.extend(extra);
    fill(crate::ai::prompts::get(id), &kv)
}

/// The dungeon outline instructions (prompts/explore/outline.md). Panics until make_promptpack.py sealed it.
pub fn outline_prompt(root: &Path, place: Option<&str>) -> String {
    let pl = place.filter(|x| !x.is_empty()).map(String::from).unwrap_or_else(|| origin(root));
    prompt("explore/outline", root, vec![("place", if pl.is_empty() { "-".into() } else { pl }),
        ("max_floors", n("max_floors").to_string()), ("max_rooms", n("max_rooms").to_string())])
}

/// The AI's `dungeon` op without floors (sighted, not yet outlined): remember the place (game.db meta dungeon_ask) so
/// the idle wave asks the dungeon architect (outline_prompt) -> discover. -> {note}. Twin: python ask_outline.
pub fn ask_outline(root: &Path, p: &Value) -> Value {
    let given = p["place"].as_str().unwrap_or("").trim().to_string();
    let place = if given.is_empty() { origin(root) } else { given };
    if let Some(sv) = crate::core::store::save_of(root) {
        let _ = sv.set_meta("dungeon_ask", Some(if place.is_empty() { "-" } else { place.as_str() }));
    }
    json!({"note": fill(&s("outline_asked"), &[("place", if place.is_empty() { "here".into() } else { place })])})
}

/// The pending outline ask as the full prompt + CODE FACTS, cleared once read; "" = none. Twin: python outline_ask.
pub fn outline_ask(root: &Path) -> String {
    let Some(sv) = crate::core::store::save_of(root) else { return String::new() };
    let place = sv.meta("dungeon_ask").unwrap_or_default();
    if place.is_empty() {
        return String::new();
    }
    let _ = sv.set_meta("dungeon_ask", Some(""));
    format!("{}\n\n{}", outline_prompt(root, Some(if place == "-" { "" } else { place.as_str() })), crate::core::clock::code_facts(root))
}

/// The architect's reply -> discover; its errors (the ask retries once with them). Twin: python keep_outline.
pub fn keep_outline(root: &Path, text: &str) -> Vec<String> {
    let p = crate::social::crew::objects(text).iter().map(|j| j.to_value()).find(|v| v.is_object()).unwrap_or(Value::Null);
    discover(root, &p)["errors"].as_array().into_iter().flatten().filter_map(|x| x.as_str().map(String::from)).collect()
}

/// The room fill instructions (prompts/explore/room.md) for a stub room, "" when it is not one.
pub fn room_prompt(root: &Path, rid: &str) -> String {
    let Some(r) = room(root, rid).filter(|r| r["state"] == "stub") else { return String::new() };
    let dg = dungeon(root, &text_of(&r["dungeon"])).unwrap_or(Value::Null);
    let fl = r["floor"].as_i64().unwrap_or(1);
    let keys: BTreeSet<String> = dg["rooms"].as_array().into_iter().flatten().map(|x| text_of(&x["key"])).filter(|k| !k.is_empty()).collect();
    let mut kv = vec![("room", text_of(&r["name"])), ("num", r["num"].to_string()), ("floor", fl.to_string()),
        ("floor_name", strs(&dg["floors"]).get((fl - 1).max(0) as usize).cloned().unwrap_or_default()),
        ("dungeon", text_of(&dg["name"])), ("theme", text_of(&dg["theme"])),
        ("boss", if r["final"].as_i64().unwrap_or(0) != 0 { text_of(&dg["boss"]) } else { "-".into() }),
        ("keys", if keys.is_empty() { "-".into() } else { keys.into_iter().collect::<Vec<_>>().join(", ") })];
    let maxes = [("max_foes", "foes"), ("max_traps", "traps"), ("max_items", "items"), ("max_keys", "keys")];
    kv.extend(maxes.iter().map(|(p, k)| (*p, d()["room_max"][*k].to_string())));
    prompt("explore/room", root, kv)
}

/// The road proposal instructions (prompts/explore/routes.md).
pub fn routes_prompt(root: &Path) -> String {
    prompt("explore/routes", root, vec![("danger_words", strs(&d()["danger_words"]).join(", "))])
}

// ---------------------------------------------------------------- tests (parity with explore.py)

#[cfg(test)]
mod tests {
    use super::*;
    const V: &str = include_str!("../../../python/rpgtui/data/explore_vectors.json");

    /// The scenario stands in for Records: write the position op straight into STATE.md.
    fn put_pos(dir: &Path, value: &str) {
        let st = crate::core::store::read_to_string(&dir.join("STATE.md")).unwrap();
        let old = st.split('\n').find(|x| x.starts_with("| position |")).unwrap().to_string();
        crate::core::store::write(&dir.join("STATE.md"), st.replace(&old, &format!("| position | {value} |"))).unwrap();
    }

    #[test]
    fn explore_scenario() {
        let v: Value = serde_json::from_str(V).unwrap();
        let (sc, w) = (&v["scenario"], &v["want"]);
        let dir = std::env::temp_dir().join(format!("lb_explore_{}", std::process::id())).join("vale");
        let _ = std::fs::remove_dir_all(&dir);
        let save = crate::core::store::Save::open(&dir).unwrap();
        assert!(crate::world::world::store_world(&save, &v["world"], None).unwrap().is_empty());
        for (nm, text) in sc["files"].as_object().unwrap() {
            crate::core::store::write(&dir.join(nm), text.as_str().unwrap()).unwrap();
        }
        let chk = |k: &str, got: Value| assert_eq!(got, w[k], "{k}");
        let seed = sc["seed"].as_u64().unwrap() as u32;
        let mut cur = 0u32;
        chk("routes", json!(sc["routes"].as_array().unwrap().iter().map(|p| add_route(&dir, p)).collect::<Vec<_>>()));
        chk("facts0", json!(facts_lines(&dir)));
        let mut trips = vec![];
        for t in sc["trips"].as_array().unwrap() {
            let r = travel(&dir, t[0].as_str().unwrap(), t[1].as_i64().unwrap(), Some(seed), Some(cur), None, 0);
            if let Some(c) = r["cursor"].as_u64() {
                cur = c as u32;
            }
            if let Some(p) = r["ops"][0]["value"].as_str() {
                put_pos(&dir, p);
            }
            trips.push(r);
        }
        chk("trips", json!(trips));
        // the travel-time floor's road time (engine-fixes-2026-12-15.md): places inside places use the roads around them
        // [a, b, speed(, road0)]: a stop on the road (position road=) leaves its first leg half done
        chk("road_minutes", json!(sc["road_minutes"].as_array().unwrap().iter()
            .map(|r| road_minutes(&dir, r[0].as_str().unwrap(), r[1].as_str().unwrap(), r[2].as_i64().unwrap(), r[3].as_str().unwrap_or("")))
            .collect::<Vec<_>>()));
        chk("floor_note", json!(floor_note(&dir, "loc:greyhold-gate", "village:fenwick", w["road_minutes"][0].as_i64().unwrap(), 15)));
        chk("known", json!(known(&dir)));
        chk("facts1", json!(facts_lines(&dir)));
        let mut stirs = vec![];
        for p in sc["stirs"].as_array().unwrap() {
            let r = stir(&dir, p, Some(seed), Some(cur), None, 0);
            if let Some(c) = r["cursor"].as_u64() {
                cur = c as u32;
            }
            stirs.push(r);
        }
        chk("stirs", json!(stirs));
        chk("discover", json!(sc["dungeons"].as_array().unwrap().iter().map(|p| discover(&dir, p)).collect::<Vec<_>>()));
        // a sighted dungeon (no floors): the outline ask waits in meta, is read once, the reply goes through discover
        assert!(ask_outline(&dir, &json!({"name": "a ruin"}))["note"].as_str().unwrap().contains("architect"));
        let ask = outline_ask(&dir);
        assert!(ask.starts_with("You are the dungeon architect") && outline_ask(&dir).is_empty(), "{ask}");
        assert_eq!(keep_outline(&dir, "no json here"), vec!["dungeon: needs a JSON object".to_string()]);
        let mut steps = vec![];
        for st in sc["steps"].as_array().unwrap() {
            let (op, rid, data) = (st[0].as_str().unwrap(), st[1].as_str().unwrap(), &st[2]);
            let r = match op {
                "files" => {
                    for (nm, text) in data.as_object().unwrap() {
                        crate::core::store::write(&dir.join(nm), text.as_str().unwrap()).unwrap();
                    }
                    continue;
                }
                "enter" => enter(&dir, rid),
                "fill" => fill_room(&dir, rid, data),
                "clear" => clear(&dir, rid),
                _ => json!(facts_lines(&dir)),
            };
            if op == "enter" {
                if let Some(p) = r["ops"][0]["value"].as_str() {
                    put_pos(&dir, p);
                }
            }
            steps.push(r);
        }
        chk("steps", json!(steps));
        chk("doc", json!(String::from_utf8(save.get(DOC).unwrap()).unwrap()));
        let before: Vec<Vec<Value>> = T.iter().map(|(t, _)| rows(&dir, t, "", &[])).collect();
        save.con().execute_batch("DROP TABLE dungeon; DROP TABLE room; DROP TABLE route").unwrap();
        let after: Vec<Vec<Value>> = T.iter().map(|(t, _)| rows(&dir, t, "", &[])).collect();
        chk("reimport", json!(after == before));
        save.close();
        drop(save);
        crate::core::store::rm_tree(dir.parent().unwrap());
    }
}
