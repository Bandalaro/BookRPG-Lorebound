//! Calendar life (docs/features/calendar-codex.md, Phase 3 wave 2). The AI invents festivals, market days and holy
//! days as JSON; code keeps them as recurring events on the code clock (weekly / monthly / yearly, 1-7 days), says what
//! is on today and soon where the hero stands (CODE FACTS) and shifts NPC routines on those days (an event's shifts
//! replace the base `routine` rows of the NPCs it names). Truth = the `almanac` table (ensure_schema), ALMANAC.md its
//! .md copy. Tuning + text: python/rpgtui/data/almanac.json. Twin: python rpgtui/world/almanac.py (vectors
//! data/almanac_vectors.json); results python returns as dicts are JSON values here.
#![allow(dead_code)] // integration wires the callers (engine / crew / main)
use crate::core::clock::Cal;
use rusqlite::Connection;
use serde_json::{json, Value};
use std::path::Path;
use std::sync::OnceLock;

fn d() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/almanac.json")).expect("almanac.json"))
}

pub const DOC: &str = "ALMANAC.md";
const COLS: [&str; 11] = ["id", "kind", "title", "place", "recur", "month", "day", "days", "about", "shifts", "since"];
const SQL: &str = "CREATE TABLE IF NOT EXISTS almanac (id TEXT PRIMARY KEY, ord INTEGER, kind TEXT, title TEXT, place TEXT, \
recur TEXT, month INTEGER, day INTEGER, days INTEGER, about TEXT, shifts TEXT, since INTEGER)";

fn n(k: &str) -> i64 { d()[k].as_i64().unwrap_or(0) }
fn s(k: &str) -> String { d()[k].as_str().unwrap_or("").to_string() }
fn strs(v: &Value) -> Vec<String> { v.as_array().into_iter().flatten().filter_map(|x| x.as_str().map(String::from)).collect() }

// ---------------------------------------------------------------- small helpers (as quests.rs)

/// One clean line: whitespace collapsed, '|' -> '/', at most text_max characters (python `_txt`).
fn txt(v: &Value) -> String {
    let raw = match v {
        Value::String(x) => x.clone(),
        Value::Number(x) if x.is_i64() => x.to_string(),
        _ => return String::new(),
    };
    let one = raw.split_whitespace().collect::<Vec<_>>().join(" ").replace('|', "/");
    one.chars().take(n("text_max") as usize).collect::<String>().trim().to_string()
}

/// python re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
fn slug(raw: &str) -> String {
    let (mut id, mut gap) = (String::new(), false);
    for ch in raw.to_lowercase().chars() {
        if ch.is_ascii_lowercase() || ch.is_ascii_digit() {
            id.push(ch);
            gap = false;
        } else if !gap {
            id.push('-');
            gap = true;
        }
    }
    id.trim_matches('-').to_string()
}

fn text_of(v: &Value) -> String {
    match v { Value::String(x) => x.clone(), x => x.to_string() }
}

fn falsy(v: &Value) -> bool {
    match v {
        Value::Null => true,
        Value::Bool(b) => !b,
        Value::String(x) => x.is_empty(),
        Value::Number(x) => x.as_f64() == Some(0.0),
        Value::Array(a) => a.is_empty(),
        Value::Object(o) => o.is_empty(),
    }
}

fn fill(t: &str, v: &[(&str, String)]) -> String {
    v.iter().fold(t.to_string(), |acc, (k, x)| acc.replace(&format!("{{{k}}}"), x))
}

/// python re.fullmatch(r"([0-9]{1,2}):([0-9]{2})") with hours < the calendar's day, minutes < 60.
fn hhmm_ok(x: &str, cal: &Cal) -> bool {
    let Some((h, m)) = x.split_once(':') else { return false };
    let dig = |t: &str| !t.is_empty() && t.bytes().all(|b| b.is_ascii_digit());
    dig(h) && h.len() <= 2 && dig(m) && m.len() == 2 && h.parse::<i64>().unwrap_or(99) < cal.hours && m.parse::<i64>().unwrap_or(99) < 60
}

// ---------------------------------------------------------------- calendar geometry (pure)

pub fn months_in_year(cal: &Cal) -> i64 {
    if cal.gregorian.is_some() { 12 } else { (cal.year_length + cal.month - 1) / cal.month }
}

/// Absolute day -> [year index or real year, month 1.., day of month 1.., weekday 1..week, month length].
pub fn date_of(day: i64, cal: &Cal) -> [i64; 5] {
    let day = day.max(0);
    if let Some([y0, m0, d0]) = cal.gregorian {
        let z = crate::core::clock::days_from_civil(y0, m0, d0) + day;
        let (y, m, dd) = crate::core::clock::civil_from_days(z);
        let nxt = crate::core::clock::days_from_civil(y + i64::from(m == 12), m % 12 + 1, 1);
        return [y, m, dd, (z + 3).rem_euclid(7) + 1, nxt - crate::core::clock::days_from_civil(y, m, 1)];
    }
    let (year, doy) = (day / cal.year_length, day % cal.year_length);
    let (mi, md) = (doy / cal.month, doy % cal.month);
    [year, mi + 1, md + 1, day % cal.week + 1, cal.month.min(cal.year_length - mi * cal.month)]
}

/// Does the event begin on this absolute day? (a day past the month's end = the month's last day)
pub fn starts(ev: &Value, day: i64, cal: &Cal) -> bool {
    if day < 0 {
        return false;
    }
    let [_y, m, md, wd, mlen] = date_of(day, cal);
    let eday = ev["day"].as_i64().unwrap_or(0);
    match ev["recur"].as_str().unwrap_or("") {
        "weekly" => wd == eday,
        "monthly" => md == eday.min(mlen),
        _ => m == ev["month"].as_i64().unwrap_or(0) && md == eday.min(mlen),
    }
}

/// Which day of the event this is (1..days), 0 when it is not on.
pub fn day_n(ev: &Value, day: i64, cal: &Cal) -> i64 {
    (0..ev["days"].as_i64().unwrap_or(1)).find(|k| starts(ev, day - k, cal)).map_or(0, |k| k + 1)
}

// ---------------------------------------------------------------- the table + its .md copy

fn parse_doc(text: &str) -> Vec<Vec<String>> {
    let dig = |x: &str| !x.is_empty() && x.chars().all(|c| c.is_ascii_digit());
    text.split('\n')
        .map(|l| l.trim().trim_matches('|').split('|').map(|x| x.trim().to_string()).collect::<Vec<_>>())
        .filter(|c| c.len() == COLS.len() && dig(&c[5]) && dig(&c[6]) && dig(&c[7]))
        .collect()
}

/// Create the almanac table; a save without it (new, or just imported from .md) fills it from ALMANAC.md.
pub fn ensure_schema(c: &Connection) {
    if c.query_row("SELECT 1 FROM sqlite_master WHERE type='table' AND name='almanac'", [], |_| Ok(())).is_ok() {
        return;
    }
    let _ = c.execute_batch(SQL);
    let body: Option<Vec<u8>> = c.query_row("SELECT body FROM doc WHERE path=?1", [DOC], |r| r.get(0)).ok();
    let body = body.map(|b| String::from_utf8_lossy(&b).into_owned()).unwrap_or_default();
    let int = |x: &str| x.parse::<i64>().ok();
    for (i, r) in parse_doc(&body).iter().enumerate() {
        let _ = c.execute(&format!("INSERT OR REPLACE INTO almanac(ord, {}) VALUES ({})", COLS.join(", "), vec!["?"; 12].join(", ")),
            rusqlite::params![i as i64, r[0], r[1], r[2], r[3], r[4], int(&r[5]), int(&r[6]), int(&r[7]), r[8], r[9],
                              int(&r[10]).unwrap_or(0)]);
    }
}

fn ev_of(r: &rusqlite::Row) -> rusqlite::Result<Value> {
    let st = |i: usize| r.get::<_, Option<String>>(i).map(|x| x.unwrap_or_default());
    let it = |i: usize| r.get::<_, Option<i64>>(i);
    let sh = st(9)?;
    let sh = serde_json::from_str::<Value>(if sh.is_empty() { "[]" } else { &sh }).unwrap_or(json!([]));
    Ok(json!({"id": st(0)?, "kind": st(1)?, "title": st(2)?, "place": st(3)?, "recur": st(4)?, "month": it(5)?, "day": it(6)?,
              "days": it(7)?, "about": st(8)?, "shifts": sh, "since": it(10)?}))
}

/// Every almanac event, in the order they were added.
pub fn events(root: &Path) -> Vec<Value> {
    let Some(sv) = crate::core::store::save_of(root) else { return vec![] };
    sv.tx(|c| {
        ensure_schema(c);
        let mut st = c.prepare(&format!("SELECT {} FROM almanac ORDER BY ord", COLS.join(", "))).map_err(|e| e.to_string())?;
        let v = st.query_map([], ev_of).and_then(|x| x.collect::<Result<Vec<_>, _>>()).map_err(|e| e.to_string());
        v
    }).unwrap_or_default()
}


/// Rewrite ALMANAC.md from the table (inside the caller's transaction).
fn save_doc_on(c: &Connection) -> crate::core::store::Res<()> {
    let mut st = c.prepare(&format!("SELECT {} FROM almanac ORDER BY ord", COLS.join(", "))).map_err(|e| e.to_string())?;
    let lines: Vec<String> = st.query_map([], |r| {
        (0..COLS.len()).map(|i| Ok(match r.get_ref(i)? {
            rusqlite::types::ValueRef::Null => String::new(),
            rusqlite::types::ValueRef::Integer(x) => x.to_string(),
            rusqlite::types::ValueRef::Real(x) => x.to_string(),
            rusqlite::types::ValueRef::Text(t) | rusqlite::types::ValueRef::Blob(t) => String::from_utf8_lossy(t).into_owned(),
        })).collect::<rusqlite::Result<Vec<String>>>().map(|cs| format!("| {} |\n", cs.join(" | ")))
    }).and_then(|x| x.collect()).map_err(|e| e.to_string())?;
    crate::core::store::put_on(c, DOC, format!("{}{}", s("doc_head"), lines.concat()).as_bytes(), None)
}

// ---------------------------------------------------------------- the AI's proposal

/// An AI almanac proposal -> {event (or null), errors, notes}. days and the shift list are clamped with a note;
/// anything else wrong rejects it (see almanac.py validate for the shape).
pub fn validate(root: &Path, p: &Value) -> Value {
    if !p.is_object() {
        return json!({"event": null, "errors": ["event: needs a JSON object"], "notes": []});
    }
    let (mut errs, mut notes): (Vec<String>, Vec<String>) = (vec![], vec![]);
    let cal = crate::core::clock::calendar(root);
    let kind = if falsy(&p["kind"]) { "festival".to_string() } else { text_of(&p["kind"]) };
    let kinds = strs(&d()["kinds"]);
    if !kinds.contains(&kind) {
        errs.push(format!("kind: '{kind}' is not one of {}", kinds.join(", ")));
    }
    let title = txt(&p["title"]);
    if title.is_empty() {
        errs.push("title: required".into());
    }
    let recurs = strs(&d()["recurs"]);
    let recur = p["recur"].as_str().filter(|r| recurs.iter().any(|x| x == *r)).unwrap_or("").to_string();
    if recur.is_empty() {
        errs.push(format!("recur: one of {}", recurs.join(", ")));
    }
    let (week, mlen, mcount) = if cal.gregorian.is_some() { (7, 31, 12) } else { (cal.week, cal.month, months_in_year(&cal)) };
    let (day, mut month) = (p["day"].as_i64(), p["month"].as_i64().unwrap_or(0));
    let hi = if recur == "weekly" { week } else { mlen };
    if !day.map_or(false, |x| (1..=hi).contains(&x)) {
        errs.push(format!("day: a whole number 1-{hi}{}", if recur == "weekly" { " (weekday)" } else { " (day of the month)" }));
    }
    if recur == "yearly" && !(1..=mcount).contains(&month) {
        errs.push(format!("month: a whole number 1-{mcount}"));
    }
    if recur != "yearly" {
        month = 0;
    }
    let mut days = p["days"].as_i64().filter(|x| *x != 0).unwrap_or(1);
    if !(1..=n("max_days")).contains(&days) {
        let nd = days.min(n("max_days")).max(1);
        notes.push(format!("days {days} -> {nd}"));
        days = nd;
    }
    let mut place = txt(&p["place"]);
    if !place.is_empty() {
        match crate::core::store::save_of(root) {
            Some(sv) => {
                let pid = crate::world::world::find(&sv, &place);
                if pid.is_empty() {
                    errs.push(format!("place: '{place}' is not in the world tree (use a place id, or leave it empty for everywhere)"));
                } else {
                    place = pid;
                }
            }
            None => errs.push("place: needs the app's world tree (leave it empty for everywhere)".into()),
        }
    }
    let mut shifts: Vec<Value> = vec![];
    let mut raw: Vec<Value> = match &p["shifts"] {
        x if falsy(x) => vec![],
        Value::Array(a) => a.clone(),
        _ => {
            errs.push("shifts: a list of {npc, from, to, place}".into());
            vec![]
        }
    };
    let maxs = n("max_shifts") as usize;
    if raw.len() > maxs {
        notes.push(format!("shifts cut to {maxs}"));
        raw.truncate(maxs);
    }
    for sh in &raw {
        let row = [txt(&sh["npc"]), txt(&sh["from"]), txt(&sh["to"]), txt(&sh["place"])];
        if row[0].is_empty() || row[3].is_empty() || !hhmm_ok(&row[1], &cal) || !hhmm_ok(&row[2], &cal) {
            errs.push("shifts: each needs npc, place and from / to as HH:MM".into());
            break;
        }
        shifts.push(json!(row));
    }
    if !errs.is_empty() {
        return json!({"event": null, "errors": errs, "notes": notes});
    }
    let raw_id = txt(&p["id"]);
    let raw_id = raw_id.rsplit(':').next().unwrap_or("");
    let id = [slug(raw_id), slug(&title)].into_iter().find(|x| !x.is_empty()).unwrap_or_else(|| "event".into());
    let e = json!({"id": format!("cal:{id}"), "kind": kind, "title": title, "place": place, "recur": recur, "month": month,
                   "day": day, "days": days, "about": txt(&p["about"]), "shifts": shifts, "since": crate::core::clock::now(root)});
    json!({"event": e, "errors": [], "notes": notes})
}

/// Validate + store (same id = the AI revising its event: replaced in place, with a note). -> the validate value;
/// with errors nothing is stored.
pub fn add(root: &Path, p: &Value) -> Value {
    let mut v = validate(root, p);
    if v["errors"].as_array().map_or(false, |e| !e.is_empty()) {
        return v;
    }
    let Some(sv) = crate::core::store::save_of(root) else {
        v["event"] = Value::Null;
        v["errors"] = json!(["the almanac needs the app's game.db"]);
        return v;
    };
    let e = v["event"].clone();
    let sq = |k: &str| e[k].as_str().unwrap_or("").to_string();
    let replaced = sv.tx(|c| {
        ensure_schema(c);
        let old: Option<i64> = c.query_row("SELECT ord FROM almanac WHERE id=?1", [sq("id")], |r| r.get(0)).ok();
        let o = match old {
            Some(o) => o,
            None => c.query_row("SELECT COALESCE(MAX(ord), -1) + 1 FROM almanac", [], |r| r.get(0)).map_err(|e| e.to_string())?,
        };
        c.execute(&format!("INSERT OR REPLACE INTO almanac(ord, {}) VALUES ({})", COLS.join(", "), vec!["?"; 12].join(", ")),
            rusqlite::params![o, sq("id"), sq("kind"), sq("title"), sq("place"), sq("recur"), e["month"].as_i64(), e["day"].as_i64(),
                              e["days"].as_i64(), sq("about"), e["shifts"].to_string(), e["since"].as_i64()])
            .map_err(|e| e.to_string())?;
        save_doc_on(c)?;
        Ok(old.is_some())
    });
    if replaced == Ok(true) {
        if let Some(a) = v["notes"].as_array_mut() {
            a.push(json!(format!("{} replaced", sq("id"))));
        }
    }
    v
}

// ---------------------------------------------------------------- what is on

fn state(root: &Path) -> Vec<(String, String)> {
    if !crate::core::store::is_file(&root.join("STATE.md")) {
        return vec![];
    }
    crate::core::records::state_map_text(&crate::core::store::read_to_string(&root.join("STATE.md")).unwrap_or_default())
}

fn here(root: &Path) -> String {
    let m = state(root);
    crate::world::world::here(m.iter().find(|(k, _)| k == "position").map(|(_, v)| v.as_str()).unwrap_or(""))
}

/// The world-tree places from the place (default: where the hero is) up to the top: (id, name).
fn chain(root: &Path, place: Option<&str>) -> Vec<(String, String)> {
    let Some(sv) = crate::core::store::save_of(root) else { return vec![] };
    let key = place.map(String::from).unwrap_or_else(|| here(root));
    let pid = if key.is_empty() { String::new() } else { crate::world::world::find(&sv, &key) };
    let (mut out, mut cur): (Vec<(String, String)>, _) = (vec![], if pid.is_empty() { None } else { crate::world::world::place(&sv, &pid) });
    while let Some(p) = cur {
        if out.iter().any(|(i, _)| *i == p.id) {
            break;
        }
        cur = if p.parent.is_empty() { None } else { crate::world::world::place(&sv, &p.parent) };
        out.push((p.id, p.name));
    }
    out
}

fn here_ok(e: &Value, ids: &[(String, String)]) -> bool {
    let pl = e["place"].as_str().unwrap_or("");
    pl.is_empty() || ids.iter().any(|(i, _)| i == pl)
}

fn today_n(root: &Path, cal: &Cal) -> i64 {
    crate::core::clock::now(root) / crate::core::clock::day_minutes(cal)
}

/// Events on today (or `day`) that hold at the place (default: the hero's): each event + day_n (1..days).
pub fn today(root: &Path, place: Option<&str>, day: Option<i64>) -> Vec<Value> {
    let cal = crate::core::clock::calendar(root);
    let day = day.unwrap_or_else(|| today_n(root, &cal));
    let ids = chain(root, place);
    events(root).into_iter().filter(|e| here_ok(e, &ids)).filter_map(|mut e| {
        let k = day_n(&e, day, &cal);
        (k > 0).then(|| { e["day_n"] = json!(k); e })
    }).collect()
}

/// Events that begin in the next `days` (default soon_days) days at the place, soonest first: each event + in + date.
pub fn upcoming(root: &Path, place: Option<&str>, days: Option<i64>) -> Vec<Value> {
    let cal = crate::core::clock::calendar(root);
    let d0 = today_n(root, &cal);
    let ids = chain(root, place);
    let mut out: Vec<Value> = events(root).into_iter().filter(|e| here_ok(e, &ids)).filter_map(|mut e| {
        let k = (1..=days.filter(|x| *x != 0).unwrap_or(n("soon_days"))).find(|k| starts(&e, d0 + k, &cal))?;
        let full = crate::core::clock::render((d0 + k) * crate::core::clock::day_minutes(&cal), &cal);
        e["in"] = json!(k);
        e["date"] = json!(full.rsplit_once(" · ").map_or(full.as_str(), |x| x.0));
        Some(e)
    }).collect();
    out.sort_by_key(|e| e["in"].as_i64().unwrap_or(0));
    out
}

/// The NPC routines for a day: the base `routine` rows, except that an NPC named in a shift of an event on that day
/// (anywhere) follows the shift rows instead. -> [{npc, from, to, place, why ('' = base, else event id)}].
pub fn routines(root: &Path, day: Option<i64>) -> Vec<Value> {
    let Some(sv) = crate::core::store::save_of(root) else { return vec![] };
    let cal = crate::core::clock::calendar(root);
    let day = day.unwrap_or_else(|| today_n(root, &cal));
    let mut shift = vec![];
    for e in events(root).iter().filter(|e| day_n(e, day, &cal) > 0) {
        for r in e["shifts"].as_array().into_iter().flatten() {
            shift.push(json!({"npc": r[0], "from": r[1], "to": r[2], "place": r[3], "why": e["id"]}));
        }
    }
    let base: Vec<[String; 4]> = sv.tx(|c| {
        let mut st = c.prepare("SELECT npc, from_time, to_time, place FROM routine ORDER BY rowid").map_err(|e| e.to_string())?;
        let v = st.query_map([], |r| {
            let g = |i: usize| r.get::<_, Option<String>>(i).map(|x| x.unwrap_or_default());
            Ok([g(0)?, g(1)?, g(2)?, g(3)?])
        }).and_then(|x| x.collect::<Result<Vec<_>, _>>()).map_err(|e| e.to_string());
        v
    }).unwrap_or_default();
    let mut out: Vec<Value> = base.into_iter().filter(|b| !shift.iter().any(|s| s["npc"] == b[0].as_str()))
        .map(|[n, a, b, pl]| json!({"npc": n, "from": a, "to": b, "place": pl, "why": ""})).collect();
    out.extend(shift);
    out
}

/// CODE FACTS provider (integration: `clock::register(almanac::facts_lines)`): what is on today where the hero is
/// (with the NPC shifts) + what begins soon.
pub fn facts_lines(root: &Path) -> String {
    if crate::core::store::save_of(root).is_none() {
        return String::new();
    }
    if events(root).is_empty() {
        return s("fact_none");
    }
    let names = chain(root, None);
    let where_ = |e: &Value| {
        let pl = e["place"].as_str().unwrap_or("");
        if pl.is_empty() {
            return s("fact_where_all");
        }
        let nm = names.iter().find(|(i, _)| i == pl).map_or(pl.to_string(), |(_, nm)| nm.clone());
        fill(&s("fact_where"), &[("name", nm)])
    };
    let mut lines = vec![];
    for e in today(root, None, None) {
        let sh: Vec<String> = e["shifts"].as_array().into_iter().flatten().map(|r| fill(&s("fact_shift"), &[
            ("npc", text_of(&r[0])), ("place", text_of(&r[3])), ("from", text_of(&r[1])), ("to", text_of(&r[2]))])).collect();
        let days = e["days"].as_i64().unwrap_or(1);
        let about = text_of(&e["about"]);
        lines.push(fill(&s("fact_today"), &[
            ("title", text_of(&e["title"])), ("kind", text_of(&e["kind"])), ("where", where_(&e)),
            ("about", if about.is_empty() { "-".into() } else { about }),
            ("span", if days > 1 { fill(&s("fact_span"), &[("n", e["day_n"].to_string()), ("days", days.to_string())]) } else { String::new() }),
            ("shifts", if sh.is_empty() { String::new() } else { fill(&s("fact_shifts"), &[("list", sh.join("; "))]) })]));
    }
    for e in upcoming(root, None, None) {
        lines.push(fill(&s("fact_soon"), &[("title", text_of(&e["title"])), ("kind", text_of(&e["kind"])), ("where", where_(&e)),
                                          ("n", e["in"].to_string()), ("date", text_of(&e["date"]))]));
    }
    lines.truncate(n("max_facts") as usize);
    lines.join("\n")
}

/// The calendar giver's instructions (prompts/almanac/propose.md) with this world's era and calendar shape. Panics
/// until make_promptpack.py has sealed the prompt (integration).
pub fn propose_prompt(root: &Path) -> String {
    let cal = crate::core::clock::calendar(root);
    let def = crate::world::world::text("default");
    let era = crate::core::store::save_of(root).and_then(|s| s.meta("world_era")).filter(|e| !e.is_empty()).unwrap_or_else(|| def.into());
    let shape = if cal.gregorian.is_some() {
        "Gregorian: 7-day weeks (weekday 1 = Monday), 12 months of 28-31 days".to_string()
    } else {
        let names = if cal.months.is_empty() { "numbered".to_string() } else { cal.months.join(", ") };
        format!("{}-day weeks, {} months of {} days ({} days a year); month names: {names}", cal.week, months_in_year(&cal),
                cal.month, cal.year_length)
    };
    let h = here(root);
    let known: Vec<String> = events(root).iter().map(|e| format!("{} ({})", text_of(&e["id"]), text_of(&e["title"]))).collect();
    fill(crate::ai::prompts::get("almanac/propose"), &[
        ("era", era), ("calendar", shape), ("here", if h.is_empty() { "-".into() } else { h }),
        ("max_days", n("max_days").to_string()), ("max_shifts", n("max_shifts").to_string()),
        ("known", if known.is_empty() { "none".into() } else { known.join(", ") })])
}

// ---------------------------------------------------------------- tests (parity with almanac.py)

#[cfg(test)]
mod tests {
    use super::*;
    const V: &str = include_str!("../../../python/rpgtui/data/almanac_vectors.json");

    #[test]
    fn almanac_vectors() {
        let v: Value = serde_json::from_str(V).unwrap();
        let cal_of = |c: &Value| crate::core::clock::parse_calendar(c["calendar"].as_str().unwrap(), c["epoch"].as_str().unwrap());
        for c in v["date_of"].as_array().unwrap() {
            let cal = cal_of(c);
            let got: Vec<[i64; 5]> = c["days"].as_array().unwrap().iter().map(|x| date_of(x.as_i64().unwrap(), &cal)).collect();
            assert_eq!(json!(got), c["want"], "{c}");
        }
        for c in v["starts"].as_array().unwrap() {
            let cal = cal_of(c);
            let got: Vec<i64> = (c["range"][0].as_i64().unwrap()..c["range"][1].as_i64().unwrap()).filter(|x| starts(&c["event"], *x, &cal)).collect();
            assert_eq!(json!(got), c["want"], "{c}");
        }
    }

    #[test]
    fn almanac_scenario() {
        let v: Value = serde_json::from_str(V).unwrap();
        let (sc, w) = (&v["scenario"], &v["want"]);
        let dir = std::env::temp_dir().join(format!("lb_almanac_{}", std::process::id())).join("vale");
        let _ = std::fs::remove_dir_all(&dir);
        let save = crate::core::store::Save::open(&dir).unwrap();
        assert!(crate::world::world::store_world(&save, &v["world"], None).unwrap().is_empty());
        for (name, text) in sc["files"].as_object().unwrap() {
            crate::core::store::write(&dir.join(name), text.as_str().unwrap()).unwrap();
        }
        for r in sc["routine"].as_array().unwrap() {
            save.con().execute("INSERT INTO routine(npc, from_time, to_time, place) VALUES (?1,?2,?3,?4)",
                rusqlite::params![r[0].as_str(), r[1].as_str(), r[2].as_str(), r[3].as_str()]).unwrap();
        }
        let chk = |k: &str, got: Value| assert_eq!(got, w[k], "{k}");
        chk("none", json!(facts_lines(&dir)));
        chk("adds", json!(sc["proposals"].as_array().unwrap().iter().map(|p| add(&dir, p)).collect::<Vec<_>>()));
        let mut days = serde_json::Map::new();
        for k in sc["days"].as_array().unwrap().iter().map(|x| x.as_i64().unwrap()) {
            crate::core::clock::set_now(&dir, k * 1440 + 600);
            days.insert(k.to_string(), json!({"today": today(&dir, None, None), "upcoming": upcoming(&dir, None, None),
                                              "routines": routines(&dir, None), "facts": facts_lines(&dir)}));
        }
        chk("days", Value::Object(days));
        chk("greyhold", json!(today(&dir, Some("city:greyhold"), sc["greyhold_day"].as_i64())));
        chk("doc", json!(String::from_utf8(save.get(DOC).unwrap()).unwrap()));
        let lg = events(&dir);
        save.con().execute_batch("DROP TABLE almanac").unwrap();
        chk("reimport", json!(events(&dir) == lg));
        save.close();
        drop(save);
        crate::core::store::rm_tree(dir.parent().unwrap());
    }
}
