//! Codex: bestiary + lore (docs/features/calendar-codex.md, Phase 3 wave 2). The AI writes entries as sections with
//! key phrases; code unlocks a section ONLY when a hero-visible KNOWLEDGE.md row contains one of its keys (whole words),
//! so the codex never shows what the hero does not know; suspect rows unlock it as a rumour; the same id again grows the
//! entry. Truth = the `codex` table (ensure_schema), CODEX.md its .md copy (locked sections = gm-secret). Tuning + text:
//! python/rpgtui/data/codex.json (+ knows.json status words). Twin: python rpgtui/world/codex.py (vectors
//! data/codex_vectors.json); results python returns as dicts are JSON values here.
#![allow(dead_code)] // integration wires the callers (engine / crew / main)
use crate::memory::knows::{toks, turn_no};
use crate::memory::ftsindex;
use rusqlite::Connection;
use serde_json::{json, Value};
use std::collections::HashSet;
use std::path::Path;
use std::sync::OnceLock;

fn d() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/codex.json")).expect("codex.json"))
}

/// knows.json raw (only the status word lists are read).
fn k() -> &'static Value {
    static K: OnceLock<Value> = OnceLock::new();
    K.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/knows.json")).expect("knows.json"))
}

pub const DOC: &str = "CODEX.md";
const COLS: [&str; 5] = ["id", "kind", "title", "sections", "since"];
const SQL: &str = "CREATE TABLE IF NOT EXISTS codex (id TEXT PRIMARY KEY, ord INTEGER, kind TEXT, title TEXT, sections TEXT, since INTEGER)";

fn n(key: &str) -> i64 { d()[key].as_i64().unwrap_or(0) }
fn s(key: &str) -> String { d()[key].as_str().unwrap_or("").to_string() }
fn strs(v: &Value) -> Vec<String> { v.as_array().into_iter().flatten().filter_map(|x| x.as_str().map(String::from)).collect() }
fn in_k(list: &str, w: &str) -> bool { k()[list].as_array().map_or(false, |a| a.iter().any(|x| x.as_str() == Some(w))) }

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

/// The key's tokens appear as a contiguous run in words.
pub fn has_phrase(words: &[String], key: &[String]) -> bool {
    !key.is_empty() && words.windows(key.len()).any(|w| w == key)
}

// ---------------------------------------------------------------- what the hero knows (KNOWLEDGE.md)

fn is_sep(x: &str) -> bool {
    let x = x.trim();
    x.starts_with('|') && x.contains('-') && x.chars().all(|c| "|-: ".contains(c))
}

/// A hero-visible KNOWLEDGE row.
#[derive(Clone, Debug)]
pub struct Row {
    pub status: &'static str, // "known" | "rumour"
    pub content: String,
    pub words: Vec<String>,
    pub turn: i64,
}

/// Hero-visible KNOWLEDGE rows (class player-visible, or owner @protagonist + character-known; dropped / false rows
/// never count; suspect statuses = rumour).
pub fn hero_rows(text: &str) -> Vec<Row> {
    let Some(head) = crate::core::records::tables(text).into_iter().map(|t| t.head)
        .find(|h| h.iter().any(|x| x == "owner") && h.iter().any(|x| x == "content")) else { return vec![] };
    let mut out = vec![];
    for ln in text.split('\n') {
        if !ln.trim().starts_with('|') || is_sep(ln) {
            continue;
        }
        let cs = crate::core::records::cells(ln);
        if cs.len() != head.len() || cs.iter().map(|c| c.to_lowercase()).collect::<Vec<_>>() == head {
            continue;
        }
        let g = |c: &str| head.iter().position(|h| h == c).map(|i| cs[i].clone()).unwrap_or_default();
        let (owner, cls) = (g("owner").trim().to_lowercase(), g("class").trim().to_lowercase());
        let st = g("status").trim().to_lowercase();
        let st = if st.is_empty() { "known".to_string() } else { st };
        let content = g("content");
        if content.is_empty() || in_k("drop", &st) || in_k("belief_only", &st) {
            continue;
        }
        if cls != "player-visible" && !(owner == s("hero") && cls == "character-known") {
            continue;
        }
        out.push(Row { status: if in_k("suspect", &st) { "rumour" } else { "known" }, words: toks(&content), content,
                       turn: turn_no(&g("turn")) });
    }
    out
}

// ---------------------------------------------------------------- era + secrets (what a section may say)

/// Long words (4+ letters), as python codex._big.
fn big(text: &str) -> HashSet<String> {
    toks(text).into_iter().filter(|t| t.len() >= 4).collect()
}

/// 60% or more of the fact's long words are in b (python codex._covers).
fn covers(b: &HashSet<String>, fact: &str) -> bool {
    let s = big(fact);
    !s.is_empty() && 5 * s.iter().filter(|t| b.contains(*t)).count() >= 3 * s.len()
}

fn era_of(root: &Path) -> String {
    match crate::core::store::save_of(root) {
        Some(sv) => crate::world::world::world_era(&sv),
        None => crate::world::world::default_era().into(),
    }
}

fn world_md(root: &Path) -> String {
    let p = root.join("WORLD.md");
    if crate::core::store::is_file(&p) { crate::core::store::read_to_string(&p).unwrap_or_default() } else { String::new() }
}

/// The era check (python codex.era_ok): no era-wrong word for a pre-industrial world, and no number that contradicts
/// a WORLD.md fact (records::world_conflict_text).
fn era_ok(text: &str, era: &str, world_md: &str) -> bool {
    let a = &d()["anachronisms"];
    let pre = era.split('+').next().unwrap_or("");
    let tw = toks(text);
    if strs(&a["eras"]).iter().any(|e| e == pre) && strs(&a["words"]).iter().any(|k| has_phrase(&tw, &toks(k))) {
        return false;
    }
    crate::core::records::world_conflict_text(world_md, text).is_empty()
}

/// Hidden facts (gm-secret, actor-known, unclassed: the memory index, plus GM_SECRET.md rows) that the hero does not
/// also know (python codex._hidden).
fn hidden_facts(root: &Path, rows: &[Row]) -> Vec<String> {
    if crate::core::store::save_of(root).is_none() {
        return vec![];
    }
    let _ = ftsindex::ensure_index(root);
    let mut facts = ftsindex::denied_facts(root).unwrap_or_default();
    let gm = root.join("GM_SECRET.md");
    if crate::core::store::is_file(&gm) {
        let text = crate::core::store::read_to_string(&gm).unwrap_or_default();
        facts.extend(text.split('\n').filter(|ln| ln.trim().starts_with('|') && !is_sep(ln))
            .map(|ln| ln.trim().trim_matches('|').split('|').map(str::trim).collect::<Vec<_>>().join(" ")));
    }
    let known: Vec<HashSet<String>> = rows.iter().map(|r| big(&r.content)).collect();
    facts.into_iter().filter(|f| !known.iter().any(|b| covers(b, f))).collect()
}

/// The section text carries a hidden fact (python codex.leaks).
fn leaks(text: &str, hidden: &[String]) -> bool {
    let b = big(text);
    hidden.iter().any(|f| covers(&b, f))
}

fn known(root: &Path) -> Vec<Row> {
    let p = root.join("KNOWLEDGE.md");
    if !crate::core::store::is_file(&p) {
        return vec![];
    }
    hero_rows(&crate::core::store::read_to_string(&p).unwrap_or_default().replace("\r\n", "\n"))
}

/// (status, turn learned) of a section from the hero rows matching any key; known beats rumour; earliest turn.
pub fn unlock(keys: &[String], rows: &[Row]) -> Option<(&'static str, i64)> {
    let kt: Vec<Vec<String>> = keys.iter().map(|x| x.split_whitespace().map(String::from).collect()).collect();
    let hits: Vec<&Row> = rows.iter().filter(|r| kt.iter().any(|x| has_phrase(&r.words, x))).collect();
    let kn: Vec<&Row> = hits.iter().copied().filter(|r| r.status == "known").collect();
    let best = if kn.is_empty() { hits } else { kn };
    Some((best.first()?.status, best.iter().map(|r| r.turn).min()?))
}

// ---------------------------------------------------------------- the table + its .md copy

fn parse_doc(text: &str) -> Vec<Vec<String>> {
    text.split('\n')
        .map(|l| l.trim().trim_matches('|').split('|').map(|x| x.trim().to_string()).collect::<Vec<_>>())
        .filter(|c| c.len() == COLS.len() && c[3].starts_with('[') && !c[4].is_empty() && c[4].chars().all(|x| x.is_ascii_digit()))
        .collect()
}

/// Create the codex table; a save without it (new, or just imported from .md) fills it from CODEX.md.
pub fn ensure_schema(c: &Connection) {
    if c.query_row("SELECT 1 FROM sqlite_master WHERE type='table' AND name='codex'", [], |_| Ok(())).is_ok() {
        return;
    }
    let _ = c.execute_batch(SQL);
    let body: Option<Vec<u8>> = c.query_row("SELECT body FROM doc WHERE path=?1", [DOC], |r| r.get(0)).ok();
    let body = body.map(|b| String::from_utf8_lossy(&b).into_owned()).unwrap_or_default();
    for (i, r) in parse_doc(&body).iter().enumerate() {
        let _ = c.execute(&format!("INSERT OR REPLACE INTO codex(ord, {}) VALUES (?,?,?,?,?,?)", COLS.join(", ")),
            rusqlite::params![i as i64, r[0], r[1], r[2], r[3], r[4].parse::<i64>().ok()]);
    }
}

/// Every stored entry WITH its locked sections (gm-secret: for code and the codex writer only, never the player).
pub fn all_entries(root: &Path) -> Vec<Value> {
    let Some(sv) = crate::core::store::save_of(root) else { return vec![] };
    sv.tx(|c| {
        ensure_schema(c);
        let mut st = c.prepare(&format!("SELECT {} FROM codex ORDER BY ord", COLS.join(", "))).map_err(|e| e.to_string())?;
        let v = st.query_map([], |r| {
            let g = |i: usize| r.get::<_, Option<String>>(i).map(|x| x.unwrap_or_default());
            let sec = g(3)?;
            Ok(json!({"id": g(0)?, "kind": g(1)?, "title": g(2)?,
                      "sections": serde_json::from_str::<Value>(if sec.is_empty() { "[]" } else { &sec }).unwrap_or(json!([])),
                      "since": r.get::<_, Option<i64>>(4)?}))
        }).and_then(|x| x.collect::<Result<Vec<_>, _>>()).map_err(|e| e.to_string());
        v
    }).unwrap_or_default()
}

fn save_doc_on(c: &Connection) -> crate::core::store::Res<()> {
    let mut st = c.prepare(&format!("SELECT {} FROM codex ORDER BY ord", COLS.join(", "))).map_err(|e| e.to_string())?;
    let lines: Vec<String> = st.query_map([], |r| {
        (0..COLS.len()).map(|i| Ok(match r.get_ref(i)? {
            rusqlite::types::ValueRef::Null => "None".to_string(), // python str(None); never stored
            rusqlite::types::ValueRef::Integer(x) => x.to_string(),
            rusqlite::types::ValueRef::Real(x) => x.to_string(),
            rusqlite::types::ValueRef::Text(t) | rusqlite::types::ValueRef::Blob(t) => String::from_utf8_lossy(t).into_owned(),
        })).collect::<rusqlite::Result<Vec<String>>>().map(|cs| format!("| {} |\n", cs.join(" | ")))
    }).and_then(|x| x.collect()).map_err(|e| e.to_string())?;
    crate::core::store::put_on(c, DOC, format!("{}{}", s("doc_head"), lines.concat()).as_bytes(), None)
}

// ---------------------------------------------------------------- the AI's entries

/// An AI codex entry -> {entry (or null), errors, notes}. Entry: {id?, kind beast|lore, title, sections:
/// [{text, keys}]}. Too many sections / keys are cut with a note; anything else wrong rejects it.
pub fn validate(p: &Value) -> Value {
    if !p.is_object() {
        return json!({"entry": null, "errors": ["entry: needs a JSON object"], "notes": []});
    }
    let (mut errs, mut notes): (Vec<String>, Vec<String>) = (vec![], vec![]);
    let kind = if falsy(&p["kind"]) { "lore".to_string() } else { text_of(&p["kind"]) };
    let kinds = strs(&d()["kinds"]);
    if !kinds.contains(&kind) {
        errs.push(format!("kind: '{kind}' is not one of {}", kinds.join(", ")));
    }
    let title = txt(&p["title"]);
    if title.is_empty() {
        errs.push("title: required".into());
    }
    let mut secs: Vec<Value> = match p["sections"].as_array() {
        Some(a) if !a.is_empty() => a.clone(),
        _ => {
            errs.push("sections: a list of {text, keys}".into());
            vec![]
        }
    };
    let (maxs, maxk) = (n("max_sections") as usize, n("max_keys") as usize);
    if secs.len() > maxs {
        notes.push(format!("sections cut to {maxs}"));
        secs.truncate(maxs);
    }
    let mut out = vec![];
    for (i, sec) in secs.iter().enumerate() {
        let i = i + 1;
        let text = txt(&sec["text"]);
        let mut keys: Vec<String> = vec![];
        for x in sec["keys"].as_array().into_iter().flatten().filter_map(|x| x.as_str()) {
            let k = toks(x).join(" ");
            if k.len() >= 3 && !keys.contains(&k) { // "a" would match everything
                keys.push(k);
            }
        }
        if text.is_empty() || keys.is_empty() {
            errs.push(format!("sections[{i}]: needs text and at least one key phrase (words the hero would learn)"));
            continue;
        }
        if keys.len() > maxk {
            notes.push(format!("sections[{i}]: keys cut to {maxk}"));
            keys.truncate(maxk);
        }
        out.push(json!([text, keys]));
    }
    if !errs.is_empty() {
        return json!({"entry": null, "errors": errs, "notes": notes});
    }
    let raw = txt(&p["id"]);
    let raw = raw.rsplit(':').next().unwrap_or("");
    let id = [slug(raw), slug(&title)].into_iter().find(|x| !x.is_empty()).unwrap_or_else(|| "entry".into());
    json!({"entry": {"id": format!("codex:{id}"), "kind": kind, "title": title, "sections": out}, "errors": [], "notes": notes})
}

/// Validate + store. A known id GROWS: its kind / title stay, new sections are appended (a section with the same text
/// gets the new keys merged), up to max_sections. -> the validate value (+ notes); errors = nothing stored.
pub fn add(root: &Path, p: &Value) -> Value {
    let mut v = validate(p);
    if v["errors"].as_array().map_or(false, |e| !e.is_empty()) {
        return v;
    }
    let Some(sv) = crate::core::store::save_of(root) else {
        v["entry"] = Value::Null;
        v["errors"] = json!(["the codex needs the app's game.db"]);
        return v;
    };
    let now = crate::core::clock::now(root);
    let (maxs, maxk) = (n("max_sections") as usize, n("max_keys") as usize);
    let mut e = v["entry"].clone();
    let mut notes: Vec<String> = vec![];
    let (era, wm) = (era_of(root), world_md(root));
    let all = e["sections"].as_array().cloned().unwrap_or_default();
    let kept: Vec<Value> = all.iter().filter(|s| era_ok(&text_of(&s[0]), &era, &wm)).cloned().collect();
    if kept.len() < all.len() {
        notes.push(format!("{} section(s) cut: not this world's era", all.len() - kept.len()));
    }
    if kept.is_empty() {
        v["entry"] = Value::Null;
        v["errors"] = json!(["sections: none fits this world's era"]);
        return v;
    }
    e["sections"] = json!(kept);
    let _ = sv.tx(|c| {
        ensure_schema(c);
        let id = e["id"].as_str().unwrap_or("").to_string();
        let old: Option<(i64, String, String, String)> = c.query_row("SELECT ord, kind, title, sections FROM codex WHERE id=?1", [id.as_str()],
            |r| Ok((r.get(0)?, r.get::<_, Option<String>>(1)?.unwrap_or_default(), r.get::<_, Option<String>>(2)?.unwrap_or_default(),
                    r.get::<_, Option<String>>(3)?.unwrap_or_default()))).ok();
        let o = match old {
            Some((o, kind, title, sec)) => {
                let mut secs: Vec<Value> = serde_json::from_str(if sec.is_empty() { "[]" } else { &sec }).unwrap_or_default();
                let mut grew = 0;
                for new in e["sections"].as_array().cloned().unwrap_or_default() {
                    let (text, keys) = (text_of(&new[0]), strs(&new[1]));
                    if let Some(i) = secs.iter().position(|x| x[0] == text.as_str()) {
                        let hit = &mut secs[i];
                        let have = strs(&hit[1]);
                        let add: Vec<String> = keys.into_iter().filter(|x| !have.contains(x)).take(maxk.saturating_sub(have.len())).collect();
                        if let Some(a) = hit[1].as_array_mut() {
                            a.extend(add.into_iter().map(Value::from));
                        }
                    } else if secs.len() < maxs {
                        secs.push(new);
                        grew += 1;
                    } else {
                        notes.push(format!("{id} is full ({maxs} sections): '{}' dropped", text.chars().take(40).collect::<String>()));
                    }
                }
                notes.push(format!("{id} grew by {grew} section(s)"));
                e["kind"] = json!(kind);
                e["title"] = json!(title);
                e["sections"] = json!(secs);
                o
            }
            None => c.query_row("SELECT COALESCE(MAX(ord), -1) + 1 FROM codex", [], |r| r.get(0)).map_err(|e| e.to_string())?,
        };
        c.execute(&format!("INSERT OR REPLACE INTO codex(ord, {}) VALUES (?,?,?,?,?,?)", COLS.join(", ")),
            rusqlite::params![o, id, text_of(&e["kind"]), text_of(&e["title"]), e["sections"].to_string(), now])
            .map_err(|e| e.to_string())?;
        save_doc_on(c)
    });
    v["entry"] = e;
    if let Some(a) = v["notes"].as_array_mut() {
        a.extend(notes.into_iter().map(Value::from));
    }
    v
}

// ---------------------------------------------------------------- what the hero may see

/// The hero's codex: only entries with at least one unlocked section, only those sections:
/// {id, kind, title, sections [{text, status known|rumour, turn}], locked (how many sections are still hidden)}.
pub fn entries(root: &Path) -> Vec<Value> {
    let rows = known(root);
    let (era, wm, hidden) = (era_of(root), world_md(root), hidden_facts(root, &rows));
    let mut out = vec![];
    for e in all_entries(root) {
        let all = e["sections"].as_array().cloned().unwrap_or_default();
        let secs: Vec<Value> = all.iter().filter_map(|x| unlock(&strs(&x[1]), &rows)
            .filter(|_| { let t = text_of(&x[0]); era_ok(&t, &era, &wm) && !leaks(&t, &hidden) })
            .map(|(st, t)| json!({"text": x[0], "status": st, "turn": t}))).collect();
        if !secs.is_empty() {
            out.push(json!({"id": e["id"], "kind": e["kind"], "title": e["title"], "locked": all.len() - secs.len(), "sections": secs}));
        }
    }
    out
}

/// One entry as the hero knows it; None when it is unknown or fully locked (the hero never learned it).
pub fn entry(root: &Path, eid: &str) -> Option<Value> {
    entries(root).into_iter().find(|e| e["id"] == eid)
}

/// Hero knowledge (turn > since_turn) that no codex section key covers yet, newest first. -> [{turn, status, content}].
pub fn unmatched(root: &Path, since_turn: i64) -> Vec<Value> {
    let keys: Vec<Vec<String>> = all_entries(root).iter()
        .flat_map(|e| e["sections"].as_array().cloned().unwrap_or_default())
        .flat_map(|x| strs(&x[1])).map(|x| x.split_whitespace().map(String::from).collect()).collect();
    let mut rows = known(root);
    rows.sort_by_key(|r| -r.turn);
    let (mut seen, mut out): (Vec<String>, Vec<Value>) = (vec![], vec![]);
    for r in rows {
        let key = r.words.join(" ");
        if r.turn <= since_turn || seen.contains(&key) || keys.iter().any(|x| has_phrase(&r.words, x)) {
            continue;
        }
        seen.push(key);
        out.push(json!({"turn": r.turn, "status": r.status, "content": r.content}));
    }
    out.truncate(n("max_unmatched") as usize);
    out
}

/// CODE FACTS provider (integration: `clock::register(codex::facts_lines)`): the titles the hero knows, one line.
pub fn facts_lines(root: &Path) -> String {
    let es: Vec<Value> = entries(root).into_iter().take(n("max_facts") as usize).collect();
    if es.is_empty() {
        return String::new();
    }
    let parts: Vec<String> = es.iter().map(|e| {
        let secs = e["sections"].as_array().cloned().unwrap_or_default();
        let cnt = |st: &str| secs.iter().filter(|x| x["status"] == st).count();
        let r = cnt("rumour");
        fill(&s("fact_entry"), &[("title", text_of(&e["title"])), ("kind", text_of(&e["kind"])), ("known", cnt("known").to_string()),
                                 ("rumours", if r > 0 { fill(&s("fact_rumours"), &[("n", r.to_string())]) } else { String::new() })])
    }).collect();
    format!("{}{}", s("fact_head"), parts.join("; "))
}

/// The codex writer's instructions (prompts/codex/write.md) with the era, the hero knowledge no entry covers yet and
/// the existing entries (ids + keys, to grow them). Panics until make_promptpack.py has sealed it (integration).
pub fn write_prompt(root: &Path, since_turn: i64) -> String {
    let def = crate::world::world::text("default");
    let era = crate::core::store::save_of(root).and_then(|x| x.meta("world_era")).filter(|e| !e.is_empty()).unwrap_or_else(|| def.into());
    let facts: Vec<String> = unmatched(root, since_turn).iter()
        .map(|r| format!("- T{:04} ({}): {}", r["turn"].as_i64().unwrap_or(0), text_of(&r["status"]), text_of(&r["content"]))).collect();
    let have: Vec<String> = all_entries(root).iter().map(|e| {
        let ks: Vec<String> = e["sections"].as_array().into_iter().flatten().map(|x| strs(&x[1]).join(", ")).collect();
        format!("- {} ({}) {}: keys {}", text_of(&e["id"]), text_of(&e["kind"]), text_of(&e["title"]), ks.join("; "))
    }).collect();
    let or_none = |v: Vec<String>| if v.is_empty() { "(none)".to_string() } else { v.join("\n") };
    fill(crate::ai::prompts::get("codex/write"), &[("era", era), ("facts", or_none(facts)), ("entries", or_none(have)),
         ("max_sections", n("max_sections").to_string()), ("max_keys", n("max_keys").to_string())])
}

// ---------------------------------------------------------------- tests (parity with codex.py)

#[cfg(test)]
mod tests {
    use super::*;
    const V: &str = include_str!("../../../python/rpgtui/data/codex_vectors.json");

    #[test]
    fn codex_phrases() {
        let v: Value = serde_json::from_str(V).unwrap();
        for c in v["phrase"].as_array().unwrap() {
            assert_eq!(has_phrase(&toks(c[0].as_str().unwrap()), &toks(c[1].as_str().unwrap())), c[2].as_bool().unwrap(), "{c}");
        }
    }

    #[test]
    fn codex_scenario() {
        let v: Value = serde_json::from_str(V).unwrap();
        let (sc, w) = (&v["scenario"], &v["want"]);
        let dir = std::env::temp_dir().join(format!("lb_codex_{}", std::process::id())).join("vale");
        let _ = std::fs::remove_dir_all(&dir);
        let save = crate::core::store::Save::open(&dir).unwrap();
        for (name, text) in sc["files"].as_object().unwrap() {
            crate::core::store::write(&dir.join(name), text.as_str().unwrap()).unwrap();
        }
        let chk = |k: &str, got: Value| assert_eq!(got, w[k], "{k}");
        chk("adds", json!(sc["proposals"].as_array().unwrap().iter().map(|p| add(&dir, p)).collect::<Vec<_>>()));
        let mut steps = vec![];
        for know in sc["knowledge"].as_array().unwrap() {
            crate::core::store::write(&dir.join("KNOWLEDGE.md"), know.as_str().unwrap()).unwrap();
            steps.push(json!({"entries": entries(&dir), "unmatched": unmatched(&dir, 0), "facts": facts_lines(&dir),
                              "locked_beast": entry(&dir, "codex:ash-wolf")}));
        }
        chk("steps", json!(steps));
        chk("grow", json!(sc["grow"].as_array().unwrap().iter().map(|p| add(&dir, p)).collect::<Vec<_>>()));
        chk("after", json!(entries(&dir)));
        chk("since", json!(unmatched(&dir, sc["since_turn"].as_i64().unwrap())));
        chk("doc", json!(String::from_utf8(save.get(DOC).unwrap()).unwrap()));
        let lg = all_entries(&dir);
        save.con().execute_batch("DROP TABLE codex").unwrap();
        chk("reimport", json!(all_entries(&dir) == lg));
        save.close();
        drop(save);
        crate::core::store::rm_tree(dir.parent().unwrap());
    }
}
