//! Reward proportionality, A0 (docs/features/reward-proportionality.md). The mirror of the LOOT-01 cap: a FLOOR.
//! Code sizes a deed (quest rank, a boss beaten, an arc climax, dungeon / tower depth, days invested) into a tier
//! minor / major / epic / legendary; each tier has a reward floor (DP x the dial's dp_pct, a headline item rarity or
//! skillfx envelope step, a title at epic+). The AI invents WHAT; code checks SIZE: under the floor -> owed + one
//! referee nudge; the next commit still short -> code lifts the numbers. Tuning + text: python/rpgtui/data/rewards.json.
//! Twin: python rpgtui/power/rewards.py (vectors data/rewards_vectors.json).
use crate::core::records::{self, J};
use serde_json::{json, Value};
use std::path::Path;
use std::sync::{Mutex, OnceLock};

fn d() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/rewards.json")).expect("rewards.json"))
}

fn t(k: &str) -> String { d()["text"][k].as_str().unwrap_or("").to_string() }
fn tiers() -> Vec<String> { d()["tiers"].as_array().into_iter().flatten().filter_map(|x| x.as_str().map(String::from)).collect() }

/// This commit's deeds ({deed, what, tier}) + payments ({rarity, item} | {title} | {skill}); cleared at each commit's
/// start. ponytail: process memory like engine SKILL_EVENTS (one campaign per process).
static EVENTS: Mutex<Vec<Value>> = Mutex::new(Vec::new());

fn ev() -> std::sync::MutexGuard<'static, Vec<Value>> { EVENTS.lock().unwrap_or_else(|p| p.into_inner()) }

pub fn clear_events() { ev().clear(); }

fn fill(s: &str, v: &[(&str, String)]) -> String {
    v.iter().fold(s.to_string(), |a, (k, x)| a.replace(&format!("{{{k}}}"), x))
}

/// python `_int`: a whole number >= 0 written as digits (an int, or a string of digits); anything else 0.
fn int(v: &Value) -> i64 {
    match v {
        Value::Number(n) => n.as_i64().filter(|x| *x >= 0).unwrap_or(0),
        Value::String(s) if !s.trim().is_empty() && s.trim().bytes().all(|b| b.is_ascii_digit()) => s.trim().parse().unwrap_or(0),
        _ => 0,
    }
}

fn step(n: i64, table: &Value) -> i64 {
    table.as_array().into_iter().flatten().filter(|x| n >= x[0].as_i64().unwrap_or(0)).map(|x| x[1].as_i64().unwrap_or(0)).max().unwrap_or(0)
}

fn rar(r: &str) -> i64 { crate::items::loot::rar().iter().position(|x| x == r).map_or(-1, |i| i as i64) }
fn ti(tier: &str) -> i64 { tiers().iter().position(|x| x == tier).map_or(-1, |i| i as i64) }

// ---------------------------------------------------------------- tiers + floors

/// {quest_rank?, boss?, climax?, depth?, days?} -> the highest tier any fact reaches (minor at least).
pub fn deed_tier(f: &Value) -> String {
    let qr = int(&f["quest_rank"]);
    let q = &d()["quest_rank"];
    let ql = q.as_array().map_or(0, Vec::len) as i64;
    let s = [if qr > 0 { q[(qr.min(ql) - 1) as usize].as_i64().unwrap_or(0) } else { 0 },
             if f["boss"] == json!(true) { d()["boss"].as_i64().unwrap_or(0) } else { 0 },
             if f["climax"] == json!(true) { d()["climax"].as_i64().unwrap_or(0) } else { 0 },
             step(int(&f["depth"]), &d()["depth"]), step(int(&f["days"]), &d()["days"])].into_iter().max().unwrap_or(0);
    let ts = tiers();
    ts[(s as usize).min(ts.len() - 1)].clone()
}

/// The tier's reward floor {dp, rarity, skill, title}; dp x the dial's dp_pct / 100 (the dial never cuts).
pub fn floors(tier: &str, level: &str) -> Value {
    let mut f = d()["floors"][tier].clone();
    let pct = d()["dp_pct"][level].as_i64().unwrap_or(100);
    f["dp"] = json!(f["dp"].as_i64().unwrap_or(0) * pct / 100);
    f
}

/// THE SKILLFX HOOK: the least skillfx envelope index (rank + flaw steps, 0-7) a skill reward for a deed of `tier` must
/// reach; 0 = no floor ('' or unknown tier). Legendary = 5 (Master: signature grade).
pub fn skill_floor(tier: &str) -> i64 {
    d()["floors"].get(tier).and_then(|f| f["skill"].as_i64()).unwrap_or(0)
}

fn rows(root: &Path) -> Vec<Value> {
    let text = std::fs::read_to_string(root.join(d()["file"].as_str().unwrap_or("REWARDS.md"))).unwrap_or_default().replace("\r\n", "\n");
    let lines: Vec<&str> = text.split('\n').collect();
    let mut out = Vec::new();
    for tb in records::tables(&text) {
        if ["deed", "tier", "state"].iter().all(|c| tb.head.iter().any(|h| h == c)) {
            for &i in &tb.rows {
                let m: serde_json::Map<String, Value> = tb.head.iter().cloned().zip(records::cells(lines[i]).into_iter().map(Value::String)).collect();
                out.push(Value::Object(m));
            }
        }
    }
    out
}

/// REWARDS.md rows still owed (the latest row per deed decides), in first-seen order like python's dict.
pub fn owed(root: &Path) -> Vec<Value> {
    let mut last: Vec<(String, Value)> = Vec::new();
    for r in rows(root) {
        let k = r["deed"].as_str().unwrap_or("").to_string();
        match last.iter_mut().find(|(x, _)| *x == k) { Some(e) => e.1 = r, None => last.push((k, r)) }
    }
    last.into_iter().map(|x| x.1).filter(|r| r["state"] == "owed" && ti(r["tier"].as_str().unwrap_or("")) >= 0).collect()
}

/// The highest tier among the owed deeds + this commit's deeds so far ('' = none): skillfx lifts a skill reward
/// defined now to skill_floor(&current_tier(root)).
pub fn current_tier(root: &Path) -> String {
    let m = owed(root).iter().chain(ev().iter().filter(|e| e.get("tier").is_some()).cloned().collect::<Vec<_>>().iter())
        .map(|r| ti(r["tier"].as_str().unwrap_or(""))).max().unwrap_or(-1);
    if m >= 0 { tiers()[m as usize].clone() } else { String::new() }
}

/// The highest tier among THIS commit's deeds only ("" = none), owed deeds left out (karma's weight cap).
pub fn commit_tier() -> String {
    let m = ev().iter().filter(|e| e.get("tier").is_some()).map(|r| ti(r["tier"].as_str().unwrap_or(""))).max().unwrap_or(-1);
    if m >= 0 { tiers()[m as usize].clone() } else { String::new() }
}

// ---------------------------------------------------------------- the review (pure)

pub(crate) fn floor_text(f: &Value) -> String {
    let mut parts = vec![fill(&t("floor_dp"), &[("n", f["dp"].to_string())])];
    let r = f["rarity"].as_str().unwrap_or("");
    if !r.is_empty() {
        parts.push(fill(&t("floor_head"), &[("rarity", r.into()), ("skill", f["skill"].to_string())]));
    }
    if f["title"] == json!(true) {
        parts.push(t("floor_title"));
    }
    parts.join(", ")
}

fn sv(v: &Value, k: &str) -> String { v[k].as_str().unwrap_or("").to_string() }

/// A deed's payments so far (its row) + this commit's.
fn total(row: &Value, paid: &Value) -> Value {
    let (r0, r1) = (rar(&sv(row, "rarity")), rar(&sv(paid, "rarity")));
    let sk = sv(row, "skill");
    let sk0 = if !sk.trim().is_empty() && sk.trim().bytes().all(|b| b.is_ascii_digit()) { int(&json!(sk)) } else { -1 };
    let best = r0.max(r1);
    json!({"dp": int(&row["dp"]) + paid["dp"].as_i64().unwrap_or(0),
           "rarity": if best >= 0 { crate::items::loot::rar()[best as usize].clone() } else { String::new() },
           "item": if best < 0 { String::new() } else if r1 > r0 { sv(paid, "item") } else { sv(row, "item") },
           "title": row["title"] == "yes" || paid["title"] == json!(true),
           "skill": sk0.max(paid["skill"].as_i64().unwrap_or(-1))})
}

fn meets(f: &Value, t: &Value) -> bool {
    let fr = sv(f, "rarity");
    let head = fr.is_empty() || rar(&sv(t, "rarity")) >= rar(&fr) || t["skill"].as_i64().unwrap_or(-1) >= f["skill"].as_i64().unwrap_or(0);
    t["dp"].as_i64().unwrap_or(0) >= f["dp"].as_i64().unwrap_or(0) && head && (t["title"] == json!(true) || f["title"] != json!(true))
}

fn vals(d: &Value, t: &Value, state: &str) -> Value {
    let or = |k: &str| { let x = sv(t, k); if x.is_empty() { "-".to_string() } else { x } };
    let sk = t["skill"].as_i64().unwrap_or(-1);
    json!({"deed": d["deed"], "what": d["what"], "tier": d["tier"], "state": state, "dp": t["dp"].to_string(),
           "rarity": or("rarity"), "item": or("item"), "title": if t["title"] == json!(true) { "yes" } else { "no" },
           "skill": if sk >= 0 { sk.to_string() } else { "-".into() }})
}

/// Pure (python rewards.review). new = this commit's deeds, owed_rows = REWARDS.md rows still owed, paid = this
/// commit's payments {dp, rarity, item, title, skill}. -> {rows [[values, update?]], findings, nudges, lift}.
pub fn review(new: &[Value], owed_rows: &[Value], paid: &Value, level: &str) -> Value {
    let (mut rows, mut finds, mut nudges, mut lift) = (vec![], vec![], vec![], vec![]);
    for dd in owed_rows {
        let tier = sv(dd, "tier");
        let (f, tt) = (floors(&tier, level), total(dd, paid));
        if meets(&f, &tt) {
            rows.push(json!([vals(dd, &tt, "paid"), true]));
            continue;
        }
        let (fdp, tdp) = (f["dp"].as_i64().unwrap_or(0), tt["dp"].as_i64().unwrap_or(0));
        let mut fx = json!({"deed": dd["deed"], "what": dd["what"], "tier": tier, "dp": (fdp - tdp).max(0), "item": "", "rarity": "",
                            "title": f["title"] == json!(true) && tt["title"] != json!(true)});
        let fr = sv(&f, "rarity");
        if !fr.is_empty() && rar(&sv(&tt, "rarity")) < rar(&fr) && tt["skill"].as_i64().unwrap_or(-1) < f["skill"].as_i64().unwrap_or(0) {
            if !sv(&tt, "item").is_empty() {
                fx["item"] = tt["item"].clone();
                fx["rarity"] = json!(fr);
            } else { // no item to lift (a skill under the floor, or nothing): the floor's DP again
                fx["dp"] = json!(fx["dp"].as_i64().unwrap_or(0) + fdp);
            }
        }
        finds.push(json!({"kind": "underpaid", "detail": format!("{} ({}): lifted by code", sv(dd, "what"), tier)}));
        let mut t2 = tt.clone();
        t2["dp"] = json!(tdp + fx["dp"].as_i64().unwrap_or(0));
        if !sv(&fx, "rarity").is_empty() {
            t2["rarity"] = fx["rarity"].clone();
        }
        t2["title"] = json!(tt["title"] == json!(true) || fx["title"] == json!(true));
        rows.push(json!([vals(dd, &t2, "lifted"), true]));
        lift.push(fx);
    }
    for dd in new {
        let tier = sv(dd, "tier");
        let (f, tt) = (floors(&tier, level), total(&json!({}), paid));
        let ok = meets(&f, &tt);
        rows.push(json!([vals(dd, &tt, if ok { "paid" } else { "owed" }), false]));
        if !ok {
            finds.push(json!({"kind": "underpaid", "detail": format!("{} ({}): under the floor, asked once", sv(dd, "what"), tier)}));
            nudges.push(json!(fill(&t("nudge"), &[("what", sv(dd, "what")), ("tier", tier.clone()), ("floor", floor_text(&f))])));
        }
    }
    json!({"rows": rows, "findings": finds, "nudges": nudges, "lift": lift})
}

// ---------------------------------------------------------------- the engine glue

fn slug(s: &str) -> String {
    let mut out = String::new();
    for c in s.to_lowercase().chars() {
        if c.is_ascii_lowercase() || c.is_ascii_digit() { out.push(c) } else if !out.ends_with('-') { out.push('-') }
    }
    let s: String = out.trim_matches('-').chars().take(40).collect();
    if s.is_empty() { "deed".into() } else { s }
}

fn new_deed(what: &str, facts: &Value) -> Value {
    let what: String = records::clean(what).chars().take(d()["what_max"].as_u64().unwrap_or(80) as usize).collect();
    json!({"deed": format!("deed:{}", slug(&what)), "what": what, "tier": deed_tier(facts)})
}

/// The AI's {op: deed, what, depth?, boss?, climax?, days?}. -> {note, deed} or {error}. Stores nothing.
pub fn deed(p: &Value) -> Value {
    let what = records::clean(&match &p["what"] { Value::String(s) => s.clone(), Value::Null | Value::Bool(false) => String::new(), x => x.to_string() });
    if what.is_empty() {
        return json!({"error": t("no_what")});
    }
    for k in ["depth", "days"] {
        let v = &p[k];
        if !v.is_null() && v.as_i64().filter(|x| *x >= 0).is_none() {
            return json!({"error": fill(&t("bad_num"), &[("k", k.into())])});
        }
    }
    let cap = |k: &str, m: &str| p[k].as_i64().unwrap_or(0).min(d()[m].as_i64().unwrap_or(0));
    let dd = new_deed(&what, &json!({"depth": cap("depth", "depth_max"), "days": cap("days", "days_max"),
                                     "boss": p["boss"] == json!(true), "climax": p["climax"] == json!(true)}));
    let tier = sv(&dd, "tier");
    json!({"note": fill(&t("deed_note"), &[("what", sv(&dd, "what")), ("tier", tier.clone()), ("floor", floor_text(&floors(&tier, "fair")))]),
           "deed": dd})
}

fn days(root: &Path, since: &Value) -> i64 {
    // whole in-game days on the campaign calendar's own day length (twin: python _days)
    since.as_i64().map_or(0, |s| (crate::core::clock::now(root) - s).max(0) / crate::core::clock::day_minutes(&crate::core::clock::calendar(root)).max(1))
}

/// One accepted Phase 3 request -> this commit's deeds / payments (engine::fx calls it).
pub fn note(root: &Path, op: &str, c: &J, r: &Value) {
    let e = if op == "quest" && c.get("to").map(records::py_str).as_deref() == Some("done") {
        let id = c.get("id").filter(|x| x.truthy()).map(records::py_str).unwrap_or_default();
        crate::world::quests::get(root, &id).map(|q| new_deed(&sv(&q, "title"), &json!({"quest_rank": q["rank"], "days": days(root, &q["since"])})))
    } else if op == "clear" && r["dungeon_cleared"] == json!(true) {
        let did = crate::world::explore::room(root, r["id"].as_str().unwrap_or("")).map(|x| sv(&x, "dungeon")).unwrap_or_default();
        crate::world::explore::dungeon(root, &did).map(|g| new_deed(&sv(&g, "name"), &json!({
            "depth": g["floors"].as_array().map_or(0, Vec::len), "boss": true, "days": days(root, &g["since"])})))
    } else if op == "deed" && r["deed"].is_object() {
        Some(r["deed"].clone())
    } else if op == "loot" && r["item"].is_object() { // power-system.md §6: a consumable pays at half its rarity
        let mut e = json!({"rarity": r["item"]["rarity"], "item": r["item"]["item"]});
        if c.get("kind").map(records::py_str).is_some_and(|k| k.trim().to_lowercase() == "consumable") {
            e["consumable"] = json!(true);
        }
        Some(e)
    } else if op == "forage" && r["deed"].is_object() { // forage-finds.md: a completed set of half-finds
        Some(r["deed"].clone())
    } else if op == "title" {
        Some(json!({"title": true}))
    } else if (op == "skill_effect" || op == "skill_upgrade") && r["effect"].is_object() {
        Some(json!({"skill": r["effect"]["envelope"]["idx"]}))
    } else {
        None
    };
    if let Some(e) = e {
        ev().push(e);
    }
}

/// This commit's payments: the best item, a title, the best skill step, the DP the requests add.
pub fn paid_of(events: &[Value], changes: &[J]) -> Value {
    let (mut rr, mut item, mut title, mut skill, mut dp) = (String::new(), String::new(), false, -1i64, 0i64);
    for e in events {
        if let Some(r) = e["rarity"].as_str() {
            if e["consumable"] == json!(true) { // half its rarity, never the liftable headline (REWARD-02)
                if rar(r) >= 0 && rar(r) / 2 > rar(&rr) {
                    rr = crate::items::loot::rar()[(rar(r) / 2) as usize].clone();
                    item = String::new();
                }
            } else if rar(r) > rar(&rr) || (rar(r) == rar(&rr) && item.is_empty()) {
                rr = r.into();
                item = sv(e, "item");
            }
        }
        title = title || e["title"] == json!(true);
        skill = skill.max(e["skill"].as_i64().unwrap_or(-1));
    }
    for o in changes.iter().map(J::to_value) {
        if o["op"] == "stat" && o["key"].as_str().is_some_and(|k| k.to_lowercase() == "dp") {
            let n = o["delta"].as_f64().filter(|_| !o["delta"].is_boolean()).unwrap_or(0.0);
            dp += if n > 0.0 { n as i64 } else { 0 };
        }
    }
    json!({"dp": dp, "rarity": rr, "item": item, "title": title, "skill": skill})
}

/// At commit (after phase3_ops): this commit's deeds + the owed ones vs this commit's payments. -> {findings, nudges,
/// ops (REWARDS.md rows + the lifts, J), notes (next CODE FACTS)}. Clears EVENTS.
/// The LOOT.md values of a headline item lifted to `rarity`: stats re-derived at the new tier (its own stat names in
/// order, else the kind's stat; each up to stat_max inside stat_total), durability max raised to the tier's (the
/// current value gains the same). Unknown item -> the rarity only. Twin: python lifted.
pub fn lifted(root: &Path, item: &str, rarity: &str) -> Value {
    let ld = crate::items::loot::d();
    let mut vals = json!({"rarity": rarity});
    let Some(row) = crate::items::loot::loot_rows(root).remove(&item.to_lowercase()) else { return vals };
    let t = &ld["tiers"][rarity];
    if !t.is_object() {
        return vals;
    }
    let kind = if crate::core::store::is_file(&root.join("CHARACTER.md")) {
        crate::items::charsheet::parse(root).items.into_iter().find(|it| it.item.to_lowercase() == item.to_lowercase()).map(|it| it.kind)
    } else { None }.unwrap_or_default();
    let mut names: Vec<String> = row.stats.iter().map(|(s, _)| s.clone()).collect();
    if names.is_empty() {
        names.extend(ld["kind_stat"][kind.as_str()].as_str().filter(|x| !x.is_empty()).map(str::to_string));
    }
    let (mut stats, mut left) = (Vec::new(), t["stat_total"].as_i64().unwrap_or(0));
    for s in names.iter().take(ld["max_stats"].as_u64().unwrap_or(3) as usize) {
        let old = row.stats.iter().find(|(k, _)| k == s).map_or(0, |(_, n)| *n);
        let n = t["stat_max"].as_i64().unwrap_or(0).min(left).max(old);
        if n > 0 {
            stats.push((s.clone(), n));
            left -= n;
        }
    }
    vals["stats"] = json!(crate::items::loot::stats_cell(&stats));
    if let Some((cur, mx)) = row.durability {
        let nm = mx.max(t["durability"].as_i64().unwrap_or(0));
        vals["durability"] = json!(format!("{}/{}", cur + nm - mx, nm));
    }
    vals
}

pub fn audit(root: &Path, changes: &[J], level: &str) -> (Value, Vec<J>, Vec<String>) {
    let events: Vec<Value> = std::mem::take(&mut *ev());
    let new: Vec<Value> = events.iter().filter(|e| e.get("tier").is_some()).cloned().collect();
    let old = owed(root);
    let (mut ops, mut notes) = (Vec::new(), Vec::new());
    if new.is_empty() && old.is_empty() {
        return (json!({"findings": [], "nudges": []}), ops, notes);
    }
    let got = review(&new, &old, &paid_of(&events, changes), level);
    let file = d()["file"].as_str().unwrap_or("REWARDS.md");
    for x in got["rows"].as_array().into_iter().flatten() {
        let mut op = json!({"op": "row", "file": file, "values": x[0], "create": d()["head"], "why": "rewards (code)"});
        if x[1] == json!(true) {
            op["match"] = json!({"deed": x[0]["deed"]});
        }
        ops.push(J::from(&op));
    }
    for fx in got["lift"].as_array().into_iter().flatten() {
        let what = sv(fx, "what");
        let why = format!("reward floor: {what} (rewards, code)");
        let mut fixes = Vec::new();
        let n = fx["dp"].as_i64().unwrap_or(0);
        if n > 0 {
            ops.push(J::from(&json!({"op": "stat", "key": "dp", "delta": n, "why": why})));
            fixes.push(fill(&t("fix_dp"), &[("n", n.to_string())]));
        }
        if !sv(fx, "item").is_empty() {
            ops.push(J::from(&json!({"op": "row", "file": crate::items::loot::d()["files"]["loot"], "match": {"item": fx["item"]},
                                     "values": lifted(root, &sv(fx, "item"), &sv(fx, "rarity")), "why": why})));
            fixes.push(fill(&t("fix_rarity"), &[("item", sv(fx, "item")), ("rarity", sv(fx, "rarity"))]));
        }
        if fx["title"] == json!(true) {
            let title: String = fill(d()["title_fallback"].as_str().unwrap_or(""), &[("what", what.clone())])
                .chars().take(crate::items::loot::d()["name_max"].as_u64().unwrap_or(60) as usize).collect();
            let r = crate::items::loot::add_title(root, &json!({"title": title, "reason": what}), None);
            if let Some(a) = r["ops"].as_array() {
                ops.extend(a.iter().map(J::from));
                fixes.push(fill(&t("fix_title"), &[("title", title)]));
            }
        }
        if !fixes.is_empty() {
            notes.push(fill(&t("lifted"), &[("what", what), ("tier", sv(fx, "tier")), ("fixes", fixes.join(", "))]));
        }
    }
    (json!({"findings": got["findings"], "nudges": got["nudges"]}), ops, notes)
}

/// CODE FACTS provider: the deed-op hint + each owed deed with its floor.
pub fn facts_lines(root: &Path) -> String {
    std::iter::once(t("fact")).chain(owed(root).iter().map(|r| fill(&t("owed_fact"), &[
        ("what", sv(r, "what")), ("tier", sv(r, "tier")), ("floor", floor_text(&floors(&sv(r, "tier"), "fair")))])))
        .collect::<Vec<_>>().join("\n")
}

#[cfg(test)]
mod tests {
    use super::*;
    const V: &str = include_str!("../../../python/rpgtui/data/rewards_vectors.json");

    #[test]
    fn rewards_vectors() {
        let v: Value = serde_json::from_str(V).unwrap();
        let (c, w) = (&v["cases"], &v["want"]);
        for (f, want) in c["tier"].as_array().unwrap().iter().zip(w["tier"].as_array().unwrap()) {
            assert_eq!(json!(deed_tier(f)), *want, "{f}");
        }
        for (f, want) in c["floors"].as_array().unwrap().iter().zip(w["floors"].as_array().unwrap()) {
            assert_eq!(floors(f[0].as_str().unwrap(), f[1].as_str().unwrap()), *want, "{f}");
        }
        for (k, want) in w["skill_floor"].as_object().unwrap() {
            assert_eq!(json!(skill_floor(k)), *want, "{k}");
        }
        for (r, want) in c["review"].as_array().unwrap().iter().zip(w["review"].as_array().unwrap()) {
            let got = review(r["new"].as_array().unwrap(), r["owed"].as_array().unwrap(), &r["paid"], r["level"].as_str().unwrap());
            assert_eq!(got, *want, "{r}");
        }
        for (e, want) in c["paid"].as_array().unwrap().iter().zip(w["paid"].as_array().unwrap()) {
            assert_eq!(paid_of(e.as_array().unwrap(), &[]), *want, "{e}");
        }
        let mut pc = paid_of(&[json!({"rarity": "legendary", "item": "Pill", "consumable": true})], &[]);
        pc["dp"] = json!(10);
        pc["title"] = json!(true);
        assert!(!review(&[json!({"deed": "d", "what": "w", "tier": "epic"})], &[], &pc, "fair")["nudges"].as_array().unwrap().is_empty());
    }

    #[test]
    fn rewards_scenario() {
        // python rewards._scenario: a legendary deed underpaid -> owed + nudge; the next commit lifts it
        let dir = std::env::temp_dir().join(format!("lb_rewards_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        clear_events();
        let r = deed(&json!({"what": "cleared the 100-floor Tower", "depth": 100, "boss": true}));
        assert_eq!(r["deed"]["tier"], "legendary");
        assert!(deed(&json!({"what": "x", "depth": -3}))["error"].is_string() && deed(&json!({"depth": 2}))["error"].is_string());
        note(&dir, "deed", &J::Null, &r);
        note(&dir, "loot", &J::Null, &json!({"item": {"item": "Wet-step Boots", "rarity": "common"}}));
        assert_eq!(current_tier(&dir), "legendary");
        let (a, ops, _) = audit(&dir, &[J::from(&json!({"op": "stat", "key": "dp", "delta": 2}))], "fair");
        assert!(!a["nudges"].as_array().unwrap().is_empty() && a["findings"][0]["kind"] == "underpaid" && ev().is_empty());
        let o0 = ops[0].to_value();
        assert!(o0["values"]["state"] == "owed" && o0["values"]["item"] == "Wet-step Boots");
        records::apply(&dir, &ops, &json!({})).unwrap();
        assert_eq!(owed(&dir).len(), 1);
        assert!(facts_lines(&dir).contains("Reward owed") && current_tier(&dir) == "legendary");
        let (_, ops, notes) = audit(&dir, &[], "fair");
        let vs: Vec<Value> = ops.iter().map(J::to_value).collect();
        assert_eq!(vs.iter().filter(|o| o["op"] == "stat").count(), 1);
        assert_eq!(vs[1]["delta"], 23);
        assert!(vs.iter().any(|o| o["file"] == "LOOT.md" && o["values"]["rarity"] == "legendary"));
        assert!(vs.iter().any(|o| o["file"] == "TITLES.md") && !notes.is_empty());
        assert!(vs[0]["values"]["state"] == "lifted" && vs[0]["match"].is_object());
        let keep: Vec<J> = ops.into_iter().filter(|o| o.to_value()["file"] != "LOOT.md").collect();
        records::apply(&dir, &keep, &json!({})).unwrap();
        assert!(owed(&dir).is_empty() && current_tier(&dir).is_empty());
        // a lifted headline item is re-derived at its new rarity (stats + durability), not just re-labelled
        std::fs::write(dir.join("CHARACTER.md"), "# CHARACTER\n\n## Equipment\n| item | kind | slot | qty | note |\n|---|---|---|---|---|\n| Wet-step Boots | armor | feet | 1 | |\n| Old Blade | weapon | hand | 1 | |\n").unwrap();
        std::fs::write(dir.join("LOOT.md"), "# LOOT\n| item | rarity | stats | durability | upgrade | set | identified | lore |\n|---|---|---|---|---|---|---|---|\n| Wet-step Boots | common |  | 15/20 | 0 |  | yes |  |\n| Old Blade | uncommon | attack+1, speed+1 | 30/30 | 0 |  | yes |  |\n").unwrap();
        assert_eq!(lifted(&dir, "Wet-step Boots", "legendary"), json!({"rarity": "legendary", "stats": "defense+2", "durability": "75/80"}));
        assert_eq!(lifted(&dir, "old blade", "epic"), json!({"rarity": "epic", "stats": "attack+2, speed+1", "durability": "60/60"}));
        assert_eq!(lifted(&dir, "Nothing", "epic"), json!({"rarity": "epic"}));
        let _ = std::fs::remove_dir_all(&dir);
    }
}
