//! Loot + classes + titles + gear in the bag (docs/features/loot-classes-titles.md, Phase 3 wave 1). The AI invents
//! (names, lore, rarity, proposed stats, archetype, titles); code clamps by rarity tier and stores through Records
//! row ops on LOOT.md / CLASS.md / TITLES.md. Class rank is read from the practice ledger, never stored. Every
//! function RETURNS ops; the caller commits them with the turn. `bag` is the pure "gear in the bag" data.
//! Tuning + text: python/rpgtui/data/loot.json. Twin: python rpgtui/items/loot.py (vectors data/loot_vectors.json).
//! Results python returns as dicts are JSON values here, so the vectors compare one to one.
use crate::core::records::{self, J};
use crate::{items::charsheet, world::needs, power::practice};
use serde_json::{json, Value};
use std::collections::{BTreeMap, HashMap};
use std::path::Path;
use std::sync::OnceLock;

/// The bag's group keys in display order (loot.json groups; the inventory sorts the pack by it).
pub fn groups() -> Vec<&'static str> {
    d()["groups"].as_array().into_iter().flatten().filter_map(|x| x[0].as_str()).collect()
}

pub(crate) fn d() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/loot.json")).expect("loot.json"))
}
fn nd() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/needs.json")).expect("needs.json"))
}
fn gear() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| {
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/situation.json")).expect("situation.json");
        v["skills"]["gear"].clone()   // by ladder tag (skill-ladder.md)
    })
}

const KINDS: [&str; 9] = ["weapon", "armor", "outfit", "shield", "tool", "consumable", "trinket", "key", "misc"];

fn file(k: &str) -> &'static str { d()["files"][k].as_str().unwrap_or("") }
fn n(v: &Value) -> i64 { v.as_i64().unwrap_or(0) }
fn s(v: &Value) -> String { v.as_str().unwrap_or("").to_string() }
fn strs(v: &Value) -> Vec<String> { v.as_array().into_iter().flatten().filter_map(|x| x.as_str().map(String::from)).collect() }
pub(crate) fn rar() -> Vec<String> { strs(&d()["rarities"]) }
fn tier(r: &str) -> &'static Value { &d()["tiers"][r] }

// ---------------------------------------------------------------- small helpers

fn read(root: &Path, rel: &str) -> String {
    let p = root.join(rel);
    if !crate::core::store::is_file(&p) {
        return String::new();
    }
    crate::core::store::read_to_string(&p).unwrap_or_default().replace("\r\n", "\n")
}

/// python str(v) for a JSON value (None -> "").
fn jstr(v: &Value) -> String {
    match v {
        Value::Null => String::new(),
        Value::String(x) => x.clone(),
        Value::Bool(b) => if *b { "True".into() } else { "False".into() },
        Value::Number(x) => x.to_string(),
        other => other.to_string(),
    }
}

/// First `-?\d+` in the text (python `_int`).
fn int_of(t: &str) -> Option<i64> {
    let b = t.as_bytes();
    let i = b.iter().position(|c| c.is_ascii_digit())?;
    let j = b[i..].iter().position(|c| !c.is_ascii_digit()).map_or(b.len(), |k| i + k);
    let v: i64 = t[i..j].parse().ok()?;
    Some(if i > 0 && b[i - 1] == b'-' { -v } else { v })
}

fn fill(t: &str, v: &[(&str, String)]) -> String {
    v.iter().fold(t.to_string(), |acc, (k, x)| acc.replace(&format!("{{{k}}}"), x))
}

fn cut(v: &Value, max: i64) -> String {
    records::clean(&jstr(v)).chars().take(max as usize).collect()
}

fn sid(name: &str) -> String { practice::normalize_skill(name, &[]).0 }

/// Any word / phrase of `words` in text, on whole lowercase ASCII-alnum tokens (needs.py `_has`).
fn has(text: &str, words: &[String]) -> bool {
    let low = text.to_lowercase();
    let toks: Vec<&str> = low.split(|c: char| !c.is_ascii_alphanumeric()).filter(|t| !t.is_empty()).collect();
    let t = format!(" {} ", toks.join(" "));
    words.iter().any(|w| t.contains(&format!(" {w} ")))
}

type Row = BTreeMap<String, String>;

/// Rows of every table that has column `need`, as {column: cell}.
fn rows(text: &str, need: &str) -> Vec<Row> { rows_with(text, need, None) }

/// Rows of every table that has column `need` (and `col`), as {column: cell}.
fn rows_with(text: &str, need: &str, col: Option<&str>) -> Vec<Row> {
    let lines: Vec<&str> = text.split('\n').collect();
    let mut out = Vec::new();
    for t in records::tables(text) {
        if t.col(need).is_none() || col.is_some_and(|c| t.col(c).is_none()) {
            continue;
        }
        for &i in &t.rows {
            let r: Row = t.head.iter().cloned().zip(records::cells(lines[i])).collect();
            if r.get(need).is_some_and(|x| !x.is_empty()) {
                out.push(r);
            }
        }
    }
    out
}

fn g<'a>(r: &'a Row, k: &str) -> &'a str { r.get(k).map(String::as_str).unwrap_or("") }

fn row_op(kind: &str, values: Value, mtch: Option<Value>) -> Value {
    let mut op = json!({"op": "row", "file": file(kind), "values": values});
    if let Some(m) = mtch {
        op["match"] = m;
    }
    op
}

pub fn hero(root: &Path) -> String { practice::hero_id(root) }

// ---------------------------------------------------------------- loot rows

#[derive(Clone, Debug, Default)]
pub struct Loot {
    pub item: String, pub rarity: String, pub stats: Vec<(String, i64)>, pub durability: Option<(i64, i64)>,
    pub upgrade: i64, pub set: String, pub identified: bool, pub lore: String,
    // double-edged-items.md (the ## Double-edged row): signed mods, texts, curse (how to break it; "" = none)
    pub drawback: Vec<(String, i64)>, pub drawback_text: String, pub curse: String,
    pub effect: Vec<(String, i64)>, pub effect_text: String, pub side_effect: Vec<(String, i64)>, pub side_text: String,
    pub addictive: String, pub lasts: i64,
}

impl Loot {
    pub fn to_value(&self) -> Value {
        json!({"item": self.item, "rarity": self.rarity, "stats": stats_value(&self.stats),
               "durability": self.durability.map(|(a, b)| json!([a, b])), "upgrade": self.upgrade, "set": self.set,
               "identified": self.identified, "lore": self.lore,
               "drawback": stats_value(&self.drawback), "drawback_text": self.drawback_text, "curse": self.curse,
               "effect": stats_value(&self.effect), "effect_text": self.effect_text,
               "side_effect": stats_value(&self.side_effect), "side_text": self.side_text, "addictive": self.addictive,
               "lasts": self.lasts})
    }
    fn has_effect(&self) -> bool { !self.effect.is_empty() || !self.effect_text.is_empty() || self.lasts > 0 }
    fn has_side(&self) -> bool { !self.side_effect.is_empty() || !self.side_text.is_empty() || !self.addictive.is_empty() }
    fn broken(&self) -> bool { self.durability.is_some_and(|(c, _)| c <= 0) }
}

fn stats_value(st: &[(String, i64)]) -> Value { Value::Array(st.iter().map(|(k, v)| json!([k, v])).collect()) }

pub fn stats_cell(st: &[(String, i64)]) -> String {
    st.iter().map(|(k, v)| format!("{k}+{v}")).collect::<Vec<_>>().join(", ")
}

pub fn parse_stats(cell: &str) -> Vec<(String, i64)> {
    cell.split(',').filter_map(|p| {
        let (k, v) = p.rsplit_once('+')?;
        let (k, v) = (k.trim(), v.trim());
        (!k.is_empty() && !v.is_empty() && v.bytes().all(|c| c.is_ascii_digit())).then(|| (k.to_string(), v.parse().unwrap_or(0)))
    }).collect()
}

/// A double-edged cell 'might+2, fatigue-20, addictive:med; text' -> ([(name, signed n)], addictive tier, text).
pub fn parse_mods(cell: &str) -> (Vec<(String, i64)>, String, String) {
    let (head, text) = cell.split_once(';').unwrap_or((cell, ""));
    let (mut mods, mut tier) = (Vec::new(), String::new());
    for part in head.split(',') {
        let p = part.trim();
        if let Some(r) = p.strip_prefix("addictive").map(str::trim_start).and_then(|r| r.strip_prefix(':')) {
            let w = r.trim();
            if !w.is_empty() && w.chars().all(|c| c.is_alphanumeric() || c == '_') {
                tier = w.to_lowercase();
                continue;
            }
        }
        if let Some((k, plus, v)) = signed_tok(p, |_| true) {
            if v != 0 {
                mods.push((k, if plus { v } else { -v }));
            }
        }
    }
    (mods, tier, text.trim().to_string())
}

/// 'name+N' / 'name-N' (the last sign before trailing digits; spaces around allowed) -> (name, plus?, N).
fn signed_tok(p: &str, name_ok: impl Fn(&str) -> bool) -> Option<(String, bool, i64)> {
    let i = p.rfind(['+', '-'])?;
    let (k, v) = (p[..i].trim(), p[i + 1..].trim());
    (!k.is_empty() && !v.is_empty() && v.bytes().all(|c| c.is_ascii_digit()) && name_ok(k))
        .then(|| (k.to_string(), p.as_bytes()[i] == b'+', v.parse().unwrap_or(0)))
}

fn mod_str(k: &str, v: i64) -> String { format!("{k}{}{}", if v > 0 { "+" } else { "-" }, v.abs()) }

pub fn mods_cell(mods: &[(String, i64)], tier: &str, text: &str, lasts: i64) -> String {
    let mut parts: Vec<String> = mods.iter().map(|(k, v)| mod_str(k, *v)).collect();
    if !tier.is_empty() {
        parts.push(format!("addictive:{tier}"));
    }
    if lasts > 0 {
        parts.push(format!("lasts:{}", unit(lasts)));
    }
    parts.join(", ") + &if text.is_empty() { String::new() } else { format!("; {text}") }
}

/// Bag / facts wording of a mods cell: 'might+2, fatigue-20, addictive (med): text'.
fn mods_text(mods: &[(String, i64)], tier: &str, text: &str, lasts: i64) -> String {
    let mut parts: Vec<String> = mods.iter().map(|(k, v)| mod_str(k, *v)).collect();
    if !tier.is_empty() {
        parts.push(format!("addictive ({tier})"));
    }
    if lasts > 0 {
        parts.push(format!("lasts {}", span(lasts)));
    }
    let t = parts.join(", ");
    let sep = if !t.is_empty() && !text.is_empty() { ": " } else { "" };
    format!("{t}{sep}{text}")
}

fn e() -> &'static Value { &d()["edge"] }

/// A consumable's duration '30m' / '2h' / '1d' / '90' / '2 hours' -> game minutes (0 = none or unreadable). Twin: minutes_of.
pub fn minutes_of(v: &str) -> i64 {
    let t = v.trim().to_lowercase();
    let k = t.bytes().take_while(u8::is_ascii_digit).count();
    let (num, u) = (&t[..k], t[k..].trim());
    if num.is_empty() || !u.bytes().all(|c| c.is_ascii_lowercase()) {
        return 0;
    }
    e()["units"].get(u).and_then(Value::as_i64).map_or(0, |m| num.parse::<i64>().unwrap_or(0) * m)
}

/// Minutes as one compact unit for the cell: 1d / 2h / 30m.
fn unit(m: i64) -> String {
    if m % 1440 == 0 { format!("{}d", m / 1440) } else if m % 60 == 0 { format!("{}h", m / 60) } else { format!("{m}m") }
}

/// Minutes in words for the bag / CODE FACTS: '1d 2h 5m' (0 -> '0m'). ponytail: a 1440-minute day.
pub fn span(m: i64) -> String {
    let p: Vec<String> = [(m / 1440, "d"), (m % 1440 / 60, "h"), (m % 60, "m")].iter().filter(|x| x.0 != 0)
        .map(|(n, u)| format!("{n}{u}")).collect();
    if p.is_empty() { "0m".into() } else { p.join(" ") }
}

/// The `lasts:2h` token of an effect cell -> minutes (0 = the boost ends at the next clock move).
fn lasts_of(cell: &str) -> i64 {
    for part in cell.split(';').next().unwrap_or("").split(',') {
        if let Some(r) = part.trim().strip_prefix("lasts").map(str::trim_start).and_then(|r| r.strip_prefix(':')) {
            if !r.trim().is_empty() {
                return minutes_of(r.trim());
            }
        }
    }
    0
}


fn loot_row_e(c: &Row, ed: Option<&Row>) -> Loot {
    let ge = |k: &str| ed.map_or("", |r| g(r, k));
    let (drawback, _, drawback_text) = parse_mods(ge("drawback"));
    let (effect, _, effect_text) = parse_mods(ge("effect"));
    let (side_effect, addictive, side_text) = parse_mods(ge("side_effect"));
    let curse = ge("curse").trim().to_string();
    Loot { drawback, drawback_text, curse: if curse == "-" { String::new() } else { curse }, effect, effect_text,
           side_effect, side_text, addictive, lasts: lasts_of(ge("effect")), ..loot_row_main(c) }
}

fn loot_row_main(c: &Row) -> Loot {
    let dur = g(c, "durability").split_once('/').and_then(|(a, b)| {
        let (a, b) = (a.trim(), b.trim());
        let ok = |x: &str| !x.is_empty() && x.bytes().all(|c| c.is_ascii_digit());
        (ok(a) && ok(b)).then(|| (a.parse().unwrap_or(0), b.parse().unwrap_or(0)))
    });
    let r = g(c, "rarity").trim().to_lowercase();
    let rs = rar();
    Loot {
        item: g(c, "item").to_string(), rarity: if rs.contains(&r) { r } else { rs[0].clone() },
        stats: parse_stats(g(c, "stats")), durability: dur, upgrade: int_of(g(c, "upgrade")).unwrap_or(0),
        set: g(c, "set").to_string(),
        identified: c.get("identified").map_or("yes", |x| x.as_str()).trim().to_lowercase() != "no",
        lore: g(c, "lore").to_string(), ..Default::default()
    }
}

/// {item name lowercase: loot row} from LOOT.md (the last row wins), its ## Double-edged row merged in.
pub fn loot_rows(root: &Path) -> HashMap<String, Loot> {
    let text = read(root, file("loot"));
    let edge: HashMap<String, Row> =
        rows_with(&text, "item", Some("side_effect")).into_iter().map(|r| (g(&r, "item").to_lowercase(), r)).collect();
    rows(&text, "rarity").iter().map(|r| {
        let k = g(r, "item").to_lowercase();
        let l = loot_row_e(r, edge.get(&k));
        (k, l)
    }).collect()
}

/// AI-proposed {stat: n} -> ([(stat id, n)] sorted by -n then name, clamped to the tier), changed?
pub fn clamp_stats(stats: &Value, rarity: &str) -> (Vec<(String, i64)>, bool) {
    let t = tier(rarity);
    let mut got: BTreeMap<String, i64> = BTreeMap::new();
    if let Some(o) = stats.as_object() {
        for (k, v) in o {
            let (id, x) = (sid(k), int_of(&jstr(v)).unwrap_or(0));
            if !id.is_empty() && x != 0 {
                let e = got.entry(id).or_insert(x);
                *e = (*e).max(x);
            }
        }
    }
    let mut all: Vec<(String, i64)> = got.into_iter().collect();
    all.sort_by(|a, b| b.1.cmp(&a.1).then(a.0.cmp(&b.0)));
    let (mut out, mut total) = (Vec::new(), 0);
    for (k, v) in all.iter().take(n(&d()["max_stats"]) as usize) {
        let v = (*v).min(n(&t["stat_max"])).min(n(&t["stat_total"]) - total);
        if v > 0 {
            out.push((k.clone(), v));
            total += v;
        }
    }
    let changed = all != out;
    (out, changed)
}

/// Stats with the +N upgrade added to the top stat (or the kind's stat). Empty when broken.
pub fn effective(row: &Loot, kind: &str) -> Vec<(String, i64)> {
    if row.broken() {
        return vec![];
    }
    let mut out = row.stats.clone();
    if row.upgrade != 0 {
        let tgt = out.first().map(|x| x.0.clone()).unwrap_or_else(|| s(&d()["kind_stat"][kind]));
        if !tgt.is_empty() {
            match out.iter_mut().find(|x| x.0 == tgt) {
                Some(h) => h.1 += row.upgrade,
                None => out.push((tgt, row.upgrade)),
            }
        }
    }
    out
}

fn shown(row: &Loot, kind: &str) -> Vec<(String, i64)> {
    effective(&Loot { durability: None, ..row.clone() }, kind)
}

fn carried(root: &Path) -> Vec<charsheet::Item> {
    if crate::core::store::is_file(&root.join("CHARACTER.md")) { charsheet::parse(root).items } else { vec![] }
}

fn err(t: String) -> Value { json!({"error": t}) }

/// A new loot item the AI proposed: {name, kind, rarity, stats, set, identified, lore, qty}. -> {ops, item, note} or
/// {error}. See loot.py `add`.
pub fn add(root: &Path, prop: &Value) -> Value {
    let name = cut(&prop["name"], n(&d()["name_max"]));
    if name.is_empty() {
        return err("loot: no name".into());
    }
    let qty = int_of(&jstr(&prop["qty"])).filter(|&x| x != 0).unwrap_or(1).max(1);
    let low = name.to_lowercase();
    let car = carried(root).into_iter().find(|it| it.item.to_lowercase() == low);
    let lr = loot_rows(root);
    if let Some(row) = lr.get(&low) {
        let Some(c) = car else { return err(format!("loot: {name} is on record but not carried")) };
        return json!({"ops": [{"op": "item", "name": c.item, "qty": qty}], "item": row.to_value(),
                      "note": fill(&s(&d()["notes"]["stacked"]), &[("name", c.item.clone())])});
    }
    // learning-items.md: a manual / skill book / chip / grimoire / legacy (learning::on_loot gates + sizes it)
    let learn = if prop["learn"].is_object() { Some(crate::power::learning::on_loot(root, &name, prop)) } else { None };
    if let Some(l) = learn.as_ref().filter(|l| l.get("error").is_some()) {
        return l.clone();
    }
    let kind = match (&car, &learn) {
        (Some(c), _) => c.kind.clone(),
        (None, Some(l)) => l["kind"].as_str().unwrap_or("misc").to_string(),
        (None, None) => { let k = jstr(&prop["kind"]).trim().to_lowercase(); if KINDS.contains(&k.as_str()) { k } else { "misc".into() } }
    };
    let mut what = Vec::new();
    let mut rarity = match &learn { Some(l) => jstr(&l["rarity"]), None => jstr(&prop["rarity"]) }.trim().to_lowercase();
    if !rar().contains(&rarity) {
        what.push(format!("rarity {} -> {}", if rarity.is_empty() { "none" } else { &rarity }, rar()[0]));
        rarity = rar()[0].clone();
    }
    let (stats, changed) = clamp_stats(&prop["stats"], &rarity);
    if changed {
        let c = stats_cell(&stats);
        what.push(format!("stats -> {} ({rarity} cap)", if c.is_empty() { "none" } else { &c }));
    }
    let edge = match edge_vals(&name, prop, &rarity, &stats, &mut what) {
        Ok(v) => v,
        Err(e) => return err(e),
    };
    let dmax = if strs(&d()["durable_kinds"]).contains(&kind) { crate::power::skillfx::vali(root, &format!("loot.tiers.{rarity}.durability"), n(&tier(&rarity)["durability"]), None) } else { 0 };
    let vals = json!({"item": name, "rarity": rarity, "stats": stats_cell(&stats),
                      "durability": if dmax > 0 { format!("{dmax}/{dmax}") } else { "-".into() }, "upgrade": "0",
                      "set": cut(&prop["set"], n(&d()["name_max"])),
                      "identified": if prop["identified"] == Value::Bool(false) { "no" } else { "yes" },
                      "lore": cut(&prop["lore"], n(&d()["lore_max"]))});
    let row: Row = vals.as_object().unwrap().iter().map(|(k, v)| (k.clone(), s(v))).collect();
    let mut ops = Vec::new();
    if car.is_none() {
        ops.push(json!({"op": "item", "name": name, "qty": qty, "new": true, "kind": kind}));
    }
    ops.push(row_op("loot", vals, None));
    let erow: Option<Row> = edge.as_ref().map(|v| v.as_object().unwrap().iter().map(|(k, x)| (k.clone(), s(x))).collect());
    if let Some(ev) = edge { // double-edged-items.md: its own table in LOOT.md; Records makes it once (`create`)
        let mut op = row_op("loot", ev, None);
        op["create"] = e()["head"].clone();
        ops.push(op);
    }
    let mut note = fill(&s(&d()["notes"]["added"]), &[("name", name.clone()), ("rarity", rarity.clone())]);
    if !what.is_empty() {
        note += &fill(&s(&d()["notes"]["clamped"]), &[("what", what.join("; "))]);
    }
    let kreq = jstr(&prop["karma"]).trim().to_lowercase();
    if crate::social::karma::gate_words().contains(&kreq) { // karma.md gates: an optional requirement word, its own small table
        let mut op = row_op("loot", json!({"item": name, "karma": kreq}), None);
        op["create"] = d()["karma_head"].clone();
        ops.push(op);
    }
    if let Some(l) = &learn {
        ops.extend(l["ops"].as_array().cloned().unwrap_or_default());
        note += &format!(" {}", s(&l["note"]));
    }
    json!({"ops": ops, "item": loot_row_e(&row, erow.as_ref()).to_value(), "note": note})
}

#[cfg(test)]
pub(crate) fn tests_karma_head() -> String { s(&d()["karma_head"]) }

/// karma.md gates: the refusal when the hero's band misses the item's `karma` requirement; "" = allowed (no
/// requirement, an unknown word, or a world without a karma word). Twin: python loot.karma_gate.
pub fn karma_gate(root: &Path, item: &str) -> String {
    let low = item.trim().to_lowercase();
    let rs = rows(&read(root, file("loot")), "karma");
    let req = rs.iter().rev().find(|r| g(r, "item").trim().to_lowercase() == low).map(|r| g(r, "karma").trim().to_lowercase()).unwrap_or_default();
    if req.is_empty() || crate::social::karma::allows(root, &req) {
        return String::new();
    }
    let st = crate::social::karma::state(root);
    fill(&s(&d()["notes"]["karma_gate"]), &[("name", item.trim().to_string()), ("req", req),
        ("word", st["word"].as_str().unwrap_or("").to_string()), ("band", format!("{:+}", st["band"].as_i64().unwrap_or(0)))])
}

/// python truthiness of a JSON value.
fn truthy(v: &Value) -> bool {
    match v {
        Value::Null => false,
        Value::Bool(b) => *b,
        Value::Number(x) => x.as_f64().is_some_and(|f| f != 0.0),
        Value::String(x) => !x.is_empty(),
        Value::Array(a) => !a.is_empty(),
        Value::Object(o) => !o.is_empty(),
    }
}

fn needs_keys() -> Vec<String> { strs(&e()["needs"]) }

/// AI-proposed {name: n} -> [(id, n)] sorted by id (needs keep their name; 0 / non-numbers left out). Twin: _signed.
fn signed(v: &Value) -> Vec<(String, i64)> {
    let nk = needs_keys();
    let mut out: BTreeMap<String, i64> = BTreeMap::new();
    for (k, x) in v.as_object().into_iter().flatten() {
        let key = k.trim().to_lowercase();
        let id = if nk.contains(&key) { key } else { sid(k) };
        if let (false, Some(n)) = (id.is_empty(), int_of(&jstr(x)).filter(|&n| n != 0)) {
            out.insert(id, n);
        }
    }
    out.into_iter().collect()
}

/// A double-edged proposal part: an object, or a bare string = its text (curse: its breaking condition).
fn part(v: &Value, key: &str) -> Value {
    match v {
        Value::Object(_) => v.clone(),
        Value::String(x) if !x.trim().is_empty() => json!({key: x}),
        _ if truthy(v) => json!({key: ""}),
        _ => json!({}),
    }
}

/// double-edged-items.md (LOOT-08..10): -> Ok(the ## Double-edged row values, None = none) or Err. See loot.py `_edge_vals`.
fn edge_vals(name: &str, prop: &Value, rarity: &str, stats: &[(String, i64)], what: &mut Vec<String>) -> Result<Option<Value>, String> {
    let (dr, cu) = (part(&prop["drawback"], "text"), part(&prop["curse"], "breaks"));
    let (ef, se) = (part(&prop["effect"], "text"), part(&prop["side_effect"], "text"));
    let nk = needs_keys();
    let lore = n(&d()["lore_max"]);
    let pen: Vec<(String, i64)> = signed(&dr["stats"]).into_iter().map(|(k, v)| (k, -v.abs())).collect();
    let raw = signed(&ef["stats"]);
    let plain: serde_json::Map<String, Value> = raw.iter().filter(|(k, _)| !nk.contains(k)).map(|(k, v)| (k.clone(), json!(v))).collect();
    let (mut eff, ch) = clamp_stats(&Value::Object(plain), rarity);
    if ch && !raw.is_empty() {
        let c = stats_cell(&eff);
        what.push(format!("effect -> {} ({rarity} cap)", if c.is_empty() { "none" } else { &c }));
    }
    let relief = n(&e()["relief_max"]);
    eff.extend(raw.iter().filter(|(k, _)| nk.contains(k)).map(|(k, v)| (k.clone(), -v.abs().min(relief))));
    let side: Vec<(String, i64)> = signed(&se["stats"]).into_iter().map(|(k, v)| { let a = v.abs(); let neg = !nk.contains(&k); (k, if neg { -a } else { a }) }).collect();
    let mut tier = jstr(if truthy(&se["addictive"]) { &se["addictive"] } else { &Value::Null }).trim().to_lowercase();
    let tiers = strs(&e()["tiers"]);
    if !tier.is_empty() && !tiers.contains(&tier) {
        what.push(format!("addictive {tier} -> {}", tiers[0]));
        tier = tiers[0].clone();
    }
    let cursed = truthy(&cu);
    let breaks = if cursed { cut(&cu["breaks"], lore) } else { String::new() };
    if cursed && breaks.is_empty() {
        return Err(format!("loot: cursed {name} needs a way to break the curse (curse.breaks)"));
    }
    if cursed && stats.is_empty() && !eff.iter().any(|(_, v)| *v > 0) {
        return Err(format!("loot: cursed {name} needs a real benefit (stats at uncommon or higher, or an effect)"));
    }
    // the consumable's own boost duration (game time), clamped to lasts_max
    let dur = if truthy(&ef["duration"]) { &ef["duration"] } else { &prop["duration"] };
    let raw_min = if truthy(dur) { minutes_of(&jstr(dur)) } else { 0 };
    let lasts = raw_min.min(n(&e()["lasts_max"]));
    if truthy(dur) && raw_min == 0 {
        what.push(format!("duration {} -> until the clock next moves", cut(dur, 20)));
    } else if raw_min > n(&e()["lasts_max"]) {
        what.push(format!("duration -> {} (max)", unit(lasts)));
    }
    let cells = [("drawback", mods_cell(&pen, "", &cut(&dr["text"], lore), 0)), ("curse", breaks),
                 ("effect", mods_cell(&eff, "", &cut(&ef["text"], lore), lasts)),
                 ("side_effect", mods_cell(&side, &tier, &cut(&se["text"], lore), 0))];
    if cells.iter().all(|(_, v)| v.is_empty()) {
        return Ok(None);
    }
    let mut o = serde_json::Map::new();
    o.insert("item".into(), json!(name));
    for (k, v) in cells {
        o.insert(k.into(), json!(v));
    }
    Ok(Some(Value::Object(o)))
}

pub(crate) fn find(root: &Path, name: &str) -> Option<(Loot, charsheet::Item)> {
    let row = loot_rows(root).remove(&name.trim().to_lowercase())?;
    let it = carried(root).into_iter().find(|x| x.item.to_lowercase() == row.item.to_lowercase())?;
    Some((row, it))
}

fn equipped_loot(root: &Path) -> Vec<(Loot, charsheet::Item)> {
    let lr = loot_rows(root);
    carried(root).into_iter().filter(|it| it.slot != "pack").filter_map(|it| lr.get(&it.item.to_lowercase()).map(|r| (r.clone(), it))).collect()
}

/// Durability -n on every worn loot piece the check used (named in `terms`, or matching a term's skill).
pub fn wear(root: &Path, terms: &[String], wear_n: i64) -> Value {
    let sids: Vec<String> = terms.iter().map(|t| sid(t)).filter(|x| !x.is_empty()).collect();
    let low: Vec<String> = terms.iter().map(|t| t.trim().to_lowercase()).collect();
    let (mut ops, mut notes) = (Vec::new(), Vec::new());
    for (row, it) in equipped_loot(root) {
        let Some((cur, mx)) = row.durability else { continue };
        if cur <= 0 {
            continue;
        }
        if !low.contains(&it.item.to_lowercase()) && !effective(&row, &it.kind).iter().any(|(k, _)| sids.contains(k)) {
            continue;
        }
        let cur = (cur - wear_n.max(0)).max(0);
        ops.push(row_op("loot", json!({"durability": format!("{cur}/{mx}")}), Some(json!({"item": row.item}))));
        let t = if cur == 0 { "broke" } else { "worn" };
        notes.push(fill(&s(&d()["notes"][t]), &[("name", row.item.clone()), ("cur", cur.to_string()), ("max", mx.to_string())]));
    }
    json!({"ops": ops, "note": notes.join(" ")})
}

pub fn repair(root: &Path, name: &str) -> Value {
    let Some((row, _)) = find(root, name) else { return err(format!("loot: {name} is not carried loot")) };
    let Some((cur, mx)) = row.durability.filter(|(c, m)| c < m) else { return err(format!("loot: {} needs no repair", row.item)) };
    json!({"ops": [row_op("loot", json!({"durability": format!("{mx}/{mx}")}), Some(json!({"item": row.item})))],
           "points": mx - cur,
           "note": fill(&s(&d()["notes"]["repaired"]), &[("name", row.item.clone()), ("max", mx.to_string()), ("points", (mx - cur).to_string())])})
}

pub fn upgrade(root: &Path, name: &str) -> Value {
    let Some((row, it)) = find(root, name) else { return err(format!("loot: {name} is not carried loot")) };
    if row.upgrade >= n(&tier(&row.rarity)["upgrade_max"]) {
        return err(format!("loot: {} is at its {} cap (+{})", row.item, row.rarity, row.upgrade));
    }
    if row.broken() {
        return err(format!("loot: {} is broken: repair it first", row.item));
    }
    let tgt = row.stats.first().map(|x| x.0.clone()).unwrap_or_else(|| s(&d()["kind_stat"][it.kind.as_str()]));
    if tgt.is_empty() {
        return err(format!("loot: {} has nothing to upgrade", row.item));
    }
    let lv = row.upgrade + 1;
    let total = effective(&Loot { upgrade: lv, ..row.clone() }, &it.kind).into_iter().find(|x| x.0 == tgt).map_or(0, |x| x.1);
    json!({"ops": [row_op("loot", json!({"upgrade": lv.to_string()}), Some(json!({"item": row.item})))], "level": lv,
           "note": fill(&s(&d()["notes"]["upgraded"]), &[("name", row.item.clone()), ("n", lv.to_string()), ("stat", tgt), ("total", total.to_string())])})
}

pub fn identify(root: &Path, name: &str) -> Value {
    let Some((row, _)) = find(root, name) else { return err(format!("loot: {name} is not carried loot")) };
    if row.identified {
        return err(format!("loot: {} is already identified", row.item));
    }
    let mut what = vec![row.rarity.clone()];
    what.extend(row.stats.iter().map(|(k, v)| format!("+{v} {k}")));
    if !row.set.is_empty() {
        what.push(format!("set {}", row.set));
    }
    what.extend(edge_bits(&row));
    json!({"ops": [row_op("loot", json!({"identified": "yes"}), Some(json!({"item": row.item})))],
           "note": fill(&s(&d()["notes"]["identified"]), &[("name", row.item.clone()), ("what", what.join(", "))])})
}

// ---------------------------------------------------------------- double-edged items + hero dependency

/// The double-edged part of an item in words (identify note, CODE FACTS). Twin: _edge_bits.
pub(crate) fn edge_bits(row: &Loot) -> Vec<String> {
    let mut out: Vec<String> = row.drawback.iter().map(|(k, v)| format!("-{} {k}", -v)).collect();
    if !row.drawback_text.is_empty() {
        out.push(format!("price: {}", row.drawback_text));
    }
    if !row.curse.is_empty() {
        out.push(format!("cursed (bound until {})", row.curse));
    }
    if row.has_effect() {
        out.push(format!("use: {}", mods_text(&row.effect, "", &row.effect_text, row.lasts)));
    }
    if row.has_side() {
        out.push(format!("after: {}", mods_text(&row.side_effect, &row.addictive, &row.side_text, 0)));
    }
    out
}

/// The refusal when a worn item may not leave its slot (a curse, LOOT-09); "" = free to move.
pub fn bound(root: &Path, item: &str) -> String {
    let Some(row) = loot_rows(root).remove(&item.trim().to_lowercase()).filter(|r| !r.curse.is_empty()) else { return String::new() };
    let k = if row.identified { "bound" } else { "bound_hidden" };
    fill(&s(&d()["notes"][k]), &[("name", row.item.clone()), ("breaks", row.curse.clone())])
}

/// The fiction met the curse's breaking condition: the item is no longer bound (its drawback stays while worn).
pub fn uncurse(root: &Path, name: &str) -> Value {
    let Some((row, _)) = find(root, name) else { return err(format!("loot: {name} is not carried loot")) };
    if row.curse.is_empty() {
        return err(format!("loot: {} carries no curse", row.item));
    }
    json!({"ops": [row_op("loot", json!({"curse": "-"}), Some(json!({"item": row.item})))],
           "note": fill(&s(&d()["notes"]["uncursed"]), &[("name", row.item.clone())])})
}

fn state_get(root: &Path, k: &str) -> String {
    records::state_map_text(&read(root, "STATE.md")).into_iter().find(|(x, _)| x == k).map(|(_, v)| v).unwrap_or_default()
}

/// STATE `conditions` entries that carry numbers: 'Name (might+2 stealth-1)' -> [(name, [(stat, signed n)])].
pub fn active(root: &Path) -> Vec<(String, Vec<(String, i64)>)> {
    let ok = |k: &str| k.bytes().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == b'_' || c == b'-');
    let mut out = Vec::new();
    for part in state_get(root, "conditions").split(',') {
        let t = part.trim();
        let Some(body) = t.strip_suffix(')') else { continue };
        let Some(i) = body.rfind('(') else { continue };
        let (name, inner) = (body[..i].trim(), &body[i + 1..]);
        if name.is_empty() || inner.contains(')') {
            continue;
        }
        let toks: Vec<&str> = inner.split_whitespace().collect();
        let mods: Vec<Option<(String, bool, i64)>> = toks.iter().map(|x| {
            let i = x.rfind(['+', '-'])?;
            let (k, v) = (&x[..i], &x[i + 1..]);
            (!k.is_empty() && ok(k) && !v.is_empty() && v.bytes().all(|c| c.is_ascii_digit()))
                .then(|| (k.to_string(), x.as_bytes()[i] == b'+', v.parse().unwrap_or(0)))
        }).collect();
        if !toks.is_empty() && mods.iter().all(Option::is_some) {
            out.push((name.to_string(), mods.into_iter().flatten().map(|(k, p, v)| (k, if p { v } else { -v })).collect()));
        }
    }
    out
}

/// `\bvice\s*:\s*(low|med|high)\b` in a lowercase type:strength cell.
fn vice_tier(t: &str) -> Option<String> {
    let w = |c: Option<char>| c.is_some_and(|c| c.is_alphanumeric() || c == '_');
    let mut from = 0;
    while let Some(i) = t[from..].find("vice").map(|i| i + from) {
        from = i + 4;
        if w(t[..i].chars().next_back()) {
            continue;
        }
        let r = t[i + 4..].trim_start();
        let Some(r) = r.strip_prefix(':') else { continue };
        let r = r.trim_start();
        for x in ["low", "med", "high"] {
            if r.starts_with(x) && !w(r[x.len()..].chars().next()) {
                return Some(x.to_string());
            }
        }
    }
    None
}

/// The hero's dependencies (RELATIONSHIPS.md ## Dependencies, @protagonist -> target, a vice tier; the latest row per
/// target wins). Craving is derived: turns since the row's turn (0 while the target is worn). Twin: loot.py dependencies.
/// -> [{source, target, level (0 = recovered), tier, stage, since, penalty}] sorted by target.
pub fn dependencies(root: &Path) -> Vec<Value> {
    let now = int_of(&state_get(root, "last_turn")).unwrap_or(0);
    let mut ids = strs(&e()["hero_ids"]);
    ids.push(hero(root));
    let worn: Vec<String> = carried(root).into_iter().filter(|it| it.slot != "pack").map(|it| it.item.to_lowercase()).collect();
    let mut got: BTreeMap<String, (Row, String)> = BTreeMap::new();
    for r in rows_with(&read(root, &s(&e()["deps_file"])), "source", Some("type:strength")) {
        let t = vice_tier(&g(&r, "type:strength").to_lowercase());
        if let (true, Some(t), false) = (ids.contains(&g(&r, "source").trim().to_string()), t, g(&r, "target").trim().is_empty()) {
            got.insert(g(&r, "target").trim().to_lowercase(), (r, t));
        }
    }
    let tiers = strs(&e()["tiers"]);
    let (every, ca, wa) = (n(&e()["recover_every"]).max(1), n(&e()["craving_after"]), n(&e()["withdrawal_after"]));
    let seen = dep_seen(&state_get(root, "dep_seen"));
    got.into_iter().map(|(key, (r, t))| {
        let since = if worn.contains(&key.strip_prefix("item:").unwrap_or(&key).to_string()) { 0 } else { (now - int_of(g(&r, "turn")).unwrap_or(0)).max(0) };
        let lv = (tiers.iter().position(|x| *x == t).unwrap_or(0) as i64 + 1 - since / every).max(0);
        let stage = if lv == 0 { "recovered" } else if since < ca { "sated" } else if since < wa { "craving" } else { "withdrawal" };
        // the needs warning floor (needs::effective_stage): a stage costs only once CODE FACTS showed it on an earlier turn
        let cur = if lv > 0 { STAGES.iter().position(|x| *x == stage).unwrap_or(0) as i64 } else { 0 };
        let k = charsheet::slug(g(&r, "target"));
        let eff = needs::effective_stage(cur, seen.get(&k).copied().unwrap_or((0, -1, 0)), now);
        let warned = STAGES[eff as usize];
        json!({"source": g(&r, "source").trim(), "target": g(&r, "target").trim(), "level": lv,
               "tier": if lv > 0 { tiers[lv as usize - 1].clone() } else { "none".into() }, "stage": stage, "since": since,
               "key": k, "cur": cur, "warned": warned,
               "penalty": if lv > 0 { n(&e()["penalty"][warned][lv as usize - 1]) } else { 0 }})
    }).collect()
}

/// The warning-floor index of a dependency stage (recovered = 0).
const STAGES: [&str; 3] = ["sated", "craving", "withdrawal"];

/// STATE `dep_seen`: key=stage@turn/prev per dependency (needs_seen's format and meaning). Twin: _dep_seen.
fn dep_seen(v: &str) -> BTreeMap<String, (i64, i64, i64)> {
    let mut out = BTreeMap::new();
    for part in v.split(',') {
        let Some((k, rest)) = part.split_once('=') else { continue };
        let k = k.trim();
        let Some((a, tp)) = rest.split_once('@') else { continue };
        let Some((t, p)) = tp.split_once('/') else { continue };
        let num = |x: &str, neg: bool| { let x = x.trim(); let d = x.strip_prefix('-').filter(|_| neg).unwrap_or(x);
            (!d.is_empty() && d.bytes().all(|c| c.is_ascii_digit())).then(|| x.parse::<i64>().ok()).flatten() };
        if k.is_empty() || !k.bytes().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == b'-') {
            continue;
        }
        if let (Some(a), Some(t), Some(p)) = (num(a, false), num(t, true), num(p, false)) {
            out.insert(k.to_string(), (a, t, p));
        }
    }
    out
}

/// Patch STATE rows directly (code-owned, like the needs).
fn write_state(root: &Path, rows: &[(&str, String)]) {
    let mut text = read(root, "STATE.md");
    for (k, v) in rows {
        text = crate::core::tools::patch_row(&text, k, v);
    }
    let _ = crate::core::store::write_atomic(&root.join("STATE.md"), text);
}

/// CODE FACTS now shows each dependency's stage: record it (STATE dep_seen); a newly shown stage costs from a later
/// turn. -> the dependencies, read after the record. Twin: _announce_deps.
fn announce_deps(root: &Path) -> Vec<Value> {
    if !crate::core::store::is_file(&root.join("STATE.md")) {
        return dependencies(root);
    }
    let now = int_of(&state_get(root, "last_turn")).unwrap_or(0);
    let seen = dep_seen(&state_get(root, "dep_seen"));
    let mut new = seen.clone();
    for d in dependencies(root) {
        let s0 = seen.get(&s(&d["key"])).copied().unwrap_or((0, -1, 0));
        let cur = n(&d["cur"]);
        if cur != s0.0 {
            new.insert(s(&d["key"]), (cur, now, needs::effective_stage(cur, s0, now)));
        }
    }
    if new != seen {
        let v: Vec<String> = new.iter().map(|(k, (a, t, p))| format!("{k}={a}@{t}/{p}")).collect();
        write_state(root, &[("dep_seen", v.join(", "))]);
    }
    dependencies(root)
}

/// A used consumable's boost ends and its side effect lands once the clock moved past the use (STATE `pending_after`
/// 'Item@minute'); STATE conditions have no expiry, so this runs when the clock next moves (needs::tick / sleep).
/// Writes STATE directly, like the needs. Twin: loot.py settle.
pub fn settle(root: &Path, now: i64) {
    if !crate::core::store::is_file(&root.join("STATE.md")) {
        return;
    }
    let (mut keep, mut due) = (Vec::new(), Vec::new());
    for p in state_get(root, "pending_after").split(',') {
        let p = p.trim();
        let (name, m) = p.rsplit_once('@').unwrap_or(("", p));
        if name.trim().is_empty() {
            continue;
        }
        if int_of(m).unwrap_or(0) <= now { due.push(name.trim().to_string()) } else { keep.push(p.to_string()) }
    }
    if due.is_empty() {
        return;
    }
    let rows = loot_rows(root);
    let mut delta = [0i64; 2];
    let mut conds: Vec<String> = state_get(root, "conditions").split(',').map(|c| c.trim().to_string()).filter(|c| !c.is_empty()).collect();
    for name in &due {
        let pre = format!("{} (", name.to_lowercase());
        conds.retain(|c| !c.to_lowercase().starts_with(&pre));
        let Some(row) = rows.get(&name.to_lowercase()) else { continue };
        let mods: Vec<String> = row.side_effect.iter().filter(|(k, _)| !needs::NEEDS.contains(&k.as_str())).map(|(k, v)| mod_str(k, *v)).collect();
        if !mods.is_empty() {
            conds.push(format!("After {} ({})", row.item, mods.join(" ")));
        }
        for (k, v) in &row.side_effect {
            if let Some(i) = needs::NEEDS.iter().position(|x| x == k) {
                delta[i] += v;
            }
        }
    }
    write_state(root, &[("conditions", conds.join(", ")), ("pending_after", keep.join(", "))]);
    if delta != [0, 0] {
        needs::shift(root, delta);
    }
}

/// A dose / an indulgence (the player chose it): the hero's dependency on `target` is (re)set to now; a dose while
/// dependent raises the tier one step (tolerance). -> {ops, level, note} or {error}. Twin: loot.py vice.
pub fn vice(root: &Path, target: &str, tier: &Value) -> Value {
    let target = cut(&json!(target), n(&d()["name_max"]));
    if target.is_empty() {
        return err("vice: no target".into());
    }
    let tiers = strs(&e()["tiers"]);
    let t = jstr(if truthy(tier) { tier } else { &Value::Null }).trim().to_lowercase();
    let cur = dependencies(root).into_iter().find(|x| s(&x["target"]).to_lowercase() == target.to_lowercase());
    let mut lv = tiers.iter().position(|x| *x == t).map_or(0, |i| i as i64 + 1);
    if let Some(c) = cur.as_ref().filter(|c| n(&c["level"]) > 0) {
        lv = lv.max(n(&c["level"]) + 1);
    }
    if lv == 0 {
        return err(format!("vice: no dependency on {target} yet: give a tier ({})", tiers.join(", ")));
    }
    let lv = lv.min(tiers.len() as i64);
    let name = tiers[lv as usize - 1].clone();
    let file = s(&e()["deps_file"]);
    let ts = format!("[ vice:{name} ]");
    let mut op = match &cur {
        Some(c) => json!({"op": "row", "file": file, "values": {"type:strength": ts}, "match": {"source": c["source"], "target": c["target"]}}),
        None => json!({"op": "row", "file": file, "values": {"source": "@protagonist", "target": target, "type:strength": ts}}),
    };
    op["create"] = e()["deps_head"].clone();
    let ops = vec![op];
    let who = cur.as_ref().map_or(target.clone(), |c| s(&c["target"]));
    json!({"ops": ops, "level": lv, "note": fill(&s(&d()["notes"]["vice"]), &[("target", who), ("tier", name)])})
}

/// /use <item>: a carried consumable with a recorded effect (LOOT-10). Twin: loot.py use.
pub fn use_item(root: &Path, name: &str) -> Value {
    let low = name.trim().to_lowercase();
    let items = carried(root);
    let it = items.iter().find(|x| x.item.to_lowercase() == low)
        .or_else(|| items.iter().find(|x| !low.is_empty() && x.item.to_lowercase().contains(&low) && x.kind == "consumable"))
        .or_else(|| items.iter().find(|x| !low.is_empty() && x.item.to_lowercase().contains(&low)));
    let Some(it) = it else { return err(format!("'{}' is not carried", name.trim())) };
    let kg = karma_gate(root, &it.item);
    if !kg.is_empty() {
        return err(kg);
    }
    let lr = crate::power::learning::mine(root, &it.item); // learning-items.md: /use on a skill book / rune learns it (a chip installs)
    if !lr.is_empty() {
        let c = json!({"item": it.item});
        return if lr[0]["form"] == "install" { crate::power::learning::install(root, &c, None, None, None) }
               else { crate::power::learning::study(root, &c, None, None, None) };
    }
    let row = loot_rows(root).remove(&it.item.to_lowercase());
    let Some(row) = row.filter(|r| it.kind.to_lowercase() == "consumable" && (r.has_effect() || r.has_side())) else {
        return err(format!("'{}' has no recorded effect to use: use it in the story instead", it.item));
    };
    let nk = needs_keys();
    let dep = dependencies(root).into_iter().find(|x| s(&x["target"]).to_lowercase() == row.item.to_lowercase());
    let tol = dep.is_some_and(|x| n(&x["level"]) >= n(&e()["tolerance_from"]));
    let stat: Vec<(String, i64)> = row.effect.iter().filter(|(k, _)| !nk.contains(k)).map(|(k, v)| (k.clone(), if tol && *v > 0 { v - 1 } else { *v }))
        .filter(|x| x.1 != 0).collect();
    let mut ops = vec![json!({"op": "item", "name": it.item, "qty": -1, "why": "used (loot, code)"})];
    if !row.side_effect.is_empty() || row.lasts > 0 { // the boost ends at use + its duration (or the next clock move): settle
        let mut pend: Vec<String> = state_get(root, "pending_after").split(',').map(|p| p.trim().to_string())
            .filter(|p| !p.is_empty() && p.rsplit_once('@').map_or("", |x| x.0).trim().to_lowercase() != row.item.to_lowercase()).collect();
        pend.push(format!("{}@{}", row.item, crate::core::clock::now(root) + row.lasts.max(1))); // one entry per item: re-dose replaces
        ops.push(json!({"op": "field", "file": "STATE.md", "key": "pending_after", "value": pend.join(", "), "why": "used (loot, code)"}));
    }
    if !stat.is_empty() {
        let pre = format!("{} (", row.item.to_lowercase());
        let mut keep: Vec<String> = state_get(root, "conditions").split(',').map(|p| p.trim().to_string())
            .filter(|p| !p.is_empty() && !["none", "-", "—"].contains(&p.to_lowercase().as_str()) && !p.to_lowercase().starts_with(&pre)).collect();
        keep.push(format!("{} ({})", row.item, stat.iter().map(|(k, v)| mod_str(k, *v)).collect::<Vec<_>>().join(" ")));
        ops.push(json!({"op": "field", "file": "STATE.md", "key": "conditions", "value": keep.join(", "), "why": "used (loot, code)"}));
    }
    let mut delta = [0i64; 2];
    for (k, v) in row.effect.iter() {
        if let Some(i) = needs::NEEDS.iter().position(|x| x == k) {
            delta[i] += v;
        }
    }
    if delta != [0, 0] {
        needs::shift(root, delta);
    }
    let mut what: Vec<String> = Vec::new();
    let a = mods_text(&row.effect, "", &row.effect_text, row.lasts);
    if !a.is_empty() {
        what.push(a);
    }
    if row.has_side() {
        what.push(format!("after: {}", mods_text(&row.side_effect, &row.addictive, &row.side_text, 0)));
    }
    let mut note = fill(&s(&d()["notes"]["used"]), &[("name", row.item.clone()), ("what", what.join("; "))]);
    if tol {
        note += &s(&d()["notes"]["tolerance"]);
    }
    if row.lasts > 0 {
        let after = if row.side_effect.is_empty() { String::new() } else { s(&d()["notes"]["lasts_after"]) };
        note += &fill(&s(&d()["notes"]["lasts"]), &[("span", span(row.lasts)), ("after", after)]);
    } else if !row.side_effect.is_empty() {
        note += &s(&d()["notes"]["after_later"]);
    }
    if !row.addictive.is_empty() {
        let v = vice(root, &row.item, &json!(row.addictive));
        ops.extend(v["ops"].as_array().cloned().unwrap_or_default());
        note += &format!(" {}", if v.get("note").is_some() { s(&v["note"]) } else { s(&v["error"]) });
    }
    json!({"ops": ops, "note": note})
}

// ---------------------------------------------------------------- classes

fn ledger(root: &Path) -> Vec<practice::Row> { practice::ledger_text(&read(root, practice::ledger_file())) }

pub fn set_class(root: &Path, prop: &Value, actor: Option<&str>) -> Value {
    let cfg = &d()["class"];
    let actor = actor.map(String::from).unwrap_or_else(|| hero(root));
    let arch = cut(&prop["archetype"], n(&cfg["archetype_max"]));
    if arch.is_empty() {
        return err("class: no archetype".into());
    }
    if rows(&read(root, file("class")), "archetype").iter().any(|r| g(r, "actor") == actor) {
        return err(format!("class: {actor} already has a class"));
    }
    let mut known: Vec<String> = if actor == hero(root) && crate::core::store::is_file(&root.join("CHARACTER.md")) {
        charsheet::parse(root).skills.into_iter().map(|x| x.name).collect()
    } else { vec![] };
    known.extend(ledger(root).into_iter().filter(|r| r.actor == actor).map(|r| r.name));
    let mut skills: Vec<String> = Vec::new();
    for x in prop["skills"].as_array().into_iter().flatten() {
        let id = practice::normalize_skill(&jstr(x), &known).0;
        if !id.is_empty() && !skills.contains(&id) {
            skills.push(id);
        }
    }
    skills.truncate(n(&cfg["skills_max"]) as usize);
    if (skills.len() as i64) < n(&cfg["skills_min"]) {
        return err(format!("class: needs {}-{} distinct skills", n(&cfg["skills_min"]), n(&cfg["skills_max"])));
    }
    let sk = skills.join(", ");
    json!({"ops": [row_op("class", json!({"actor": actor, "archetype": arch, "skills": sk}), None)],
           "note": fill(&s(&d()["notes"]["class"]), &[("actor", actor.clone()), ("archetype", arch.clone()), ("skills", sk.clone())])})
}

/// {actor, archetype, skills, sessions, rank, name, bonus, next [sessions, name] | null}; Null = no class.
pub fn class_of(root: &Path, actor: Option<&str>) -> Value {
    let actor = actor.map(String::from).unwrap_or_else(|| hero(root));
    let all = rows(&read(root, file("class")), "archetype");
    let Some(row) = all.iter().rev().find(|r| g(r, "actor") == actor) else { return Value::Null };
    let skills: Vec<String> = g(row, "skills").split(',').map(|x| x.trim().to_string()).filter(|x| !x.is_empty()).collect();
    let sessions: i64 = ledger(root).iter()
        .filter(|r| r.actor == actor && skills.contains(&practice::normalize_skill(&r.skill, &skills).0))
        .map(|r| r.sessions).sum();
    let ranks = d()["class"]["ranks"].as_array().unwrap();
    let i = (0..ranks.len()).filter(|&j| sessions >= n(&ranks[j][0])).max().unwrap_or(0);
    json!({"actor": actor, "archetype": g(row, "archetype"), "skills": skills, "sessions": sessions, "rank": i,
           "name": ranks[i][1], "bonus": ranks[i][2],
           "next": ranks.get(i + 1).map(|r| json!([r[0], r[1]]))})
}

// ---------------------------------------------------------------- titles

pub fn titles_of(root: &Path, actor: Option<&str>) -> Vec<Row> {
    let actor = actor.map(String::from).unwrap_or_else(|| hero(root));
    rows(&read(root, file("titles")), "title").into_iter().filter(|r| g(r, "actor") == actor).collect()
}

pub fn add_title(root: &Path, prop: &Value, actor: Option<&str>) -> Value {
    let actor = actor.map(String::from).unwrap_or_else(|| hero(root));
    let title = cut(&prop["title"], n(&d()["name_max"]));
    if title.is_empty() {
        return err("title: no title".into());
    }
    if titles_of(root, Some(&actor)).iter().any(|r| g(r, "title").to_lowercase() == title.to_lowercase()) {
        return err(format!("title: {actor} already holds {title}"));
    }
    let p = jstr(&prop["perk"]).trim().to_lowercase();
    let perk = if d()["titles"]["perks"].get(&p).is_some() { p } else { s(&d()["titles"]["default_perk"]) };
    json!({"ops": [row_op("titles", json!({"actor": actor, "perk": perk, "reason": cut(&prop["reason"], n(&d()["lore_max"])), "title": title}), None)],
           "note": fill(&s(&d()["notes"]["title"]), &[("actor", actor.clone()), ("title", title.clone())])})
}

fn perk(p: &str) -> &'static Value {
    let ps = &d()["titles"]["perks"];
    ps.get(p).unwrap_or_else(|| &ps[d()["titles"]["default_perk"].as_str().unwrap_or("")])
}

// ---------------------------------------------------------------- check bonuses

/// Every active bonus of the hero: (from, stat, n) — worn identified unbroken loot (+N), sets, class, titles.
pub fn bonuses(root: &Path) -> Vec<(String, String, i64)> {
    let mut out = Vec::new();
    let mut sets: BTreeMap<String, Vec<Vec<(String, i64)>>> = BTreeMap::new();
    for (row, it) in equipped_loot(root) {
        if !row.identified {
            continue;
        }
        let eff = effective(&row, &it.kind);
        out.extend(eff.iter().map(|(k, v)| (row.item.clone(), k.clone(), *v)));
        if !row.set.is_empty() && !eff.is_empty() {
            sets.entry(row.set.clone()).or_default().push(eff);
        }
    }
    let sb = d()["set_bonus"].as_array().unwrap();
    for (name, pieces) in &sets {
        let mut tot: BTreeMap<String, i64> = BTreeMap::new();
        for (k, v) in pieces.iter().flatten() {
            *tot.entry(k.clone()).or_default() += v;
        }
        let b = n(&sb[pieces.len().min(sb.len() - 1)]);
        if b != 0 {
            let stat = tot.iter().min_by(|a, b| b.1.cmp(a.1).then(a.0.cmp(b.0))).map(|x| x.0.clone()).unwrap_or_default();
            out.push((format!("{name} set ({})", pieces.len()), stat, b));
        }
    }
    let c = class_of(root, None);
    if !c.is_null() && n(&c["bonus"]) != 0 {
        let from = format!("{} ({})", s(&c["archetype"]), s(&c["name"]));
        // skill-ladder.md: a class skill also counts for its ladder tag (any skill carrying it)
        let mut ks = strs(&c["skills"]);
        ks.extend(strs(&c["skills"]).iter().map(|k| crate::power::ladder::canon(k)).filter(|x| !x.is_empty()));
        let mut uniq: Vec<String> = Vec::new();
        for k in ks {
            if !uniq.contains(&k) {
                uniq.push(k);
            }
        }
        out.extend(uniq.into_iter().map(|k| (from.clone(), k, n(&c["bonus"]))));
    }
    let mut seen: Vec<String> = Vec::new();
    for t in titles_of(root, None) {
        let pk = g(&t, "perk").to_string();
        if seen.contains(&pk) {
            continue;
        }
        seen.push(pk.clone());
        let p = perk(&pk);
        let mut ks: Vec<String> = Vec::new();   // + the perk's ladder tags (skill-ladder.md)
        for k in strs(&p["skills"]).into_iter().chain(strs(&d()["skills"]["perk_tags"][pk.as_str()])) {
            if !ks.contains(&k) {
                ks.push(k);
            }
        }
        out.extend(ks.into_iter().map(|k| (g(&t, "title").to_string(), k, n(&p["bonus"]))));
    }
    out
}

/// The bonus for one check whose skill terms are `terms`: each source once (its best match), the total capped.
/// -> {bonus, parts [text], capped}.
pub fn check_bonus(root: &Path, terms: &[String]) -> Value {
    let mut tags: Vec<String> = terms.iter().map(|t| crate::social::situation::term_tag(root, t)).filter(|x| !x.is_empty()).collect();
    tags.sort();
    tags.dedup();
    let mut sids: Vec<String> = terms.iter().map(|t| sid(t)).filter(|x| !x.is_empty()).collect();
    sids.extend(tags.iter().cloned());
    let mut best: Vec<(String, i64)> = Vec::new();
    for tag in &tags {   // skill-ladder.md: the ladder's per-rank bonus, one source, inside bonus_cap
        let lv = crate::power::ladder::level(root, tag, "");
        let (b, from) = (n(&lv["bonus"]), format!("skill ({})", s(&lv["skill"])));
        match best.iter_mut().find(|x| x.0 == from) {
            Some(e) => if b > e.1 { e.1 = b },
            None => if b > 0 { best.push((from, b)) },
        }
    }
    for (from, stat, v) in bonuses(root) {
        if !sids.contains(&stat) {
            continue;
        }
        match best.iter_mut().find(|x| x.0 == from) {
            Some(e) => if v > e.1 { e.1 = v },
            None => if v > 0 { best.push((from, v)) },
        }
    }
    // double-edged-items.md: an active effect's plus counts like a source (inside the cap); every minus — worn
    // drawbacks (identified or not), an effect's after-cost, withdrawal — comes off OUTSIDE the cap, never dropped
    let mut pen: Vec<(String, i64)> = Vec::new();
    let mut add_pen = |k: String, v: i64| match pen.iter_mut().find(|x| x.0 == k) { Some(e) => e.1 += v, None => pen.push((k, v)) };
    for (cname, mods) in active(root) {
        let up = mods.iter().filter(|(k, v)| sids.contains(k) && *v > 0).map(|x| x.1).max().unwrap_or(0);
        match best.iter_mut().find(|x| x.0 == cname) {
            Some(e) => if up > e.1 { e.1 = up },
            None => if up > 0 { best.push((cname.clone(), up)) },
        }
        let down: i64 = mods.iter().filter(|(k, v)| sids.contains(k) && *v < 0).map(|x| -x.1).sum();
        if down != 0 {
            add_pen(cname, down);
        }
    }
    for (row, _) in equipped_loot(root) {
        let down: i64 = row.drawback.iter().filter(|(k, _)| sids.contains(k)).map(|x| -x.1).sum();
        if down != 0 {
            add_pen(row.item.clone(), down);
        }
    }
    for dp in dependencies(root) {
        if n(&dp["penalty"]) != 0 {
            add_pen(format!("{} ({})", s(&dp["stage"]), s(&dp["target"])), n(&dp["penalty"]));
        }
    }
    // body-mutations.md: always worn; a gift is a source, a drawback / max instability bites
    let (mu, md) = crate::power::mutations::check_rows(root, &sids);
    for (k, v) in mu {
        match best.iter_mut().find(|x| x.0 == k) {
            Some(e) => if v > e.1 { e.1 = v },
            None => if v > 0 { best.push((k, v)) },
        }
    }
    for (k, v) in md {
        add_pen(k, v);
    }
    let total: i64 = best.iter().map(|x| x.1).sum();
    let cap = n(&d()["bonus_cap"]);
    json!({"bonus": total.min(cap), "parts": best.iter().map(|(k, v)| format!("{k} +{v}")).collect::<Vec<_>>(), "capped": total > cap,
           "penalty": pen.iter().map(|x| x.1).sum::<i64>(), "penalty_parts": pen.iter().map(|(k, v)| format!("{k} -{v}")).collect::<Vec<_>>()})
}

// ---------------------------------------------------------------- gear in the bag (pure)

fn kv(value: &str) -> Vec<(String, Option<i64>)> {
    let head = value.split(';').next().unwrap_or("");
    head.split(',').map(str::trim).filter(|p| !p.is_empty()).map(|p| {
        let (k, v) = p.split_once('=').unwrap_or((p, ""));
        (k.trim().to_lowercase(), if v.trim().is_empty() { None } else { int_of(v.split('/').next().unwrap_or("")) })
    }).collect()
}

/// The hero's items grouped by use: [{group, label, items [{name, qty, kind, slot, icon, rarity, identified, does}]}]
/// (see loot.py `bag`). `loot` = loot_rows(), `resources` = STATE resources (coins).
/// {item lowercase: game minutes left} for the boosts still running (STATE pending_after end minute vs the clock).
pub fn boosts_left(root: &Path) -> HashMap<String, i64> {
    let mut out = HashMap::new();
    if !crate::core::store::is_file(&root.join("STATE.md")) {
        return out;
    }
    let now = crate::core::clock::now(root);
    for p in state_get(root, "pending_after").split(',') {
        if let Some((name, m)) = p.trim().rsplit_once('@') {
            let end = int_of(m).unwrap_or(0);
            if !name.trim().is_empty() && end > now {
                out.insert(name.trim().to_lowercase(), end - now);
            }
        }
    }
    out
}

pub fn bag(items: &[charsheet::Item], loot: &HashMap<String, Loot>, resources: &str, deps: Option<&[Value]>,
           left: Option<&HashMap<String, i64>>) -> Value {
    let (w, nv) = (&d()["does"], nd());
    let dep: HashMap<String, &Value> = deps.unwrap_or(&[]).iter().filter(|x| n(&x["level"]) > 0)
        .map(|x| { let t = s(&x["target"]).to_lowercase(); (t.strip_prefix("item:").unwrap_or(&t).to_string(), x) }).collect();
    let groups: Vec<(String, String)> = d()["groups"].as_array().unwrap().iter().map(|x| (s(&x[0]), s(&x[1]))).collect();
    let mut by: HashMap<String, Vec<Value>> = HashMap::new();
    let coin_words = strs(&nv["money_words"]);
    for it in items {
        let (name, kind) = (&it.item, it.kind.as_str());
        let row = loot.get(&name.to_lowercase());
        let ident = row.map_or(true, |r| r.identified);
        let mut does: Vec<String> = Vec::new();
        let camp = needs::gear_kinds(std::slice::from_ref(name));
        does.extend(camp.iter().map(|k| fill(&s(&w["camp"][k.as_str()]), &[("fire_bonus", n(&nv["fire_bonus"]).to_string())])));
        let tools: Vec<String> = gear().as_object().unwrap().iter().filter(|(_, ws)| has(name, &strs(ws))).map(|(k, _)| k.clone()).collect();
        does.extend(tools.iter().map(|k| fill(&s(&w["tool"]), &[("skill", k.clone())])));
        let food = has(name, &strs(&nv["food_words"]));
        if food {
            let size = if has(name, &strs(&nv["feast_words"])) { "feast" } else if has(name, &strs(&nv["snack_words"])) { "snack" } else { "meal" };
            does.push(fill(&s(&w["food"]), &[("n", n(&nv["food_values"][size]).to_string())]));
        }
        match row {
            Some(_) if !ident => does.push(s(&w["unidentified"])),
            Some(r) => {
                does.push(fill(&s(&w["rarity"]), &[("rarity", r.rarity.clone())]));
                does.extend(shown(r, kind).iter().map(|(k, v)| fill(&s(&w["stat"]), &[("n", v.to_string()), ("stat", k.clone())])));
                if r.upgrade != 0 {
                    does.push(fill(&s(&w["upgrade"]), &[("n", r.upgrade.to_string())]));
                }
                if r.broken() {
                    does.push(s(&w["broken"]));
                } else if let Some((c, m)) = r.durability {
                    does.push(fill(&s(&w["durability"]), &[("cur", c.to_string()), ("max", m.to_string())]));
                }
                if !r.set.is_empty() {
                    does.push(fill(&s(&w["set"]), &[("set", r.set.clone())]));
                }
                does.extend(r.drawback.iter().map(|(k, v)| fill(&s(&w["minus"]), &[("n", (-v).to_string()), ("stat", k.clone())])));
                if !r.drawback_text.is_empty() {
                    does.push(fill(&s(&w["drawback"]), &[("text", r.drawback_text.clone())]));
                }
                if !r.curse.is_empty() {
                    does.push(fill(&s(&w["cursed"]), &[("breaks", r.curse.clone())]));
                }
                if r.has_effect() {
                    does.push(fill(&s(&w["use"]), &[("what", mods_text(&r.effect, "", &r.effect_text, r.lasts))]));
                }
                if r.has_side() {
                    does.push(fill(&s(&w["after"]), &[("what", mods_text(&r.side_effect, &r.addictive, &r.side_text, 0))]));
                }
            }
            None => {}
        }
        if let Some(m) = left.and_then(|l| l.get(&name.to_lowercase())) { // a boost of this consumable is running
            does.push(fill(&s(&w["active"]), &[("span", span(*m))]));
        }
        if let Some(x) = dep.get(&name.to_lowercase()) {
            does.push(fill(&s(&w["depends"]), &[("tier", s(&x["tier"])), ("stage", s(&x["stage"]))]));
        }
        let valuable = matches!(kind, "trinket" | "key")
            || row.is_some_and(|r| ident && rar().iter().position(|x| *x == r.rarity).unwrap_or(0) as i64 >= n(&d()["valuable_rarity"]))
            || has(name, &strs(&d()["valuable_words"]));
        let grp = if kind == "weapon" { "weapons" }
            else if matches!(kind, "armor" | "shield" | "outfit") { "armour" }
            else if food { "food" }
            else if !camp.is_empty() { "camp" }
            else if kind == "tool" || !tools.is_empty() { "tools" }
            else if valuable { "valuables" }
            else if has(name, &coin_words) { does.push(s(&w["coins"])); "coins" }
            else { "other" };
        by.entry(grp.into()).or_default().push(json!({
            "name": if ident { name.clone() } else { format!("unidentified {kind}") }, "qty": it.qty, "kind": kind,
            "slot": it.slot, "icon": kind, "rarity": row.filter(|_| ident).map_or(String::new(), |r| r.rarity.clone()),
            "identified": ident, "does": does}));
    }
    for (k, v) in kv(resources) {
        if let (true, Some(v)) = (coin_words.contains(&k), v) {
            by.entry("coins".into()).or_default().push(json!({"name": k, "qty": v, "kind": "misc", "slot": "pack", "icon": "misc",
                "rarity": "", "identified": true, "does": [s(&w["coins"])]}));
        }
    }
    Value::Array(groups.into_iter().filter_map(|(gk, lab)| by.remove(&gk).map(|items| json!({"group": gk, "label": lab, "items": items}))).collect())
}

pub fn bag_of(root: &Path) -> Value {
    let st = records::state_map_text(&read(root, "STATE.md"));
    let res = st.iter().find(|(k, _)| k == "resources").map(|(_, v)| v.clone()).unwrap_or_default();
    bag(&carried(root), &loot_rows(root), &res, Some(&dependencies(root)), Some(&boosts_left(root)))
}

// ---------------------------------------------------------------- CODE FACTS + guard

/// The class / titles / carried-loot lines for CODE FACTS ("" when there is nothing).
pub fn facts_lines(root: &Path) -> String {
    let f = &d()["facts"];
    let mut out = Vec::new();
    let c = class_of(root, None);
    if !c.is_null() {
        let nxt = if c["next"].is_null() { String::new() } else {
            fill(&s(&f["class_next"]), &[("name", s(&c["next"][1])), ("at", n(&c["next"][0]).to_string())])
        };
        let bonus = if n(&c["bonus"]) != 0 { fill(&s(&f["class_bonus"]), &[("n", n(&c["bonus"]).to_string())]) } else { s(&f["class_none"]) };
        out.push(fill(&s(&f["class"]), &[("archetype", s(&c["archetype"])), ("rank", s(&c["name"])), ("sessions", n(&c["sessions"]).to_string()),
            ("skills", strs(&c["skills"]).join(", ")), ("next", nxt), ("bonus", bonus)]));
    }
    let ts = titles_of(root, None);
    if !ts.is_empty() {
        let list: Vec<String> = ts.iter().map(|t| {
            let p = perk(g(t, "perk"));
            format!("{} ({})", g(t, "title"), fill(&s(&p["text"]), &[("n", n(&p["bonus"]).to_string())]))
        }).collect();
        out.push(fill(&s(&f["titles"]), &[("list", list.join("; "))]));
    }
    let lr = loot_rows(root);
    let mut parts = Vec::new();
    for it in carried(root) {
        let Some(row) = lr.get(&it.item.to_lowercase()) else { continue };
        if !row.identified { // LOOT-05: hidden from the hero; the GM still has to play its price (LOOT-08/09)
            let eb = edge_bits(row);
            let gm = if eb.is_empty() { String::new() } else { fill(&s(&f["edge_hidden"]), &[("bits", eb.join(", "))]) };
            parts.push(fill(&s(&f["hidden"]), &[("name", row.item.clone())]) + &gm);
            continue;
        }
        let mut bits = vec![row.rarity.clone()];
        bits.extend(shown(row, &it.kind).iter().map(|(k, v)| format!("+{v} {k}")));
        if row.upgrade != 0 {
            bits.push(format!("upgraded +{}", row.upgrade));
        }
        if let Some((cur, mx)) = row.durability {
            bits.push(if cur <= 0 { "broken".into() } else { format!("{cur}/{mx}") });
        }
        if !row.set.is_empty() {
            bits.push(format!("set {}", row.set));
        }
        bits.extend(edge_bits(row));
        if it.slot != "pack" {
            bits.push(format!("worn ({})", it.slot));
        }
        parts.push(format!("{} ({})", row.item, bits.join(", ")));
    }
    if !parts.is_empty() {
        out.push(fill(&s(&f["loot"]), &[("list", parts.join("; "))]));
    }
    let (act, left) = (active(root), boosts_left(root));
    if !act.is_empty() {
        let list: Vec<String> = act.iter().map(|(nm, mods)| {
            let l = left.get(&nm.to_lowercase()).map_or(String::new(), |m| fill(&s(&f["left"]), &[("span", span(*m))]));
            format!("{nm} ({}){l}", mods.iter().map(|(k, v)| mod_str(k, *v)).collect::<Vec<_>>().join(" "))
        }).collect();
        out.push(fill(&s(&f["active"]), &[("list", list.join("; "))]));
    }
    let deps: Vec<Value> = announce_deps(root).into_iter().filter(|x| n(&x["level"]) > 0).collect(); // showing a stage IS its warning
    if !deps.is_empty() {
        let list: Vec<String> = deps.iter().map(|x| {
            let pen = if n(&x["penalty"]) != 0 { format!(", -{} on every check", n(&x["penalty"])) } else { String::new() };
            fill(&s(&f["dep_item"]), &[("target", s(&x["target"])), ("tier", s(&x["tier"])), ("stage", s(&x["stage"])), ("pen", pen),
                                       ("every", n(&e()["recover_every"]).to_string())])
        }).collect();
        out.push(fill(&s(&f["dependency"]), &[("list", list.join("; "))]));
        for x in deps.iter().filter(|x| n(&x["cur"]) > STAGES.iter().position(|st| *st == s(&x["warned"])).unwrap_or(0) as i64) {
            let st = s(&x["stage"]);
            out.push(fill(&s(&f["dep_warning"]), &[("target", s(&x["target"])), ("stage", st.clone()),
                ("n", n(&e()["penalty"][st.as_str()][n(&x["level"]) as usize - 1]).to_string())]));
        }
    }
    out.join("\n")
}

/// AI change requests Records must refuse: any direct write of LOOT.md / CLASS.md / TITLES.md.
/// -> [(request json, why)] (Records' rejected format).
pub fn guard(changes: &[J]) -> Vec<(String, String)> {
    let own: Vec<String> = ["loot", "class", "titles"].iter().map(|k| file(k).to_lowercase()).collect();
    let mut out = Vec::new();
    for c in changes {
        if !matches!(c, J::Obj(_)) {
            continue;
        }
        let f = c.get("file").filter(|v| v.truthy()).map(records::py_str).unwrap_or_default().replace('\\', "/");
        let f = f.trim().trim_start_matches('/');
        if own.contains(&f.to_lowercase()) {
            out.push((records::py_dumps(c), format!("{f} is kept by code (loot): propose loot / class / titles, the app stores them")));
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    const V: &str = include_str!("../../../python/rpgtui/data/loot_vectors.json");

    fn terms(v: &Value) -> Vec<String> { strs(v) }

    #[test]
    fn loot_clamp() {
        let v: Value = serde_json::from_str(V).unwrap();
        for c in v["clamp"].as_array().unwrap() {
            let (st, ch) = clamp_stats(&c["stats"], c["rarity"].as_str().unwrap());
            assert_eq!(json!([stats_value(&st), ch]), c["want"], "{c}");
        }
        let st = vec![("archery".to_string(), 2), ("stealth".to_string(), 1)];
        assert_eq!(parse_stats(&stats_cell(&st)), st);
    }

    /// Two cursed finds proposed in one turn (one Records apply) on a LOOT.md without the table: ONE table. Twin: _two_finds.
    #[test]
    fn loot_two_finds_one_table() {
        let dir = std::env::temp_dir().join(format!("lb_loot2_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        std::fs::write(dir.join("CHARACTER.md"), "## Equipment\n| item | kind | slot | qty | note |\n|---|---|---|---|---|\n").unwrap();
        std::fs::write(dir.join("LOOT.md"),
            "# LOOT\n\n| durability | identified | item | lore | rarity | set | stats | upgrade | turn |\n|---|---|---|---|---|---|---|---|---|\n").unwrap();
        let mut ops: Vec<J> = Vec::new();
        for nm in ["Red Blade", "Grey Blade"] {
            let r = add(&dir, &json!({"name": nm, "kind": "weapon", "rarity": "rare", "stats": {"attack": 1}, "curse": "break it at the altar"}));
            ops.extend(r["ops"].as_array().unwrap().iter().map(J::from));
        }
        assert!(records::apply(&dir, &ops, &json!({})).unwrap().rejected.is_empty());
        assert_eq!(read(&dir, "LOOT.md").matches("## Double-edged").count(), 1);
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn loot_scenario() {
        let v: Value = serde_json::from_str(V).unwrap();
        let w = &v["want"];
        let dir = std::env::temp_dir().join(format!("lb_loot_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        for (name, text) in v["files"].as_object().unwrap() {
            std::fs::write(dir.join(name), text.as_str().unwrap()).unwrap();
        }
        for (i, st) in v["steps"].as_array().unwrap().iter().enumerate() {
            let a = &st["args"];
            let fname = st["fn"].as_str().unwrap();
            let got = match fname {
                "add" => add(&dir, a),
                "wear" => wear(&dir, &terms(&a["terms"]), a["n"].as_i64().unwrap_or(1)),
                "repair" => repair(&dir, a["name"].as_str().unwrap()),
                "upgrade" => upgrade(&dir, a["name"].as_str().unwrap()),
                "identify" => identify(&dir, a["name"].as_str().unwrap()),
                "set_class" => set_class(&dir, a, None),
                "add_title" => add_title(&dir, a, None),
                "ops" => json!({"ops": a["ops"]}),
                "check_bonus" => check_bonus(&dir, &terms(&a["terms"])),
                "class_of" => class_of(&dir, None),
                "bag" => bag_of(&dir),
                "facts" => json!(facts_lines(&dir)),
                "guard" => {
                    let ch: Vec<J> = a["changes"].as_array().unwrap().iter().map(J::from).collect();
                    json!(guard(&ch).into_iter().map(|(x, y)| json!([x, y])).collect::<Vec<_>>())
                }
                "use" => use_item(&dir, a["name"].as_str().unwrap()),
                "uncurse" => uncurse(&dir, a["name"].as_str().unwrap()),
                "vice" => vice(&dir, a["target"].as_str().unwrap(), &a["tier"]),
                "dependencies" => json!(dependencies(&dir)),
                "equip" => match charsheet::equip(&dir, a["item"].as_str().unwrap(), a["slot"].as_str().unwrap()) {
                    Ok(l) => json!({"line": l}),
                    Err(e) => json!({"error": e}),
                },
                "tick" => { // the clock moves (a plain folder's minute = absolute_day + world_date HH:MM)
                    let t0 = crate::core::clock::now(&dir);
                    let t1 = t0 + a["minutes"].as_i64().unwrap();
                    write_state(&dir, &[("absolute_day", (t1 / 1440).to_string()),
                                        ("world_date", format!("Day {} {:02}:{:02}", t1 / 1440, t1 % 1440 / 60, t1 % 60))]);
                    let now = crate::core::clock::now(&dir);
                    let v = needs::tick(&dir, t0, t1);
                    json!({"now": now, "hunger": v.hunger, "fatigue": v.fatigue})
                }
                "set_turn" => {
                    let t = read(&dir, "STATE.md");
                    let i = t.find("| last_turn | T").unwrap();
                    let j = t[i..].find(" |\n").unwrap() + i;
                    std::fs::write(dir.join("STATE.md"), format!("{}| last_turn | {}{}", &t[..i], a["turn"].as_str().unwrap(), &t[j..])).unwrap();
                    Value::Null
                }
                other => panic!("{other}"),
            };
            assert_eq!(got, w["steps"][i], "step {i} {fname}");
            if let Some(ops) = got.get("ops").and_then(Value::as_array).filter(|o| !o.is_empty()) {
                let ops: Vec<J> = ops.iter().map(J::from).collect();
                let rep = records::apply(&dir, &ops, &json!({})).unwrap();
                assert!(rep.rejected.is_empty(), "step {i}: {:?}", rep.rejected);
            }
        }
        for (f, t) in w["files"].as_object().unwrap() {
            assert_eq!(read(&dir, f), t.as_str().unwrap(), "{f}");
        }
        let _ = std::fs::remove_dir_all(&dir);
    }
}
