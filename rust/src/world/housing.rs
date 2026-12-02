//! Housing (full property) + mounts / pets (docs/features/housing-mounts.md, Phase 3 wave 2). The AI invents the
//! home, its story, the staff, the upgrades' names and the animals' personalities; code keeps the numbers: holdings
//! (rent / buy a room, house, manor; land deeds with a yield) priced in era units x settlement size, rent + wages +
//! income settled per calendar day on the code clock (warned first, then evicted / staff leave / a boarded animal
//! sold), a stash per holding, small capped upgrade bonuses (rest, craft, storage, income), staff with wages; any
//! number of owned animals, ONE active mount (travel speed % + carry, `travel_mod`) and ONE active pet / familiar
//! (`pet_perk`), outside the party cap; AI-declared limits stored + enforced. Money moves are Records ops for the caller.
//! Tuning + text: python/rpgtui/data/housing.json. Twin: python rpgtui/world/housing.py (vectors data/housing_vectors.json).
#![allow(dead_code)] // the integration agent wires the callers
use crate::core::store::Save;
use crate::world::world::Place;
use rusqlite::{params, Connection, OptionalExtension, ToSql};
use serde_json::{json, Value};
use std::path::Path;
use std::sync::{Arc, OnceLock};

pub(crate) fn d() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/housing.json")).expect("housing.json"))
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

fn n(k: &str) -> i64 { d()[k].as_i64().unwrap_or(0) }
fn s(k: &str) -> String { d()[k].as_str().unwrap_or("").to_string() }
fn kd(kind: &str, k: &str) -> i64 { d()["kinds"][kind][k].as_i64().unwrap_or(0) }
/// The keys of a data object, sorted (serde_json maps are sorted; python sorts its lists to match).
fn keys(k: &str) -> String { d()[k].as_object().map(|o| o.keys().cloned().collect::<Vec<_>>().join(", ")).unwrap_or_default() }
fn list(k: &str) -> Vec<String> { d()[k].as_array().into_iter().flatten().filter_map(|x| x.as_str().map(String::from)).collect() }

const SCHEMA: [&str; 6] = [
    "CREATE TABLE IF NOT EXISTS holding (id TEXT PRIMARY KEY, ord INTEGER, name TEXT, place TEXT, kind TEXT, tenure TEXT, land_use TEXT, acres INTEGER, status TEXT, day INTEGER, owed INTEGER, warned INTEGER, note TEXT)",
    "CREATE TABLE IF NOT EXISTS upgrade (holding TEXT, ord INTEGER, name TEXT, kind TEXT, PRIMARY KEY (holding, name))",
    "CREATE TABLE IF NOT EXISTS staff (holding TEXT, ord INTEGER, npc TEXT, name TEXT, role TEXT, tier TEXT, PRIMARY KEY (holding, npc))",
    "CREATE TABLE IF NOT EXISTS stash (holding TEXT, ord INTEGER, item TEXT, kind TEXT, qty INTEGER, PRIMARY KEY (holding, item))",
    "CREATE TABLE IF NOT EXISTS animal (id TEXT PRIMARY KEY, ord INTEGER, name TEXT, kind TEXT, class TEXT, species TEXT, personality TEXT, kept TEXT, active INTEGER, day INTEGER, owed INTEGER, warned INTEGER)",
    "CREATE TABLE IF NOT EXISTS animal_limit (kind TEXT, species TEXT, place TEXT, cap INTEGER, why TEXT, PRIMARY KEY (kind, species, place))",
];
const H_COLS: &str = "id, name, place, kind, tenure, land_use, acres, status, day, owed, warned, note";
const A_COLS: &str = "id, name, kind, class, species, personality, kept, active, day, owed, warned";

/// The tables' .md copy (phase3-wave2-integration.md), one "## <table>" section each. Twin: python housing.DOC / MIRROR.
pub const DOC: &str = "HOUSING.md";
const MIRROR: [(&str, &[&str]); 6] = [
    ("holding", &["ord", "id", "name", "place", "kind", "tenure", "land_use", "acres", "status", "day", "owed", "warned", "note"]),
    ("upgrade", &["holding", "ord", "name", "kind"]),
    ("staff", &["holding", "ord", "npc", "name", "role", "tier"]),
    ("stash", &["holding", "ord", "item", "kind", "qty"]),
    ("animal", &["ord", "id", "name", "kind", "class", "species", "personality", "kept", "active", "day", "owed", "warned"]),
    ("animal_limit", &["kind", "species", "place", "cap", "why"]),
];
const INTS: [&str; 8] = ["ord", "acres", "day", "owed", "warned", "qty", "active", "cap"];

/// The housing tables (one execute each, so an open turn transaction is never committed early). A save without them
/// (new, or just imported from .md) fills them from HOUSING.md.
pub fn ensure_schema(c: &Connection) {
    if c.query_row("SELECT 1 FROM sqlite_master WHERE type='table' AND name='animal_limit'", [], |_| Ok(())).is_ok() {
        return;
    }
    for q in SCHEMA {
        let _ = c.execute(q, []);
    }
    let body: Option<Vec<u8>> = c.query_row("SELECT body FROM doc WHERE path=?1", [DOC], |r| r.get(0)).ok();
    let text = body.map(|b| String::from_utf8_lossy(&b).into_owned()).unwrap_or_default();
    let mut sec = String::new();
    for line in text.split('\n') {
        if let Some(h) = line.strip_prefix("## ") {
            sec = h.trim().to_string();
            continue;
        }
        let Some(&(t, cols)) = MIRROR.iter().find(|m| m.0 == sec) else { continue };
        let cs: Vec<&str> = line.trim().trim_matches('|').split('|').map(str::trim).collect();
        if !line.starts_with('|') || cs.len() != cols.len() || cs[..] == cols[..] || cs.iter().all(|x| x.chars().all(|ch| ch == '-')) {
            continue;
        }
        let ps: Vec<rusqlite::types::Value> = cols.iter().zip(&cs).map(|(k, x)| if INTS.contains(k) {
            let y = x.trim_start_matches('-');
            rusqlite::types::Value::Integer(if !y.is_empty() && y.chars().all(|ch| ch.is_ascii_digit()) { x.parse().unwrap_or(0) } else { 0 })
        } else { rusqlite::types::Value::Text(x.to_string()) }).collect();
        let _ = c.execute(&format!("INSERT OR REPLACE INTO {t}({}) VALUES ({})", cols.join(", "), vec!["?"; cols.len()].join(", ")),
                          rusqlite::params_from_iter(ps));
    }
}

/// Rewrite HOUSING.md from the tables (inside the caller's transaction). Twin: python housing._save_doc.
fn save_doc_on(c: &Connection) -> crate::core::store::Res<()> {
    let mut out = s("doc_head");
    for (t, cols) in MIRROR {
        let rows = crate::core::store::md_rows(c, &format!("SELECT {} FROM {t} ORDER BY {}, {}", cols.join(", "), cols[0], cols[1]))?;
        out += &format!("
## {t}

| {} |
|{}
{rows}", cols.join(" | "), "---|".repeat(cols.len()));
    }
    crate::core::store::put_on(c, DOC, out.as_bytes(), None)
}

// ---------------------------------------------------------------- small helpers

fn fill(t: &str, v: &[(&str, String)]) -> String {
    v.iter().fold(t.to_string(), |acc, (k, x)| acc.replace(&format!("{{{k}}}"), x))
}

pub(crate) fn db(root: &Path) -> Option<Arc<Save>> {
    let save = crate::core::store::save_of(root)?;
    ensure_schema(&save.con());
    Some(save)
}

fn one(save: &Save, sql: &str, p: &[&dyn ToSql]) -> i64 {
    save.con().query_row(sql, p, |r| r.get(0)).unwrap_or(0)
}

/// Every housing write goes through here (or ends its own tx with save_doc_on), so HOUSING.md follows each one.
/// ponytail: the whole doc per statement (python `_x`); batch if it costs.
fn exec(save: &Save, sql: &str, p: &[&dyn ToSql]) {
    let _ = save.tx(|c| {
        c.execute(sql, p).map_err(|e| e.to_string())?;
        save_doc_on(c)
    });
}

fn day(root: &Path, now: Option<i64>) -> i64 {
    now.unwrap_or_else(|| crate::core::clock::now(root)).div_euclid(crate::core::clock::day_minutes(&crate::core::clock::calendar(root)))
}

pub(crate) fn template(save: &Save) -> Value {
    let era = save.meta("world_era").unwrap_or_else(|| default_era().to_string());
    crate::world::world::template(&era).or_else(|| crate::world::world::template(default_era())).unwrap_or(Value::Null)
}

/// python `_str`: a trimmed string, anything else "".
fn str_of(v: &Value) -> String { v.as_str().map(|x| x.trim().to_string()).unwrap_or_default() }
fn cut(t: &str, k: usize) -> String { t.chars().take(k).collect() }

fn chain(save: &Save, pid: &str) -> Vec<Place> {
    let mut out: Vec<Place> = vec![];
    let mut r = if pid.is_empty() { None } else { crate::world::world::place(save, pid) };
    while let Some(p) = r {
        if out.iter().any(|x| x.id == p.id) {
            break;
        }
        r = if p.parent.is_empty() { None } else { crate::world::world::place(save, &p.parent) };
        out.push(p);
    }
    out
}

fn settlement(save: &Save, pid: &str) -> String {
    chain(save, pid).into_iter().find(|p| p.level == "settlement").map_or(pid.to_string(), |p| p.id)
}

fn place_name(save: &Save, pid: &str) -> String { crate::world::world::place(save, pid).map_or(pid.to_string(), |p| p.name) }

/// units -> coins at the place's settlement (era meal unit x size %); 0 stays 0.
fn coins_at(save: &Save, pid: &str, units: i64) -> i64 {
    if units <= 0 {
        return 0;
    }
    let t = template(save);
    let unit = t["services"]["meal"]["tiers"][0][1].as_i64().unwrap_or(1);
    let size = crate::world::world::place(save, &settlement(save, pid)).map(|p| p.size).unwrap_or_default();
    let pct = t["sizes"].as_array().into_iter().flatten().find(|x| x[0].as_str() == Some(size.as_str())).and_then(|x| x[1].as_i64()).unwrap_or(100);
    ((unit * units * pct + 50).div_euclid(100)).max(1)
}

fn slug(name: &str) -> String {
    let mut out = String::new();
    for c in name.to_lowercase().chars() {
        if c.is_ascii_lowercase() || c.is_ascii_digit() {
            out.push(c);
        } else if !out.ends_with('-') {
            out.push('-');
        }
    }
    let t: String = out.trim_matches('-').chars().take(40).collect();
    if t.is_empty() { "x".into() } else { t }
}

fn new_id(save: &Save, table: &str, prefix: &str, name: &str) -> String {
    let base = format!("{prefix}{}", slug(name));
    let (mut i, mut out) = (2, base.clone());
    while one(save, &format!("SELECT COUNT(*) FROM {table} WHERE id=?1"), params![out]) > 0 {
        out = format!("{base}-{i}");
        i += 1;
    }
    out
}

fn npc_ok(id: &str) -> bool {
    id.strip_prefix("npc:").is_some_and(|r| {
        let b = r.as_bytes();
        !b.is_empty() && (b[0].is_ascii_lowercase() || b[0].is_ascii_digit())
            && b.iter().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || *c == b'_' || *c == b'-')
    })
}

fn state(root: &Path) -> Vec<(String, String)> {
    let t = crate::core::store::read_to_string(&root.join("STATE.md")).unwrap_or_default();
    crate::core::records::state_map_text(&t)
}

fn sget(m: &[(String, String)], k: &str) -> String {
    m.iter().find(|(x, _)| x == k).map(|(_, v)| v.clone()).unwrap_or_default()
}

fn hero_chain(root: &Path, save: &Save) -> Vec<String> {
    let pid = crate::world::world::find(save, &crate::world::world::here(&sget(&state(root), "position")));
    chain(save, &pid).into_iter().map(|p| p.id).collect()
}

/// First `-?\d+` in the text (python needs._int).
fn int_of(t: &str) -> Option<i64> {
    let b = t.as_bytes();
    let i = b.iter().position(|c| c.is_ascii_digit())?;
    let j = b[i..].iter().position(|c| !c.is_ascii_digit()).map_or(b.len(), |k| i + k);
    let v: i64 = t[i..j].parse().ok()?;
    Some(if i > 0 && b[i - 1] == b'-' { -v } else { v })
}

/// (coin resource key or "", amount carried, coin word for notes) — python needs._coins + the era coin.
fn money(root: &Path, save: &Save) -> (String, Option<i64>, String) {
    let words: Vec<&str> = needs_d()["money_words"].as_array().into_iter().flatten().filter_map(|x| x.as_str()).collect();
    let res = sget(&state(root), "resources");
    for p in res.split(';').next().unwrap_or("").split(',').map(str::trim).filter(|p| !p.is_empty()) {
        let (k, v) = p.split_once('=').unwrap_or((p, ""));
        let k = k.trim().to_lowercase();
        if words.contains(&k.as_str()) {
            let have = if v.trim().is_empty() { None } else { int_of(v.split('/').next().unwrap_or("")) };
            return (k.clone(), have, k);
        }
    }
    (String::new(), None, template(save)["coin"].as_str().unwrap_or("").to_string())
}

fn op(key: &str, coin: &str, delta: i64) -> Value {
    let mut o = json!({"op": "stat", "key": if key.is_empty() { coin } else { key }, "delta": delta, "why": s("why")});
    if key.is_empty() {
        o["new"] = json!(true);
    }
    o
}

/// Spend `total` coins now -> (ops, coin word) or the error.
fn pay(root: &Path, save: &Save, total: i64) -> Result<(Vec<Value>, String), String> {
    let (key, have, coin) = money(root, save);
    if key.is_empty() {
        return Err(s("err_no_money"));
    }
    if let Some(h) = have.filter(|h| *h < total) {
        return Err(fill(&s("err_coins"), &[("coin", coin), ("total", total.to_string()), ("have", h.to_string())]));
    }
    Ok((if total != 0 { vec![op(&key, &coin, -total)] } else { vec![] }, coin))
}

fn err(e: String) -> Value { json!({"error": e}) }

// ---------------------------------------------------------------- holdings

#[derive(Clone)]
pub(crate) struct Holding { pub(crate) id: String, pub(crate) name: String, place: String, kind: String, tenure: String, land_use: String, acres: i64, status: String, day: i64, owed: i64, warned: i64, note: String }

fn h_row(r: &rusqlite::Row) -> rusqlite::Result<Holding> {
    Ok(Holding { id: r.get(0)?, name: r.get(1)?, place: r.get(2)?, kind: r.get(3)?, tenure: r.get(4)?, land_use: r.get(5)?, acres: r.get(6)?,
                 status: r.get(7)?, day: r.get(8)?, owed: r.get(9)?, warned: r.get(10)?, note: r.get(11)? })
}

pub(crate) fn holding(save: &Save, hid: &str) -> Option<Holding> {
    save.con().query_row(&format!("SELECT {H_COLS} FROM holding WHERE id=?1"), [hid], h_row).optional().ok().flatten()
}

pub(crate) fn holdings(save: &Save) -> Vec<Holding> {
    save.con().prepare(&format!("SELECT {H_COLS} FROM holding ORDER BY ord"))
        .and_then(|mut st| st.query_map([], h_row)?.collect()).unwrap_or_default()
}

fn no_holding(save: &Option<Arc<Save>>, hid: &str) -> Value {
    err(if save.is_none() { s("err_no_world") } else { fill(&s("err_holding"), &[("id", hid.into())]) })
}

fn bonus(save: &Save, hid: &str, kind: &str) -> i64 {
    let c = one(save, "SELECT COUNT(*) FROM upgrade WHERE holding=?1 AND kind=?2", params![hid, kind]);
    let u = &d()["upgrades"][kind];
    (c * u["bonus"].as_i64().unwrap_or(0)).min(u["cap"].as_i64().unwrap_or(0))
}

/// (rent units a day, price units, yield units a day) of a holding's terms.
fn units(kind: &str, tenure: &str, land_use: &str, acres: i64) -> (i64, i64, i64) {
    let y = if kind == "land" { d()["uses"][land_use].as_i64().unwrap_or(0) * acres } else { 0 };
    let price = if kind == "land" { y * n("payback_days") } else { kd(kind, "buy") };
    (if tenure == "rent" { kd(kind, "rent") } else { 0 }, price, y)
}

/// (rent, wages, income) coins a day; nothing while evicted.
fn rates(save: &Save, h: &Holding) -> (i64, i64, i64) {
    if h.status != "active" {
        return (0, 0, 0);
    }
    let (rent, _, y) = units(&h.kind, &h.tenure, &h.land_use, h.acres);
    let rent = if rent != 0 { crate::power::skillfx::vali(&save.dir, &format!("housing.kinds.{}.rent", h.kind), rent, None) } else { 0 };
    let tiers: Vec<String> = save.con().prepare("SELECT tier FROM staff WHERE holding=?1")
        .and_then(|mut st| st.query_map([&h.id], |r| r.get(0))?.collect()).unwrap_or_default();
    let wages = tiers.iter().map(|t| {
        let w = crate::power::skillfx::vali(&save.dir, &format!("housing.wages.{t}"), d()["wages"][t].as_i64().unwrap_or(0), None);
        coins_at(save, &h.place, w)
    }).sum();
    (coins_at(save, &h.place, rent), wages, coins_at(save, &h.place, y + bonus(save, &h.id, "income")))
}

fn cap(save: &Save, h: &Holding) -> i64 {
    crate::power::skillfx::vali(&save.dir, &format!("housing.kinds.{}.stash", h.kind), kd(&h.kind, "stash"), None) + bonus(save, &h.id, "storage")
}

fn used(save: &Save, hid: &str) -> i64 { one(save, "SELECT COALESCE(SUM(qty), 0) FROM stash WHERE holding=?1", params![hid]) }

struct Terms { name: String, place: String, kind: String, tenure: String, land_use: String, acres: i64, note: String }

/// Validate an AI holding {name, place, kind, tenure, use?, acres?, note?} -> the terms, or the errors.
fn terms(save: &Save, data: &Value) -> Result<Terms, Vec<String>> {
    if !data.is_object() {
        return Err(vec!["holding: expected a JSON object".into()]);
    }
    let mut errs = vec![];
    let (name, kind) = (str_of(&data["name"]), str_of(&data["kind"]).to_lowercase());
    let tenure = match str_of(&data["tenure"]).to_lowercase() { t if t.is_empty() => "own".to_string(), t => t };
    if name.is_empty() {
        errs.push("holding: no name".to_string());
    }
    let pid = crate::world::world::find(save, &str_of(&data["place"]));
    if pid.is_empty() {
        errs.push(format!("holding: unknown place '{}'", str_of(&data["place"])));
    }
    if d()["kinds"].get(&kind).is_none() {
        errs.push(format!("holding: kind '{kind}' must be one of {}", keys("kinds")));
        return Err(errs);
    }
    if tenure != "rent" && tenure != "own" {
        errs.push("holding: tenure must be rent or own".into());
    }
    let (mut land_use, mut acres) = (String::new(), 0);
    if kind == "land" {
        land_use = str_of(&data["use"]).to_lowercase();
        let a = if data.get("acres").is_none() { Some(1) } else { data["acres"].as_i64() };
        if d()["uses"].get(&land_use).is_none() {
            errs.push(format!("land: use '{land_use}' must be one of {}", keys("uses")));
        }
        if !a.is_some_and(|a| (1..=n("max_acres")).contains(&a)) {
            errs.push(format!("land: acres must be 1..{}", n("max_acres")));
        }
        if tenure == "rent" {
            errs.push("land: deeds are bought, not rented".into());
        }
        acres = a.unwrap_or(0);
    } else if tenure == "rent" && kd(&kind, "rent") == 0 {
        errs.push(format!("a {kind} can't be rented"));
    } else if tenure == "own" && kd(&kind, "buy") == 0 {
        errs.push(format!("a {kind} can't be bought"));
    }
    if !errs.is_empty() {
        return Err(errs);
    }
    Ok(Terms { name, place: pid, kind, tenure, land_use, acres, note: cut(&str_of(&data["note"]), 200) })
}

/// What a holding would cost: {rent (a day), upfront (paid now), yield (a day), coin} or {error}.
pub fn quote(root: &Path, data: &Value) -> Value {
    let Some(save) = db(root) else { return err(s("err_no_world")) };
    let t = match terms(&save, data) { Ok(t) => t, Err(e) => return err(e.join("; ")) };
    let (rent, price, y) = units(&t.kind, &t.tenure, &t.land_use, t.acres);
    let rent = coins_at(&save, &t.place, rent);
    let upfront = if t.tenure == "rent" { rent * n("rent_days") } else { coins_at(&save, &t.place, price) };
    json!({"rent": rent, "upfront": upfront, "yield": coins_at(&save, &t.place, y), "coin": money(root, &save).2})
}

fn use_text(kind: &str, acres: i64, land_use: &str) -> String {
    if kind == "land" { format!(" ({acres} acres of {land_use})") } else { String::new() }
}

/// Rent / buy an AI-invented holding (a deed for land). -> {id, upfront, ops (Records: coins), note} or {error}.
pub fn acquire(root: &Path, data: &Value, now: Option<i64>) -> Value {
    let q = quote(root, data);
    if q.get("error").is_some() {
        return q;
    }
    let save = db(root).unwrap();
    let Ok(t) = terms(&save, data) else { return q };
    let (upfront, rent) = (q["upfront"].as_i64().unwrap_or(0), q["rent"].as_i64().unwrap_or(0));
    let (ops, coin) = match pay(root, &save, upfront) { Ok(x) => x, Err(e) => return err(e) };
    let hid = new_id(&save, "holding", "home:", &t.name);
    let o = one(&save, "SELECT COALESCE(MAX(ord), -1) + 1 FROM holding", params![]);
    let (dy, owed) = (day(root, now), if t.tenure == "rent" { -upfront } else { 0 });
    exec(&save, &format!("INSERT INTO holding(ord, {H_COLS}) VALUES (?1,?2,?3,?4,?5,?6,?7,?8,?9,?10,?11,?12,?13)"),
         params![o, hid, t.name, t.place, t.kind, t.tenure, t.land_use, t.acres, "active", dy, owed, -1, t.note]);
    let paid = fill(&s(if t.tenure == "rent" { "paid_rent" } else { "paid_buy" }),
                    &[("total", upfront.to_string()), ("coin", coin), ("days", n("rent_days").to_string()), ("rent", rent.to_string())]);
    let note = fill(&s("acquire_note"), &[("name", t.name.clone()), ("id", hid.clone()), ("tenure", d()["tenure_word"][&t.tenure].as_str().unwrap_or("").into()),
        ("kind", t.kind.clone()), ("place", place_name(&save, &t.place)), ("use", use_text(&t.kind, t.acres, &t.land_use)), ("paid", paid)]);
    json!({"id": hid, "upfront": upfront, "ops": ops, "note": note})
}

/// Give a holding up: a lease ends (no refund), owned property sells back at sell_pct (upgrades not refunded). Debts
/// must be paid and the stash + stable empty. -> {ops, note} or {error}. Call settle first.
pub fn release(root: &Path, hid: &str) -> Value {
    let save = db(root);
    let Some(h) = save.as_ref().and_then(|s| holding(s, hid)) else { return no_holding(&save, hid) };
    let save = save.unwrap();
    let (key, _, coin) = money(root, &save);
    if h.owed > 0 {
        return err(fill(&s("err_debt"), &[("name", h.name), ("owed", h.owed.to_string()), ("coin", coin)]));
    }
    if used(&save, hid) > 0 || one(&save, "SELECT COUNT(*) FROM animal WHERE kept=?1", params![hid]) > 0 {
        return err(fill(&s("err_not_empty"), &[("name", h.name)]));
    }
    let (mut ops, mut refund) = (vec![], String::new());
    if h.tenure == "own" {
        let total = coins_at(&save, &h.place, units(&h.kind, "own", &h.land_use, h.acres).1) * n("sell_pct") / 100;
        ops.push(op(&key, &coin, total));
        refund = fill(&s("refund_note"), &[("total", total.to_string()), ("coin", coin)]);
    }
    let _ = save.tx(|c| {
        let e = |x: rusqlite::Error| x.to_string();
        for t in ["upgrade", "staff", "stash"] {
            c.execute(&format!("DELETE FROM {t} WHERE holding=?1"), [hid]).map_err(e)?;
        }
        c.execute("DELETE FROM holding WHERE id=?1", [hid]).map_err(e)?;
        save_doc_on(c)
    });
    json!({"ops": ops, "note": fill(&s("release_note"), &[("name", h.name), ("id", hid.into()), ("refund", refund)])})
}

/// Hire an AI-invented NPC {npc, name, role, tier (menial / skilled / expert)}. -> {wage, note} or {error}.
pub fn hire(root: &Path, hid: &str, data: &Value) -> Value {
    let save = db(root);
    let Some(h) = save.as_ref().and_then(|s| holding(s, hid)) else { return no_holding(&save, hid) };
    let save = save.unwrap();
    let npc = str_of(&data["npc"]);
    let tier = match str_of(&data["tier"]).to_lowercase() { t if t.is_empty() => "menial".to_string(), t => t };
    let name = match str_of(&data["name"]) { x if x.is_empty() => npc.clone(), x => x };
    let role = match cut(&str_of(&data["role"]), 60) { x if x.is_empty() => "servant".to_string(), x => x };
    if !npc_ok(&npc) {
        return err(format!("staff id '{npc}' must look like npc:name"));
    }
    if d()["wages"].get(&tier).is_none() {
        return err(format!("staff tier '{tier}' must be one of {}", keys("wages")));
    }
    let coin = money(root, &save).2;
    if h.status != "active" {
        return err(fill(&s("err_not_active"), &[("name", h.name), ("owed", h.owed.to_string()), ("coin", coin)]));
    }
    let staff_cap = crate::power::skillfx::vali(root, &format!("housing.kinds.{}.staff", h.kind), kd(&h.kind, "staff"), None);
    let o: Option<i64> = save.con().query_row("SELECT ord FROM staff WHERE holding=?1 AND npc=?2", [hid, &npc], |r| r.get(0)).optional().ok().flatten();
    if o.is_none() && one(&save, "SELECT COUNT(*) FROM staff WHERE holding=?1", params![hid]) >= staff_cap {
        return err(fill(&s("err_staff_cap"), &[("name", h.name), ("n", staff_cap.to_string())]));
    }
    let o = o.unwrap_or_else(|| one(&save, "SELECT COALESCE(MAX(ord), -1) + 1 FROM staff WHERE holding=?1", params![hid]));
    exec(&save, "INSERT OR REPLACE INTO staff(holding, ord, npc, name, role, tier) VALUES (?1,?2,?3,?4,?5,?6)", params![hid, o, npc, name, role, tier]);
    let wage = coins_at(&save, &h.place, d()["wages"][&tier].as_i64().unwrap_or(0));
    json!({"wage": wage, "note": fill(&s("hire_note"), &[("name", name), ("npc", npc), ("home", h.name), ("role", role), ("tier", tier),
        ("wage", wage.to_string()), ("coin", coin)])})
}

pub fn fire(root: &Path, hid: &str, npc: &str) -> Value {
    let save = db(root);
    let h = save.as_ref().and_then(|s| holding(s, hid));
    let name: Option<String> = h.as_ref().and_then(|_| {
        save.as_ref().unwrap().con().query_row("SELECT name FROM staff WHERE holding=?1 AND npc=?2", [hid, npc], |r| r.get(0)).optional().ok().flatten()
    });
    let (Some(h), Some(name)) = (h.clone(), name) else {
        return err(match h { None => fill(&s("err_holding"), &[("id", hid.into())]), Some(h) => format!("{npc} does not work at {}", h.name) });
    };
    exec(save.as_ref().unwrap(), "DELETE FROM staff WHERE holding=?1 AND npc=?2", params![hid, npc]);
    json!({"note": fill(&s("fire_note"), &[("name", name), ("npc", npc.into()), ("home", h.name)])})
}

/// Build an AI-named upgrade {name, kind (rest / craft / storage / income)} on owned property.
/// -> {cost, bonus (the holding's new total for that kind), ops (Records: coins), note} or {error}.
pub fn upgrade(root: &Path, hid: &str, data: &Value) -> Value {
    let save = db(root);
    let Some(h) = save.as_ref().and_then(|s| holding(s, hid)) else { return no_holding(&save, hid) };
    let save = save.unwrap();
    let (name, kind) = (cut(&str_of(&data["name"]), 60), str_of(&data["kind"]).to_lowercase());
    if name.is_empty() {
        return err("upgrade: no name".into());
    }
    let u = &d()["upgrades"][&kind];
    if u.is_null() {
        return err(format!("upgrade kind '{kind}' must be one of {}", keys("upgrades")));
    }
    let coin = money(root, &save).2;
    if h.tenure != "own" {
        return err(fill(&s("err_owned_only"), &[("name", h.name)]));
    }
    if h.status != "active" {
        return err(fill(&s("err_not_active"), &[("name", h.name), ("owed", h.owed.to_string()), ("coin", coin)]));
    }
    let c = one(&save, "SELECT COUNT(*) FROM upgrade WHERE holding=?1", params![hid]);
    if one(&save, "SELECT COUNT(*) FROM upgrade WHERE holding=?1 AND lower(name)=?2", params![hid, name.to_lowercase()]) > 0 {
        return err(fill(&s("err_dup"), &[("name", h.name), ("upgrade", name)]));
    }
    if c >= kd(&h.kind, "upgrades") {
        return err(fill(&s("err_slots"), &[("name", h.name), ("n", c.to_string())]));
    }
    let ucap = u["cap"].as_i64().unwrap_or(0);
    if bonus(&save, hid, &kind) >= ucap {
        return err(fill(&s("err_capped"), &[("name", h.name), ("kind", kind), ("cap", ucap.to_string())]));
    }
    let cost = coins_at(&save, &h.place, u["cost"].as_i64().unwrap_or(0));
    let (ops, coin) = match pay(root, &save, cost) { Ok(x) => x, Err(e) => return err(e) };
    exec(&save, "INSERT INTO upgrade(holding, ord, name, kind) VALUES (?1,?2,?3,?4)", params![hid, c, name, kind]);
    let total = bonus(&save, hid, &kind);
    json!({"cost": cost, "bonus": total, "ops": ops, "note": fill(&s("upgrade_note"), &[("home", h.name), ("name", name), ("kind", kind),
        ("bonus", u["bonus"].as_i64().unwrap_or(0).to_string()), ("total", total.to_string()), ("cost", cost.to_string()), ("coin", coin)])})
}

// ---------------------------------------------------------------- stash + home here

pub fn stash(root: &Path, hid: &str) -> Vec<Value> {
    let Some(save) = db(root) else { return vec![] };
    let rows: Vec<(String, String, i64)> = save.con().prepare("SELECT item, kind, qty FROM stash WHERE holding=?1 ORDER BY ord")
        .and_then(|mut st| st.query_map([hid], |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?)))?.collect()).unwrap_or_default();
    rows.into_iter().map(|(i, k, q)| json!({"item": i, "kind": k, "qty": q})).collect()
}

/// The holding if the hero can use it now: usable (active, or its debt paid) and the hero is there.
fn access(root: &Path, hid: &str) -> Result<(Arc<Save>, Holding), String> {
    let save = db(root).ok_or_else(|| s("err_no_world"))?;
    let h = holding(&save, hid).ok_or_else(|| fill(&s("err_holding"), &[("id", hid.into())]))?;
    if h.status != "active" && h.owed > 0 {
        return Err(fill(&s("err_not_active"), &[("name", h.name), ("owed", h.owed.to_string()), ("coin", money(root, &save).2)]));
    }
    if !hero_chain(root, &save).contains(&h.place) {
        return Err(fill(&s("err_not_here"), &[("name", h.name)]));
    }
    Ok((save, h))
}

/// Store carried items at the holding. -> {ops (Records: item -qty), note} or {error}.
pub fn stash_put(root: &Path, hid: &str, item: &str, qty: i64) -> Value {
    let (save, h) = match access(root, hid) { Ok(x) => x, Err(e) => return err(e) };
    if qty < 1 {
        return err(s("err_qty"));
    }
    let items = crate::items::charsheet::parse(root).items;
    let Some(it) = items.iter().find(|x| x.item.to_lowercase() == item.trim().to_lowercase()).filter(|x| x.qty >= qty) else {
        return err(fill(&s("err_not_carried"), &[("qty", qty.to_string()), ("item", item.into())]));
    };
    let (u, c) = (used(&save, hid), cap(&save, &h));
    if u + qty > c {
        return err(fill(&s("err_stash_full"), &[("name", h.name), ("left", (c - u).max(0).to_string())]));
    }
    let r: Option<(i64, i64)> = save.con().query_row("SELECT ord, qty FROM stash WHERE holding=?1 AND lower(item)=?2", [hid, &it.item.to_lowercase()],
        |r| Ok((r.get(0)?, r.get(1)?))).optional().ok().flatten();
    let (o, have) = r.unwrap_or_else(|| (one(&save, "SELECT COALESCE(MAX(ord), -1) + 1 FROM stash WHERE holding=?1", params![hid]), 0));
    exec(&save, "INSERT OR REPLACE INTO stash(holding, ord, item, kind, qty) VALUES (?1,?2,?3,?4,?5)", params![hid, o, it.item, it.kind, have + qty]);
    json!({"ops": [{"op": "item", "name": it.item, "qty": -qty, "why": s("why")}],
           "note": fill(&s("stash_put_note"), &[("qty", qty.to_string()), ("item", it.item.clone()), ("home", h.name), ("used", (u + qty).to_string()), ("cap", c.to_string())])})
}

/// Take stored items back. -> {ops (Records: item +qty), note} or {error}.
pub fn stash_take(root: &Path, hid: &str, item: &str, qty: i64) -> Value {
    let (save, h) = match access(root, hid) { Ok(x) => x, Err(e) => return err(e) };
    if qty < 1 {
        return err(s("err_qty"));
    }
    let r: Option<(String, String, i64)> = save.con().query_row("SELECT item, kind, qty FROM stash WHERE holding=?1 AND lower(item)=?2",
        [hid, &item.trim().to_lowercase()], |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?))).optional().ok().flatten();
    let Some((name, kind, have)) = r.filter(|r| r.2 >= qty) else {
        return err(fill(&s("err_not_stored"), &[("name", h.name), ("qty", qty.to_string()), ("item", item.into())]));
    };
    if have == qty {
        exec(&save, "DELETE FROM stash WHERE holding=?1 AND item=?2", params![hid, name]);
    } else {
        exec(&save, "UPDATE stash SET qty=?1 WHERE holding=?2 AND item=?3", params![have - qty, hid, name]);
    }
    let note = fill(&s("stash_take_note"), &[("qty", qty.to_string()), ("item", name.clone()), ("home", h.name.clone()),
        ("used", used(&save, hid).to_string()), ("cap", cap(&save, &h).to_string())]);
    json!({"ops": [{"op": "item", "name": name, "qty": qty, "new": true, "kind": kind, "why": s("why")}], "note": note})
}

/// skillfx.md must-fix 5: a skill use's home op {delta, holding?} (delta clamped by the skill's envelope): what the
/// holding owes moves by delta (never below 0). holding default = the hero's home here. -> {ops, note} / {story} / {error}.
pub fn apply_system(root: &Path, op: &Value) -> Value {
    let dl = crate::power::skillfx::sys_n(op, &["delta", "amount", "owed"], 0);
    if dl == 0 {
        return json!({"story": true});
    }
    let save = db(root);
    let hid = match op["holding"].as_str().map(str::trim).unwrap_or("") { "" => home_here(root), x => x.to_string() };
    let h = save.as_ref().filter(|_| !hid.is_empty()).and_then(|sv| holding(sv, &hid));
    let (Some(save), Some(h)) = (save.clone(), h) else {
        return err(if save.is_none() { s("err_no_world") } else { crate::power::skillfx::sys_text("sys_no_home", &[]) });
    };
    let owed = (h.owed + dl).max(0);
    exec(&save, "UPDATE holding SET owed=?1 WHERE id=?2", params![owed, hid]);
    json!({"ops": [], "note": crate::power::skillfx::sys_text("sys_owed", &[("name", &h.name), ("old", &h.owed.to_string()), ("new", &owed.to_string())])})
}

/// The id of the hero's usable home (room / house / manor) at the hero's place (the nearest up the tree), or "".
pub fn home_here(root: &Path) -> String {
    let Some(save) = db(root) else { return String::new() };
    let ch = hero_chain(root, &save);
    holdings(&save).into_iter()
        .filter(|h| d()["kinds"][&h.kind]["home"].as_bool() == Some(true) && h.status == "active")
        .filter_map(|h| ch.iter().position(|p| *p == h.place).map(|i| (i, h.id)))
        .min().map(|x| x.1).unwrap_or_default()
}

/// Rest quality steps from the home here (needs::sleep adds it at home), capped.
pub fn rest_bonus(root: &Path) -> i64 {
    let hid = home_here(root);
    if hid.is_empty() { 0 } else { db(root).map_or(0, |s| bonus(&s, &hid, "rest")) }
}

/// Crafting check bonus from the home here (workshop upgrades), capped.
pub fn craft_bonus(root: &Path) -> i64 {
    let hid = home_here(root);
    if hid.is_empty() { 0 } else { db(root).map_or(0, |s| bonus(&s, &hid, "craft")) }
}

// ---------------------------------------------------------------- the code clock

enum Due { H(Holding, (i64, i64, i64), i64), A(Animal) }

/// Run rent, wages, income and boarding fees up to `now` (calendar days since each was last settled). Each holding's
/// income pays its own bills first, the rest goes to the hero; then debts are paid from the coins in order.
/// -> {ops (Records: one coins op), evicted, left (npc ids), sold (animal ids), notes, note}. Once per turn, in the turn tx.
pub fn settle(root: &Path, now: Option<i64>) -> Value {
    let Some(save) = db(root) else { return err(s("err_no_world")) };
    let (dy, grace) = (day(root, now), n("grace_days"));
    let (key, have0, coin) = money(root, &save);
    let (mut have, mut delta) = (have0.unwrap_or(0), 0i64);
    let mut todo: Vec<(Due, i64, i64)> = vec![]; // what, owed, income left over
    let hs = holdings(&save);
    for h in &hs {
        let days = (dy - h.day).max(0);
        let r = rates(&save, h);
        let owed = h.owed + days * (r.0 + r.1);
        let take = owed.max(0).min(days * r.2);
        have += days * r.2 - take;
        delta += days * r.2 - take;
        todo.push((Due::H(h.clone(), r, days), owed - take, days * r.2 - take));
    }
    for a in animals(&save) {
        let board = if a.active || hs.iter().any(|h| h.id == a.kept) { 0 } else { coins_at(&save, &a.kept, class_of(&a)["board"].as_i64().unwrap_or(0)) };
        let owed = a.owed + (dy - a.day).max(0) * board;
        todo.push((Due::A(a), owed, 0));
    }
    let (mut evicted, mut left, mut sold, mut notes) = (vec![], vec![], vec![], vec![]);
    let _ = save.tx(|c| {
        let e = |x: rusqlite::Error| x.to_string();
        for (due, owed0, gain) in todo {
            let pay = owed0.max(0).min(have.max(0));
            let mut owed = owed0 - pay;
            have -= pay;
            delta -= pay;
            match due {
                Due::H(h, r, days) => {
                    let (mut status, mut warned) = (h.status.clone(), h.warned);
                    if days > 0 && status == "active" && (r.0 != 0 || r.1 != 0 || r.2 != 0) {
                        notes.push(fill(&s("settle_line"), &[("name", h.name.clone()), ("days", days.to_string()), ("rent", r.0.to_string()),
                            ("wages", r.1.to_string()), ("income", r.2.to_string()), ("coin", coin.clone()), ("delta", format!("{:+}", gain - pay)),
                            ("owe", if owed > 0 { fill(&s("owe_note"), &[("owed", owed.to_string())]) } else { String::new() })]));
                    }
                    if owed <= 0 {
                        warned = -1;
                    } else if warned < 0 {
                        warned = dy;
                        notes.push(fill(&s("warn_note"), &[("name", h.name.clone()), ("owed", owed.to_string()), ("coin", coin.clone()),
                            ("grace", grace.to_string()), ("what", s(if h.tenure == "rent" { "warn_rent" } else { "warn_wages" }))]));
                    } else if dy - warned >= grace && status == "active" {
                        let who: Vec<(String, String)> = c.prepare("SELECT npc, name FROM staff WHERE holding=?1 ORDER BY ord")
                            .and_then(|mut st| st.query_map([&h.id], |r| Ok((r.get(0)?, r.get(1)?)))?.collect()).map_err(e)?;
                        c.execute("DELETE FROM staff WHERE holding=?1", [&h.id]).map_err(e)?;
                        left.extend(who.iter().map(|w| w.0.clone()));
                        if h.tenure == "rent" {
                            status = "evicted".into();
                            evicted.push(h.id.clone());
                            notes.push(fill(&s("evict_note"), &[("name", h.name.clone()), ("owed", owed.to_string()), ("coin", coin.clone())]));
                        } else {
                            (owed, warned) = (0, -1);
                            let names: Vec<String> = who.into_iter().map(|w| w.1).collect();
                            let names = if names.is_empty() { "nobody".to_string() } else { names.join(", ") };
                            notes.push(fill(&s("left_note"), &[("name", h.name.clone()), ("who", names)]));
                        }
                    }
                    c.execute("UPDATE holding SET status=?1, day=?2, owed=?3, warned=?4 WHERE id=?5", params![status, dy, owed, warned, h.id]).map_err(e)?;
                }
                Due::A(a) => {
                    let mut warned = a.warned;
                    if owed <= 0 {
                        warned = -1;
                    } else if warned < 0 {
                        warned = dy;
                        notes.push(fill(&s("warn_note"), &[("name", a.name.clone()), ("owed", owed.to_string()), ("coin", coin.clone()),
                            ("grace", grace.to_string()), ("what", fill(&s("warn_board"), &[("name", a.name.clone())]))]));
                    } else if dy - warned >= grace {
                        c.execute("DELETE FROM animal WHERE id=?1", [&a.id]).map_err(e)?;
                        sold.push(a.id.clone());
                        notes.push(fill(&s("sold_note"), &[("name", a.name.clone())]));
                        continue;
                    }
                    c.execute("UPDATE animal SET day=?1, owed=?2, warned=?3 WHERE id=?4", params![dy, owed, warned, a.id]).map_err(e)?;
                }
            }
        }
        save_doc_on(c)
    });
    let ops: Vec<Value> = if delta != 0 { vec![op(&key, &coin, delta)] } else { vec![] };
    json!({"evicted": evicted, "left": left, "sold": sold, "notes": notes, "ops": ops, "note": notes.join("\n")})
}

// ---------------------------------------------------------------- animals

#[derive(Clone)]
pub(crate) struct Animal { pub(crate) id: String, pub(crate) name: String, kind: String, class: String, species: String, personality: String, kept: String, pub(crate) active: bool, day: i64, owed: i64, warned: i64 }

fn a_row(r: &rusqlite::Row) -> rusqlite::Result<Animal> {
    Ok(Animal { id: r.get(0)?, name: r.get(1)?, kind: r.get(2)?, class: r.get(3)?, species: r.get(4)?, personality: r.get(5)?, kept: r.get(6)?,
                active: r.get::<_, i64>(7)? != 0, day: r.get(8)?, owed: r.get(9)?, warned: r.get(10)? })
}

fn animal(save: &Save, aid: &str) -> Option<Animal> {
    save.con().query_row(&format!("SELECT {A_COLS} FROM animal WHERE id=?1"), [aid], a_row).optional().ok().flatten()
}

pub(crate) fn animals(save: &Save) -> Vec<Animal> {
    save.con().prepare(&format!("SELECT {A_COLS} FROM animal ORDER BY ord")).and_then(|mut st| st.query_map([], a_row)?.collect()).unwrap_or_default()
}

fn classes_of(kind: &str) -> &'static Value { &d()[if kind == "mount" { "mounts" } else { "pets" }] }
fn class_of(a: &Animal) -> &'static Value { &classes_of(&a.kind)[&a.class] }
fn slot(kind: &str) -> &'static str { if kind == "mount" { "mount" } else { "pet" } }

struct Limit { kind: String, species: String, place: String, cap: i64, why: String }

fn matches(l: &Limit, a: &Animal) -> bool {
    (l.kind == "any" || l.kind == a.kind) && (l.species.is_empty() || l.species == a.species.to_lowercase() || l.species == a.class.to_lowercase())
}

fn limits(save: &Save) -> Vec<Limit> {
    save.con().prepare("SELECT kind, species, place, cap, why FROM animal_limit ORDER BY kind, species, place")
        .and_then(|mut st| st.query_map([], |r| Ok(Limit { kind: r.get(0)?, species: r.get(1)?, place: r.get(2)?, cap: r.get(3)?, why: r.get(4)? }))?.collect())
        .unwrap_or_default()
}

fn limit_text(save: &Save, l: &Limit) -> String {
    let place = if l.place.is_empty() { String::new() } else { place_name(save, &l.place) };
    fill(&s("limit_text"), &[("kind", l.kind.clone()), ("species", if l.species.is_empty() { String::new() } else { format!(" {}", l.species) }),
        ("cap", l.cap.to_string()), ("place", if place.is_empty() { String::new() } else { format!(" in {place}") })])
}

/// Why a place limit forbids using this animal where the hero is ("" = fine).
fn blocked(save: &Save, a: &Animal, ch: &[String]) -> String {
    limits(save).iter().find(|l| !l.place.is_empty() && ch.contains(&l.place) && l.cap < 1 && matches(l, a))
        .map(|l| if l.why.is_empty() { limit_text(save, l) } else { l.why.clone() }).unwrap_or_default()
}

/// Store an AI-declared limit {kind (mount / pet / familiar / any), species?, place?, max >= 0, why, lift?}. No place: the
/// most the hero may own; with a place: such animals can't be used inside it. -> {note} or {error}.
pub fn set_limit(root: &Path, data: &Value) -> Value {
    let Some(save) = db(root) else { return err(s("err_no_world")) };
    let kind = match str_of(&data["kind"]).to_lowercase() { k if k.is_empty() => "any".to_string(), k => k };
    let species = str_of(&data["species"]).to_lowercase();
    if !list("limit_kinds").contains(&kind) {
        return err(format!("limit kind '{kind}' must be one of {}", list("limit_kinds").join(", ")));
    }
    let mut place = String::new();
    if !str_of(&data["place"]).is_empty() {
        place = crate::world::world::find(&save, &str_of(&data["place"]));
        if place.is_empty() {
            return err(format!("limit: unknown place '{}'", str_of(&data["place"])));
        }
    }
    let Some(cap) = (if data.get("max").is_none() { Some(0) } else { data["max"].as_i64() }).filter(|c| *c >= 0) else {
        return err("limit: max must be a whole number >= 0".into());
    };
    let l = Limit { kind, species, place, cap, why: cut(&str_of(&data["why"]), 120) };
    if data["lift"].as_bool() == Some(true) {
        exec(&save, "DELETE FROM animal_limit WHERE kind=?1 AND species=?2 AND place=?3", params![l.kind, l.species, l.place]);
        return json!({"note": fill(&s("limit_lift"), &[("text", limit_text(&save, &l))])});
    }
    exec(&save, "INSERT OR REPLACE INTO animal_limit(kind, species, place, cap, why) VALUES (?1,?2,?3,?4,?5)", params![l.kind, l.species, l.place, l.cap, l.why]);
    json!({"note": fill(&s("limit_note"), &[("text", limit_text(&save, &l))])})
}

fn where_text(save: &Save, a: &Animal, coin: &str) -> String {
    if a.active {
        return s("where_active");
    }
    if let Some(h) = holding(save, &a.kept) {
        return fill(&s("where_home"), &[("home", h.name)]);
    }
    fill(&s("where_board"), &[("place", place_name(save, &a.kept)),
        ("board", coins_at(save, &a.kept, class_of(a)["board"].as_i64().unwrap_or(0)).to_string()), ("coin", coin.into())])
}

/// Where to keep an animal: `whr` (a holding of the hero here), else the home here with room, else boarded at the
/// hero's settlement. -> kept, or the error.
fn stow(save: &Save, a: &Animal, ch: &[String], whr: &str) -> Result<String, String> {
    let room = |h: &Holding| {
        a.kind != "mount" || one(save, "SELECT COUNT(*) FROM animal WHERE kept=?1 AND kind='mount' AND id<>?2", params![h.id, a.id]) < kd(&h.kind, "stable")
    };
    if !whr.is_empty() {
        let h = holding(save, whr);
        let Some(h) = h.filter(|h| ch.contains(&h.place) && h.status == "active") else {
            let name = holding(save, whr).map(|h| h.name);
            return Err(fill(&s(if name.is_some() { "err_not_here" } else { "err_not_yours" }), &[("name", name.unwrap_or_else(|| whr.into()))]));
        };
        if !room(&h) {
            return Err(fill(&s("err_stable_full"), &[("home", h.name.clone()), ("n", kd(&h.kind, "stable").to_string())]));
        }
        return Ok(h.id);
    }
    let best = holdings(save).into_iter().enumerate()
        .filter(|(_, h)| h.status == "active" && ch.contains(&h.place) && room(h))
        .map(|(i, h)| (ch.iter().position(|p| *p == h.place).unwrap_or(0), i, h.id)).min();
    if let Some((_, _, id)) = best {
        return Ok(id);
    }
    if ch.is_empty() {
        return Err(fill(&s("err_nowhere"), &[("name", a.name.clone())]));
    }
    Ok(settlement(save, &ch[0]))
}

/// The hero gains an AI-invented animal {name, kind (mount / pet / familiar), class, species?, personality?}. Owned-count
/// limits are enforced; it travels with the hero if that slot is free (and no place limit forbids it), else it is kept
/// at the home here / boarded here. buy=true charges its value. -> {id, active, kept, ops, note} or {error}.
pub fn add_animal(root: &Path, data: &Value, buy: bool, now: Option<i64>) -> Value {
    let Some(save) = db(root) else { return err(s("err_no_world")) };
    let mut a = Animal { id: String::new(), name: cut(&str_of(&data["name"]), 60), kind: str_of(&data["kind"]).to_lowercase(),
        class: str_of(&data["class"]).to_lowercase(), species: cut(&str_of(&data["species"]).to_lowercase(), 40),
        personality: cut(&str_of(&data["personality"]), 200), kept: String::new(), active: false, day: day(root, now), owed: 0, warned: -1 };
    if a.name.is_empty() {
        return err("animal: no name".into());
    }
    if !list("animal_kinds").contains(&a.kind) {
        return err(format!("animal kind '{}' must be one of {}", a.kind, list("animal_kinds").join(", ")));
    }
    let classes = classes_of(&a.kind);
    if classes.get(&a.class).is_none() {
        let ks: Vec<&str> = classes.as_object().unwrap().keys().map(String::as_str).collect();
        return err(format!("{} class '{}' must be one of {}", a.kind, a.class, ks.join(", ")));
    }
    if a.species.is_empty() {
        a.species = a.class.clone();
    }
    let owned = animals(&save);
    for l in limits(&save) {
        if l.place.is_empty() && matches(&l, &a) && owned.iter().filter(|x| matches(&l, x)).count() as i64 + 1 > l.cap {
            return err(fill(&s("err_limit"), &[("text", limit_text(&save, &l)), ("why", l.why.clone())]));
        }
    }
    a.id = new_id(&save, "animal", "animal:", &a.name);
    let ch = hero_chain(root, &save);
    let free = !owned.iter().any(|x| x.active && slot(&x.kind) == slot(&a.kind));
    a.active = free && blocked(&save, &a, &ch).is_empty();
    if !a.active {
        a.kept = match stow(&save, &a, &ch, "") { Ok(k) => k, Err(e) => return err(e) };
    }
    let (mut ops, mut paid) = (vec![], String::new());
    if buy {
        let total = coins_at(&save, ch.first().map_or("", String::as_str), classes[&a.class]["value"].as_i64().unwrap_or(0));
        let (o, coin) = match pay(root, &save, total) { Ok(x) => x, Err(e) => return err(e) };
        ops = o;
        paid = fill(&s("animal_paid"), &[("total", total.to_string()), ("coin", coin)]);
    }
    let o = one(&save, "SELECT COALESCE(MAX(ord), -1) + 1 FROM animal", params![]);
    exec(&save, &format!("INSERT INTO animal(ord, {A_COLS}) VALUES (?1,?2,?3,?4,?5,?6,?7,?8,?9,?10,?11,?12)"),
         params![o, a.id, a.name, a.kind, a.class, a.species, a.personality, a.kept, a.active as i64, a.day, 0, -1]);
    let note = fill(&s("animal_note"), &[("name", a.name.clone()), ("id", a.id.clone()), ("kind", a.kind.clone()), ("class", a.class.clone()),
        ("where", where_text(&save, &a, &money(root, &save).2)), ("paid", paid)]);
    json!({"id": a.id, "active": a.active, "kept": a.kept, "ops": ops, "note": note})
}

fn found(root: &Path, aid: &str) -> Result<(Arc<Save>, Animal, Vec<String>), String> {
    let save = db(root).ok_or_else(|| s("err_no_world"))?;
    let a = animal(&save, aid).ok_or_else(|| fill(&s("err_animal"), &[("id", aid.into())]))?;
    let ch = hero_chain(root, &save);
    Ok((save, a, ch))
}

/// Bring a kept animal along (it must be where the hero is, its board paid, no place limit against it). The one in that
/// slot swaps into its old spot. -> {note} or {error}.
pub fn activate(root: &Path, aid: &str, now: Option<i64>) -> Value {
    let (save, a, ch) = match found(root, aid) { Ok(x) => x, Err(e) => return err(e) };
    let coin = money(root, &save).2;
    if a.active {
        return err(fill(&s("err_active"), &[("name", a.name)]));
    }
    let h = holding(&save, &a.kept);
    let spot = h.as_ref().map_or(a.kept.clone(), |h| h.place.clone());
    if !ch.contains(&spot) {
        return err(fill(&s("err_far"), &[("name", a.name.clone()), ("where", where_text(&save, &a, &coin))]));
    }
    let held = h.as_ref().filter(|h| h.status != "active" && h.owed > 0).map(|h| h.owed);
    if a.owed > 0 || held.is_some() {
        let owed = if a.owed > 0 { a.owed } else { held.unwrap_or(0) };
        return err(fill(&s("err_not_active"), &[("name", a.name), ("owed", owed.to_string()), ("coin", coin)]));
    }
    let why = blocked(&save, &a, &ch);
    if !why.is_empty() {
        return err(fill(&s("err_blocked"), &[("name", a.name), ("why", why)]));
    }
    let dy = day(root, now);
    let old = animals(&save).into_iter().find(|x| x.active && slot(&x.kind) == slot(&a.kind));
    let _ = save.tx(|c| {
        let e = |x: rusqlite::Error| x.to_string();
        if let Some(o) = &old {
            c.execute("UPDATE animal SET active=0, kept=?1, day=?2, owed=0, warned=-1 WHERE id=?3", params![a.kept, dy, o.id]).map_err(e)?;
        }
        c.execute("UPDATE animal SET active=1, kept='', day=?1, owed=0, warned=-1 WHERE id=?2", params![dy, aid]).map_err(e)?;
        save_doc_on(c)
    });
    match old {
        None => json!({"note": fill(&s("keep_note"), &[("name", a.name), ("where", s("where_active"))])}),
        Some(o) => {
            let w = animal(&save, &o.id).map(|x| where_text(&save, &x, &coin)).unwrap_or_default();
            json!({"note": fill(&s("swap_note"), &[("name", a.name), ("old", o.name), ("where", w)])})
        }
    }
}

/// Put the active animal away: at `whr` (a holding of the hero here) or the home here, else boarded here.
pub fn keep(root: &Path, aid: &str, whr: &str, now: Option<i64>) -> Value {
    let (save, a, ch) = match found(root, aid) { Ok(x) => x, Err(e) => return err(e) };
    let coin = money(root, &save).2;
    if !a.active {
        return err(fill(&s("err_far"), &[("name", a.name.clone()), ("where", where_text(&save, &a, &coin))]));
    }
    let kept = match stow(&save, &a, &ch, whr) { Ok(k) => k, Err(e) => return err(e) };
    exec(&save, "UPDATE animal SET active=0, kept=?1, day=?2, owed=0, warned=-1 WHERE id=?3", params![kept, day(root, now), aid]);
    let w = animal(&save, aid).map(|x| where_text(&save, &x, &coin)).unwrap_or_default();
    json!({"note": fill(&s("keep_note"), &[("name", a.name), ("where", w)])})
}

/// The animal is gone (sold, freed, died: the AI's story). -> {note} or {error}.
pub fn remove_animal(root: &Path, aid: &str) -> Value {
    let (save, a, _) = match found(root, aid) { Ok(x) => x, Err(e) => return err(e) };
    exec(&save, "DELETE FROM animal WHERE id=?1", params![aid]);
    json!({"note": fill(&s("remove_note"), &[("name", a.name), ("id", aid.into())])})
}

fn active(root: &Path, which: &str) -> (Option<Animal>, String) {
    let Some(save) = db(root) else { return (None, String::new()) };
    let a = animals(&save).into_iter().find(|x| x.active && slot(&x.kind) == which);
    let why = a.as_ref().map(|a| blocked(&save, a, &hero_chain(root, &save))).unwrap_or_default();
    (a, why)
}

/// For the travel track: {mount (id or ""), name, speed_pct (100 = on foot), carry, blocked (why, or "")}.
pub fn travel_mod(root: &Path) -> Value {
    let (a, why) = active(root, "mount");
    match a {
        Some(a) if why.is_empty() => {
            let c = class_of(&a);
            json!({"mount": a.id, "name": a.name, "speed_pct": c["speed"], "carry": c["carry"], "blocked": ""})
        }
        a => json!({"mount": a.as_ref().map_or("", |x| x.id.as_str()), "name": a.as_ref().map_or("", |x| x.name.as_str()),
                    "speed_pct": 100, "carry": 0, "blocked": why}),
    }
}

/// The active pet / familiar's perk for one check with these skill terms: {pet, bonus, watch, blocked}.
pub fn pet_perk(root: &Path, terms: &[String]) -> Value {
    let (a, why) = active(root, "pet");
    match a {
        Some(a) if why.is_empty() => {
            let c = class_of(&a);
            let ts: Vec<&str> = c["terms"].as_array().into_iter().flatten().filter_map(|x| x.as_str()).collect();
            // skill-ladder.md: a term counts by its tag too
            let tags: Vec<String> = ts.iter().map(|x| crate::power::ladder::canon(x)).filter(|x| !x.is_empty()).collect();
            let hit = terms.iter().any(|t| ts.contains(&t.trim().to_lowercase().as_str()) || tags.contains(&crate::power::ladder::canon(t)));
            json!({"pet": a.id, "bonus": if hit { n("pet_bonus") } else { 0 }, "watch": c["watch"].as_bool().unwrap_or(false), "blocked": ""})
        }
        a => json!({"pet": a.as_ref().map_or("", |x| x.id.as_str()), "bonus": 0, "watch": false, "blocked": why}),
    }
}

// ---------------------------------------------------------------- CODE FACTS

/// Holdings (terms, stash, staff, upgrades, daily money, debts + warnings), the home here, animals, limits.
pub fn facts_lines(root: &Path, _now: Option<i64>) -> String {
    let Some(save) = db(root) else { return String::new() };
    let coin = money(root, &save).2;
    let mut lines = vec![];
    for h in holdings(&save) {
        let (rent, wages, income) = rates(&save, &h);
        let ups: Vec<(String, String)> = save.con().prepare("SELECT name, kind FROM upgrade WHERE holding=?1 ORDER BY ord")
            .and_then(|mut st| st.query_map([&h.id], |r| Ok((r.get(0)?, r.get(1)?)))?.collect()).unwrap_or_default();
        let ups: Vec<String> = ups.iter().map(|(nm, k)| format!("{nm} ({k} +{})", d()["upgrades"][k]["bonus"].as_i64().unwrap_or(0))).collect();
        let staff: Vec<(String, String, String, String)> = save.con().prepare("SELECT npc, name, role, tier FROM staff WHERE holding=?1 ORDER BY ord")
            .and_then(|mut st| st.query_map([&h.id], |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?, r.get(3)?)))?.collect()).unwrap_or_default();
        let staff: Vec<String> = staff.iter().map(|(i, nm, r, t)| format!("{nm} ({i}, {r}, {t})")).collect();
        let what = s(if h.tenure == "rent" { "warn_rent" } else { "warn_wages" });
        let owe = if h.owed > 0 && h.status == "active" {
            fill(&s("facts_owe"), &[("owed", h.owed.to_string()), ("coin", coin.clone()), ("warned", h.warned.to_string()),
                ("due", (h.warned + n("grace_days")).to_string()), ("what", what)])
        } else { String::new() };
        let status = if h.status == "active" { String::new() } else {
            fill(&s(if h.owed > 0 { "evicted_owing" } else { "evicted_paid" }), &[("owed", h.owed.to_string()), ("coin", coin.clone())])
        };
        lines.push(fill(&s("facts_holding"), &[("name", h.name.clone()), ("id", h.id.clone()), ("tenure", d()["tenure_word"][&h.tenure].as_str().unwrap_or("").into()),
            ("kind", h.kind.clone()), ("place", place_name(&save, &h.place)), ("use", use_text(&h.kind, h.acres, &h.land_use)), ("status", status),
            ("used", used(&save, &h.id).to_string()), ("cap", cap(&save, &h).to_string()),
            ("staff", if staff.is_empty() { "none".into() } else { staff.join(", ") }), ("ups", if ups.is_empty() { "none".into() } else { ups.join(", ") }),
            ("rent", rent.to_string()), ("wages", wages.to_string()), ("income", income.to_string()), ("coin", coin.clone()), ("owe", owe)]));
    }
    let hid = home_here(root);
    if let Some(h) = holding(&save, &hid) {
        lines.push(fill(&s("facts_home"), &[("name", h.name), ("rest", rest_bonus(root).to_string()), ("craft", craft_bonus(root).to_string())]));
    }
    let ch = hero_chain(root, &save);
    let mut items = vec![];
    for a in animals(&save) {
        let (c, why) = (class_of(&a), blocked(&save, &a, &ch));
        let st = if !a.active {
            where_text(&save, &a, &coin)
        } else if !why.is_empty() {
            fill(&s("facts_blocked"), &[("why", why)])
        } else if a.kind == "mount" {
            fill(&s("facts_mount"), &[("speed", c["speed"].to_string()), ("carry", c["carry"].to_string())])
        } else {
            let ts: Vec<&str> = c["terms"].as_array().into_iter().flatten().filter_map(|x| x.as_str()).collect();
            fill(&s("facts_pet"), &[("kind", a.kind.clone()), ("bonus", n("pet_bonus").to_string()), ("terms", ts.join(", ")),
                ("watch", if c["watch"].as_bool() == Some(true) { s("facts_watch") } else { String::new() })])
        };
        items.push(format!("{} ({}, {}, {}): {st}", a.name, a.id, a.kind, a.species));
    }
    if !items.is_empty() {
        lines.push(fill(&s("facts_animals"), &[("list", items.join("; "))]));
    }
    let lims = limits(&save);
    if !lims.is_empty() {
        let l: Vec<String> = lims.iter().map(|x| limit_text(&save, x) + &if x.why.is_empty() { String::new() } else { format!(" ({})", x.why) }).collect();
        lines.push(fill(&s("facts_limits"), &[("list", l.join("; "))]));
    }
    lines.join("\n")
}

// ---------------------------------------------------------------- tests (parity with housing.py)

#[cfg(test)]
mod tests {
    use super::*;
    const V: &str = include_str!("../../../python/rpgtui/data/housing_vectors.json");

    #[test]
    fn housing_scenario() {
        let v: Value = serde_json::from_str(V).unwrap();
        let (sc, w) = (&v["scenario"], &v["want"]);
        let dir = std::env::temp_dir().join(format!("lb_housing_{}", std::process::id())).join("vale");
        let _ = std::fs::remove_dir_all(&dir);
        let save = crate::core::store::Save::open(&dir).unwrap();
        assert!(crate::world::world::store_world(&save, &v["world"], None).unwrap().is_empty());
        for (name, text) in sc["files"].as_object().unwrap() {
            crate::core::store::write(&dir.join(name), text.as_str().unwrap()).unwrap();
        }
        let st = |x: &Value| x.as_str().unwrap_or("").to_string();
        let mut seen = 0;
        for (i, step) in sc["steps"].as_array().unwrap().iter().enumerate() {
            let (f, a) = (step[0].as_str().unwrap(), &step.as_array().unwrap()[1..]);
            if f == "state" {
                let text = sc["state"].as_str().unwrap().replace("{coins}", &a[0].to_string()).replace("{position}", a[1].as_str().unwrap());
                crate::core::store::write(&dir.join("STATE.md"), text).unwrap();
                continue;
            }
            let got = match f {
                "quote" => quote(&dir, &a[0]),
                "acquire" => acquire(&dir, &a[0], a[1].as_i64()),
                "release" => release(&dir, &st(&a[0])),
                "hire" => hire(&dir, &st(&a[0]), &a[1]),
                "fire" => fire(&dir, &st(&a[0]), &st(&a[1])),
                "upgrade" => upgrade(&dir, &st(&a[0]), &a[1]),
                "stash_put" => stash_put(&dir, &st(&a[0]), &st(&a[1]), a[2].as_i64().unwrap()),
                "stash_take" => stash_take(&dir, &st(&a[0]), &st(&a[1]), a[2].as_i64().unwrap()),
                "stash" => json!(stash(&dir, &st(&a[0]))),
                "home" => json!([home_here(&dir), rest_bonus(&dir), craft_bonus(&dir)]),
                "settle" => settle(&dir, a[0].as_i64()),
                "limit" => set_limit(&dir, &a[0]),
                "add_animal" => add_animal(&dir, &a[0], a[1].as_bool().unwrap(), a[2].as_i64()),
                "activate" => activate(&dir, &st(&a[0]), a[1].as_i64()),
                "keep" => keep(&dir, &st(&a[0]), &st(&a[1]), a[2].as_i64()),
                "remove_animal" => remove_animal(&dir, &st(&a[0])),
                "travel" => travel_mod(&dir),
                "pet" => pet_perk(&dir, &a[0].as_array().unwrap().iter().map(st).collect::<Vec<_>>()),
                "facts" => json!(facts_lines(&dir, a[0].as_i64())),
                _ => panic!("unknown step {f}"),
            };
            let k = format!("{i:02} {f}");
            assert_eq!(got, w[&k], "{k}");
            seen += 1;
        }
        assert_eq!(seen, w.as_object().unwrap().len());
        save.close();
        drop(save);
        crate::core::store::rm_tree(dir.parent().unwrap());
    }
}
