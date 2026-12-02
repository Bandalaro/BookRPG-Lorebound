//! The LADDER past Master + BREAKTHROUGHS (docs/features/ladder-breakthroughs-trials.md; power-system.md §4). Twin:
//! python rpgtui/power/ascend.py; both read python/rpgtui/data/ascend.json, pinned by data/ascend_vectors.json.
//! Ranks 0-5 repeat inside a realm; realm names = the power profile `ladder` (none = no breakthroughs). A breakthrough
//! = closed-door seclusion on the code clock (the /timeskip path) + spent resources / help + an insight check and a
//! tribulation on the dice stream, scaled by realm x the dial. Success = realm + 1 + a deed (epic; first legendary);
//! failure = a priced setback (wounds, the power bar emptied, a retry date), never death. No "confirm" = odds only.
use crate::core::records::{self, J};
use serde_json::{json, Value};
use std::path::Path;
use std::sync::{Mutex, OnceLock};

pub fn d() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/ascend.json")).expect("ascend.json"))
}

fn t(k: &str) -> String { d()["text"][k].as_str().unwrap_or("").to_string() }
fn ci(k: &str) -> i64 { d()[k].as_i64().unwrap_or(0) }

pub fn fill(s: &str, v: &[(&str, String)]) -> String {
    v.iter().fold(s.to_string(), |a, (k, x)| a.replace(&format!("{{{k}}}"), x))
}

fn sg(n: i64) -> String { format!("{n:+}") }

pub fn read(root: &Path, rel: &str) -> String {
    let p = root.join(rel);
    if !crate::core::store::is_file(&p) {
        return String::new();
    }
    crate::core::store::read_to_string(&p).unwrap_or_default().replace("\r\n", "\n")
}

/// python `_n`: a whole number written as digits (<= 12), else 0.
pub fn num(s: &str) -> i64 {
    let s = s.trim();
    if !s.is_empty() && s.len() <= 12 && s.bytes().all(|b| b.is_ascii_digit()) { s.parse().unwrap_or(0) } else { 0 }
}

/// python `str(v or "")` for a JSON value: falsy -> "", a string as is, a number / true printed.
pub fn pys(v: &Value) -> String {
    match v {
        Value::String(s) => s.clone(),
        Value::Number(n) if n.as_f64() != Some(0.0) => n.to_string(),
        Value::Bool(true) => "True".into(),
        _ => String::new(),
    }
}

fn st_get(m: &[(String, String)], k: &str) -> String {
    m.iter().find(|(x, _)| x == k).map(|(_, v)| v.clone()).unwrap_or_default()
}

/// Rows of every table whose header has the `need` columns (shared by trials).
pub fn table_rows(text: &str, need: &[&str]) -> Vec<Value> {
    let lines: Vec<&str> = text.split('\n').collect();
    let mut out = Vec::new();
    for tb in records::tables(text) {
        if need.iter().all(|c| tb.head.iter().any(|h| h == c)) {
            for &i in &tb.rows {
                let m: serde_json::Map<String, Value> = tb.head.iter().cloned().zip(records::cells(lines[i]).into_iter().map(Value::String)).collect();
                out.push(Value::Object(m));
            }
        }
    }
    out
}

pub fn g(r: &Value, k: &str) -> String { r[k].as_str().unwrap_or("").to_string() }

static DONE: Mutex<Vec<String>> = Mutex::new(Vec::new());

/// "" and marks this turn, or the refusal when a breakthrough / trial op already ran this turn (ops land at commit).
pub fn once(root: &Path) -> String {
    let k = format!("{}|{}", root.display(), st_get(&crate::core::validate::state_map(root), "last_turn"));
    let mut v = DONE.lock().unwrap_or_else(|p| p.into_inner());
    if v.contains(&k) {
        return t("once");
    }
    v.push(k);
    let n = v.len();
    if n > 16 { v.drain(..n - 16); }
    String::new()
}

pub fn clear_once() { DONE.lock().unwrap_or_else(|p| p.into_inner()).clear(); }

pub fn seed_cursor(root: &Path, seed: Option<u32>, cursor: Option<u32>) -> (u32, u32) {
    let seed = seed.unwrap_or_else(|| crate::games::diceledger::seed_of(root));
    let cursor = cursor.unwrap_or_else(|| {
        let c = st_get(&crate::core::validate::state_map(root), "rng_cursor").trim().to_string();
        if !c.is_empty() && c.len() <= 9 && c.bytes().all(|b| b.is_ascii_digit()) { c.parse().unwrap_or(0) } else { 0 }
    });
    (seed, cursor)
}

pub fn roll(what: &str, cap: i64, sit: i64, target: i64, seed: u32, cursor: u32) -> Value {
    crate::core::pipeline::roll_checks(&json!({"checks": [{"actor": "hero", "action": what, "stakes": "breakthrough", "capability": cap,
        "situational": sit, "target": target, "opposed_by": "", "opp_capability": 0, "opp_situational": 0}]}), seed, cursor)
        .into_iter().next().unwrap_or(Value::Null)
}

pub fn roll_text(what: &str, o: &Value) -> String {
    fill(&t("roll"), &[("what", what.into()), ("total", o["total"].to_string()), ("target", o["target"].to_string()),
                       ("degree", g(o, "degree"))])
}

// ---------------------------------------------------------------- the hero

/// {role: best attribute rating feeding it} from CHARACTER.md attributes (power::role_of).
/// Realm pool growth: pct % of the old max (half up) + the role rating, capped so the new max is at most cap_x times
/// the old one. Python ascend.growth.
pub fn growth(old_max: i64, rating: i64) -> i64 {
    let gr = &d()["pool_growth"];
    ((old_max * gr["pct"].as_i64().unwrap_or(0) + 50) / 100 + rating.max(0)).min(old_max * (gr["cap_x"].as_i64().unwrap_or(2) - 1))
}

pub fn attrs(root: &Path, profile: &Value) -> Value {
    let mut out = serde_json::Map::new();
    if !crate::core::store::is_file(&root.join("CHARACTER.md")) {
        return Value::Object(out);
    }
    let at = crate::items::charsheet::parse(root).attributes;
    let names: Vec<String> = at.iter().map(|a| a.name.clone()).collect();
    for a in &at {
        for r in crate::power::power::role_of(&a.name, &names, Some(profile)) {
            let cur = out.get(&r).and_then(Value::as_i64).unwrap_or(0);
            out.insert(r, json!(cur.max(a.rating)));
        }
    }
    Value::Object(out)
}

/// capability from two roles: the better one leads (skillatoms::capability).
pub fn cap(a: &Value, r1: &str, r2: &str) -> i64 {
    let (x, y) = (a[r1].as_i64().unwrap_or(0), a[r2].as_i64().unwrap_or(0));
    crate::power::skillatoms::capability(x.max(y), x.min(y))
}

fn sessions(root: &Path, sid: &str) -> i64 {
    let hero = crate::power::practice::hero_id(root);
    crate::power::practice::ledger_text(&read(root, crate::power::practice::ledger_file())).into_iter()
        .filter(|r| r.actor == hero && r.skill == sid).map(|r| r.sessions).sum()
}

/// The hero's signature skill: top rank, then practice sessions (first on a tie). Null = no skills.
pub fn signature(root: &Path) -> Value {
    let mut best = Value::Null;
    for s in crate::power::ladder::skills(root, "") {
        let n = sessions(root, &s.skill);
        if best.is_null() || (s.rank, n) > (best["rank"].as_i64().unwrap_or(0), best["sessions"].as_i64().unwrap_or(0)) {
            best = json!({"skill": s.skill, "name": s.name, "rank": s.rank, "sessions": n});
        }
    }
    best
}

pub fn rows(root: &Path) -> Vec<Value> {
    table_rows(&read(root, d()["file"].as_str().unwrap_or("ASCEND.md")), &["hero", "to", "result"])
}

fn won(r: &Value) -> bool { r["result"] == "success" || r["result"] == "wounded" }

/// The hero's realm: the latest success row's `to` in ASCEND.md (0 = not yet past Master; old saves 0).
pub fn realm(root: &Path) -> i64 {
    let hero = crate::power::practice::hero_id(root);
    rows(root).iter().rev().find(|r| g(r, "hero") == hero && won(r)).map_or(0, |r| num(&g(r, "to")))
}

/// body-mutations.md: the hero's latest breakthrough was a tribulation setback written this turn or the last, so a qi
/// deviation may mark the body (mutations::add source 'deviation'; mutations::facts_lines offers it).
pub fn deviation_open(root: &Path) -> bool {
    let hero = crate::power::practice::hero_id(root);
    let dn = |s: &str| num(&s.chars().filter(char::is_ascii_digit).collect::<String>());
    let now = dn(&st_get(&crate::core::validate::state_map(root), "last_turn"));
    rows(root).iter().rev().find(|r| g(r, "hero") == hero).is_some_and(|r| g(r, "result") == "setback" && dn(&g(r, "turn")) >= now)
}

pub fn realm_name(profile: &Value, r: i64) -> String {
    let lad = profile["ladder"].as_array().cloned().unwrap_or_default();
    if r <= 0 || lad.is_empty() { t("mortal") } else { lad[(r.min(lad.len() as i64) - 1) as usize].as_str().unwrap_or("").to_string() }
}

/// {insight, tribulation} targets at realm r under the dial (pure; vectors).
pub fn targets(r: i64, level: &str) -> Value {
    let up = r * ci("per_realm");
    json!({"insight": crate::world::difficulty::adjust_target(ci("insight_t") + up, level),
           "tribulation": crate::world::difficulty::adjust_target(ci("trib_t") + up, level)})
}

pub fn cooldown_days(r: i64) -> i64 { ci("cooldown_days") + r * ci("cooldown_per_realm") }

/// {ladder, realm, top, name, next, sig, ready, why, more, retry_after, targets, icap, tcap, days, power}.
pub fn status(root: &Path, level: Option<&str>) -> Value {
    let pf = crate::power::power::profile_of(root);
    let lad = pf["ladder"].as_array().map_or(0, Vec::len) as i64;
    let r = realm(root);
    let lv = level.unwrap_or_else(|| crate::world::difficulty::read(root));
    let (a, sig) = (attrs(root, &pf), signature(root));
    let pw = pf["pools"]["power"].as_str().filter(|x| !x.is_empty()).unwrap_or("power").to_string();
    let hero = crate::power::practice::hero_id(root);
    let mine: Vec<Value> = rows(root).into_iter().filter(|x| g(x, "hero") == hero).collect();
    let retry = mine.last().map_or(0, |x| num(&g(x, "retry_after")));
    let rank = sig["rank"].as_i64().unwrap_or(0);
    let mut more = 0;
    let why = if lad == 0 { "no_ladder" } else if r >= lad { "peak" } else if sig.is_null() { "no_skill" }
        else if rank < ci("gate_rank") { "not_master" } else {
            let ok: Vec<&Value> = mine.iter().filter(|x| won(x)).collect();
            if r >= 1 {
                if let Some(l) = ok.last() {
                    more = (ci("realm_sessions") - (sig["sessions"].as_i64().unwrap_or(0) - num(&g(l, "sessions")))).max(0);
                }
            }
            if more > 0 { "more" } else if retry > crate::core::clock::now(root) { "cooldown" } else { "" }
        };
    json!({"ladder": lad > 0, "realm": r, "top": lad, "name": realm_name(&pf, r),
           "next": if r < lad { realm_name(&pf, r + 1) } else { String::new() }, "sig": sig, "ready": why.is_empty(),
           "why": why, "more": more, "retry_after": retry, "targets": targets(r, lv), "icap": cap(&a, "mind", "spirit"),
           "tcap": cap(&a, "vigor", "spirit"), "days": ci("min_days") * (r + 1), "power": pw})
}

fn why_text(st: &Value, root: &Path) -> String {
    let s = &st["sig"];
    fill(&t(st["why"].as_str().unwrap_or("")), &[("name", g(st, "name")), ("skill", g(s, "name")),
        ("rank", crate::power::practice::rank_name(s["rank"].as_i64().unwrap_or(0))), ("n", st["more"].to_string()),
        ("date", crate::core::clock::render(st["retry_after"].as_i64().unwrap_or(0), &crate::core::clock::calendar(root)))])
}

// ---------------------------------------------------------------- the breakthrough

/// [(lower name, name, qty, item|res)]: CHARACTER items + STATE resources (first wins).
pub(crate) fn carried(root: &Path) -> Vec<(String, String, i64, &'static str)> {
    let mut out: Vec<(String, String, i64, &'static str)> = vec![];
    if !crate::core::store::is_file(&root.join("CHARACTER.md")) {
        return out;
    }
    let sh = crate::items::charsheet::parse(root);
    for it in &sh.items {
        if !out.iter().any(|x| x.0 == it.item.to_lowercase()) {
            out.push((it.item.to_lowercase(), it.item.clone(), if it.qty == 0 { 1 } else { it.qty }, "item"));
        }
    }
    for rs in &sh.resources {
        if !out.iter().any(|x| x.0 == rs.name.to_lowercase()) {
            out.push((rs.name.to_lowercase(), rs.name.clone(), num(rs.amount.split('/').next().unwrap_or("")), "res"));
        }
    }
    out
}

/// The plan's spend + bonuses, validated against what the hero carries. -> {spend [[name, qty, kind]], ib, tb} | {error}.
fn plan_of(root: &Path, plan: &Value, r: i64) -> Value {
    let have = carried(root);
    let mut need: Vec<(String, i64)> = vec![];
    let add = |need: &mut Vec<(String, i64)>, k: String, q: i64| match need.iter_mut().find(|x| x.0 == k) {
        Some(e) => e.1 += q,
        None => need.push((k, q)),
    };
    let mut units = 0;
    for x in plan["resources"].as_array().into_iter().flatten() {
        let (nm, q) = match x {
            Value::String(s) => (s.clone(), 1),
            Value::Object(_) => (pys(&x["name"]), x.get("qty").map_or(Some(1), |q| q.as_i64()).filter(|q| *q > 0).unwrap_or(1)),
            _ => continue,
        };
        if !nm.trim().is_empty() {
            add(&mut need, nm.trim().to_lowercase(), q);
            units += q;
        }
    }
    let (mut ib, mut tb, mut items) = (0, 0, 0);
    let mut kinds: Vec<String> = vec![];
    for h in plan["help"].as_array().into_iter().flatten() {
        let (k, nm) = match h {
            Value::Object(_) => (pys(&h["kind"]).trim().to_lowercase(), pys(&h["name"]).trim().to_string()),
            Value::String(s) => (String::new(), s.trim().to_string()),
            _ => (String::new(), String::new()),
        };
        let role = d()["help"][k.as_str()].as_str().unwrap_or("");
        if role.is_empty() || nm.is_empty() {
            let shown = if !nm.is_empty() { nm } else if !k.is_empty() { k } else { "?".into() };
            return json!({"error": fill(&t("bad_help"), &[("name", shown)])});
        }
        if role == "insight" {
            if !kinds.contains(&k) {
                kinds.push(k);
                ib += 1;
            }
        } else if items < ci("help_item_max") {
            items += 1;
            tb += 1;
            add(&mut need, nm.to_lowercase(), 1);
        }
    }
    let mut spend = vec![];
    for (nm, q) in need {
        match have.iter().find(|x| x.0 == nm) {
            Some(h) if h.2 >= q => spend.push(json!([h.1, q, h.3])),
            Some(h) => return json!({"error": fill(&t("bad_res"), &[("name", h.1.clone()), ("qty", q.to_string())])}),
            None => return json!({"error": fill(&t("bad_res"), &[("name", nm), ("qty", q.to_string())])}),
        }
    }
    if units > 0 && units >= (r + 1) * ci("supply_units") {
        ib += 1;
    }
    json!({"spend": spend, "ib": ib, "tb": tb})
}

/// [(pool role, name, value, max)] of the hero's STATE tracks (first per role).
pub fn tracks(root: &Path, profile: &Value) -> Vec<(String, String, i64, i64)> {
    let st = st_get(&crate::core::validate::state_map(root), "tracks");
    let camp = st_get(&records::state_map_text(&read(root, "CAMPAIGN.md")), "tracks");
    let mut out: Vec<(String, String, i64, i64)> = vec![];
    for tr in crate::ui::hud::parse_tracks(&st, &camp) {
        let role = crate::power::power::pool_role(&tr.name, Some(profile));
        if let Some(v) = tr.value {
            if !role.is_empty() && !out.iter().any(|x| x.0 == role) {
                let mx = tr.max.filter(|m| *m != 0.0).map_or(v as i64, |m| m as i64);
                out.push((role, tr.name.clone(), v as i64, mx));
            }
        }
    }
    out
}

/// A vital loss of pct of max (rounded up), never below 1 left. -> (ops, track, loss).
fn hurt(tr: &[(String, String, i64, i64)], pct: i64) -> (Vec<Value>, String, i64) {
    let Some(v) = tr.iter().find(|x| x.0 == "vital") else { return (vec![], "health".into(), 0) };
    let loss = ((v.3 * pct + 99) / 100).min(v.2 - 1).max(0);
    let ops = if loss > 0 { vec![json!({"op": "stat", "key": v.1, "delta": -loss, "why": "tribulation (ascend, code)"})] } else { vec![] };
    (ops, v.1.clone(), loss)
}

/// no_insight | success | wounded | setback (pure; vectors).
pub fn outcome(ins: &str, trib: Option<&str>) -> &'static str {
    if ins == "failure" {
        return "no_insight";
    }
    match trib.unwrap_or("") {
        "exceptional success" | "full success" => "success",
        "partial success" => "wounded",
        _ => "setback",
    }
}

/// The AI's {op: breakthrough, duration, resources?, help?, confirm?} (the player chose a seclusion).
pub fn breakthrough(root: &Path, plan: &Value, cursor: Option<u32>, seed: Option<u32>, level: Option<&str>) -> Value {
    let lv = level.unwrap_or_else(|| crate::world::difficulty::read(root));
    let st = status(root, Some(lv));
    if st["ready"] != true {
        return json!({"error": why_text(&st, root)});
    }
    let cal = crate::core::clock::calendar(root);
    let dur = pys(&plan["duration"]).trim().to_string();
    let Some(want) = (if dur.is_empty() { None } else { crate::core::clock::parse_duration(&dur, &cal) }) else {
        return json!({"error": t("no_duration")});
    };
    let r = st["realm"].as_i64().unwrap_or(0);
    let days = st["days"].as_i64().unwrap_or(0);
    if want < days * 1440 {
        return json!({"error": fill(&t("short"), &[("realm", r.to_string()), ("days", days.to_string())])});
    }
    let pl = plan_of(root, plan, r);
    if pl.get("error").is_some() {
        return pl;
    }
    let ib = pl["ib"].as_i64().unwrap_or(0) + (want >= days * ci("long_x") * 1440) as i64;
    // karma.md: the band tilts the tribulation; the preview shows the same number that is rolled
    let tb = pl["tb"].as_i64().unwrap_or(0) + crate::social::karma::tilt(root, "tribulation");
    let (tg, sig) = (&st["targets"], &st["sig"]);
    let (it, tt) = (tg["insight"].as_i64().unwrap_or(0), tg["tribulation"].as_i64().unwrap_or(0));
    let (icap, tcap) = (st["icap"].as_i64().unwrap_or(0), st["tcap"].as_i64().unwrap_or(0));
    if plan["confirm"] != true {
        return json!({"note": fill(&t("preview"), &[("skill", g(sig, "name")), ("next", g(&st, "next")), ("it", it.to_string()),
            ("ib", sg(icap + ib)), ("tt", tt.to_string()), ("tb", sg(tcap + tb)), ("power", g(&st, "power")), ("cd", cooldown_days(r).to_string())])});
    }
    let o1 = once(root);
    if !o1.is_empty() {
        return json!({"error": o1});
    }
    let t0 = crate::core::clock::now(root);
    let res = match crate::core::clock::pass_time(root, &dur, "timeskip") {
        Ok(p) => p,
        Err(e) => return json!({"error": e}),
    };
    let t1 = t0 + res.minutes;
    // the fasting cultivator: slowed needs past realm 0 or on consumed supplies; no starving secluded
    let fz = &d()["fasting"];
    let fpct = fz["pct"].as_i64().unwrap_or(100);
    let fast = r >= fz["min_realm"].as_i64().unwrap_or(1)
        || (pl["spend"].as_array().is_some_and(|v| !v.is_empty()) && !res.stopped);
    crate::world::needs::tick_pct(root, t0, t1, if fast { fpct } else { 100 });
    let mut ops: Vec<Value> = if fz["starve_harm"] == true {
        crate::world::needs::effects(root, Some(lv), Some((t0, t1)))["ops"].as_array().cloned().unwrap_or_default()
    } else { vec![] };
    let spent = crate::core::clock::span_text(res.minutes, &cal);
    let mut head = fill(&t("seclusion"), &[("spent", spent.clone()), ("clock", res.note.clone())]);
    if fast {
        head += &fill(&t("fasting"), &[("pct", fpct.to_string())]);
    }
    let (seed, cursor) = seed_cursor(root, seed, cursor);
    if res.stopped {
        let w: Vec<String> = res.due.iter().map(|e| e.4.clone()).collect();
        let why = if w.is_empty() { "a timed event".to_string() } else { w.join("; ") };
        return json!({"ops": ops, "note": format!("{head} {}", fill(&t("interrupted"), &[("spent", spent), ("why", why)])),
                      "rolls": [], "cursor": cursor, "fx": []});
    }
    for s in pl["spend"].as_array().into_iter().flatten() {
        let (nm, q) = (s[0].clone(), s[1].as_i64().unwrap_or(0));
        ops.push(if s[2] == "item" { json!({"op": "item", "name": nm, "qty": -q, "why": "breakthrough (ascend, code)"}) }
                 else { json!({"op": "stat", "key": nm, "delta": -q, "why": "breakthrough (ascend, code)"}) });
    }
    let mut rolls = vec![];
    let mut c = cursor;
    let oi = roll("insight", icap, ib, it, seed, c);
    rolls.push(json!([c, oi, c + 2]));
    c += 2;
    let mut ot = Value::Null;
    if oi["degree"] != "failure" {
        ot = roll("tribulation", tcap, tb - (oi["degree"] == "partial success") as i64, tt, seed, c);
        rolls.push(json!([c, ot, c + 2]));
        c += 2;
    }
    let out = outcome(oi["degree"].as_str().unwrap_or(""), ot["degree"].as_str());
    let pf = crate::power::power::profile_of(root);
    let tr = tracks(root, &pf);
    let hero = crate::power::practice::hero_id(root);
    let (mut to, mut retry, mut deed) = (r, 0, Value::Null);
    let ins_t = roll_text("insight", &oi);
    let trib_t = if ot.is_null() { "-".to_string() } else { roll_text("tribulation", &ot) };
    let fx = |k: &str| d()["fx"][k].as_str().unwrap_or("").to_string();
    let mut note = if out == "no_insight" {
        retry = t1 + ci("insight_cooldown_days") * 1440;
        fill(&t("no_insight"), &[("roll", ins_t.clone()), ("date", crate::core::clock::render(retry, &cal))])
    } else if out == "setback" {
        retry = t1 + cooldown_days(r) * 1440;
        let (hops, vital, loss) = hurt(&tr, ci("setback_vital_pct"));
        ops.extend(hops);
        if let Some(p) = tr.iter().find(|x| x.0 == "power") {
            ops.push(json!({"op": "stat", "key": p.1, "set": 0, "why": "tribulation (ascend, code)"}));
        }
        fill(&t("setback"), &[("ins", ins_t.clone()), ("trib", trib_t.clone()), ("vital", vital), ("loss", loss.to_string()),
            ("power", g(&st, "power")), ("date", crate::core::clock::render(retry, &cal)), ("fx", fx("tribulation"))])
    } else {
        to = r + 1;
        let tier = if r == 0 { "legendary" } else { "epic" };
        let mut p = d()["deed"][tier].clone();
        p["what"] = json!(fill(&t("deed"), &[("name", realm_name(&pf, to))]));
        deed = crate::power::rewards::deed(&p);
        ops.push(json!({"op": "section", "file": "CHARACTER.md", "heading": t("realm_head"),
            "text": fill(&t("realm_section"), &[("realm", to.to_string()), ("name", realm_name(&pf, to))]), "why": "breakthrough (ascend, code)"}));
        if out == "success" {
            fill(&t("success"), &[("name", realm_name(&pf, to)), ("realm", to.to_string()), ("ins", ins_t.clone()),
                ("trib", trib_t.clone()), ("tier", tier.into()), ("fx", fx("success"))])
        } else {
            let (hops, vital, loss) = hurt(&tr, ci("partial_vital_pct"));
            ops.extend(hops);
            fill(&t("wounded"), &[("name", realm_name(&pf, to)), ("realm", to.to_string()), ("trib", trib_t.clone()),
                ("vital", vital), ("loss", loss.to_string()), ("tier", tier.into()), ("fx", fx("tribulation"))])
        }
    };
    if to > r {
        // POOL GROWTH: each realm widens the power / vital bars (never shrinks)
        let (a, gr) = (attrs(root, &pf), &d()["pool_growth"]);
        let mut gl = vec![];
        for p in gr["pools"].as_array().into_iter().flatten() {
            let (role, ar) = (p[0].as_str().unwrap_or(""), p[1].as_str().unwrap_or(""));
            if let Some(x) = tr.iter().find(|x| x.0 == role) {
                // compounding, capped: the new max is at most cap_x times the old one
                let gn = growth(x.3, a[ar].as_i64().unwrap_or(0));
                ops.push(json!({"op": "stat", "key": x.1, "delta": gn, "grow": gn, "why": "realm growth (ascend, code)"}));
                gl.push(fill(&t("grow_item"), &[("name", x.1.clone()), ("a", x.3.to_string()), ("b", (x.3 + gn).to_string())]));
            }
        }
        if !gl.is_empty() {
            note += &fill(&t("grow"), &[("list", gl.join(", "))]);
        }
    }
    ops.push(json!({"op": "row", "file": d()["file"], "create": d()["head"], "why": "breakthrough (ascend, code)",
        "values": {"hero": hero, "realm": r.to_string(), "to": to.to_string(), "result": out, "insight": ins_t,
                   "tribulation": trib_t, "sessions": sig["sessions"].as_i64().unwrap_or(0).to_string(),
                   "retry_after": if retry > 0 { retry.to_string() } else { String::new() }}}));
    let fxs = if to > r { json!([{"event": "level_up", "archetype": "Breakthrough", "rank": realm_name(&pf, to)}]) } else { json!([]) };
    let mut o = json!({"ops": ops, "note": format!("{head}\n{note}"), "rolls": rolls, "cursor": c, "fx": fxs, "result": out, "realm": to});
    if deed.get("deed").is_some() {
        o["deed"] = deed;
    }
    o
}

// ---------------------------------------------------------------- guard, CODE FACTS, the engine hook

/// AI requests that would write the realm mirror (CHARACTER.md `## Realm`) -> [(request json, why)].
pub fn guard(changes: &[J]) -> Vec<(String, String)> {
    let mut out = vec![];
    for c in changes {
        if !matches!(c, J::Obj(_)) {
            continue;
        }
        let s = |k: &str| c.get(k).filter(|v| v.truthy()).map(records::py_str).unwrap_or_default();
        let f = s("file").replace('\\', "/");
        if f.trim().trim_start_matches('/').to_lowercase() == "character.md" && s("heading").trim().to_lowercase() == t("realm_head").to_lowercase() {
            out.push((records::py_dumps(c), "the realm is kept by code: a breakthrough op moves it".to_string()));
        }
    }
    out
}

/// clock::register provider: realm, and the breakthrough gate / risk / cooldown (nothing for a hero far from Master).
pub fn facts_lines(root: &Path) -> String {
    if !crate::core::store::is_file(&root.join("CHARACTER.md")) {
        return String::new();
    }
    let st = status(root, None);
    let sig = &st["sig"];
    let (r, why) = (st["realm"].as_i64().unwrap_or(0), st["why"].as_str().unwrap_or(""));
    let rank = sig["rank"].as_i64().unwrap_or(0);
    let mut out = vec![];
    if r > 0 {
        out.push(fill(&t(if why == "peak" { "peak_line" } else { "realm_line" }), &[("name", g(&st, "name")), ("realm", r.to_string()),
            ("top", st["top"].to_string())]));
    }
    if why == "no_ladder" && !sig.is_null() && rank >= ci("gate_rank") {
        out.push(fill(&t("mastery_line"), &[("skill", g(sig, "name"))]));
    } else if st["ready"] == true {
        let tg = &st["targets"];
        let days = st["days"].as_i64().unwrap_or(0);
        out.push(fill(&t("ready"), &[("skill", g(sig, "name")), ("realm", r.to_string()), ("name", g(&st, "name")), ("next", g(&st, "next")),
            ("days", days.to_string()), ("it", tg["insight"].to_string()), ("icap", sg(st["icap"].as_i64().unwrap_or(0))),
            ("tt", tg["tribulation"].to_string()), ("tcap", sg(st["tcap"].as_i64().unwrap_or(0) + crate::social::karma::tilt(root, "tribulation"))), ("long", (days * ci("long_x")).to_string()),
            ("units", ((r + 1) * ci("supply_units")).to_string()), ("power", g(&st, "power")), ("cd", cooldown_days(r).to_string())]));
    } else if why == "cooldown" {
        out.push(fill(&t("cooldown_line"), &[("date", crate::core::clock::render(st["retry_after"].as_i64().unwrap_or(0), &crate::core::clock::calendar(root)))]));
    } else if why == "more" || (why == "not_master" && !sig.is_null() && rank >= ci("gate_rank") - 1) {
        let more = st["more"].as_i64().unwrap_or(0);
        out.push(fill(&t("gate_line"), &[("skill", g(sig, "name")), ("rank", crate::power::practice::rank_name(rank)), ("next", g(&st, "next")),
            ("more", if more > 0 { fill(&t("gate_more"), &[("n", more.to_string())]) } else { String::new() })]));
    }
    out.join("\n")
}

/// skill_effect / skill_upgrade landed on a kind_key the evolution map predicted (before this commit's ops apply)
/// -> the CODE FACTS note asking the AI to name it.
pub fn reached(root: &Path, r: &Value) -> Vec<String> {
    let keys: Vec<String> = r["ops"].as_array().into_iter().flatten()
        .filter_map(|o| o["values"]["atoms"].as_str().filter(|a| !a.is_empty()).map(String::from)).collect();
    if keys.is_empty() {
        return vec![];
    }
    let m = crate::power::evomap::map(root);
    for o in m["owned"].as_array().into_iter().flatten() {
        for n in o["next"].as_array().into_iter().flatten() {
            if keys.contains(&g(n, "kind_key")) { // skill-smith.md: the hidden pre-name now (or a code name + a rename queued)
                let lt: String = st_get(&crate::core::validate::state_map(root), "last_turn").chars().filter(|c| c.is_ascii_digit()).collect();
                let nm = crate::power::smith::reveal(root, &g(n, "kind_key"), &g(o, "skill"), &g(n, "edge"), num(&lt) + 1);
                let name = g(&nm, "name");
                let mut v = vec![("skill", g(o, "name")), ("line", g(n, "kind_line")), ("edge", g(n, "edge")),
                                 ("fx", d()["fx"]["node"].as_str().unwrap_or("").to_string()), ("name", name.clone())];
                if nm["source"] == "smith" && !name.is_empty() {
                    let about = g(&nm, "about");
                    v.push(("about", if about.is_empty() { String::new() } else { format!(" ({about})") }));
                    return vec![fill(&t("node_named"), &v)];
                }
                v.push(("code", if name.is_empty() { String::new() } else { fill(&t("node_code"), &[("name", name)]) }));
                return vec![fill(&t("node"), &v)];
            }
        }
    }
    vec![]
}

/// engine::fx hook for an ACCEPTED request: a breakthrough / trial deed + title -> rewards::note; fx events; notes for
/// the next CODE FACTS (the reached-node moment). -> (fx events, notes).
pub fn after(root: &Path, op: &str, c: &J, r: &Value) -> (Vec<Value>, Vec<String>) {
    let mut fx: Vec<Value> = r["fx"].as_array().cloned().unwrap_or_default();
    let mut notes = vec![];
    if ["breakthrough", "trial_start", "trial_stage", "foe"].contains(&op) {
        if r["deed"].is_object() {
            crate::power::rewards::note(root, "deed", c, &r["deed"]);
        }
        if r["title"].as_str().is_some_and(|x| !x.is_empty()) {
            crate::power::rewards::note(root, "title", c, r);
            fx.push(json!({"event": "title_earned", "title": r["title"]}));
        }
    } else if op == "skill_effect" || op == "skill_upgrade" {
        notes = reached(root, r);
        if !notes.is_empty() {
            let sk = c.get("skill").filter(|v| v.truthy()).map(records::py_str).unwrap_or_default();
            fx.push(json!({"event": "level_up", "archetype": "New form", "rank": sk}));
        }
    }
    (fx, notes)
}

#[cfg(test)]
pub(crate) mod tests {
    use super::*;

    fn call(root: &Path, f: &str, a: &Value) -> Value {
        match f {
            "targets" => targets(a["realm"].as_i64().unwrap(), a["level"].as_str().unwrap()),
            "growth" => json!(growth(a["max"].as_i64().unwrap(), a["rating"].as_i64().unwrap())),
            "outcome" => json!(outcome(a["ins"].as_str().unwrap(), a["trib"].as_str())),
            "status" => {
                let s = status(root, None);
                let mut o = serde_json::Map::new();
                for k in ["ladder", "realm", "name", "next", "ready", "why", "more", "targets", "icap", "tcap", "days"] {
                    o.insert(k.into(), s[k].clone());
                }
                Value::Object(o)
            }
            "facts" => json!(facts_lines(root)),
            "reached" => json!(reached(root, &a["r"])),
            "breakthrough" => {
                clear_once();
                let seed = a["seed"].as_u64().unwrap_or(1) as u32;
                let cur = a["cursor"].as_u64().unwrap_or(0) as u32;
                breakthrough(root, &a["plan"], Some(cur), Some(seed), a["level"].as_str())
            }
            "seclusion" => {
                clear_once();
                let seed = a["seed"].as_u64().unwrap_or(1) as u32;
                let cur = a["cursor"].as_u64().unwrap_or(0) as u32;
                let r = breakthrough(root, &a["plan"], Some(cur), Some(seed), a["level"].as_str());
                let ops: Vec<J> = r["ops"].as_array().map(|v| v.iter().map(J::from).collect()).unwrap_or_default();
                if !ops.is_empty() {
                    assert!(records::apply(root, &ops, &json!({})).unwrap().rejected.is_empty());
                }
                let res = if r["result"].is_string() { r["result"].clone() } else { json!(r["error"].as_str().unwrap_or("")) };
                let nv = crate::world::needs::values(root);
                let st = crate::core::validate::state_map(root);
                json!({"result": res, "needs": {"hunger": nv.hunger, "fatigue": nv.fatigue}, "tracks": st_get(&st, "tracks")})
            }
            "guard" => {
                let cs: Vec<J> = a["changes"].as_array().unwrap().iter().map(J::from).collect();
                json!(guard(&cs).into_iter().map(|(x, y)| vec![x, y]).collect::<Vec<_>>())
            }
            _ => panic!("{f}"),
        }
    }

    /// Shared with trials: write each case's fixture to a temp dir and compare `call` with `want`.
    pub fn run_vectors(v: &Value, tag: &str, call: &dyn Fn(&Path, &str, &Value) -> Value) {
        for (k, case) in v["cases"].as_array().unwrap().iter().enumerate() {
            let dir = std::env::temp_dir().join(format!("lb{tag}-{}-{k}", std::process::id()));
            let _ = std::fs::remove_dir_all(&dir);
            std::fs::create_dir_all(&dir).unwrap();
            if let Some(fx) = v["fixtures"].get(case["fixture"].as_str().unwrap_or("")).and_then(Value::as_object) {
                for (rel, t) in fx { std::fs::write(dir.join(rel), t.as_str().unwrap()).unwrap(); }
            }
            let got = call(&dir, case["fn"].as_str().unwrap(), &case["args"]);
            let _ = std::fs::remove_dir_all(&dir);
            assert_eq!(got, case["want"], "{}", case["name"]);
        }
    }

    #[test]
    fn ascend_vectors() {
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/ascend_vectors.json")).unwrap();
        run_vectors(&v, "ascend", &call);
    }

    #[test]
    fn ascend_rules() {
        assert_eq!(outcome("failure", None), "no_insight");
        assert_eq!(outcome("full success", Some("partial success")), "wounded");
        assert_eq!(targets(0, "fair"), json!({"insight": 10, "tribulation": 11}));
        let tr = vec![("vital".to_string(), "health".to_string(), 3, 10)];
        assert_eq!(hurt(&tr, 50).2, 2, "never below 1 left");
        let g = guard(&[J::from(&json!({"op": "section", "file": "CHARACTER.md", "heading": "## Realm", "text": "realm: 9"}))]);
        assert_eq!(g.len(), 1);
    }
}

/// clock::register provider: the evolution map's foreshadow lines (evomap::facts_lines, 2) as one CODE FACTS string.
pub fn evomap_fact(root: &Path) -> String {
    crate::power::evomap::facts_lines(root, 2).join("\n")
}
