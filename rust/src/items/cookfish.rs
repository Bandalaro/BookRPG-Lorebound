//! Fishing + cooking + cooking contests (docs/features/fishing-cooking.md, Phase 3 wave 3). The AI invents the fish of a
//! place, names recipes and voices judges / rivals; code keeps the numbers: fishing = 2d6 + fishing rank + mods (water
//! from the place tree, time of day + season from the code clock, rod / net / bait, a spot fished out today), a success
//! draws a second 2d6 for species (rarity gated by the degree) and size; cooking = 2d6 + cooking rank + kitchen +
//! best ingredient -> dish quality by margin; a dish feeds hunger (Records op) and a fine+ dish leaves a capped
//! well-fed buff on the clock; contests = every entrant 2d6 + rank + dish quality, ties to the hero, prize clamped.
//! Own tables (ensure_schema) + COOKFISH.md mirror. Tuning + text: python/rpgtui/data/cookfish.json.
//! Twin: python rpgtui/items/cookfish.py (vectors data/cookfish_vectors.json).
#![allow(dead_code)]
use crate::core::store::Save;
use rusqlite::{params, Connection, OptionalExtension};
use serde_json::{json, Value};
use std::path::Path;
use std::sync::{Arc, OnceLock};

pub(crate) fn d() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/cookfish.json")).expect("cookfish.json"))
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
fn strs(v: &Value) -> Vec<String> { v.as_array().into_iter().flatten().filter_map(|x| x.as_str().map(String::from)).collect() }
pub(crate) fn rar() -> Vec<String> { strs(&d()["rarities"]) }
fn sizes() -> Vec<String> { strs(&d()["sizes"]) }
fn qual() -> Vec<String> { d()["dish_margins"].as_array().unwrap().iter().map(|x| x[1].as_str().unwrap().to_string()).collect() }
fn why(k: &str) -> String { d()["why"][k].as_str().unwrap_or("").to_string() }

const SCHEMA: [&str; 4] = [
    "CREATE TABLE IF NOT EXISTS cf_species (place TEXT, ord INTEGER, name TEXT, rarity TEXT, water TEXT, PRIMARY KEY (place, name))",
    "CREATE TABLE IF NOT EXISTS cf_food (key TEXT PRIMARY KEY, name TEXT, kind TEXT, quality INTEGER, label TEXT)",
    "CREATE TABLE IF NOT EXISTS cf_buff (key TEXT PRIMARY KEY, shift INTEGER, until INTEGER)",
    "CREATE TABLE IF NOT EXISTS cf_spot (place TEXT PRIMARY KEY, day INTEGER, casts INTEGER)",
];

/// The tables' .md copy; the per-day spot table is not kept.
pub const DOC: &str = "COOKFISH.md";
/// (table, cookfish.json heading key, columns, integer column indexes)
pub const MIRROR: [(&str, &str, &[&str], &[usize]); 3] = [
    ("cf_species", "doc_species", &["place", "ord", "name", "rarity", "water"], &[1]),
    ("cf_food", "doc_food", &["key", "name", "kind", "quality", "label"], &[3]),
    ("cf_buff", "doc_buff", &["key", "shift", "until"], &[1, 2]),
];

/// The tables (one execute each, so an open turn transaction is never committed early). A save without them fills
/// them from COOKFISH.md.
pub fn ensure_schema(c: &Connection) {
    if c.query_row("SELECT 1 FROM sqlite_master WHERE type='table' AND name='cf_species'", [], |_| Ok(())).is_ok() {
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

/// Rewrite COOKFISH.md from the tables (inside the caller's transaction). Twin: cookfish._save_doc.
fn save_doc(c: &Connection) -> Result<(), String> {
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

fn db(root: &Path) -> Option<Arc<Save>> {
    let save = crate::core::store::save_of(root)?;
    ensure_schema(&save.con());
    Some(save)
}

/// Python `_str`: null -> "", a string as is, anything else as JSON text.
fn str_of(v: &Value) -> String {
    match v { Value::Null => String::new(), Value::String(x) => x.clone(), x => x.to_string() }
}

/// Any word / phrase of `words` in text, on whole lowercase ASCII-alnum tokens (python needs._has).
fn has(text: &str, words: &[String]) -> bool {
    let low = text.to_lowercase();
    let toks: Vec<&str> = low.split(|c: char| !c.is_ascii_alphanumeric()).filter(|t| !t.is_empty()).collect();
    let t = format!(" {} ", toks.join(" "));
    words.iter().any(|w| t.contains(&format!(" {w} ")))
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
fn coins(m: &[(String, String)]) -> (String, Option<i64>) {
    let words = strs(&needs_d()["money_words"]);
    let res = sget(m, "resources");
    let head = res.split(';').next().unwrap_or("");
    for p in head.split(',').map(str::trim).filter(|p| !p.is_empty()) {
        let (k, v) = p.split_once('=').unwrap_or((p, ""));
        let k = k.trim().to_lowercase();
        if words.contains(&k) {
            return (k, if v.trim().is_empty() { None } else { int_of(v.split('/').next().unwrap_or("")) });
        }
    }
    (String::new(), None)
}

fn hero_place(save: &Save, root: &Path) -> String {
    crate::world::world::find(save, &crate::world::world::here(&sget(&crate::world::needs::st(root), "position")))
}

fn chain(save: &Save, pid: &str) -> Vec<crate::world::world::Place> {
    let mut out: Vec<crate::world::world::Place> = vec![];
    let mut r = crate::world::world::place(save, pid);
    while let Some(p) = r {
        if out.iter().any(|x| x.id == p.id) {
            break;
        }
        r = if p.parent.is_empty() { None } else { crate::world::world::place(save, &p.parent) };
        out.push(p);
    }
    out
}

fn unit(save: &Save) -> i64 {
    let era = save.meta("world_era").unwrap_or_else(|| default_era().to_string());
    let t = crate::world::world::template(&era).or_else(|| crate::world::world::template(default_era())).unwrap_or(Value::Null);
    t["services"]["meal"]["tiers"][0][1].as_i64().unwrap_or(1)
}

/// The carried item: exact name (any case), else the first whose name contains it.
fn carried(root: &Path, name: &str) -> Option<crate::items::charsheet::Item> {
    let items = crate::items::charsheet::parse(root).items;
    let low = name.trim().to_lowercase();
    let i = items.iter().position(|x| x.item.to_lowercase() == low)
        .or_else(|| if low.is_empty() { None } else { items.iter().position(|x| x.item.to_lowercase().contains(&low)) })?;
    items.into_iter().nth(i)
}

struct Food { name: String, kind: String, quality: i64, label: String }

fn food(c: &Connection, name: &str) -> Option<Food> {
    c.query_row("SELECT name, kind, quality, label FROM cf_food WHERE key=?1", [name.trim().to_lowercase()], |r| {
        Ok(Food { name: r.get(0)?, kind: r.get(1)?, quality: r.get(2)?, label: r.get(3)? })
    }).optional().ok().flatten()
}

fn put_food(c: &Connection, name: &str, kind: &str, q: i64, label: &str) -> Result<(), String> {
    c.execute("INSERT OR REPLACE INTO cf_food(key, name, kind, quality, label) VALUES (?1,?2,?3,?4,?5)",
        params![name.to_lowercase(), name, kind, q, label]).map(|_| ()).map_err(|x| x.to_string())
}

fn md(mods: &mut Vec<Value>, key: &str, sh: i64, v: &[(&str, String)]) {
    if sh != 0 {
        mods.push(json!({"key": key, "shift": sh, "why": fill(d()["mod_why"][key].as_str().unwrap_or(""), v)}));
    }
}

fn mtext(mods: &[Value]) -> String {
    if mods.is_empty() {
        return String::new();
    }
    format!("; mods {}", mods.iter().map(|x| format!("{} {:+}", x["why"].as_str().unwrap_or(""), x["shift"].as_i64().unwrap_or(0))).collect::<Vec<_>>().join(", "))
}

fn sum(mods: &[Value]) -> i64 { mods.iter().map(|x| x["shift"].as_i64().unwrap_or(0)).sum() }

fn seed_cursor(root: &Path, seed: Option<u32>, cursor: Option<u32>) -> (u32, u32) {
    let seed = seed.unwrap_or_else(|| crate::games::diceledger::seed_of(root));
    let cursor = cursor.unwrap_or_else(|| int_of(&sget(&crate::world::needs::st(root), "rng_cursor")).unwrap_or(0) as u32);
    (seed, cursor)
}

fn check(actor: &str, action: &str, stakes: &str, cap: i64, sit: i64, target: i64) -> Value {
    json!({"actor": actor, "action": action, "stakes": stakes, "capability": cap, "situational": sit, "target": target,
           "opposed_by": "", "opp_capability": 0, "opp_situational": 0})
}

/// skill-ladder.md: (rank, practice skill) on `kind`'s roll tag (any skill carrying it; none = the default skill name).
fn lvl(root: &Path, kind: &str) -> (i64, String) {
    let sk = &d()["skills"][kind];
    let lv = crate::power::ladder::level(root, sk["roll"].as_str().unwrap_or(""), "");
    let name = match lv["skill"].as_str().unwrap_or("") { "" => s_of(&sk["practice"]), x => x.to_string() };
    (lv["rank"].as_i64().unwrap_or(0), name)
}

fn s_of(v: &Value) -> String { v.as_str().unwrap_or("").to_string() }

/// skill-ladder.md efficiency: pct % less time (at least 1 minute) on `kind`'s efficiency tag.
fn less(root: &Path, minutes: i64, kind: &str) -> i64 {
    let pct = crate::power::ladder::efficiency(root, d()["skills"][kind]["efficiency"].as_str().unwrap_or(""), "");
    (minutes * (100 - pct) / 100).max(1)
}

fn practice(hero: &str, skill: &str, minutes: i64) -> Value {
    json!([{"actor": hero, "skill": skill, "minutes": minutes, "kind": "use"}])
}

// ---------------------------------------------------------------- water, season, gear

/// sea / river / lake from a place kind, a name or the player's word; "" when none.
pub fn water_of(text: &str) -> String {
    strs(&d()["water_order"]).into_iter().find(|w| has(text, &strs(&d()["waters"][w]["words"]))).unwrap_or_default()
}

fn water_on(save: &Save, pid: &str) -> String {
    chain(save, pid).iter().map(|r| water_of(&format!("{} {}", r.kind, r.name))).find(|w| !w.is_empty()).unwrap_or_default()
}

/// The fishing water at a place (itself or the nearest place above it that has one), "" when none.
pub fn water_at(root: &Path, place: &str) -> String {
    let Some(save) = db(root) else { return String::new() };
    let pid = crate::world::world::find(&save, place);
    water_on(&save, &pid)
}

pub fn season(minute: i64, cal: &crate::core::clock::Cal) -> String {
    let day = minute.max(0).div_euclid(crate::core::clock::day_minutes(cal));
    if let Some(g) = cal.gregorian {
        let m = crate::core::clock::civil_from_days(crate::core::clock::days_from_civil(g[0], g[1], g[2]) + day).1;
        return d()["greg_seasons"][(m - 1) as usize].as_str().unwrap_or("").to_string();
    }
    let i = day.rem_euclid(cal.year_length) * 4 / cal.year_length;
    d()["seasons"][i as usize].as_str().unwrap_or("").to_string()
}

/// {rod, net, bait}: the first carried item name that is one ("" = none).
pub fn gear(names: &[String]) -> Value {
    let mut out = serde_json::Map::new();
    for k in strs(&d()["gear_order"]) {
        let words = strs(&d()["gear"][&k]);
        out.insert(k, json!(names.iter().find(|x| has(x, &words)).cloned().unwrap_or_default()));
    }
    Value::Object(out)
}

// ---------------------------------------------------------------- species (AI) + fishing

/// Store the AI's species for a place [{name, rarity, water?}], replacing that place's list (max max_species kept).
/// -> errors ([] = stored).
pub fn add_species(root: &Path, place: &str, species: &Value) -> Vec<String> {
    let Some(save) = db(root) else { return vec![s("err_no_world")] };
    let rs = rar();
    let (mut errs, mut rows): (Vec<String>, Vec<(String, String, String)>) = (vec![], vec![]);
    let pid = crate::world::world::find(&save, place.trim());
    if pid.is_empty() {
        errs.push(format!("species: unknown place '{place}'"));
    }
    for x in species.as_array().into_iter().flatten() {
        let name = if x.is_object() { str_of(&x["name"]).trim().replace('|', "/") } else { String::new() };
        if name.is_empty() {
            errs.push("species: no name".into());
            continue;
        }
        let r0 = str_of(&x["rarity"]).trim().to_lowercase();
        let r = if r0.is_empty() { rs[0].clone() } else { r0 };
        let raw = str_of(&x["water"]).trim().to_lowercase();
        let w = if raw.is_empty() { String::new() } else { water_of(&raw) };
        if !rs.contains(&r) {
            errs.push(format!("species {name}: rarity '{r}' must be one of {}", rs.join(", ")));
        } else if !raw.is_empty() && w.is_empty() {
            errs.push(format!("species {name}: {}", fill(&s("err_water"), &[("water", raw)])));
        } else if !rows.iter().any(|(x, ..)| x.to_lowercase() == name.to_lowercase()) {
            rows.push((name, r, w));
        }
    }
    if rows.is_empty() {
        errs.push("species: none given".into());
    }
    if !errs.is_empty() {
        return errs;
    }
    rows.truncate(n("max_species") as usize);
    let _ = save.tx(|c| {
        let e = |x: rusqlite::Error| x.to_string();
        c.execute("DELETE FROM cf_species WHERE place=?1", [&pid]).map_err(e)?;
        for (i, (nm, r, w)) in rows.iter().enumerate() {
            c.execute("INSERT INTO cf_species(place, ord, name, rarity, water) VALUES (?1,?2,?3,?4,?5)",
                params![pid, i as i64, nm, r, w]).map_err(e)?;
        }
        save_doc(c)
    });
    vec![]
}

/// (place id, [(name, rarity index)]) from the nearest place up the chain with species for this water.
fn species_on(save: &Save, ch: &[crate::world::world::Place], water: &str) -> (String, Vec<(String, i64)>) {
    let rs = rar();
    for r in ch {
        let rows: Vec<(String, String, String)> = save.con()
            .prepare("SELECT name, rarity, water FROM cf_species WHERE place=?1 ORDER BY ord")
            .and_then(|mut st| st.query_map([&r.id], |x| Ok((x.get(0)?, x.get(1)?, x.get(2)?)))?.collect())
            .unwrap_or_default();
        let pool: Vec<(String, i64)> = rows.into_iter().filter(|(_, _, w)| w.is_empty() || w == water)
            .map(|(nm, ra, _)| (nm, rs.iter().position(|x| *x == ra).unwrap_or(0) as i64)).collect();
        if !pool.is_empty() {
            return (r.id.clone(), pool);
        }
    }
    (String::new(), vec![])
}

/// One cast at the hero's place. -> {place, water, region, rank, mods, roll, rolls (pipeline outcomes for
/// diceledger), drawn, cursor (rng_cursor after), catch ({item, species, rarity, size, quality} or null), ops (Records:
/// the fish, the bait), practice, minutes (clock time to spend), note} or {error[, need_species, water]}.
pub fn fish(root: &Path, water: Option<&str>, seed: Option<u32>, cursor: Option<u32>, now: Option<i64>, gear_names: Option<&[String]>) -> Value {
    let now = now.unwrap_or_else(|| crate::core::clock::now(root));
    let Some(save) = db(root) else { return json!({"error": s("err_no_world")}) };
    let pid = hero_place(&save, root);
    if pid.is_empty() {
        return json!({"error": s("err_place")});
    }
    let pname = crate::world::world::place(&save, &pid).map(|p| p.name).unwrap_or_default();
    let water = water.filter(|w| !w.is_empty());
    let w = match water { Some(x) => water_of(x), None => water_on(&save, &pid) };
    if let Some(x) = water.filter(|_| w.is_empty()) {
        return json!({"error": fill(&s("err_water"), &[("water", x.to_string())])});
    }
    if w.is_empty() {
        return json!({"error": fill(&s("err_no_water"), &[("place", pname)])});
    }
    let (region, pool) = species_on(&save, &chain(&save, &pid), &w);
    if pool.is_empty() {
        return json!({"error": fill(&s("err_species"), &[("water", w.clone()), ("place", pname)]), "need_species": pid, "water": w});
    }
    let hero = crate::power::practice::hero_id(root);
    let (rank, pskill) = lvl(root, "fish");
    let mins = less(root, n("fish_minutes"), "fish");
    let bag: Vec<String> = match gear_names {
        Some(g) => g.to_vec(),
        None => crate::items::charsheet::parse(root).items.into_iter().map(|i| i.item).collect(),
    };
    let g = gear(&bag);
    let gs = |k: &str| g[k].as_str().unwrap_or("").to_string();
    let cal = crate::core::clock::calendar(root);
    let (part, sea, day) = (crate::core::clock::day_part(now, &cal), season(now, &cal), now.div_euclid(crate::core::clock::day_minutes(&cal)));
    let sp: Option<(i64, i64)> = save.con()
        .query_row("SELECT day, casts FROM cf_spot WHERE place=?1", [&pid], |r| Ok((r.get(0)?, r.get(1)?)))
        .optional().ok().flatten();
    let casts = match sp { Some((sd, c)) if sd == day => c, _ => 0 };
    let mut mods = vec![];
    md(&mut mods, "water", crate::power::skillfx::vali(root, &format!("cookfish.waters.{w}.mod"), d()["waters"][&w]["mod"].as_i64().unwrap_or(0), None), &[("water", w.clone())]);
    md(&mut mods, "time", crate::power::skillfx::vali(root, &format!("cookfish.time_mods.{part}"), d()["time_mods"][part].as_i64().unwrap_or(0), None), &[("part", part.to_string())]);
    md(&mut mods, "season", d()["season_mods"][&sea].as_i64().unwrap_or(0), &[("season", sea.clone())]);
    let tool = if !gs("net").is_empty() { "net" } else if !gs("rod").is_empty() { "rod" } else { "none" };
    md(&mut mods, "gear", crate::power::skillfx::vali(root, &format!("cookfish.gear_mods.{tool}"), d()["gear_mods"][tool].as_i64().unwrap_or(0), None), &[("gear", if tool == "none" { s("no_gear") } else { gs(tool) })]);
    let bait = gs("bait");
    if !bait.is_empty() {
        md(&mut mods, "bait", crate::power::skillfx::vali(root, "cookfish.gear_mods.bait", d()["gear_mods"]["bait"].as_i64().unwrap_or(0), None), &[("bait", bait.clone())]);
    }
    md(&mut mods, "depleted", -(casts / n("deplete_every")), &[("casts", casts.to_string())]);
    let (seed, cursor) = seed_cursor(root, seed, cursor);
    let roll = crate::core::pipeline::roll_checks(&json!({"checks": [check(&hero, "fish", "a catch", rank, sum(&mods), crate::power::skillfx::vali(root, "cookfish.fish_target", n("fish_target"), None))]}), seed, cursor)
        .into_iter().next().unwrap_or(Value::Null);
    let deg = roll["degree"].as_str().unwrap_or("").to_string();
    let mut rolls = vec![roll.clone()];
    let mut catch = Value::Null;
    let mut result = s("fish_none");
    if let Some(dr) = d()["degree_rarity"][&deg].as_i64() {
        let cr = crate::core::pipeline::roll_checks(&json!({"checks": [check("the catch", "what bites", "species and size", 0, 0, 0)]}),
            seed, cursor + crate::core::pipeline::drawn(&rolls)).into_iter().next().unwrap_or(Value::Null);
        let (a, b) = (cr["dice"][0].as_i64().unwrap_or(1), cr["dice"][1].as_i64().unwrap_or(1));
        rolls.push(cr);
        let top = dr + i64::from(deg == "exceptional success" && crate::power::ladder::allowed(root, &d()["skills"]["fish"]["access"]["legendary"], "")["ok"].as_bool().unwrap_or(false));
        let can: Vec<&(String, i64)> = pool.iter().filter(|x| x.1 <= top).collect();
        result = s("fish_away");
        if !can.is_empty() {
            let (name, r) = can[(((a - 1) * 6 + b - 1) as usize) % can.len()];
            let szs = sizes();
            let sz = ((d()["degree_size"][&deg].as_i64().unwrap_or(0) + i64::from(a + b >= n("size_bump_at"))) as usize).min(szs.len() - 1);
            let rr = rar()[*r as usize].clone();
            let item = fill(&s("item_fish"), &[("size", szs[sz].clone()), ("name", name.clone())]);
            result = fill(&s("fish_caught"), &[("item", item.clone()), ("rarity", rr.clone())]);
            catch = json!({"item": item, "species": name, "rarity": rr, "size": szs[sz], "quality": r + i64::from(sz >= 2)});
        }
    }
    let mut ops = vec![];
    if !catch.is_null() {
        ops.push(json!({"op": "item", "name": catch["item"], "qty": 1, "new": true, "kind": "food", "why": why("fish")}));
    }
    if !bait.is_empty() {
        ops.push(json!({"op": "item", "name": bait, "qty": -1, "why": why("bait")}));
    }
    let _ = save.tx(|c| {
        c.execute("INSERT OR REPLACE INTO cf_spot(place, day, casts) VALUES (?1,?2,?3)", params![pid, day, casts + 1]).map_err(|x| x.to_string())?;
        if !catch.is_null() {
            let label = format!("{} {}", catch["rarity"].as_str().unwrap_or(""), catch["size"].as_str().unwrap_or("").to_lowercase());
            put_food(c, catch["item"].as_str().unwrap_or(""), "fish", catch["quality"].as_i64().unwrap_or(0), &label)?;
            save_doc(c)?;
        }
        Ok(())
    });
    let drawn = crate::core::pipeline::drawn(&rolls);
    let note = fill(&s("fish_note"), &[("water", w.clone()), ("place", pname), ("rank", rank.to_string()), ("mods", mtext(&mods)),
        ("total", roll["total"].to_string()), ("target", roll["target"].to_string()), ("degree", deg), ("result", result)]);
    json!({"place": pid, "water": w, "region": region, "rank": rank, "mods": mods, "roll": roll, "rolls": rolls, "drawn": drawn,
        "cursor": cursor + drawn, "catch": catch, "ops": ops, "practice": practice(&hero, &pskill, mins),
        "minutes": mins, "note": note})
}

// ---------------------------------------------------------------- cooking

/// Cook the AI-named `recipe` from carried `ingredients` (repeat a name to use more); kitchen = housing::craft_bonus
/// at home (capped here). -> {recipe, ingredients [{name, qty}], rank, mods, roll, drawn, cursor, dish {item, quality,
/// hunger, buff [shift, minutes]}, ops (Records), practice, minutes, note} or {error}: nothing changed.
pub fn cook(root: &Path, recipe: &str, ingredients: &[String], seed: Option<u32>, cursor: Option<u32>, kitchen: i64) -> Value {
    let Some(save) = db(root) else { return json!({"error": s("err_no_world")}) };
    let recipe = recipe.split_whitespace().collect::<Vec<_>>().join(" ").replace('|', "/");
    if recipe.is_empty() {
        return json!({"error": s("err_recipe")});
    }
    if ingredients.is_empty() || ingredients.len() as i64 > n("max_ingredients") {
        return json!({"error": fill(&s("err_ingredients"), &[("max", n("max_ingredients").to_string())])});
    }
    let mut need: Vec<(String, i64, i64)> = vec![]; // (item, count, carried qty)
    for x in ingredients {
        let Some(it) = carried(root, x) else { return json!({"error": fill(&s("err_missing"), &[("item", x.clone())])}) };
        match need.iter().position(|e| e.0 == it.item) {
            Some(i) => { need[i].1 += 1; need[i].2 = it.qty; }
            None => need.push((it.item, 1, it.qty)),
        }
    }
    if let Some((nm, k, hv)) = need.iter().find(|(_, k, hv)| hv < k) {
        return json!({"error": fill(&s("err_short"), &[("have", hv.to_string()), ("item", nm.clone()), ("need", k.to_string())])});
    }
    let best = need.iter().map(|(nm, ..)| food(&save.con(), nm).map_or(0, |f| f.quality)).max().unwrap_or(0);
    let mut mods = vec![];
    md(&mut mods, "kitchen", kitchen.clamp(0, n("kitchen_cap")), &[]);
    md(&mut mods, "ingredients", best.min(n("ingredient_cap")), &[]);
    let hero = crate::power::practice::hero_id(root);
    let (rank, pskill) = lvl(root, "cook");
    let mins = less(root, n("cook_minutes"), "cook");
    let (seed, cursor) = seed_cursor(root, seed, cursor);
    let roll = crate::core::pipeline::roll_checks(&json!({"checks": [check(&hero, &format!("cook {recipe}"), "the dish", rank, sum(&mods), n("cook_target"))]}), seed, cursor)
        .into_iter().next().unwrap_or(Value::Null);
    let margin = roll["margin"].as_i64().unwrap_or(0);
    let q = d()["dish_margins"].as_array().unwrap().iter().enumerate().filter(|(_, x)| margin >= x[0].as_i64().unwrap_or(0)).map(|(i, _)| i).max().unwrap_or(0);
    let qs = qual();
    let item = fill(&s("item_dish"), &[("name", recipe.clone()), ("quality", qs[q].clone())]);
    let mut ops: Vec<Value> = need.iter().map(|(nm, k, _)| json!({"op": "item", "name": nm, "qty": -k, "why": why("ingredient")})).collect();
    ops.push(json!({"op": "item", "name": item, "qty": 1, "new": true, "kind": "food", "why": why("cook")}));
    let _ = save.tx(|c| {
        put_food(c, &item, "dish", q as i64, &qs[q])?;
        save_doc(c)
    });
    let drawn = crate::core::pipeline::drawn(std::slice::from_ref(&roll));
    let used: Vec<String> = need.iter().map(|(nm, k, _)| if *k > 1 { format!("{k} x {nm}") } else { nm.clone() }).collect();
    let note = fill(&s("cook_note"), &[("recipe", recipe.clone()), ("ingredients", used.join(", ")), ("rank", rank.to_string()),
        ("mods", mtext(&mods)), ("total", roll["total"].to_string()), ("target", roll["target"].to_string()),
        ("degree", roll["degree"].as_str().unwrap_or("").to_string()), ("quality", qs[q].clone()), ("item", item.clone())]);
    json!({"recipe": recipe, "ingredients": need.iter().map(|(nm, k, _)| json!({"name": nm, "qty": k})).collect::<Vec<_>>(),
        "rank": rank, "mods": mods, "roll": roll, "drawn": drawn, "cursor": cursor + drawn,
        "dish": {"item": item, "quality": qs[q], "hunger": d()["dish_hunger"][q], "buff": d()["dish_buff"][q]},
        "ops": ops, "practice": practice(&hero, &pskill, mins), "minutes": mins, "note": note})
}

// ---------------------------------------------------------------- eating a dish + the well-fed buff

/// {name, kind (fish / dish), quality, label} when code made this item, else None.
pub fn food_row(root: &Path, name: &str) -> Option<Value> {
    let save = db(root)?;
    let f = food(&save.con(), name)?;
    Some(json!({"name": f.name, "kind": f.kind, "quality": f.quality, "label": f.label}))
}

fn buff_row(save: &Save) -> Option<(i64, i64)> {
    save.con().query_row("SELECT shift, until FROM cf_buff WHERE key='hero'", [], |r| Ok((r.get(0)?, r.get(1)?))).optional().ok().flatten()
}

/// The active 'well fed' check bonus (0 = none); add it to the hero's situational like needs' penalty.
pub fn well_fed(root: &Path, now: Option<i64>) -> i64 {
    let Some(save) = db(root) else { return 0 };
    let now = now.unwrap_or_else(|| crate::core::clock::now(root));
    buff_row(&save).filter(|b| b.1 > now).map_or(0, |b| b.0)
}

/// Eat a carried cooked dish. -> {item, quality, h0, hunger, buff ({shift, until} or null), ops (Records: the dish,
/// hunger), note} or {error[, not_dish]}: a non-dish goes to needs::eat.
pub fn eat_dish(root: &Path, name: &str, now: Option<i64>) -> Value {
    let now = now.unwrap_or_else(|| crate::core::clock::now(root));
    let Some(save) = db(root) else { return json!({"error": s("err_no_world")}) };
    let Some(it) = carried(root, name) else { return json!({"error": fill(&s("err_missing"), &[("item", name.to_string())])}) };
    let row = food(&save.con(), &it.item);
    let Some(row) = row.filter(|f| f.kind == "dish") else {
        return json!({"error": fill(&s("err_not_dish"), &[("item", it.item)]), "not_dish": true});
    };
    let q = row.quality as usize;
    let h0 = crate::world::needs::values(root).hunger;
    let h1 = (h0 - d()["dish_hunger"][q].as_i64().unwrap_or(0)).max(0);
    let mut ops = vec![json!({"op": "item", "name": it.item, "qty": -1, "why": why("eat")})];
    if h1 < h0 {
        ops.push(json!({"op": "stat", "key": "hunger", "delta": h1 - h0, "why": why("eat")}));
    }
    let (shift, mins) = (d()["dish_buff"][q][0].as_i64().unwrap_or(0), d()["dish_buff"][q][1].as_i64().unwrap_or(0));
    let (mut buff, mut btext) = (Value::Null, String::new());
    if shift != 0 {
        let live = buff_row(&save).filter(|b| b.1 > now);
        let (bs, bu) = ((live.map_or(0, |b| b.0)).max(shift).min(n("buff_cap")), live.map_or(0, |b| b.1).max(now + mins));
        let _ = save.tx(|c| {
            c.execute("INSERT OR REPLACE INTO cf_buff(key, shift, until) VALUES ('hero',?1,?2)", params![bs, bu]).map_err(|x| x.to_string())?;
            save_doc(c)
        });
        buff = json!({"shift": bs, "until": bu});
        btext = fill(&s("eat_buff"), &[("n", bs.to_string()), ("until", crate::core::clock::render(bu, &crate::core::clock::calendar(root)))]);
    }
    let note = fill(&s("eat_note"), &[("item", it.item.clone()), ("h0", h0.to_string()), ("h1", h1.to_string()), ("buff", btext)]);
    json!({"item": it.item, "quality": qual()[q], "h0": h0, "hunger": h1, "buff": buff, "ops": ops, "note": note})
}

// ---------------------------------------------------------------- contests

/// The hero enters a carried dish against AI-named rivals [{id?, name, rank}]; prize {coins?, item?, kind?} is the AI's
/// offer (coins clamped). -> {dish, standings [{who, name, score}], place, won, rolls, drawn, cursor, prize {coins, item},
/// ops (Records), practice, minutes, note} or {error}.
pub fn contest(root: &Path, dish: &str, rivals: &Value, prize: &Value, seed: Option<u32>, cursor: Option<u32>) -> Value {
    let Some(save) = db(root) else { return json!({"error": s("err_no_world")}) };
    let Some(it) = carried(root, dish) else { return json!({"error": fill(&s("err_missing"), &[("item", dish.to_string())])}) };
    let given: Vec<&Value> = rivals.as_array().into_iter().flatten().collect();
    let rv: Vec<&Value> = given.iter().copied().filter(|r| r.is_object() && !str_of(&r["name"]).trim().is_empty()).collect();
    if rv.is_empty() || rv.len() as i64 > n("max_rivals") || rv.len() != given.len() {
        return json!({"error": fill(&s("err_rivals"), &[("max", n("max_rivals").to_string())])});
    }
    let q = food(&save.con(), &it.item).map_or(n("plain_quality"), |f| f.quality);
    let hero = crate::power::practice::hero_id(root);
    let ok = crate::power::ladder::allowed(root, &d()["skills"]["cook"]["access"]["contest"], "");
    if ok["ok"] != true {
        return json!({"error": ok["reason"]});
    }
    let (rank, pskill) = lvl(root, "cook");
    let (mut who, mut names, mut caps) = (vec![hero.clone()], vec![hero.clone()], vec![rank + q]);
    for r in &rv {
        let rr = r["rank"].as_i64().unwrap_or(n("default_rank")).clamp(0, n("max_rank"));
        who.push(str_of(&r["id"]).trim().to_string());
        names.push(str_of(&r["name"]).trim().to_string());
        caps.push(rr + d()["rival_quality"][rr as usize].as_i64().unwrap_or(0));
    }
    let (seed, cursor) = seed_cursor(root, seed, cursor);
    let checks: Vec<Value> = who.iter().zip(&names).zip(&caps)
        .map(|((w, nm), c)| check(if w.is_empty() { nm } else { w }, "a cooking contest", "the judges' verdict", *c, 0, 0)).collect();
    let rolls = crate::core::pipeline::roll_checks(&json!({"checks": checks}), seed, cursor);
    let total = |i: usize| rolls[i]["total"].as_i64().unwrap_or(0);
    let mut order: Vec<usize> = (0..who.len()).collect();
    order.sort_by_key(|&i| (-total(i), i));
    let place = order.iter().position(|&i| i == 0).unwrap_or(0) + 1;
    let won = place == 1;
    let cap = unit(&save) * n("prize_cap_units");
    let coins_won = prize["coins"].as_i64().unwrap_or(0).min(cap).max(0);
    let pitem = str_of(&prize["item"]).trim().replace('|', "/");
    let mut ops = vec![json!({"op": "item", "name": it.item, "qty": -1, "why": why("contest")})];
    let key = coins(&crate::world::needs::st(root)).0;
    if won && coins_won != 0 && !key.is_empty() {
        ops.push(json!({"op": "stat", "key": key, "delta": coins_won, "why": why("prize")}));
    }
    if won && !pitem.is_empty() {
        let k = str_of(&prize["kind"]).trim().to_lowercase();
        ops.push(json!({"op": "item", "name": pitem, "qty": 1, "new": true, "kind": if k.is_empty() { s("prize_kind") } else { k }, "why": why("prize")}));
    }
    let ptext = [if coins_won != 0 { format!("{coins_won} {}", if key.is_empty() { "coins" } else { key.as_str() }) } else { String::new() }, pitem.clone()]
        .into_iter().filter(|x| !x.is_empty()).collect::<Vec<_>>().join(" and ");
    let standings: Vec<Value> = order.iter().map(|&i| json!({"who": who[i], "name": names[i], "score": total(i)})).collect();
    let ranking: Vec<String> = order.iter().map(|&i| fill(&s("contest_entry"), &[("name", names[i].clone()), ("score", total(i).to_string())])).collect();
    let ptail = if !won { s("contest_lost") } else if ptext.is_empty() { String::new() } else { fill(&s("contest_prize"), &[("prize", ptext)]) };
    let note = fill(&s("contest_note"), &[("ranking", ranking.join(", ")), ("place", place.to_string()), ("n", who.len().to_string()), ("prize", ptail)]);
    let drawn = crate::core::pipeline::drawn(&rolls);
    json!({"dish": it.item, "standings": standings, "place": place, "won": won, "rolls": rolls, "drawn": drawn,
        "cursor": cursor + drawn, "prize": {"coins": coins_won, "item": pitem}, "ops": ops,
        "practice": practice(&hero, &pskill, n("contest_minutes")), "minutes": n("contest_minutes"), "note": note})
}

// ---------------------------------------------------------------- bag labels + CODE FACTS

/// loot::bag's 'what it does' labels for a code-made fish / dish ([] for anything else).
pub fn does_labels(root: &Path, name: &str) -> Vec<String> {
    let Some(row) = food_row(root, name) else { return vec![] };
    let label = row["label"].as_str().unwrap_or("").to_string();
    if row["kind"] == "fish" {
        return vec![fill(d()["does"]["fish"].as_str().unwrap_or(""), &[("label", label)])];
    }
    let q = row["quality"].as_i64().unwrap_or(0) as usize;
    let (shift, mins) = (d()["dish_buff"][q][0].as_i64().unwrap_or(0), d()["dish_buff"][q][1].as_i64().unwrap_or(0));
    let buff = if shift != 0 {
        fill(d()["does"]["buff"].as_str().unwrap_or(""), &[("n", shift.to_string()), ("span", crate::core::clock::span_text(mins, &crate::core::clock::calendar(root)))])
    } else { String::new() };
    vec![fill(d()["does"]["dish"].as_str().unwrap_or(""), &[("quality", label), ("n", d()["dish_hunger"][q].to_string()), ("buff", buff)])]
}

/// skillfx.md must-fix 5: a skill use's dish op {name, delta} (delta clamped by the skill's envelope): the quality of a
/// code-made fish / dish the hero carries moves by delta (within its scale). -> {ops, note} / {story} / {error}.
pub fn apply_system(root: &Path, op: &Value) -> Value {
    let dl = crate::power::skillfx::sys_n(op, &["delta", "amount", "quality"], 0);
    let save = db(root);
    let pick = |k: &str| Some(crate::core::records::J::from(&op[k])).filter(|j| j.truthy()).map(|j| crate::core::records::py_str(&j));
    let nm = pick("name").or_else(|| pick("item")).unwrap_or_default();
    let f = save.as_ref().and_then(|sv| food(&sv.con(), &nm));
    let (Some(save), Some(f), true) = (save, f, dl != 0) else {
        return if dl == 0 { json!({"story": true}) } else {
            let raw = if op["name"].is_null() { String::new() } else { crate::core::records::py_str(&crate::core::records::J::from(&op["name"])) };
            json!({"error": crate::power::skillfx::sys_text("sys_no_food", &[("name", &raw)])})
        };
    };
    let top = if f.kind == "dish" { qual().len() as i64 - 1 } else { rar().len() as i64 };
    let q = (f.quality + dl).clamp(0, top.max(0));
    let _ = save.tx(|c| {
        put_food(c, &f.name, &f.kind, q, &f.label)?;
        save_doc(c)
    });
    json!({"ops": [], "note": crate::power::skillfx::sys_text("sys_quality", &[("name", &f.name), ("old", &f.quality.to_string()), ("new", &q.to_string())])})
}

/// The well-fed buff + the fishing water and known species at the hero's place.
pub fn facts_lines(root: &Path, now: Option<i64>) -> String {
    let Some(save) = db(root) else { return String::new() };
    let now = now.unwrap_or_else(|| crate::core::clock::now(root));
    let mut lines = vec![];
    if let Some((sh, until)) = buff_row(&save).filter(|b| b.1 > now) {
        lines.push(fill(&s("facts_fed"), &[("n", sh.to_string()), ("until", crate::core::clock::render(until, &crate::core::clock::calendar(root)))]));
    }
    let pid = hero_place(&save, root);
    let w = if pid.is_empty() { String::new() } else { water_on(&save, &pid) };
    if !w.is_empty() {
        let pool = species_on(&save, &chain(&save, &pid), &w).1;
        let rs = rar();
        let list: Vec<String> = pool.iter().map(|(nm, r)| format!("{nm} ({})", rs[*r as usize])).collect();
        let pname = crate::world::world::place(&save, &pid).map(|p| p.name).unwrap_or_default();
        lines.push(fill(&s("facts_fish"), &[("water", w), ("place", pname),
            ("species", if list.is_empty() { s("facts_no_species") } else { list.join(", ") })]));
    }
    lines.join("\n")
}

// ---------------------------------------------------------------- tests (parity with cookfish.py)

#[cfg(test)]
mod tests {
    use super::*;
    const V: &str = include_str!("../../../python/rpgtui/data/cookfish_vectors.json");

    fn sv(v: &Value) -> Vec<String> { v.as_array().unwrap().iter().map(|x| x.as_str().unwrap().to_string()).collect() }
    fn st(x: &[&str]) -> Vec<String> { x.iter().map(|y| y.to_string()).collect() }

    #[test]
    fn cookfish_vectors() {
        let v: Value = serde_json::from_str(V).unwrap();
        for c in v["water_of"].as_array().unwrap() {
            assert_eq!(water_of(c[0].as_str().unwrap()), c[1].as_str().unwrap(), "{c}");
        }
        for c in v["gear"].as_array().unwrap() {
            assert_eq!(gear(&sv(&c[0])), c[1], "{c}");
        }
    }

    /// Scenario helper: add rows to CHARACTER.md's equipment table (what Records would do with the item ops).
    fn carry(dir: &Path, names: &[String]) {
        let p = dir.join("CHARACTER.md");
        let mut t = crate::core::store::read_to_string(&p).unwrap();
        for nm in names {
            t += &format!("| {nm} | 1 | food | pack |  |\n");
        }
        crate::core::store::write(&p, t).unwrap();
    }

    #[test]
    fn cookfish_scenario() {
        let v: Value = serde_json::from_str(V).unwrap();
        let (sc, w) = (&v["scenario"], &v["want"]);
        let t = sc["now"].as_i64().unwrap();
        let seed = sc["seed"].as_u64().map(|x| x as u32);
        let dir = std::env::temp_dir().join(format!("lb_cookfish_{}", std::process::id())).join("vale");
        let _ = std::fs::remove_dir_all(&dir);
        let save = crate::core::store::Save::open(&dir).unwrap();
        assert!(crate::world::world::store_world(&save, &v["world"], None).unwrap().is_empty());
        for (name, text) in sc["files"].as_object().unwrap() {
            crate::core::store::write(&dir.join(name), text.as_str().unwrap()).unwrap();
        }
        let chk = |k: &str, got: Value| assert_eq!(got, w[k], "{k}");
        chk("water", json!(sv(&sc["water_places"]).iter().map(|p| water_at(&dir, p)).collect::<Vec<_>>()));
        chk("fish_bad_water", fish(&dir, Some("lava"), seed, Some(0), Some(t), None));
        chk("fish_no_species", fish(&dir, None, seed, Some(0), Some(t), None));
        chk("add_bad", json!(add_species(&dir, "Nowhere", &json!([{"name": "Eel", "rarity": "mythic"}, {"rarity": "rare"}]))));
        chk("add", json!(sc["species"].as_array().unwrap().iter().map(|x| add_species(&dir, x[0].as_str().unwrap(), &x[1])).collect::<Vec<_>>()));
        let fished: Vec<Value> = sc["casts"].as_array().unwrap().iter().map(|c| {
            let g = c[3].as_array().map(|_| sv(&c[3]));
            fish(&dir, c[0].as_str(), seed, Some(c[1].as_u64().unwrap() as u32), Some(t + c[2].as_i64().unwrap()), g.as_deref())
        }).collect();
        chk("fish", json!(fished));
        let caught: Vec<String> = fished.iter().filter(|f| !f["catch"].is_null()).map(|f| f["catch"]["item"].as_str().unwrap().to_string()).collect();
        let last: Vec<String> = caught.last().cloned().into_iter().collect();
        carry(&dir, &last);
        let mut ings = sv(&sc["ingredients"]);
        ings.extend(last.clone());
        chk("cook_bad", json!([cook(&dir, "Stew", &st(&["Nothing"]), seed, Some(0), 0), cook(&dir, "", &st(&["Onion"]), seed, Some(0), 0),
            cook(&dir, "Stew", &st(&["Onion", "Onion", "Onion"]), seed, Some(0), 0)]));
        let cooked: Vec<Value> = sc["cooks"].as_array().unwrap().iter()
            .map(|c| cook(&dir, c[0].as_str().unwrap(), &ings, seed, Some(c[1].as_u64().unwrap() as u32), c[2].as_i64().unwrap())).collect();
        chk("cook", json!(cooked));
        let dishes: Vec<String> = cooked.iter().map(|c| c["dish"]["item"].as_str().unwrap().to_string()).collect();
        carry(&dir, &dishes);
        chk("eat_not_dish", eat_dish(&dir, "Trail Rations", Some(t)));
        chk("eat", json!(dishes.iter().enumerate().map(|(i, dn)| eat_dish(&dir, dn, Some(t + 10 * i as i64))).collect::<Vec<_>>()));
        chk("well_fed", json!(sc["fed_at"].as_array().unwrap().iter().map(|m| well_fed(&dir, Some(t + m.as_i64().unwrap()))).collect::<Vec<_>>()));
        let mut labelled = last.clone();
        labelled.extend(dishes.clone());
        labelled.push("Rope".into());
        let does: Vec<Vec<String>> = labelled.iter().map(|x| does_labels(&dir, x)).collect();
        chk("does", json!(does));
        chk("contest_bad", contest(&dir, &dishes[0], &json!([{"rank": 3}]), &Value::Null, seed, Some(0)));
        chk("contest", json!(sc["contests"].as_array().unwrap().iter().map(|c| contest(&dir, &dishes[c[0].as_u64().unwrap() as usize],
            &sc["rivals"][c[2].as_u64().unwrap() as usize], &sc["prize"], seed, Some(c[1].as_u64().unwrap() as u32))).collect::<Vec<_>>()));
        chk("season", json!(sc["seasons"].as_array().unwrap().iter()
            .map(|x| season(x[0].as_i64().unwrap(), &crate::core::clock::parse_calendar(x[1].as_str().unwrap(), x[2].as_str().unwrap()))).collect::<Vec<_>>()));
        chk("facts", json!(facts_lines(&dir, Some(t))));
        // COOKFISH.md round trip: the tables rebuilt from the .md copy (an import) give the same answers
        save.tx(|c| {
            save_doc(c)?;
            c.execute_batch("DROP TABLE cf_species; DROP TABLE cf_food; DROP TABLE cf_buff; DROP TABLE cf_spot;").map_err(|x| x.to_string())
        }).unwrap();
        assert_eq!(json!(facts_lines(&dir, Some(t))), w["facts"]);
        assert_eq!(json!(labelled.iter().map(|x| does_labels(&dir, x)).collect::<Vec<_>>()), w["does"]);
        save.close();
        drop(save);
        crate::core::store::rm_tree(dir.parent().unwrap());
    }
}
