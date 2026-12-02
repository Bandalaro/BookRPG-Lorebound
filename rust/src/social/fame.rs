//! Regional fame + infamy (docs/features/reputation-fame.md): REP-04 grown into a map. Faction standing (trade.rs)
//! stays what a FACTION thinks; this is who has HEARD of the hero, place by place. REWARDS.md deeds are fame, failed
//! trials (TRIALS.md) infamy, the AI's renown op a public story deed code can't see. Each deed is stamped with the
//! hero's place + the clock when code first sees it, spreads down the place tree at ripple's news speed (keep% per
//! step, wider with a title) and fades slowly (never below its tier's floor). Recognition (seeded per NPC) -> a hint,
//! a bounded presence shift for situation, a price hint; a rival notice at high fame. Notice, never a wall.
//! Truth = fame_deed / fame_rival in game.db; FAME.md their .md copy (+ a regions snapshot). Tuning + text:
//! python/rpgtui/data/fame.json. Twin: python rpgtui/social/fame.py (vectors data/fame_vectors.json).
#![allow(dead_code)] // integration wires situation_mod / view_lines (situation.rs, whyview.rs are owned elsewhere)
use rusqlite::types::{Value as S, ValueRef};
use rusqlite::Connection;
use serde_json::{json, Value};
use std::path::Path;
use std::sync::OnceLock;

fn d() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/fame.json")).expect("fame.json"))
}
fn s(k: &str) -> String { d()[k].as_str().unwrap_or("").to_string() }
fn n(k: &str) -> i64 { d()[k].as_i64().unwrap_or(0) }
fn tx(k: &str) -> String { d()["text"][k].as_str().unwrap_or("").to_string() }
fn strs(v: &Value) -> Vec<String> { v.as_array().into_iter().flatten().filter_map(|x| x.as_str().map(String::from)).collect() }
fn fill(t: &str, v: &[(&str, String)]) -> String {
    v.iter().fold(t.to_string(), |acc, (k, x)| acc.replace(&format!("{{{k}}}"), x))
}
fn tiers() -> Vec<(i64, String)> {
    d()["tiers"].as_array().unwrap().iter().map(|x| (x[0].as_i64().unwrap_or(0), x[1].as_str().unwrap_or("").to_string())).collect()
}
fn ti(t: &str) -> usize { tiers().iter().position(|(_, x)| x == t).unwrap_or(0) }
fn slug(x: &str) -> String {
    let mut out = String::new();
    for c in x.to_lowercase().chars() {
        if c.is_ascii_lowercase() || c.is_ascii_digit() { out.push(c) } else if !out.ends_with('-') { out.push('-') }
    }
    let t: String = out.trim_matches('-').chars().take(40).collect();
    if t.is_empty() { "deed".into() } else { t }
}
fn cut(x: &str, k: i64) -> String { crate::core::records::clean(x).chars().take(k as usize).collect() }

const DCOLS: [&str; 7] = ["deed", "what", "tier", "sign", "place", "at", "src"];
const RCOLS: [&str; 4] = ["period", "place", "at", "kind"];
const SQL: [&str; 2] = [
    "CREATE TABLE IF NOT EXISTS fame_deed (deed TEXT PRIMARY KEY, what TEXT, tier TEXT, sign INTEGER, place TEXT, at INTEGER, src TEXT)",
    "CREATE TABLE IF NOT EXISTS fame_rival (period INTEGER PRIMARY KEY, place TEXT, at INTEGER, kind TEXT)",
];
const MIRROR: [(&str, &str, &[&str], &[usize], &str); 2] =
    [("fame_deed", "doc_deeds", &DCOLS, &[3, 5], "at, deed"), ("fame_rival", "doc_rivals", &RCOLS, &[0, 2], "period")];

// ---------------------------------------------------------------- pure (the parity vectors)

/// FNV-1a 32 over the UTF-8 bytes: the per-NPC / per-period seed.
pub fn fnv(x: &str) -> u32 {
    x.bytes().fold(0x811C_9DC5u32, |h, b| (h ^ b as u32).wrapping_mul(0x0100_0193))
}

pub fn tier_of(v: i64) -> String {
    tiers().into_iter().filter(|(at, _)| v >= *at).last().map(|x| x.1).unwrap_or_default()
}

/// One deed's weight at a place `steps` away, `age` minutes after it (python fame.weight).
pub fn weight(tier: &str, steps: i64, age: i64, travel: i64, day: i64, keep: i64) -> i64 {
    let Some(mut v) = d()["pts"][tier].as_i64() else { return 0 };
    if age < 0 || age < steps * travel {
        return 0;
    }
    for _ in 0..steps {
        v = v * keep / 100;
    }
    let months = age / (n("month_days") * day.max(1));
    v * (d()["floor_pct"][tier].as_i64().unwrap_or(0)).max(100 - n("decay_pct") * months) / 100
}

pub fn recognises(npc: &str, place: &str, tier: &str) -> bool {
    ((fnv(&format!("{}|{place}", npc.to_lowercase())) % 100) as i64) < d()["chance"][tier].as_i64().unwrap_or(0)
}

/// A check term -> the presence shift (+ = harder). Social: fame -1 / infamy +1; intimidation: infamy -1.
pub fn shift_for(kind: &str, tier: &str, recognised: bool, term: &str) -> i64 {
    if !recognised || ti(tier) < ti(&s("presence_min")) {
        return 0;
    }
    let low = term.to_lowercase();
    let words: Vec<&str> = low.split(|c: char| !c.is_ascii_lowercase()).filter(|w| !w.is_empty()).collect();
    let any = |k: &str| strs(&d()[k]).iter().any(|w| words.contains(&w.as_str()));
    let c = n("presence_cap");
    if any("fear_words") {
        return if kind == "infamy" { -c } else { 0 };
    }
    if any("presence_words") {
        return if kind == "fame" { -c } else { c };
    }
    0
}

// ---------------------------------------------------------------- the tables + FAME.md

fn doc_text(c: &Connection, rel: &str) -> String {
    let b: Option<Vec<u8>> = c.query_row("SELECT body FROM doc WHERE path=?1", [rel], |r| r.get(0)).ok();
    b.map(|b| String::from_utf8_lossy(&b).replace("\r\n", "\n")).unwrap_or_default()
}

/// The fame tables; from FAME.md when imported, else (an old save) existing deeds are baselined at sign 0.
pub fn ensure_schema(c: &Connection) {
    if c.query_row("SELECT 1 FROM sqlite_master WHERE type='table' AND name='fame_deed'", [], |_| Ok(())).is_ok() {
        return;
    }
    for q in SQL {
        let _ = c.execute_batch(q);
    }
    let body: Option<Vec<u8>> = c.query_row("SELECT body FROM doc WHERE path=?1", [s("doc")], |r| r.get(0)).ok();
    if let Some(body) = body {
        let mut table: Option<&(&str, &str, &[&str], &[usize], &str)> = None;
        for line in String::from_utf8_lossy(&body).split('\n') {
            if line.starts_with("## ") {
                table = MIRROR.iter().find(|m| line.trim() == s(m.1).trim().split('\n').next().unwrap_or(""));
            }
            let cs: Vec<String> = line.trim().trim_matches('|').split('|').map(|x| x.trim().to_string()).collect();
            let Some(t) = table else { continue };
            if !(line.starts_with('|') && cs.len() == t.2.len()) || cs[0] == t.2[0] || cs.concat().chars().all(|ch| "-: ".contains(ch)) {
                continue;
            }
            let dig = |x: &str| { let y = x.trim_start_matches('-'); !y.is_empty() && y.chars().all(|c| c.is_ascii_digit()) };
            if t.3.iter().all(|&i| dig(&cs[i])) {
                let row: Vec<S> = cs.iter().enumerate()
                    .map(|(i, x)| if t.3.contains(&i) { S::Integer(x.parse().unwrap_or(0)) } else { S::Text(x.clone()) }).collect();
                let _ = c.execute(&format!("INSERT OR REPLACE INTO {}({}) VALUES ({})", t.0, t.2.join(", "), vec!["?"; cs.len()].join(", ")),
                                  rusqlite::params_from_iter(row));
            }
        }
        return;
    }
    for (rel, key) in [(s("rewards_file"), "deed"), (s("trials_file"), "trial")] {
        for row in crate::power::ascend::table_rows(&doc_text(c, &rel), &[key, "state"]) {
            let k = format!("{}{}", row[key].as_str().unwrap_or(""), if key == "trial" { ":failed" } else { "" });
            let _ = c.execute("INSERT OR IGNORE INTO fame_deed VALUES (?1,?2,'',0,'',0,'old')",
                              rusqlite::params![k, row["what"].as_str().unwrap_or("")]);
        }
    }
}

fn jv(r: ValueRef) -> Value {
    match r {
        ValueRef::Null => Value::Null,
        ValueRef::Integer(x) => json!(x),
        ValueRef::Real(x) => json!(x),
        ValueRef::Text(t) | ValueRef::Blob(t) => json!(String::from_utf8_lossy(t)),
    }
}

fn q(root: &Path, sql: &str, args: Vec<S>) -> Vec<Vec<Value>> {
    let Some(sv) = crate::core::store::save_of(root) else { return vec![] };
    sv.tx(|c| {
        ensure_schema(c);
        let mut st = c.prepare(sql).map_err(|e| e.to_string())?;
        let k = st.column_count();
        let v = st.query_map(rusqlite::params_from_iter(args), |r| (0..k).map(|i| Ok(jv(r.get_ref(i)?))).collect::<rusqlite::Result<Vec<Value>>>())
            .and_then(|x| x.collect::<Result<Vec<_>, _>>()).map_err(|e| e.to_string());
        v
    }).unwrap_or_default()
}

fn cell(x: &str) -> String { x.split_whitespace().collect::<Vec<_>>().join(" ").replace('|', "/") }

/// Run [(sql, args)] in one transaction, then rewrite FAME.md (the tables + the regions snapshot, read between).
fn x(root: &Path, stmts: Vec<(String, Vec<S>)>) {
    let Some(sv) = crate::core::store::save_of(root) else { return };
    let _ = sv.tx(|c| {
        ensure_schema(c);
        for (sql, a) in stmts {
            c.execute(&sql, rusqlite::params_from_iter(a)).map_err(|e| e.to_string())?;
        }
        Ok(())
    });
    let snap = regions(root);
    let date = crate::core::clock::render(crate::core::clock::now(root), &crate::core::clock::calendar(root));
    let mut out = s("doc_head");
    for (t, head, cols, _, order) in MIRROR {
        out += &s(head);
        for r in q(root, &format!("SELECT {} FROM {t} ORDER BY {order}", cols.join(", ")), vec![]) {
            let cs: Vec<String> = r.iter().map(|v| match v {
                Value::Null => String::new(),
                Value::String(x) => cell(x),
                o => o.to_string(),
            }).collect();
            out += &format!("| {} |\n", cs.join(" | "));
        }
    }
    out += &fill(&s("doc_regions"), &[("date", date)]);
    for r in &snap {
        out += &format!("| {} | {} | {} | {} | {} |\n", cell(r["name"].as_str().unwrap_or("")), r["fame"], r["fame_tier"].as_str().unwrap_or(""),
                        r["infamy"], r["infamy_tier"].as_str().unwrap_or(""));
    }
    let _ = sv.put(&s("doc"), out.as_bytes(), None);
}

// ---------------------------------------------------------------- scores

/// The hero's settlement (or the nearest known place).
fn here(root: &Path) -> String { crate::social::ghost::here_chain(root).pop().unwrap_or_default() }

struct Ctx { now: i64, day: i64, travel: i64, keep: i64 }

fn ctx(root: &Path) -> Ctx {
    let sv = crate::core::store::save_of(root);
    let era = sv.as_ref().and_then(|x| x.meta("world_era")).unwrap_or_default();
    let rd = crate::world::ripple::d();
    let travel = rd["news_speed"][era.as_str()].as_i64().unwrap_or(rd["news_default"].as_i64().unwrap_or(1440));
    Ctx { now: crate::core::clock::now(root), day: crate::core::clock::day_minutes(&crate::core::clock::calendar(root)), travel,
          keep: if crate::items::loot::titles_of(root, None).is_empty() { n("step_keep") } else { n("title_keep") } }
}

type Deed = (String, String, String, i64, String, i64, String);

fn deeds(root: &Path) -> Vec<Deed> {
    let st = |v: &Value| v.as_str().unwrap_or("").to_string();
    q(root, "SELECT deed, what, tier, sign, place, at, src FROM fame_deed WHERE sign != 0 ORDER BY at, deed", vec![])
        .into_iter().map(|r| (st(&r[0]), st(&r[1]), st(&r[2]), r[3].as_i64().unwrap_or(0), st(&r[4]), r[5].as_i64().unwrap_or(0), st(&r[6])))
        .collect()
}

fn scores_with(root: &Path, place: &str, c: &Ctx, ds: &[Deed]) -> (i64, i64) {
    let Some(sv) = crate::core::store::save_of(root) else { return (0, 0) };
    let (mut f, mut i) = (0, 0);
    for (_, _, tier, sign, src, at, _) in ds {
        let steps = crate::world::ripple::distance(&sv, src, place);
        if *sign < 0 {
            i += weight(tier, steps, c.now - at, c.travel, c.day, n("step_keep"));
        } else {
            f += weight(tier, steps, c.now - at, c.travel, c.day, c.keep);
        }
    }
    (f.min(n("cap")), i.min(n("cap")))
}

/// (fame, infamy) at a place now, each capped.
pub fn scores(root: &Path, place: &str) -> (i64, i64) {
    if crate::core::store::save_of(root).is_none() {
        return (0, 0);
    }
    scores_with(root, place, &ctx(root), &deeds(root))
}

/// Settlements / domains / realms where the hero is heard of, loudest first (view_max).
pub fn regions(root: &Path) -> Vec<Value> {
    let ds = deeds(root);
    if ds.is_empty() {
        return vec![];
    }
    let c = ctx(root);
    let mut out: Vec<Value> = vec![];
    for r in q(root, "SELECT id, name FROM place WHERE level IN ('settlement', 'domain', 'realm') ORDER BY id", vec![]) {
        let pid = r[0].as_str().unwrap_or("").to_string();
        let (f, i) = scores_with(root, &pid, &c, &ds);
        if f != 0 || i != 0 {
            let name = r[1].as_str().filter(|x| !x.is_empty()).unwrap_or(&pid).to_string();
            out.push(json!({"id": pid, "name": name, "fame": f, "infamy": i, "fame_tier": tier_of(f), "infamy_tier": tier_of(i)}));
        }
    }
    out.sort_by(|a, b| {
        let m = |v: &Value| v["fame"].as_i64().unwrap_or(0).max(v["infamy"].as_i64().unwrap_or(0));
        m(b).cmp(&m(a)).then_with(|| a["id"].as_str().cmp(&b["id"].as_str()))
    });
    out.truncate(n("view_max") as usize);
    out
}

// ---------------------------------------------------------------- sync + rival hook

/// New REWARDS.md deeds (fame) + failed trials (infamy) -> fame_deed rows stamped here + now; then the rival roll.
pub fn sync(root: &Path) -> usize {
    if crate::core::store::save_of(root).is_none() {
        return 0;
    }
    let mut seen: Vec<String> = q(root, "SELECT deed FROM fame_deed", vec![]).into_iter()
        .map(|r| r[0].as_str().unwrap_or("").to_string()).collect();
    let (hp, now) = (here(root), crate::core::clock::now(root));
    let mut adds: Vec<(String, String, String, i64, &str)> = vec![];
    for r in crate::power::ascend::table_rows(&crate::power::ascend::read(root, &s("rewards_file")), &["deed", "tier", "state"]) {
        let (k, t) = (r["deed"].as_str().unwrap_or("").to_string(), r["tier"].as_str().unwrap_or("").to_string());
        if !seen.contains(&k) && d()["pts"].get(&t).is_some() {
            seen.push(k.clone());
            adds.push((k, r["what"].as_str().unwrap_or("").to_string(), t, 1, "deed"));
        }
    }
    for r in crate::power::ascend::table_rows(&crate::power::ascend::read(root, &s("trials_file")), &["trial", "state"]) {
        let k = format!("{}:failed", r["trial"].as_str().unwrap_or(""));
        if r["state"].as_str() == Some("failed") && !seen.contains(&k) {
            seen.push(k.clone());
            adds.push((k, fill(&tx("failed_trial"), &[("institution", r["institution"].as_str().unwrap_or("").to_string())]), "minor".into(), -1, "trial"));
        }
    }
    let k = adds.len();
    let ins = "INSERT OR IGNORE INTO fame_deed(deed, what, tier, sign, place, at, src) VALUES (?,?,?,?,?,?,?)".to_string();
    let mut todo: Vec<(String, Vec<S>)> = adds.into_iter().map(|(id, w, t, sg, src)| (ins.clone(), vec![
        S::Text(id), S::Text(cut(&w, n("what_max"))), S::Text(t), S::Integer(sg), S::Text(hp.clone()), S::Integer(now), S::Text(src.into())])).collect();
    if let Some((period, place, at, kind)) = rival_row(root, &hp, now) {
        todo.push(("INSERT OR IGNORE INTO fame_rival(period, place, at, kind) VALUES (?,?,?,?)".into(),
                   vec![S::Integer(period), S::Text(place), S::Integer(at), S::Text(kind)]));
    }
    if !todo.is_empty() {
        x(root, todo);
    }
    k
}

fn rival_row(root: &Path, hp: &str, now: i64) -> Option<(i64, String, i64, String)> {
    if hp.is_empty() {
        return None;
    }
    let day = crate::core::clock::day_minutes(&crate::core::clock::calendar(root));
    let period = now.div_euclid(n("rival_days") * day);
    if !q(root, "SELECT 1 FROM fame_rival WHERE period=?", vec![S::Integer(period)]).is_empty() {
        return None;
    }
    let (f, i) = scores(root, hp);
    let (kind, v) = if f >= i { ("fame", f) } else { ("infamy", i) };
    let t = tier_of(v);
    let chance = d()["rival_chance"][t.as_str()].as_i64().unwrap_or(0);
    if ti(&t) < ti(&s("rival_min")) || (fnv(&format!("{}|{period}", crate::games::diceledger::seed_of(root))) % 100) as i64 >= chance {
        return None;
    }
    Some((period, hp.to_string(), now, kind.to_string()))
}

/// The rival notice still showing (rival_show_days after it was drawn), else None.
pub fn rival(root: &Path) -> Option<Value> {
    crate::core::store::save_of(root)?;
    let day = crate::core::clock::day_minutes(&crate::core::clock::calendar(root));
    let r = q(root, "SELECT place, at, kind FROM fame_rival WHERE at > ? ORDER BY period DESC LIMIT 1",
              vec![S::Integer(crate::core::clock::now(root) - n("rival_show_days") * day)]);
    r.first().map(|r| json!({"place": r[0], "at": r[1], "kind": r[2]}))
}

// ---------------------------------------------------------------- recognition + presence

fn name(root: &Path, pid: &str) -> String {
    let p = crate::core::store::save_of(root).filter(|_| !pid.is_empty()).and_then(|sv| crate::world::world::place(&sv, pid));
    p.map(|p| p.name).filter(|x| !x.is_empty()).unwrap_or_else(|| if pid.is_empty() { "-".into() } else { pid.into() })
}

/// At `place` (default the hero's settlement): which score dominates, its tier, whether `npc` recognises the hero
/// (no npc = the crowd: chance >= 50), the hint, the presence / fear shift and the price hint (percent).
pub fn recognition(root: &Path, place: &str, npc: &str) -> Value {
    let place = match crate::core::store::save_of(root) {
        Some(sv) if !place.is_empty() => { let f = crate::world::world::find(&sv, place); if f.is_empty() { place.to_string() } else { f } }
        _ => here(root),
    };
    let (f, i) = scores(root, &place);
    let (kind, v) = if f >= i { ("fame", f) } else { ("infamy", i) };
    let t = tier_of(v);
    let ch = d()["chance"][t.as_str()].as_i64().unwrap_or(0);
    let rec = if npc.is_empty() { ch >= 50 } else { recognises(npc, &place, &t) };
    let pm = ti(&t) >= ti(&s("price_min")) && rec;
    let pp = if !pm { 0 } else if kind == "fame" { -n("price_pct") } else { n("price_pct") };
    json!({"place": place, "fame": f, "infamy": i, "kind": kind, "tier": t, "score": v, "recognised": rec,
           "hint": d()["text"]["hint"][kind][t.as_str()], "presence": shift_for(kind, &t, rec, "persuade"),
           "fear": shift_for(kind, &t, rec, "intimidate"), "price_pct": pp})
}

pub fn presence(root: &Path, place: &str, npc: &str, term: &str) -> i64 {
    let r = recognition(root, place, npc);
    shift_for(r["kind"].as_str().unwrap_or(""), r["tier"].as_str().unwrap_or(""), r["recognised"].as_bool().unwrap_or(false), term)
}

/// situation.rs key(): an id or a name -> npc:slug.
fn npc_key(npc: &str) -> String {
    let x = npc.trim().to_lowercase();
    if x.contains(':') || x.starts_with('@') { x } else { format!("npc:{}", crate::items::charsheet::slug(&x)) }
}

/// INTEGRATION HOOK for situation::assess (not wired here): {key: fame, shift, why, play} or None.
pub fn situation_mod(root: &Path, check: &Value) -> Option<Value> {
    let pick = |k: &str| check[k].as_str().map(str::trim).unwrap_or("").to_string();
    let npc = if pick("opposed_by").is_empty() { pick("npc") } else { pick("opposed_by") };
    if crate::core::store::save_of(root).is_none() || npc.is_empty() {
        return None;
    }
    let key = npc_key(&npc);
    let r = recognition(root, "", &key);
    let terms = crate::social::situation::skill_terms(check["capability_from"].as_str().unwrap_or("")).join(" ");
    let (kind, t) = (r["kind"].as_str().unwrap_or(""), r["tier"].as_str().unwrap_or(""));
    let sft = shift_for(kind, t, r["recognised"].as_bool().unwrap_or(false), &terms);
    if sft == 0 {
        return None;
    }
    let v = [("name", crate::social::situation::name_of(&key)), ("tier", t.to_string()), ("n", format!("{sft:+}"))];
    Some(json!({"key": "fame", "shift": sft, "why": fill(&tx(&format!("why_{kind}")), &v), "play": fill(&tx(&format!("play_{kind}")), &v)}))
}

// ---------------------------------------------------------------- the renown op

/// The AI's {op: renown, what, sign 1|-1, tier?: minor|major|epic, region?}: a public story deed code can't see.
pub fn renown(root: &Path, p: &Value) -> Value {
    let err = |k: &str, v: &[(&str, String)]| json!({"error": fill(&tx(k), v)});
    let Some(sv) = crate::core::store::save_of(root) else { return err("err_db", &[]) };
    let what = cut(&crate::core::records::py_str(&crate::core::records::J::from(&p["what"])), n("what_max"));
    let what = if p["what"].is_null() || p["what"] == json!(false) { String::new() } else { what };
    if what.is_empty() {
        return err("err_what", &[]);
    }
    let sign = if p.get("sign").is_none() { Some(1) } else if p["sign"].is_boolean() { None } else { p["sign"].as_i64() };
    let Some(sign) = sign.filter(|x| *x == 1 || *x == -1) else { return err("err_sign", &[]) };
    let tier = p["tier"].as_str().map(|x| x.trim().to_lowercase()).filter(|x| !x.is_empty()).unwrap_or_else(|| "minor".into());
    if !strs(&d()["renown_tiers"]).contains(&tier) {
        return err("err_tier", &[("tiers", strs(&d()["renown_tiers"]).join(", "))]);
    }
    let key = format!("renown:{}", slug(&what));
    if !q(root, "SELECT 1 FROM fame_deed WHERE deed=?", vec![S::Text(key.clone())]).is_empty() {
        return err("err_dup", &[("what", what)]);
    }
    let now = crate::core::clock::now(root);
    let day = crate::core::clock::day_minutes(&crate::core::clock::calendar(root));
    if q(root, "SELECT 1 FROM fame_deed WHERE src='renown' AND at >= ?", vec![S::Integer(now - now.rem_euclid(day))]).len() as i64 >= n("renown_day_max") {
        return err("err_day", &[("n", n("renown_day_max").to_string())]);
    }
    let reg = p["region"].as_str().map(str::trim).unwrap_or("");
    let found = if reg.is_empty() { String::new() } else { crate::world::world::find(&sv, reg) };
    let place = if found.is_empty() { here(root) } else { found };
    x(root, vec![("INSERT INTO fame_deed(deed, what, tier, sign, place, at, src) VALUES (?,?,?,?,?,?,?)".into(),
                  vec![S::Text(key), S::Text(what.clone()), S::Text(tier.clone()), S::Integer(sign), S::Text(place.clone()), S::Integer(now), S::Text("renown".into())])]);
    json!({"note": fill(&tx("renown_note"), &[("what", what), ("sign", tx(if sign > 0 { "fame_word" } else { "infamy_word" })),
                                              ("tier", tier), ("place", name(root, &place))])})
}

// ---------------------------------------------------------------- what the GM + the hero see

/// CODE FACTS: fame / infamy where the hero stands + who recognises them, a rival notice, the renown op hint.
pub fn facts_lines(root: &Path) -> String {
    if crate::core::store::save_of(root).is_none() {
        return String::new();
    }
    sync(root);
    let mut out: Vec<String> = vec![];
    let hp = here(root);
    if !hp.is_empty() {
        let r = recognition(root, &hp, "");
        let (f, i) = (r["fame"].as_i64().unwrap_or(0), r["infamy"].as_i64().unwrap_or(0));
        if f != 0 || i != 0 {
            let inf = if ti(&tier_of(i)) != 0 { fill(&tx("fact_infamy"), &[("tier", tier_of(i)), ("n", i.to_string())]) } else { String::new() };
            let mut line = fill(&tx("fact_here"), &[("place", name(root, &hp)), ("fame", tier_of(f)), ("n", f.to_string()), ("infamy", inf),
                                                    ("who", r["hint"].as_str().unwrap_or("").to_string())]);
            if r["kind"] == "fame" && !crate::items::loot::titles_of(root, None).is_empty() {
                line += &tx("fact_title");
            }
            out.push(line);
        }
    }
    if let Some(rv) = rival(root) {
        let kind = rv["kind"].as_str().unwrap_or("fame");
        out.push(fill(&tx("rival"), &[("kind", tx(&format!("{kind}_word"))), ("place", name(root, rv["place"].as_str().unwrap_or("")))]));
    }
    out.push(tx("fact_op"));
    out.join("\n")
}

/// The /standing tab block (whyview journal rows (style, text)): fame / infamy by region, the deeds, a rival.
pub fn view_lines(root: &Path) -> Vec<(String, String)> {
    if crate::core::store::save_of(root).is_none() {
        return vec![];
    }
    sync(root);
    let row = |k: &str, t: String| (k.to_string(), t);
    let mut out = vec![row("h", tx("view_head"))];
    let rs = regions(root);
    for r in &rs {
        out.push(row("t", format!("   {}", fill(&tx("view_row"), &[("place", r["name"].as_str().unwrap_or("").into()),
            ("fame", r["fame_tier"].as_str().unwrap_or("").into()), ("fn", r["fame"].to_string()),
            ("infamy", r["infamy_tier"].as_str().unwrap_or("").into()), ("inn", r["infamy"].to_string())]))));
    }
    if rs.is_empty() {
        out.push(row("m", tx("view_none")));
    }
    let ds = deeds(root);
    if !ds.is_empty() {
        let cal = crate::core::clock::calendar(root);
        out.push(row("", String::new()));
        out.push(row("h", fill(&tx("view_deeds"), &[("n", ds.len().to_string())])));
        for (_, w, t, sg, p, at, _) in &ds[ds.len().saturating_sub(n("view_max") as usize)..] {
            out.push(row("t", format!("   {}", fill(&tx("view_deed"), &[("sign", (if *sg > 0 { "+" } else { "-" }).into()), ("what", w.clone()),
                ("tier", t.clone()), ("place", name(root, p)), ("when", crate::core::clock::render(*at, &cal))]))));
        }
    }
    if let Some(rv) = rival(root) {
        let kind = rv["kind"].as_str().unwrap_or("fame");
        out.push(row("n", format!("◆ {}", fill(&tx("view_rival"), &[("kind", tx(&format!("{kind}_word"))),
            ("place", name(root, rv["place"].as_str().unwrap_or("")))]))));
    }
    out
}

// ---------------------------------------------------------------- tests (the shared vectors)

#[cfg(test)]
mod tests {
    use super::*;
    const V: &str = include_str!("../../../python/rpgtui/data/fame_vectors.json");

    #[test]
    fn fame_vectors() {
        let v: Value = serde_json::from_str(V).unwrap();
        let st = |x: &Value| x.as_str().unwrap_or("").to_string();
        for c in v["weight"].as_array().unwrap() {
            let i = |k: usize| c[k].as_i64().unwrap();
            assert_eq!(json!(weight(&st(&c[0]), i(1), i(2), i(3), i(4), i(5))), c[6], "{c}");
        }
        for c in v["tier_of"].as_array().unwrap() {
            assert_eq!(json!(tier_of(c[0].as_i64().unwrap())), c[1], "{c}");
        }
        for c in v["fnv"].as_array().unwrap() {
            assert_eq!(json!(fnv(&st(&c[0]))), c[1], "{c}");
        }
        for c in v["recognises"].as_array().unwrap() {
            assert_eq!(json!(recognises(&st(&c[0]), &st(&c[1]), &st(&c[2]))), c[3], "{c}");
        }
        for c in v["shift_for"].as_array().unwrap() {
            assert_eq!(json!(shift_for(&st(&c[0]), &st(&c[1]), c[2].as_bool().unwrap(), &st(&c[3]))), c[4], "{c}");
        }
    }

    #[test]
    fn fame_scenario() {
        let v: Value = serde_json::from_str(V).unwrap();
        let (sc, w) = (&v["scenario"], &v["want"]);
        let base_dir = std::env::temp_dir().join(format!("lb_fame_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&base_dir);
        let dir = base_dir.join("vale");
        let save = crate::core::store::Save::open(&dir).unwrap();
        assert!(crate::world::world::store_world(&save, &v["world"], None).unwrap().is_empty());
        save.set_meta("world_era", Some("medieval")).unwrap();
        for (name, text) in sc["files"].as_object().unwrap() {
            crate::core::store::write(&dir.join(name), text.as_str().unwrap()).unwrap();
        }
        let ti = |k: &str| sc[k].as_i64().unwrap();
        let chk = |k: &str, got: Value| assert_eq!(got, w[k], "{k}");
        let pair = |p: (i64, i64)| json!([p.0, p.1]);
        crate::core::clock::set_now(&dir, ti("t0"));
        chk("baseline", json!(sync(&dir)));
        crate::core::store::write(&dir.join("REWARDS.md"), sc["rewards"].as_str().unwrap()).unwrap();
        chk("sync", json!(sync(&dir)));
        chk("sync_again", json!(sync(&dir)));
        chk("here", pair(scores(&dir, "village:fenwick")));
        chk("greyhold_now", pair(scores(&dir, "city:greyhold")));
        crate::core::clock::set_now(&dir, ti("t0") + ti("step"));
        chk("greyhold_later", pair(scores(&dir, "city:greyhold")));
        crate::core::store::write(&dir.join("TRIALS.md"), sc["trials"].as_str().unwrap()).unwrap();
        chk("trial_sync", json!(sync(&dir)));
        chk("renown", json!(sc["renown"].as_array().unwrap().iter().map(|p| renown(&dir, p)).collect::<Vec<_>>()));
        chk("recognition", json!(sc["recognise"].as_array().unwrap().iter()
            .map(|c| recognition(&dir, c[0].as_str().unwrap(), c[1].as_str().unwrap())).collect::<Vec<_>>()));
        chk("presence", json!(sc["presence"].as_array().unwrap().iter()
            .map(|c| presence(&dir, c[0].as_str().unwrap(), c[1].as_str().unwrap(), c[2].as_str().unwrap())).collect::<Vec<_>>()));
        chk("mod", situation_mod(&dir, &sc["check"]).unwrap_or(Value::Null));
        let titles = sc["titles"].as_str().unwrap().replace("{hero}", &crate::power::practice::hero_id(&dir));
        crate::core::store::write(&dir.join("TITLES.md"), titles).unwrap();
        chk("titled", pair(scores(&dir, "country:valdmark")));
        chk("facts", json!(facts_lines(&dir)));
        chk("rival", rival(&dir).unwrap_or(Value::Null));
        chk("view", json!(view_lines(&dir).into_iter().map(|(a, b)| json!([a, b])).collect::<Vec<_>>()));
        let mut rivals = vec![];
        for k in 0..ti("weeks") {
            crate::core::clock::set_now(&dir, ti("t0") + ti("step") + k * n("rival_days") * 1440);
            sync(&dir);
            rivals.push(rival(&dir).unwrap_or(Value::Null));
        }
        chk("rivals", json!(rivals));
        crate::core::clock::set_now(&dir, ti("t0") + ti("late"));
        chk("faded", pair(scores(&dir, "village:fenwick")));
        chk("doc", json!(String::from_utf8(save.get(&s("doc")).unwrap()).unwrap()));
        let rows = q(&dir, "SELECT * FROM fame_deed ORDER BY deed", vec![]);
        save.con().execute_batch("DROP TABLE fame_deed; DROP TABLE fame_rival").unwrap();
        chk("reimport", json!(q(&dir, "SELECT * FROM fame_deed ORDER BY deed", vec![]) == rows));
        save.close();
        drop(save);
        crate::core::store::rm_tree(&base_dir);
    }
}
