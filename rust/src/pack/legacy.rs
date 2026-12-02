//! Legacy + Ironman (docs/features/legacy-ironman.md, Phase 3 wave 3). Code: the Ironman flag (New Game, any
//! difficulty), the death check, sealing a finished run (read-only), the Hall of Fame (legend records outside any
//! save), the Ironman ledger (refuses rewinds, copies, a stripped flag), the New Game+ seed (the legend's world pack +
//! LEGENDS.md: the Phase 4 ghost-hero hook). AI: epitaph, legend, cause in words, how the world remembers them
//! (prompts/legacy/epitaph.md). In the save: LEGACY.md. Outside: <games>/.legacy/{hall.json, ironman.json, packs/}.
//! Tuning + text: python/rpgtui/data/legacy.json. Twin: python rpgtui/pack/legacy.py (vectors data/legacy_vectors.json).
#![allow(dead_code)] // integration wires the callers (engine / screens / main)
use crate::core::records::{self, J};
use serde_json::{json, Map, Value};
use std::collections::BTreeMap;
use std::path::{Path, PathBuf};
use std::sync::OnceLock;

pub(crate) fn d() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/legacy.json")).expect("legacy.json"))
}

fn s(k: &str) -> String { d()[k].as_str().unwrap_or("").to_string() }
fn n(k: &str) -> usize { d()[k].as_u64().unwrap_or(0) as usize }
fn strs(v: &Value) -> Vec<String> { v.as_array().into_iter().flatten().filter_map(|x| x.as_str().map(String::from)).collect() }

pub type Info = BTreeMap<String, String>;

// ---------------------------------------------------------------- small helpers

/// One clean line: whitespace collapsed, '|' -> '/', at most `max` characters (python `_txt` on a str).
fn clean(raw: &str, max: usize) -> String {
    let one = raw.split_whitespace().collect::<Vec<_>>().join(" ").replace('|', "/");
    one.chars().take(max).collect::<String>().trim().to_string()
}

/// python `_txt(v, n)`: strings only (anything else = "").
fn txt(v: &Value, max: usize) -> String {
    v.as_str().map(|x| clean(x, max)).unwrap_or_default()
}

fn tm() -> usize { n("text_max") }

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

fn fill(t: &str, v: &[(&str, String)]) -> String {
    v.iter().fold(t.to_string(), |acc, (k, x)| acc.replace(&format!("{{{k}}}"), x))
}

fn read(root: &Path, name: &str) -> String {
    let p = root.join(name);
    if crate::core::store::is_file(&p) {
        crate::core::store::read(&p).map(|b| String::from_utf8_lossy(&b).into_owned()).unwrap_or_default()
    } else {
        String::new()
    }
}

fn get<'a>(m: &'a [(String, String)], k: &str) -> &'a str {
    m.iter().find(|(x, _)| x == k).map(|(_, v)| v.as_str()).unwrap_or("")
}

fn state(root: &Path) -> Vec<(String, String)> { records::state_map_text(&read(root, "STATE.md")) }

fn js(v: &Value) -> String { serde_json::to_string(v).unwrap_or_default() + "\n" }

/// `| k | v |` rows -> {k: v}, first wins (LEGACY.md).
fn table(text: &str) -> Info {
    let mut out = Info::new();
    for line in text.split('\n') {
        let c: Vec<String> = line.trim().trim_matches('|').split('|').map(|x| x.trim().to_string()).collect();
        if line.starts_with('|') && c.len() == 2 && c[0] != "field" && !c[0].is_empty() && !c[0].starts_with('-') {
            out.entry(c[0].clone()).or_insert_with(|| c[1].clone());
        }
    }
    out
}

fn slug_of(root: &Path) -> String {
    root.file_name().map(|x| x.to_string_lossy().into_owned()).unwrap_or_default()
}

fn turn(root: &Path) -> i64 {
    get(&state(root), "last_turn").chars().filter(|c| c.is_ascii_digit()).collect::<String>().parse().unwrap_or(0)
}

/// A fresh run id (python uuid4().hex[:16]).
fn new_id() -> String {
    use sha2::{Digest, Sha256};
    static N: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
    let t = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|x| x.as_nanos()).unwrap_or(0);
    let k = N.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
    hex::encode(Sha256::digest(format!("{t}-{}-{k}", std::process::id())))[..16].to_string()
}

pub fn hero_name(root: &Path) -> String {
    let text = read(root, "CHARACTER.md");
    let first = text.split('\n').next().unwrap_or("");
    if let Some((_, after)) = first.split_once('—') {
        if !after.trim().is_empty() {
            return clean(after, tm());
        }
    }
    let h = clean(get(&state(root), "character_id"), tm());
    if h.is_empty() { "the hero".into() } else { h }
}

fn world(root: &Path) -> String {
    for line in read(root, "CAMPAIGN.md").split('\n') {
        if let Some(rest) = line.strip_prefix("# ") {
            let t = rest.trim();
            let t = t.strip_prefix("CAMPAIGN").unwrap_or(t);
            return clean(t.trim_start_matches(&[' ', '\t', '—', '–', ':', '-'][..]), tm());
        }
    }
    String::new()
}

fn state_of(v: &Info) -> &str { v.get("state").map(String::as_str).unwrap_or("alive") }

fn over(v: &Info) -> bool { !matches!(state_of(v), "alive" | "") }

// ---------------------------------------------------------------- LEGACY.md (this run)

/// This run's LEGACY.md fields (empty for a save from before legacy existed: not Ironman, alive).
pub fn info(root: &Path) -> Info { table(&read(root, &s("doc"))) }

fn write(root: &Path, v: &Info) {
    let mut out = s("doc_head");
    for k in strs(&d()["fields"]) {
        out += &format!("| {k} | {} |\n", clean(v.get(&k).map(String::as_str).unwrap_or(""), tm()));
    }
    let _ = crate::core::store::write(&root.join(s("doc")), out);
}

pub fn is_ironman(root: &Path) -> bool { info(root).get("ironman").map(String::as_str) == Some("on") }

/// "" while the run is alive; else why the save is read-only (integration: Records + every write path).
pub fn writable(root: &Path) -> String {
    let v = info(root);
    let st = match state_of(&v) { "" => "alive", x => x };
    if st == "alive" { String::new() } else { fill(&s("sealed_note"), &[("state", st.to_string())]) }
}

/// New Game (after setup): write LEGACY.md (keeping from_legend of an NG+ seed); an Ironman run joins the ledger.
pub fn start(root: &Path, games_dir: &Path, ironman: bool, lid: Option<&str>) -> Info {
    let mut v: Info = strs(&d()["fields"]).into_iter().map(|k| (k, String::new())).collect();
    let id = lid.map(String::from).unwrap_or_else(new_id);
    v.insert("id".into(), id.clone());
    v.insert("ironman".into(), if ironman { "on" } else { "off" }.into());
    v.insert("state".into(), "alive".into());
    v.insert("born".into(), crate::core::clock::now(root).to_string());
    v.insert("from_legend".into(), info(root).get("from_legend").cloned().unwrap_or_default());
    write(root, &v);
    if ironman {
        run(games_dir, &id, &[("slug", json!(slug_of(root))), ("turn", json!(turn(root))), ("sealed", json!(false))]);
    }
    info(root)
}

// ---------------------------------------------------------------- the ledger + the hall (outside any save)

fn path(games_dir: &Path, name: &str) -> PathBuf { games_dir.join(s("dir")).join(name) }

fn load(games_dir: &Path, name: &str, key: &str) -> Value {
    std::fs::read_to_string(path(games_dir, name)).ok()
        .and_then(|t| serde_json::from_str::<Value>(&t).ok())
        .filter(|v| v[key].is_object() || v[key].is_array())
        .unwrap_or_else(|| json!({}))
}

/// {run id: {slug, turn, sealed}} of every Ironman run under this games folder.
pub fn ledger(games_dir: &Path) -> Map<String, Value> {
    load(games_dir, &s("ledger_file"), "runs")["runs"].as_object().cloned().unwrap_or_default()
}

fn run(games_dir: &Path, rid: &str, kv: &[(&str, Value)]) {
    let mut runs = ledger(games_dir);
    let mut r = runs.get(rid).and_then(|x| x.as_object()).cloned().unwrap_or_default();
    for (k, x) in kv {
        r.insert(k.to_string(), x.clone());
    }
    runs.insert(rid.to_string(), Value::Object(r));
    let _ = crate::core::store::write_atomic(&path(games_dir, &s("ledger_file")),
                                       js(&json!({"format": "lorebound-ironman", "runs": runs, "version": 1})));
}

/// The Hall of Fame: every legend record, oldest first.
pub fn hall(games_dir: &Path) -> Vec<Value> {
    load(games_dir, &s("hall_file"), "legends")["legends"].as_array().cloned().unwrap_or_default()
}

/// Before the app opens a save for play: "" = fine, else why an Ironman save is refused (rewound, a copy of
/// another folder's run, sealed in the ledger but alive here, or its flag stripped).
/// ponytail: client-side ledger; deleting <games>/.legacy defeats it (unknown runs are adopted, not refused).
pub fn load_check(root: &Path, games_dir: &Path) -> String {
    let (v, sl) = (info(root), slug_of(root));
    let runs = ledger(games_dir);
    let rid = v.get("id").cloned().unwrap_or_default();
    if v.get("ironman").map(String::as_str) != Some("on") {
        let stripped = (!rid.is_empty() && runs.contains_key(&rid))
            || (rid.is_empty() && runs.values().any(|r| r["slug"].as_str() == Some(sl.as_str())));
        return if stripped { s("refuse_stripped") } else { String::new() };
    }
    let t = turn(root);
    let Some(r) = runs.get(&rid) else {
        run(games_dir, &rid, &[("slug", json!(sl)), ("turn", json!(t)), ("sealed", json!(state_of(&v) != "alive"))]);
        return String::new();
    };
    let rs = r["slug"].as_str().unwrap_or("");
    if rs != sl {
        if !rs.is_empty() && games_dir.join(rs).is_dir() {
            return fill(&s("refuse_copy"), &[("slug", rs.to_string())]);
        }
        run(games_dir, &rid, &[("slug", json!(sl))]); // the folder was renamed / moved: follow it
    }
    let want = r["turn"].as_i64().unwrap_or(0);
    if t < want {
        return fill(&s("refuse_rewound"), &[("have", format!("{t:04}")), ("want", format!("{want:04}"))]);
    }
    if r["sealed"].as_bool().unwrap_or(false) && state_of(&v) == "alive" {
        return s("refuse_sealed");
    }
    String::new()
}

// ---------------------------------------------------------------- death, the end of a run

/// "" while the hero lives; else what killed them: life_state's FIRST word is a dead word ("nearly dead" is
/// alive), or the first health track is at 0 of a max above 0.
pub fn dead(root: &Path) -> String {
    let st = state(root);
    let life = get(&st, "life_state").split_whitespace().collect::<Vec<_>>().join(" ");
    let word: String = life.to_lowercase().chars().take_while(|c| c.is_ascii_lowercase()).collect();
    if !word.is_empty() && strs(&d()["dead_words"]).contains(&word) {
        return fill(&s("cause_life"), &[("life", clean(&life, tm()))]);
    }
    match crate::social::situation::wounds(get(&st, "tracks")) {
        Some(w) if w.max > 0 && w.cur <= 0 => fill(&s("cause_health"), &[("key", w.key)]),
        _ => String::new(),
    }
}

fn end(root: &Path, games_dir: &Path, fate: &str, cause: &str) -> Value {
    let mut v = info(root);
    let t = turn(root);
    v.insert("state".into(), fate.into());
    v.insert("cause".into(), cause.into());
    v.insert("turn_end".into(), t.to_string());
    write(root, &v);
    if v.get("ironman").map(String::as_str) == Some("on") {
        let id = v.get("id").cloned().unwrap_or_default();
        let had = ledger(games_dir).get(&id).and_then(|r| r["turn"].as_i64()).unwrap_or(0);
        run(games_dir, &id, &[("slug", json!(slug_of(root))), ("turn", json!(had.max(t))), ("sealed", json!(true))]);
    }
    json!({"ended": fate, "cause": cause})
}

/// After every committed turn: bump the Ironman ledger; an Ironman hero who died is sealed at once.
/// -> {ended: "dead" | "", cause}: cause without ended = a non-Ironman hero died (offer retire / the story).
pub fn on_turn(root: &Path, games_dir: &Path) -> Value {
    let v = info(root);
    if over(&v) {
        return json!({"ended": "", "cause": ""});
    }
    let cause = dead(root);
    if v.get("ironman").map(String::as_str) == Some("on") {
        if !cause.is_empty() {
            return end(root, games_dir, "dead", &cause);
        }
        let id = v.get("id").cloned().unwrap_or_default();
        let had = ledger(games_dir).get(&id).and_then(|r| r["turn"].as_i64()).unwrap_or(0);
        run(games_dir, &id, &[("slug", json!(slug_of(root))), ("turn", json!(had.max(turn(root)))), ("sealed", json!(false))]);
    }
    json!({"ended": "", "cause": cause})
}

/// The player ends the run by choice (any save): the hero retires, or a dead non-Ironman hero is laid to rest.
/// Seals the run. -> {ended, cause} or {error}.
pub fn retire(root: &Path, games_dir: &Path) -> Value {
    let v = info(root);
    if over(&v) {
        return json!({"error": s("err_over")});
    }
    if v.is_empty() {
        let m: Info = [("id", new_id()), ("ironman", "off".into()), ("state", "alive".into())]
            .into_iter().map(|(k, x)| (k.to_string(), x)).collect();
        write(root, &m);
    }
    let cause = dead(root);
    end(root, games_dir, if cause.is_empty() { "retired" } else { "dead" }, &cause)
}

// ---------------------------------------------------------------- the legend

/// Pure: the deed lines from what the save's tables hold. p = {class: {archetype, name} | null, titles [..],
/// quests [done titles], standing [[name, value, tier]], party [names]}.
pub fn deeds_from(p: &Value) -> Vec<String> {
    let st = |v: &Value| v.as_str().unwrap_or("").to_string();
    let mut out = Vec::new();
    if p["class"].as_object().map_or(false, |o| !o.is_empty()) {
        out.push(fill(&s("deed_class"), &[("archetype", st(&p["class"]["archetype"])), ("rank", st(&p["class"]["name"]))]));
    }
    out.extend(strs(&p["titles"]).into_iter().map(|t| fill(&s("deed_title"), &[("title", t)])));
    out.extend(strs(&p["quests"]).into_iter().map(|t| fill(&s("deed_quest"), &[("title", t)])));
    for x in p["standing"].as_array().into_iter().flatten() {
        out.push(fill(&s("deed_standing"), &[("tier", st(&x[2])), ("name", st(&x[0]))]));
    }
    let party = strs(&p["party"]);
    if !party.is_empty() {
        out.push(fill(&s("deed_party"), &[("names", party.join(", "))]));
    }
    out.iter().map(|x| clean(x, tm())).take(n("deeds_max")).collect()
}

/// Gather the deeds from the save's tables: class rank + titles (loot), done quests, the strongest standings
/// (trade), companions (party).
pub fn deeds(root: &Path) -> Vec<String> {
    let titles: Vec<String> = crate::items::loot::titles_of(root, None).iter().map(|r| r.get("title").cloned().unwrap_or_default()).collect();
    let mut p = json!({"class": crate::items::loot::class_of(root, None), "titles": titles, "quests": [], "standing": [], "party": []});
    if let Some(sv) = crate::core::store::save_of(root) {
        p["quests"] = json!(crate::world::quests::log(root).iter().filter(|q| q["state"] == "done").map(|q| q["title"].clone()).collect::<Vec<_>>());
        p["party"] = json!(crate::social::party::members(root).iter().map(|m| m.name.clone()).collect::<Vec<_>>());
        let rows: Vec<(String, i64)> = sv.tx(|c| {
            crate::social::trade::ensure_schema(c);
            let mut q = c.prepare("SELECT name, value FROM standing WHERE value != 0 ORDER BY ABS(value) DESC, name LIMIT ?1")
                .map_err(|x| x.to_string())?;
            let r = q.query_map([n("standing_top") as i64], |r| Ok((r.get::<_, String>(0)?, r.get::<_, i64>(1)?)))
                .map_err(|x| x.to_string())?
                .flatten()
                .collect();
            Ok(r)
        }).unwrap_or_default();
        p["standing"] = json!(rows.into_iter().map(|(nm, v)| json!([nm, v, crate::social::trade::tier(v)])).collect::<Vec<_>>());
    }
    deeds_from(&p)
}

/// The legend's code half (what the epitaph prompt is given).
pub fn facts(root: &Path) -> Value {
    let (v, cal, now) = (info(root), crate::core::clock::calendar(root), crate::core::clock::now(root));
    let born = v.get("born").and_then(|b| b.trim().parse::<i64>().ok());
    let genre = get(&records::state_map_text(&read(root, "CAMPAIGN.md")), "genre").to_string();
    let era = crate::core::store::save_of(root).and_then(|sv| sv.meta("world_era")).unwrap_or_default();
    json!({"hero": hero_name(root), "world": world(root), "genre": clean(genre.split(';').next().unwrap_or(""), tm()),
           "era": era, "slug": slug_of(root), "ironman": v.get("ironman").map(String::as_str) == Some("on"),
           "fate": match state_of(&v) { "" => "alive", x => x }, "turns": turn(root),
           "days": born.map(|b| (now - b).max(0) / crate::core::clock::day_minutes(&cal)),
           "ended": crate::core::clock::render(now, &cal), "cause_code": v.get("cause").cloned().unwrap_or_default(),
           "deeds": deeds(root)})
}

/// The legend writer's instructions (prompts/legacy/epitaph.md) with the facts (needs make_promptpack.py).
pub fn epitaph_prompt(rec: &Value) -> String {
    let st = |k: &str| rec[k].as_str().unwrap_or("").to_string();
    let or = |x: String| if x.is_empty() { "-".to_string() } else { x };
    let deeds = strs(&rec["deeds"]).join("; ");
    fill(crate::ai::prompts::get("legacy/epitaph"), &[
        ("hero", st("hero")), ("world", or(st("world"))), ("era", or(st("era"))), ("genre", or(st("genre"))),
        ("fate", st("fate")), ("cause", or(st("cause_code"))),
        ("days", rec["days"].as_i64().map_or("?".into(), |x| x.to_string())), ("turns", rec["turns"].to_string()),
        ("ironman", if rec["ironman"].as_bool().unwrap_or(false) { "yes" } else { "no" }.into()), ("deeds", or(deeds)),
        ("notable_max", n("notable_max").to_string())])
}

/// Pure: the facts + the AI's JSON {cause, epitaph, legend, notable [..], remembered, unfinished} -> the hall
/// record. Missing / bad AI fields fall back (cause = code's, a plain epitaph), so a failed call loses nothing.
pub fn legend(rec: &Value, ai: &Value, taken: &[String]) -> Value {
    let hero = rec["hero"].as_str().unwrap_or("").to_string();
    let base = { let b = slug(&hero); if b.is_empty() { "hero".to_string() } else { b } };
    let (mut lid, mut k) = (base.clone(), 2);
    while taken.contains(&lid) {
        lid = format!("{base}-{k}");
        k += 1;
    }
    let pick = |key: &str, max: usize| if ai.is_object() { txt(&ai[key], max) } else { String::new() };
    let cause = { let c = pick("cause", tm()); if c.is_empty() { rec["cause_code"].as_str().unwrap_or("").to_string() } else { c } };
    let epitaph = { let e = pick("epitaph", n("epitaph_max")); if e.is_empty() { fill(&s("epitaph_default"), &[("hero", hero.clone())]) } else { e } };
    let raw: Vec<Value> = if ai.is_object() { ai["notable"].as_array().cloned().unwrap_or_default() } else { vec![] };
    let notable: Vec<String> = raw.iter().map(|x| txt(x, tm())).filter(|x| !x.is_empty()).take(n("notable_max")).collect();
    let mut out = rec.as_object().cloned().unwrap_or_default();
    for (key, x) in [("id", json!(lid)), ("cause", json!(cause)), ("epitaph", json!(epitaph)),
                     ("legend", json!(pick("legend", n("legend_max")))), ("remembered", json!(pick("remembered", n("epitaph_max")))),
                     ("unfinished", json!(pick("unfinished", tm()))), ("notable", json!(notable)), ("pack", json!(""))] {
        out.insert(key.into(), x);
    }
    Value::Object(out)
}

/// A finished run (dead / retired) -> its legend in the Hall of Fame, with its world packed for New Game+ (none
/// when the save has no world snapshot). -> {legend} or {error}.
pub fn enshrine(root: &Path, games_dir: &Path, ai: &Value, alias: &str) -> Value {
    let mut v = info(root);
    if !over(&v) {
        return json!({"error": s("err_alive")});
    }
    if v.get("legend").map_or(false, |x| !x.is_empty()) {
        return json!({"error": s("err_done")});
    }
    let mut legends = hall(games_dir);
    let taken: Vec<String> = legends.iter().map(|x| x["id"].as_str().unwrap_or("").to_string()).collect();
    let mut rec = legend(&facts(root), ai, &taken);
    let id = rec["id"].as_str().unwrap_or("").to_string();
    crate::world::lineage::append_chapter(root, alias, "", Some(&rec), ""); // world-lineage.md: the run's chapter rides in the pack
    if let Ok(raw) = crate::pack::worldpack::build(root, Some(&rec)) { // + GHOST_STORY.md (ghost-hero.md) + LINEAGE.md
        let rel = format!("{}/{id}.lbworld", s("packs_dir"));
        let p = path(games_dir, &rel);
        let ok = p.parent().map_or(false, |x| std::fs::create_dir_all(x).is_ok())
            && std::fs::write(&p, crate::pack::securepack::seal(&raw, &crate::pack::worldpack::pack_key())).is_ok();
        if ok {
            rec["pack"] = json!(rel);
        }
    }
    legends.push(rec.clone());
    let _ = crate::core::store::write_atomic(&path(games_dir, &s("hall_file")),
                                       js(&json!({"format": "lorebound-hall", "legends": legends, "version": 1})));
    v.insert("legend".into(), id);
    write(root, &v);
    json!({"legend": rec})
}

// ---------------------------------------------------------------- New Game+ + CODE FACTS

/// The legend as an NPC section of LEGENDS.md (npc:legend-<id>: the ghost-hero hook of Phase 4).
pub fn legend_section(rec: &Value) -> String {
    let st = |k: &str| rec[k].as_str().unwrap_or("").to_string();
    let or = |x: String| if x.is_empty() { "-".to_string() } else { x };
    fill(&s("legend_section"), &[
        ("id", st("id")), ("hero", st("hero")), ("fate", st("fate")),
        ("days", rec["days"].as_i64().map_or("?".into(), |x| x.to_string())), ("ended", st("ended")),
        ("cause", or(st("cause"))), ("epitaph", st("epitaph")), ("deeds", or(strs(&rec["deeds"]).join("; "))),
        ("notable", or(strs(&rec["notable"]).join("; "))), ("remembered", or(st("remembered"))),
        ("unfinished", or(st("unfinished"))), ("legend", st("legend"))])
}

/// New Game+: unwrap the legend's world into a NEW campaign folder, add the legend to its LEGENDS.md, mark the run
/// (LEGACY.md from_legend). The New Game flow then makes the new hero and calls start(). -> {game} or {error}.
pub fn ng_plus(games_dir: &Path, lid: &str) -> Value {
    let Some(rec) = hall(games_dir).into_iter().find(|x| x["id"].as_str() == Some(lid)) else {
        return json!({"error": fill(&s("err_none"), &[("id", lid.to_string())])});
    };
    let pack = rec["pack"].as_str().unwrap_or("").to_string();
    if pack.is_empty() {
        return json!({"error": fill(&s("err_nopack"), &[("id", lid.to_string())])});
    }
    let game = match crate::pack::worldpack::unpack(&path(games_dir, &pack), games_dir) {
        Ok(g) => g,
        Err(x) => return json!({"error": x}),
    };
    let old = read(&game, &s("legends_doc"));
    let head = if old.is_empty() { s("legends_head") } else { old.trim_end_matches('\n').to_string() + "\n" };
    let _ = crate::core::store::write(&game.join(s("legends_doc")), head + &legend_section(&rec));
    let m: Info = [("from_legend", lid), ("state", "alive"), ("ironman", "off")]
        .into_iter().map(|(k, x)| (k.to_string(), x.to_string())).collect();
    write(&game, &m);
    json!({"game": game.to_string_lossy()})
}

/// CODE FACTS (clock::register at integration): the Ironman warning + the legends walking this world.
pub fn facts_lines(root: &Path) -> String {
    let mut lines = Vec::new();
    if is_ironman(root) && writable(root).is_empty() {
        let key = crate::social::situation::wounds(get(&state(root), "tracks")).map_or("health".to_string(), |w| w.key);
        lines.push(fill(&s("fact_ironman"), &[("key", key)]));
    }
    let names: Vec<String> = read(root, &s("legends_doc")).split('\n').filter(|l| l.starts_with("| name |"))
        .map(|l| clean(l.trim().trim_matches('|').split('|').nth(1).unwrap_or(""), tm())).collect();
    if !names.is_empty() {
        lines.push(fill(&s("fact_legends"), &[("names", names.join(", "))]));
    }
    lines.join("\n")
}

/// AI change requests Records must refuse: direct writes of LEGACY.md / LEGENDS.md. -> [(request json, why)].
pub fn guard(changes: &[J]) -> Vec<(String, String)> {
    let own = [s("doc").to_lowercase(), s("legends_doc").to_lowercase()];
    let mut out = Vec::new();
    for c in changes {
        if !matches!(c, J::Obj(_)) {
            continue;
        }
        let f = c.get("file").filter(|v| v.truthy()).map(records::py_str).unwrap_or_default().replace('\\', "/");
        let f = f.trim().trim_start_matches('/');
        if own.contains(&f.to_lowercase()) {
            out.push((records::py_dumps(c), format!("{f} is kept by code (legacy)")));
        }
    }
    out
}

// ---------------------------------------------------------------- tests (parity with legacy.py)

#[cfg(test)]
mod tests {
    use super::*;
    const V: &str = include_str!("../../../python/rpgtui/data/legacy_vectors.json");

    #[test]
    fn legacy_vectors() {
        let v: Value = serde_json::from_str(V).unwrap();
        for c in v["deeds"].as_array().unwrap() {
            assert_eq!(json!(deeds_from(&c[0])), c[1], "{c}");
        }
        for c in v["legend"].as_array().unwrap() {
            assert_eq!(legend(&c[0], &c[1], &strs(&c[2])), c[3], "{}", c[1]);
        }
        for c in v["table"].as_array().unwrap() {
            assert_eq!(json!(table(c[0].as_str().unwrap())), c[1], "{c}");
        }
    }

    fn edit(root: &Path, subs: &Value) {
        let mut t = read(root, "STATE.md");
        for (k, x) in subs.as_object().unwrap() {
            t = t.replace(k.as_str(), x.as_str().unwrap());
        }
        crate::core::store::write(&root.join("STATE.md"), t).unwrap();
    }

    #[test]
    fn legacy_scenario() {
        let v: Value = serde_json::from_str(V).unwrap();
        let (sc, w) = (&v["scenario"], &v["want"]);
        let games = std::env::temp_dir().join(format!("lb_legacy_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&games);
        let chk = |k: &str, got: Value| assert_eq!(got, w[k], "{k}");
        let open = |name: &str| { let p = games.join(name); crate::core::store::Save::open(&p).unwrap(); p };
        let root = open("vale");
        let save = crate::core::store::save_of(&root).unwrap();
        for (name, text) in sc["files"].as_object().unwrap() {
            crate::core::store::write(&root.join(name), text.as_str().unwrap()).unwrap();
        }
        chk("start", json!(start(&root, &games, true, Some("run1"))));
        chk("writable", json!(writable(&root)));
        chk("facts_lines", json!(facts_lines(&root)));
        chk("enshrine_alive", enshrine(&root, &games, &json!({}), ""));
        for m in sc["quests"]["moves"].as_array().unwrap() {
            let (id, to) = (m[0].as_str().unwrap(), m[1].as_str().unwrap());
            if to == "offer" { crate::world::quests::offer(&root, &sc["quests"]["proposals"][id]); } else { crate::world::quests::r#move(&root, id, to); }
        }
        save.tx(|c| {
            crate::social::trade::ensure_schema(c);
            for x in sc["standing"].as_array().unwrap() {
                let nm = x[0].as_str().unwrap();
                c.execute("INSERT INTO standing(key, name, value, day, moved) VALUES (?1,?2,?3,0,0)",
                          rusqlite::params![nm.to_lowercase(), nm, x[1].as_i64().unwrap()]).map_err(|e| e.to_string())?;
            }
            Ok(())
        }).unwrap();
        edit(&root, &sc["turn2"]);
        chk("turn_alive", on_turn(&root, &games));
        chk("load_ok", json!(load_check(&root, &games)));
        crate::pack::worldpack::snapshot(&root);
        let copy = open("vale-copy");
        for name in sc["files"].as_object().unwrap().keys() {
            crate::core::store::write(&copy.join(name), crate::core::store::read(&root.join(name)).unwrap()).unwrap();
        }
        crate::core::store::write(&copy.join(s("doc")), crate::core::store::read(&root.join(s("doc"))).unwrap()).unwrap();
        chk("load_copy", json!(load_check(&copy, &games)));
        let old = open("vale-old");
        crate::core::store::write(&old.join("STATE.md"), sc["files"]["STATE.md"].as_str().unwrap()).unwrap();
        crate::core::store::write(&old.join(s("doc")), crate::core::store::read(&root.join(s("doc"))).unwrap()).unwrap();
        run(&games, "run1", &[("slug", json!("vale-old-gone"))]);
        chk("load_rewound", json!(load_check(&old, &games)));
        run(&games, "run1", &[("slug", json!("vale"))]);
        crate::core::clock::set_now(&root, crate::core::clock::now(&root) + sc["skip"].as_i64().unwrap());
        edit(&root, &sc["die"]);
        chk("dead", json!(dead(&root)));
        chk("turn_dead", on_turn(&root, &games));
        chk("writable2", json!(writable(&root)));
        chk("retire_again", retire(&root, &games));
        chk("ledger", Value::Object(ledger(&games)));
        let en = enshrine(&root, &games, &sc["ai"], "");
        chk("enshrined", en.clone());
        chk("enshrine_twice", enshrine(&root, &games, &sc["ai"], ""));
        chk("hall", json!(hall(&games)));
        chk("doc", json!(read(&root, &s("doc"))));
        chk("hall_bytes", json!(std::fs::read_to_string(path(&games, &s("hall_file"))).unwrap()));
        chk("ledger_bytes", json!(std::fs::read_to_string(path(&games, &s("ledger_file"))).unwrap()));
        let calm = open("calm");
        for (name, text) in sc["files"].as_object().unwrap() {
            crate::core::store::write(&calm.join(name), text.as_str().unwrap()).unwrap();
        }
        chk("calm_start", json!(start(&calm, &games, false, Some("run2"))["ironman"]));
        chk("calm_load", json!(load_check(&calm, &games)));
        chk("calm_retire", retire(&calm, &games));
        let t = read(&root, &s("doc")).replace("| ironman | on |", "| ironman | off |");
        crate::core::store::write(&root.join(s("doc")), t).unwrap();
        chk("load_stripped", json!(load_check(&root, &games)));
        let ng = ng_plus(&games, en["legend"]["id"].as_str().unwrap());
        let g = PathBuf::from(ng["game"].as_str().unwrap());
        chk("ng_game", json!(slug_of(&g)));
        chk("ng_legends", json!(read(&g, &s("legends_doc"))));
        chk("ng_info", json!(info(&g)));
        chk("ng_facts", json!(facts_lines(&g)));
        chk("ng_missing", ng_plus(&games, "nobody"));
        drop(save);
        crate::core::store::rm_tree(&games);
    }
}
