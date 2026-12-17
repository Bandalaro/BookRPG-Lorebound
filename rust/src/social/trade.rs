//! Reputation + merchants + haggling (docs/features/reputation-merchants-haggling.md, Phase 3 wave 1). The AI invents
//! the merchant and says how a faction reacts; code keeps the numbers: a -100..100 standing meter per faction (named
//! tiers, day-capped moves, prices, shop gates), merchant stock priced from the era x class x grade x settlement size
//! and restocked on the code clock, and haggle rounds (opposed 2d6, floor-bound price cuts, capped rounds, a failed
//! round sours the merchant via a Records op, each round a `haggling` practice entry). Own tables (ensure_schema).
//! Tuning + text: python/rpgtui/data/trade.json. Twin: python rpgtui/social/trade.py (vectors data/trade_vectors.json).
use crate::core::store::Save;
use rusqlite::{params, Connection, OptionalExtension};
use serde_json::{json, Value};
use std::path::Path;
use std::sync::{Arc, OnceLock};

pub(crate) fn d() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/trade.json")).expect("trade.json"))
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
pub(crate) fn tiers() -> Vec<String> { d()["tiers"].as_array().unwrap().iter().map(|t| t[1].as_str().unwrap().to_string()).collect() }
pub(crate) fn grades() -> Vec<String> { d()["grades"].as_array().unwrap().iter().map(|g| g[0].as_str().unwrap().to_string()).collect() }
fn tier_ix(t: &str) -> usize { tiers().iter().position(|x| x == t).unwrap_or(0) }

const SCHEMA: [&str; 4] = [
    "CREATE TABLE IF NOT EXISTS standing (key TEXT PRIMARY KEY, name TEXT, value INTEGER, day INTEGER, moved INTEGER)",
    "CREATE TABLE IF NOT EXISTS merchant (id TEXT PRIMARY KEY, ord INTEGER, name TEXT, place TEXT, faction TEXT, rank INTEGER, min_tier TEXT, day INTEGER)",
    "CREATE TABLE IF NOT EXISTS ware (merchant TEXT, ord INTEGER, name TEXT, class TEXT, grade INTEGER, base INTEGER, qty INTEGER, max_qty INTEGER, PRIMARY KEY (merchant, name))",
    "CREATE TABLE IF NOT EXISTS haggle (merchant TEXT, ware TEXT, day INTEGER, rounds INTEGER, price INTEGER, closed INTEGER, PRIMARY KEY (merchant, ware))",
];

/// The tables' .md copy (phase3-wave1-integration.md); the per-day haggle table is not kept.
pub const DOC: &str = "TRADE.md";
/// (table, trade.json heading key, columns, integer column indexes)
pub const MIRROR: [(&str, &str, &[&str], &[usize]); 3] = [
    ("standing", "doc_standing", &["key", "name", "value", "day", "moved"], &[2, 3, 4]),
    ("merchant", "doc_merchants", &["id", "ord", "name", "place", "faction", "rank", "min_tier", "day"], &[1, 5, 7]),
    ("ware", "doc_wares", &["merchant", "ord", "name", "class", "grade", "base", "qty", "max_qty"], &[1, 4, 5, 6, 7]),
];

/// The trade tables (one execute each, so an open turn transaction is never committed early). A save without them
/// (new, or just imported from .md) fills them from TRADE.md.
pub fn ensure_schema(c: &Connection) {
    if c.query_row("SELECT 1 FROM sqlite_master WHERE type='table' AND name='standing'", [], |_| Ok(())).is_ok() {
        return;
    }
    for q in SCHEMA {
        let _ = c.execute(q, []);
    }
    let body: Vec<u8> = c.query_row("SELECT body FROM doc WHERE path=?1", [DOC], |r| r.get(0)).unwrap_or_default();
    let int = |x: &str| { let d = x.trim_start_matches('-'); !d.is_empty() && d.bytes().all(|b| b.is_ascii_digit()) };
    let mut table: Option<&(&str, &str, &[&str], &[usize])> = None;
    for line in String::from_utf8_lossy(&body).split('\n') {
        if let Some(m) = MIRROR.iter().find(|m| line.trim() == d()[m.1].as_str().unwrap_or("").trim().split('\n').next().unwrap_or("")) {
            table = Some(m);
        }
        let cells: Vec<&str> = line.trim().trim_matches('|').split('|').map(str::trim).collect();
        let Some(&(t, _, cols, ints)) = table else { continue };
        if line.starts_with('|') && cells.len() == cols.len() && ints.iter().all(|i| int(cells[*i])) {
            let vals: Vec<rusqlite::types::Value> = cells.iter().enumerate().map(|(i, x)| {
                if ints.contains(&i) { rusqlite::types::Value::Integer(x.parse().unwrap_or(0)) } else { rusqlite::types::Value::Text(x.to_string()) }
            }).collect();
            let qs = vec!["?"; cols.len()].join(", ");
            let _ = c.execute(&format!("INSERT OR REPLACE INTO {t}({}) VALUES ({qs})", cols.join(", ")), rusqlite::params_from_iter(vals));
        }
    }
}

/// Rewrite TRADE.md from the tables (inside the caller's transaction). Twin: trade._save_doc.
pub(crate) fn save_doc(c: &Connection) -> Result<(), String> {
    let mut out = s("doc_head");
    for (t, head, cols, _) in MIRROR {
        out += &s(head);
        out += &crate::core::store::md_rows(c, &format!("SELECT {} FROM {t} ORDER BY {}, {}", cols.join(", "), cols[0], cols[1]))?;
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

/// Every ware name any merchant stocks (the backstop's unowned-gear check). Empty for a plain folder. Twin: python
/// trade.ware_names.
pub fn ware_names(root: &Path) -> Vec<String> {
    let Some(save) = db(root) else { return vec![] };
    let rows: Vec<String> = save.con().prepare("SELECT DISTINCT name FROM ware")
        .and_then(|mut st| st.query_map([], |r| r.get::<_, String>(0))?.collect()).unwrap_or_default();
    rows
}

pub(crate) fn day(root: &Path, now: Option<i64>) -> i64 {
    now.unwrap_or_else(|| crate::core::clock::now(root)).div_euclid(crate::core::clock::day_minutes(&crate::core::clock::calendar(root)))
}

pub(crate) fn template(save: &Save) -> Value {
    let era = save.meta("world_era").unwrap_or_else(|| default_era().to_string());
    crate::world::world::template(&era).or_else(|| crate::world::world::template(default_era())).unwrap_or(Value::Null)
}

pub(crate) fn coin_name(save: &Save) -> String { template(save)["coin"].as_str().unwrap_or("").to_string() }

/// The place's settlement id (itself or the nearest above), else the place id itself.
fn settlement(save: &Save, pid: &str) -> String {
    let mut seen = vec![];
    let mut r = crate::world::world::place(save, pid);
    while let Some(p) = r {
        if seen.contains(&p.id) {
            break;
        }
        if p.level == "settlement" {
            return p.id;
        }
        seen.push(p.id.clone());
        r = if p.parent.is_empty() { None } else { crate::world::world::place(save, &p.parent) };
    }
    pid.to_string()
}

pub(crate) fn state(root: &Path) -> Vec<(String, String)> {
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

/// (resource key, amount) of the hero's money in STATE resources (python needs._coins).
pub(crate) fn coins(m: &[(String, String)]) -> (String, Option<i64>) {
    let words: Vec<&str> = needs_d()["money_words"].as_array().into_iter().flatten().filter_map(|x| x.as_str()).collect();
    let res = sget(m, "resources");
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

// ---------------------------------------------------------------- reputation

pub fn tier(value: i64) -> String {
    let v = value.max(n("min"));
    d()["tiers"].as_array().unwrap().iter().filter(|t| v >= t[0].as_i64().unwrap()).last().unwrap()[1].as_str().unwrap().to_string()
}

/// (value, tier) of a faction; no row / no faction = 0 (neutral).
pub fn standing(root: &Path, faction: &str) -> (i64, String) {
    let v = db(root)
        .and_then(|s| s.con().query_row("SELECT value FROM standing WHERE key=?1", [faction.trim().to_lowercase()], |r| r.get(0)).optional().ok().flatten())
        .unwrap_or(0);
    (v, tier(v))
}

/// base x standing: -100..100 -> +25%..-25% (= world::price with standing value/100, kept integer here).
pub fn rep_price(base: i64, value: i64) -> i64 {
    let v = value.clamp(n("min"), n("max"));
    ((base * (10000 - 25 * v) + 5000).div_euclid(10000)).max(1)
}

/// A shop / quest gated at `min_tier` is open to the hero (no faction = always open).
pub fn allowed(root: &Path, faction: &str, min_tier: &str) -> bool {
    if faction.trim().is_empty() {
        return true;
    }
    let mt = if tiers().iter().any(|t| t == min_tier) { min_tier.to_string() } else { s("default_min_tier") };
    tier_ix(&standing(root, faction).1) >= tier_ix(&mt)
}

/// The AI said how `faction` reacts (a reactions name); code moves the meter, capped at day_cap points of movement
/// per faction per calendar day. -> {faction, from, to, tier, capped, note} or {error}.
pub fn shift(root: &Path, faction: &str, reaction: &str, now: Option<i64>) -> Value {
    let Some(want) = d()["reactions"].get(reaction).and_then(Value::as_i64) else {
        let list: Vec<&str> = d()["reactions"].as_object().unwrap().keys().map(String::as_str).collect();
        return json!({"error": fill(&s("err_reaction"), &[("reaction", reaction.into()), ("list", list.join(", "))])});
    };
    let name = faction.trim().to_string();
    let save = db(root);
    let Some(save) = save.filter(|_| !name.is_empty()) else {
        return json!({"error": if crate::core::store::save_of(root).is_none() { s("err_no_world") } else { "no faction named".into() }});
    };
    let dy = day(root, now);
    let row: Option<(i64, i64, i64)> = save.con()
        .query_row("SELECT value, day, moved FROM standing WHERE key=?1", [name.to_lowercase()], |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?)))
        .optional().ok().flatten();
    let (v, moved) = row.map_or((0, 0), |(v, rd, m)| (v, if rd == dy { m } else { 0 }));
    let want = crate::power::skillfx::vali(root, &format!("trade.reactions.{reaction}"), want, None);
    let room = (crate::power::skillfx::vali(root, "trade.day_cap", n("day_cap"), None) - moved).max(0);
    let to = (v + want.clamp(-room, room)).clamp(n("min"), n("max"));
    let _ = save.tx(|c| {
        c.execute("INSERT OR REPLACE INTO standing(key, name, value, day, moved) VALUES (?1,?2,?3,?4,?5)",
            params![name.to_lowercase(), name, to, dy, moved + (to - v).abs()]).map_err(|x| x.to_string())?;
        save_doc(c)
    });
    let capped = want.abs() > room;
    let note = fill(&s("shift_note"), &[("faction", name.clone()), ("from", v.to_string()), ("to", to.to_string()),
        ("tier", tier(to)), ("capped", if capped { s("capped_note") } else { String::new() })]);
    json!({"faction": name, "from": v, "to": to, "tier": tier(to), "capped": capped, "note": note})
}

fn pct(v: i64) -> String { format!("{}{}%", if v > 0 { "-" } else { "+" }, 25 * v.abs() / 100) }

// ---------------------------------------------------------------- merchants + stock

pub(crate) struct Merchant { pub id: String, pub name: String, pub place: String, pub faction: String, pub rank: i64, pub min_tier: String, pub day: i64 }

pub(crate) fn merchant(save: &Save, mid: &str) -> Option<Merchant> {
    save.con().query_row("SELECT id, name, place, faction, rank, min_tier, day FROM merchant WHERE id=?1", [mid], |r| {
        Ok(Merchant { id: r.get(0)?, name: r.get(1)?, place: r.get(2)?, faction: r.get(3)?, rank: r.get(4)?, min_tier: r.get(5)?, day: r.get(6)? })
    }).optional().ok().flatten()
}

pub(crate) fn base(save: &Save, pid: &str, cls: &str, grade: usize) -> i64 {
    let t = template(save);
    let unit = t["services"]["meal"]["tiers"][0][1].as_i64().unwrap_or(1);
    let size = crate::world::world::place(save, &settlement(save, pid)).map(|p| p.size).unwrap_or_default();
    let pct = t["sizes"].as_array().into_iter().flatten().find(|x| x[0].as_str() == Some(size.as_str())).and_then(|x| x[1].as_i64()).unwrap_or(100);
    ((unit * d()["classes"][cls].as_i64().unwrap() * d()["grades"][grade][1].as_i64().unwrap() * pct + 50) / 100).max(1)
}

fn is_int(v: &Value) -> Option<i64> { v.as_i64() }

/// Store an AI-invented merchant {id npc:.., name, place (id or name), faction?, shrewdness 0..max_rank?, min_tier?,
/// wares [{name, class, grade?, qty?}]}; replaces a merchant with that id. Code prices every ware. -> errors.
pub fn add_merchant(root: &Path, data: &Value, now: Option<i64>) -> Vec<String> {
    let Some(save) = db(root) else { return vec![s("err_no_world")] };
    if !data.is_object() {
        return vec!["merchant: expected a JSON object".into()];
    }
    let str_of = |v: &Value| match v { Value::Null => String::new(), Value::String(x) => x.clone(), x => x.to_string() };
    let mut errs = vec![];
    let mid = str_of(&data["id"]).trim().to_string();
    let name = str_of(&data["name"]).trim().to_string();
    let npc_ok = mid.strip_prefix("npc:").is_some_and(|r| {
        let b = r.as_bytes();
        !b.is_empty() && (b[0].is_ascii_lowercase() || b[0].is_ascii_digit())
            && b.iter().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || *c == b'_' || *c == b'-')
    });
    if !npc_ok {
        errs.push(format!("merchant id '{mid}' must look like npc:name"));
    }
    if name.is_empty() {
        errs.push("merchant: no name".into());
    }
    let pid = crate::world::world::find(&save, str_of(&data["place"]).trim());
    if pid.is_empty() {
        let p = match &data["place"] { Value::Null => "None".to_string(), Value::String(x) => x.clone(), x => x.to_string() };
        errs.push(format!("merchant: unknown place '{p}'"));
    }
    let (gs, classes) = (grades(), d()["classes"].as_object().unwrap());
    let mut wares: Vec<(String, String, usize, i64)> = vec![];
    for w in data["wares"].as_array().into_iter().flatten() {
        let wn = if w.is_object() { str_of(&w["name"]).trim().to_string() } else { String::new() };
        if wn.is_empty() {
            errs.push("ware: no name".into());
            continue;
        }
        let cls = str_of(&w["class"]).trim().to_lowercase();
        if !classes.contains_key(&cls) {
            let list: Vec<&str> = classes.keys().map(String::as_str).collect();
            errs.push(format!("ware {wn}: class '{cls}' must be one of {}", list.join(", ")));
            continue;
        }
        let g = match &w["grade"] {
            Value::String(x) => gs.iter().position(|g| *g == x.trim().to_lowercase()).unwrap_or(0),
            x => is_int(x).filter(|g| (0..gs.len() as i64).contains(g)).map_or(0, |g| g as usize),
        };
        let q = if w.get("qty").is_none() { 1 } else { is_int(&w["qty"]).unwrap_or(1) }.clamp(1, n("max_stock"));
        if !wares.iter().any(|(x, ..)| x.to_lowercase() == wn.to_lowercase()) {
            wares.push((wn, cls, g, q));
        }
    }
    if wares.is_empty() {
        errs.push("merchant: no wares".into());
    }
    if !errs.is_empty() {
        return errs;
    }
    let rank = if data.get("shrewdness").is_none() { n("default_rank") } else { is_int(&data["shrewdness"]).unwrap_or(n("default_rank")) }
        .clamp(0, n("max_rank"));
    let mt = str_of(&data["min_tier"]).trim().to_lowercase();
    let mt = if tiers().contains(&mt) { mt } else { s("default_min_tier") };
    let faction = str_of(&data["faction"]).trim().to_string();
    let bases: Vec<i64> = wares.iter().map(|(_, c, g, _)| base(&save, &pid, c, *g)).collect();
    let dy = day(root, now);
    let _ = save.tx(|c| {
        let e = |x: rusqlite::Error| x.to_string();
        c.execute("DELETE FROM ware WHERE merchant=?1", [&mid]).map_err(e)?;
        c.execute("DELETE FROM haggle WHERE merchant=?1", [&mid]).map_err(e)?;
        let o: i64 = c.query_row("SELECT COALESCE(MAX(ord), -1) + 1 FROM merchant WHERE id<>?1", [&mid], |r| r.get(0)).map_err(e)?;
        c.execute("INSERT OR REPLACE INTO merchant(id, ord, name, place, faction, rank, min_tier, day) VALUES (?1,?2,?3,?4,?5,?6,?7,?8)",
            params![mid, o, name, pid, faction, rank, mt, dy]).map_err(e)?;
        for (i, ((wn, cls, g, q), b)) in wares.iter().zip(&bases).enumerate() {
            c.execute("INSERT INTO ware(merchant, ord, name, class, grade, base, qty, max_qty) VALUES (?1,?2,?3,?4,?5,?6,?7,?8)",
                params![mid, i as i64, wn, cls, *g as i64, b, q, q]).map_err(e)?;
        }
        save_doc(c)
    });
    vec![]
}

fn restock(save: &Save, m: &mut Merchant, dy: i64) {
    if dy > m.day {
        let c = save.con();
        let _ = c.execute("UPDATE ware SET qty=MIN(max_qty, qty + ?1) WHERE merchant=?2", params![(dy - m.day) * n("restock_qty"), m.id]);
        let _ = c.execute("UPDATE merchant SET day=?1 WHERE id=?2", params![dy, m.id]);
        m.day = dy;
    }
}

/// The merchant's wares after restocking to `now`: [{name, class, grade, qty, max_qty, base, floor, price}];
/// price = the asking price (base x standing, floor-bound).
pub fn stock(root: &Path, mid: &str, now: Option<i64>) -> Vec<Value> {
    let Some(save) = db(root) else { return vec![] };
    let Some(mut m) = merchant(&save, mid) else { return vec![] };
    restock(&save, &mut m, day(root, now));
    let v = standing(root, &m.faction).0;
    let fp = n("floor_base") + n("floor_per_rank") * m.rank;
    let gs = grades();
    // appearance-dress.md: the look here moves the asking price a few %; reputation-fame.md: a merchant who knows the
    // name -10% (fame) / +10% (infamy); the sum capped at look_fame_cap each way
    let lc = n("look_fame_cap");
    let pct = (crate::social::appearance::price_pct(root) + crate::social::fame::recognition(root, "", mid)["price_pct"].as_i64().unwrap_or(0)).clamp(-lc, lc);
    let rows: Vec<(String, String, i64, i64, i64, i64)> = save.con()
        .prepare("SELECT name, class, grade, base, qty, max_qty FROM ware WHERE merchant=?1 ORDER BY ord")
        .and_then(|mut st| st.query_map([mid], |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?, r.get(3)?, r.get(4)?, r.get(5)?)))?.collect())
        .unwrap_or_default();
    rows.into_iter().map(|(nm, c, g, b, q, mx)| {
        let fl = (b * fp / 100).max(1);
        json!({"name": nm, "class": c, "grade": gs[g as usize], "qty": q, "max_qty": mx, "base": b, "floor": fl,
               "price": fl.max(rep_price(b, v) * (100 + pct) / 100)})
    }).collect()
}

/// Merchant ids in the place's settlement (or at the place itself when it has none), in creation order.
pub fn merchants_at(root: &Path, place: &str) -> Vec<String> {
    let Some(save) = db(root).filter(|_| !place.is_empty()) else { return vec![] };
    let sid = settlement(&save, place);
    let rows: Vec<(String, String)> = save.con().prepare("SELECT id, place FROM merchant ORDER BY ord")
        .and_then(|mut st| st.query_map([], |r| Ok((r.get(0)?, r.get(1)?)))?.collect()).unwrap_or_default();
    rows.into_iter().filter(|(_, p)| settlement(&save, p) == sid).map(|(i, _)| i).collect()
}

/// -> (save, merchant, ware row) or the error.
fn open(root: &Path, mid: &str, ware: &str, now: Option<i64>) -> Result<(Arc<Save>, Merchant, Value), String> {
    let save = db(root).ok_or_else(|| s("err_no_world"))?;
    let m = merchant(&save, mid).ok_or_else(|| fill(&s("err_merchant"), &[("id", mid.into())]))?;
    let w = stock(root, mid, now).into_iter().find(|x| x["name"].as_str().unwrap_or("").to_lowercase() == ware.trim().to_lowercase());
    let v = [("name", m.name.clone()), ("ware", ware.to_string()), ("faction", m.faction.clone()), ("tier", standing(root, &m.faction).1)];
    if !allowed(root, &m.faction, &m.min_tier) {
        return Err(fill(&s("err_closed"), &v));
    }
    let w = w.ok_or_else(|| fill(&s("err_ware"), &v))?;
    if w["qty"].as_i64().unwrap_or(0) < 1 {
        return Err(fill(&s("err_sold_out"), &v));
    }
    Ok((save, m, w))
}

// ---------------------------------------------------------------- haggling

fn md(key: &str, sh: i64, v: &[(&str, String)]) -> Value {
    json!({"key": key, "shift": sh, "why": fill(d()["mod_why"][key].as_str().unwrap_or(""), v)})
}

/// One haggle round. -> {merchant, ware, round, max_rounds, skill, rank, merchant_rank, mods, roll (pipeline outcome for
/// diceledger), drawn, cursor (rng_cursor after), old, price, floor, closed, soured, ops (Records: the souring),
/// practice (entries for practice::log), note} or {error}: nothing changed, no dice drawn.
pub fn haggle(root: &Path, mid: &str, ware: &str, seed: Option<u32>, cursor: Option<u32>, now: Option<i64>) -> Value {
    let now = now.unwrap_or_else(|| crate::core::clock::now(root));
    let (save, m, w) = match open(root, mid, ware, Some(now)) { Ok(x) => x, Err(e) => return json!({"error": e}) };
    let wname = w["name"].as_str().unwrap_or("").to_string();
    let (floor, qty, asking) = (w["floor"].as_i64().unwrap_or(1), w["qty"].as_i64().unwrap_or(0), w["price"].as_i64().unwrap_or(1));
    let dy = day(root, Some(now));
    let h: Option<(i64, i64, i64, i64)> = save.con()
        .query_row("SELECT day, rounds, price, closed FROM haggle WHERE merchant=?1 AND ware=?2", [mid, &wname], |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?, r.get(3)?)))
        .optional().ok().flatten();
    let (mut rounds, old, closed0) = match h { Some((hd, r, p, c)) if hd == dy => (r, p, c), _ => (0, asking, 0) };
    if closed0 != 0 || rounds >= n("max_rounds") {
        return json!({"error": fill(&s("err_rounds"), &[("name", m.name.clone()), ("ware", wname)])});
    }
    let hero = crate::power::practice::hero_id(root);
    let sk = &d()["skills"];   // skill-ladder.md: the trade tag, else persuade; practice goes to the skill that rolled
    let (lt, lp) = (crate::power::ladder::level(root, sk["roll"].as_str().unwrap_or(""), ""), crate::power::ladder::level(root, sk["fallback"].as_str().unwrap_or(""), ""));
    let lv = if lt["rank"].as_i64().unwrap_or(0) >= lp["rank"].as_i64().unwrap_or(0) { lt } else { lp };
    let hr = lv["rank"].as_i64().unwrap_or(0);
    let skill = match lv["skill"].as_str().unwrap_or("") { "" => sk["practice"].as_str().unwrap_or("haggling").to_string(), x => x.to_string() };
    let tr = standing(root, &m.faction).1;
    let mut mods = vec![];
    let tm = crate::power::skillfx::vali(root, &format!("trade.tier_mods.{tr}"), d()["tier_mods"][&tr].as_i64().unwrap_or(0), None);
    if !m.faction.is_empty() && tm != 0 {
        mods.push(md("reputation", tm, &[("faction", m.faction.clone()), ("tier", tr.clone())]));
    }
    let f = crate::social::situation::facts(root, Some(0));
    let (disp, ax) = crate::social::situation::disposition(&f, mid);
    let trust0 = ax.and_then(|a| a.iter().find(|(k, _)| k == "trust")).map_or(0.0, |x| x.1);
    if !disp.is_empty() {
        mods.push(md("relationship", if disp == "ally" { 1 } else { -1 }, &[("name", m.name.clone()), ("disp", disp.into())]));
    }
    // reputation-fame.md / appearance-dress.md: renown and the look move the roll too
    let r = crate::social::fame::recognition(root, "", mid);
    let (rk, rt) = (r["kind"].as_str().unwrap_or("").to_string(), r["tier"].as_str().unwrap_or("").to_string());
    let fs = -crate::social::fame::shift_for(&rk, &rt, r["recognised"].as_bool().unwrap_or(false), "haggle");
    if fs != 0 {
        mods.push(md("fame", fs, &[("name", m.name.clone()), ("kind", rk), ("tier", rt)]));
    }
    let lf = crate::social::appearance::fit(root, None, None);
    let ds = -crate::social::appearance::presence_shift(lf.as_ref(), &["haggle".to_string()]);
    if let (Some(lf), true) = (lf.as_ref(), ds != 0) {
        mods.push(md("dress", ds, &[("desc", crate::social::appearance::desc(&lf["profile"])), ("venue", lf["label"].as_str().unwrap_or("").into())]));
    }
    if qty <= n("scarce_at") {
        mods.push(md("scarcity", -1, &[]));
    }
    let part = crate::core::clock::day_part(now, &crate::core::clock::calendar(root));
    if let Some(sh) = d()["day_part_mods"][part].as_i64().filter(|x| *x != 0) {
        mods.push(md("time", sh, &[("part", part.into()), ("mood", d()["time_mood"][part].as_str().unwrap_or("").into())]));
    }
    let seed = seed.unwrap_or_else(|| crate::games::diceledger::seed_of(root));
    let cursor = cursor.unwrap_or_else(|| int_of(&sget(&state(root), "rng_cursor")).unwrap_or(0) as u32);
    let sit: i64 = mods.iter().map(|x| x["shift"].as_i64().unwrap()).sum();
    let plan = json!({"checks": [{"actor": hero, "action": format!("haggle over {wname}"), "stakes": "the price",
        "capability": hr, "situational": sit, "target": 0, "opposed_by": mid, "opp_capability": m.rank, "opp_situational": 0}]});
    let roll = crate::core::pipeline::roll_checks(&plan, seed, cursor).into_iter().next().unwrap_or(Value::Null);
    let deg = roll["degree"].as_str().unwrap_or("").to_string();
    let cut = crate::power::skillfx::vali(root, &format!("trade.cut_pct.{deg}"), d()["cut_pct"][&deg].as_i64().unwrap_or(0), None);
    let new = if cut != 0 { floor.max(old - (old * cut / 100).max(1)) } else { old };
    rounds += 1;
    let soured = deg == "failure";
    let closed = soured || rounds >= n("max_rounds") || new <= floor;
    let _ = save.con().execute("INSERT OR REPLACE INTO haggle(merchant, ware, day, rounds, price, closed) VALUES (?1,?2,?3,?4,?5,?6)",
        params![mid, wname, dy, rounds, new, closed as i64]);
    let mut ops = vec![];
    if soured {
        let trust = (trust0 - d()["sour"].as_f64().unwrap_or(0.1)).max(-1.0);
        ops.push(json!({"op": "row", "file": "RELATIONSHIPS.md", "values": {"source": mid, "target": s("hero_target"),
            "trust": format!("{trust:.2}")}, "why": "a failed haggle (trade, code)"}));
    }
    let mut end = if soured { s("haggle_soured") } else if new <= floor { s("haggle_floor") } else if closed { s("haggle_last") } else { String::new() };
    if !closed && crate::power::ladder::info_tier(root, sk["info"].as_str().unwrap_or(""), "") >= 2 {   // an Expert reads the floor
        end += &fill(&s("haggle_info"), &[("floor", floor.to_string()), ("coin", coin_name(&save))]);
    }
    let mtext = if mods.is_empty() { String::new() } else {
        format!("; mods {}", mods.iter().map(|x| format!("{} {:+}", x["why"].as_str().unwrap(), x["shift"].as_i64().unwrap())).collect::<Vec<_>>().join(", "))
    };
    let note = fill(&s("haggle_note"), &[("round", rounds.to_string()), ("max", n("max_rounds").to_string()), ("name", m.name.clone()),
        ("ware", wname.clone()), ("skill", skill.clone()), ("hr", hr.to_string()), ("mr", m.rank.to_string()), ("mods", mtext),
        ("total", roll["total"].to_string()), ("opp", roll["opp_total"].to_string()), ("degree", deg.clone()), ("old", old.to_string()),
        ("new", new.to_string()), ("coin", coin_name(&save)), ("end", end)]);
    let drawn = crate::core::pipeline::drawn(std::slice::from_ref(&roll)) as i64;
    json!({"merchant": mid, "ware": wname, "round": rounds, "max_rounds": n("max_rounds"), "skill": skill, "rank": hr,
        "merchant_rank": m.rank, "mods": mods, "roll": roll, "drawn": drawn, "cursor": cursor as i64 + drawn, "old": old,
        "price": new, "floor": floor, "closed": closed, "soured": soured, "ops": ops,
        "practice": [{"actor": hero, "skill": skill, "minutes": n("practice_minutes"), "kind": "use"}], "note": note})
}

/// skillfx.md must-fix 5: a skill use's price op {ware, merchant?, pct} (pct clamped by the skill's envelope; + =
/// cheaper for the hero): today's price of the ware moves, kept like a haggled price (never under the floor; haggle
/// rounds untouched). merchant default = the first one here selling it. -> {ops, note} / {error}.
pub fn apply_system(root: &Path, op: &Value) -> Value {
    let now = crate::core::clock::now(root);
    let pick = |k: &str| Some(crate::core::records::J::from(&op[k])).filter(|j| j.truthy()).map(|j| crate::core::records::py_str(&j));
    let ware = pick("ware").or_else(|| pick("name")).unwrap_or_default().split_whitespace().collect::<Vec<_>>().join(" ");
    let mut mid = op["merchant"].as_str().unwrap_or("").trim().to_string();
    if mid.is_empty() {
        if let Some(sv) = crate::core::store::save_of(root) {
            let pid = crate::world::world::find(&sv, &crate::world::world::here(&sget(&state(root), "position")));
            if !pid.is_empty() {
                mid = merchants_at(root, &pid).into_iter()
                    .find(|m| stock(root, m, Some(now)).iter().any(|w| w["name"].as_str().unwrap_or("").to_lowercase() == ware.to_lowercase()))
                    .unwrap_or_default();
            }
        }
    }
    let (save, m, w) = match open(root, &mid, &ware, Some(now)) { Ok(x) => x, Err(e) => return json!({"error": e}) };
    let pct = crate::power::skillfx::sys_n(op, &["pct", "amount"], 0).clamp(-99, 99);
    let wname = w["name"].as_str().unwrap_or("").to_string();
    let dy = day(root, Some(now));
    let h: Option<(i64, i64, i64, i64)> = save.con()
        .query_row("SELECT day, rounds, price, closed FROM haggle WHERE merchant=?1 AND ware=?2", [&mid, &wname], |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?, r.get(3)?)))
        .optional().ok().flatten();
    let (rounds, old, closed) = match h { Some((hd, r, p, c)) if hd == dy => (r, p, c), _ => (0, w["price"].as_i64().unwrap_or(1), 0) };
    let new = w["floor"].as_i64().unwrap_or(1).max(old - (old * pct).div_euclid(100));
    let _ = save.con().execute("INSERT OR REPLACE INTO haggle(merchant, ware, day, rounds, price, closed) VALUES (?1,?2,?3,?4,?5,?6)",
        params![mid, wname, dy, rounds, new, closed]);
    json!({"ops": [], "note": crate::power::skillfx::sys_text("sys_price", &[("name", &m.name), ("ware", &wname), ("old", &old.to_string()),
        ("new", &new.to_string()), ("coin", &coin_name(&save))])})
}

/// Buy at today's haggled price (else the asking price). -> {merchant, ware, qty, price, total, coin, ops (Records:
/// coins + item), note} or {error}: nothing changed. Stock drops and the haggle closes here (own tables).
pub fn buy(root: &Path, mid: &str, ware: &str, qty: i64, now: Option<i64>) -> Value {
    let now = now.unwrap_or_else(|| crate::core::clock::now(root));
    let (save, m, w) = match open(root, mid, ware, Some(now)) { Ok(x) => x, Err(e) => return json!({"error": e}) };
    let wname = w["name"].as_str().unwrap_or("").to_string();
    let left = w["qty"].as_i64().unwrap_or(0);
    if qty < 1 || qty > left {
        return json!({"error": fill(&s("err_qty"), &[("left", left.to_string())])});
    }
    let h: Option<(i64, i64)> = save.con()
        .query_row("SELECT day, price FROM haggle WHERE merchant=?1 AND ware=?2", [mid, &wname], |r| Ok((r.get(0)?, r.get(1)?)))
        .optional().ok().flatten();
    let dy = day(root, Some(now));
    let price = match h { Some((hd, p)) if hd == dy => p, _ => w["price"].as_i64().unwrap_or(1) };
    let total = price * qty;
    let (key, have) = coins(&state(root));
    let coin = if key.is_empty() { coin_name(&save) } else { key.clone() };
    if let Some(hv) = have.filter(|hv| !key.is_empty() && *hv < total) {
        return json!({"error": fill(&s("err_coins"), &[("coin", coin), ("total", total.to_string()), ("have", hv.to_string())]), "short": total});
    }
    // a ware named like the era's learning item: the GM must register what it teaches
    let word = crate::power::learning::era(root)["manual"].as_str().unwrap_or("").to_string();
    let learns = !word.is_empty() && wname.to_lowercase().contains(&word);
    let kind = if learns { s("learn_kind") } else {
        d()["item_kinds"][w["class"].as_str().unwrap_or("")].as_str().unwrap_or("misc").to_string()
    };
    let mut ops = vec![];
    if !key.is_empty() {
        ops.push(json!({"op": "stat", "key": key, "delta": -total, "why": "bought (trade, code)"}));
    }
    ops.push(json!({"op": "item", "name": wname, "qty": qty, "new": true, "kind": kind, "why": "bought (trade, code)"}));
    let _ = save.tx(|c| {
        let e = |x: rusqlite::Error| x.to_string();
        c.execute("UPDATE ware SET qty=qty-?1 WHERE merchant=?2 AND name=?3", params![qty, mid, wname]).map_err(e)?;
        c.execute("DELETE FROM haggle WHERE merchant=?1 AND ware=?2", [mid, &wname]).map_err(e)?;
        save_doc(c)
    });
    let mut note = fill(&s("buy_note"), &[("qty", qty.to_string()), ("ware", wname.clone()), ("name", m.name.clone()),
        ("total", total.to_string()), ("coin", coin), ("price", price.to_string())]);
    if learns {
        note += &fill(&s("learn_note"), &[("ware", wname.clone()), ("word", word)]);
    }
    json!({"merchant": mid, "ware": wname, "qty": qty, "price": price, "total": total, "coin": key, "ops": ops, "note": note})
}

/// Sell a carried item (code-priced): the merchant must be open to the hero and deal in the item's class; offer = the
/// merchant's floor for that class/grade x sell_pct. mid "" = the first merchant here who buys it. -> {merchant, item,
/// qty, price, total, coin, ops, note} or {error}. A ware of the same name goes back on the shelf (up to its max).
pub fn sell(root: &Path, mid: &str, item: &str, qty: i64, now: Option<i64>) -> Value {
    let now = now.unwrap_or_else(|| crate::core::clock::now(root));
    let Some(save) = db(root) else { return json!({"error": s("err_no_world")}) };
    let name = item.split_whitespace().collect::<Vec<_>>().join(" ");
    let items = if crate::core::store::is_file(&root.join("CHARACTER.md")) { crate::items::charsheet::parse(root).items } else { vec![] };
    let Some(held) = items.into_iter().find(|x| x.item.to_lowercase() == name.to_lowercase()) else {
        return json!({"error": fill(&s("err_sell_none"), &[("item", name)])});
    };
    if qty < 1 || qty > held.qty {
        return json!({"error": fill(&s("err_qty"), &[("left", held.qty.to_string())])});
    }
    let mut mid = mid.to_string();
    if mid.is_empty() {
        let pid = crate::world::world::find(&save, &crate::world::world::here(&sget(&state(root), "position")));
        let ms = if pid.is_empty() { vec![] } else { merchants_at(root, &pid) };
        mid = ms.iter().find(|m| sell_offer(root, m, &held.item, &held.kind, Some(now)).is_ok()).or(ms.first()).cloned().unwrap_or_default();
        if mid.is_empty() {
            return json!({"error": fill(&s("err_sell_nobody"), &[("item", held.item.clone())])});
        }
    }
    let (m, price) = match sell_offer(root, &mid, &held.item, &held.kind, Some(now)) { Ok(x) => x, Err(e) => return json!({"error": e}) };
    let total = price * qty;
    let (key, _) = coins(&state(root));
    let mut ops = vec![];
    if !key.is_empty() {
        ops.push(json!({"op": "stat", "key": key, "delta": total, "why": "sold (trade, code)"}));
    }
    ops.push(json!({"op": "item", "name": held.item, "qty": -qty, "why": "sold (trade, code)"}));
    let low = held.item.to_lowercase();
    let _ = save.tx(|c| {
        c.execute("UPDATE ware SET qty=MIN(max_qty, qty+?1) WHERE merchant=?2 AND lower(name)=?3", params![qty, mid, low]).map_err(|x| x.to_string())?;
        save_doc(c)
    });
    let coin = if key.is_empty() { coin_name(&save) } else { key.clone() };
    let note = fill(&s("sell_note"), &[("qty", qty.to_string()), ("item", held.item.clone()), ("name", m.name.clone()),
        ("total", total.to_string()), ("coin", coin), ("price", price.to_string())]);
    json!({"merchant": mid, "item": held.item, "qty": qty, "price": price, "total": total, "coin": key, "ops": ops, "note": note})
}

/// What `mid` pays for one carried item (name, kind): -> (merchant, price) or the refusal.
pub fn sell_offer(root: &Path, mid: &str, item: &str, kind: &str, now: Option<i64>) -> Result<(Merchant, i64), String> {
    let save = db(root).ok_or_else(|| s("err_no_world"))?;
    let m = merchant(&save, mid).ok_or_else(|| fill(&s("err_merchant"), &[("id", mid.into())]))?;
    let tier = standing(root, &m.faction).1;
    if !allowed(root, &m.faction, &m.min_tier) {
        return Err(fill(&s("err_closed"), &[("name", m.name.clone()), ("faction", m.faction.clone()), ("tier", tier)]));
    }
    let wares = stock(root, mid, now);
    let same = wares.iter().find(|w| w["name"].as_str().unwrap_or("").to_lowercase() == item.to_lowercase());
    // a bought item sells at its ware class (any merchant's ware of that name)
    let seen: Option<String> = save.con()
        .query_row("SELECT class FROM ware WHERE lower(name)=?1", [item.to_lowercase()], |r| r.get(0)).optional().ok().flatten();
    let cls = match same {
        Some(w) => w["class"].as_str().unwrap_or("").to_string(),
        None if seen.is_some() => seen.unwrap_or_default(),
        None if d()["classes"].get(kind).is_some() => kind.to_string(),
        None => s("default_class"),
    };
    if !wares.iter().any(|w| w["class"].as_str() == Some(cls.as_str())) {
        return Err(fill(&s("err_sell_class"), &[("name", m.name.clone()), ("cls", cls)]));
    }
    let gname = same.and_then(|w| w["grade"].as_str()).unwrap_or("");
    let g = d()["grades"].as_array().and_then(|a| a.iter().position(|x| x[0].as_str() == Some(gname))).unwrap_or(0);
    let fl = (base(&save, &m.place, &cls, g) * (d()["floor_base"].as_i64().unwrap_or(60) + d()["floor_per_rank"].as_i64().unwrap_or(5) * m.rank) / 100).max(1);
    Ok((m, (fl * d()["sell_pct"].as_i64().unwrap_or(50) / 100).max(1)))
}

// ---------------------------------------------------------------- CODE FACTS

/// Standing per faction + the merchants in the hero's settlement with today's asking prices.
pub fn facts_lines(root: &Path, now: Option<i64>) -> String {
    let Some(save) = db(root) else { return String::new() };
    let mut lines = vec![];
    let rows: Vec<(String, i64)> = save.con().prepare("SELECT name, value FROM standing ORDER BY key")
        .and_then(|mut st| st.query_map([], |r| Ok((r.get(0)?, r.get(1)?)))?.collect()).unwrap_or_default();
    let low = tier_ix(&s("default_min_tier"));
    if !rows.is_empty() {
        let list: Vec<String> = rows.iter().map(|(nm, v)| {
            fill(&s("facts_standing_item"), &[("faction", nm.clone()), ("value", v.to_string()), ("tier", tier(*v)), ("pct", pct(*v))])
                + &if tier_ix(&tier(*v)) < low { s("facts_closed") } else { String::new() }
        }).collect();
        lines.push(fill(&s("facts_standing"), &[("list", list.join("; "))]));
    }
    let pid = crate::world::world::find(&save, &crate::world::world::here(&sget(&state(root), "position")));
    for mid in merchants_at(root, &pid) {
        let Some(m) = merchant(&save, &mid) else { continue };
        let place = crate::world::world::place(&save, &m.place).map_or(m.place.clone(), |p| p.name);
        let mut v = vec![("name", m.name.clone()), ("id", mid.clone()), ("place", place), ("faction", m.faction.clone()),
            ("tier", standing(root, &m.faction).1), ("coin", coin_name(&save))];
        if !allowed(root, &m.faction, &m.min_tier) {
            lines.push(fill(&s("facts_merchant_closed"), &v));
            continue;
        }
        let wares: Vec<String> = stock(root, &mid, now).iter().map(|w| {
            let q = w["qty"].as_i64().unwrap_or(0);
            fill(&s("facts_ware"), &[("name", w["name"].as_str().unwrap_or("").into()), ("price", w["price"].to_string()),
                ("qty", if q > 0 { format!(" x{q}") } else { " sold out".into() })])
        }).collect();
        v.push(("wares", wares.join(", ")));
        lines.push(fill(&s("facts_merchant"), &v));
    }
    lines.join("\n")
}

/// CODE FACTS: today's price (haggled if haggled) of each ware the move text names, at the merchants here. Twin: python price_lines.
pub fn price_lines(root: &Path, text: &str, now: Option<i64>) -> String {
    let low = text.to_lowercase().split_whitespace().collect::<Vec<_>>().join(" ");
    let Some(save) = db(root) else { return String::new() };
    if low.is_empty() { return String::new(); }
    let pid = crate::world::world::find(&save, &crate::world::world::here(&sget(&state(root), "position")));
    let (mut out, mut shelf) = (vec![], vec![]);
    for mid in merchants_at(root, &pid) {
        let Some(m) = merchant(&save, &mid) else { continue };
        if !allowed(root, &m.faction, &m.min_tier) { continue; }
        let mut wares = vec![];
        for w in stock(root, &mid, now) {
            let wn = w["name"].as_str().unwrap_or("");
            let h: Option<(i64, i64)> = save.con()
                .query_row("SELECT day, price FROM haggle WHERE merchant=?1 AND ware=?2", [&mid, wn], |r| Ok((r.get(0)?, r.get(1)?)))
                .optional().ok().flatten();
            let ask = w["price"].as_i64().unwrap_or(1);
            let (price, hag) = match h { Some((hd, p)) if hd == day(root, now) => (p, true), _ => (ask, false) };
            if w["qty"].as_i64().unwrap_or(0) != 0 { wares.push(format!("{wn} {price}")); }
            if !low.contains(&wn.to_lowercase()) { continue; }
            let how = if hag && price != ask { fill(&s("price_haggled"), &[("ask", ask.to_string())]) } else { String::new() };
            out.push(format!("- {}", fill(&s("price_line"), &[("ware", wn.into()), ("name", m.name.clone()),
                ("price", price.to_string()), ("coin", coin_name(&save)), ("how", how)])));
        }
        if !wares.is_empty() {
            shelf.push(format!("- {}", fill(&s("price_list"), &[("name", m.name.clone()), ("coin", coin_name(&save)), ("wares", wares.join(", "))])));
        }
    }
    // live 12-16: "browse his wares" names no ware and the GM made up 200 taels: a browse / haggle move gets the shelf
    let words: Vec<&str> = d()["browse_words"].as_array().map(|a| a.iter().filter_map(|x| x.as_str()).collect()).unwrap_or_default();
    if out.is_empty() && low.split(|c: char| !c.is_ascii_lowercase()).any(|w| words.contains(&w)) {
        return shelf.join("\n");
    }
    out.join("\n")
}

// ---------------------------------------------------------------- tests (parity with trade.py)

#[cfg(test)]
mod tests {
    use super::*;
    const V: &str = include_str!("../../../python/rpgtui/data/trade_vectors.json");

    #[test]
    fn trade_vectors() {
        let v: Value = serde_json::from_str(V).unwrap();
        for c in v["tier"].as_array().unwrap() {
            assert_eq!(tier(c[0].as_i64().unwrap()), c[1].as_str().unwrap(), "{c}");
        }
        for c in v["rep_price"].as_array().unwrap() {
            assert_eq!(rep_price(c[0].as_i64().unwrap(), c[1].as_i64().unwrap()), c[2].as_i64().unwrap(), "{c}");
        }
    }

    #[test]
    fn trade_scenario() {
        let v: Value = serde_json::from_str(V).unwrap();
        let (sc, w) = (&v["scenario"], &v["want"]);
        let t = sc["now"].as_i64().unwrap();
        let seed = sc["seed"].as_u64().map(|x| x as u32);
        let dir = std::env::temp_dir().join(format!("lb_trade_{}", std::process::id())).join("vale");
        let _ = std::fs::remove_dir_all(&dir);
        let save = crate::core::store::Save::open(&dir).unwrap();
        assert!(crate::world::world::store_world(&save, &v["world"], None).unwrap().is_empty());
        for (name, text) in sc["files"].as_object().unwrap() {
            crate::core::store::write(&dir.join(name), text.as_str().unwrap()).unwrap();
        }
        let chk = |k: &str, got: Value| assert_eq!(got, w[k], "{k}");
        chk("add_bad", json!(add_merchant(&dir, &sc["bad_merchant"], Some(t))));
        chk("add", json!(sc["merchants"].as_array().unwrap().iter().map(|m| add_merchant(&dir, m, Some(t))).collect::<Vec<_>>()));
        chk("stock", json!(stock(&dir, "npc:hilda", Some(t))));
        let sh: Vec<Value> = sc["shifts"].as_array().unwrap().iter().enumerate()
            .map(|(i, x)| shift(&dir, x[0].as_str().unwrap(), x[1].as_str().unwrap(), Some(t + i as i64))).collect();
        chk("shift", json!(sh));
        chk("shift_next_day", shift(&dir, "Fenwick Traders", "grateful", Some(t + 1440)));
        chk("stock_rep", json!(stock(&dir, "npc:hilda", Some(t + 1440))));
        let hg: Vec<Value> = sc["haggles"].as_array().unwrap().iter().map(|x| haggle(&dir, "npc:hilda", x[0].as_str().unwrap(), seed,
            Some(x[1].as_u64().unwrap() as u32), Some(t + 1440 + 60 * x[2].as_i64().unwrap()))).collect();
        chk("haggle", json!(hg));
        chk("buy", buy(&dir, "npc:hilda", "Lantern", 1, Some(t + 1440 + 400)));
        chk("buy_broke", buy(&dir, "npc:hilda", "Longsword", 1, Some(t + 1440 + 600)));
        chk("buy_closed", buy(&dir, "npc:grub", "Lockpicks", 1, Some(t + 1440 + 600)));
        chk("sell", json!(sc["sells"].as_array().unwrap().iter().map(|x| sell(&dir, x[0].as_str().unwrap(), x[1].as_str().unwrap(),
            x[2].as_i64().unwrap(), Some(t + 1440 + 700))).collect::<Vec<_>>()));
        chk("restocked", json!(stock(&dir, "npc:hilda", Some(t + 4 * 1440))));
        chk("merchants_here", json!(merchants_at(&dir, "loc:tankard")));
        chk("facts", json!(facts_lines(&dir, Some(t + 4 * 1440))));
        chk("price_lines", json!(price_lines(&dir, "I want to haggle over the lantern and buy bread", Some(t + 4 * 1440))));
        chk("price_browse", json!(price_lines(&dir, "I browse her wares", Some(t + 4 * 1440))));
        // TRADE.md round trip: the tables rebuilt from the .md copy (an import) trade the same
        save.tx(|c| {
            save_doc(c)?;
            c.execute_batch("DROP TABLE standing; DROP TABLE merchant; DROP TABLE ware; DROP TABLE haggle;").map_err(|x| x.to_string())
        }).unwrap();
        assert_eq!(json!(stock(&dir, "npc:hilda", Some(t + 4 * 1440))), w["restocked"]);
        assert_eq!(json!(facts_lines(&dir, Some(t + 4 * 1440))), w["facts"]);
        // rags + a rusty blade at the palace: the look moves the haggle roll (a `dress` mod), not just the price
        for (name, text) in sc["look_files"].as_object().unwrap() {
            crate::core::store::write(&dir.join(name), text.as_str().unwrap()).unwrap();
        }
        chk("haggle_look", haggle(&dir, "npc:hilda", "Bread", seed, Some(40), Some(t + 5 * 1440)));
        // phase6-ui-audit.md: the /standing journal tab shows it (python: test_phase3)
        assert!(crate::ui::whyview::journal_lines(&dir, "standing").iter().any(|(_, t)| t.contains("Fenwick Traders")));
        save.close();
        drop(save);
        crate::core::store::rm_tree(dir.parent().unwrap());
    }
}
