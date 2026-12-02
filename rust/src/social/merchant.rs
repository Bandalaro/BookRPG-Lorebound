//! Merchant reactions (docs/features/merchant-reactions.md). No AI: code reads the trade numbers and picks a line.
//! situation from the numbers (coins vs local prices, a pricey look = this visit's {hope}, what was bought, the
//! haggle round, a short purse, a later day's first greeting voiced from the remembered impression); personality from
//! the merchant's name, then its NPCS card words, else shrewdness, else a seed (stored once); the faction standing
//! band sets the tone and the {hero} address; seed = fnv("merchant|day|situation|n"), never the same line twice in a
//! row per merchant + situation. Data: python/rpgtui/data/merchant_lines.json + merchant_react.json.
//! Twin: python rpgtui/social/merchant.py (vectors data/merchant_react_vectors.json).
use crate::games::boardgames::fnv;
use crate::social::trade;
use rusqlite::{params, OptionalExtension};
use serde_json::{json, Value};
use std::path::Path;
use std::sync::OnceLock;

pub(crate) fn r() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/merchant_react.json")).expect("merchant_react.json"))
}

fn lines() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| {
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/merchant_lines.json")).expect("merchant_lines.json");
        v["personalities"].clone()
    })
}

const SCHEMA: [&str; 2] = [
    "CREATE TABLE IF NOT EXISTS merchant_mood (merchant TEXT PRIMARY KEY, persona TEXT, n INTEGER, seen INTEGER, hope TEXT, hope_price INTEGER, hope_day INTEGER, last_sit TEXT, last_day INTEGER, last_ware TEXT)",
    "CREATE TABLE IF NOT EXISTS merchant_line (merchant TEXT, situation TEXT, idx INTEGER, PRIMARY KEY (merchant, situation))",
];

fn n(k: &str) -> i64 { r()[k].as_i64().unwrap_or(0) }
fn s(k: &str) -> String { r()[k].as_str().unwrap_or("").to_string() }
fn strs(v: &Value) -> Vec<&str> { v.as_array().into_iter().flatten().filter_map(Value::as_str).collect() }
fn has(v: &Value, x: &str) -> bool { strs(v).contains(&x) }

// ---------------------------------------------------------------- pure parts (the vectors pin these)

fn words(text: &str) -> Vec<String> {
    text.to_lowercase().split(|c: char| !(c.is_ascii_lowercase() || c.is_ascii_digit())).filter(|w| !w.is_empty()).map(String::from).collect()
}

/// The merchant's own name first, then its card's words (cue table); else shrewd = sly; else a seed.
pub fn personality(mid: &str, name: &str, card: &str, rank: i64) -> String {
    let ps = strs(&r()["personalities"]);
    for text in [name, card] {
        let ws = words(text);
        if let Some(p) = ps.iter().find(|p| ws.iter().any(|w| has(&r()["cues"][**p], w))) {
            return p.to_string();
        }
    }
    if rank >= n("sly_rank") {
        return "sly".into();
    }
    ps[fnv(mid) as usize % ps.len()].to_string()
}

/// The situation from the numbers (x: kind + what that kind needs). None = no reaction (a plain browse).
pub fn situation(x: &Value) -> Option<String> {
    let (u, i) = (&r()["units"], |k: &str| x[k].as_i64().unwrap_or(0));
    let pct = |k: &str| n(k);
    let sit = match x["kind"].as_str().unwrap_or("") {
        "greet" => {
            if x["remembered"].as_bool().unwrap_or(false) {
                "return_visit"
            } else if let Some(c) = x["coins"].as_i64() {
                let unit = i("unit");
                if c >= u["rich"].as_i64().unwrap_or(0) * unit { "greet_rich" } else if c < u["poor"].as_i64().unwrap_or(0) * unit { "greet_poor" } else { "greet" }
            } else {
                "greet"
            }
        }
        "browse" => if x["pricey"].as_bool().unwrap_or(false) { "browse_expensive" } else { return None },
        "sell" => "sell", // ui-merchant-skilltree-design.md: the hero sells to the merchant (trade::sell)
        "buy" => {
            let (total, purse, hope) = (i("total"), x["purse"].as_i64(), x["hope_price"].as_i64());
            if i("qty") >= n("bulk_qty") {
                "bulk"
            } else if has(&r()["big_grades"], x["grade"].as_str().unwrap_or("")) || purse.is_some_and(|p| p > 0 && total * 100 >= p * pct("big_purse_pct")) {
                "big_buy"
            } else if hope.is_some_and(|h| h > 0 && total * 100 <= h * pct("cheap_pct")) {
                "cheap_after_hope"
            } else {
                "buy"
            }
        }
        "haggle" => {
            if x["soured"].as_bool().unwrap_or(false) {
                "haggle_soured"
            } else if i("new") < i("old") {
                if (i("asking") - i("new")) * 100 >= i("asking") * pct("big_win_pct") { "haggle_big_win" } else { "haggle_win" }
            } else {
                "haggle_hold"
            }
        }
        "cant_afford" => "cant_afford",
        _ => return None,
    };
    Some(sit.into())
}

/// Seeded index into a pool of `size`; never `last` again when there is another line.
pub fn pick(key: &str, size: usize, last: i64) -> usize {
    let i = fnv(key) as usize % size;
    if i as i64 == last && size > 1 { (i + 1) % size } else { i }
}

/// Fill the placeholders ({hero} by standing band), capitalise, add the band's tone.
pub fn render(key: &str, name: &str, sit: &str, persona: &str, band: &str, line: &str, vals: &[(&str, String)]) -> Value {
    let addr = strs(&r()["address"][band]);
    let hero = addr[fnv(&format!("{key}|hero")) as usize % addr.len()].to_string();
    let mut line = line.to_string();
    for (k, x) in vals.iter().cloned().chain([("hero", hero), ("name", name.to_string())]) {
        line = line.replace(&format!("{{{k}}}"), &x);
    }
    let mut cs = line.chars();
    let line = cs.next().map_or(String::new(), |c| c.to_uppercase().collect::<String>() + cs.as_str());
    let tones = r()["tones"][band].as_array().cloned().unwrap_or_default();
    let tone = &tones[fnv(&format!("{key}|tone")) as usize % tones.len()];
    let pre = tone[0].as_str().unwrap_or("");
    let post = if has(&r()["no_post"], sit) { "" } else { tone[1].as_str().unwrap_or("") };
    let speech = s("speech").replace("{pre}", pre).replace("{line}", &line).replace("{post}", post);
    let text = s("text").replace("{name}", name).replace("{speech}", &speech);
    let mut fact = s("fact");
    for (k, x) in [("name", name.to_string()), ("personality", persona.into()), ("band", band.into()), ("situation", sit.replace('_', " ")), ("speech", speech.clone())] {
        fact = fact.replace(&format!("{{{k}}}"), &x);
    }
    json!({"situation": sit, "personality": persona, "band": band, "line": line, "speech": speech, "text": text,
        "note": s("note").replace("{text}", &text), "fact": fact})
}

// ---------------------------------------------------------------- the save

#[derive(Default)]
pub(crate) struct Mood { pub(crate) persona: Option<String>, pub(crate) n: i64, pub(crate) seen: Option<i64>, pub(crate) hope: String, pub(crate) hope_price: i64, pub(crate) hope_day: Option<i64>, pub(crate) last_sit: String, pub(crate) last_day: Option<i64>, pub(crate) last_ware: String }

pub(crate) fn mood(c: &rusqlite::Connection, mid: &str) -> Mood {
    c.query_row("SELECT persona, n, seen, hope, hope_price, hope_day, last_sit, last_day, last_ware FROM merchant_mood WHERE merchant=?1", [mid], |q| {
        Ok(Mood { persona: q.get(0)?, n: q.get::<_, Option<i64>>(1)?.unwrap_or(0), seen: q.get(2)?, hope: q.get::<_, Option<String>>(3)?.unwrap_or_default(),
            hope_price: q.get::<_, Option<i64>>(4)?.unwrap_or(0), hope_day: q.get(5)?, last_sit: q.get::<_, Option<String>>(6)?.unwrap_or_default(),
            last_day: q.get(7)?, last_ware: q.get::<_, Option<String>>(8)?.unwrap_or_default() })
    }).optional().ok().flatten().unwrap_or_default()
}

/// One merchant moment. ev = {kind: greet | browse | buy | haggle | cant_afford, ware?, qty?, total?, old?, new?,
/// soured?}. -> {merchant, name, situation, personality, band, recall, index, line, speech, text, note, fact} or Null
/// (no merchant / a plain browse). Writes the merchant's mood (inside the caller's transaction, if any).
pub fn react(root: &Path, mid: &str, ev: &Value, now: Option<i64>) -> Value {
    let Some(save) = trade::db(root) else { return Value::Null };
    for q in SCHEMA {
        let _ = save.con().execute(q, []);
    }
    let Some(m) = trade::merchant(&save, mid) else { return Value::Null };
    let day = trade::day(root, now);
    let (key, coins) = trade::coins(&trade::state(root));
    let unit = trade::base(&save, &m.place, "food", 0);
    let mut mo = mood(&save.con(), mid);
    let persona = mo.persona.clone().unwrap_or_else(|| {
        let card = crate::social::crew::cards(root).into_iter().find(|(k, _)| k == mid).map(|(_, v)| v).unwrap_or_default();
        personality(mid, &m.name, &card, m.rank)
    });
    let kind = ev["kind"].as_str().unwrap_or("");
    let ware = ev["ware"].as_str().unwrap_or("").to_string();
    let w = if ware.is_empty() { None } else {
        trade::stock(root, mid, now).into_iter().find(|x| x["name"].as_str().unwrap_or("").to_lowercase() == ware.to_lowercase())
    };
    let wi = |k: &str| w.as_ref().and_then(|w| w[k].as_i64()).unwrap_or(0);
    let grade = w.as_ref().and_then(|w| w["grade"].as_str()).unwrap_or("").to_string();
    let pricey = w.is_some() && (has(&r()["big_grades"], &grade) || wi("price") >= r()["units"]["pricey"].as_i64().unwrap_or(0) * unit);
    let hope_ok = mo.hope_day == Some(day) && !mo.hope.is_empty() && mo.hope.to_lowercase() != ware.to_lowercase();
    let (qty, total) = (ev["qty"].as_i64().unwrap_or(1), ev["total"].as_i64().unwrap_or(0));
    let sit = situation(&json!({"kind": kind, "coins": coins, "unit": unit, "pricey": pricey,
        "remembered": mo.seen.is_some_and(|x| x < day), "qty": qty, "total": total, "grade": grade, "purse": coins,
        "hope_price": if hope_ok { Some(mo.hope_price) } else { None }, "asking": wi("price"),
        "old": ev["old"].as_i64().unwrap_or(0), "new": ev["new"].as_i64().unwrap_or(0), "soured": ev["soured"].as_bool().unwrap_or(false)}));
    let wname = w.as_ref().and_then(|w| w["name"].as_str()).map_or(ware.clone(), String::from);
    if matches!(kind, "browse" | "haggle") && pricey { // the expensive look this visit (cheap_after_hope's {hope})
        mo.hope = wname.clone();
        mo.hope_price = wi("price");
        mo.hope_day = Some(day);
    }
    let mut out = Value::Null;
    if let Some(sit) = sit {
        let recall = if sit == "return_visit" && r()["memory"].get(&mo.last_sit).is_some() { mo.last_sit.clone() } else { String::new() };
        let (pool, lkey) = if recall.is_empty() { (strs(&lines()[&persona][&sit]), sit.clone()) } else { (strs(&r()["memory"][&recall]), format!("mem:{recall}")) };
        let last: i64 = save.con().query_row("SELECT idx FROM merchant_line WHERE merchant=?1 AND situation=?2", [mid, &lkey], |q| q.get(0)).unwrap_or(-1);
        let seed = format!("{mid}|{day}|{sit}|{}", mo.n);
        let i = pick(&seed, pool.len(), last);
        let band = r()["bands"][trade::standing(root, &m.faction).1].as_str().unwrap_or("plain").to_string();
        // appearance-dress.md: the merchant's first look at the hero shifts the tone a band
        let (band, look) = crate::social::appearance::merchant_band(&band, mid, root);
        let coin = if key.is_empty() { trade::coin_name(&save) } else { key.clone() };
        let vals = [("ware", if recall.is_empty() { wname.clone() } else { mo.last_ware.clone() }), ("coin", coin), ("total", total.to_string()),
            ("qty", qty.to_string()), ("hope", if hope_ok { mo.hope.clone() } else { String::new() })];
        let mut o = render(&seed, &m.name, &sit, &persona, &band, pool[i], &vals);
        o["fact"] = json!(format!("{}{look}", o["fact"].as_str().unwrap_or("")));
        o["merchant"] = json!(mid);
        o["name"] = json!(m.name);
        o["recall"] = json!(recall);
        o["index"] = json!(i);
        out = o;
        let _ = save.con().execute("INSERT OR REPLACE INTO merchant_line(merchant, situation, idx) VALUES (?1,?2,?3)", params![mid, lkey, i as i64]);
        mo.n += 1;
        mo.seen = Some(day);
        if has(&r()["impress"], &sit) {
            mo.last_sit = sit.clone();
            mo.last_day = Some(day);
            mo.last_ware = wname.clone();
        }
        if kind == "buy" {
            mo.hope = String::new();
            mo.hope_price = 0;
            mo.hope_day = None;
        }
    }
    let _ = save.con().execute("INSERT OR REPLACE INTO merchant_mood(merchant, persona, n, seen, hope, hope_price, hope_day, last_sit, last_day, last_ware) VALUES (?1,?2,?3,?4,?5,?6,?7,?8,?9,?10)",
        params![mid, persona, mo.n, mo.seen, mo.hope, mo.hope_price, mo.hope_day, mo.last_sit, mo.last_day, mo.last_ware]);
    out
}

// ---------------------------------------------------------------- tests (parity with merchant.py)

#[cfg(test)]
mod tests {
    use super::*;
    const V: &str = include_str!("../../../python/rpgtui/data/merchant_react_vectors.json");
    const T: &str = include_str!("../../../python/rpgtui/data/trade_vectors.json");

    #[test]
    fn merchant_vectors() {
        let v: Value = serde_json::from_str(V).unwrap();
        for c in v["personality"].as_array().unwrap() {
            let a = &c[0];
            assert_eq!(personality(a[0].as_str().unwrap(), a[1].as_str().unwrap(), a[2].as_str().unwrap(), a[3].as_i64().unwrap()), c[1].as_str().unwrap(), "{c}");
        }
        for c in v["situation"].as_array().unwrap() {
            assert_eq!(json!(situation(&c[0])), c[1], "{c}");
        }
        for c in v["pick"].as_array().unwrap() {
            let a = &c[0];
            assert_eq!(pick(a[0].as_str().unwrap(), a[1].as_u64().unwrap() as usize, a[2].as_i64().unwrap()) as u64, c[1].as_u64().unwrap(), "{c}");
        }
    }

    #[test]
    fn merchant_scenario() {
        let (v, tv): (Value, Value) = (serde_json::from_str(V).unwrap(), serde_json::from_str(T).unwrap());
        let sc = &tv["scenario"];
        let t = sc["now"].as_i64().unwrap();
        let dir = std::env::temp_dir().join(format!("lb_merchant_{}", std::process::id())).join("vale");
        let _ = std::fs::remove_dir_all(&dir);
        let save = crate::core::store::Save::open(&dir).unwrap();
        assert!(crate::world::world::store_world(&save, &tv["world"], None).unwrap().is_empty());
        for (name, text) in sc["files"].as_object().unwrap() {
            crate::core::store::write(&dir.join(name), text.as_str().unwrap()).unwrap();
        }
        crate::core::store::write(&dir.join("NPCS.md"), v["npcs"].as_str().unwrap()).unwrap();
        for m in sc["merchants"].as_array().unwrap() {
            assert!(trade::add_merchant(&dir, m, Some(t)).is_empty());
        }
        let mut got = vec![];
        for st in v["steps"].as_array().unwrap() {
            let at = t + st[0].as_i64().unwrap();
            if let Some(res) = st[3].as_str() { // the hero's purse for this step
                let p = dir.join("STATE.md");
                let txt = crate::core::store::read_to_string(&p).unwrap();
                let txt: String = txt.split('\n').map(|l| if l.starts_with("| resources |") { format!("| resources | {res} |") } else { l.to_string() }).collect::<Vec<_>>().join("\n");
                crate::core::store::write(&p, &txt).unwrap();
            }
            let ev = &st[2];
            if ev["kind"] == "shift" {
                trade::shift(&dir, ev["faction"].as_str().unwrap(), ev["reaction"].as_str().unwrap(), Some(at));
                continue;
            }
            got.push(react(&dir, st[1].as_str().unwrap(), ev, Some(at)));
        }
        for (k, (g, w)) in got.iter().zip(v["want"].as_array().unwrap()).enumerate() {
            assert_eq!(g, w, "step {k}");
        }
        assert_eq!(got.len(), v["want"].as_array().unwrap().len());
        // the real /buy path (python: test_phase3): the merchant's line follows the trade note; a short purse is an
        // error carrying the merchant's word
        let note = crate::core::engine::code_command(&dir, "/buy", "Bread 2", "").unwrap();
        assert!(note.starts_with("[trade] ") && note.contains("\n[merchant] Hilda Marr: "), "{note}");
        let err = crate::core::engine::code_command(&dir, "/buy", "Silk Scarf", "").unwrap_err();
        assert!(err.contains("not enough") && err.contains("\nHilda Marr: "), "{err}");
        save.close();
        drop(save);
        crate::core::store::rm_tree(dir.parent().unwrap());
    }
}
