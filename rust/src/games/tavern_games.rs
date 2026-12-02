//! Tavern / casino games (docs/features/tavern-games.md, Phase 3 wave 3.3): tavern dice (Pig), a tavern card game
//! (In-Between), Blackjack, Baccarat. The AI voices the opponent / dealer and may rename a game for the era; code owns
//! the seeded dice + cards (Mulberry32 from the campaign seed at rng_cursor, one draw per die or card, a fresh shoe
//! each hand), legal actions, fixed rules + payouts, bet limits (settlement table limit x coins held for the worst
//! case), the coins op (Records) at the end and one `gambling` practice entry per game. Pure state machine: new_game,
//! legal, apply, view; save-bound: limits, start, act, current, facts_lines; the open game in its own table.
//! Tuning + text: python/rpgtui/data/tavern_games.json. Twin: python rpgtui/games/tavern_games.py (vectors
//! data/tavern_games_vectors.json).
#![allow(dead_code)] // integration wires the callers (table view, commands, CODE FACTS)
use crate::core::pipeline::Mulberry32;
use crate::core::store::Save;
use rusqlite::{params, Connection, OptionalExtension};
use serde_json::{json, Value};
use std::path::Path;
use std::sync::{Arc, OnceLock};

pub(crate) fn d() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/tavern_games.json")).expect("tavern_games.json"))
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
fn name(game: &str) -> String { d()["names"][game].as_str().unwrap_or(game).to_string() }
fn nerve_of(k: &str) -> Option<i64> {
    d()["nerve"].as_array()?.iter().find(|x| x[0].as_str() == Some(k)).and_then(|x| x[1].as_i64())
}
fn games() -> Vec<String> { d()["games"].as_array().unwrap().iter().map(|g| g.as_str().unwrap().to_string()).collect() }

fn fill(t: &str, v: &[(&str, String)]) -> String {
    v.iter().fold(t.to_string(), |acc, (k, x)| acc.replace(&format!("{{{k}}}"), x))
}

const SCHEMA: &str = "CREATE TABLE IF NOT EXISTS tavern_game (id INTEGER PRIMARY KEY, state TEXT)";

/// ponytail: game.db only, no .md mirror: an open hand is lost on export (its bet never moved), add one if needed.
pub fn ensure_schema(c: &Connection) {
    let _ = c.execute(SCHEMA, []);
}

// ---------------------------------------------------------------- state access

fn gi(st: &Value, k: &str) -> i64 { st[k].as_i64().unwrap_or(0) }
fn gs(st: &Value, k: &str) -> String { st[k].as_str().unwrap_or("").to_string() }
fn arr(st: &Value, k: &str) -> Vec<i64> { st[k].as_array().map(|a| a.iter().filter_map(Value::as_i64).collect()).unwrap_or_default() }
fn push(st: &mut Value, k: &str, x: i64) {
    if let Some(a) = st[k].as_array_mut() {
        a.push(json!(x));
    }
}
fn done(st: &mut Value, result: &str, net: i64) {
    st["phase"] = json!("done");
    st["result"] = json!(result);
    st["net"] = json!(net);
}

// ---------------------------------------------------------------- cards + values

pub fn card_text(c: i64) -> String {
    format!("{}{}", d()["ranks"][(c % 13) as usize].as_str().unwrap_or("?"), d()["suits"][(c / 13) as usize].as_str().unwrap_or("?"))
}

/// Blackjack total: A = 1 or 11, faces 10.
pub fn bj_value(cards: &[i64]) -> i64 {
    let s: i64 = cards.iter().map(|c| (c % 13 + 1).min(10)).sum();
    if cards.iter().any(|c| c % 13 == 0) && s + 10 <= 21 { s + 10 } else { s }
}

/// Baccarat total: A = 1, 2-9 face, 10/J/Q/K = 0, mod 10.
pub fn bacc_value(cards: &[i64]) -> i64 {
    cards.iter().map(|c| if c % 13 < 9 { c % 13 + 1 } else { 0 }).sum::<i64>() % 10
}

/// In-Between rank value, ace high (2..14).
fn high(c: i64) -> i64 { if c % 13 == 0 { 14 } else { c % 13 + 1 } }

fn cs(cards: &[i64]) -> String { cards.iter().map(|c| card_text(*c)).collect::<Vec<_>>().join(" ") }
fn joined(v: &[i64], sep: &str) -> String { v.iter().map(i64::to_string).collect::<Vec<_>>().join(sep) }

/// The step's draws from the seeded stream (every u32 -> its die projection, so diceledger verify replays it).
struct Draw { rng: Mulberry32, proj: Vec<i64> }

impl Draw {
    fn new(seed: u32, cursor: i64) -> Self { Draw { rng: Mulberry32::new(seed, cursor as u32), proj: vec![] } }
    fn u(&mut self) -> u32 {
        let u = self.rng.next_u32();
        self.proj.push(((u as u64 * 6) >> 32) as i64 + 1);
        u
    }
    fn die(&mut self) -> i64 {
        self.u();
        *self.proj.last().unwrap()
    }
    fn card(&mut self, st: &mut Value) -> i64 {
        let decks = d()["decks"][gs(st, "game")].as_i64().unwrap_or(1);
        let dealt = arr(st, "dealt");
        let left = (decks * 52 - dealt.len() as i64) as u64;
        let mut r = ((self.u() as u64 * left) >> 32) as i64;
        for c in 0..52 {
            let l = decks - dealt.iter().filter(|x| **x == c).count() as i64;
            if r < l {
                push(st, "dealt", c);
                return c;
            }
            r -= l;
        }
        panic!("empty shoe")
    }
}

// ---------------------------------------------------------------- the games' steps

/// The opponent's turn: roll until a 1, the goal, or the nerve (hold).
fn pig_opp(st: &mut Value, dr: &mut Draw) {
    let mut pts = 0;
    st["opp_rolls"] = json!([]);
    loop {
        let x = dr.die();
        push(st, "opp_rolls", x);
        if x == 1 {
            return;
        }
        pts += x;
        let os = gi(st, "opp_score");
        if os + pts >= n("pig_goal") {
            st["opp_score"] = json!(os + pts);
            let stake = gi(st, "stake");
            return done(st, "lose", -stake);
        }
        if pts >= nerve_of(&gs(st, "nerve")).unwrap_or(15) {
            st["opp_score"] = json!(os + pts);
            return;
        }
    }
}

fn bj_dealer(st: &mut Value, dr: &mut Draw) {
    while bj_value(&arr(st, "dealer")) < 17 {
        // stands on all 17s (soft too)
        let c = dr.card(st);
        push(st, "dealer", c);
    }
    let (h, dv, stake) = (bj_value(&arr(st, "hero")), bj_value(&arr(st, "dealer")), gi(st, "stake"));
    if dv > 21 || h > dv {
        done(st, "win", stake)
    } else if h == dv {
        done(st, "push", 0)
    } else {
        done(st, "lose", -stake)
    }
}

fn baccarat(st: &mut Value, dr: &mut Draw) {
    for hand in ["player", "banker", "player", "banker"] {
        let c = dr.card(st);
        push(st, hand, c);
    }
    let (pv, bv) = (bacc_value(&arr(st, "player")), bacc_value(&arr(st, "banker")));
    if pv < 8 && bv < 8 {
        // no natural: the fixed third-card rules
        let mut p3 = None;
        if pv <= 5 {
            let c = dr.card(st);
            push(st, "player", c);
            p3 = Some(bacc_value(&[c]));
        }
        let draw = match p3 {
            None => bv <= 5,
            Some(p) => bv <= 2 || (bv == 3 && p != 8) || (bv == 4 && (2..=7).contains(&p)) || (bv == 5 && (4..=7).contains(&p)) || (bv == 6 && (6..=7).contains(&p)),
        };
        if draw {
            let c = dr.card(st);
            push(st, "banker", c);
        }
    }
    let (pv, bv) = (bacc_value(&arr(st, "player")), bacc_value(&arr(st, "banker")));
    let win = if pv > bv { "player" } else if bv > pv { "banker" } else { "tie" };
    let (bet, side) = (gi(st, "bet"), gs(st, "side"));
    if win == "tie" {
        if side == "tie" { done(st, "win", bet * n("tie_pays")) } else { done(st, "push", 0) }
    } else if side == win {
        done(st, "win", if win == "player" { bet } else { bet * n("banker_pct") / 100 })
    } else {
        done(st, "lose", -bet)
    }
}

// ---------------------------------------------------------------- pure state machine

/// The step's ledger entry (diceledger append shape + "expr"): its dice = the draws' die projections.
fn outcome(st: &Value, step: &str, dr: &Draw, before: usize) -> Vec<Value> {
    if dr.proj.is_empty() {
        return vec![];
    }
    let (what, total) = if gs(st, "game") == "dice" {
        (joined(&dr.proj, ","), dr.proj.iter().sum::<i64>())
    } else {
        let new = arr(st, "dealt")[before..].to_vec();
        (cs(&new), new.len() as i64)
    };
    let r = gs(st, "result");
    vec![json!({"expr": format!("{} {step}: {what}", gs(st, "game")), "dice": dr.proj, "opp_dice": [], "capability": 0,
        "situational": 0, "opposed_by": "", "target": 0, "total": total, "degree": if r.is_empty() { "play".to_string() } else { r }})]
}

/// A fresh game (bet already checked by the caller). Deals / rolls what the game deals up front.
pub fn new_game(game: &str, bet: i64, seed: u32, cursor: i64, title: &str, opponent: &str, nerve: &str) -> Value {
    let mut st = json!({"game": game, "title": if title.is_empty() { name(game) } else { title.to_string() }, "opponent": opponent,
        "bet": bet, "stake": bet, "cursor": cursor, "phase": "play", "result": "", "net": 0, "dealt": [], "rolls": []});
    let mut dr = Draw::new(seed, cursor);
    match game {
        "dice" => {
            st["nerve"] = json!(if nerve_of(nerve).is_some() { nerve.to_string() } else { s("default_nerve") });
            for k in ["hero_score", "opp_score", "turn_pts"] {
                st[k] = json!(0);
            }
            st["hero_rolls"] = json!([]);
            st["opp_rolls"] = json!([]);
            let first = if dr.die() <= 3 { "hero" } else { "opp" };
            st["first"] = json!(first);
            if first == "opp" {
                pig_opp(&mut st, &mut dr);
            }
        }
        "cards" => {
            let a = dr.card(&mut st);
            let b = dr.card(&mut st);
            st["posts"] = json!([a, b]);
            st["third"] = json!([]);
            if (high(a) - high(b)).abs() <= 1 {
                done(&mut st, "push", 0);
            }
        }
        "blackjack" => {
            st["hero"] = json!([]);
            st["dealer"] = json!([]);
            for hand in ["hero", "dealer", "hero", "dealer"] {
                let c = dr.card(&mut st);
                push(&mut st, hand, c);
            }
            let (hn, dn) = (bj_value(&arr(&st, "hero")) == 21, bj_value(&arr(&st, "dealer")) == 21);
            if hn && dn {
                done(&mut st, "push", 0);
            } else if hn {
                let p = &d()["bj_pays"];
                done(&mut st, "natural", bet * p[0].as_i64().unwrap_or(3) / p[1].as_i64().unwrap_or(2));
            } else if dn {
                done(&mut st, "lose", -bet);
            }
        }
        _ => {
            st["phase"] = json!("bet");
            st["side"] = json!("");
            st["player"] = json!([]);
            st["banker"] = json!([]);
        }
    }
    st["cursor"] = json!(cursor + dr.proj.len() as i64);
    st["rolls"] = json!(outcome(&st, "deal", &dr, 0));
    st
}

/// The actions open now; `have` = coins held (raise / double need the worst case covered).
pub fn legal(st: &Value, have: i64) -> Vec<String> {
    if gs(st, "phase") == "done" {
        return vec![];
    }
    let bet = gi(st, "bet");
    let v: Vec<&str> = match gs(st, "game").as_str() {
        "dice" => {
            let mut v = vec!["roll"];
            if gi(st, "turn_pts") > 0 {
                v.push("hold");
            }
            v
        }
        "cards" => {
            let mut v = vec!["play", "fold"];
            if have >= 4 * bet {
                v.push("raise");
            }
            v
        }
        "blackjack" => {
            let mut v = vec!["hit", "stand"];
            if arr(st, "hero").len() == 2 && have >= 2 * bet {
                v.push("double");
            }
            v
        }
        _ => vec!["player", "banker", "tie"],
    };
    v.into_iter().map(String::from).collect()
}

/// One action -> the new state (draws from st.cursor; `rolls` = this step's ledger entries) or {error}.
pub fn apply(st0: &Value, action: &str, seed: u32, have: i64) -> Value {
    let ok = legal(st0, have);
    if !ok.iter().any(|a| a == action) {
        let l = if ok.is_empty() { "none".to_string() } else { ok.join(", ") };
        return json!({"error": fill(&s("err_action"), &[("action", action.into()), ("legal", l)])});
    }
    let mut st = st0.clone();
    let before = arr(st0, "dealt").len();
    let mut dr = Draw::new(seed, gi(st0, "cursor"));
    match gs(&st, "game").as_str() {
        "dice" => {
            if action == "hold" {
                st["hero_score"] = json!(gi(&st, "hero_score") + gi(&st, "turn_pts"));
                st["turn_pts"] = json!(0);
                pig_opp(&mut st, &mut dr);
            } else {
                if gi(&st, "turn_pts") == 0 {
                    st["hero_rolls"] = json!([]);
                }
                let x = dr.die();
                push(&mut st, "hero_rolls", x);
                st["turn_pts"] = json!(if x == 1 { 0 } else { gi(&st, "turn_pts") + x });
                if gi(&st, "hero_score") + gi(&st, "turn_pts") >= n("pig_goal") {
                    st["hero_score"] = json!(gi(&st, "hero_score") + gi(&st, "turn_pts"));
                    st["turn_pts"] = json!(0);
                    let stake = gi(&st, "stake");
                    done(&mut st, "win", stake);
                } else if x == 1 {
                    pig_opp(&mut st, &mut dr);
                }
            }
        }
        "cards" => {
            let bet = gi(&st, "bet");
            if action == "fold" {
                done(&mut st, "fold", -((bet + 1) / 2));
            } else {
                let stake = bet * if action == "raise" { 2 } else { 1 };
                st["stake"] = json!(stake);
                let c = dr.card(&mut st);
                st["third"] = json!([c]);
                let p = arr(&st, "posts");
                let (lo, hi) = (high(p[0]).min(high(p[1])), high(p[0]).max(high(p[1])));
                let v = high(c);
                if lo < v && v < hi {
                    done(&mut st, "win", stake)
                } else if v == lo || v == hi {
                    done(&mut st, "lose", -2 * stake)
                } else {
                    done(&mut st, "lose", -stake)
                }
            }
        }
        "blackjack" => {
            if action == "double" {
                st["stake"] = json!(2 * gi(&st, "bet"));
            }
            if action == "hit" || action == "double" {
                let c = dr.card(&mut st);
                push(&mut st, "hero", c);
            }
            let h = bj_value(&arr(&st, "hero"));
            if h > 21 {
                let stake = gi(&st, "stake");
                done(&mut st, "lose", -stake);
            } else if action != "hit" || h == 21 {
                bj_dealer(&mut st, &mut dr);
            }
        }
        _ => {
            st["side"] = json!(action);
            st["phase"] = json!("play");
            baccarat(&mut st, &mut dr);
        }
    }
    st["cursor"] = json!(gi(&st, "cursor") + dr.proj.len() as i64);
    st["rolls"] = json!(outcome(&st, action, &dr, before));
    st
}

/// One-line table view (the dealer's hole card stays hidden until the hand is done).
pub fn view(st: &Value) -> String {
    let fin = gs(st, "phase") == "done";
    match gs(st, "game").as_str() {
        "dice" => format!("you {} (this turn {}: {}), them {} (last turn {}), goal {}", gi(st, "hero_score"), gi(st, "turn_pts"),
            joined(&arr(st, "hero_rolls"), ","), gi(st, "opp_score"), joined(&arr(st, "opp_rolls"), ","), n("pig_goal")),
        "cards" => {
            let t = arr(st, "third");
            format!("posts {}{}", cs(&arr(st, "posts")), if t.is_empty() { String::new() } else { format!(", third {}", cs(&t)) })
        }
        "blackjack" => {
            let (h, dl) = (arr(st, "hero"), arr(st, "dealer"));
            let dealer = if fin { dl } else { dl.into_iter().take(1).collect() };
            format!("you {} ({}), dealer {}{} ({})", cs(&h), bj_value(&h), cs(&dealer), if fin { "" } else { " + hidden" }, bj_value(&dealer))
        }
        _ if gs(st, "phase") == "bet" => "bets open: player, banker or tie".into(),
        _ => {
            let (p, b) = (arr(st, "player"), arr(st, "banker"));
            format!("bet {}; player {} ({}), banker {} ({})", gs(st, "side"), cs(&p), bacc_value(&p), cs(&b), bacc_value(&b))
        }
    }
}

/// The game's fixed rules, for the table view / the AI's banter ask.
pub fn rules(game: &str) -> String {
    let nerves: Vec<String> = d()["nerve"].as_array().into_iter().flatten().map(|x| x[1].to_string()).collect();
    let p = &d()["bj_pays"];
    fill(d()["rules"][game].as_str().unwrap_or(""), &[("goal", n("pig_goal").to_string()), ("nerve", nerves.join("/")),
        ("decks", d()["decks"][game].as_i64().unwrap_or(1).to_string()), ("bj", format!("{}:{}", p[0], p[1])),
        ("banker", n("banker_pct").to_string()), ("tie", n("tie_pays").to_string())])
}

// ---------------------------------------------------------------- save-bound (helpers = trade.rs's private ones)

fn db(root: &Path) -> Option<Arc<Save>> {
    let save = crate::core::store::save_of(root)?;
    ensure_schema(&save.con());
    Some(save)
}

fn template(save: &Save) -> Value {
    let era = save.meta("world_era").unwrap_or_else(|| default_era().to_string());
    crate::world::world::template(&era).or_else(|| crate::world::world::template(default_era())).unwrap_or(Value::Null)
}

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

/// (resource key, amount) of the hero's money in STATE resources (python needs._coins).
fn coins(m: &[(String, String)]) -> (String, Option<i64>) {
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

/// {limit (the table's, by settlement size), have, key (coins resource or ""), coin (name), era} or {error}.
pub fn limits(root: &Path) -> Value {
    let Some(save) = db(root) else { return json!({"error": s("err_no_world")}) };
    let (st, t) = (state(root), template(&save));
    let (key, have) = coins(&st);
    let unit = t["services"]["meal"]["tiers"][0][1].as_i64().unwrap_or(1);
    let pid = crate::world::world::find(&save, &crate::world::world::here(&sget(&st, "position")));
    let size = crate::world::world::place(&save, &settlement(&save, &pid)).map(|p| p.size).unwrap_or_default();
    let pct = t["sizes"].as_array().into_iter().flatten().find(|x| x[0].as_str() == Some(size.as_str())).and_then(|x| x[1].as_i64()).unwrap_or(100);
    let coin = if key.is_empty() { t["coin"].as_str().unwrap_or("").to_string() } else { key.clone() };
    let lim = ((unit * n("limit_meals") * pct + 50) / 100).max(1);
    // skill-ladder.md access: the high-stakes table
    let high = crate::power::ladder::allowed(root, &sk()["access"]["high_stakes"], "")["ok"].as_bool().unwrap_or(false);
    json!({"limit": lim * if high { sk()["high_stakes_mult"].as_i64().unwrap_or(1) } else { 1 }, "have": have.unwrap_or(0),
        "key": key, "coin": coin, "era": t["label"].as_str().unwrap_or(""), "high": high})
}

/// The open game's state, else None.
pub fn current(root: &Path) -> Option<Value> {
    let save = db(root)?;
    let txt: Option<String> = save.con().query_row("SELECT state FROM tavern_game WHERE id=1", [], |r| r.get(0)).optional().ok().flatten();
    txt.and_then(|t| serde_json::from_str(&t).ok())
}

fn cursor_of(root: &Path, cursor: Option<i64>) -> i64 {
    cursor.unwrap_or_else(|| int_of(&sget(&state(root), "rng_cursor")).unwrap_or(0))
}

/// Store or close the game; a finished game -> the coins op (Records), the practice entry, the note.
fn result(root: &Path, save: &Save, mut st: Value, lim: &Value) -> Value {
    let fin = gs(&st, "phase") == "done";
    if fin && gi(&st, "net") > 0 {   // skillfx modifiers on the payout tunables (blackjack natural, banker, tie)
        let (b, side) = (gi(&st, "bet"), gs(&st, "side"));
        let fx = |h: &str, base: i64| crate::power::skillfx::vali(root, &format!("tavern_games.{h}"), base, None);
        if gs(&st, "result") == "natural" {
            let p = &d()["bj_pays"];
            st["net"] = json!((b * fx("bj_pays", p[0].as_i64().unwrap_or(3))).div_euclid(p[1].as_i64().unwrap_or(2).max(1)));
        } else if side == "tie" {
            st["net"] = json!(b * fx("tie_pays", n("tie_pays")));
        } else if side == "banker" {
            st["net"] = json!((b * fx("banker_pct", n("banker_pct"))).div_euclid(100));
        }
    }
    let (key, net, title) = (lim["key"].as_str().unwrap_or("").to_string(), gi(&st, "net"), gs(&st, "title"));
    let (mut ops, mut prac, mut note) = (vec![], vec![], String::new());
    if fin {
        if net != 0 && !key.is_empty() {
            ops.push(json!({"op": "stat", "key": key, "delta": net, "why": format!("{title} (tavern game, code)")}));
        }
        let lv = crate::power::ladder::level(root, sk()["info"].as_str().unwrap_or(""), "");
        let skill = match lv["skill"].as_str().unwrap_or("") { "" => sk()["practice"].as_str().unwrap_or("gambling").to_string(), x => x.to_string() };
        prac.push(json!({"actor": crate::power::practice::hero_id(root), "skill": skill, "minutes": n("practice_minutes"), "kind": "use"}));
        let opp = gs(&st, "opponent");
        note = fill(&s("note"), &[("title", title.clone()), ("game", name(&gs(&st, "game"))),
            ("opponent", if opp.is_empty() { s("note_vs_house") } else { opp }),
            ("result", d()["results"][gs(&st, "result")].as_str().unwrap_or("").into()), ("net", format!("{net:+}")),
            ("coin", lim["coin"].as_str().unwrap_or("").into())]);
    }
    let body = st.to_string();
    let _ = save.tx(|c| {
        let e = |x: rusqlite::Error| x.to_string();
        c.execute("DELETE FROM tavern_game WHERE id=1", []).map_err(e)?;
        if !fin {
            c.execute("INSERT INTO tavern_game(id, state) VALUES (1, ?1)", params![body]).map_err(e)?;
        }
        Ok(())
    });
    let rolls = st["rolls"].clone();
    let drawn: usize = rolls.as_array().into_iter().flatten()
        .map(|o| o["dice"].as_array().map_or(0, Vec::len) + o["opp_dice"].as_array().map_or(0, Vec::len)).sum();
    json!({"state": st, "legal": legal(&st, gi(lim, "have")), "view": view(&st), "rolls": rolls, "drawn": drawn,
        "cursor": gi(&st, "cursor"), "done": fin, "ops": ops, "practice": prac, "note": note})
}

/// Sit down at a game. -> {state, legal, view, rolls, drawn, cursor, done, ops, practice, note} or {error} (nothing
/// changed, no draws). `title` / `opponent` / `nerve` come from the AI (era name, npc id, Pig daring).
#[allow(clippy::too_many_arguments)]
pub fn start(root: &Path, game: &str, bet: i64, title: &str, opponent: &str, nerve: &str, seed: Option<u32>, cursor: Option<i64>) -> Value {
    let lim = limits(root);
    if lim.get("error").is_some() {
        return lim;
    }
    if !games().iter().any(|g| g == game) {
        return json!({"error": fill(&s("err_game"), &[("game", game.into()), ("list", games().join(", "))])});
    }
    if let Some(o) = current(root) {
        return json!({"error": fill(&s("err_open"), &[("title", gs(&o, "title"))])});
    }
    if lim["key"].as_str().unwrap_or("").is_empty() {
        return json!({"error": s("err_no_coins")});
    }
    let title: String = title.split_whitespace().collect::<Vec<_>>().join(" ").chars().take(n("title_max") as usize).collect::<String>().trim().to_string();
    let w = d()["worst_loss"][game].as_i64().unwrap_or(1);
    let mx = gi(&lim, "limit").min(gi(&lim, "have").div_euclid(w));
    if bet < 1 || bet > mx {
        return json!({"error": fill(&s("err_bet"), &[("max", mx.max(0).to_string()), ("coin", gs(&lim, "coin")),
            ("limit", gi(&lim, "limit").to_string()), ("have", gi(&lim, "have").to_string()),
            ("title", if title.is_empty() { name(game) } else { title.clone() }), ("worst", w.to_string())])});
    }
    let seed = seed.unwrap_or_else(|| crate::games::diceledger::seed_of(root));
    let st = new_game(game, bet, seed, cursor_of(root, cursor), &title, opponent.trim(), nerve);
    let Some(save) = db(root) else { return json!({"error": s("err_no_world")}) };
    result(root, &save, st, &lim)
}

/// One action on the open game (same result shape as start) or {error}. Draws from max(the game's cursor, `cursor` /
/// STATE rng_cursor), so a cursor that was not saved back never replays a card.
pub fn act(root: &Path, action: &str, seed: Option<u32>, cursor: Option<i64>) -> Value {
    let lim = limits(root);
    if lim.get("error").is_some() {
        return lim;
    }
    let Some(mut st) = current(root) else { return json!({"error": s("err_none")}) };
    st["cursor"] = json!(gi(&st, "cursor").max(cursor_of(root, cursor)));
    let seed = seed.unwrap_or_else(|| crate::games::diceledger::seed_of(root));
    if action == "read" || action == "cheat" {
        return skill_act(root, st, action, seed, &lim);
    }
    let nxt = apply(&st, action, seed, gi(&lim, "have"));
    if nxt.get("error").is_some() {
        return nxt;
    }
    let Some(save) = db(root) else { return json!({"error": s("err_no_world")}) };
    result(root, &save, nxt, &lim)
}

/// skillfx.md must-fix 5: a skill use's game op on the open table (sizes already clamped to the skill's envelope): act
/// peek (the next n draws, nothing drawn), swap (the hero's last card / the last post redrawn), extra_die (Pig: one more
/// die onto the turn, a 1 adds nothing). -> start/act result shape | {ops, note} (peek) | {story} | {error}.
pub fn apply_system(root: &Path, op: &Value, cursor: Option<u32>) -> Value {
    let act = op["act"].as_str().unwrap_or("").trim().to_lowercase();
    let lim = limits(root);
    if lim.get("error").is_some() {
        return lim;
    }
    let Some(mut st) = current(root) else { return json!({"error": s("err_none")}) };
    let seed = crate::games::diceledger::seed_of(root);
    let k = crate::power::skillfx::sys_n(op, &["n", "qty", "amount"], 1).max(1);
    st["cursor"] = json!(gi(&st, "cursor").max(cursor_of(root, cursor.map(i64::from))));
    let game = gs(&st, "game");
    if act == "peek" {
        let (mut tmp, mut dr) = (st.clone(), Draw::new(seed, gi(&st, "cursor")));
        let got: Vec<String> = (0..k).map(|_| if game == "dice" { dr.die().to_string() } else { card_text(dr.card(&mut tmp)) }).collect();
        return json!({"ops": [], "note": crate::power::skillfx::sys_text("sys_peek", &[("title", &gs(&st, "title")), ("list", &got.join(", "))])});
    }
    if gs(&st, "phase") == "done" {
        return json!({"error": s("err_none")});
    }
    let (before, mut dr) = (arr(&st, "dealt").len(), Draw::new(seed, gi(&st, "cursor")));
    if act == "swap" && (game == "blackjack" || game == "cards") {
        let hand = if game == "blackjack" { "hero" } else { "posts" };
        let c = dr.card(&mut st);
        match st[hand].as_array_mut() {
            Some(h) if !h.is_empty() => *h.last_mut().unwrap() = json!(c),
            _ => return json!({"story": true}),
        }
        if game == "blackjack" && bj_value(&arr(&st, "hero")) > 21 {
            let stake = gi(&st, "stake");
            done(&mut st, "lose", -stake);
        }
    } else if act == "extra_die" && game == "dice" {
        let x = dr.die();
        st["turn_pts"] = json!(gi(&st, "turn_pts") + if x == 1 { 0 } else { x });
    } else {
        return json!({"story": true});
    }
    st["cursor"] = json!(gi(&st, "cursor") + dr.proj.len() as i64);
    st["rolls"] = json!(outcome(&st, &act, &dr, before));
    let Some(save) = db(root) else { return json!({"error": s("err_no_world")}) };
    result(root, &save, st, &lim)
}

// ---------------------------------------------------------------- the skill ladder at the table (skill-ladder.md)

fn sk() -> &'static Value { &d()["skills"] }
fn hint(k: &str) -> String { d()["hints"][k].as_str().unwrap_or("").to_string() }

/// What the hero's gamble rank lets them see (info tiers): odds (1), the best move (2), hidden info (3).
pub fn hints(root: &Path, st: &Value) -> Vec<String> {
    let tier = crate::power::ladder::info_tier(root, sk()["info"].as_str().unwrap_or(""), "");
    if tier < 1 || gs(st, "phase") == "done" {
        return vec![];
    }
    let mut out = vec![];
    match gs(st, "game").as_str() {
        "dice" => {
            let (hs, tp, goal) = (gi(st, "hero_score"), gi(st, "turn_pts"), n("pig_goal"));
            out.push(fill(&hint("dice_odds"), &[("need", (goal - hs - tp).to_string())]));
            if tier >= 2 {
                out.push(hint(if tp >= 20 || hs + tp >= goal { "dice_hold" } else { "dice_roll" }));
            }
            if tier >= 3 {
                out.push(fill(&hint("dice_nerve"), &[("nerve", gs(st, "nerve"))]));
            }
        }
        "cards" => {
            let p = arr(st, "posts");
            let (lo, hi) = (high(p[0]).min(high(p[1])), high(p[0]).max(high(p[1])));
            let win = (hi - lo - 1).max(0);
            out.push(fill(&hint("cards_odds"), &[("pct", (win * 100 / 13).to_string())]));
            if tier >= 2 {
                out.push(hint(if win >= 7 { "cards_play" } else { "cards_fold" }));
            }
        }
        "blackjack" => {
            let (hero, dl) = (arr(st, "hero"), arr(st, "dealer"));
            let (h, up) = (bj_value(&hero), bj_value(&dl[..dl.len().min(1)]));
            let pct = if h > 11 { ((h - 8) * 100 / 13).clamp(0, 100) } else { 0 };
            out.push(fill(&hint("bj_odds"), &[("pct", pct.to_string())]));
            if tier >= 2 {
                let k = if h >= 17 || (h >= 13 && (2..=6).contains(&up)) || (h == 12 && (4..=6).contains(&up)) { "bj_stand" }
                    else if (h == 10 || h == 11) && hero.len() == 2 { "bj_double" } else { "bj_hit" };
                out.push(hint(k));
            }
            if tier >= 3 && dl.len() > 1 {
                out.push(hint(if bj_value(&dl[1..2]) >= 10 { "bj_hole_high" } else { "bj_hole_low" }));
            }
        }
        _ if gs(st, "phase") == "bet" => {
            out.push(hint("bacc_odds"));
            if tier >= 2 {
                out.push(hint("bacc_best"));
            }
        }
        _ => {}
    }
    out
}

/// `read` (once a game: read_people vs the opponent -> a tell) or `cheat` (sleight, needs the access rank; an opposed
/// risky roll: clean = the hand is won, noticed = trust lost, caught = thrown out, the stake lost, maybe a fight). The
/// roll joins the ledger like any draw; the consequences are Records ops (data: skills.caught).
fn skill_act(root: &Path, mut st: Value, action: &str, seed: u32, lim: &Value) -> Value {
    let opp_id = gs(&st, "opponent");
    let opp = if opp_id.is_empty() { s("note_vs_house") } else { opp_id.clone() };
    let (rank, cur) = (sk()["house_rank"].as_i64().unwrap_or(2), gi(&st, "cursor") as u32);
    let r = if action == "read" {
        if st["read"].as_str().is_some_and(|x| !x.is_empty()) {
            return json!({"error": hint("read_done")});
        }
        crate::power::ladder::read(root, sk()["read"].as_str().unwrap_or(""), rank, seed, cur, "", &opp_id)
    } else {
        let ok = crate::power::ladder::allowed(root, &sk()["access"]["cheat"], "");
        if ok["ok"] != true {
            return json!({"error": ok["reason"]});
        }
        crate::power::ladder::risky(root, sk()["cheat"].as_str().unwrap_or(""), rank, seed, cur, "", &opp_id)
    };
    if r.get("error").is_some() {
        return r;
    }
    st["cursor"] = r["cursor"].clone();
    st["rolls"] = r["rolls"].clone();
    let mut ops = vec![];
    let mut note;
    if action == "read" {
        let rv = r["reveal"].as_str().unwrap_or("none").to_string();
        st["read"] = json!(rv);
        note = fill(&hint(&format!("read_{rv}")), &[("opponent", opp.clone()), ("nerve", gs(&st, "nerve"))]);
    } else {
        let out = r["outcome"].as_str().unwrap_or("").to_string();
        let cons = &sk()["caught"][out.as_str()];
        note = fill(&hint(&format!("cheat_{out}")), &[("opponent", opp.clone())]);
        let stake = gi(&st, "stake");
        if out == "clean" {
            done(&mut st, "win", stake);
        } else if out == "caught" && cons["thrown_out"].as_bool().unwrap_or(false) {
            done(&mut st, "lose", -stake);
        }
        let standing = cons["standing"].as_f64().unwrap_or(0.0);
        if standing != 0.0 && !opp_id.is_empty() {
            let f = crate::social::situation::facts(root, Some(0));
            let (_, ax) = crate::social::situation::disposition(&f, &opp_id);
            let t0 = ax.and_then(|a| a.iter().find(|(k, _)| k == "trust")).map_or(0.0, |x| x.1);
            let trust = (t0 + standing / 100.0).max(-1.0);
            ops.push(json!({"op": "row", "file": "RELATIONSHIPS.md", "values": {"source": opp_id, "target": crate::social::trade::d()["hero_target"],
                "trust": format!("{trust:.2}")}, "why": "caught cheating (tavern game, code)"}));
        }
        if cons["fight_chance"].as_i64().unwrap_or(0) != 0 {
            note += &format!(" {}", hint("cheat_fight"));
        }
    }
    let Some(save) = db(root) else { return json!({"error": s("err_no_world")}) };
    let mut res = result(root, &save, st, lim);
    ops.extend(res["ops"].as_array().cloned().unwrap_or_default());
    res["ops"] = json!(ops);
    let rn = res["note"].as_str().unwrap_or("").to_string();
    res["note"] = json!(if rn.is_empty() { note } else { format!("{note}\n{rn}") });
    res
}

/// CODE FACTS: the era's games + table limit, and the open game (view + legal actions).
pub fn facts_lines(root: &Path) -> String {
    let lim = limits(root);
    if lim.get("error").is_some() {
        return String::new();
    }
    let list: Vec<String> = games().iter().map(|g| fill(&s("facts_game"), &[("game", g.clone()), ("name", name(g))])).collect();
    let mut lines = vec![fill(&s("facts_head"), &[("era", gs(&lim, "era")), ("max", gi(&lim, "limit").to_string()),
        ("coin", gs(&lim, "coin")), ("have", gi(&lim, "have").to_string()), ("list", list.join("; "))])];
    if let Some(st) = current(root) {
        let opp = gs(&st, "opponent");
        lines.push(fill(&s("facts_open"), &[("title", gs(&st, "title")), ("game", name(&gs(&st, "game"))),
            ("opponent", if opp.is_empty() { s("note_vs_house") } else { opp }), ("bet", gi(&st, "bet").to_string()),
            ("stake", gi(&st, "stake").to_string()), ("view", view(&st)), ("legal", legal(&st, gi(&lim, "have")).join(", "))]));
    }
    lines.join("\n")
}

// ---------------------------------------------------------------- tests (parity with tavern_games.py)

#[cfg(test)]
mod tests {
    use super::*;
    const V: &str = include_str!("../../../python/rpgtui/data/tavern_games_vectors.json");

    fn ints(v: &Value) -> Vec<i64> { v.as_array().unwrap().iter().map(|x| x.as_i64().unwrap()).collect() }

    /// A scripted game: new_game, then the actions in order (stops when done or on an error). Twin: python _play.
    fn play(c: &Value) -> Vec<Value> {
        let st_s = |k: &str| c[k].as_str().unwrap_or("").to_string();
        let seed = c["seed"].as_u64().unwrap() as u32;
        let mut st = new_game(&st_s("game"), c["bet"].as_i64().unwrap(), seed, c["cursor"].as_i64().unwrap(), &st_s("title"), &st_s("opponent"), &st_s("nerve"));
        let mut out = vec![st.clone()];
        for a in c["actions"].as_array().unwrap() {
            if gs(&st, "phase") == "done" {
                break;
            }
            st = apply(&st, a.as_str().unwrap(), seed, c["have"].as_i64().unwrap());
            out.push(st.clone());
            if st.get("error").is_some() {
                break;
            }
        }
        out
    }

    #[test]
    fn tavern_values() {
        let v: Value = serde_json::from_str(V).unwrap();
        for c in v["card_text"].as_array().unwrap() {
            assert_eq!(card_text(c[0].as_i64().unwrap()), c[1].as_str().unwrap(), "{c}");
        }
        for c in v["bj_value"].as_array().unwrap() {
            assert_eq!(bj_value(&ints(&c[0])), c[1].as_i64().unwrap(), "{c}");
        }
        for c in v["bacc_value"].as_array().unwrap() {
            assert_eq!(bacc_value(&ints(&c[0])), c[1].as_i64().unwrap(), "{c}");
        }
        for g in games() {
            assert_eq!(json!(rules(&g)), v["want"]["rules"][&g], "rules {g}");
        }
    }

    #[test]
    fn tavern_games_scripted() {
        let v: Value = serde_json::from_str(V).unwrap();
        for (i, c) in v["games"].as_array().unwrap().iter().enumerate() {
            let got = play(c);
            assert_eq!(json!(got), v["want"]["games"][i], "game {i}");
            let views: Vec<String> = got.iter().filter(|s| s.get("error").is_none()).map(view).collect();
            assert_eq!(json!(views), v["want"]["views"][i], "views {i}");
        }
    }

    #[test]
    fn tavern_scenario() {
        let v: Value = serde_json::from_str(V).unwrap();
        let (sc, w) = (&v["scenario"], &v["want"]);
        let (sd, c) = (Some(sc["seed"].as_u64().unwrap() as u32), Some(sc["cursor"].as_i64().unwrap()));
        let dir = std::env::temp_dir().join(format!("lb_tavern_{}", std::process::id())).join("vale");
        let _ = std::fs::remove_dir_all(&dir);
        let save = crate::core::store::Save::open(&dir).unwrap();
        assert!(crate::world::world::store_world(&save, &v["world"], None).unwrap().is_empty());
        for (name, text) in sc["files"].as_object().unwrap() {
            crate::core::store::write(&dir.join(name), text.as_str().unwrap()).unwrap();
        }
        let chk = |k: &str, got: Value| assert_eq!(got, w[k], "{k}");
        chk("limits", limits(&dir));
        chk("bad_game", start(&dir, "poker", 5, "", "", "", sd, c));
        chk("bad_bet", start(&dir, "cards", 25, "", "", "", sd, c));
        chk("start", start(&dir, "blackjack", 10, "Twenty-One", "npc:grub", "", sd, c));
        chk("start_again", start(&dir, "dice", 5, "", "", "", sd, c));
        chk("facts_open", json!(facts_lines(&dir)));
        chk("bad_action", act(&dir, "roll", sd, c));
        let mut acts = vec![];
        for a in sc["actions"].as_array().unwrap() {
            let r = act(&dir, a.as_str().unwrap(), sd, c); // a stale cursor: the game's own cursor wins
            let stop = r["done"].as_bool() == Some(true) || r.get("error").is_some();
            acts.push(r);
            if stop {
                break;
            }
        }
        chk("acts", json!(acts));
        chk("after", json!(current(&dir)));
        chk("facts", json!(facts_lines(&dir)));
        save.close();
        drop(save);
        crate::core::store::rm_tree(dir.parent().unwrap());
    }
}
