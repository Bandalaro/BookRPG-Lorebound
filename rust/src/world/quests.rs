//! Quests + bounty boards (docs/features/quests-bounties.md, Phase 3 wave 1). The AI invents quests as JSON; code
//! validates them, clamps the reward into a band (era day-keep x rank x settlement size x dial; the band's floor is
//! the fairness floor), keeps the quest log (state, objectives, deadlines on the code clock) and runs a rank-gated
//! bounty board per settlement. Done -> Records change ops (coins + items). Truth = the `quest` table (ensure_schema),
//! QUESTS.md its .md copy. Tuning + text: python/rpgtui/data/quests.json. Twin: python rpgtui/world/quests.py (vectors
//! data/quests_vectors.json); results python returns as dicts are JSON values here.
use rusqlite::{Connection, ToSql};
use serde_json::{json, Value};
use std::path::Path;
use std::sync::OnceLock;

fn d() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/quests.json")).expect("quests.json"))
}

pub const DOC: &str = "QUESTS.md";
const COLS: [&str; 15] = ["id", "kind", "state", "rank", "title", "giver", "place", "board", "deadline", "reward", "items",
                          "objectives", "proposed", "plot", "since"];
const SQL: &str = "CREATE TABLE IF NOT EXISTS quest (id TEXT PRIMARY KEY, ord INTEGER, kind TEXT, state TEXT, rank INTEGER, \
title TEXT, giver TEXT, place TEXT, board TEXT, deadline INTEGER, reward INTEGER, items TEXT, objectives TEXT, proposed INTEGER, \
plot TEXT, since INTEGER)";

fn n(k: &str) -> i64 { d()[k].as_i64().unwrap_or(0) }
fn s(k: &str) -> String { d()[k].as_str().unwrap_or("").to_string() }
fn strs(v: &Value) -> Vec<String> { v.as_array().into_iter().flatten().filter_map(|x| x.as_str().map(String::from)).collect() }

// ---------------------------------------------------------------- small helpers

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

fn read(root: &Path, name: &str) -> String {
    crate::core::store::read_to_string(&root.join(name)).unwrap_or_default()
}

fn state(root: &Path) -> Vec<(String, String)> {
    if crate::core::store::is_file(&root.join("STATE.md")) { crate::core::records::state_map_text(&read(root, "STATE.md")) } else { vec![] }
}

fn get_f<'a>(m: &'a [(String, String)], k: &str) -> &'a str {
    m.iter().find(|(x, _)| x == k).map(|(_, v)| v.as_str()).unwrap_or("")
}

// ---------------------------------------------------------------- the table + its .md copy

fn parse_doc(text: &str) -> Vec<Vec<String>> {
    let num = |x: &str| { let y = x.trim_start_matches('-'); !y.is_empty() && y.chars().all(|c| c.is_ascii_digit()) };
    text.split('\n')
        .map(|l| l.trim().trim_matches('|').split('|').map(|x| x.trim().to_string()).collect::<Vec<_>>())
        .filter(|c| c.len() == COLS.len() && !c[3].is_empty() && c[3].chars().all(|x| x.is_ascii_digit()) && num(&c[9]))
        .collect()
}

/// Create the quest table; a save without it (new, or just imported from .md) fills it from QUESTS.md.
pub fn ensure_schema(c: &Connection) {
    if c.query_row("SELECT 1 FROM sqlite_master WHERE type='table' AND name='quest'", [], |_| Ok(())).is_ok() {
        return;
    }
    let _ = c.execute_batch(SQL);
    let body: Option<Vec<u8>> = c.query_row("SELECT body FROM doc WHERE path=?1", [DOC], |r| r.get(0)).ok();
    let body = body.map(|b| String::from_utf8_lossy(&b).into_owned()).unwrap_or_default();
    let int = |x: &str| x.parse::<i64>().ok();
    for (i, r) in parse_doc(&body).iter().enumerate() {
        let _ = c.execute(&format!("INSERT OR REPLACE INTO quest(ord, {}) VALUES ({})", COLS.join(", "), vec!["?"; 16].join(", ")),
            rusqlite::params![i as i64, r[0], r[1], r[2], int(&r[3]), r[4], r[5], r[6], r[7], int(&r[8]), int(&r[9]), r[10], r[11],
                              int(&r[12]), r[13], int(&r[14]).unwrap_or(0)]);
    }
}

fn q_of(r: &rusqlite::Row) -> rusqlite::Result<Value> {
    let st = |i: usize| r.get::<_, Option<String>>(i).map(|x| x.unwrap_or_default());
    let it = |i: usize| r.get::<_, Option<i64>>(i);
    let js = |x: String| serde_json::from_str::<Value>(if x.is_empty() { "[]" } else { &x }).unwrap_or(json!([]));
    Ok(json!({"id": st(0)?, "kind": st(1)?, "state": st(2)?, "rank": it(3)?, "title": st(4)?, "giver": st(5)?, "place": st(6)?,
              "board": st(7)?, "deadline": it(8)?, "reward": it(9)?, "items": js(st(10)?), "objectives": js(st(11)?),
              "proposed": it(12)?, "plot": st(13)?, "since": it(14)?}))
}

fn rows(root: &Path, wh: &str, args: &[&dyn ToSql]) -> Vec<Value> {
    let Some(sv) = crate::core::store::save_of(root) else { return vec![] };
    sv.tx(|c| {
        ensure_schema(c);
        let mut st = c.prepare(&format!("SELECT {} FROM quest {wh} ORDER BY ord", COLS.join(", "))).map_err(|e| e.to_string())?;
        let v = st.query_map(args, q_of).and_then(|x| x.collect::<Result<Vec<_>, _>>()).map_err(|e| e.to_string());
        v
    }).unwrap_or_default()
}

/// Rewrite QUESTS.md from the table (inside the caller's transaction).
fn save_doc_on(c: &Connection) -> crate::core::store::Res<()> {
    let mut st = c.prepare(&format!("SELECT {} FROM quest ORDER BY ord", COLS.join(", "))).map_err(|e| e.to_string())?;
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

/// Every quest (all states), in the order they were offered.
pub fn log(root: &Path) -> Vec<Value> {
    rows(root, "", &[])
}

pub fn get(root: &Path, qid: &str) -> Option<Value> {
    rows(root, "WHERE id=?1", &[&qid]).into_iter().next()
}

// ---------------------------------------------------------------- era, place, band

pub(crate) fn tmpl(root: &Path) -> Value {
    let def = crate::world::world::text("default");
    let era = crate::core::store::save_of(root).and_then(|s| s.meta("world_era")).filter(|e| !e.is_empty()).unwrap_or_else(|| def.into());
    crate::world::world::template(&era).or_else(|| crate::world::world::template(def)).unwrap_or(Value::Null)
}

/// The era's cheapest lodging + cheapest meal: one day's keep, the reward unit.
pub fn day_keep(t: &Value) -> i64 {
    let first = |k: &str| t["services"][k]["tiers"][0][1].as_i64().unwrap_or(0);
    (first("lodging") + first("meal")).max(1)
}

/// [lo, hi] reward band in the era coin. The dial never cuts (gentle = fair); brutal pays danger money.
pub fn band(keep: i64, rank: i64, size_pct: i64, level: &str, root: Option<&Path>) -> [i64; 2] {
    let b = &d()["band"][(rank - 1) as usize];
    let lv = crate::world::difficulty::level_of(level);
    let dp = d()["dial_pct"][lv].as_i64().unwrap_or(100);
    let k = keep * size_pct * root.map_or(dp, |r| crate::power::skillfx::vali(r, &format!("quests.dial_pct.{lv}"), dp, None));
    [(b[0].as_i64().unwrap_or(0) * k / 10000).max(1), (b[1].as_i64().unwrap_or(0) * k / 10000).max(1)]
}

/// The AI's proposal into [lo, hi]; none = the middle. lo is the fairness floor.
pub fn clamp_reward(proposed: Option<i64>, lo: i64, hi: i64) -> i64 {
    proposed.map_or((lo + hi) / 2, |p| p.min(hi).max(lo))
}

fn here(root: &Path) -> String {
    crate::world::world::here(get_f(&state(root), "position"))
}

/// (place id or the text as given, settlement id, its size, its name); "" where the world tree has none.
fn settle(root: &Path, place: &str) -> (String, String, String, String) {
    let none = (place.to_string(), String::new(), String::new(), String::new());
    let Some(sv) = crate::core::store::save_of(root).filter(|_| !place.is_empty()) else { return none };
    let pid = crate::world::world::find(&sv, place);
    if pid.is_empty() {
        return none;
    }
    let (mut cur, mut seen) = (crate::world::world::place(&sv, &pid), vec![]);
    while let Some(p) = cur {
        if seen.contains(&p.id) {
            break;
        }
        if p.level == "settlement" {
            return (pid, p.id, p.size, p.name);
        }
        seen.push(p.id.clone());
        cur = if p.parent.is_empty() { None } else { crate::world::world::place(&sv, &p.parent) };
    }
    (pid, String::new(), String::new(), String::new())
}

fn board_kind(t: &Value) -> String {
    let era = t["key"].as_str().unwrap_or("").split('+').next().unwrap_or("").to_string();
    d()["era_board"][era.as_str()].as_str().unwrap_or("guild").to_string()
}

/// 1 + thresholds of rank_at reached by the count of done quests (rank_at[0] = 0: always rank 1).
pub fn hero_rank(root: &Path) -> i64 {
    let done = rows(root, "WHERE state='done'", &[]).len() as i64;
    d()["rank_at"].as_array().into_iter().flatten().filter(|t| done >= t.as_i64().unwrap_or(0)).count().max(1) as i64
}

// ---------------------------------------------------------------- the AI's proposal

/// An AI quest proposal -> {quest (or null), band, errors, notes}. Structure errors reject it; numbers are clamped
/// (reward into the band, items to the rank's count, a bounty's rank to its settlement's cap) with a note.
pub fn validate(root: &Path, p: &Value) -> Value {
    if !p.is_object() {
        return json!({"quest": null, "band": [0, 0], "errors": ["quest: needs a JSON object"], "notes": []});
    }
    let (mut errs, mut notes): (Vec<String>, Vec<String>) = (vec![], vec![]);
    let kind = if falsy(&p["kind"]) { "quest".to_string() } else { text_of(&p["kind"]) };
    let kinds = strs(&d()["kinds"]);
    if !kinds.contains(&kind) {
        errs.push(format!("kind: '{kind}' is not one of {}", kinds.join(", ")));
    }
    let title = txt(&p["title"]);
    if title.is_empty() {
        errs.push("title: required".into());
    }
    let objs: Option<Vec<String>> = p["objectives"].as_array().map(|a| a.iter().map(txt).collect());
    let maxo = n("max_objectives") as usize;
    if objs.as_ref().map_or(true, |o| o.is_empty() || o.iter().any(String::is_empty) || o.len() > maxo) {
        errs.push(format!("objectives: 1-{maxo} non-empty texts"));
    }
    let mut rank = match p["rank"].as_i64() {
        Some(r) if (1..=n("ranks")).contains(&r) => r,
        _ => {
            errs.push(format!("rank: a whole number 1-{}", n("ranks")));
            1
        }
    };
    let (cal, now) = (crate::core::clock::calendar(root), crate::core::clock::now(root));
    let mut deadline: Option<i64> = None;
    let dl = &p["deadline"];
    if !(dl.is_null() || dl.as_str() == Some("")) {
        let m = match dl.as_i64() { Some(x) => Some(x.max(0)), None => crate::core::clock::parse_duration(&text_of(dl), &cal) };
        match m {
            Some(m) if m > 0 => deadline = Some(now + m),
            _ => errs.push(format!("deadline: can't read '{}' (try: 3 days, a week)", text_of(dl))),
        }
    }
    let mut items: Vec<String> = match &p["items"] {
        x if falsy(x) => vec![],
        Value::Array(a) if a.iter().all(|x| !txt(x).is_empty()) => a.iter().map(txt).collect(),
        _ => {
            errs.push("items: a list of item names".into());
            vec![]
        }
    };
    let proposed = match &p["reward"] {
        Value::Null => None,
        x => match x.as_i64().filter(|v| *v >= 0) {
            Some(v) => Some(v),
            None => {
                errs.push("reward: a whole number of coins (or leave it out)".into());
                None
            }
        },
    };
    let pl = txt(&p["place"]);
    let (pid, sid, size, _name) = settle(root, &if pl.is_empty() { here(root) } else { pl });
    if kind == "bounty" && sid.is_empty() {
        errs.push(format!("place: a bounty is posted on a settlement's board; '{pid}' is in none"));
    }
    let t = tmpl(root);
    if kind == "bounty" && !sid.is_empty() {
        let cap = d()["size_cap"][size.as_str()].as_i64().unwrap_or(n("size_cap_default"));
        if rank > cap {
            notes.push(format!("rank {rank} -> {cap}: the highest posting this settlement's board takes"));
            rank = cap;
        }
    }
    let imax = d()["items_max"][(rank - 1) as usize].as_i64().unwrap_or(0) as usize;
    if items.len() > imax {
        notes.push(format!("items cut to {imax} for rank {rank}"));
        items.truncate(imax);
    }
    let size_pct = t["sizes"].as_array().into_iter().flatten().find(|x| x[0].as_str() == Some(size.as_str()))
        .and_then(|x| x[1].as_i64()).unwrap_or(100);
    let b = band(day_keep(&t), rank, size_pct, crate::world::difficulty::read(root), Some(root));
    let reward = clamp_reward(proposed, b[0], b[1]);
    let coin = t["coin"].as_str().unwrap_or("");
    match proposed {
        None => notes.push(format!("reward set to {reward} {coin} (band {}-{})", b[0], b[1])),
        Some(pr) if pr != reward => notes.push(format!("reward {pr} -> {reward} {coin} (band {}-{})", b[0], b[1])),
        _ => {}
    }
    if !errs.is_empty() {
        return json!({"quest": null, "band": b, "errors": errs, "notes": notes});
    }
    let raw = txt(&p["id"]);
    let raw = raw.rsplit(':').next().unwrap_or("");
    let id = [slug(raw), slug(&title)].into_iter().find(|x| !x.is_empty()).unwrap_or_else(|| "q".into());
    let objs: Vec<Value> = objs.unwrap_or_default().into_iter().map(|o| json!([o, false])).collect();
    let q = json!({"id": format!("quest:{id}"), "kind": kind, "state": "offered", "rank": rank, "title": title,
                   "giver": txt(&p["giver"]), "place": pid, "board": if kind == "bounty" { sid } else { String::new() },
                   "deadline": deadline, "reward": reward, "items": items, "objectives": objs, "proposed": proposed,
                   "plot": txt(&p["plot"]), "since": now});
    json!({"quest": q, "band": b, "errors": [], "notes": notes})
}

/// Validate + store a proposal as an offered quest (a bounty = a posting on its settlement's board). -> the validate
/// value (quest id made unique); with errors nothing is stored.
pub fn offer(root: &Path, p: &Value) -> Value {
    let mut v = validate(root, p);
    if v["errors"].as_array().map_or(false, |e| !e.is_empty()) {
        return v;
    }
    let Some(sv) = crate::core::store::save_of(root) else {
        v["quest"] = Value::Null;
        v["errors"] = json!(["quests need the app's game.db"]);
        return v;
    };
    let q = &mut v["quest"];
    let base = q["id"].as_str().unwrap_or("").to_string();
    let _ = sv.tx(|c| {
        ensure_schema(c);
        let mut k = 2;
        while c.query_row("SELECT 1 FROM quest WHERE id=?1", [q["id"].as_str().unwrap_or("")], |_| Ok(())).is_ok() {
            q["id"] = json!(format!("{base}-{k}"));
            k += 1;
        }
        let o: i64 = c.query_row("SELECT COALESCE(MAX(ord), -1) + 1 FROM quest", [], |r| r.get(0)).map_err(|e| e.to_string())?;
        let sq = |k: &str| q[k].as_str().unwrap_or("").to_string();
        c.execute(&format!("INSERT INTO quest(ord, {}) VALUES ({})", COLS.join(", "), vec!["?"; 16].join(", ")),
            rusqlite::params![o, sq("id"), sq("kind"), sq("state"), q["rank"].as_i64(), sq("title"), sq("giver"), sq("place"),
                              sq("board"), q["deadline"].as_i64(), q["reward"].as_i64(), q["items"].to_string(),
                              q["objectives"].to_string(), q["proposed"].as_i64(), sq("plot"), q["since"].as_i64()])
            .map_err(|e| e.to_string())?;
        save_doc_on(c)
    });
    v
}

// ---------------------------------------------------------------- state

fn set(root: &Path, qid: &str, col: &str, val: &dyn ToSql) {
    if let Some(sv) = crate::core::store::save_of(root) {
        let _ = sv.tx(|c| {
            c.execute(&format!("UPDATE quest SET {col}=?1 WHERE id=?2"), rusqlite::params![val, qid]).map_err(|e| e.to_string())?;
            save_doc_on(c)
        });
    }
}

/// Open quests whose deadline has come (deadline <= now) -> expired. Call after the turn's clock advance.
/// -> {ids, note}.
pub fn expire(root: &Path, now: Option<i64>) -> Value {
    let now = now.unwrap_or_else(|| crate::core::clock::now(root));
    let gone = rows(root, "WHERE state IN ('offered', 'accepted') AND deadline IS NOT NULL AND deadline <= ?1", &[&now]);
    for q in &gone {
        set(root, q["id"].as_str().unwrap_or(""), "state", &"expired");
    }
    let note: Vec<String> = gone.iter().map(|q| fill(&s("fact_expired"), &[("id", text_of(&q["id"])), ("title", text_of(&q["title"]))])).collect();
    json!({"ids": gone.iter().map(|q| q["id"].clone()).collect::<Vec<_>>(), "note": note.join("\n")})
}

/// offered -> accepted / failed / expired; accepted -> done / failed / expired (quests.json moves). Accepting is
/// rank-gated (hero rank + reach). Done -> Records ops paying the stored reward. -> {id, from, to, ops} or {error}.
pub fn r#move(root: &Path, qid: &str, to: &str) -> Value {
    expire(root, None);
    let Some(q) = get(root, qid) else { return json!({"error": format!("{qid}: no such quest")}) };
    let from = text_of(&q["state"]);
    if !strs(&d()["moves"][from.as_str()]).iter().any(|x| x == to) {
        return json!({"error": format!("{qid}: can't go {from} -> {to}")});
    }
    if to == "accepted" {
        let r = hero_rank(root);
        let qr = q["rank"].as_i64().unwrap_or(0);
        if qr > r + n("reach") {
            return json!({"error": format!("{qid}: rank {qr} is beyond the hero's reach (rank {r})")});
        }
    }
    let ops = if to == "done" { reward_ops(root, &q) } else { vec![] };
    set(root, qid, "state", &to);
    json!({"id": qid, "from": from, "to": to, "ops": ops})
}

/// Mark objective n (1-based) of an accepted quest done. -> {id, objectives, all_done} or {error}.
pub fn progress(root: &Path, qid: &str, n: i64) -> Value {
    let Some(mut q) = get(root, qid).filter(|q| q["state"] == "accepted") else {
        return json!({"error": format!("{qid}: no accepted quest by that id")});
    };
    let len = q["objectives"].as_array().map_or(0, |a| a.len()) as i64;
    if !(1..=len).contains(&n) {
        return json!({"error": format!("{qid}: objective {n} out of 1-{len}")});
    }
    q["objectives"][(n - 1) as usize][1] = json!(true);
    set(root, qid, "objectives", &q["objectives"].to_string());
    let all = q["objectives"].as_array().into_iter().flatten().all(|o| o[1] == true);
    json!({"id": qid, "objectives": q["objectives"], "all_done": all})
}

/// The hero's money resource key (needs.json money_words; first match in STATE resources), "" when none.
fn coin_key(root: &Path) -> String {
    static W: OnceLock<Vec<String>> = OnceLock::new();
    let words = W.get_or_init(|| {
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/needs.json")).unwrap_or(Value::Null);
        strs(&v["money_words"])
    });
    let m = state(root);
    let res = get_f(&m, "resources");
    let head = res.split(';').next().unwrap_or("");
    head.split(',').map(|p| p.split('=').next().unwrap_or("").trim().to_lowercase())
        .find(|k| !k.is_empty() && words.contains(k)).unwrap_or_default()
}

/// Records change requests paying a quest: coins into the hero's money resource (the era coin, added, when the sheet
/// has none) + each reward item.
pub fn reward_ops(root: &Path, q: &Value) -> Vec<Value> {
    let key = coin_key(root);
    let why = format!("quest reward: {} (quests, code)", text_of(&q["title"]));
    let mut first = json!({"op": "stat", "key": if key.is_empty() { text_of(&tmpl(root)["coin"]) } else { key.clone() },
                           "delta": q["reward"], "why": why});
    if key.is_empty() {
        first["new"] = json!(true);
    }
    let mut ops = vec![first];
    ops.extend(strs(&q["items"]).into_iter().map(|n| json!({"op": "item", "name": n, "qty": 1, "new": true, "kind": "loot", "why": why})));
    ops
}

// ---------------------------------------------------------------- the board + CODE FACTS

/// The bounty board of the place's settlement (default: where the hero is): {settlement, name, kind, label, rank,
/// rank_name, postings [quest + open (the hero may take it)]}.
pub fn board(root: &Path, place: Option<&str>) -> Value {
    expire(root, None);
    let pl = place.filter(|x| !x.is_empty()).map(String::from).unwrap_or_else(|| here(root));
    let (_pid, sid, _size, name) = settle(root, &pl);
    let t = tmpl(root);
    let (kind, r) = (board_kind(&t), hero_rank(root));
    let mut posts = if sid.is_empty() { vec![] } else { rows(root, "WHERE kind='bounty' AND state='offered' AND board=?1", &[&sid]) };
    posts.sort_by_key(|q| q["rank"].as_i64().unwrap_or(0));
    for q in posts.iter_mut() {
        q["open"] = json!(q["rank"].as_i64().unwrap_or(0) <= r + n("reach"));
    }
    let b = &d()["boards"][kind.as_str()];
    json!({"settlement": sid, "name": name, "kind": kind, "label": b["label"], "rank": r,
           "rank_name": b["ranks"][(r - 1) as usize], "postings": posts})
}

/// CODE FACTS provider (integration: `clock::register(quests::facts_lines)`): open quests with deadlines on the code
/// clock + the board here.
pub fn facts_lines(root: &Path) -> String {
    if crate::core::store::save_of(root).is_none() {
        return String::new();
    }
    expire(root, None);
    let (cal, now) = (crate::core::clock::calendar(root), crate::core::clock::now(root));
    let coin = text_of(&tmpl(root)["coin"]);
    let mut lines = vec![];
    for q in rows(root, "WHERE state='accepted' OR (state='offered' AND kind='quest')", &[]).iter().take(n("max_facts") as usize) {
        let objs = q["objectives"].as_array().cloned().unwrap_or_default();
        let nxt = objs.iter().find(|o| o[1] != true).map(|o| text_of(&o[0])).unwrap_or_else(|| s("fact_all_done"));
        let due = q["deadline"].as_i64().map_or(String::new(), |dl| fill(&s("fact_due"),
            &[("date", crate::core::clock::render(dl, &cal)), ("span", crate::core::clock::span_text(dl - now, &cal))]));
        let items = strs(&q["items"]);
        let or_dash = |k: &str| { let x = text_of(&q[k]); if x.is_empty() { "-".to_string() } else { x } };
        lines.push(fill(&s("fact_quest"), &[
            ("id", text_of(&q["id"])), ("title", text_of(&q["title"])), ("kind", text_of(&q["kind"])), ("rank", q["rank"].to_string()),
            ("state", text_of(&q["state"])), ("due", due), ("reward", q["reward"].to_string()), ("coin", coin.clone()),
            ("items", if items.is_empty() { String::new() } else { format!("; items: {}", items.join(", ")) }),
            ("giver", or_dash("giver")), ("place", or_dash("place")),
            ("done", objs.iter().filter(|o| o[1] == true).count().to_string()), ("total", objs.len().to_string()), ("next", nxt)]));
    }
    let b = board(root, None);
    let posts = b["postings"].as_array().cloned().unwrap_or_default();
    if !posts.is_empty() {
        lines.push(fill(&s("fact_board"), &[
            ("label", text_of(&b["label"])), ("where", text_of(&b["name"])), ("n", posts.len().to_string()),
            ("open", posts.iter().filter(|p| p["open"] == true).count().to_string()), ("rank", b["rank"].to_string()),
            ("rank_name", text_of(&b["rank_name"]))]));
    }
    if lines.is_empty() { s("fact_none") } else { lines.join("\n") }
}

/// The quest giver's instructions (prompts/quests/propose.md) with this world's era, coin, board and bands. Panics
/// until make_promptpack.py has sealed the prompt (integration).
pub fn propose_prompt(root: &Path) -> String {
    let t = tmpl(root);
    let kind = board_kind(&t);
    let lv = crate::world::difficulty::read(root);
    let bands: Vec<String> = (1..=n("ranks")).map(|i| { let b = band(day_keep(&t), i, 100, lv, None); format!("rank {i}: {}-{}", b[0], b[1]) }).collect();
    let h = here(root);
    fill(crate::ai::prompts::get("quests/propose"), &[
        ("era", text_of(&t["key"])), ("coin", text_of(&t["coin"])), ("board", text_of(&d()["boards"][kind.as_str()]["label"])),
        ("ranks", strs(&d()["boards"][kind.as_str()]["ranks"]).join(", ")), ("bands", bands.join("; ")),
        ("max_objectives", n("max_objectives").to_string()), ("here", if h.is_empty() { "-".into() } else { h }),
        ("hero_rank", hero_rank(root).to_string())])
}

// ---------------------------------------------------------------- tests (parity with quests.py)

#[cfg(test)]
mod tests {
    use super::*;
    const V: &str = include_str!("../../../python/rpgtui/data/quests_vectors.json");

    #[test]
    fn quests_vectors() {
        let v: Value = serde_json::from_str(V).unwrap();
        for c in v["band"].as_array().unwrap() {
            let got = band(c[0].as_i64().unwrap(), c[1].as_i64().unwrap(), c[2].as_i64().unwrap(), c[3].as_str().unwrap(), None);
            assert_eq!(json!(got), c[4], "{c}");
        }
        for c in v["clamp"].as_array().unwrap() {
            assert_eq!(clamp_reward(c[0].as_i64(), c[1].as_i64().unwrap(), c[2].as_i64().unwrap()), c[3].as_i64().unwrap(), "{c}");
        }
        for (era, want) in v["day_keep"].as_object().unwrap() {
            assert_eq!(day_keep(&crate::world::world::template(era).unwrap()), want.as_i64().unwrap(), "{era}");
        }
    }

    #[test]
    fn quests_scenario() {
        let v: Value = serde_json::from_str(V).unwrap();
        let (sc, w) = (&v["scenario"], &v["want"]);
        let dir = std::env::temp_dir().join(format!("lb_quests_{}", std::process::id())).join("vale");
        let _ = std::fs::remove_dir_all(&dir);
        let save = crate::core::store::Save::open(&dir).unwrap();
        assert!(crate::world::world::store_world(&save, &v["world"], None).unwrap().is_empty());
        for (name, text) in sc["files"].as_object().unwrap() {
            crate::core::store::write(&dir.join(name), text.as_str().unwrap()).unwrap();
        }
        let chk = |k: &str, got: Value| assert_eq!(got, w[k], "{k}");
        chk("offers", json!(sc["proposals"].as_array().unwrap().iter().map(|p| offer(&dir, p)).collect::<Vec<_>>()));
        chk("rank0", json!(hero_rank(&dir)));
        chk("board", board(&dir, None));
        chk("facts", json!(facts_lines(&dir)));
        let moves: Vec<Value> = sc["moves"].as_array().unwrap().iter().map(|m| {
            let id = m[0].as_str().unwrap();
            match m[2].as_i64() { Some(k) => progress(&dir, id, k), None => r#move(&dir, id, m[1].as_str().unwrap()) }
        }).collect();
        chk("moves", json!(moves));
        crate::core::clock::set_now(&dir, crate::core::clock::now(&dir) + sc["skip"].as_i64().unwrap());
        chk("expire", expire(&dir, None));
        chk("facts2", json!(facts_lines(&dir)));
        let lg = log(&dir);
        chk("log", json!(lg));
        chk("doc", json!(String::from_utf8(save.get(DOC).unwrap()).unwrap()));
        save.con().execute_batch("DROP TABLE quest").unwrap();
        chk("reimport", json!(log(&dir) == lg));
        save.close();
        drop(save);
        crate::core::store::rm_tree(dir.parent().unwrap());
    }
}
