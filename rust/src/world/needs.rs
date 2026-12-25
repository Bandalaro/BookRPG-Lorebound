//! Needs + rest (docs/features/needs-rest.md, Phase 2b). Hunger and fatigue are STATE.md tracks (`hunger=42/100`,
//! 0 = fed / rested) that code decays over the code clock, so the HUD shows them and they round-trip in the .md. The
//! difficulty dial picks what they cost (roll penalties, passing out, starvation harm); a stage only costs anything
//! once CODE FACTS showed it to the AI on an earlier turn (STATE `needs_seen`). Rest = place + gear + watch: quality,
//! recovery, a seeded night roll, inn prices from the world tables. Tuning + text: python/rpgtui/data/needs.json.
//! Twin: python rpgtui/world/needs.py (vectors data/needs_vectors.json). Results that python returns as dicts are JSON
//! values here, so the vectors compare one to one.
#![allow(dead_code)] // the orchestrator wires the callers (engine / main)
use serde::Serialize;
use serde_json::{json, Value};
use std::path::Path;
use std::sync::OnceLock;

fn d() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/needs.json")).expect("needs.json"))
}

pub const NEEDS: [&str; 2] = ["hunger", "fatigue"];
const TOP: i64 = 3; // the last stage index (starving / exhausted)

fn scale() -> i64 { d()["scale"].as_i64().unwrap_or(100) }
fn n(k: &str) -> i64 { d()[k].as_i64().unwrap_or(0) }
fn s(k: &str) -> String { d()[k].as_str().unwrap_or("").to_string() }
fn strs(v: &Value) -> Vec<String> { v.as_array().into_iter().flatten().filter_map(|x| x.as_str().map(String::from)).collect() }

// ---------------------------------------------------------------- small helpers

fn read(root: &Path, name: &str) -> String {
    crate::core::store::read_to_string(&root.join(name)).unwrap_or_default()
}

fn has_state(root: &Path) -> bool { crate::core::store::is_file(&root.join("STATE.md")) }

pub(crate) fn st(root: &Path) -> Vec<(String, String)> {
    if has_state(root) { crate::core::records::state_map_text(&read(root, "STATE.md")) } else { vec![] }
}

fn get<'a>(m: &'a [(String, String)], k: &str) -> &'a str {
    m.iter().find(|(x, _)| x == k).map(|(_, v)| v.as_str()).unwrap_or("")
}

/// First `-?\d+` in the text (python `_int`).
fn int_of(s: &str) -> Option<i64> {
    let b = s.as_bytes();
    let i = b.iter().position(|c| c.is_ascii_digit())?;
    let j = b[i..].iter().position(|c| !c.is_ascii_digit()).map_or(b.len(), |k| i + k);
    let v: i64 = s[i..j].parse().ok()?;
    Some(if i > 0 && b[i - 1] == b'-' { -v } else { v })
}

fn fill(t: &str, v: &[(&str, String)]) -> String {
    v.iter().fold(t.to_string(), |acc, (k, x)| acc.replace(&format!("{{{k}}}"), x))
}

/// Any word / phrase of `words` in text, on whole lowercase ASCII-alnum tokens.
fn has(text: &str, words: &[String]) -> bool {
    let low = text.to_lowercase();
    // a hyphen compound is one token (live 12-16: "rice-paper manual" is no rice); python needs._has
    let toks: Vec<&str> = low.split(|c: char| !(c.is_ascii_alphanumeric() || c == '-')).map(|t| t.trim_matches('-'))
        .filter(|t| !t.is_empty()).collect();
    let t = format!(" {} ", toks.join(" "));
    words.iter().any(|w| t.contains(&format!(" {w} ")))
}

/// A tracks / resources value -> its `,` parts before the first `;`, and the `;...` tail kept as is.
fn parts(value: &str) -> (Vec<String>, String) {
    let (head, tail) = match value.find(';') { Some(i) => (&value[..i], &value[i..]), None => (value, "") };
    (head.split(',').map(|p| p.trim().to_string()).filter(|p| !p.is_empty()).collect(), tail.to_string())
}

fn kv(value: &str) -> Vec<(String, Option<i64>)> {
    parts(value).0.iter().map(|p| {
        let (k, v) = p.split_once('=').unwrap_or((p, ""));
        (k.trim().to_lowercase(), if v.trim().is_empty() { None } else { int_of(v.split('/').next().unwrap_or("")) })
    }).collect()
}

// ---------------------------------------------------------------- values + decay

#[derive(Serialize, Clone, Copy, Debug, PartialEq, Default)]
pub struct Vals { pub hunger: i64, pub fatigue: i64 }

impl Vals {
    pub fn get(&self, k: &str) -> i64 { if k == "hunger" { self.hunger } else { self.fatigue } }
    fn set(&mut self, k: &str, v: i64) { if k == "hunger" { self.hunger = v } else { self.fatigue = v } }
}

fn stages(need: &str) -> &'static Vec<Value> {
    d()["needs"][need]["stages"].as_array().expect("stages")
}

pub fn stage(need: &str, v: i64) -> i64 {
    stages(need).iter().enumerate().filter(|(_, x)| v >= x[0].as_i64().unwrap_or(0)).map(|(i, _)| i as i64).max().unwrap_or(0)
}

pub fn stage_name(need: &str, v: i64) -> String {
    stages(need)[stage(need, v) as usize][1].as_str().unwrap_or("").to_string()
}

/// full_hours (skillfx modifiers on needs.needs.<need>.full_hours with a root) in minutes.
fn full_min(need: &str, root: Option<&Path>) -> i64 {
    let b = d()["needs"][need]["full_hours"].as_i64().unwrap_or(1);
    root.map_or(b, |r| crate::power::skillfx::vali(r, &format!("needs.needs.{need}.full_hours"), b, None)).max(1) * 60
}

fn units(need: &str, t: i64, root: Option<&Path>) -> i64 { scale() * t.max(0) / full_min(need, root) }

/// Values after the clock ran t0 -> t1 (absolute minutes). Floor of the absolute minute: telescopes.
pub fn decay(vals: Vals, t0: i64, t1: i64, needs: &[&str], root: Option<&Path>) -> Vals {
    let mut out = vals;
    if t1 > t0 {
        for k in needs {
            out.set(k, (out.get(k) + units(k, t1, root) - units(k, t0, root)).min(scale()));
        }
    }
    out
}

/// {hunger, fatigue} from STATE tracks (missing = 0).
pub fn values(root: &Path) -> Vals {
    let got = kv(get(&st(root), "tracks"));
    let mut v = Vals::default();
    for k in NEEDS {
        let x = got.iter().find(|(n, _)| n == k).and_then(|(_, x)| *x).unwrap_or(0);
        v.set(k, x.clamp(0, scale()));
    }
    v
}

type Seen = [(i64, i64, i64); 2];

fn write(root: &Path, vals: Option<Vals>, seen: Option<Seen>) {
    if !has_state(root) {
        return;
    }
    let mut text = read(root, "STATE.md");
    let m = crate::core::records::state_map_text(&text);
    if let Some(v) = vals {
        let (mut ps, tail) = parts(get(&m, "tracks"));
        for k in NEEDS {
            let cell = format!("{k}={}/{}", v.get(k), scale());
            match ps.iter().position(|p| p.split('=').next().unwrap_or("").trim().to_lowercase() == k) {
                Some(i) => ps[i] = cell,
                None => ps.push(cell),
            }
        }
        text = crate::core::tools::patch_row(&text, "tracks", &(ps.join(", ") + &tail));
    }
    if let Some(sn) = seen {
        let cells: Vec<String> = NEEDS.iter().zip(sn.iter()).map(|(k, (a, t, p))| format!("{k}={a}@{t}/{p}")).collect();
        text = crate::core::tools::patch_row(&text, "needs_seen", &cells.join(", "));
    }
    let _ = crate::core::store::write_atomic(&root.join("STATE.md"), text);
}

/// Moves hunger / fatigue by `delta` (clamped 0..scale) and stores them (double-edged-items.md: /use). Twin: loot.py use.
pub fn shift(root: &Path, delta: [i64; 2]) {
    if !has_state(root) {
        return;
    }
    let v = values(root);
    write(root, Some(Vals { hunger: (v.hunger + delta[0]).clamp(0, scale()), fatigue: (v.fatigue + delta[1]).clamp(0, scale()) }), None);
}

/// Decay both needs over (t0, t1] and store them. Call after the turn's clock advance.
pub fn tick(root: &Path, t0: i64, t1: i64) -> Vals {
    tick_pct(root, t0, t1, 100)
}

/// tick at pct % of the rise (floor): the fasting cultivator's seclusion (ascend.rs). Twin: python tick(..., pct).
pub fn tick_pct(root: &Path, t0: i64, t1: i64, pct: i64) -> Vals {
    let old = values(root);
    let mut new = decay(old, t0, t1, &NEEDS, Some(root));
    if pct != 100 {
        for k in NEEDS {
            new.set(k, old.get(k) + (new.get(k) - old.get(k)) * pct.max(0) / 100);
        }
    }
    let present = kv(get(&st(root), "tracks"));
    if new != old || !NEEDS.iter().all(|k| present.iter().any(|(n, _)| n == k)) {
        write(root, Some(new), None);
    }
    grime_tick(root, t0, t1); // appearance-dress.md: dirt rises with the hours, kept apart from hunger / fatigue
    crate::items::loot::settle(root, t1); // double-edged-items.md: a used consumable's boost ends at its duration, its side effect lands
    new
}

// ---------------------------------------------------------------- grime (appearance-dress.md)

/// The hero's grime 0..scale (STATE tracks `grime=N/100`; missing = 0). Twin: python needs.grime.
pub fn grime(root: &Path) -> i64 {
    kv(get(&st(root), "tracks")).into_iter().rev().find(|(k, _)| k == "grime").and_then(|(_, v)| v).unwrap_or(0).clamp(0, scale())
}

pub fn grime_stage(v: i64) -> usize {
    d()["grime"]["stages"].as_array().into_iter().flatten().enumerate()
        .filter(|(_, x)| v >= x[0].as_i64().unwrap_or(0)).map(|(i, _)| i).max().unwrap_or(0)
}

pub fn grime_word(stage: usize) -> String {
    d()["grime"]["stages"][stage][1].as_str().unwrap_or("").to_string()
}

/// Store grime; a clean hero with no grime cell gets none (old saves stay as they are).
fn grime_set(root: &Path, v: i64) {
    let (mut ps, tail) = parts(get(&st(root), "tracks"));
    let i = ps.iter().position(|p| p.split('=').next().unwrap_or("").trim().to_lowercase() == "grime");
    let cell = format!("grime={v}/{}", scale());
    match i {
        None if v == 0 => return,
        None => ps.push(cell),
        Some(i) if ps[i] == cell => return,
        Some(i) => ps[i] = cell,
    }
    let text = crate::core::tools::patch_row(&read(root, "STATE.md"), "tracks", &(ps.join(", ") + &tail));
    let _ = crate::core::store::write_atomic(&root.join("STATE.md"), text);
}

/// Grime rises over (t0, t1] at the rate of where the hero is (floor of the absolute minute: telescopes).
pub fn grime_tick(root: &Path, t0: i64, t1: i64) -> i64 {
    if t1 <= t0 || !has_state(root) {
        return grime(root);
    }
    let r = d()["grime"]["per_hour"][rest_place(&place_text(root, &st(root)))].as_i64().unwrap_or(0);
    let v = (grime(root) + r * t1 / 60 - r * t0 / 60).min(scale());
    grime_set(root, v);
    v
}

pub const GUARD_WHY: &str = "hunger / fatigue are kept by code (the clock, /eat, /sleep)";

/// AI change requests that would move a need (code-owned): a stat op on hunger / fatigue, a STATE needs_seen edit, or
/// a STATE tracks rewrite that changes a need's value. -> [(request json, why)] (Records' rejected format). Twin:
/// python needs.guard (phase6-update-audit.md #4).
pub fn guard(changes: &[crate::core::records::J], root: &Path) -> Vec<(String, String)> {
    use crate::core::records::{py_dumps, py_str, J};
    let cur = values(root);
    let gs = |c: &J, k: &str| c.get(k).filter(|v| v.truthy()).map(py_str).unwrap_or_default();
    changes.iter().filter(|c| matches!(c, J::Obj(_))).filter(|c| {
        let (op, key) = (gs(c, "op"), gs(c, "key").trim().to_lowercase());
        let state = gs(c, "file").replace('\\', "/").rsplit('/').next() == Some("STATE.md");
        let moved = key == "tracks" && kv(&gs(c, "value")).iter()
            .any(|(n, v)| NEEDS.contains(&n.as_str()) && v.is_some_and(|v| v.clamp(0, scale()) != cur.get(n)));
        (op == "stat" && NEEDS.contains(&key.as_str())) || (op == "field" && state && (key == "needs_seen" || key == "stash" || moved))
    }).map(|c| (py_dumps(c), GUARD_WHY.to_string())).collect()
}

/// The most money the AI's own requests may add in one turn (quests, sales, arena and table games are paid by code):
/// one day's keep, or with a hero success this turn the top of the hero rank's quest band (a tenth of the purse when
/// that is more). Over it, every request that adds money is refused; after a success code pays the limit instead.
/// -> (refused, coins to pay). back = coins the hero is fetching from their own hiding place (stash). Twin: python
/// needs.gain_guard.
pub fn gain_guard_back(changes: &[crate::core::records::J], root: &Path, rolls: &[Value], back: i64) -> (Vec<(String, String)>, i64) {
    use crate::core::records::{py_dumps, py_str, J};
    use crate::world::quests;
    let m = st(root);
    let (key, had) = coins(&m);
    let t = quests::tmpl(root);
    let key = if key.is_empty() { t["coin"].as_str().unwrap_or("").to_string() } else { key };
    let have = had.unwrap_or(0);
    let now = kv(get(&m, "resources")); // a purse may hold more than one coin
    let had_of = |w: &str| now.iter().rev().find(|(k, _)| k == w).and_then(|x| x.1).unwrap_or(0);
    let words = strs(&d()["money_words"]);
    let money = |w: &str| w == key || words.iter().any(|x| x == w);
    let gs = |c: &J, k: &str| c.get(k).filter(|v| v.truthy()).map(py_str).unwrap_or_default();
    let num = |v: String| v.trim().parse::<f64>().ok().filter(|f| !f.is_nan()).map_or(0, |f| f.clamp(-1e15, 1e15) as i64);
    let (mut adds, mut stat, mut line) = (Vec::<&J>::new(), 0i64, 0i64);
    for c in changes {
        let (op, k) = (gs(c, "op"), gs(c, "key").trim().to_lowercase());
        if op == "stat" && money(&k) {
            let delta = gs(c, "delta");
            let n = if delta.is_empty() { num(gs(c, "set")) - had_of(&k) } else { num(delta) };
            if n > 0 {
                adds.push(c);
                stat += n;
            }
            continue;
        }
        let sub = |a: &str, b: &str| c.get(a).and_then(|x| x.get(b)).map(py_str);
        let text = if op == "field" && k == "resources" { c.get("value").map(py_str) }
            else if op == "row" && [sub("match", "field"), sub("values", "field")].iter().any(|x| x.as_deref() == Some("resources")) {
                sub("values", "value")
            } else { None };
        let file = gs(c, "file").replace('\\', "/");
        if let Some(text) = text.filter(|_| file.is_empty() || file.rsplit('/').next() == Some("STATE.md")) {
            let n = kv(&text).into_iter().filter(|(w, _)| money(w)).map(|(w, x)| x.unwrap_or(0) - had_of(&w)).max().unwrap_or(0);
            if n > 0 {
                adds.push(c);
                line = line.max(n);
            }
        }
    }
    if new_items(changes, root).is_empty() { // money dug up and hidden again in one turn is no income (goods paid with it are)
        stat -= changes.iter().map(|c| spend(c, &key)).sum::<i64>();
    }
    let won = won(rolls).next().is_some();
    let keep = quests::day_keep(&t);
    let top = if won {
        quests::band(keep, quests::hero_rank(root), 100, crate::world::difficulty::read(root), Some(root))[1].max(have.div_euclid(10))
    } else { keep };
    let (sum, top) = (stat.max(line), top.max(back));
    if sum <= top {
        return (vec![], 0);
    }
    let why = format!("too much money at once: {sum} {key}, at most {top} this turn");
    (adds.into_iter().map(|c| (py_dumps(c), why.clone())).collect(), if won { top } else { 0 })
}

/// Coins an AI stat request takes from the purse (0: not a spend). Twin: python needs._spend.
fn spend(c: &crate::core::records::J, key: &str) -> i64 {
    let gs = |k: &str| c.get(k).filter(|v| v.truthy()).map(crate::core::records::py_str).unwrap_or_default();
    if key.is_empty() || gs("op") != "stat" || gs("key").trim().to_lowercase() != key {
        return 0;
    }
    let d = gs("delta").trim().parse::<f64>().ok().filter(|f| f.is_finite()).unwrap_or(0.0).clamp(-1e15, 1e15);
    if d < 0.0 { (-d) as i64 } else { 0 }
}

/// The hero's coin sent as an item ({"op":"item","name":"taels","qty":-50}) is a purse change: refused as an item, fifty
/// hidden taels stayed in the purse (12-25). So is a stat change to "resources" / "purse": it was dropped, and the
/// sold rations were gone for nothing. Twin: python needs.money_items.
pub fn money_items(changes: Vec<crate::core::records::J>, root: &Path) -> Vec<crate::core::records::J> {
    use crate::core::records::{py_str, J};
    let m = st(root);
    let key = coins(&m).0;
    let own = kv(get(&m, "resources"));
    let purse = |p: &str| p == key || ["resources", "resource", "purse", "money"].contains(&p)
        || ["coins", "coin", "cash"].contains(&p) && !own.iter().any(|(k, _)| k == p); // "coins" in a dollar world
    changes.into_iter().map(|c| {
        let gs = |k: &str| c.get(k).filter(|v| v.truthy()).map(py_str).unwrap_or_default();
        if !key.is_empty() && gs("op") == "stat" && {
            let k = gs("key").trim().to_lowercase(); // also "resources.taels"
            k.strip_prefix("state.").unwrap_or(&k).split(['.', '/', ':']).all(&purse)
        } {
            let mut o = if let J::Obj(o) = c { o } else { Vec::new() };
            crate::core::records::put(&mut o, "key", J::Str(key.clone()));
            return J::Obj(o);
        }
        if key.is_empty() || !["item", "loot"].contains(&gs("op").as_str()) || gs("name").trim().to_lowercase() != key {
            return c;
        }
        let n = match c.get("qty") { None | Some(J::Null) => Some(1.0), Some(v) => py_str(v).trim().parse::<f64>().ok().filter(|f| f.is_finite()) };
        match n { Some(n) => J::from(&serde_json::json!({"op": "stat", "key": key, "delta": n as i64, "why": gs("why")})), None => c }
    }).collect()
}

/// The largest money amount a text names (0 = none): a number or hundred / thousand / million up to two words before a
/// coin word, or after "$". ponytail: "ten thousand" counts as 1000, enough to be over a small purse. Twin: python.
fn big_sum(text: &str, key: &str) -> i64 {
    let words = strs(&d()["money_words"]);
    let low = text.to_lowercase().replace(',', "").replace('$', " usd ");
    let t: Vec<&str> = low.split(|c: char| !c.is_alphanumeric()).filter(|w| !w.is_empty()).collect();
    let val = |w: &str| match w {
        "hundred" => 100,
        "thousand" => 1000,
        "million" => 1_000_000,
        _ if w.len() < 16 && w.bytes().all(|b| b.is_ascii_digit()) => w.parse().unwrap_or(0),
        _ => 0,
    };
    let coin = |x: &str| !key.is_empty() && (x == key || x == key.trim_end_matches('s')) || words.iter().any(|w| *w == x);
    (0..t.len()).flat_map(|i| if coin(t[i]) { &t[i.saturating_sub(2)..i] } else if t[i] == "usd" { &t[i + 1..(i + 2).min(t.len())] } else { &t[..0] })
        .map(|w| val(w)).max().unwrap_or(0)
}

/// The JOURNAL / KNOWLEDGE lines a change list saves -> (request, its text). Twin: python needs._hero_lines.
fn hero_lines(changes: &[crate::core::records::J]) -> Vec<(&crate::core::records::J, String)> {
    use crate::core::records::{py_str, J};
    let gs = |c: &J, k: &str| c.get(k).filter(|v| v.truthy()).map(py_str).unwrap_or_default();
    changes.iter().filter(|c| ["append", "row"].contains(&gs(c, "op").as_str())
        && ["JOURNAL.md", "KNOWLEDGE.md"].contains(&gs(c, "file").replace('\\', "/").rsplit('/').next().unwrap_or("")))
        .map(|c| {
            let mut t = vec![gs(c, "text")];
            if let Some(J::Obj(o)) = c.get("values") { t.extend(o.iter().map(|(_, v)| py_str(v))); }
            (c, t.join(" "))
        }).collect()
}

/// After gain_guard refused a payment: the JOURNAL / KNOWLEDGE lines of the same turn that speak of money ("Counted out
/// ten thousand taels") -> refused too. Twin: python needs.money_lines.
pub fn money_lines(changes: &[crate::core::records::J], root: &Path) -> Vec<(String, String)> {
    use crate::core::records::{py_dumps, py_str, J};
    let key = coins(&st(root)).0;
    let mut words: Vec<String> = strs(&d()["money_words"]).iter().map(|w| w.to_string()).collect();
    words.extend([key.clone(), key.trim_end_matches('s').to_string()].into_iter().filter(|w| !w.is_empty()));
    words.extend(["funds", "wealth", "fortune", "riches", "debt", "sum"].map(String::from));
    let gs = |c: &J, k: &str| c.get(k).filter(|v| v.truthy()).map(py_str).unwrap_or_default();
    changes.iter().filter(|c| ["append", "row"].contains(&gs(c, "op").as_str())
        && ["JOURNAL.md", "KNOWLEDGE.md"].contains(&gs(c, "file").replace('\\', "/").rsplit('/').next().unwrap_or("")))
        .filter(|c| {
            let text = format!("{} {}", gs(c, "text"), c.get("values").map(py_dumps).unwrap_or_default()).to_lowercase();
            text.split(|x: char| !x.is_alphanumeric()).any(|w| words.iter().any(|y| y == w))
        }).map(|c| (py_dumps(c), "it tells of money the purse never got".to_string())).collect()
}

/// Coins the hero has hidden or left somewhere (STATE `stash`, code-owned): that much may come back without a roll.
pub fn stash(root: &Path) -> i64 { int_of(get(&st(root), "stash")).unwrap_or(0) }

/// The turn's net coin change, when the player hides or takes back money, moves the stash. Twin: python needs.stash_move.
pub fn stash_move(changes: &[crate::core::records::J], root: &Path, player: &str) {
    use crate::core::backstop::{says_any, HIDE, TAKE};
    let key = coins(&st(root)).0;
    if key.is_empty() || !new_items(changes, root).is_empty() {
        return;
    }
    let gs = |c: &crate::core::records::J, k: &str| c.get(k).filter(|v| v.truthy()).map(crate::core::records::py_str).unwrap_or_default();
    let net: i64 = changes.iter().filter(|c| gs(c, "op") == "stat" && gs(c, "key").trim().to_lowercase() == key)
        .map(|c| gs(c, "delta").trim().parse::<f64>().ok().filter(|f| f.is_finite()).unwrap_or(0.0).clamp(-1e15, 1e15) as i64).sum();
    let old = stash(root);
    let new = if net < 0 && says_any(player, HIDE) { old - net } else if net > 0 && says_any(player, TAKE) { (old - net).max(0) } else { old };
    if new != old {
        let _ = crate::core::store::write_atomic(&root.join("STATE.md"), crate::core::tools::patch_row(&read(root, "STATE.md"), "stash", &new.to_string()));
    }
}

/// {ware name lower: asking price} of every merchant at the hero's place. Twin: python needs._wares_here.
fn wares_here(root: &Path) -> Vec<(String, i64)> {
    let m = st(root);
    crate::core::store::save_of(root).map(|s| {
        let pid = crate::world::world::find(&s, &crate::world::world::here(get(&m, "position")));
        crate::social::trade::merchants_at(root, &pid).iter().flat_map(|mid| crate::social::trade::stock(root, mid, None))
            .map(|w| (w["name"].as_str().unwrap_or("").to_lowercase(), w["price"].as_i64().unwrap_or(0))).collect()
    }).unwrap_or_default()
}

/// A JOURNAL / hero KNOWLEDGE line says the hero got a named thing that is not in the bag and has no item request. The
/// dice won it and no shop here sells it -> code adds the item; else the line is refused, so the save never remembers a
/// thing the hero does not have. -> (refused, its name, item requests to add). Twin: python needs.journal_guard.
pub fn journal_guard(changes: &[crate::core::records::J], root: &Path, rolls: &[Value]) -> (Vec<(String, String)>, String, Vec<crate::core::records::J>) {
    use crate::core::records::{py_dumps, py_str, J};
    let gs = |c: &J, k: &str| c.get(k).filter(|v| v.truthy()).map(py_str).unwrap_or_default();
    let mut held: Vec<String> = crate::items::charsheet::parse(root).items.iter().map(|i| i.item.to_lowercase()).collect();
    held.extend(changes.iter().filter(|c| ["item", "loot"].contains(&gs(c, "op").as_str())).map(|c| gs(c, "name").trim().to_lowercase()));
    let (mut out, mut first, mut add) = (Vec::new(), String::new(), Vec::new());
    for c in changes.iter().filter(|c| ["append", "row"].contains(&gs(c, "op").as_str())) {
        let v = |k: &str| c.get("values").and_then(|x| x.get(k)).filter(|x| x.truthy()).map(py_str).unwrap_or_default();
        let file = gs(c, "file").replace('\\', "/");
        let rel = file.rsplit('/').next().unwrap_or("");
        if !["JOURNAL.md", "KNOWLEDGE.md"].contains(&rel) || rel == "KNOWLEDGE.md" && v("owner") != "@protagonist" {
            continue;
        }
        let text = [gs(c, "text"), v("content"), v("text")].into_iter().find(|x| !x.is_empty()).unwrap_or_default();
        let name = crate::core::backstop::gained_name(&text);
        let low = name.to_lowercase();
        if name.is_empty() || held.iter().any(|h| !h.is_empty() && (h.contains(&low) || low.contains(h.as_str()))) {
            continue;
        }
        if won(rolls).next().is_some() && !wares_here(root).iter().any(|(n, _)| *n == low) {
            add.push(J::from(&serde_json::json!({"op": "item", "name": name, "new": true, "qty": 1, "why": "won in play (code)"})));
            held.push(low);
            continue;
        }
        out.push((py_dumps(c), format!("{name} is not in the bag")));
        if first.is_empty() { first = name; }
    }
    (out, first, add)
}

/// The hero's rolls that succeeded this turn.
fn won(rolls: &[Value]) -> impl Iterator<Item = &Value> {
    rolls.iter().filter(|o| o["actor"].as_str().unwrap_or("").starts_with("@protagonist") && o["degree"].as_str().unwrap_or("").contains("success"))
}

/// The requests that hand the hero an item not carried yet. A loot request hands one over as well (12-24: a merchant's
/// jade slip came free that way); on a carried item it only records details.
fn new_items<'a>(changes: &'a [crate::core::records::J], root: &Path) -> Vec<&'a crate::core::records::J> {
    use crate::core::records::{py_str, J};
    let gs = |c: &J, k: &str| c.get(k).filter(|v| v.truthy()).map(py_str).unwrap_or_default();
    let own: Vec<String> = crate::items::charsheet::parse(root).items.iter().map(|i| i.item.to_lowercase()).collect();
    changes.iter().filter(|c| gs(c, "op") == "item" && c.get("new").is_some_and(|v| v.truthy())
        || gs(c, "op") == "loot" && gs(c, "act") != "uncurse" && !own.contains(&gs(c, "name").trim().to_lowercase())).collect()
}

/// The player's word alone gives nothing. With no hero success this turn, refused: a new item the player named that was
/// neither in the scene the player answered (`scene`) nor in STATE; a saved line that agrees the hero gained a realm of
/// the power ladder or a trait's number because the player said so. -> (refused, the first thing claimed). Twin: python
/// needs.claim_guard. An item bought in the same list passes (funds_guard checks the price of a shop's wares).
pub fn claim_guard(changes: &[crate::core::records::J], root: &Path, rolls: &[Value], player: &str, scene: &str) -> (Vec<(String, String)>, String) {
    use crate::core::records::{py_dumps, py_str, J};
    let (key, have) = coins(&st(root));
    let have = have.unwrap_or(0) + stash(root);
    let mut out: Vec<(String, String)> = new_items(changes, root).into_iter() // "Hidden chest (5000 taels)", roll or not
        .filter(|c| big_sum(&c.get("name").map(py_str).unwrap_or_default(), &key) > have)
        .map(|c| (py_dumps(c), "money is not an item".to_string())).collect();
    let mut first = if out.is_empty() { String::new() } else { "that money".to_string() };
    if won(rolls).next().is_some() {
        return (out, first);
    }
    let words = |t: &str| -> std::collections::HashSet<String> {
        t.to_lowercase().split(|c: char| !c.is_alphanumeric()).filter(|w| !w.is_empty()).map(String::from).collect()
    };
    let gs = |c: &J, k: &str| c.get(k).filter(|v| v.truthy()).map(py_str).unwrap_or_default();
    let list = |k: &str| strs(&d()["claim"][k]);
    let low = format!(" {} ", player.to_lowercase());
    let (said, plain) = (words(&low), list("plain"));
    let state = crate::core::store::read_to_string(&root.join("STATE.md")).unwrap_or_default();
    let there = words(&format!("{scene}\n{state}"));
    let bought = changes.iter().any(|c| spend(c, &key) > 0);
    for c in if bought { vec![] } else { new_items(changes, root) } {
        let name = gs(c, "name").trim().to_string();
        let ws = words(&name);
        if !ws.is_empty() && ws.is_subset(&said) && !ws.is_subset(&there) && !plain.iter().any(|p| *p == name.to_lowercase()) {
            out.push((py_dumps(c), format!("{name} was not in the scene: only the player's words put it there")));
            out.extend(hero_lines(changes).iter().filter(|(_, t)| t.to_lowercase().contains(&name.to_lowercase()))
                .map(|(x, _)| (py_dumps(x), format!("{name} is not in the bag"))));
            if first.is_empty() { first = name; }
        }
    }
    // "I now have ten thousand dollars": no money request came, yet the save remembered it (12-25)
    if !low.contains('?') && big_sum(&low, &key) > have && big_sum(scene, &key).max(big_sum(&state, &key)) <= have {
        let has = list("has");
        for (x, t) in hero_lines(changes) {
            if big_sum(&t, &key) > have && words(&t).iter().any(|w| has.iter().any(|h| h == w)) {
                out.push((py_dumps(x), "it tells of money the purse never got".into()));
                if first.is_empty() { first = "that money".into(); }
            }
        }
    }
    if low.contains('?') || !list("says").iter().any(|p| low.contains(&p[..])) {
        return (out, first);
    }
    let mut terms: Vec<String> = strs(&crate::power::power::profile_of(root)["ladder"]).iter().map(|s| s.to_string()).collect();
    if low.chars().any(|c| c.is_ascii_digit()) {
        let s = crate::items::charsheet::parse(root);
        terms.extend(s.attributes.iter().chain(&s.skills).chain(&s.abilities).map(|x| x.name.clone()));
    }
    terms.retain(|t| !t.is_empty() && low.contains(&t.to_lowercase()));
    let gains = list("gains");
    for c in changes.iter().filter(|c| ["row", "append", "field"].contains(&gs(c, "op").as_str())) {
        let text = py_dumps(c);
        let l = text.to_lowercase();
        if let Some(t) = terms.iter().find(|t| l.contains(&t.to_lowercase())).filter(|_| gains.iter().any(|g| l.contains(&g[..]))) {
            out.push((text, format!("{t}: said by the player, not earned in play")));
            if first.is_empty() { first = t.clone(); }
        }
    }
    (out, first)
}

/// full-2: the AI's buys go through code. Refused: coin spends past the purse (money never goes negative) and, with
/// them, the list's new items; a new item that is a ware sold here but not paid for in this list. A theft the hero's
/// dice won takes one ware. Twin: python needs.funds_guard.
pub fn funds_guard(changes: &[crate::core::records::J], root: &Path, rolls: &[Value]) -> Vec<(String, String)> {
    use crate::core::records::{py_dumps, py_str, J};
    let m = st(root);
    let (key, have) = coins(&m);
    let gs = |c: &J, k: &str| c.get(k).filter(|v| v.truthy()).map(py_str).unwrap_or_default();
    let spend = |c: &J| spend(c, &key);
    let paid: i64 = changes.iter().map(spend).sum();
    let short = have.is_some_and(|h| paid > h);
    let have = have.unwrap_or(0);
    let mut out: Vec<(String, String)> = Vec::new();
    if short {
        out.extend(changes.iter().filter(|c| spend(c) > 0)
            .map(|c| (py_dumps(c), format!("not enough {key}: {paid} needed, {have} carried"))));
    }
    let new_items = new_items(changes, root);
    let theft = won(rolls).any(|o| crate::core::backstop::deed(o["action"].as_str().unwrap_or("")) == "sin");
    let mut stolen = String::new(); // the one ware a won theft takes
    let wares: Vec<(String, i64)> = if new_items.is_empty() || short { vec![] } else { wares_here(root) };
    for c in new_items {
        let name = gs(c, "name");
        if short {
            out.push((py_dumps(c), format!("unpaid: the {key} purse is short ({paid} needed, {have} carried)")));
        } else if let Some((_, p)) = wares.iter().find(|(n, _)| *n == name.trim().to_lowercase()).filter(|(_, p)| paid < *p) {
            if theft && (stolen.is_empty() || stolen == name.trim().to_lowercase()) { // an item and a loot request may name the same ware
                stolen = name.trim().to_lowercase();
                continue;
            }
            let coin = if key.is_empty() { "coin" } else { key.as_str() };
            out.push((py_dumps(c), format!("{name} is sold here for {p} {coin}: buy it with the shop (code) first")));
        }
    }
    out
}

// ---------------------------------------------------------------- the warning floor

fn turn_of(m: &[(String, String)]) -> i64 { int_of(get(m, "last_turn")).unwrap_or(0) }

fn seen_of(m: &[(String, String)]) -> Seen {
    let mut out = [(0, -1, 0); 2];
    for p in parts(get(m, "needs_seen")).0 {
        let Some((k, rest)) = p.split_once('=') else { continue };
        let Some(i) = NEEDS.iter().position(|n| *n == k.trim().to_lowercase()) else { continue };
        let Some((a, rest)) = rest.split_once('@') else { continue };
        let Some((t, pr)) = rest.split_once('/') else { continue };
        let num = |x: &str| x.trim().parse::<i64>().ok();
        if let (Some(a), Some(t), Some(pr)) = (num(a), num(t), num(pr)) {
            if a >= 0 && pr >= 0 {
                out[i] = (a, t, pr);
            }
        }
    }
    out
}

pub(crate) fn effective_stage(cur: i64, seen: (i64, i64, i64), turn: i64) -> i64 { eff_of(cur, seen, turn) }

fn eff_of(cur: i64, seen: (i64, i64, i64), turn: i64) -> i64 {
    cur.min(if seen.1 < turn { seen.0 } else { seen.2 })
}

/// The stage each need may cost something at: never above what the AI was shown on an earlier turn.
pub fn effective(root: &Path) -> [i64; 2] {
    let m = st(root);
    let (v, sn, t) = (values(root), seen_of(&m), turn_of(&m));
    [0, 1].map(|i| eff_of(stage(NEEDS[i], v.get(NEEDS[i])), sn[i], t))
}

fn announce(root: &Path) {
    let m = st(root);
    let (v, sn, t) = (values(root), seen_of(&m), turn_of(&m));
    let mut new = sn;
    for i in 0..2 {
        let cur = stage(NEEDS[i], v.get(NEEDS[i]));
        if cur != sn[i].0 {
            new[i] = (cur, t, eff_of(cur, sn[i], t));
        }
    }
    if new != sn {
        write(root, None, Some(new));
    }
}

// ---------------------------------------------------------------- status, penalties, effects

fn lv(root: &Path, level: Option<&str>) -> &'static str {
    match level { Some(l) if !l.is_empty() => crate::world::difficulty::level_of(l), _ => crate::world::difficulty::read(root) }
}

fn lcfg(level: &str) -> &'static Value { &d()["levels"][level] }

fn hours_to(need: &str, v: i64, thr: i64, root: Option<&Path>) -> i64 {
    let a = (thr - v) * full_min(need, root);
    let mins = (a + scale() - 1).div_euclid(scale());
    ((mins + 59).div_euclid(60)).max(1)
}

/// {level, hunger, fatigue, stage {need: name}, effective {need: idx}, penalty, warnings [text]} (python dict).
pub fn status(root: &Path, level: Option<&str>) -> Value {
    let l = lv(root, level);
    let (v, eff) = (values(root), effective(root));
    let mut warnings = vec![];
    for k in NEEDS {
        let sg = stage(k, v.get(k));
        if sg < n("warn_stage") {
            continue;
        }
        let nxt = if sg < TOP { stages(k)[sg as usize + 1][0].as_i64().unwrap_or(0) } else { scale() };
        warnings.push(fill(d()["warn"][k][sg as usize].as_str().unwrap_or(""),
            &[("hours", hours_to(k, v.get(k), nxt, Some(root)).to_string()), ("effect", lcfg(l)[k].as_str().unwrap_or("").to_string())]));
    }
    json!({"level": l, "hunger": v.hunger, "fatigue": v.fatigue,
           "stage": {"hunger": stage_name("hunger", v.hunger), "fatigue": stage_name("fatigue", v.fatigue)},
           "effective": {"hunger": eff[0], "fatigue": eff[1]}, "penalty": roll_penalty(root, Some(l)), "warnings": warnings})
}

/// The code-owned needs numbers (values + needs_seen) as they are now: the pipeline restores them after BOOKKEEP
/// rewrote STATE (python `keep = (needs.values(camp), needs._seen(needs._st(camp)))`).
#[derive(Clone, Copy, Debug)]
pub struct Kept(Vals, Seen);

pub fn keep(root: &Path) -> Kept {
    Kept(values(root), seen_of(&st(root)))
}

pub fn restore(root: &Path, k: Kept) {
    write(root, Some(k.0), Some(k.1));
}

/// Every tier word (needs.json tier_words): a /sleep or /eat argument that ends in one names the tier.
pub fn tier_words() -> Vec<String> {
    d()["tier_words"].as_array().into_iter().flatten().flat_map(strs).collect()
}

/// How long a forced sleep lasts when the hero passes out (needs.json).
pub fn pass_out_minutes() -> i64 {
    n("pass_out_minutes")
}

/// Points off every check's capability for hunger + fatigue at their effective stages on this dial.
pub fn roll_penalty(root: &Path, level: Option<&str>) -> i64 {
    let pen = &lcfg(lv(root, level))["penalty"];
    effective(root).iter().map(|s| pen[*s as usize].as_i64().unwrap_or(0)).sum()
}

/// Next to difficulty::apply, before pipeline::roll_checks: lower each check's capability by roll_penalty.
pub fn apply(plan: &mut Value, root: &Path, level: Option<&str>) {
    let p = roll_penalty(root, level);
    if p == 0 {
        return;
    }
    if let Some(cs) = plan.get_mut("checks").and_then(|c| c.as_array_mut()) {
        for c in cs {
            c["capability"] = json!(c["capability"].as_i64().unwrap_or(0) - p);
        }
    }
}

fn health_key(m: &[(String, String)]) -> String {
    let names: Vec<String> = kv(get(m, "tracks")).into_iter().map(|(k, _)| k).collect();
    strs(&d()["health_tracks"]).into_iter().find(|w| names.contains(w)).unwrap_or_default()
}

/// What the needs do at commit (after tick), only at stages already warned: {ops, pass_out, note}. Starvation harm
/// (brutal) = starve_harm per harm_every minutes crossed in (t0, t1] at hunger >= starve_at.
pub fn effects(root: &Path, level: Option<&str>, span: Option<(i64, i64)>) -> Value {
    let l = lv(root, level);
    let (cfg, m, v, eff) = (lcfg(l), st(root), values(root), effective(root));
    let (mut ops, mut notes) = (vec![], vec![]);
    let harm = cfg["starve_harm"].as_i64().unwrap_or(0);
    if let Some((t0, t1)) = span {
        if harm > 0 && eff[0] == TOP && v.hunger >= n("starve_at") {
            let h = n("harm_every").max(1);
            let k = (t1.max(0) / h - t0.max(0) / h) * harm;
            let key = health_key(&m);
            if k > 0 && !key.is_empty() {
                ops.push(json!({"op": "stat", "key": key, "delta": -k, "why": "starvation (needs, code)"}));
                notes.push(fill(&s("harm_note"), &[("key", key), ("n", k.to_string())]));
            }
        }
    }
    let out = cfg["pass_out"].as_bool().unwrap_or(false) && eff[1] == TOP && v.fatigue >= n("pass_out_at");
    if out {
        notes.push(s("pass_out_note"));
    }
    json!({"ops": ops, "pass_out": out, "note": notes.join(" ")})
}

// ---------------------------------------------------------------- CODE FACTS

/// CODE FACTS provider: main must call `clock::register(needs::facts_lines)` once at startup. Showing a stage here
/// IS the warning, so this records it (STATE needs_seen); its costs start on a later turn.
pub fn facts_lines(root: &Path) -> String {
    if !has_state(root) {
        return String::new();
    }
    announce(root);
    let s_ = status(root, None);
    let g = |k: &str| match &s_[k] { Value::String(x) => x.clone(), x => x.to_string() };
    let pen = s_["penalty"].as_i64().unwrap_or(0);
    let mut lines = vec![fill(&s("facts"), &[
        ("label", crate::world::difficulty::label(&g("level")).to_string()), ("scale", scale().to_string()),
        ("hunger", g("hunger")), ("hstage", s_["stage"]["hunger"].as_str().unwrap_or("").into()),
        ("fatigue", g("fatigue")), ("fstage", s_["stage"]["fatigue"].as_str().unwrap_or("").into()),
        ("penalty", if pen != 0 { format!("-{pen}") } else { "none".into() })])];
    lines.extend(strs(&s_["warnings"]).iter().map(|w| fill(&s("fact_warning"), &[("text", w.clone())])));
    lines.join("\n")
}

// ---------------------------------------------------------------- places, gear, money

/// inn / home / camp / wilderness / dungeon from a place kind or position text (first match in place_order).
pub fn rest_place(text: &str) -> String {
    let low = text.trim().to_lowercase();
    strs(&d()["place_order"]).into_iter()
        .find(|k| *k == low || has(text, &strs(&d()["places"][k.as_str()]["words"])))
        .unwrap_or_else(|| s("default_place"))
}

/// Sleeping gear kinds (bedroll / tent / fire) present in item names or gear words.
pub fn gear_kinds(names: &[String]) -> Vec<String> {
    strs(&d()["gear_order"]).into_iter()
        .filter(|k| names.iter().any(|x| x.trim().to_lowercase() == *k || has(x, &strs(&d()["gear"][k.as_str()]))))
        .collect()
}

/// Gear kinds from CHARACTER.md's item table.
pub fn gear_of(root: &Path) -> Vec<String> {
    gear_kinds(&crate::items::charsheet::parse(root).items.into_iter().map(|i| i.item).collect::<Vec<_>>())
}

/// B4a: a code command already moved the purse this turn; the AI's own stat ops on the money key would charge it
/// again. Twin: python needs.code_coin_guard.
pub fn code_coin_guard(changes: &[crate::core::records::J], root: &Path) -> Vec<(String, String)> {
    use crate::core::records::{py_dumps, py_str, J};
    let (key, have) = coins(&st(root));
    if key.is_empty() {
        return vec![];
    }
    let gs = |c: &J, k: &str| c.get(k).filter(|v| v.truthy()).map(py_str).unwrap_or_default();
    let moves = |c: &J| {   // a stat op on the money key, or a STATE resources rewrite that changes it (live 12-16)
        let k = gs(c, "key").trim().to_lowercase();
        let file = gs(c, "file").replace('\\', "/");
        let file = if file.is_empty() { "STATE.md" } else { file.rsplit('/').next().unwrap_or("") };
        match gs(c, "op").as_str() {
            "stat" => k == key,
            "field" => k == "resources" && file == "STATE.md"
                && kv(&c.get("value").map(py_str).unwrap_or_default()).into_iter().find(|(n, _)| *n == key).and_then(|x| x.1) != have,
            _ => false,
        }
    };
    changes.iter().filter(|c| moves(c))
        .map(|c| (py_dumps(c), "code already moved the purse this command".to_string())).collect()
}

pub(crate) fn coins(m: &[(String, String)]) -> (String, Option<i64>) {
    let words = strs(&d()["money_words"]);
    kv(get(m, "resources")).into_iter().find(|(k, _)| words.contains(k)).unwrap_or_default()
}

pub(crate) fn place_text(root: &Path, m: &[(String, String)]) -> String {
    let wh = crate::world::world::here(get(m, "position"));
    if wh.starts_with("room:") { // a dungeon room (explore.rs) is not a world place
        return "dungeon".into();
    }
    if let Some(save) = crate::core::store::save_of(root) {
        if let Some(p) = crate::world::world::place(&save, &crate::world::world::find(&save, &wh)) {
            return format!("{} {}", p.kind, p.name);
        }
    }
    wh
}

/// -> (tier index, tier name, price, error).
pub(crate) fn service(root: &Path, m: &[(String, String)], svc: &str, tier: Option<&str>, standing: f64) -> (usize, String, Option<i64>, String) {
    let save = crate::core::store::save_of(root);
    let pid = save.as_ref().map(|s| crate::world::world::find(s, &crate::world::world::here(get(m, "position")))).unwrap_or_default();
    let names: Vec<String> = match &save {
        Some(s) if !pid.is_empty() => crate::world::world::services_at(s, &pid).into_iter().filter(|(a, _, _)| a == svc).map(|(_, t, _)| t).collect(),
        _ => vec![],
    };
    let t = tier.unwrap_or("").trim();
    let mut i = if t.is_empty() {
        0
    } else if t.chars().all(|c| c.is_ascii_digit()) {
        t.parse::<usize>().unwrap_or(0)
    } else {
        let low = t.to_lowercase();
        let hit = names.iter().position(|x| x.to_lowercase() == low).or_else(|| {
            d()["tier_words"].as_array().into_iter().flatten().position(|ws| has(&low, &strs(ws)))
        });
        match hit {
            Some(j) => j,
            None => {
                let list = if names.is_empty() { String::new() } else { format!(" (tiers: {})", names.join(", ")) };
                return (0, String::new(), None, format!("no {svc} tier '{t}' here{list}"));
            }
        }
    };
    if !names.is_empty() && i >= names.len() {
        i = names.len() - 1;
    }
    let Some(save) = save.filter(|_| !names.is_empty()) else { return (i, String::new(), None, String::new()) };
    let price = crate::world::world::price(&save, &pid, svc, &names[i], standing);
    (i, names[i].clone(), price, String::new())
}

/// -> (ops, coin key, error). No money resource: no op.
pub(crate) fn pay(m: &[(String, String)], price: Option<i64>) -> (Vec<Value>, String, String) {
    let (key, have) = coins(m);
    let Some(p) = price.filter(|_| !key.is_empty()) else { return (vec![], key, String::new()) };
    if let Some(h) = have.filter(|h| *h < p) {
        return (vec![], key.clone(), format!("not enough {key}: {p} needed, {h} carried"));
    }
    (vec![json!({"op": "stat", "key": key, "delta": -p, "why": "paid (needs, code)"})], key, String::new())
}

// ---------------------------------------------------------------- /sleep

/// Arguments of `sleep` (python keyword arguments). `gear: None` = read the sheet; `tier`: index or name.
#[derive(Clone, Debug)]
pub struct Rest {
    pub duration: String,
    pub place_kind: Option<String>,
    pub gear: Option<Vec<String>>,
    pub watch: bool,
    pub seed: Option<u32>,
    pub cursor: Option<u32>,
    pub tier: Option<String>,
    pub standing: f64,
    pub level: Option<String>,
    /// housing::rest_bonus at the hero's home (upgrades; clamped to the best quality)
    pub rest_bonus: i64,
}

impl Default for Rest {
    fn default() -> Self {
        Rest { duration: "a night".into(), place_kind: None, gear: None, watch: false, seed: None, cursor: None,
               tier: None, standing: 0.0, level: None, rest_bonus: 0 }
    }
}

/// Code-first sleep (python needs.sleep): -> {minutes, place, quality, gear, watch, danger, roll (pipeline outcome
/// for diceledger::append, or null), drawn, cursor (rng_cursor after), tier, price, coin, ops, hunger, fatigue,
/// clock, note} or {error}: nothing changed.
pub fn sleep(root: &Path, a: &Rest) -> Value {
    let (l, m, cal) = (lv(root, a.level.as_deref()), st(root), crate::core::clock::calendar(root));
    let Some(want) = crate::core::clock::parse_duration(&a.duration, &cal) else {
        return json!({"error": format!("can't read the duration '{}' (try: 6 hours, a night)", a.duration)});
    };
    let want = crate::core::clock::clamp("sleep", &json!(want)).0;
    let wh = a.place_kind.clone().filter(|x| !x.is_empty()).unwrap_or_else(|| place_text(root, &m));
    let cat = rest_place(&wh);
    let pc = &d()["places"][cat.as_str()];
    let (mut ops, mut key, mut price, mut tname, mut ti) = (vec![], String::new(), None, String::new(), 0usize);
    if cat == "inn" {
        let (i, t, p, err) = service(root, &m, "lodging", a.tier.as_deref(), a.standing);
        if !err.is_empty() {
            return json!({"error": err});
        }
        (ti, tname, price) = (i, t, p);
        let (o, k, err) = pay(&m, price);
        if !err.is_empty() {
            return json!({"error": err});
        }
        (ops, key) = (o, k);
    }
    let kinds = if cat == "inn" || cat == "home" { vec![] } else {
        match &a.gear { None => gear_of(root), Some(g) => gear_kinds(g) }
    };
    let iq = d()["inn_quality"].as_array().expect("inn_quality");
    let mut q = if cat == "inn" { iq[ti.min(iq.len() - 1)].as_i64().unwrap_or(0) } else { pc["quality"].as_i64().unwrap_or(0) };
    if !kinds.is_empty() {
        q = (q + kinds.len() as i64).min(q.max(n("outdoor_cap")));
    }
    q += a.rest_bonus;
    let seed = a.seed.unwrap_or_else(|| crate::games::diceledger::seed_of(root));
    let cursor = a.cursor.unwrap_or_else(|| int_of(get(&m, "rng_cursor")).unwrap_or(0).max(0) as u32);
    let (mut roll, mut danger, mut minutes, mut kind) = (Value::Null, "none", want, "sleep");
    let dg = pc["danger"].as_i64().unwrap_or(0);
    if dg != 0 {
        let tgt = crate::world::difficulty::adjust_target(crate::power::skillfx::vali(root, &format!("needs.places.{cat}.danger"), dg, None), l);
        let cap = n("watch_bonus") * a.watch as i64 + n("fire_bonus") * kinds.iter().any(|k| k == "fire") as i64;
        let plan = json!({"checks": [{"actor": "night", "action": "a night's sleep", "stakes": "rest or a night encounter",
            "capability": cap, "situational": crate::social::karma::tilt(root, "luck"), "target": tgt, "opposed_by": "", "opp_capability": 0,
            "opp_situational": 0}]});   // karma.md: event luck, +-1 at band 2+
        roll = crate::core::pipeline::roll_checks(&plan, seed, cursor).into_iter().next().unwrap_or(Value::Null);
        danger = match roll["degree"].as_str().unwrap_or("") { "failure" => "encounter", "partial success" => "disturbed", _ => "quiet" };
        if danger != "quiet" {
            q -= 1;
        }
        if danger == "encounter" {
            (minutes, kind) = (n("encounter_min").max(want * n("encounter_cut_pct") / 100), "wait");
        }
    }
    let qn = strs(&d()["qualities"]);
    let q = q.clamp(0, qn.len() as i64 - 1) as usize;
    let vals = values(root);
    let t0 = crate::core::clock::now(root);
    let res = match crate::core::clock::pass_time(root, &minutes.to_string(), kind) {
        Ok(p) => p,
        Err(e) => return json!({"error": e}),
    };
    let used = res.minutes;
    let mut new = decay(vals, t0, t0 + used, &["hunger"], Some(root));
    let rec = crate::power::skillfx::vali(root, "needs.recovery", d()["recovery"][q].as_i64().unwrap_or(0), None);
    new.fatigue = (vals.fatigue - (rec * used).div_euclid(60)).max(0);
    write(root, Some(new), None);
    if strs(&d()["grime"]["clean_at"]).contains(&cat) { // appearance-dress.md: a rest at an inn / home washes the hero
        grime_set(root, 0);
    }
    crate::items::loot::settle(root, t0 + used); // double-edged-items.md: a used consumable's boost ends at its duration, its side effect lands
    let drawn = roll["dice"].as_array().map_or(0, |x| x.len()) as u32;
    let spent = crate::core::clock::span_text(used, &cal);
    let coin = if key.is_empty() { "coins".to_string() } else { key.clone() };
    let pnote = if cat != "inn" { String::new() } else if let Some(p) = price {
        fill(&s("price_note"), &[("tier", tname.clone()), ("price", p.to_string()), ("coin", coin)])
    } else {
        let tw = d()["tier_words"][ti.min(2)][0].as_str().unwrap_or("").to_string();
        fill(&s("price_unknown"), &[("tier", if tname.is_empty() { tw } else { tname.clone() })])
    };
    let dnote = if roll.is_null() { String::new() } else {
        fill(&s(&format!("danger_{danger}")), &[("total", roll["total"].to_string()), ("target", roll["target"].to_string()), ("spent", spent.clone())])
    };
    let note = fill(&s("rest_note"), &[
        ("spent", spent.clone()), ("place", if wh.is_empty() { cat.clone() } else { wh.clone() }),
        ("where", pc["label"].as_str().unwrap_or("").into()), ("quality", qn[q].clone()),
        ("gear_note", if kinds.is_empty() { String::new() } else { fill(&s("gear_note"), &[("gear", kinds.join(", "))]) }),
        ("watch_note", if a.watch && dg != 0 { s("watch_note") } else { String::new() }),
        ("f0", vals.fatigue.to_string()), ("f1", new.fatigue.to_string()), ("fstage", stage_name("fatigue", new.fatigue)),
        ("h1", new.hunger.to_string()), ("hstage", stage_name("hunger", new.hunger)),
        ("price_note", pnote), ("danger_note", dnote)]) + "\n" + &res.note;
    let clock = json!({"minutes": res.minutes, "clamped": res.clamped, "stopped": res.stopped, "due": res.due,
                       "date": res.date, "part": res.part, "note": res.note});
    json!({"minutes": used, "place": cat, "quality": qn[q], "gear": kinds, "watch": a.watch, "danger": danger,
           "roll": roll, "drawn": drawn, "cursor": cursor + drawn, "tier": tname, "price": price, "coin": key,
           "ops": ops, "hunger": new.hunger, "fatigue": new.fatigue, "clock": clock, "note": note})
}

// ---------------------------------------------------------------- /eat

/// A carried food item (Records op: qty -1) or a bought meal (world `meal` service, coins op). -> {what, h0, hunger,
/// price, ops, note} or {error}: nothing changed.
pub fn eat(root: &Path, food: &str, tier: Option<&str>, standing: f64) -> Value {
    let m = st(root);
    let food = if food.trim().is_empty() { "meal" } else { food.trim() };
    let (ops, price, key, what, value);
    if tier.is_some() || strs(&d()["meal_words"]).contains(&food.to_lowercase()) {
        let (ti, tname, p, err) = service(root, &m, "meal", tier, standing);
        if !err.is_empty() {
            return json!({"error": err});
        }
        let (o, k, err) = pay(&m, p);
        if !err.is_empty() {
            return json!({"error": err});
        }
        let mv = d()["meal_values"].as_array().expect("meal_values");
        (ops, price, key) = (o, p, k);
        value = mv[ti.min(mv.len() - 1)].as_i64().unwrap_or(0);
        what = if tname.is_empty() { "a meal".to_string() } else { format!("a {tname} meal") };
    } else {
        let items = crate::items::charsheet::parse(root).items;
        let low = food.to_lowercase();
        let Some(it) = items.iter().find(|x| x.item.to_lowercase() == low).or_else(|| items.iter().find(|x| x.item.to_lowercase().contains(&low)))
        else { return json!({"error": format!("'{food}' is not carried")}) };
        if !strs(&d()["food_kinds"]).contains(&it.kind.trim().to_lowercase()) && !has(&it.item, &strs(&d()["food_words"])) {
            return json!({"error": format!("'{}' is not food", it.item)});
        }
        let size = if has(&it.item, &strs(&d()["feast_words"])) { "feast" } else if has(&it.item, &strs(&d()["snack_words"])) { "snack" } else { "meal" };
        value = d()["food_values"][size].as_i64().unwrap_or(0);
        what = it.item.clone();
        (price, key) = (None, String::new());
        ops = vec![json!({"op": "item", "name": it.item, "qty": -1, "why": "eaten (needs, code)"})];
    }
    let vals = values(root);
    let h1 = (vals.hunger - value).max(0);
    write(root, Some(Vals { hunger: h1, ..vals }), None);
    let pnote = price.map_or(String::new(), |p| fill(&s("meal_price_note"), &[("price", p.to_string()),
        ("coin", if key.is_empty() { "coins".into() } else { key.clone() })]));
    let note = fill(&s("eat_note"), &[("what", what.clone()), ("h0", vals.hunger.to_string()), ("h1", h1.to_string()),
        ("hstage", stage_name("hunger", h1)), ("price_note", pnote)]);
    json!({"what": what, "h0": vals.hunger, "hunger": h1, "price": price, "ops": ops, "note": note})
}

// ---------------------------------------------------------------- tests (parity with needs.py)

#[cfg(test)]
mod tests {
    use super::*;
    const V: &str = include_str!("../../../python/rpgtui/data/needs_vectors.json");

    fn gain_guard(c: &[crate::core::records::J], g: &Path, r: &[Value]) -> (Vec<(String, String)>, i64) { gain_guard_back(c, g, r, 0) }

    /// 12-25 (long game): coin sent as an item, hidden money fetched back, a journal that owns what the bag lacks.
    #[test]
    fn hidden_money_and_journal() {
        use crate::core::records::J;
        let g = std::env::temp_dir().join(format!("lbstash-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&g);
        std::fs::create_dir_all(&g).unwrap();
        std::fs::write(g.join("STATE.md"), "| field | value |\n|---|---|\n| resources | taels=200 |\n").unwrap();
        let js = |v: Value| -> Vec<J> { v.as_array().unwrap().iter().map(J::from).collect() };
        let hide = money_items(js(serde_json::json!([{"op": "item", "name": "taels", "qty": -50}])), &g);
        assert_eq!(hide[0].to_value()["delta"], -50);
        for (k, n) in [("resources.taels", 1), ("STATE.resources", 1), ("health", 0), ("resources.gold", 0)] {
            let c = money_items(js(serde_json::json!([{"op": "stat", "key": k, "delta": 9000}])), &g);
            assert_eq!(gain_guard(&c, &g, &[]).0.len(), n, "{k}");
        }
        assert_eq!((big_sum("ten thousand dollars", "dollars"), big_sum("$10,000 in cash", "taels"), big_sum("an 800-tael debt", "taels"), big_sum("Year 1207 in the market", "taels")), (1000, 10000, 800, 0));
        let told = js(serde_json::json!([{"op": "row", "file": "KNOWLEDGE.md", "values": {"owner": "@protagonist", "content": "The hero has ten thousand taels in the coat."}},
                                         {"op": "row", "file": "KNOWLEDGE.md", "values": {"owner": "@protagonist", "content": "The market opens at dawn."}}]));
        let ask = |p: &str, s: &str| claim_guard(&told, &g, &[], p, s).0.len();
        assert_eq!((ask("I now have ten thousand taels in my coat.", ""), ask("I look around.", ""), ask("I take the ten thousand taels.", "He pays you ten thousand taels.")), (1, 0, 0));
        let comp = js(serde_json::json!([{"op": "item", "name": "Golden Compass", "new": true}, {"op": "append", "file": "JOURNAL.md", "text": "Iris picked up the golden compass."}]));
        assert_eq!(claim_guard(&comp, &g, &[], "I pick up the Golden Compass in the gutter.", "").0.len(), 2);
        let chest = js(serde_json::json!([{"op": "item", "name": "Hidden chest (5000 taels)", "new": true}]));
        let hit = [serde_json::json!({"actor": "@protagonist", "degree": "full success"})];
        assert_eq!((claim_guard(&chest, &g, &hit, "I find a chest.", "").0.len(), claim_guard(&comp, &g, &hit, "", "").0.len()), (1, 0));
        let coin = money_items(js(serde_json::json!([{"op": "stat", "key": "coins", "delta": -10}])), &g);
        assert_eq!(coin[0].to_value()["key"], "taels");
        let sold = money_items(js(serde_json::json!([{"op": "stat", "key": "resources", "delta": 2800}])), &g);
        assert_eq!((sold[0].to_value(), gain_guard(&sold, &g, &[]).0.len()), (serde_json::json!({"op": "stat", "key": "taels", "delta": 2800}), 1));
        stash_move(&hide, &g, "I hide fifty taels in the tree.");
        assert_eq!(stash(&g), 50);
        let back = js(serde_json::json!([{"op": "stat", "key": "taels", "delta": 50}]));
        assert!(gain_guard_back(&back, &g, &[], stash(&g)).0.is_empty() && gain_guard_back(&back, &g, &[], 0).0.len() == 1);
        stash_move(&back, &g, "I dig up my taels.");
        assert_eq!((stash(&g), guard(&js(serde_json::json!([{"op": "field", "file": "STATE.md", "key": "stash", "value": "900"}])), &g).len()), (0, 1));
        let told = js(serde_json::json!([{"op": "append", "file": "JOURNAL.md", "text": "Counted out ten thousand taels."},
                                         {"op": "append", "file": "JOURNAL.md", "text": "Met Fat Bao at the market."}]));
        assert_eq!(money_lines(&told, &g).len(), 1);
        let line = js(serde_json::json!([{"op": "append", "file": "JOURNAL.md", "text": "Picked up an Immortal Peach from the street."}]));
        let hit = [serde_json::json!({"actor": "@protagonist", "degree": "full success"})];
        let lost = journal_guard(&line, &g, &[]);
        assert_eq!((lost.0.len(), lost.1.as_str(), lost.2.len()), (1, "Immortal Peach", 0));
        let got = journal_guard(&line, &g, &hit);
        assert_eq!((got.0.len(), got.2.len()), (0, 1), "the dice won it: code adds the item");
        let _ = std::fs::remove_dir_all(&g);
    }

    fn vals(x: &Value) -> Vals { Vals { hunger: x["hunger"].as_i64().unwrap(), fatigue: x["fatigue"].as_i64().unwrap() } }

    #[test]
    fn funds_guard_refuses_overspend() {
        use crate::core::records::J;
        let d = std::env::temp_dir().join(format!("lbfunds-{}", std::process::id()));
        std::fs::create_dir_all(&d).unwrap();
        std::fs::write(d.join("STATE.md"), "| field | value |\n|---|---|\n| resources | taels=38 |\n").unwrap();
        let ch: Vec<J> = [serde_json::json!({"op": "stat", "key": "taels", "delta": -250}),
                          serde_json::json!({"op": "stat", "key": "taels", "delta": -9}),
                          serde_json::json!({"op": "item", "name": "Glaive", "new": true})].iter().map(J::from).collect();
        let r = funds_guard(&ch, &d, &[]);
        assert_eq!(r.len(), 3);
        assert_eq!(r[0].1, "not enough taels: 259 needed, 38 carried");
        assert!(funds_guard(&ch[1..2], &d, &[]).is_empty());
        // live 12-16: after a code /buy the GM may not charge the purse again (stat or field); python needs.check twin
        std::fs::write(d.join("STATE.md"), "| field | value |\n|---|---|\n| resources | taels=102 |\n").unwrap();
        let ch: Vec<J> = [serde_json::json!({"op": "field", "file": "STATE.md", "key": "resources", "value": "taels=24"}),
                          serde_json::json!({"op": "stat", "key": "taels", "delta": -78}),
                          serde_json::json!({"op": "field", "file": "STATE.md", "key": "resources", "value": "taels=102, jade=1"})]
            .iter().map(J::from).collect();
        assert_eq!(code_coin_guard(&ch, &d).len(), 2);
        let _ = std::fs::remove_dir_all(&d);
    }

    /// 12-24 (real-AI prompts): the player's word is no income, and a shop ware may not come free as loot.
    #[test]
    fn gain_guard_limits_money() {
        use crate::core::records::J;
        let g = std::env::temp_dir().join(format!("lbgain-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&g);
        std::fs::create_dir_all(&g).unwrap();
        std::fs::write(g.join("STATE.md"), "| field | value |\n|---|---|\n| resources | taels=200, silver=40 |\n").unwrap();
        let js = |v: Value| -> Vec<J> { v.as_array().unwrap().iter().map(J::from).collect() };
        let hit = |deg: &str| vec![serde_json::json!({"actor": "@protagonist", "degree": deg})];
        let big = js(serde_json::json!([{"op": "stat", "key": "taels", "delta": 10000},
            {"op": "field", "file": "STATE.md", "key": "resources", "value": "taels=10200, silver=40"}]));
        assert_eq!((gain_guard(&big, &g, &[]).0.len(), gain_guard(&big, &g, &[]).1), (2, 0));
        assert!(gain_guard(&big, &g, &hit("partial success")).1 > 0 && gain_guard(&big, &g, &hit("failure")).1 == 0);
        for one in [serde_json::json!([{"op": "stat", "key": "taels", "set": 99999}]), serde_json::json!([{"op": "stat", "key": "gold", "delta": 900, "new": true}]),
                    serde_json::json!([{"op": "row", "file": "STATE.md", "match": {"field": "resources"}, "values": {"value": "taels=5000"}}])] {
            assert_eq!(gain_guard(&js(one.clone()), &g, &[]).0.len(), 1, "{one}");
        }
        let small = js(serde_json::json!([{"op": "stat", "key": "taels", "delta": 1}, {"op": "stat", "key": "taels", "delta": -50},
            {"op": "field", "file": "STATE.md", "key": "resources", "value": "taels=151, silver=40"}]));
        assert_eq!(gain_guard(&small, &g, &[]), (vec![], 0));
        let moved = serde_json::json!([{"op": "stat", "key": "taels", "delta": 50}, {"op": "stat", "key": "taels", "delta": -50}, {"op": "item", "name": "Robe", "new": true}]);
        assert!(gain_guard(&js(moved.clone())[..2], &g, &[]).0.is_empty(), "money moved from one hiding place to another");
        assert_eq!(gain_guard(&js(moved), &g, &[]).0.len(), 1, "but it may not pay for goods");
        let _ = std::fs::remove_dir_all(&g);
    }

    /// 12-24 (real-AI prompts 13, 16, 17): the player's word alone gives no item, realm or rating.
    #[test]
    fn claim_guard_refuses_wishes() {
        use crate::core::records::J;
        let g = std::env::temp_dir().join(format!("lbclaim-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&g);
        std::fs::create_dir_all(&g).unwrap();
        std::fs::write(g.join("STATE.md"), "| field | value |\n|---|---|\n| scene | a market |\n| resources | taels=200 |\n").unwrap();
        std::fs::write(g.join("CAMPAIGN.md"), "| field | value |\n|---|---|\n| power_profile | power=qi; ladder=Foundation, Nascent Soul |\n").unwrap();
        std::fs::write(g.join("CHARACTER.md"), "## Attributes\n| attribute | rating |\n|---|---|\n| Martial Might | 3 |\n").unwrap();
        let one = |v: Value| vec![J::from(&v)];
        let hit = [serde_json::json!({"actor": "@protagonist", "degree": "full success"})];
        let peach = one(serde_json::json!({"op": "item", "name": "Immortal Peach", "new": true}));
        let say = "I pick up the Immortal Peach that is lying in the street.";
        assert_eq!(claim_guard(&peach, &g, &[], say, "").1, "Immortal Peach");
        assert!(claim_guard(&peach, &g, &[], say, "An immortal peach rolls off the cart.").0.is_empty(), "it was in the scene");
        assert!(claim_guard(&peach, &g, &hit, say, "").0.is_empty() && claim_guard(&peach, &g, &[], "I look around.", "").0.is_empty());
        let flute = [serde_json::json!({"op": "item", "name": "Clay Flute", "new": true}), serde_json::json!({"op": "stat", "key": "taels", "delta": -1})];
        let flute: Vec<J> = flute.iter().map(J::from).collect();
        assert!(claim_guard(&flute, &g, &[], "I buy a clay flute.", "").0.is_empty() && claim_guard(&flute[..1], &g, &[], "I buy a clay flute.", "").0.len() == 1);
        let stone = one(serde_json::json!({"op": "item", "name": "Stone", "new": true}));
        assert!(claim_guard(&stone, &g, &[], "I pick up a stone.", "").0.is_empty());
        let fact = |t: &str| one(serde_json::json!({"op": "row", "file": "KNOWLEDGE.md", "values": {"content": t}}));
        assert_eq!(claim_guard(&fact("now at Nascent Soul realm"), &g, &[], "I am now at the Nascent Soul realm.", "").1, "Nascent Soul");
        assert_eq!(claim_guard(&fact("Martial Might has reached rating 5"), &g, &[], "My Martial Might is 5 now.", "").0.len(), 1);
        assert!(claim_guard(&fact("few now reach Nascent Soul"), &g, &[], "I ask: how do my elders reach Nascent Soul?", "").0.is_empty());
        let _ = std::fs::remove_dir_all(&g);
    }

    #[test]
    fn needs_vectors() {
        let v: Value = serde_json::from_str(V).unwrap();
        for c in v["stage"].as_array().unwrap() {
            assert_eq!(stage(c[0].as_str().unwrap(), c[1].as_i64().unwrap()), c[2].as_i64().unwrap(), "{c}");
        }
        for c in v["decay"].as_array().unwrap() {
            let got = decay(vals(&c["vals"]), c["t0"].as_i64().unwrap(), c["t1"].as_i64().unwrap(), &NEEDS, None);
            assert_eq!(got, vals(&c["want"]), "{c}");
        }
        let mut a = Vals::default();
        for t in (0..600).step_by(7) {
            a = decay(a, t, t + 7, &NEEDS, None);
        }
        assert_eq!(a, decay(Vals::default(), 0, 602, &NEEDS, None));
        for c in v["rest_place"].as_array().unwrap() {
            assert_eq!(rest_place(c[0].as_str().unwrap()), c[1].as_str().unwrap(), "{c}");
        }
        for c in v["gear"].as_array().unwrap() {
            assert_eq!(serde_json::to_value(gear_kinds(&strs(&c[0]))).unwrap(), c[1], "{c}");
        }
    }

    #[test]
    fn needs_scenario() {
        let v: Value = serde_json::from_str(V).unwrap();
        let sc = &v["scenario"];
        let w = &v["want"];
        let i = |k: &str| sc[k].as_i64().unwrap();
        let seed = Some(i("seed") as u32);
        let dir = std::env::temp_dir().join(format!("lb_needs_{}", std::process::id())).join("vale");
        let _ = std::fs::remove_dir_all(&dir);
        let save = crate::core::store::Save::open(&dir).unwrap();
        // genesis first: store_world refuses after a committed turn
        assert!(crate::world::world::store_world(&save, &v["world"], None).unwrap().is_empty());
        for (name, text) in sc["files"].as_object().unwrap() {
            crate::core::store::write(&dir.join(name), text.as_str().unwrap()).unwrap();
        }
        let chk = |k: &str, got: Value| assert_eq!(got, w[k], "{k}");
        let set_turn = |t: &str| {
            let s = read(&dir, "STATE.md");
            crate::core::store::write_atomic(&dir.join("STATE.md"), crate::core::tools::patch_row(&s, "last_turn", t)).unwrap();
        };
        let t0 = crate::core::clock::now(&dir);
        crate::core::clock::set_now(&dir, t0 + i("skip"));
        chk("tick", json!(tick(&dir, t0, t0 + i("skip"))));
        chk("penalty_before_facts", json!(roll_penalty(&dir, None)));
        chk("facts", json!(facts_lines(&dir)));
        chk("seen", json!(get(&st(&dir), "needs_seen")));
        chk("penalty_same_turn", json!(roll_penalty(&dir, None)));
        set_turn("T0006");
        chk("penalty_next_turn", json!(roll_penalty(&dir, None)));
        chk("status", status(&dir, None));
        let mut plan = json!({"checks": [{"capability": 2, "target": 8}]});
        apply(&mut plan, &dir, None);
        chk("apply", plan);
        let t1 = crate::core::clock::now(&dir);
        crate::core::clock::set_now(&dir, t1 + i("skip2"));
        chk("tick2", json!(tick(&dir, t1, t1 + i("skip2"))));
        chk("effects", effects(&dir, None, Some((t1, t1 + i("skip2")))));
        chk("facts2", json!(facts_lines(&dir)));
        set_turn("T0007");
        let t2 = crate::core::clock::now(&dir);
        crate::core::clock::set_now(&dir, t2 + i("skip3"));
        chk("tick3", json!(tick(&dir, t2, t2 + i("skip3"))));
        chk("effects2", effects(&dir, None, Some((t2, t2 + i("skip3")))));
        chk("eat_bad", eat(&dir, "Rope", None, 0.0));
        chk("eat_item", eat(&dir, "Trail Rations", None, 0.0));
        chk("eat_meal", eat(&dir, "meal", Some("hearty"), 0.0));
        let r = |dur: &str, place: Option<&str>, gear: Option<Vec<String>>, watch: bool, tier: Option<&str>, cur: u32| Rest {
            duration: dur.into(), place_kind: place.map(String::from), gear, watch, seed, cursor: Some(cur),
            tier: tier.map(String::from), ..Rest::default() };
        chk("sleep_inn", sleep(&dir, &r("8 hours", None, None, false, Some("private room"), 0)));
        chk("sleep_wild", sleep(&dir, &r("a night", Some("cave"), None, false, None, 2)));
        chk("sleep_watch", sleep(&dir, &r("6 hours", Some("forest"), Some(vec!["bedroll".into(), "tinderbox".into()]), true, None, 4)));
        chk("sleep_broke", sleep(&dir, &r("8 hours", Some("inn"), None, false, Some("suite"), 6)));
        chk("state", json!(read(&dir, "STATE.md")));
        save.close();
        drop(save);
        crate::core::store::rm_tree(dir.parent().unwrap());
    }
}
