//! The Institution writer (docs/features/skill-smith.md): an event-only one-shot like the quest giver. A trial names
//! an institution not on record -> `institution` stores a CODE TEMPLATE at once and returns it; the idle wave's writer
//! (role `institution`) invents it once (creed, examiners with distinct MBTI types, rivalry hooks) while no later turn
//! was committed. Single / CPU tier: the template stays. Truth = game.db `institution`; INSTITUTIONS.md its .md copy.
//! Twin: python rpgtui/power/institution.py.
use serde_json::{json, Value};
use std::path::Path;

pub const DOC: &str = "INSTITUTIONS.md";
const COLS: [&str; 9] = ["id", "name", "kind", "lens", "creed", "examiners", "rivals", "state", "turn"];
pub const SQL: &str = "CREATE TABLE IF NOT EXISTS institution (id TEXT PRIMARY KEY, name TEXT, kind TEXT, lens TEXT, creed TEXT, examiners TEXT, rivals TEXT, state TEXT, turn INTEGER)";

pub fn i() -> &'static Value {
    &crate::social::crew::c()["institution"]
}

fn n(k: &str) -> usize {
    i()[k].as_u64().unwrap_or(0) as usize
}

fn st(v: &Value) -> String {
    v.as_str().unwrap_or("").to_string()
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

/// python " ".join(v.split()).replace("|", "/")[:n or text_max].strip() (strings only)
fn txt(v: &Value, max: usize) -> String {
    let Some(t) = v.as_str() else { return String::new() };
    let m = if max == 0 { n("text_max") } else { max };
    t.split_whitespace().collect::<Vec<_>>().join(" ").replace('|', "/").chars().take(m).collect::<String>().trim().to_string()
}

fn types() -> Vec<(String, String)> {
    crate::social::crew::types()
}

/// The code institution (deterministic, both apps). Twin: python template.
pub fn template(name: &str, kind: &str, lens: &str) -> Value {
    let k = slug(kind);
    let roles = i()["roles"].get(k.as_str()).filter(|v| v.is_array()).unwrap_or(&i()["roles"][""]);
    let ts = types();
    let i0 = crate::ui::hud::fnv1a32(&slug(name)) as usize % ts.len();
    let short = name.rsplit(" of ").next().unwrap_or("").trim();
    let short = if short.is_empty() { name } else { short };
    let ex: Vec<Value> = roles.as_array().into_iter().flatten().take(n("examiners")).enumerate().map(|(x, r)| {
        let r = st(r);
        let (t, cue) = &ts[(i0 + 7 * x) % ts.len()];
        json!({"id": format!("npc:{}", slug(&format!("{r} {short}"))), "name": format!("{r} of {short}"), "role": r, "type": t, "voice": cue})
    }).collect();
    let kk = if k.is_empty() { "institution".to_string() } else { k };
    json!({"id": slug(name), "name": txt(&json!(name), 80), "kind": kk, "lens": txt(&json!(lens), 80),
           "creed": crate::core::pipeline::fill(&st(&i()["creed"]), &[("name", name)]), "examiners": ex,
           "rivals": [crate::core::pipeline::fill(&st(&i()["rival"]), &[("kind", &kk), ("name", name)])], "state": "template"})
}

fn rec_of(r: &rusqlite::Row) -> rusqlite::Result<Value> {
    let g = |x: usize| r.get::<_, Option<String>>(x).map(|v| v.unwrap_or_default());
    let js = |s: String| serde_json::from_str::<Value>(if s.is_empty() { "[]" } else { &s }).unwrap_or(json!([]));
    Ok(json!({"id": g(0)?, "name": g(1)?, "kind": g(2)?, "lens": g(3)?, "creed": g(4)?, "examiners": js(g(5)?),
              "rivals": js(g(6)?), "state": g(7)?, "turn": r.get::<_, Option<i64>>(8)?.unwrap_or(0)}))
}

fn query(c: &rusqlite::Connection, wher: &str, args: &[&dyn rusqlite::ToSql]) -> crate::core::store::Res<Vec<Value>> {
    let _ = c.execute_batch(SQL);
    let mut q = c.prepare(&format!("SELECT {} FROM institution {wher}", COLS.join(", "))).map_err(|e| e.to_string())?;
    let v = q.query_map(args, rec_of).and_then(|x| x.collect::<Result<Vec<_>, _>>()).map_err(|e| e.to_string());
    v
}

pub fn get(root: &Path, name: &str) -> Option<Value> {
    let sv = crate::core::store::save_of(root)?;
    sv.tx(|c| query(c, "WHERE id=?1", &[&slug(name)])).ok()?.into_iter().next()
}

pub fn all_records(root: &Path) -> Vec<Value> {
    let Some(sv) = crate::core::store::save_of(root) else { return vec![] };
    sv.tx(|c| query(c, "ORDER BY turn, id", &[])).unwrap_or_default()
}

fn store(root: &Path, rec: &Value) {
    let Some(sv) = crate::core::store::save_of(root) else { return };
    let _ = sv.tx(|c| {
        let _ = c.execute_batch(SQL);
        let vals: Vec<String> = COLS.iter().map(|k| match k { &"examiners" | &"rivals" => rec[*k].to_string(), _ => st(&rec[*k]) }).collect();
        c.execute(&format!("INSERT OR REPLACE INTO institution({}) VALUES (?1,?2,?3,?4,?5,?6,?7,?8,?9)", COLS.join(", ")),
            rusqlite::params![vals[0], vals[1], vals[2], vals[3], vals[4], vals[5], vals[6], vals[7], rec["turn"].as_i64().unwrap_or(0)])
            .map_err(|e| e.to_string())?;
        let rows: String = query(c, "ORDER BY turn, id", &[])?.iter().map(|r| {
            let ex = r["examiners"].as_array().into_iter().flatten().map(|e| format!("{} ({}, {})", st(&e["name"]), st(&e["role"]), st(&e["type"]))).collect::<Vec<_>>().join("; ");
            let rv = r["rivals"].as_array().into_iter().flatten().map(st).collect::<Vec<_>>().join("; ");
            format!("| {} |\n", [st(&r["id"]), st(&r["name"]), st(&r["kind"]), st(&r["creed"]), ex, rv].join(" | "))
        }).collect();
        let body = format!("# INSTITUTIONS\n\n| id | name | kind | creed | examiners | rivals |\n|---|---|---|---|---|---|\n{rows}");
        crate::core::store::put_on(c, DOC, body.as_bytes(), None)
    });
}

fn turn_now(root: &Path) -> i64 {
    crate::core::records::turn_no(&crate::core::validate::state_map(root)) as i64
}

/// THE call for trials: the record of `name` (stored once); not on record -> the code template, stored now.
pub fn institution(root: &Path, name: &str, kind: &str, lens: &str) -> Value {
    if let Some(r) = get(root, name) {
        return r;
    }
    let saved = crate::core::store::save_of(root).is_some();
    let mut rec = template(name, kind, lens);
    rec["turn"] = json!(if saved { turn_now(root) } else { 0 });
    if saved {
        store(root, &rec);
    }
    rec
}

/// Templates the writer may still replace: stored this turn (no later turn committed yet).
pub fn pending(root: &Path) -> Vec<Value> {
    if crate::core::store::save_of(root).is_none() { return vec![]; }
    let t = turn_now(root);
    all_records(root).into_iter().filter(|r| r["state"] == "template" && r["turn"].as_i64() == Some(t)).collect()
}

pub fn messages(rec: &Value, genre: &str, place: &str) -> Vec<Value> {
    let or = |x: &str| if x.is_empty() { "-".to_string() } else { x.to_string() };
    let genre = if genre.is_empty() { or(&st(&rec["lens"])) } else { genre.to_string() };
    let (schema, ex, rv, place) = (i()["schema"].to_string(), n("examiners").to_string(), n("rivals_max").to_string(), or(place));
    let (name, kind, creed) = (st(&rec["name"]), st(&rec["kind"]), st(&rec["creed"]));
    crate::social::crew::role_messages("institution", &[("schema", &schema), ("examiners", &ex), ("rivals", &rv), ("genre", &genre),
        ("name", &name), ("kind", &kind), ("place", &place), ("template", &creed)])
}

/// The writer's reply -> the record (state written); a turn committed since -> dropped. -> errors for the one retry.
pub fn keep(root: &Path, rec: &Value, reply: &Value) -> Vec<String> {
    if !reply.is_object() {
        return vec!["no JSON object".into()];
    }
    if Some(turn_now(root)) != rec["turn"].as_i64() || get(root, &st(&rec["name"])).map_or(true, |r| r["state"] != "template") {
        return vec![];
    }
    let creed = txt(&reply["creed"], 0);
    let ts: Vec<(String, String)> = types();
    let (mut exs, mut used): (Vec<Value>, Vec<String>) = (vec![], vec![]);
    for e in reply["examiners"].as_array().into_iter().flatten().take(n("examiners_max")) {
        let nm = if e.is_object() { txt(&e["name"], 60) } else { String::new() };
        if nm.is_empty() || exs.iter().any(|x| st(&x["name"]).to_lowercase() == nm.to_lowercase()) { continue; }
        let mut ty = match &e["type"] { Value::Null => String::new(), Value::String(s) => s.trim().to_uppercase(), v => v.to_string().trim().to_uppercase() };
        if !ts.iter().any(|(t, _)| *t == ty) || used.contains(&ty) {
            ty = ts.iter().find(|(t, _)| !used.contains(t)).map(|x| x.0.clone()).unwrap_or_default();
        }
        used.push(ty.clone());
        let cue = ts.iter().find(|(t, _)| *t == ty).map(|x| x.1.clone()).unwrap_or_default();
        let role = { let r = txt(&e["role"], 40); if r.is_empty() { "Examiner".to_string() } else { r } };
        let voice = { let v = txt(&e["voice"], 0); if v.is_empty() { cue } else { v } };
        exs.push(json!({"id": format!("npc:{}", slug(&nm)), "name": nm, "role": role, "type": ty, "voice": voice}));
    }
    if creed.is_empty() || exs.is_empty() {
        return vec!["need a creed and at least one examiner with a name".into()];
    }
    let rv: Vec<String> = reply["rivals"].as_array().into_iter().flatten().map(|x| txt(x, 0)).filter(|x| !x.is_empty()).take(n("rivals_max")).collect();
    let mut w = rec.clone();
    w["creed"] = json!(creed);
    w["examiners"] = json!(exs);
    w["rivals"] = json!(rv);
    w["state"] = json!("written");
    store(root, &w);
    vec![]
}

/// One CODE FACTS line for a trial at this institution.
pub fn facts_line(rec: &Value) -> String {
    let ex = rec["examiners"].as_array().into_iter().flatten()
        .map(|e| format!("{} ({}, {}: {})", st(&e["name"]), st(&e["role"]), st(&e["type"]), st(&e["voice"]))).collect::<Vec<_>>().join("; ");
    crate::core::pipeline::fill(&st(&i()["facts"]), &[("name", &st(&rec["name"])), ("kind", &st(&rec["kind"])), ("creed", &st(&rec["creed"])), ("examiners", &ex)])
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn institution_scenario() {
        let dir = std::env::temp_dir().join(format!("lb_inst_{}", std::process::id())).join("vale");
        let _ = std::fs::remove_dir_all(&dir);
        let save = crate::core::store::Save::open(&dir).unwrap();
        crate::core::store::write(&dir.join("STATE.md"), "| field | value |\n|---|---|\n| last_turn | T0007 |\n").unwrap();
        let r = institution(&dir, "Azure Cloud Sect", "sect", "xianxia");
        assert_eq!((r["state"].as_str(), r["turn"].as_i64()), (Some("template"), Some(7)));
        assert_eq!(pending(&dir), vec![r.clone()]);
        assert_eq!(institution(&dir, "azure cloud sect", "", ""), r, "stored once");
        let ms = messages(&r, "xianxia", "");
        assert!(ms[1]["content"].as_str().unwrap().contains("Azure Cloud Sect") && !ms[0]["content"].as_str().unwrap().contains("Azure"));
        assert!(!keep(&dir, &r, &json!({"creed": "", "examiners": []})).is_empty());
        let good = json!({"creed": "Heaven rewards the patient.", "rivals": ["the Red Lotus Hall courts its rejects"],
            "examiners": [{"name": "Elder Mo Qian", "role": "Elder", "type": "INTJ", "voice": "few words"},
                          {"name": "Shu Lan", "role": "Senior Disciple", "type": "intj", "voice": ""}]});
        assert!(keep(&dir, &r, &good).is_empty());
        let w = get(&dir, "Azure Cloud Sect").unwrap();
        assert_eq!(w["state"], "written");
        assert_eq!(w["examiners"].as_array().unwrap().iter().map(|e| st(&e["type"])).collect::<Vec<_>>(), ["INTJ", "INTP"]);
        assert!(pending(&dir).is_empty() && facts_line(&w).contains("Elder Mo Qian"));
        assert!(String::from_utf8(save.get(DOC).unwrap()).unwrap().contains("Elder Mo Qian"));
        let r2 = institution(&dir, "Iron Guild", "guild", "");
        crate::core::store::write(&dir.join("STATE.md"), "| field | value |\n|---|---|\n| last_turn | T0008 |\n").unwrap();
        assert!(keep(&dir, &r2, &good).is_empty());
        assert_eq!(get(&dir, "Iron Guild").unwrap()["state"], "template", "a later turn: the template stays");
        save.close();
        drop(save);
        crate::core::store::rm_tree(dir.parent().unwrap());
    }
}
