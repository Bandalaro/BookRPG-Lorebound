//! Arena ladder + races (docs/features/arena-races.md, Phase 3 wave 3). Combat stays an AI exchange; code keeps the
//! numbers: the hero's arena rank, AI-invented foes with a code-set tier + capability, bouts booked on the code clock,
//! `pin` (the foe's capability in the plan's opposed checks), `score` (the turn's rolled outcomes -> points, purse +
//! title / reaction hooks); races with code-rated rivals, exact fair odds, bets and seeded legs. Own tables
//! (ensure_schema) + ARENA.md mirror. Tuning + text: python/rpgtui/data/arena.json. Twin: python rpgtui/games/arena.py
//! (vectors data/arena_vectors.json).
#![allow(dead_code)] // the integration agent wires the callers
use crate::core::store::Save;
use rusqlite::types::ValueRef;
use rusqlite::{params, Connection, ToSql};
use serde_json::{json, Map, Value};
use std::path::Path;
use std::sync::{Arc, OnceLock};

pub(crate) fn d() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/arena.json")).expect("arena.json"))
}

fn needs_d() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/needs.json")).expect("needs.json"))
}

fn default_era() -> &'static str {
    static E: OnceLock<String> = OnceLock::new();
    E.get_or_init(|| {
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/eras.json")).expect("eras.json");
        v["default"].as_str().unwrap_or("medieval").to_string()
    })
}

const S: i64 = 1_000_000_000; // odds fixed point

fn n(k: &str) -> i64 { d()[k].as_i64().unwrap_or(0) }
fn s(k: &str) -> String { d()[k].as_str().unwrap_or("").to_string() }
fn at(k: &str, i: i64) -> i64 { d()[k][i as usize].as_i64().unwrap_or(0) }
fn at_s(k: &str, i: i64) -> String { d()[k][i as usize].as_str().unwrap_or("").to_string() }
fn list_i(k: &str) -> Vec<i64> { d()[k].as_array().into_iter().flatten().filter_map(Value::as_i64).collect() }

const SCHEMA: [&str; 5] = [
    "CREATE TABLE IF NOT EXISTS arena_foe (id TEXT PRIMARY KEY, ord INTEGER, name TEXT, style TEXT, house TEXT, tier INTEGER, wins INTEGER, losses INTEGER)",
    "CREATE TABLE IF NOT EXISTS arena_bout (id TEXT PRIMARY KEY, ord INTEGER, foe TEXT, tier INTEGER, fee INTEGER, purse INTEGER, at INTEGER, state TEXT, hero_pts INTEGER, foe_pts INTEGER)",
    "CREATE TABLE IF NOT EXISTS race (id TEXT PRIMARY KEY, ord INTEGER, name TEXT, kind TEXT, house TEXT, tier INTEGER, fee INTEGER, purse INTEGER, state TEXT, winner TEXT)",
    "CREATE TABLE IF NOT EXISTS race_runner (race TEXT, ord INTEGER, id TEXT, name TEXT, style TEXT, rating INTEGER, odds INTEGER, hero INTEGER, total INTEGER, place INTEGER, PRIMARY KEY (race, id))",
    "CREATE TABLE IF NOT EXISTS race_bet (race TEXT, ord INTEGER, runner TEXT, stake INTEGER, odds INTEGER, paid INTEGER, PRIMARY KEY (race, ord))",
];

pub const DOC: &str = "ARENA.md";
/// (table, arena.json heading key, columns, integer column indexes, ORDER BY)
pub const MIRROR: [(&str, &str, &[&str], &[usize], &str); 5] = [
    ("arena_foe", "doc_foes", &["id", "ord", "name", "style", "house", "tier", "wins", "losses"], &[1, 5, 6, 7], "ord"),
    ("arena_bout", "doc_bouts", &["id", "ord", "foe", "tier", "fee", "purse", "at", "state", "hero_pts", "foe_pts"], &[1, 3, 4, 5, 6, 8, 9], "ord"),
    ("race", "doc_races", &["id", "ord", "name", "kind", "house", "tier", "fee", "purse", "state", "winner"], &[1, 5, 6, 7], "ord"),
    ("race_runner", "doc_runners", &["race", "ord", "id", "name", "style", "rating", "odds", "hero", "total", "place"], &[1, 5, 6, 7, 8, 9], "race, ord"),
    ("race_bet", "doc_bets", &["race", "ord", "runner", "stake", "odds", "paid"], &[1, 3, 4, 5], "race, ord"),
];
const FOE: &str = "id, ord, name, style, house, tier, wins, losses";
const BOUT: &str = "id, ord, foe, tier, fee, purse, at, state, hero_pts, foe_pts";
const RACE: &str = "id, ord, name, kind, house, tier, fee, purse, state, winner";
const RUNNER: &str = "race, ord, id, name, style, rating, odds, hero, total, place";

/// The arena tables (one execute each: never COMMIT an open turn). A save without them fills them from ARENA.md.
pub fn ensure_schema(c: &Connection) {
    if c.query_row("SELECT 1 FROM sqlite_master WHERE type='table' AND name='arena_foe'", [], |_| Ok(())).is_ok() {
        return;
    }
    for q in SCHEMA {
        let _ = c.execute(q, []);
    }
    let body: Vec<u8> = c.query_row("SELECT body FROM doc WHERE path=?1", [DOC], |r| r.get(0)).unwrap_or_default();
    let int = |x: &str| { let d = x.trim_start_matches('-'); !d.is_empty() && d.bytes().all(|b| b.is_ascii_digit()) };
    let mut table: Option<&(&str, &str, &[&str], &[usize], &str)> = None;
    for line in String::from_utf8_lossy(&body).split('\n') {
        if let Some(m) = MIRROR.iter().find(|m| line.trim() == d()[m.1].as_str().unwrap_or("").trim().split('\n').next().unwrap_or("")) {
            table = Some(m);
        }
        let cells: Vec<&str> = line.trim().trim_matches('|').split('|').map(str::trim).collect();
        let Some(&(t, _, cols, ints, _)) = table else { continue };
        if line.starts_with('|') && cells.len() == cols.len() && ints.iter().all(|i| int(cells[*i])) {
            let vals: Vec<rusqlite::types::Value> = cells.iter().enumerate().map(|(i, x)| {
                if ints.contains(&i) { rusqlite::types::Value::Integer(x.parse().unwrap_or(0)) } else { rusqlite::types::Value::Text(x.to_string()) }
            }).collect();
            let qs = vec!["?"; cols.len()].join(", ");
            let _ = c.execute(&format!("INSERT OR REPLACE INTO {t}({}) VALUES ({qs})", cols.join(", ")), rusqlite::params_from_iter(vals));
        }
    }
}

/// Rewrite ARENA.md from the tables (inside the caller's transaction). Twin: arena._save_doc.
fn save_doc(c: &Connection) -> Result<(), String> {
    let mut out = s("doc_head");
    for (t, head, cols, _, order) in MIRROR {
        out += &s(head);
        out += &crate::core::store::md_rows(c, &format!("SELECT {} FROM {t} ORDER BY {order}", cols.join(", ")))?;
    }
    crate::core::store::put_on(c, DOC, out.as_bytes(), None)
}

// ---------------------------------------------------------------- small helpers

fn fill(t: &str, v: &[(&str, String)]) -> String {
    v.iter().fold(t.to_string(), |acc, (k, x)| acc.replace(&format!("{{{k}}}"), x))
}

/// python str() of a JSON value (None for null / missing).
fn py(v: &Value) -> String {
    match v {
        Value::Null => "None".into(),
        Value::String(x) => x.clone(),
        Value::Bool(b) => if *b { "True".into() } else { "False".into() },
        x => x.to_string(),
    }
}

fn db(root: &Path) -> Option<Arc<Save>> {
    let save = crate::core::store::save_of(root)?;
    ensure_schema(&save.con());
    Some(save)
}

/// Rows as JSON objects keyed by column name (python dict(zip(cols, row))).
fn rows(save: &Save, sql: &str, args: &[&dyn ToSql]) -> Vec<Value> {
    let c = save.con();
    let Ok(mut st) = c.prepare(sql) else { return vec![] };
    let names: Vec<String> = st.column_names().iter().map(|x| x.to_string()).collect();
    let out: Vec<Value> = match st.query_map(args, |r| {
        let mut m = Map::new();
        for (i, k) in names.iter().enumerate() {
            let v = match r.get_ref(i)? {
                ValueRef::Integer(x) => json!(x),
                ValueRef::Real(x) => json!(x),
                ValueRef::Text(x) | ValueRef::Blob(x) => json!(String::from_utf8_lossy(x)),
                ValueRef::Null => Value::Null,
            };
            m.insert(k.clone(), v);
        }
        Ok(Value::Object(m))
    }) {
        Ok(it) => it.filter_map(Result::ok).collect(),
        Err(_) => vec![],
    };
    out
}

fn one(save: &Save, sql: &str, args: &[&dyn ToSql]) -> i64 {
    save.con().query_row(sql, args, |r| r.get(0)).unwrap_or(0)
}

fn txt(v: &Value) -> String {
    let t = v.as_str().map(|x| x.split_whitespace().collect::<Vec<_>>().join(" ").replace('|', "/")).unwrap_or_default();
    t.chars().take(n("text_max") as usize).collect::<String>().trim().to_string()
}

fn slug(t: &str) -> String {
    let mut out = String::new();
    for ch in t.to_lowercase().chars() {
        if ch.is_ascii_lowercase() || ch.is_ascii_digit() {
            out.push(ch);
        } else if !out.ends_with('-') {
            out.push('-');
        }
    }
    out.trim_matches('-').to_string()
}

fn template(save: &Save) -> Value {
    let era = save.meta("world_era").unwrap_or_else(|| default_era().to_string());
    crate::world::world::template(&era).or_else(|| crate::world::world::template(default_era())).unwrap_or(Value::Null)
}

/// The era's cheapest lodging + meal: the money unit (= quests day_keep).
fn keep(save: &Save) -> i64 {
    let t = template(save);
    let sv = &t["services"];
    (sv["lodging"]["tiers"][0][1].as_i64().unwrap_or(0) + sv["meal"]["tiers"][0][1].as_i64().unwrap_or(0)).max(1)
}

fn coin_name(save: &Save) -> String { template(save)["coin"].as_str().unwrap_or("").to_string() }

fn state(root: &Path) -> Vec<(String, String)> {
    let t = crate::core::store::read_to_string(&root.join("STATE.md")).unwrap_or_default();
    crate::core::records::state_map_text(&t)
}

fn sget(m: &[(String, String)], k: &str) -> String {
    m.iter().find(|(x, _)| x == k).map(|(_, v)| v.clone()).unwrap_or_default()
}

/// First `-?\d+` in the text (python needs._int).
fn int_of(t: &str) -> Option<i64> {
    let b = t.as_bytes();
    let i = b.iter().position(|c| c.is_ascii_digit())?;
    let j = b[i..].iter().position(|c| !c.is_ascii_digit()).map_or(b.len(), |k| i + k);
    let v: i64 = t[i..j].parse().ok()?;
    Some(if i > 0 && b[i - 1] == b'-' { -v } else { v })
}

/// (resource key, amount) of the hero's money in STATE resources (python needs._coins; = trade.rs coins).
fn coins(root: &Path) -> (String, Option<i64>) {
    let words: Vec<&str> = needs_d()["money_words"].as_array().into_iter().flatten().filter_map(|x| x.as_str()).collect();
    let res = sget(&state(root), "resources");
    let head = res.split(';').next().unwrap_or("");
    for p in head.split(',').map(str::trim).filter(|p| !p.is_empty()) {
        let (k, v) = p.split_once('=').unwrap_or((p, ""));
        let k = k.trim().to_lowercase();
        if words.contains(&k.as_str()) {
            return (k, if v.trim().is_empty() { None } else { int_of(v.split('/').next().unwrap_or("")) });
        }
    }
    (String::new(), None)
}

/// (ops, error) for the hero paying `total` (no money resource in STATE: free, like trade::buy).
fn pay(root: &Path, total: i64, why: &str) -> Result<Vec<Value>, String> {
    let (key, have) = coins(root);
    if let Some(h) = have.filter(|h| !key.is_empty() && *h < total) {
        return Err(fill(&s("err_coins"), &[("coin", key), ("total", total.to_string()), ("have", h.to_string())]));
    }
    Ok(if key.is_empty() { vec![] } else { vec![json!({"op": "stat", "key": key, "delta": -total, "why": why})] })
}

fn gain(root: &Path, total: i64, why: &str) -> Value {
    let key = coins(root).0;
    if key.is_empty() {
        json!({"op": "stat", "key": s("coin_key"), "delta": total, "why": why, "new": true})
    } else {
        json!({"op": "stat", "key": key, "delta": total, "why": why})
    }
}

fn rank(wins: i64, at_k: &str) -> i64 { list_i(at_k).iter().filter(|t| wins >= **t).count().max(1) as i64 }

fn odds_text(o: i64) -> String { format!("{}.{:02}", o / 100, o % 100) }

fn next_ord(save: &Save, table: &str, wh: &str, args: &[&dyn ToSql]) -> i64 {
    one(save, &format!("SELECT COALESCE(MAX(ord), -1) + 1 FROM {table} {wh}"), args)
}

fn gi(v: &Value, k: &str) -> i64 { v[k].as_i64().unwrap_or(0) }
fn gs(v: &Value, k: &str) -> String { v[k].as_str().unwrap_or("").to_string() }

// ---------------------------------------------------------------- arena ladder

fn record(save: &Save) -> (i64, i64) {
    (one(save, "SELECT COUNT(*) FROM arena_bout WHERE state='won'", &[]),
     one(save, "SELECT COUNT(*) FROM arena_bout WHERE state IN ('lost', 'forfeit')", &[]))
}

pub fn hero_rank(root: &Path) -> i64 {
    db(root).map_or(1, |save| rank(record(&save).0, "rank_at"))
}

fn foe(save: &Save, fid: &str) -> Option<Value> {
    rows(save, &format!("SELECT {FOE} FROM arena_foe WHERE id=?1"), params![fid]).into_iter().next()
}

fn booked(save: &Save) -> Option<Value> {
    rows(save, &format!("SELECT {BOUT} FROM arena_bout WHERE state='scheduled' ORDER BY ord"), &[]).into_iter().next()
}

pub(crate) fn live(b: &Option<Value>, now: i64) -> bool {
    b.as_ref().is_some_and(|b| gi(b, "at") <= now && (gi(b, "hero_pts") + gi(b, "foe_pts") > 0 || now <= gi(b, "at") + n("window_minutes")))
}

/// Store an AI-invented foe {id npc:.., name, style?, house?, challenge? easy|even|challenge}; code sets the tier
/// from the hero's rank. Re-adding an id keeps its record. -> {id, name, tier, cap, note} or {error}.
pub fn add_foe(root: &Path, data: &Value) -> Value {
    let Some(save) = db(root) else { return json!({"error": s("err_no_world")}) };
    let fid = data["id"].as_str().unwrap_or("").trim().to_string();
    let name = txt(&data["name"]);
    let ok_id = fid.strip_prefix("npc:").is_some_and(|r| {
        let b = r.as_bytes();
        !b.is_empty() && (b[0].is_ascii_lowercase() || b[0].is_ascii_digit())
            && b.iter().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || *c == b'_' || *c == b'-')
    });
    let mut errs = vec![];
    if !ok_id {
        errs.push(fill(&s("err_foe_id"), &[("id", fid.clone())]));
    }
    if name.is_empty() {
        errs.push(s("err_name"));
    }
    if !errs.is_empty() {
        return json!({"error": errs.join("; ")});
    }
    let ch = data["challenge"].as_str().map(|x| x.trim().to_lowercase()).filter(|x| !x.is_empty()).unwrap_or_else(|| "even".into());
    let tier = (hero_rank(root) + d()["challenge"][&ch].as_i64().unwrap_or(0)).clamp(1, 5);
    let old = foe(&save, &fid);
    let ord = old.as_ref().map_or_else(|| next_ord(&save, "arena_foe", "", &[]), |o| gi(o, "ord"));
    let (w, l) = old.as_ref().map_or((0, 0), |o| (gi(o, "wins"), gi(o, "losses")));
    let (style, house) = (txt(&data["style"]), txt(&data["house"]));
    let _ = save.tx(|c| {
        c.execute(&format!("INSERT OR REPLACE INTO arena_foe({FOE}) VALUES (?1,?2,?3,?4,?5,?6,?7,?8)"),
            params![fid, ord, name, style, house, tier, w, l]).map_err(|x| x.to_string())?;
        save_doc(c)
    });
    let cap = at("foe_cap", tier - 1);
    json!({"id": fid, "name": name, "tier": tier, "cap": cap,
        "note": fill(&s("foe_note"), &[("name", name.clone()), ("id", fid.clone()), ("tier", tier.to_string()), ("cap", cap.to_string())])})
}

/// Book a bout vs `fid` at bout_hour on the first day at least lead_minutes ahead; the fee is paid now.
/// -> {bout, foe, tier, at, when, fee, purse, ops, note} or {error}.
pub fn book(root: &Path, fid: &str, now: Option<i64>) -> Value {
    let Some(save) = db(root) else { return json!({"error": s("err_no_world")}) };
    let Some(f) = foe(&save, fid) else { return json!({"error": fill(&s("err_foe"), &[("id", fid.into())])}) };
    if let Some(b) = booked(&save) {
        return json!({"error": fill(&s("err_booked"), &[("bout", gs(&b, "id"))])});
    }
    if gi(&f, "tier") >= d()["foe_cap"].as_array().map_or(0, |a| a.len() as i64) {
        // skill-ladder.md access: the champion tier needs the bout tag at its rank
        let ok = crate::power::ladder::allowed(root, &d()["skills"]["access"]["champion_tier"], "");
        if ok["ok"] != true {
            return json!({"error": ok["reason"]});
        }
    }
    let now = now.unwrap_or_else(|| crate::core::clock::now(root));
    let cal = crate::core::clock::calendar(root);
    let dm = crate::core::clock::day_minutes(&cal);
    let mut t = now.div_euclid(dm) * dm + n("bout_hour") * 60;
    if t < now + n("lead_minutes") {
        t += dm;
    }
    let (k, tier) = (keep(&save), gi(&f, "tier"));
    let fx = |h: &str, b: i64| crate::power::skillfx::vali(root, h, b, None);
    let (fee, purse) = (k * fx("arena.fee", at("fee", tier - 1)), k * fx("arena.purse", at("purse", tier - 1)));
    let ops = match pay(root, fee, "arena entry fee (arena, code)") { Ok(o) => o, Err(e) => return json!({"error": e}) };
    let o = next_ord(&save, "arena_bout", "", &[]);
    let bid = format!("bout:{}", o + 1);
    let _ = save.tx(|c| {
        c.execute(&format!("INSERT INTO arena_bout({BOUT}) VALUES (?1,?2,?3,?4,?5,?6,?7,?8,?9,?10)"),
            params![bid, o, fid, tier, fee, purse, t, "scheduled", 0, 0]).map_err(|x| x.to_string())?;
        save_doc(c)
    });
    let when = crate::core::clock::render(t, &cal);
    let note = fill(&s("book_note"), &[("bout", bid.clone()), ("hero", crate::power::practice::hero_id(root)), ("name", gs(&f, "name")),
        ("tier", tier.to_string()), ("when", when.clone()), ("fee", fee.to_string()), ("purse", purse.to_string()), ("coin", coin_name(&save))]);
    json!({"bout": bid, "foe": fid, "tier": tier, "at": t, "when": when, "fee": fee, "purse": purse, "ops": ops, "note": note})
}

/// The clock: a booked bout never started past its window is missed (fee lost). -> {missed, note}.
pub fn tick(root: &Path, now: Option<i64>) -> Value {
    let none = json!({"missed": "", "note": ""});
    let Some(save) = db(root) else { return none };
    let Some(b) = booked(&save) else { return none };
    let now = now.unwrap_or_else(|| crate::core::clock::now(root));
    if gi(&b, "hero_pts") + gi(&b, "foe_pts") > 0 || now <= gi(&b, "at") + n("window_minutes") {
        return none;
    }
    let bid = gs(&b, "id");
    let _ = save.tx(|c| {
        c.execute("UPDATE arena_bout SET state='missed' WHERE id=?1", [&bid]).map_err(|x| x.to_string())?;
        save_doc(c)
    });
    let name = foe(&save, &gs(&b, "foe")).map(|f| gs(&f, "name")).unwrap_or_default();
    json!({"missed": bid, "note": fill(&s("missed_note"), &[("bout", bid.clone()), ("name", name)])})
}

/// Fix the live foe's capability in the plan's opposed checks (in place). -> notes for the changed checks.
pub fn pin(root: &Path, plan: &mut Value, now: Option<i64>) -> Vec<String> {
    let Some(save) = db(root) else { return vec![] };
    let b = booked(&save);
    if b.is_none() {
        return vec![];
    }
    let now = now.unwrap_or_else(|| crate::core::clock::now(root));
    if !live(&b, now) {
        return vec![];
    }
    let b = b.unwrap();
    let (fid, cap) = (gs(&b, "foe"), at("foe_cap", gi(&b, "tier") - 1));
    let mut notes = vec![];
    if let Some(cs) = plan.get_mut("checks").and_then(Value::as_array_mut) {
        for c in cs.iter_mut().filter(|c| c.is_object()) {
            if c["opposed_by"].as_str() == Some(fid.as_str()) && c["opp_capability"].as_i64() != Some(cap) {
                notes.push(fill(&s("pin_note"), &[("foe", fid.clone()), ("cap", cap.to_string()), ("was", py(&c["opp_capability"]))]));
                c["opp_capability"] = json!(cap);
            }
        }
    }
    notes
}

/// skillfx.md must-fix 5: a skill use's arena op {delta} on the live bout (+ = the hero's points, - = the foe's lose
/// that many, never below 0; a skill never wins the bout by itself). -> {ops, note} / {story} / {error}.
pub fn apply_system(root: &Path, op: &Value) -> Value {
    let dl = crate::power::skillfx::sys_n(op, &["delta", "amount", "points"], 0);
    if dl == 0 {
        return json!({"story": true});
    }
    let save = db(root);
    let b = save.as_ref().and_then(|sv| booked(sv));
    if !live(&b, crate::core::clock::now(root)) {
        return json!({"error": s("err_no_bout")});
    }
    let (save, b) = (save.unwrap(), b.unwrap());
    let (h0, f0) = (gi(&b, "hero_pts"), gi(&b, "foe_pts"));
    let (h, fp) = if dl > 0 { (h0 + dl, f0) } else { (h0, (f0 + dl).max(0)) };
    let h = h.min(n("to_win") - 1).max(h0);
    let bid = gs(&b, "id");
    let _ = save.tx(|c| {
        c.execute("UPDATE arena_bout SET hero_pts=?1, foe_pts=?2 WHERE id=?3", params![h, fp, bid]).map_err(|x| x.to_string())?;
        save_doc(c)
    });
    json!({"ops": [], "note": crate::power::skillfx::sys_text("sys_points", &[("bout", &bid), ("h", &h.to_string()), ("f", &fp.to_string())])})
}

/// Read the turn's rolled outcomes (pipeline::roll_checks) into the live bout's points. -> {bout, foe, exchanges,
/// hero, foe_pts, ended, result (won|lost|""), ops (Records: the purse), hooks (title / reaction), note} or {error}.
pub fn score(root: &Path, outcomes: &[Value], now: Option<i64>) -> Value {
    let err = || json!({"error": s("err_no_bout")});
    let Some(save) = db(root) else { return err() };
    let b = booked(&save);
    if b.is_none() {
        return err();
    }
    let now = now.unwrap_or_else(|| crate::core::clock::now(root));
    if !live(&b, now) {
        return err();
    }
    let b = b.unwrap();
    let Some(f) = foe(&save, &gs(&b, "foe")) else { return err() };
    let (fid, bid, to_win) = (gs(&f, "id"), gs(&b, "id"), n("to_win"));
    let (mut h, mut fp, mut items) = (gi(&b, "hero_pts"), gi(&b, "foe_pts"), vec![]);
    for o in outcomes {
        if h.max(fp) >= to_win && h != fp {
            break;
        }
        let deg = o["degree"].as_str().unwrap_or("");
        let Some(p) = d()["points"].get(deg) else { continue };
        if o["opposed_by"].as_str() != Some(fid.as_str()) {
            continue;
        }
        let hk = format!("arena.points.{deg}");
        let dh = crate::power::skillfx::vali(root, &hk, p[0].as_i64().unwrap_or(0), None);
        let df = crate::power::skillfx::vali(root, &hk, p[1].as_i64().unwrap_or(0), None);
        let df = if deg == "failure" && o["margin"].as_i64().unwrap_or(0) <= n("crush_at") { n("crush_pts") } else { df };
        h += dh;
        fp += df;
        items.push(fill(&s("score_item"), &[("degree", deg.into()), ("dh", dh.to_string()), ("df", df.to_string())]));
    }
    let ended = h.max(fp) >= to_win && h != fp;
    let result = if !ended { "" } else if h > fp { "won" } else { "lost" };
    let (wins0, losses0) = record(&save);
    let _ = save.tx(|c| {
        let e = |x: rusqlite::Error| x.to_string();
        c.execute("UPDATE arena_bout SET hero_pts=?1, foe_pts=?2, state=?3 WHERE id=?4",
            params![h, fp, if result.is_empty() { "scheduled" } else { result }, bid]).map_err(e)?;
        if ended {
            let col = if result == "won" { "losses=losses" } else { "wins=wins" };
            c.execute(&format!("UPDATE arena_foe SET {col} + 1 WHERE id=?1"), [&fid]).map_err(e)?;
        }
        save_doc(c)
    });
    let coin = coin_name(&save);
    let v = |extra: (&'static str, String)| vec![("purse", gi(&b, "purse").to_string()), ("coin", coin.clone()),
        ("wins", (wins0 + (result == "won") as i64).to_string()), ("losses", (losses0 + (result == "lost") as i64).to_string()), extra];
    let (mut ops, mut hooks, mut end) = (vec![], vec![], String::new());
    if result == "won" {
        ops.push(gain(root, gi(&b, "purse"), "arena purse (arena, code)"));
        let house = gs(&f, "house");
        if !house.is_empty() {
            hooks.push(json!({"op": "reaction", "faction": house, "reaction": s("reaction")}));
        }
        let (r0, r1) = (rank(wins0, "rank_at"), rank(wins0 + 1, "rank_at"));
        let rn = at_s("ranks", r1 - 1);
        if r1 > r0 {
            hooks.push(json!({"op": "title", "title": rn.clone(), "perk": s("title_perk"), "reason": fill(&s("title_reason"), &[("rank", rn.clone())])}));
        }
        end = fill(&s("won_end"), &v(("rank", rn)));
    } else if result == "lost" {
        end = fill(&s("lost_end"), &v(("rank", String::new())));
    }
    let list = if items.is_empty() { "-".to_string() } else { items.join(", ") };
    let note = fill(&s("score_note"), &[("bout", bid.clone()), ("name", gs(&f, "name")), ("list", list), ("h", h.to_string()),
        ("f", fp.to_string()), ("to_win", to_win.to_string()), ("end", end)]);
    json!({"bout": bid, "foe": fid, "exchanges": items.len(), "hero": h, "foe_pts": fp, "ended": ended, "result": result,
        "ops": ops, "hooks": hooks, "note": note})
}

/// Yield / withdraw from the booked bout: a loss, fee kept. -> {bout, note} or {error}.
pub fn forfeit(root: &Path) -> Value {
    let Some(save) = db(root) else { return json!({"error": s("err_no_booking")}) };
    let Some(b) = booked(&save) else { return json!({"error": s("err_no_booking")}) };
    let (bid, fid) = (gs(&b, "id"), gs(&b, "foe"));
    let _ = save.tx(|c| {
        let e = |x: rusqlite::Error| x.to_string();
        c.execute("UPDATE arena_bout SET state='forfeit' WHERE id=?1", [&bid]).map_err(e)?;
        c.execute("UPDATE arena_foe SET wins=wins + 1 WHERE id=?1", [&fid]).map_err(e)?;
        save_doc(c)
    });
    let name = foe(&save, &fid).map(|f| gs(&f, "name")).unwrap_or_default();
    json!({"bout": bid, "note": fill(&s("forfeit_note"), &[("bout", bid.clone()), ("name", name)])})
}

/// The /arena view: {rank, rank_name, wins, losses, next_at (0 = top), bout (booked row | null), foes [rows]}.
pub fn ladder(root: &Path) -> Value {
    let Some(save) = db(root) else { return json!({"error": s("err_no_world")}) };
    let (w, lo) = record(&save);
    let r = rank(w, "rank_at");
    let ra = list_i("rank_at");
    json!({"rank": r, "rank_name": at_s("ranks", r - 1), "wins": w, "losses": lo,
        "next_at": if (r as usize) < ra.len() { ra[r as usize] } else { 0 }, "bout": booked(&save).unwrap_or(Value::Null),
        "foes": rows(&save, &format!("SELECT {FOE} FROM arena_foe ORDER BY ord"), &[])})
}

// ---------------------------------------------------------------- races

fn hero_race_wins(save: &Save) -> i64 { one(save, "SELECT COUNT(*) FROM race_runner WHERE hero=1 AND place=1", &[]) }

pub fn race_rank(root: &Path) -> i64 {
    db(root).map_or(1, |save| rank(hero_race_wins(&save), "race_rank_at"))
}

/// Ways to roll each sum of 2*legs d6 (index = sum).
fn dist(legs: i64) -> Vec<i64> {
    let mut d = vec![1i64];
    for _ in 0..2 * legs {
        let mut nx = vec![0i64; d.len() + 6];
        for (sum, c) in d.iter().enumerate() {
            for f in 1..=6 {
                nx[sum + f] += c;
            }
        }
        d = nx;
    }
    d
}

/// Fair odds_x100 per runner: the exact chance of winning legs x (2d6 + rating), ties to the higher rating then the
/// earlier runner, in S fixed point (integer floor at each step, = python odds).
pub fn odds(ratings: &[i64], legs: Option<i64>) -> Vec<i64> {
    let legs = legs.unwrap_or_else(|| n("legs"));
    let ds = dist(legs);
    let total = 6i64.pow(2 * legs as u32);
    let mut cum = vec![];
    let mut run = 0;
    for c in &ds {
        run += c;
        cum.push(run);
    }
    let le = |j: usize, t: i64| -> i64 {
        let x = t - legs * ratings[j];
        if x < 0 { 0 } else { cum[(x as usize).min(cum.len() - 1)] }
    };
    ratings.iter().enumerate().map(|(i, &ri)| {
        let mut p = 0i64;
        for (sum, &c) in ds.iter().enumerate() {
            if c == 0 {
                continue;
            }
            let t = sum as i64 + legs * ri;
            let mut acc = c * S / total;
            for (j, &rj) in ratings.iter().enumerate() {
                if j != i {
                    let beats = ri > rj || (ri == rj && i < j);
                    acc = acc * le(j, if beats { t } else { t - 1 }) / total;
                }
            }
            p += acc;
        }
        (S * (100 - n("house_pct")) / p.max(1)).clamp(n("odds_min"), n("odds_max"))
    }).collect()
}

fn race(save: &Save, rid: &str) -> Option<Value> {
    rows(save, &format!("SELECT {RACE} FROM race WHERE id=?1"), params![rid]).into_iter().next()
}

fn runners(save: &Save, rid: &str) -> Vec<Value> {
    rows(save, &format!("SELECT {RUNNER} FROM race_runner WHERE race=?1 ORDER BY ord"), params![rid])
}

fn field_text(rs: &[Value]) -> String {
    rs.iter().map(|r| fill(&s("card_item"), &[("name", gs(r, "name")), ("rating", gi(r, "rating").to_string()),
        ("odds", odds_text(gi(r, "odds")))])).collect::<Vec<_>>().join("; ")
}

/// Open a race from the AI's card {name, kind foot|mount, tier? 1-5, house?, rivals [{name, style?}]}. Code clamps the
/// tier to the hero's race rank + 1, rates every runner, fixes the odds and (enter) charges the entry fee. speed_pct =
/// housing::travel_mod(root)["speed_pct"] (100 = on foot); mods = the caller's harm / needs shift (-3..3).
/// -> {race, name, kind, tier, legs, field [rows], fee, purse, ops, note} or {error}.
pub fn card(root: &Path, data: &Value, enter: bool, speed_pct: i64, mods: i64) -> Value {
    let Some(save) = db(root) else { return json!({"error": s("err_no_world")}) };
    let open: Vec<Value> = rows(&save, "SELECT id FROM race WHERE state='open'", &[]);
    if let Some(o) = open.first() {
        return json!({"error": fill(&s("err_race_open"), &[("race", gs(o, "id"))])});
    }
    let kind = data["kind"].as_str().unwrap_or("").trim().to_lowercase();
    let name = txt(&data["name"]);
    let rivals: Vec<(String, String)> = data["rivals"].as_array().into_iter().flatten().filter(|r| r.is_object())
        .map(|r| (txt(&r["name"]), txt(&r["style"]))).filter(|r| !r.0.is_empty()).collect();
    let mut errs = vec![];
    if d()["skills"]["race"].get(&kind).is_none() {
        errs.push(s("err_kind"));
    }
    if name.is_empty() {
        errs.push(s("err_name"));
    }
    if !(n("min_rivals")..=n("max_rivals")).contains(&(rivals.len() as i64)) {
        errs.push(fill(&s("err_rivals"), &[("min", n("min_rivals").to_string()), ("max", n("max_rivals").to_string())]));
    }
    if enter && kind == "mount" && speed_pct <= 100 {
        errs.push(s("err_no_mount"));
    }
    if !errs.is_empty() {
        return json!({"error": errs.join("; ")});
    }
    let tier = data["tier"].as_i64().filter(|x| *x != 0).unwrap_or(1).min(race_rank(root) + 1).min(5).max(1);
    let (k, hero) = (keep(&save), crate::power::practice::hero_id(root));
    let (fee, purse) = (k * at("race_fee", tier - 1), k * at("race_purse", tier - 1));
    let ops = if enter {
        match pay(root, fee, "race entry fee (arena, code)") { Ok(o) => o, Err(e) => return json!({"error": e}) }
    } else { vec![] };
    let o = next_ord(&save, "race", "", &[]);
    let rid = format!("race:{}", o + 1);
    let skill = gs(&d()["skills"]["race"], &kind);   // skill-ladder.md: the race tag of this kind
    // (id, name, style, rating, hero)
    let mut field: Vec<(String, String, String, i64, i64)> = vec![];
    if enter {
        let bonus = if kind == "mount" { (speed_pct - 100).div_euclid(n("mount_step")).clamp(0, n("mount_max")) } else { 0 };
        let r = crate::power::ladder::level(root, &skill, "")["rank"].as_i64().unwrap_or(0) + bonus + mods.clamp(-3, 3);
        field.push((hero.clone(), hero.clone(), String::new(), r.max(0), 1));
    }
    let mut seen: Vec<String> = vec![];
    for (nm, st) in &rivals {
        let sl = slug(nm);
        let base = format!("rival:{}", if sl.is_empty() { "x".to_string() } else { sl });
        let (mut rv, mut kk) = (base.clone(), 2);
        while seen.contains(&rv) {
            rv = format!("{base}-{kk}");
            kk += 1;
        }
        seen.push(rv.clone());
        let r = at("tier_rating", tier - 1) + (crate::core::pipeline::seed_from(&format!("{rid}|{nm}")) % 3) as i64 - 1;
        field.push((rv, nm.clone(), st.clone(), r.max(0), 0));
    }
    let od = odds(&field.iter().map(|f| f.3).collect::<Vec<_>>(), None);
    let house = txt(&data["house"]);
    let _ = save.tx(|c| {
        let e = |x: rusqlite::Error| x.to_string();
        c.execute(&format!("INSERT INTO race({RACE}) VALUES (?1,?2,?3,?4,?5,?6,?7,?8,?9,?10)"),
            params![rid, o, name, kind, house, tier, if enter { fee } else { 0 }, purse, "open", ""]).map_err(e)?;
        for (i, f) in field.iter().enumerate() {
            c.execute(&format!("INSERT INTO race_runner({RUNNER}) VALUES (?1,?2,?3,?4,?5,?6,?7,?8,?9,?10)"),
                params![rid, i as i64, f.0, f.1, f.2, f.3, od[i], f.4, 0, 0]).map_err(e)?;
        }
        save_doc(c)
    });
    let rs = runners(&save, &rid);
    let entry = if enter {
        fill(&s("entry_note"), &[("hero", hero.clone()), ("fee", fee.to_string()), ("purse", purse.to_string()), ("coin", coin_name(&save))])
    } else { String::new() };
    let note = fill(&s("card_note"), &[("race", rid.clone()), ("name", name.clone()), ("kind", kind.clone()), ("tier", tier.to_string()),
        ("legs", n("legs").to_string()), ("field", field_text(&rs)), ("entry", entry)]);
    json!({"race": rid, "name": name, "kind": kind, "tier": tier, "legs": n("legs"), "field": rs,
        "fee": if enter { fee } else { 0 }, "purse": purse, "ops": ops, "note": note})
}

fn open_race(save: &Save, rid: &str) -> Option<Value> {
    race(save, rid).filter(|r| gs(r, "state") == "open")
}

/// Bet on an open race at its fixed odds (by runner id or name). -> {race, runner, stake, odds, pays, ops, note} or
/// {error}. The tier caps the hero's total stake per race.
pub fn bet(root: &Path, rid: &str, runner: &str, stake: i64) -> Value {
    let Some(save) = db(root) else { return json!({"error": s("err_no_world")}) };
    let Some(r) = open_race(&save, rid) else { return json!({"error": fill(&s("err_race"), &[("race", rid.into())])}) };
    let want = runner.trim().to_lowercase();
    let Some(ru) = runners(&save, rid).into_iter().find(|x| gs(x, "id").to_lowercase() == want || gs(x, "name").to_lowercase() == want) else {
        return json!({"error": fill(&s("err_runner"), &[("runner", runner.into()), ("race", rid.into())])});
    };
    let left = keep(&save) * at("max_bet", gi(&r, "tier") - 1) - one(&save, "SELECT COALESCE(SUM(stake), 0) FROM race_bet WHERE race=?1", params![rid]);
    if stake < 1 || stake > left {
        return json!({"error": fill(&s("err_stake"), &[("left", left.to_string()), ("coin", coin_name(&save))])});
    }
    let ops = match pay(root, stake, "race bet (arena, code)") { Ok(o) => o, Err(e) => return json!({"error": e}) };
    let ord = next_ord(&save, "race_bet", "WHERE race=?1", params![rid]);
    let (rn, od) = (gs(&ru, "id"), gi(&ru, "odds"));
    let _ = save.tx(|c| {
        c.execute("INSERT INTO race_bet(race, ord, runner, stake, odds, paid) VALUES (?1,?2,?3,?4,?5,?6)",
            params![rid, ord, rn, stake, od, 0]).map_err(|x| x.to_string())?;
        save_doc(c)
    });
    let pays = stake * od / 100;
    let note = fill(&s("bet_note"), &[("stake", stake.to_string()), ("coin", coin_name(&save)), ("name", gs(&ru, "name")),
        ("odds", odds_text(od)), ("pays", pays.to_string())]);
    json!({"race": rid, "runner": rn, "stake": stake, "odds": od, "pays": pays, "ops": ops, "note": note})
}

/// Run an open race on the seeded dice: legs x (2d6 + rating) per runner, leg-major in field order. -> {race, legs
/// [[{id, name, roll, total}]] (standings after each leg, leader first), order [ids], winner, rolls (pipeline-shaped
/// outcomes for diceledger::append), drawn, cursor, ops (purse + bet payouts), hooks, practice, note} or {error}:
/// nothing changed, no dice drawn.
pub fn run(root: &Path, rid: &str, seed: Option<u32>, cursor: Option<u32>) -> Value {
    let Some(save) = db(root) else { return json!({"error": s("err_no_world")}) };
    let Some(r) = open_race(&save, rid) else { return json!({"error": fill(&s("err_race"), &[("race", rid.into())])}) };
    let seed = seed.unwrap_or_else(|| crate::games::diceledger::seed_of(root));
    let cursor = cursor.unwrap_or_else(|| int_of(&sget(&state(root), "rng_cursor")).unwrap_or(0) as u32);
    let rs = runners(&save, rid);
    let mut rng = crate::core::pipeline::Mulberry32::new(seed, cursor);
    let rname = gs(&r, "name");
    let (mut tot, mut legs, mut rolls) = (vec![0i64; rs.len()], vec![], vec![]);
    let sorted = |tot: &[i64]| {
        let mut o: Vec<usize> = (0..rs.len()).collect();
        o.sort_by_key(|&i| (-tot[i], -gi(&rs[i], "rating"), i));
        o
    };
    for leg in 1..=n("legs") {
        let mut rolled = vec![];
        for (i, x) in rs.iter().enumerate() {
            let dice = [rng.d6(), rng.d6()];
            let rt = gi(x, "rating");
            let (t, m) = (dice[0] + dice[1] + rt, dice[0] + dice[1] - 7);
            tot[i] += t;
            rolled.push(t);
            rolls.push(json!({"actor": gs(x, "id"), "action": format!("{rname} leg {leg}"), "stakes": "the race", "dice": dice,
                "capability": rt, "situational": 0, "target": 7 + rt, "total": t, "opposed_by": "", "opp_dice": [],
                "opp_total": 0, "margin": m, "degree": crate::core::pipeline::degree(m)}));
        }
        legs.push(sorted(&tot).iter().map(|&i| json!({"id": gs(&rs[i], "id"), "name": gs(&rs[i], "name"), "roll": rolled[i],
            "total": tot[i]})).collect::<Vec<_>>());
    }
    let order = sorted(&tot);
    let win = &rs[order[0]];
    let win_id = gs(win, "id");
    let bets = rows(&save, "SELECT ord, runner, stake, odds FROM race_bet WHERE race=?1 ORDER BY ord", params![rid]);
    let paid: i64 = bets.iter().filter(|b| gs(b, "runner") == win_id).map(|b| gi(b, "stake") * gi(b, "odds") / 100).sum();
    let hero_i = rs.iter().position(|x| gi(x, "hero") != 0);
    let hplace = hero_i.map_or(0, |hi| order.iter().position(|&i| i == hi).unwrap() as i64 + 1);
    let won0 = hero_race_wins(&save);
    let _ = save.tx(|c| {
        let e = |x: rusqlite::Error| x.to_string();
        for (p, &i) in order.iter().enumerate() {
            c.execute("UPDATE race_runner SET total=?1, place=?2 WHERE race=?3 AND id=?4",
                params![tot[i], p as i64 + 1, rid, gs(&rs[i], "id")]).map_err(e)?;
        }
        for b in &bets {
            let pd = if gs(b, "runner") == win_id { gi(b, "stake") * gi(b, "odds") / 100 } else { 0 };
            c.execute("UPDATE race_bet SET paid=?1 WHERE race=?2 AND ord=?3", params![pd, rid, gi(b, "ord")]).map_err(e)?;
        }
        c.execute("UPDATE race SET state='run', winner=?1 WHERE id=?2", params![win_id, rid]).map_err(e)?;
        save_doc(c)
    });
    let coin = coin_name(&save);
    let (mut ops, mut hooks) = (vec![], vec![]);
    if hplace == 1 {
        ops.push(gain(root, gi(&r, "purse"), "race purse (arena, code)"));
        let house = gs(&r, "house");
        if !house.is_empty() {
            hooks.push(json!({"op": "reaction", "faction": house, "reaction": s("reaction")}));
        }
        let (r0, r1) = (rank(won0, "race_rank_at"), rank(won0 + 1, "race_rank_at"));
        if r1 > r0 {
            let rn = at_s("race_ranks", r1 - 1);
            hooks.push(json!({"op": "title", "title": rn, "perk": s("title_perk"), "reason": fill(&s("race_title_reason"), &[("rank", rn.clone())])}));
        }
    }
    if paid > 0 {
        ops.push(gain(root, paid, "race bets paid (arena, code)"));
    }
    let legs_text = legs.iter().enumerate().map(|(k, lg)| fill(&s("leg_item"), &[("leg", (k + 1).to_string()),
        ("order", lg.iter().map(|x| fill(&s("leg_runner"), &[("name", gs(x, "name")), ("total", gi(x, "total").to_string())]))
            .collect::<Vec<_>>().join(", "))])).collect::<Vec<_>>().join("; ");
    let htext = hero_i.map_or(String::new(), |hi| {
        let pr = if hplace == 1 { fill(&s("hero_purse"), &[("purse", gi(&r, "purse").to_string()), ("coin", coin.clone())]) } else { String::new() };
        fill(&s("hero_place"), &[("hero", gs(&rs[hi], "name")), ("place", hplace.to_string()), ("n", rs.len().to_string()), ("purse", pr)])
    });
    let btext = if bets.is_empty() { String::new() } else if paid > 0 {
        fill(&s("bets_won"), &[("paid", paid.to_string()), ("coin", coin.clone())])
    } else { s("bets_lost") };
    let drawn = rolls.len() as i64 * 2;
    let rk = gs(&r, "kind");
    let pskill = match crate::power::ladder::level(root, &gs(&d()["skills"]["race"], &rk), "")["skill"].as_str().unwrap_or("") {
        "" => gs(&d()["skills"]["practice"], &rk),
        x => x.to_string(),
    };
    let practice: Vec<Value> = hero_i.map(|hi| json!({"actor": gs(&rs[hi], "id"), "skill": pskill,
        "minutes": n("practice_minutes"), "kind": "use"})).into_iter().collect();
    let note = fill(&s("race_note"), &[("name", rname.clone()), ("legs", legs_text), ("winner", gs(win, "name")), ("hero", htext), ("bets", btext)]);
    json!({"race": rid, "legs": legs, "order": order.iter().map(|&i| gs(&rs[i], "id")).collect::<Vec<_>>(), "winner": win_id,
        "rolls": rolls, "drawn": drawn, "cursor": cursor as i64 + drawn, "ops": ops, "hooks": hooks, "practice": practice, "note": note})
}

/// The /race view: the given race (default: the open one, else the latest) with its field + bets, or {}.
pub fn race_view(root: &Path, rid: &str) -> Value {
    let Some(save) = db(root) else { return json!({}) };
    let rid = if rid.is_empty() {
        rows(&save, "SELECT id FROM race ORDER BY state='open' DESC, ord DESC LIMIT 1", &[]).first().map(|x| gs(x, "id")).unwrap_or_default()
    } else { rid.to_string() };
    let Some(mut r) = (if rid.is_empty() { None } else { race(&save, &rid) }) else { return json!({}) };
    r["field"] = json!(runners(&save, &rid));
    r["bets"] = json!(rows(&save, "SELECT runner, stake, odds, paid FROM race_bet WHERE race=?1 ORDER BY ord", params![rid]));
    r
}

// ---------------------------------------------------------------- CODE FACTS

/// Arena record + the booked bout (live: the foe's pinned capability and the score) + the open race card.
pub fn facts_lines(root: &Path, now: Option<i64>) -> String {
    let Some(save) = db(root) else { return String::new() };
    let (coin, hero) = (coin_name(&save), crate::power::practice::hero_id(root));
    let mut lines = vec![];
    let (w, lo) = record(&save);
    let b = booked(&save);
    if w > 0 || lo > 0 || b.is_some() {
        let r = rank(w, "rank_at");
        let ra = list_i("rank_at");
        let nxt = if (r as usize) < ra.len() { fill(&s("facts_next"), &[("at", ra[r as usize].to_string())]) } else { String::new() };
        lines.push(fill(&s("facts_arena"), &[("hero", hero), ("rank", at_s("ranks", r - 1)), ("wins", w.to_string()),
            ("losses", lo.to_string()), ("next", nxt)]));
    }
    if let Some(bt) = &b {
        let f = foe(&save, &gs(bt, "foe")).unwrap_or(Value::Null);
        let cal = crate::core::clock::calendar(root);
        let now = now.unwrap_or_else(|| crate::core::clock::now(root));
        let lv = if live(&b, now) {
            fill(&s("facts_live"), &[("id", gs(&f, "id")), ("cap", at("foe_cap", gi(bt, "tier") - 1).to_string()),
                ("h", gi(bt, "hero_pts").to_string()), ("f", gi(bt, "foe_pts").to_string()), ("to_win", n("to_win").to_string())])
        } else { String::new() };
        let style = gs(&f, "style");
        lines.push(fill(&s("facts_bout"), &[("bout", gs(bt, "id")), ("name", gs(&f, "name")), ("id", gs(&f, "id")),
            ("style", if style.is_empty() { "-".into() } else { style }), ("tier", gi(bt, "tier").to_string()),
            ("when", crate::core::clock::render(gi(bt, "at"), &cal)), ("purse", gi(bt, "purse").to_string()), ("coin", coin.clone())]) + &lv);
    }
    for x in rows(&save, "SELECT id FROM race WHERE state='open' ORDER BY ord", &[]) {
        let rid = gs(&x, "id");
        let Some(r) = race(&save, &rid) else { continue };
        lines.push(fill(&s("facts_race"), &[("race", rid.clone()), ("name", gs(&r, "name")), ("kind", gs(&r, "kind")),
            ("tier", gi(&r, "tier").to_string()), ("field", field_text(&runners(&save, &rid)))]));
    }
    lines.join("\n")
}

// ---------------------------------------------------------------- tests (parity with arena.py)

#[cfg(test)]
mod tests {
    use super::*;
    const V: &str = include_str!("../../../python/rpgtui/data/arena_vectors.json");

    #[test]
    fn arena_vectors() {
        let v: Value = serde_json::from_str(V).unwrap();
        for c in v["rank_cases"].as_array().unwrap() {
            assert_eq!(rank(c[0].as_i64().unwrap(), "rank_at"), c[1].as_i64().unwrap(), "{c}");
        }
        for (c, w) in v["odds_cases"].as_array().unwrap().iter().zip(v["want"]["odds"].as_array().unwrap()) {
            let r: Vec<i64> = c.as_array().unwrap().iter().map(|x| x.as_i64().unwrap()).collect();
            assert_eq!(json!(odds(&r, None)), *w, "{c}");
        }
    }

    #[test]
    fn arena_scenario() {
        let v: Value = serde_json::from_str(V).unwrap();
        let (sc, w) = (&v["scenario"], &v["want"]);
        let t = sc["now"].as_i64().unwrap();
        let seed = sc["seed"].as_u64().unwrap() as u32;
        let dir = std::env::temp_dir().join(format!("lb_arena_{}", std::process::id())).join("vale");
        let _ = std::fs::remove_dir_all(&dir);
        let save = crate::core::store::Save::open(&dir).unwrap();
        for (name, text) in sc["files"].as_object().unwrap() {
            crate::core::store::write(&dir.join(name), text.as_str().unwrap()).unwrap();
        }
        let chk = |k: &str, got: Value| assert_eq!(got, w[k], "{k}");
        chk("foe_bad", add_foe(&dir, &sc["foe_bad"]));
        chk("foes", json!(sc["foes"].as_array().unwrap().iter().map(|f| add_foe(&dir, f)).collect::<Vec<_>>()));
        let bk = book(&dir, "npc:brakka", Some(t));
        chk("book", bk.clone());
        chk("book_again", book(&dir, "npc:vell", Some(t)));
        chk("score_early", score(&dir, &[], Some(t)));
        let at0 = bk["at"].as_i64().unwrap();
        let mut plan = json!({"checks": [{"opposed_by": "npc:brakka", "opp_capability": 4}, {"opposed_by": "", "opp_capability": 0}]});
        let notes = pin(&dir, &mut plan, Some(at0 + 5));
        chk("pin", json!([notes, plan]));
        chk("facts_live", json!(facts_lines(&dir, Some(at0 + 5))));
        let sc_got: Vec<Value> = sc["exchanges"].as_array().unwrap().iter().enumerate().map(|(k, x)| {
            let outs = crate::core::pipeline::roll_checks(&json!({"checks": x[0]}), seed, x[1].as_u64().unwrap() as u32);
            score(&dir, &outs, Some(at0 + 10 * k as i64))
        }).collect();
        chk("score", json!(sc_got));
        chk("ladder", ladder(&dir));
        let b2 = book(&dir, "npc:vell", Some(at0 + 600));
        chk("book2", b2.clone());
        let at2 = b2["at"].as_i64().unwrap();
        chk("tick_early", tick(&dir, Some(at2 + 10)));
        chk("tick", tick(&dir, Some(at2 + 241)));
        chk("book3", book(&dir, "npc:vell", Some(at2 + 300)));
        chk("forfeit", forfeit(&dir));
        chk("forfeit_none", forfeit(&dir));
        chk("card_bad", card(&dir, &sc["card_bad"], true, 100, 0));
        chk("card_nomount", card(&dir, &sc["card_mount"], true, 100, 0));
        let c1 = card(&dir, &sc["card"], true, 100, -1);
        chk("card", c1.clone());
        chk("card_open", card(&dir, &sc["card_mount"], true, 150, 0));
        let rid = c1["race"].as_str().unwrap().to_string();
        chk("bets", json!(sc["bets"].as_array().unwrap().iter()
            .map(|b| bet(&dir, &rid, b[0].as_str().unwrap(), b[1].as_i64().unwrap())).collect::<Vec<_>>()));
        chk("run", run(&dir, &rid, Some(seed), Some(40)));
        chk("run_again", run(&dir, &rid, Some(seed), Some(40)));
        let c2 = card(&dir, &sc["card_mount"], true, 160, 0);
        chk("card2", c2.clone());
        chk("run2", run(&dir, c2["race"].as_str().unwrap(), Some(seed), Some(100)));
        chk("card3", card(&dir, &sc["card"], false, 100, 0));
        chk("race_view", race_view(&dir, ""));
        chk("facts", json!(facts_lines(&dir, Some(t))));
        chk("ladder_end", ladder(&dir));
        chk("race_view_1", race_view(&dir, &rid));
        // ARENA.md round trip: tables rebuilt from the .md copy (an import) read the same
        save.tx(|c| {
            save_doc(c)?;
            c.execute_batch("DROP TABLE arena_foe; DROP TABLE arena_bout; DROP TABLE race; DROP TABLE race_runner; DROP TABLE race_bet;")
                .map_err(|x| x.to_string())
        }).unwrap();
        assert_eq!(json!(facts_lines(&dir, Some(t))), w["facts"]);
        assert_eq!(ladder(&dir), w["ladder_end"]);
        assert_eq!(race_view(&dir, &rid), w["race_view_1"]);
        save.close();
        drop(save);
        crate::core::store::rm_tree(dir.parent().unwrap());
    }
}
