//! practice.rs — practice + skills (docs/features/practice-skills.md). Twin of python/rpgtui/power/practice.py; both pinned
//! by python/rpgtui/data/practice_vectors.json, tuned by python/rpgtui/data/practice.json (`cargo test practice`).
//!
//! `log` turns the turn's practice tags into Records change requests (ledger row in PRACTICE.md, Novice registration
//! on CHARACTER.md, training DP, rank ups) that the caller appends to the turn's changes AFTER `guard`, so Records
//! commits them with the turn. `facts_lines` / `fact` = the CODE FACTS lines; `guard` = what Records must refuse.
#![allow(dead_code)] // wired by the integration step (engine / crew / records callers)

use crate::items::charsheet::{self, slug, Sheet};
use crate::core::records::{self, cells, py_dumps, py_str, tables, J};
use crate::core::tools::{patch_row, replace_section};
use serde::Serialize;
use serde_json::Value;
use std::collections::HashMap;
use std::path::Path;
use std::sync::OnceLock;

fn cfg() -> &'static Value {
    static C: OnceLock<Value> = OnceLock::new();
    C.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/practice.json")).expect("practice.json"))
}
fn ci(k: &str) -> i64 {
    cfg()[k].as_i64().unwrap_or(0)
}
fn thr(r: i64) -> i64 {
    cfg()["sessions_for_rank"][r as usize].as_i64().unwrap_or(i64::MAX)
}
fn ranks() -> Vec<String> {
    cfg()["ranks"].as_array().map(|a| a.iter().filter_map(|x| x.as_str().map(String::from)).collect()).unwrap_or_default()
}
fn max_rank() -> i64 {
    ranks().len() as i64 - 1
}
pub fn ledger_file() -> &'static str {
    cfg()["ledger_file"].as_str().unwrap_or("PRACTICE.md")
}
fn aliases() -> &'static HashMap<String, String> {
    static A: OnceLock<HashMap<String, String>> = OnceLock::new();
    A.get_or_init(|| {
        let mut m = HashMap::new();
        for (canon, alts) in cfg()["aliases"].as_object().into_iter().flatten() {
            m.insert(slug(canon), canon.clone());
            for a in alts.as_array().into_iter().flatten().filter_map(|x| x.as_str()) {
                m.insert(slug(a), canon.clone());
            }
        }
        m
    })
}

// ---------------------------------------------------------------- names

/// lowercase, no (parenthetical), no rating numbers, single spaces; then the alias table.
fn base(name: &str) -> String {
    let c: Vec<char> = name.to_lowercase().chars().collect();
    let mut s = String::new();
    let mut i = 0;
    while i < c.len() {
        if c[i] == '(' {
            if let Some(j) = c[i + 1..].iter().position(|&x| x == ')') {
                s.push(' ');
                i += j + 2;
                continue;
            }
        }
        s.push(c[i]);
        i += 1;
    }
    let c: Vec<char> = s.chars().collect();
    let (mut t, mut i) = (String::new(), 0);
    while i < c.len() {
        let signed = (c[i] == '-' || c[i] == '+') && c.get(i + 1).is_some_and(|x| x.is_ascii_digit());
        if signed || c[i].is_ascii_digit() {
            i += 1 + usize::from(signed);
            while i < c.len() && c[i].is_ascii_digit() {
                i += 1;
            }
            if c.get(i) == Some(&'/') && c.get(i + 1).is_some_and(|x| x.is_ascii_digit()) {
                i += 1;
                while i < c.len() && c[i].is_ascii_digit() {
                    i += 1;
                }
            }
            t.push(' ');
            continue;
        }
        t.push(c[i]);
        i += 1;
    }
    let t = t.replace('_', " ").split_whitespace().collect::<Vec<_>>().join(" ");
    aliases().get(&slug(&t)).cloned().unwrap_or(t)
}

fn stem(s: &str) -> &str {
    for suf in ["ing", "ery", "ers", "er", "s"] {
        if s.ends_with(suf) && s.len() >= suf.len() + 3 {
            return &s[..s.len() - suf.len()];
        }
    }
    s
}

fn same(a: &str, b: &str) -> bool {
    a == b || stem(a) == stem(b) || (!a.contains('-') && !b.contains('-') && a.len().min(b.len()) >= 4 && (a.starts_with(b) || b.starts_with(a)))
}

fn title(s: &str) -> String {
    s.split_whitespace()
        .map(|w| {
            let mut ch = w.chars();
            ch.next().map(|f| f.to_uppercase().collect::<String>() + ch.as_str()).unwrap_or_default()
        })
        .collect::<Vec<_>>()
        .join(" ")
}

fn sid_of(name: &str) -> String {
    slug(&base(name))
}

/// -> (id, display name); a match in `known` (sheet / ledger names) returns that name's id and spelling.
pub fn normalize_skill(name: &str, known: &[String]) -> (String, String) {
    let sid = sid_of(name);
    for k in known {
        let kid = sid_of(k);
        if !kid.is_empty() && !sid.is_empty() && same(&kid, &sid) {
            return (kid, k.clone());
        }
    }
    (sid, title(&base(name)))
}

// ---------------------------------------------------------------- reading the save

pub(crate) fn read(root: &Path, rel: &str) -> String {
    let p = root.join(rel);
    if !crate::core::store::is_file(&p) {
        return String::new();
    }
    crate::core::store::read_to_string(&p).unwrap_or_default().replace("\r\n", "\n").replace('\r', "\n")
}

fn int(s: &str) -> i64 {
    let d: String = s.chars().skip_while(|c| !c.is_ascii_digit()).take_while(|c| c.is_ascii_digit()).collect();
    d.parse().unwrap_or(0)
}

#[derive(Serialize, Clone, Debug, PartialEq)]
pub struct Row { pub actor: String, pub skill: String, pub name: String, pub sessions: i64, pub minutes: i64, pub last_turn: i64 }

/// PRACTICE.md rows (store::derive_on -> the `practice` table).
pub fn ledger_text(text: &str) -> Vec<Row> {
    let lines: Vec<&str> = text.split('\n').collect();
    let mut out = Vec::new();
    for t in tables(text) {
        if !["actor", "skill", "sessions"].iter().all(|c| t.col(c).is_some()) {
            continue;
        }
        for &i in &t.rows {
            let c = cells(lines[i]);
            let g = |k: &str| t.col(k).and_then(|j| c.get(j)).cloned().unwrap_or_default();
            let (actor, skill) = (g("actor"), g("skill"));
            if actor.is_empty() || skill.is_empty() {
                continue;
            }
            let name = if g("name").is_empty() { skill.clone() } else { g("name") };
            out.push(Row { actor, skill, name, sessions: int(&g("sessions")), minutes: int(&g("minutes")), last_turn: int(&g("turn")) });
        }
    }
    out
}

/// store::derive_on: refresh the `practice` table from PRACTICE.md (inside the store transaction).
/// ponytail: not in store DUMP_TABLES (its source doc is); add it with a store_vectors regen.
pub fn derive_on(c: &rusqlite::Connection) -> Result<(), String> {
    c.execute("DELETE FROM practice", []).map_err(|e| e.to_string())?;
    let body: Option<Vec<u8>> = c.query_row("SELECT body FROM doc WHERE path=?1", [ledger_file()], |r| r.get(0)).ok();
    let text = String::from_utf8(body.unwrap_or_default()).unwrap_or_default().replace("\r\n", "\n");
    for r in ledger_text(&text) {
        c.execute("INSERT OR REPLACE INTO practice(actor, skill, name, sessions, minutes, last_turn) VALUES (?1,?2,?3,?4,?5,?6)",
                  rusqlite::params![r.actor, r.skill, r.name, r.sessions, r.minutes, r.last_turn]).map_err(|e| e.to_string())?;
    }
    Ok(())
}

fn state(root: &Path) -> Vec<(String, String)> {
    records::state_map_text(&read(root, "STATE.md"))
}

fn sget(st: &[(String, String)], k: &str) -> Option<String> {
    st.iter().find(|(x, _)| x == k).map(|(_, v)| v.clone())
}

pub fn hero_id(root: &Path) -> String {
    let h = sget(&state(root), "character_id").unwrap_or_default().trim().to_string();
    if h.is_empty() { "hero".into() } else { h }
}

fn rating(sheet: &Sheet, sid: &str) -> Option<i64> {
    sheet.skills.iter().filter(|s| same(&sid_of(&s.name), sid)).map(|s| s.rating).max()
}

fn sessions_rank(n: i64) -> i64 {
    (0..=max_rank()).filter(|&r| n >= thr(r)).max().unwrap_or(0)
}

pub fn rank_name(r: i64) -> String {
    ranks()[r.clamp(0, max_rank()) as usize].clone()
}

/// (rating, rank name). The hero: the sheet's rating; anyone else: what their practice sessions earned.
pub fn rank_of(root: &Path, actor: &str, skill: &str) -> (i64, String) {
    let sheet = (actor == hero_id(root)).then(|| charsheet::parse(root));
    let rows = ledger_text(&read(root, ledger_file()));
    let mut known: Vec<String> = sheet.as_ref().map(|s| s.skills.iter().map(|x| x.name.clone()).collect()).unwrap_or_default();
    known.extend(rows.iter().filter(|r| r.actor == actor).map(|r| r.name.clone()));
    let (sid, _) = normalize_skill(skill, &known);
    let r = match &sheet {
        Some(sh) => rating(sh, &sid).unwrap_or(0),
        None => rows.iter().find(|x| x.actor == actor && x.skill == sid).map_or(0, |x| sessions_rank(x.sessions)),
    };
    (r, rank_name(r))
}

// ---------------------------------------------------------------- tagging + logging

#[derive(Serialize, Clone, Debug, PartialEq)]
pub struct Entry { pub actor: String, pub skill: String, pub minutes: i64, pub kind: String }

#[derive(Serialize, Clone, Debug, PartialEq)]
pub struct Event { pub event: String, pub actor: String, pub skill: String, pub text: String }

/// DP one session earns: training always pays (floor), a use in play pays use_dp (skillfx modifiers apply with a root).
pub fn train_dp(minutes: i64, kind: &str, root: Option<&Path>) -> i64 {
    let v = |k: &str| root.map_or(ci(k), |r| crate::power::skillfx::vali(r, &format!("practice.{k}"), ci(k), None));
    if kind != "train" {
        return v("use_dp");
    }
    (minutes.div_euclid(v("train_minutes_per_dp").max(1))).max(v("train_dp_floor")).min(v("train_dp_cap"))
}

fn vs(v: &Value) -> String {
    match v {
        Value::Null => String::new(),
        Value::String(s) => s.clone(),
        o => o.to_string(),
    }
}

/// Practice entries a turn plan implies: each check's first non-attribute capability_from term, plus the Director's
/// explicit `practice` tags [{actor, skill, minutes?, kind?}].
pub fn tags_from_plan(root: &Path, plan: &Value, minutes: i64) -> Vec<Entry> {
    let hero = hero_id(root);
    let mut skip: Vec<String> = cfg()["attribute_words"].as_array().into_iter().flatten().filter_map(|x| x.as_str()).map(slug).collect();
    if crate::core::store::is_file(&root.join("CHARACTER.md")) {
        let sh = charsheet::parse(root);
        skip.extend(sh.attributes.iter().chain(sh.abilities.iter()).map(|a| sid_of(&a.name)));
    }
    let who = |a: &Value| {
        let a = vs(a).trim().to_string();
        if ["", "hero", "player", "pc", "you"].contains(&a.to_lowercase().as_str()) || a.to_lowercase() == hero.to_lowercase() { hero.clone() } else { a }
    };
    let mut out = Vec::new();
    for c in plan["checks"].as_array().into_iter().flatten() {
        let from = vs(&c["capability_from"]);
        for term in from.split(['+', ',', ';', '&']) {
            let b = sid_of(term);
            if !b.is_empty() && !skip.contains(&b) {
                out.push(Entry { actor: who(&c["actor"]), skill: term.trim().into(), minutes, kind: "use".into() });
                break;
            }
        }
    }
    for t in plan["practice"].as_array().into_iter().flatten() {
        let sk = vs(&t["skill"]).trim().to_string();
        if !t.is_object() || sk.is_empty() {
            continue;
        }
        let m = t["minutes"].as_i64().filter(|&m| m != 0).unwrap_or(minutes);
        let kind = Some(vs(&t["kind"])).filter(|k| !k.is_empty()).unwrap_or_else(|| "use".into());
        out.push(Entry { actor: who(&t["actor"]), skill: sk, minutes: m, kind });
    }
    out
}

fn hm(m: i64) -> String {
    let (h, m) = (m / 60, m % 60);
    if h > 0 && m > 0 { format!("{h}h {m}m") } else if h > 0 { format!("{h}h") } else { format!("{m}m") }
}

fn obj(kv: &[(&str, J)]) -> J {
    J::Obj(kv.iter().map(|(k, v)| (k.to_string(), v.clone())).collect())
}
fn s(v: &str) -> J {
    J::s(v)
}
fn n(v: i64) -> J {
    J::Num(v.into())
}

fn after3(section: &str) -> String {
    section.get(3..).unwrap_or("").trim().to_lowercase()
}

fn new_cell(old: &str, r: i64) -> String {
    match old.find(|c: char| c.is_ascii_digit()) {
        Some(i) => {
            let j = old[i..].find(|c: char| !c.is_ascii_digit()).map_or(old.len(), |k| i + k);
            format!("{}{r}{}", &old[..i], &old[j..])
        }
        None => r.to_string(),
    }
}

/// ('## heading' line, body) per section.
fn sections(text: &str) -> Vec<(String, String)> {
    let (mut out, mut head, mut body): (Vec<(String, String)>, Option<String>, Vec<&str>) = (vec![], None, vec![]);
    for ln in text.split('\n') {
        if ln.starts_with("## ") {
            if let Some(h) = head.take() {
                out.push((h, body.join("\n")));
            }
            head = Some(ln.trim().to_string());
            body.clear();
        } else if head.is_some() {
            body.push(ln);
        }
    }
    if let Some(h) = head {
        out.push((h, body.join("\n")));
    }
    out
}

/// Change requests that put `name` at rating `new` on CHARACTER.md.
pub(crate) fn sheet_ops(text: &str, name: &str, sid: &str, old: Option<i64>, new: i64, tree: bool) -> Vec<J> {
    let why = ("why", s("practice"));
    let mut ops = Vec::new();
    let lines: Vec<&str> = text.split('\n').collect();
    let ts = tables(text);
    let t = ts.iter().find(|t| t.col("skill").is_some() && after3(&t.section).starts_with("skills"));
    let mut row: Option<Vec<(String, String)>> = None;
    if let Some(t) = t {
        let si = t.col("skill").unwrap();
        for &i in &t.rows {
            let c = cells(lines[i]);
            if si < c.len() && same(&sid_of(&c[si]), sid) {
                row = Some(t.head.iter().cloned().zip(c.into_iter()).collect());
                break;
            }
        }
    }
    let rg = |r: &Vec<(String, String)>, k: &str| r.iter().find(|(x, _)| x == k).map(|(_, v)| v.clone()).unwrap_or_default();
    match (t, row) {
        (Some(t), Some(r)) => ops.push(obj(&[("op", s("row")), ("file", s("CHARACTER.md")), ("table", s(&t.section)),
            ("match", obj(&[("skill", s(&rg(&r, "skill")))])), ("values", obj(&[("rating", s(&new_cell(&rg(&r, "rating"), new)))])), why.clone()])),
        (Some(t), None) => {
            let mut v = vec![("skill", s(name)), ("rating", s(&new.to_string()))];
            if t.col("desc").is_some() {
                v.push(("desc", s("learned by practice")));
            }
            ops.push(obj(&[("op", s("row")), ("file", s("CHARACTER.md")), ("table", s(&t.section)), ("values", obj(&v)), why.clone()]));
        }
        (None, _) => {
            let tab = format!("| skill | rating |\n|---|---|\n| {name} | {new} |\n");
            let secs = sections(text);
            match secs.iter().find(|(h, _)| after3(h).starts_with("skills")).map(|(h, _)| h.clone()) {
                None => ops.push(obj(&[("op", s("section")), ("file", s("CHARACTER.md")), ("heading", s("## Skills")), ("text", s(&tab)), why.clone()])),
                Some(sec) => {
                    let body = secs.iter().rev().find(|(h, _)| *h == sec).map(|(_, b)| b.trim_end_matches('\n').to_string()).unwrap_or_default();
                    let text = if body.trim().is_empty() { tab } else { format!("{body}\n\n{tab}") };
                    ops.push(obj(&[("op", s("section")), ("file", s("CHARACTER.md")), ("heading", s(&sec)), ("text", s(&text)), why.clone()]));
                }
            }
        }
    }
    if tree {
        let nodes: Vec<_> = ts.iter().filter(|t| t.col("node").is_some() && t.col("tier").is_some()).collect();
        let nid = format!("sk:{sid}");
        if let Some(t0) = nodes.first() {
            let ni = t0.col("node").unwrap();
            let has = t0.rows.iter().any(|&i| cells(lines[i]).get(ni).is_some_and(|x| *x == nid));
            if has {
                ops.push(obj(&[("op", s("row")), ("file", s("CHARACTER.md")), ("table", s(&t0.section)), ("match", obj(&[("node", s(&nid))])),
                    ("values", obj(&[("tier", s(&new.to_string())), ("status", s("owned"))])), why.clone()]));
            } else if old.is_none() {
                ops.push(obj(&[("op", s("row")), ("file", s("CHARACTER.md")), ("table", s(&t0.section)),
                    ("values", obj(&[("node", s(&nid)), ("name", s(name)), ("branch", s("Skills")), ("kind", s("skill")), ("tier", s(&new.to_string())),
                        ("requires", s("-")), ("cost_dp", s("0")), ("status", s("owned")), ("desc", s("learned by practice"))])), why]));
            }
        }
    }
    ops
}

struct Agg { actor: String, sid: String, name: String, n: i64, min: i64, dp: i64, train: i64 }

/// Practice entries -> (change requests, events). Pure: reads the save, writes nothing; the caller appends the ops to
/// the turn's changes (after guard) so Records commits them with the turn. Twin: python practice.log.
pub fn log(root: &Path, entries: &[Entry]) -> (Vec<J>, Vec<Event>) {
    log_after(root, entries, &[])
}

/// The DP the turn's other change requests leave (stat ops on `dp`, in order: delta adds, set replaces), from `dp`.
fn dp_after(prior: &[J], dp: i64) -> i64 {
    let num = |x: &J| records::num(Some(&py_str(x))).map(|f| f as i64);
    prior.iter().filter(|c| c.get("op") == Some(&J::s("stat")) && c.get("key").is_some_and(|k| py_str(k).trim().to_lowercase() == "dp"))
        .fold(dp, |d, c| match c.get("set") {
            Some(s) => num(s).unwrap_or(d),
            None => c.get("delta").map_or(Some(0), num).map_or(d, |x| d + x),
        })
}

/// `log` counted AFTER the turn's other DP ops (`prior`, e.g. the AI spending DP in the same turn), so auto-buy never
/// takes DP below 0 (practice-skills.md "Must fix at integration").
pub fn log_after(root: &Path, entries: &[Entry], prior: &[J]) -> (Vec<J>, Vec<Event>) {
    let hero = hero_id(root);
    let lf = ledger_file();
    let rows = ledger_text(&read(root, lf));
    let ch = read(root, "CHARACTER.md");
    let sheet = (!ch.is_empty()).then(|| charsheet::parse(root));
    let mut st_dp = records::num(sget(&state(root), "dp").as_deref());
    let mut dp = dp_after(prior, sheet.as_ref().map_or(0, |s| s.dp));
    let mut agg: Vec<Agg> = Vec::new();
    for e in entries {
        let actor = if e.actor.trim().is_empty() { hero.clone() } else { e.actor.trim().to_string() };
        let mut known: Vec<String> = match &sheet { Some(sh) if actor == hero => sh.skills.iter().map(|x| x.name.clone()).collect(), _ => vec![] };
        known.extend(rows.iter().filter(|r| r.actor == actor).map(|r| r.name.clone()));
        let (sid, name) = normalize_skill(&e.skill, &known);
        if sid.is_empty() {
            continue;
        }
        let i = match agg.iter().position(|a| a.actor == actor && a.sid == sid) {
            Some(i) => i,
            None => {
                agg.push(Agg { actor: actor.clone(), sid, name, n: 0, min: 0, dp: 0, train: 0 });
                agg.len() - 1
            }
        };
        let mins = e.minutes.max(0);
        let kind = if e.kind.is_empty() { "use" } else { e.kind.as_str() };
        let a = &mut agg[i];
        a.n += 1;
        a.min += mins;
        a.dp += if actor == hero { train_dp(mins, kind, Some(root)) } else { 0 };
        a.train += if e.kind == "train" { mins } else { 0 };
    }
    let (mut ops, mut events) = (Vec::new(), Vec::new());
    for a in &agg {
        let ev = |events: &mut Vec<Event>, k: &str, text: String| events.push(Event { event: k.into(), actor: a.actor.clone(), skill: a.sid.clone(), text });
        let old_row = rows.iter().find(|r| r.actor == a.actor && r.skill == a.sid);
        let before = old_row.map_or(0, |r| r.sessions);
        let (cnt, mins) = (before + a.n, old_row.map_or(0, |r| r.minutes) + a.min);
        let name = old_row.map_or(a.name.clone(), |r| r.name.clone());
        let why = ("why", s("practice"));
        if old_row.is_some() {
            ops.push(obj(&[("op", s("row")), ("file", s(lf)), ("match", obj(&[("actor", s(&a.actor)), ("skill", s(&a.sid))])),
                ("values", obj(&[("sessions", s(&cnt.to_string())), ("minutes", s(&mins.to_string()))])), why]));
        } else {
            ops.push(obj(&[("op", s("row")), ("file", s(lf)), ("values", obj(&[("actor", s(&a.actor)), ("skill", s(&a.sid)), ("name", s(&name)),
                ("sessions", s(&cnt.to_string())), ("minutes", s(&mins.to_string()))])), why]));
        }
        let sheet = match &sheet {
            Some(sh) if a.actor == hero => sh,
            _ => {
                ev(&mut events, "practice", format!("{} practised {name}: session {cnt} ({})", a.actor, rank_name(sessions_rank(cnt))));
                continue;
            }
        };
        let mut dp_op = |ops: &mut Vec<J>, d: i64, dp: i64, why: String| {
            let amt = if st_dp.is_some() { vec![("delta", n(d))] } else { vec![("set", n(dp)), ("new", J::Bool(true))] };
            let mut kv = vec![("op", s("stat")), ("key", s("dp"))];
            kv.extend(amt);
            kv.push(("why", s(&why)));
            ops.push(obj(&kv));
            st_dp = Some(dp as f64);
        };
        if a.dp != 0 {
            dp += a.dp;
            dp_op(&mut ops, a.dp, dp, format!("training {name}"));
            ev(&mut events, "dp", format!("+{} DP for {} training in {name}", a.dp, hm(a.train)));
        }
        let old = rating(sheet, &a.sid);
        let mut r = old.unwrap_or(0);
        let mut spent = 0;
        if r == 0 && cnt >= thr(1) {
            r = 1;
            ev(&mut events, "registered", format!("{name} is on the sheet: {}", rank_name(1)));
        }
        while r < max_rank() && cnt >= thr(r + 1) {
            let c = charsheet::cost(&sheet.costs, "skill", r + 1).unwrap_or(i64::MAX);
            if !cfg()["auto_buy"].as_bool().unwrap_or(false) || dp < c {
                if before < thr(r + 1) {
                    ev(&mut events, "ready", format!("{name} is ready for {}: needs {c} DP (have {dp})", rank_name(r + 1)));
                }
                break;
            }
            r += 1;
            dp -= c;
            spent += c;
            ev(&mut events, "ranked", format!("{name} ranked up: {} (-{c} DP)", rank_name(r)));
        }
        if r != old.unwrap_or(0) {
            ops.extend(sheet_ops(&ch, &name, &a.sid, old, r, !sheet.tree_derived));
        }
        if spent != 0 {
            dp_op(&mut ops, -spent, dp, format!("rank up {name}"));
        }
        let tail = if r < max_rank() { format!("; {} at {} sessions)", rank_name(r + 1), thr(r + 1)) } else { ")".into() };
        ev(&mut events, "practice", format!("{name}: practice session {cnt} ({}{tail}", rank_name(r)));
    }
    (ops, events)
}

// ---------------------------------------------------------------- CODE FACTS + the Records guard

/// The CODE FACTS lines: every sheet skill with its rank, practice progress, and what is being learned.
pub fn facts_lines(root: &Path, turn: Option<i64>) -> Vec<String> {
    let hero = hero_id(root);
    let rows = ledger_text(&read(root, ledger_file()));
    let turn = turn.unwrap_or_else(|| rows.iter().map(|r| r.last_turn).max().unwrap_or(0).max(0));
    let recent = ci("recent_turns");
    let mr = max_rank();
    let (mut out, mut seen): (Vec<String>, Vec<String>) = (vec![], vec![]);
    if crate::core::store::is_file(&root.join("CHARACTER.md")) {
        let sh = charsheet::parse(root);
        for sk in &sh.skills {
            let sid = sid_of(&sk.name);
            let mut line = format!("{}: {} ({}/{mr})", sk.name, rank_name(sk.rating), sk.rating);
            if let Some(r) = rows.iter().find(|r| r.actor == hero && same(&r.skill, &sid)) {
                seen.push(r.skill.clone());
                line += &format!(", practised {} sessions / {}", r.sessions, hm(r.minutes));
                if sk.rating < mr {
                    line += &format!("; {} at {}", rank_name(sk.rating + 1), thr(sk.rating + 1));
                }
                if turn - r.last_turn < recent {
                    line += &format!("; last T{:04}", r.last_turn);
                }
            }
            out.push(line);
        }
    }
    for r in rows.iter().filter(|r| r.actor == hero && !seen.contains(&r.skill)) {
        out.push(format!("{}: learning, {} of {} sessions to {}", r.name, r.sessions, thr(1), rank_name(1)));
    }
    for r in rows.iter().filter(|r| r.actor != hero && turn - r.last_turn < recent) {
        out.push(format!("{} practises {}: {}, {} sessions", r.actor, r.name, rank_name(sessions_rank(r.sessions)), r.sessions));
    }
    if out.is_empty() {
        return out;
    }
    let mut v = vec!["Skills (code-kept: the hero HAS every skill listed; never call one unregistered, never lower a rank):".to_string()];
    v.extend(out.into_iter().map(|x| format!("- {x}")));
    v
}

/// clock::register(practice::fact): facts_lines as the clock's CODE FACTS provider ('- ' lines, "" = none).
pub fn fact(root: &Path) -> String {
    let l = facts_lines(root, None);
    if l.is_empty() {
        return String::new();
    }
    std::iter::once(format!("- {}", l[0])).chain(l[1..].iter().map(|x| format!("  {x}"))).collect::<Vec<_>>().join("\n")
}

fn skill_map(text: &str) -> Vec<(String, i64)> {
    let lines: Vec<&str> = text.split('\n').collect();
    let mut out: Vec<(String, i64)> = Vec::new();
    for t in tables(text) {
        let Some(si) = t.col("skill") else { continue };
        if !after3(&t.section).starts_with("skills") {
            continue;
        }
        let ri = t.col("rating");
        for &i in &t.rows {
            let c = cells(lines[i]);
            if si < c.len() && !c[si].is_empty() {
                let sid = sid_of(&c[si]);
                let r = ri.and_then(|j| c.get(j)).map_or(0, |x| int(x));
                match out.iter_mut().find(|(k, _)| *k == sid) {
                    Some(e) => e.1 = e.1.max(r),
                    None => out.push((sid, r)),
                }
            }
        }
    }
    out
}

/// AI change requests Records must refuse: any edit of the practice ledger, and any CHARACTER.md edit that would
/// remove or lower a practised skill -> [(request json, why)] (Records' rejected format). Twin: python practice.guard.
pub fn guard(changes: &[J], root: &Path) -> Vec<(String, String)> {
    let hero = hero_id(root);
    let lf = ledger_file();
    let practised: Vec<String> = ledger_text(&read(root, lf)).into_iter().filter(|r| r.actor == hero && r.sessions > 0).map(|r| r.skill).collect();
    let text = read(root, "CHARACTER.md");
    let prot: Vec<(String, i64)> = skill_map(&text).into_iter().filter(|(sid, r)| *r > 0 && practised.iter().any(|p| same(sid, p))).collect();
    let gs = |c: &J, k: &str| c.get(k).filter(|v| v.truthy()).map(py_str).unwrap_or_default();
    let mut out = Vec::new();
    for c in changes {
        if !matches!(c, J::Obj(_)) {
            continue;
        }
        let f = gs(c, "file").replace('\\', "/");
        let f = f.trim().trim_start_matches('/');
        let key = py_dumps(c);
        if f.to_lowercase() == lf.to_lowercase() {
            out.push((key, format!("{lf} is the app's practice ledger (code keeps it)")));
            continue;
        }
        if f != "CHARACTER.md" || prot.is_empty() {
            continue;
        }
        let after = match gs(c, "op").as_str() {
            "field" => patch_row(&text, gs(c, "key").trim(), &records::clean(&c.get("value").map(py_str).unwrap_or_default())),
            "section" => replace_section(&text, gs(c, "heading").trim(), &c.get("text").map(py_str).unwrap_or_default()),
            "append" => format!("{text}\n{}", c.get("text").map(py_str).unwrap_or_default()),
            "row" => {
                let field = |k: &str, f: &str| -> Option<String> {
                    match c.get(k)? {
                        J::Obj(o) => o.iter().rev().find(|(x, _)| x.to_lowercase() == f).map(|(_, v)| py_str(v)),
                        _ => None,
                    }
                };
                let rating = field("values", "rating");
                let name = field("values", "skill").filter(|x| !x.is_empty()).or_else(|| field("match", "skill")).unwrap_or_default();
                let sid = if name.is_empty() { String::new() } else { sid_of(&name) };
                if let Some((_, pr)) = prot.iter().find(|(p, _)| !sid.is_empty() && same(p, &sid)) {
                    if let Some(rv) = rating {
                        if int(&rv) < *pr {
                            out.push((key, format!("{name} is a practised skill at {}: the AI cannot lower it", rank_name(*pr))));
                        }
                    }
                }
                continue;
            }
            _ => continue,
        };
        let now = skill_map(&after);
        let mut lost: Vec<String> = prot.iter()
            .filter(|(p, r)| now.iter().filter(|(s, _)| same(s, p)).map(|(_, x)| *x).max().unwrap_or(-1) < *r)
            .map(|(p, _)| p.clone()).collect();
        lost.sort();
        if !lost.is_empty() {
            out.push((key, format!("would remove or lower practised skill(s): {}", lost.join(", "))));
        }
    }
    out
}

// ---------------------------------------------------------------- tests (the shared vectors)

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    const V: &str = include_str!("../../../python/rpgtui/data/practice_vectors.json");

    fn entries(v: &Value) -> Vec<Entry> {
        v.as_array().unwrap().iter().map(|e| Entry {
            actor: vs(&e["actor"]), skill: vs(&e["skill"]), minutes: e["minutes"].as_i64().unwrap_or(0), kind: vs(&e["kind"]),
        }).collect()
    }

    #[test]
    fn practice_dp_floor() {
        let j = |v: Value| J::from(&v);
        assert_eq!(dp_after(&[j(json!({"op": "stat", "key": "dp", "delta": -3})), j(json!({"op": "item"}))], 5), 2);
        assert_eq!(dp_after(&[j(json!({"op": "stat", "key": "DP", "set": 1}))], 5), 1, "auto-buy sees the AI's DP spend first");
    }

    #[test]
    fn practice_vectors() {
        assert_eq!((train_dp(0, "train", None), train_dp(600, "train", None), train_dp(240, "train", None), train_dp(600, "use", None)), (1, 4, 2, 0));
        let v: Value = serde_json::from_str(V).unwrap();
        for c in v["normalize"].as_array().unwrap() {
            let known: Vec<String> = c["known"].as_array().unwrap().iter().map(vs).collect();
            let (a, b) = normalize_skill(c["name"].as_str().unwrap(), &known);
            assert_eq!(json!([a, b]), c["want"], "{c}");
        }
        for (k, case) in v["cases"].as_array().unwrap().iter().enumerate() {
            let d = std::env::temp_dir().join(format!("lbpractice-{}-{k}", std::process::id()));
            let _ = std::fs::remove_dir_all(&d);
            std::fs::create_dir_all(&d).unwrap();
            for (rel, t) in v["fixtures"][case["fixture"].as_str().unwrap()].as_object().unwrap() {
                std::fs::write(d.join(rel), t.as_str().unwrap()).unwrap();
            }
            let want = &case["want"];
            let name = case["name"].as_str().unwrap();
            if let Some(p) = case.get("plan") {
                let got = serde_json::to_value(tags_from_plan(&d, p, case["minutes"].as_i64().unwrap_or(0))).unwrap();
                assert_eq!(got, want["tags"], "{name} tags");
            }
            for (i, step) in case["steps"].as_array().into_iter().flatten().enumerate() {
                let (ops, evs) = log(&d, &entries(step));
                assert_eq!(serde_json::to_value(&evs).unwrap(), want["events"][i], "{name} events {i}");
                assert_eq!(Value::Array(ops.iter().map(J::to_value).collect()), want["ops"][i], "{name} ops {i}");
                let rep = records::apply(&d, &ops, &json!({})).unwrap();
                assert!(rep.rejected.is_empty(), "{name}: {:?}", rep.rejected);
            }
            if let Some(g) = case.get("guard") {
                let changes: Vec<J> = g.as_array().unwrap().iter().map(J::from).collect();
                let got: Vec<Value> = guard(&changes, &d).into_iter().map(|(a, b)| json!([a, b])).collect();
                assert_eq!(Value::Array(got), want["guard"], "{name} guard");
            }
            assert_eq!(json!(facts_lines(&d, None)), want["facts"], "{name} facts");
            for (f, t) in want["files"].as_object().unwrap() {
                assert_eq!(std::fs::read_to_string(d.join(f)).unwrap(), t.as_str().unwrap(), "{name} {f}");
            }
            let ranks: Vec<Value> = case["rank"].as_array().into_iter().flatten()
                .map(|r| { let (a, b) = rank_of(&d, r[0].as_str().unwrap(), r[1].as_str().unwrap()); json!([a, b]) }).collect();
            assert_eq!(Value::Array(ranks), want["rank"], "{name} rank");
            let _ = std::fs::remove_dir_all(&d);
        }
    }

    #[test]
    fn practice_store_round_trip() {
        let v: Value = serde_json::from_str(V).unwrap();
        let t = std::env::temp_dir().join(format!("lbpractice-store-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&t);
        let src = t.join("src");
        std::fs::create_dir_all(&src).unwrap();
        for (rel, x) in v["fixtures"]["basic"].as_object().unwrap() {
            std::fs::write(src.join(rel), x.as_str().unwrap()).unwrap();
        }
        let db = t.join("db");
        let save = crate::core::store::import_folder(&src, Some(&db)).unwrap();
        for _ in 0..3 {
            let (ops, _) = log(&db, &[Entry { actor: "".into(), skill: "cook".into(), minutes: 60, kind: "train".into() }]);
            records::apply(&db, &ops, &json!({})).unwrap();
        }
        let got: (String, String, String, i64, i64, i64) = save.con().query_row(
            "SELECT actor, skill, name, sessions, minutes, last_turn FROM practice", [], |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?, r.get(3)?, r.get(4)?, r.get(5)?))).unwrap();
        assert_eq!(got, ("mira".into(), "cooking".into(), "Cooking".into(), 3, 180, 3));
        crate::core::store::export(&save, Some(&t.join("out"))).unwrap();
        let b = crate::core::store::import_folder(&t.join("out"), Some(&t.join("db2"))).unwrap();
        let n: i64 = b.con().query_row("SELECT sessions FROM practice", [], |r| r.get(0)).unwrap();
        assert_eq!(n, 3);
        assert!(crate::core::store::read_to_string(&t.join("db2").join("CHARACTER.md")).unwrap().contains("Cooking | 1"));
        save.close();
        b.close();
        crate::core::store::close_under(&t);
        let _ = std::fs::remove_dir_all(&t);
    }
}
