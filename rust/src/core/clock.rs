//! Code clock + time costs (docs/features/code-clock-2a.md, Phase 2a). The app's code owns the in-world time: one
//! absolute minute counter per campaign (game.db meta `minute`, migrated once from STATE absolute_day + the HH:MM in
//! world_date), the CAMPAIGN.md calendar (`calendar`, `epoch`; any era), world_date rendered by code, AI-proposed turn
//! durations clamped per action kind (python/rpgtui/data/clock.json), /wait + /timeskip spent by code, timed events
//! (`timed_event`, at = absolute minute; crew's turn-keyed `event` table is untouched), and the CODE FACTS block with a
//! provider registry other tracks add lines to. `root` = the campaign dir (a game.db save, or a plain folder: then
//! nothing persists and the minute is derived each call). Twin: python rpgtui/core/clock.py.
#![allow(dead_code)] // the orchestrator wires the callers (engine / records / main)
use serde::Serialize;
use serde_json::Value;
use std::path::Path;
use std::sync::{Mutex, OnceLock};

fn d() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/clock.json")).expect("clock.json"))
}

const EVENT_SQL: &str = "CREATE TABLE IF NOT EXISTS timed_event (id TEXT PRIMARY KEY, at INTEGER, place TEXT, who TEXT, what TEXT, state TEXT)";

// ---------------------------------------------------------------- calendar

#[derive(Clone, Debug, PartialEq, Serialize)]
pub struct Cal {
    pub week: i64,
    pub month: i64,
    pub year_length: i64,
    pub hours: i64,
    pub era: String,
    pub start_year: i64,
    pub months: Vec<String>,
    pub gregorian: Option<[i64; 3]>,
}

impl Default for Cal {
    fn default() -> Cal {
        let c = &d()["calendar_default"];
        let n = |k: &str| c[k].as_i64().unwrap_or(1);
        Cal { week: n("week"), month: n("month"), year_length: n("year_length"), hours: n("hours"),
              era: c["era"].as_str().unwrap_or("").into(), start_year: n("start_year"), months: vec![], gregorian: None }
    }
}

fn digits(s: &str) -> bool {
    !s.is_empty() && s.bytes().all(|b| b.is_ascii_digit())
}

/// The ASCII digits at the start of s (after spaces), else None.
fn int_of(s: &str) -> Option<i64> {
    let t = s.trim_start();
    let n = t.bytes().take_while(u8::is_ascii_digit).count();
    if n == 0 { None } else { t[..n].parse().ok() }
}

fn month_no(name: &str) -> i64 {
    let low = name.to_lowercase();
    d()["gregorian_months"].as_array().and_then(|a| a.iter().position(|m| m.as_str().unwrap_or("").to_lowercase() == low))
        .map_or(0, |i| i as i64 + 1)
}

/// [y, m, d] from '2146-01-01', '1 January 2146' or 'January 1, 2146' in text, else None.
fn greg_date(text: &str) -> Option<[i64; 3]> {
    for tok in text.split(|c: char| !(c.is_ascii_alphanumeric() || c == '-')) {
        let p: Vec<&str> = tok.split('-').collect();
        if p.len() == 3 && p.iter().all(|x| digits(x)) && p[0].len() <= 6 && p[1].len() <= 2 && p[2].len() <= 2 {
            return Some([p[0].parse().ok()?, p[1].parse().ok()?, p[2].parse().ok()?]);
        }
    }
    let w: Vec<&str> = text.split(|c: char| !c.is_ascii_alphanumeric()).filter(|s| !s.is_empty()).collect();
    let small = |x: &str| digits(x) && x.len() <= 2;
    let year = |x: &str| digits(x) && x.len() <= 6;
    for (i, t) in w.iter().enumerate() {
        let m = month_no(t);
        if m == 0 {
            continue;
        }
        if i >= 1 && small(w[i - 1]) && i + 1 < w.len() && year(w[i + 1]) {
            return Some([w[i + 1].parse().ok()?, m, w[i - 1].parse().ok()?]);
        }
        if i + 2 < w.len() && small(w[i + 1]) && year(w[i + 2]) {
            return Some([w[i + 2].parse().ok()?, m, w[i + 1].parse().ok()?]);
        }
    }
    None
}

/// `key=value` pairs split on , and ; (key = the last word before =, lowercased; first wins).
fn kv(text: &str) -> Vec<(String, String)> {
    let mut out: Vec<(String, String)> = vec![];
    for seg in text.split([',', ';']) {
        let Some((k, v)) = seg.split_once('=') else { continue };
        let k = k.split_whitespace().last().unwrap_or("").to_lowercase();
        if !k.is_empty() && k.chars().all(|c| c.is_ascii_alphabetic() || c == '_') && !out.iter().any(|(x, _)| *x == k) {
            out.push((k, v.trim().to_string()));
        }
    }
    out
}

/// ("Year", 312) from "Year 312": the first all-digit word after a Capitalised word (+ the Capitalised words before).
fn era_of(epoch: &str) -> Option<(String, i64)> {
    let e = epoch.replace('"', " ");
    let w: Vec<&str> = e.split_whitespace().collect();
    let cap = |x: &str| x.chars().next().is_some_and(|c| c.is_ascii_uppercase());
    for i in 1..w.len() {
        let n = w[i].trim_end_matches([',', ';', ':', ')', '.']);
        if digits(n) && cap(w[i - 1]) {
            let mut j = i - 1;
            while j > 0 && cap(w[j - 1]) && !w[j - 1].ends_with([',', ';', ':', '.']) {
                j -= 1;
            }
            return Some((w[j..i].join(" ").trim_end_matches('.').to_string(), n.parse().ok()?));
        }
    }
    None
}

/// CAMPAIGN.md `calendar` + `epoch` -> the calendar (see python parse_calendar). Unknown / bad values = defaults.
pub fn parse_calendar(calendar: &str, epoch: &str) -> Cal {
    let mut cal = Cal::default();
    let (c, e) = (calendar.trim().trim_matches('"'), epoch.trim().trim_matches('"'));
    let kv = kv(c);
    let get = |k: &str| kv.iter().find(|(x, _)| x == k).map(|(_, v)| v.as_str());
    for (k, slot) in [("week", &mut cal.week), ("month", &mut cal.month), ("year_length", &mut cal.year_length), ("hours", &mut cal.hours)] {
        if let Some(n) = get(k).and_then(int_of).filter(|n| *n != 0) {
            *slot = n;
        }
    }
    if let Some(m) = get("months").filter(|m| !m.is_empty()) {
        cal.months = m.split(['|', '/']).map(str::trim).filter(|x| !x.is_empty()).map(String::from).collect();
    }
    let g = get("start").and_then(greg_date).or_else(|| greg_date(e));
    if g.is_some() || c.to_lowercase().contains("gregorian") {
        cal.gregorian = Some(g.unwrap_or([get("start_year").and_then(int_of).filter(|n| *n != 0).unwrap_or(2000), 1, 1]));
        cal.hours = 24;
        cal.week = 7;
        return cal;
    }
    if let Some((era, y)) = era_of(e) {
        cal.era = era;
        cal.start_year = y;
    } else if !e.is_empty() {
        cal.era = e.split('(').next().unwrap_or("").trim().trim_matches(['"', '\'']).trim().chars().take(24).collect();
    }
    if let Some(era) = get("era") {
        cal.era = era.trim_matches(['"', '\'']).to_string();
    }
    if let Some(sy) = get("start_year").map(str::trim) {
        let neg = sy.starts_with('-');
        if let Some(y) = int_of(if neg { &sy[1..] } else { sy }) {
            cal.start_year = if neg { -y } else { y }; // signed: an anchor can sit before year 0
        }
    }
    cal
}

const ANCHOR_SKIP: [&str; 9] = ["day", "days", "week", "month", "turn", "hour", "night", "morning", "evening"];

/// Existing saves (integration decision, code-clock-2a.md): the first time code takes over the clock it keeps the year
/// + era the save already shows: CAMPAIGN.md `calendar` gets `era=<shown>, start_year=<year at day 0>` (or
/// `start=YYYY-MM-DD`) appended. -> the new calendar value ("" = nothing to do). Twin: python clock.anchor.
pub fn anchor(root: &Path) -> String {
    let cp = root.join("CAMPAIGN.md");
    if !crate::core::store::is_file(&cp) {
        return String::new();
    }
    let c = crate::core::validate::md_fields(&cp);
    let text = crate::core::validate::map_get(&c, "calendar").unwrap_or("").trim().trim_matches('"').trim().to_string();
    let kvs = kv(&text);
    if kvs.iter().any(|(k, _)| k == "start_year" || k == "start") || text.to_lowercase().contains("gregorian") {
        return String::new();
    }
    let cal = parse_calendar(&text, crate::core::validate::map_get(&c, "epoch").unwrap_or(""));
    let st = crate::core::validate::md_fields(&root.join("STATE.md"));
    let shown = crate::core::validate::map_get(&st, "world_date").unwrap_or("").to_string();
    if cal.gregorian.is_some() || shown.trim().is_empty() {
        return String::new();
    }
    let day = now(root) / day_minutes(&cal);
    let add = if let Some([y, m, dd]) = greg_date(&shown) {
        let (y, m, dd) = civil_from_days(days_from_civil(y, m, dd) - day);
        format!("start={y:04}-{m:02}-{dd:02}")
    } else {
        let Some((era, year)) = era_of(&shown) else { return String::new() };
        if ANCHOR_SKIP.contains(&era.to_lowercase().as_str()) {
            return String::new();
        }
        let start = year - day / cal.year_length;
        if era == cal.era && start == cal.start_year {
            return String::new();
        }
        format!("era={era}, start_year={start}")
    };
    let value = if text.is_empty() { add } else { format!("{text}, {add}") };
    if let Ok(b) = crate::core::store::read(&cp) {
        let _ = crate::core::store::write(&cp, crate::core::tools::patch_row(&String::from_utf8_lossy(&b), "calendar", &value));
    }
    value
}

/// The campaign's calendar from CAMPAIGN.md (defaults when there is none).
pub fn calendar(root: &Path) -> Cal {
    let f = crate::core::validate::md_fields(&root.join("CAMPAIGN.md"));
    let g = |k| crate::core::validate::map_get(&f, k).unwrap_or("");
    parse_calendar(g("calendar"), g("epoch"))
}

pub fn day_minutes(cal: &Cal) -> i64 {
    cal.hours * 60
}

/// H. Hinnant days-from-civil (1970-01-01 = 0).
pub fn days_from_civil(y: i64, m: i64, d: i64) -> i64 {
    let y = if m <= 2 { y - 1 } else { y };
    let era = y.div_euclid(400);
    let yoe = y - era * 400;
    let doy = (153 * (m + if m > 2 { -3 } else { 9 }) + 2) / 5 + d - 1;
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    era * 146097 + doe - 719468
}

pub fn civil_from_days(z: i64) -> (i64, i64, i64) {
    let z = z + 719468;
    let era = z.div_euclid(146097);
    let doe = z - era * 146097;
    let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    (yoe + era * 400 + i64::from(m <= 2), m, d)
}

/// world_date text for an absolute minute ('Year 312 · 3/14 · 06:30', '14 Frost', '12 January 2146 · 06:12').
pub fn render(minute: i64, cal: &Cal) -> String {
    let dm = day_minutes(cal);
    let (day, m) = (minute.max(0) / dm, minute.max(0) % dm);
    let hm = format!("{:02}:{:02}", m / 60, m % 60);
    if let Some([y0, m0, d0]) = cal.gregorian {
        let (y, mo, dd) = civil_from_days(days_from_civil(y0, m0, d0) + day);
        let name = d()["gregorian_months"][(mo - 1) as usize].as_str().unwrap_or("");
        return format!("{dd} {name} {y} · {hm}");
    }
    let (year, doy) = (day / cal.year_length, day % cal.year_length);
    let (mi, md) = (doy / cal.month, doy % cal.month);
    let y = format!("{} {}", cal.era, cal.start_year + year).trim().to_string();
    let date = match cal.months.get(mi as usize) {
        Some(n) => format!("{} {n}", md + 1),
        None => format!("{}/{}", mi + 1, md + 1),
    };
    format!("{y} · {date} · {hm}")
}

pub fn day_part(minute: i64, cal: &Cal) -> &'static str {
    let pos = (minute.max(0) % day_minutes(cal)) * 1440 / day_minutes(cal);
    d()["day_parts"].as_array().into_iter().flatten()
        .filter(|p| p[0].as_i64().unwrap_or(0) <= pos).last().and_then(|p| p[1].as_str()).unwrap_or("")
}

/// '3 days 2 hours', '45 minutes', 'no time'.
pub fn span_text(minutes: i64, cal: &Cal) -> String {
    let dm = day_minutes(cal);
    let (dd, rest) = (minutes.max(0) / dm, minutes.max(0) % dm);
    let s: Vec<String> = [(dd, "day"), (rest / 60, "hour"), (rest % 60, "minute")].iter().filter(|(n, _)| *n != 0)
        .map(|(n, w)| format!("{n} {w}{}", if *n != 1 { "s" } else { "" })).collect();
    if s.is_empty() { "no time".into() } else { s.join(" ") }
}

// ---------------------------------------------------------------- durations

/// python re.findall(r"[0-9]+(?:\.[0-9]+)?|[a-z]+", text.lower())
fn tokens(text: &str) -> Vec<String> {
    let c: Vec<char> = text.to_lowercase().chars().collect();
    let (mut out, mut i) = (vec![], 0);
    while i < c.len() {
        let s = i;
        if c[i].is_ascii_digit() {
            while i < c.len() && c[i].is_ascii_digit() { i += 1; }
            if i + 1 < c.len() && c[i] == '.' && c[i + 1].is_ascii_digit() {
                i += 1;
                while i < c.len() && c[i].is_ascii_digit() { i += 1; }
            }
        } else if c[i].is_ascii_lowercase() {
            while i < c.len() && c[i].is_ascii_lowercase() { i += 1; }
        } else {
            i += 1;
            continue;
        }
        out.push(c[s..i].iter().collect());
    }
    out
}

/// '2 hours', 'a night', '3 days', 'half an hour', 'an hour and a half', '1h30', '90' (bare = minutes) -> minutes.
/// None when unreadable (an unknown word, nothing to count).
pub fn parse_duration(text: &str, cal: &Cal) -> Option<i64> {
    let dm = day_minutes(cal);
    let base = |u: &str| -> f64 {
        (match u {
            "minute" => 1, "hour" => 60, "day" => dm, "week" => cal.week * dm, "month" => cal.month * dm,
            "year" => cal.year_length * dm, "night" => d()["night_minutes"].as_i64().unwrap_or(480),
            "fortnight" => 2 * cal.week * dm, _ => 0,
        }) as f64
    };
    let (mut total, mut pend, mut art, mut last, mut seen) = (0.0f64, None::<f64>, false, 0.0f64, false);
    for tok in tokens(text) {
        if tok.as_bytes()[0].is_ascii_digit() {
            pend = tok.parse().ok();
            art = false;
        } else if let Some(u) = d()["units"][&tok].as_str() {
            let f = base(u);
            total += pend.unwrap_or(1.0) * f;
            (pend, art, last, seen) = (None, false, f, true);
        } else if let Some(v) = d()["numbers"][&tok].as_f64() {
            if tok == "a" || tok == "an" {
                if pend.is_none() {
                    (pend, art) = (Some(1.0), true);
                }
            } else if v < 1.0 {
                pend = Some(match pend { Some(p) if !art => p + v, _ => v });
                art = false;
            } else {
                (pend, art) = (Some(v), false);
            }
        } else if !d()["skip"].as_array().is_some_and(|a| a.iter().any(|s| s.as_str() == Some(tok.as_str()))) {
            return None;
        }
    }
    if let (Some(p), false) = (pend, art) {
        total += if p < 1.0 && last != 0.0 { p * last } else { p };
        seen = true;
    }
    seen.then(|| (total + 0.5).floor() as i64)
}

// ---------------------------------------------------------------- the counter

fn hhmm(text: &str) -> i64 {
    let c: Vec<char> = text.chars().collect();
    for i in 0..c.len() {
        if c[i] != ':' {
            continue;
        }
        let mut a = i;
        while a > 0 && c[a - 1].is_ascii_digit() { a -= 1; }
        let mut b = i + 1;
        while b < c.len() && c[b].is_ascii_digit() { b += 1; }
        if (1..=2).contains(&(i - a)) && b - i - 1 == 2 {
            let n = |s: &[char]| s.iter().collect::<String>().parse::<i64>().unwrap_or(0);
            return n(&c[a..i]) * 60 + n(&c[i + 1..b]);
        }
    }
    0
}

/// The minute the save's text implies: STATE absolute_day * day length + the HH:MM in world_date (0 when unknown).
pub fn derive_minute(root: &Path, cal: &Cal) -> i64 {
    let f = crate::core::validate::md_fields(&root.join("STATE.md"));
    let g = |k| crate::core::validate::map_get(&f, k).unwrap_or("");
    let Some(day) = int_of(g("absolute_day").trim().trim_matches('"')) else { return 0 };
    day * day_minutes(cal) + hhmm(g("world_date")).min(day_minutes(cal) - 1)
}

/// The absolute minute. game.db: meta `minute` (migrated once from the save text); a plain folder: derived.
pub fn now(root: &Path) -> i64 {
    let Some(s) = crate::core::store::save_of(root) else { return derive_minute(root, &calendar(root)) };
    if let Some(v) = s.meta("minute").filter(|v| digits(v)).and_then(|v| v.parse().ok()) {
        return v;
    }
    let m = derive_minute(root, &calendar(root));
    let _ = s.set_meta("minute", Some(&m.to_string()));
    m
}

pub fn set_now(root: &Path, minute: i64) {
    if let Some(s) = crate::core::store::save_of(root) {
        let _ = s.set_meta("minute", Some(&minute.max(0).to_string()));
    }
}

fn range(kind: &str) -> [i64; 3] {
    let a = &d()["actions"];
    let r = if a[kind].is_array() { &a[kind] } else { &a[d()["fallback_kind"].as_str().unwrap_or("other")] };
    [0, 1, 2].map(|i| r[i].as_i64().unwrap_or(0))
}

/// (minutes, clamped) for a kind: a missing / non-number proposal = the kind's default (not a clamp). The proposal is
/// a plan JSON value (int, float truncated, or an integer string).
pub fn clamp(kind: &str, proposed: &Value) -> (i64, bool) {
    let [lo, hi, df] = range(kind);
    let p = match proposed {
        Value::Number(n) => n.as_i64().or_else(|| n.as_f64().filter(|f| f.is_finite()).map(|f| f as i64)),
        Value::String(s) => s.trim().parse().ok(),
        _ => None,
    };
    match p {
        Some(p) => (p.clamp(lo, hi), !(lo..=hi).contains(&p)),
        None => (df, false),
    }
}

/// One turn's time cost: the AI's proposed minutes clamped to the kind's range, added to the counter.
pub fn advance(root: &Path, proposed: &Value, kind: &str) -> (i64, bool) {
    let (used, clamped) = clamp(kind, proposed);
    if used != 0 {
        set_now(root, now(root) + used);
    }
    (used, clamped)
}

/// What the commit writes to STATE.md (so the .md export carries the time): (world_date, absolute_day).
pub fn state_fields(root: &Path) -> (String, String) {
    let (cal, m) = (calendar(root), now(root));
    (render(m, &cal), (m / day_minutes(&cal)).to_string())
}

// ---------------------------------------------------------------- timed events

/// (id, at minute, place, who, what)
pub type Ev = (String, i64, String, String, String);

/// The .md copy of the pending timed events (export / import round trip).
pub const EVENTS_DOC: &str = "TIMED_EVENTS.md";
const EVENTS_HEAD: &str = "# Timed events — kept by the app's clock (at = absolute minute; do not edit)\n\n| id | at | place | who | what |\n|---|---|---|---|---|\n";

fn cell(v: &str) -> String {
    v.split_whitespace().collect::<Vec<_>>().join(" ").replace('|', "/")
}

fn doc_on(c: &rusqlite::Connection) -> Option<Vec<u8>> {
    c.query_row("SELECT body FROM doc WHERE path=?1", [EVENTS_DOC], |r| r.get(0)).ok()
}

/// Rewrite EVENTS_DOC from the pending rows (no doc while none ever existed).
pub(crate) fn save_events_on(c: &rusqlite::Connection) -> Result<(), String> {
    let rows: Vec<Ev> = c.prepare("SELECT id, at, place, who, what FROM timed_event WHERE state='pending' ORDER BY at, id")
        .and_then(|mut st| st.query_map([], |r| Ok((r.get(0)?, r.get::<_, Option<i64>>(1)?.unwrap_or(0),
            r.get::<_, Option<String>>(2)?.unwrap_or_default(), r.get::<_, Option<String>>(3)?.unwrap_or_default(),
            r.get::<_, Option<String>>(4)?.unwrap_or_default())))?.collect()).map_err(|e| e.to_string())?;
    if rows.is_empty() && doc_on(c).is_none() {
        return Ok(());
    }
    let body: String = rows.iter().map(|(i, a, p, w, x)| format!("| {} | {a} | {} | {} | {} |\n", cell(i), cell(p), cell(w), cell(x))).collect();
    crate::core::store::put_on(c, EVENTS_DOC, format!("{EVENTS_HEAD}{body}").as_bytes(), None)
}

/// A save without the table (new, or just imported from .md) builds it from EVENTS_DOC.
fn ensure_on(c: &rusqlite::Connection) {
    let has = c.query_row("SELECT 1 FROM sqlite_master WHERE type='table' AND name='timed_event'", [], |_| Ok(())).is_ok();
    if has {
        return;
    }
    let _ = c.execute_batch(EVENT_SQL);
    let body = doc_on(c).map(|b| String::from_utf8_lossy(&b).into_owned()).unwrap_or_default();
    for line in body.split('\n') {
        let cs: Vec<&str> = line.trim().trim_matches('|').split('|').map(str::trim).collect();
        if cs.len() == 5 && digits(cs[1]) {
            let _ = c.execute("INSERT OR REPLACE INTO timed_event(id, at, place, who, what, state) VALUES (?1,?2,?3,?4,?5,'pending')",
                              rusqlite::params![cs[0], cs[1].parse::<i64>().unwrap_or(0), cs[2], cs[3], cs[4]]);
        }
    }
}

fn rows(root: &Path, sql: &str, args: &[i64]) -> Vec<Ev> {
    let Some(s) = crate::core::store::save_of(root) else { return vec![] };
    let c = s.con();
    ensure_on(&c);
    let r = c.prepare(sql).and_then(|mut st| st.query_map(rusqlite::params_from_iter(args), |r| {
        Ok((r.get(0)?, r.get::<_, Option<i64>>(1)?.unwrap_or(0), r.get::<_, Option<String>>(2)?.unwrap_or_default(),
            r.get::<_, Option<String>>(3)?.unwrap_or_default(), r.get::<_, Option<String>>(4)?.unwrap_or_default()))
    })?.collect::<Result<Vec<Ev>, _>>());
    r.unwrap_or_default()
}

/// python re.sub(r"[^a-z0-9-]+", "-", raw.lower()).strip("-")
fn event_id(raw: &str) -> String {
    let (mut id, mut gap) = (String::new(), false);
    for ch in raw.to_lowercase().chars() {
        if ch.is_ascii_lowercase() || ch.is_ascii_digit() || ch == '-' {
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
    match v {
        Value::Null => String::new(),
        Value::String(s) => s.clone(),
        x => x.to_string(),
    }
}

/// Store timed events: each {id, place, who, what} + `at_minute` (absolute) or `in` (a duration from now: '2 days'
/// or minutes). Unreadable times are skipped. Returns the stored ids.
pub fn schedule(root: &Path, events: &[Value], at_from: Option<i64>) -> Vec<String> {
    let Some(s) = crate::core::store::save_of(root) else { return vec![] };
    let (cal, base) = (calendar(root), at_from.unwrap_or_else(|| now(root)));
    let mut ids = vec![];
    let _ = s.tx(|c| {
        ensure_on(c);
        for e in events {
            let at = match e.get("at_minute").and_then(Value::as_i64) {
                Some(a) => a,
                None => match e.get("in") {
                    Some(Value::Number(n)) if n.as_i64().is_some() => base + n.as_i64().unwrap_or(0).max(0),
                    Some(Value::String(t)) => match parse_duration(t, &cal) { Some(m) => base + m, None => continue },
                    _ => continue,
                },
            };
            let id = event_id(&e.get("id").map(text_of).unwrap_or_default());
            let id = if id.is_empty() { format!("tev-{at}") } else { id };
            let f = |k: &str| e.get(k).map(text_of).unwrap_or_default();
            c.execute("INSERT OR REPLACE INTO timed_event(id, at, place, who, what, state) VALUES (?1,?2,?3,?4,?5,?6)",
                      rusqlite::params![id, at, f("place"), f("who"), f("what"), "pending"]).map_err(|e| e.to_string())?;
            ids.push(id);
        }
        save_events_on(c)
    });
    ids
}

/// The minute of the first pending timed event in (after, upto], else None.
pub fn next_event(root: &Path, after: i64, upto: i64) -> Option<i64> {
    rows(root, "SELECT id, at, place, who, what FROM timed_event WHERE state='pending' AND at > ?1 AND at <= ?2 ORDER BY at, id LIMIT 1",
         &[after, upto]).first().map(|e| e.1)
}

/// Pending timed events whose minute has come (at <= upto; overdue ones too, so none is lost), oldest first, marked
/// fired.
pub fn events_due(root: &Path, upto: i64, mark: bool) -> Vec<Ev> {
    let r = rows(root, "SELECT id, at, place, who, what FROM timed_event WHERE state='pending' AND at <= ?1 ORDER BY at, id", &[upto]);
    if mark {
        fire(root, &r.iter().map(|e| e.0.clone()).collect::<Vec<_>>());
    }
    r
}

/// Mark timed events fired (+ their .md copy). A play turn's prep only peeks (events_due mark=false); its commit
/// fires them (phase6-robustness.md). Twin: python clock.fire.
pub fn fire(root: &Path, ids: &[String]) {
    if let (false, Some(s)) = (ids.is_empty(), crate::core::store::save_of(root)) {
        let _ = s.tx(|c| {
            for i in ids {
                c.execute("UPDATE timed_event SET state='fired' WHERE id=?1", [i]).map_err(|e| e.to_string())?;
            }
            save_events_on(c)
        });
    }
}


// ---------------------------------------------------------------- commands: /wait, /timeskip (code first)

#[derive(Debug, Clone)]
pub struct Passed {
    pub minutes: i64,
    pub clamped: bool,
    pub stopped: bool,
    pub due: Vec<Ev>,
    pub date: String,
    pub part: &'static str,
    /// what the AI narrates from
    pub note: String,
}

/// Spend a parsed duration (clamped to the kind's range), stopping early at the first pending timed event, then fire
/// what is due. Err = the duration is unreadable (show it to the player; no time passes).
pub fn pass_time(root: &Path, duration: &str, kind: &str) -> Result<Passed, String> {
    let cal = calendar(root);
    let Some(want) = parse_duration(duration, &cal) else {
        return Err(format!("can't read the duration '{duration}' (try: 30 minutes, 2 hours, a night, 3 days)"));
    };
    let (mut used, clamped) = clamp(kind, &Value::from(want));
    let t0 = now(root);
    let stop = next_event(root, t0, t0 + used);
    if let Some(s) = stop {
        used = s - t0;
    }
    set_now(root, t0 + used);
    let due = events_due(root, t0 + used, true);
    let t = t0 + used;
    let mut p = Passed { minutes: used, clamped, stopped: stop.is_some(), due, date: render(t, &cal), part: day_part(t, &cal), note: String::new() };
    p.note = pass_note(&p, kind, &cal);
    Ok(p)
}

pub fn timeskip(root: &Path, duration: &str) -> Result<Passed, String> {
    pass_time(root, duration, "timeskip")
}

pub fn pass_note(p: &Passed, kind: &str, cal: &Cal) -> String {
    let s = |k: &str| d()[k].as_str().unwrap_or("").to_string();
    let spent = span_text(p.minutes, cal);
    let ev = p.due.iter().map(|(_, _, pl, who, w)| if pl.is_empty() && who.is_empty() { w.clone() } else { format!("{w} @ {pl} ({who})") })
        .collect::<Vec<_>>().join("; ");
    s("pass_note").replace("{spent}", &spent).replace("{date}", &p.date).replace("{part}", p.part)
        .replace("{clamp_note}", &if p.clamped { s("clamp_note").replace("{spent}", &spent).replace("{kind}", kind) } else { String::new() })
        .replace("{stop_note}", &if p.stopped { s("stop_note") } else { String::new() })
        .replace("{due_note}", &if ev.is_empty() { String::new() } else { s("due_note").replace("{events}", &ev) })
}

// ---------------------------------------------------------------- CODE FACTS (the hook other tracks use)

/// A CODE FACTS line provider: '- ' line(s) for the campaign, "" = nothing to say.
pub type Fact = fn(&Path) -> String;

fn facts() -> &'static Mutex<Vec<Fact>> {
    static F: OnceLock<Mutex<Vec<Fact>>> = OnceLock::new();
    F.get_or_init(Default::default)
}

/// Add a provider (needs / practice / difficulty tracks); idempotent per function; run in registration order.
pub fn register(f: Fact) {
    let mut v = facts().lock().unwrap_or_else(|p| p.into_inner());
    if !v.iter().any(|g| *g as usize == f as usize) {
        v.push(f);
    }
}

pub fn time_fact(root: &Path) -> String {
    let (cal, m) = (calendar(root), now(root));
    d()["fact_time"].as_str().unwrap_or("").replace("{date}", &render(m, &cal)).replace("{part}", day_part(m, &cal))
        .replace("{day}", &(m / day_minutes(&cal)).to_string())
}

/// The CODE FACTS block for every agent prompt: the time line, then each registered provider's lines.
pub fn code_facts(root: &Path) -> String {
    let fs: Vec<Fact> = facts().lock().unwrap_or_else(|p| p.into_inner()).clone();
    let mut lines = vec![d()["facts_head"].as_str().unwrap_or("").to_string(), time_fact(root)];
    lines.extend(fs.iter().map(|f| f(root).trim_end().to_string()).filter(|s| !s.trim().is_empty()));
    lines.join("\n")
}

#[cfg(test)]
mod tests {
    use super::*;
    const V: &str = include_str!("../../../python/rpgtui/data/clock_vectors.json");

    #[test]
    fn clock_vectors() {
        let v: Value = serde_json::from_str(V).unwrap();
        let s = |x: &Value| x.as_str().unwrap_or("").to_string();
        for c in v["parse_calendar"].as_array().unwrap() {
            let got = serde_json::to_value(parse_calendar(&s(&c["calendar"]), &s(&c["epoch"]))).unwrap();
            assert_eq!(got, c["want"], "{c}");
        }
        for c in v["render"].as_array().unwrap() {
            let cal = parse_calendar(&s(&c["calendar"]), &s(&c["epoch"]));
            for (i, m) in c["minutes"].as_array().unwrap().iter().enumerate() {
                let m = m.as_i64().unwrap();
                assert_eq!(render(m, &cal), s(&c["want"][i]), "{c} {m}");
                assert_eq!(day_part(m, &cal), s(&c["parts"][i]), "{c} {m}");
            }
        }
        let cal = Cal::default();
        for c in v["parse_duration"].as_array().unwrap() {
            assert_eq!(parse_duration(&s(&c[0]), &cal), c[1].as_i64(), "{c}");
        }
        for c in v["clamp"].as_array().unwrap() {
            let (m, cl) = clamp(&s(&c[0]), &c[1]);
            assert_eq!((m, cl), (c[2][0].as_i64().unwrap(), c[2][1].as_bool().unwrap()), "{c}");
        }
        for c in v["span_text"].as_array().unwrap() {
            assert_eq!(span_text(c[0].as_i64().unwrap(), &cal), s(&c[1]), "{c}");
        }
        for (k, r) in d()["actions"].as_object().unwrap() {
            let [lo, hi, df] = [0, 1, 2].map(|i| r[i].as_i64().unwrap());
            assert!(lo <= df && df <= hi, "{k}");
        }
        for (y, m, dd) in [(2146, 1, 1), (2000, 2, 29), (1970, 1, 1), (-44, 3, 15), (12146, 12, 31)] {
            assert_eq!(civil_from_days(days_from_civil(y, m, dd)), (y, m, dd));
        }
        assert_eq!(days_from_civil(1970, 1, 1), 0);
    }

    #[test]
    fn clock_save() {
        let v: Value = serde_json::from_str(V).unwrap();
        let sc = &v["scenario"];
        let dir = std::env::temp_dir().join(format!("lb_clock_{}", std::process::id())).join("vale");
        let _ = std::fs::remove_dir_all(&dir);
        let save = crate::core::store::Save::open(&dir).unwrap();
        crate::core::store::write(&dir.join("CAMPAIGN.md"), sc["campaign"].as_str().unwrap()).unwrap();
        crate::core::store::write(&dir.join("STATE.md"), sc["state"].as_str().unwrap()).unwrap();
        let mig = sc["migrated"].as_i64().unwrap();
        assert_eq!(now(&dir), mig);
        assert_eq!(save.meta("minute"), Some(mig.to_string()));
        assert_eq!(advance(&dir, &Value::from(9999), "talk"), (60, true));
        assert_eq!(now(&dir), mig + 60);
        assert_eq!(advance(&dir, &Value::Null, "look"), (5, false));
        let ids = schedule(&dir, sc["events"].as_array().unwrap(), None);
        assert_eq!(serde_json::to_value(&ids).unwrap(), sc["event_ids"]);
        let r = timeskip(&dir, "3 days").unwrap();
        let k = &sc["skip"];
        assert_eq!((r.minutes, r.stopped, r.date.as_str(), r.note.as_str()),
                   (k["minutes"].as_i64().unwrap(), k["stopped"].as_bool().unwrap(), k["date"].as_str().unwrap(), k["note"].as_str().unwrap()));
        assert_eq!(serde_json::to_value(r.due.iter().map(|e| e.0.clone()).collect::<Vec<_>>()).unwrap(), sc["skip_due"]);
        let (wd, day) = state_fields(&dir);
        assert_eq!((wd.as_str(), day.as_str()), (sc["state_fields"]["world_date"].as_str().unwrap(), sc["state_fields"]["absolute_day"].as_str().unwrap()));
        assert!(pass_time(&dir, "three bananas", "wait").unwrap_err().starts_with("can't read"));
        register(|_| "- Hunger: fed.".into());
        assert_eq!(code_facts(&dir), sc["facts"].as_str().unwrap());
        // timed events round-trip through TIMED_EVENTS.md (export -> import rebuilds the table)
        schedule(&dir, &[serde_json::json!({"id": "Late Bell", "in": "2 days", "place": "loc:a|b", "who": "npc:x", "what": "rings"})], None);
        let doc = String::from_utf8(save.get(EVENTS_DOC).unwrap()).unwrap();
        assert!(doc.contains("| late-bell | ") && doc.contains("loc:a/b"), "{doc}");
        save.con().execute_batch("DROP TABLE timed_event").unwrap();
        assert!(next_event(&dir, 0, 1_000_000_000).is_some(), "rebuilt from the doc");
        assert!(events_due(&dir, 1_000_000_000, true).iter().any(|e| e.0 == "late-bell"));
        assert!(!String::from_utf8(save.get(EVENTS_DOC).unwrap()).unwrap().contains("late-bell"), "fired events leave the doc");
        save.close();
        drop(save);
        crate::core::store::rm_tree(dir.parent().unwrap());
    }

    #[test]
    fn clock_anchor() {
        // anchoring an existing save on the date it shows (era + year; Gregorian start)
        let base = std::env::temp_dir().join(format!("lb_clock_anchor_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&base);
        let open = |name: &str, camp: &str, state: &str| {
            let dir = base.join(name);
            let s = crate::core::store::Save::open(&dir).unwrap();
            crate::core::store::write(&dir.join("CAMPAIGN.md"), camp).unwrap();
            crate::core::store::write(&dir.join("STATE.md"), state).unwrap();
            (dir, s)
        };
        let (dir, s1) = open("old", "| field | value |\n|---|---|\n| epoch | Ascension Year |\n",
                             "| field | value |\n|---|---|\n| absolute_day | 7468 |\n| world_date | AY 15 · 9/6 · 08:00 |\n");
        assert_eq!(anchor(&dir), "era=AY, start_year=-5");
        assert!(render(now(&dir), &calendar(&dir)).starts_with("AY 15 · "), "{}", render(now(&dir), &calendar(&dir)));
        assert_eq!(anchor(&dir), "", "once");
        let (dir2, s2) = open("old2", "| field | value |\n|---|---|\n| calendar | 12 months |\n",
                              "| field | value |\n|---|---|\n| absolute_day | 10 |\n| world_date | 12 January 2146, 06:00 |\n");
        assert_eq!(anchor(&dir2), "12 months, start=2146-01-02");
        assert!(render(now(&dir2), &calendar(&dir2)).starts_with("12 January 2146"));
        s1.close();
        s2.close();
        drop((s1, s2));
        crate::core::store::rm_tree(&base);
    }
}
