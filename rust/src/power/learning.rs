//! LEARNING ITEMS (docs/features/learning-items.md; power-system.md §6). Twin: python rpgtui/power/learning.py; both read
//! python/rpgtui/data/learning.json, pinned by data/learning_vectors.json.
//! A learning item is a loot request with a `learn` block (loot::add calls on_loot: era words gate it, its grade =
//! rarity sizes it, LEARNING.md rows hold it). Acts: study (comprehension sessions on the dice stream while the clock
//! passes; a consumable book / rune at once), install / remove (chips + memory chips in slots, a glitch roll), inscribe
//! (a rune on gear, or a MARK on the body inside LOOT caps). Done -> the skill at rank 1 (skillfx define_g with the
//! item's atoms, envelope lifted to the grade floor), or a predicted evolution-map node opened.
use crate::power::ascend::{self, g};
use serde_json::{json, Value};
use std::path::Path;
use std::sync::OnceLock;

pub fn d() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/learning.json")).expect("learning.json"))
}

const RAR: [&str; 5] = ["common", "uncommon", "rare", "epic", "legendary"];
const GRADES: [&str; 3] = ["common", "fine", "masterwork"];
const WHY: &str = "learning (code)";

fn t(k: &str) -> String { d()["text"][k].as_str().unwrap_or("").to_string() }
fn li(k: &str, i: usize) -> i64 { d()[k][i].as_i64().unwrap_or(0) }
fn ci(k: &str) -> i64 { d()[k].as_i64().unwrap_or(0) }
fn fill(s: &str, v: &[(&str, String)]) -> String { ascend::fill(s, v) }
fn err(s: String) -> Value { json!({"error": s}) }

/// python `_clean`: a string / int, whitespace folded, '|' -> '/', first n chars, trimmed ("" otherwise).
fn clean(v: &Value, n: usize) -> String {
    let s = match v {
        Value::String(s) => s.clone(),
        Value::Number(x) if x.is_i64() => x.to_string(),
        _ => return String::new(),
    };
    s.split_whitespace().collect::<Vec<_>>().join(" ").replace('|', "/").chars().take(n).collect::<String>().trim().to_string()
}

fn num(s: &str) -> i64 {
    let s = s.trim();
    if !s.is_empty() && s.len() <= 9 && s.bytes().all(|b| b.is_ascii_digit()) { s.parse().unwrap_or(0) } else { 0 }
}

fn gi(r: &Value) -> usize { RAR.iter().position(|x| *x == g(r, "grade")).unwrap_or(0) }

fn slug(s: &str) -> String {
    let mut out = String::new();
    for c in s.to_lowercase().chars() {
        if c.is_ascii_lowercase() || c.is_ascii_digit() { out.push(c); } else if !out.ends_with('-') { out.push('-'); }
    }
    let s: String = out.trim_matches('-').chars().take(40).collect();
    if s.is_empty() { "item".into() } else { s }
}

fn atoms(cell: &str) -> Vec<String> {
    cell.split('+').filter(|x| !x.is_empty() && *x != "-").map(String::from).collect::<std::collections::BTreeSet<_>>().into_iter().collect()
}

fn strip_body(s: &str) -> String { s.strip_prefix("body:").unwrap_or(s).to_string() }

fn rank_name(r: i64) -> String { crate::power::practice::rank_name(r) }

/// python str(v or "") for a request field.
fn sv(v: &Value) -> String { ascend::pys(v) }

/// python truthiness of a JSON value.
fn truthy(v: &Value) -> bool {
    match v {
        Value::Null => false,
        Value::Bool(b) => *b,
        Value::Number(n) => n.as_f64() != Some(0.0),
        Value::String(s) => !s.is_empty(),
        Value::Array(a) => !a.is_empty(),
        Value::Object(o) => !o.is_empty(),
    }
}

// ---------------------------------------------------------------- the world's words

fn campaign(root: &Path) -> Vec<(String, String)> { crate::core::records::state_map_text(&ascend::read(root, "CAMPAIGN.md")) }

/// The era row: the profile's lens id, then any era key in the genre text, then derived from the power tier.
pub fn era(root: &Path) -> &'static Value {
    let pf = crate::power::power::profile_of(root);
    let c = campaign(root);
    let cg = |k: &str| c.iter().find(|(x, _)| x == k).map(|(_, v)| v.clone()).unwrap_or_default();
    let text = crate::power::skillatoms::key(&format!("{} {}", cg("genre_lens"), cg("genre")));
    let eras = d()["eras"].as_array().unwrap();
    let keys = |e: &Value| e["keys"].as_array().into_iter().flatten().filter_map(|x| x.as_str()).map(String::from).collect::<Vec<_>>();
    let lens = g(&pf, "lens");
    if let Some(e) = eras.iter().find(|e| !lens.is_empty() && keys(e).contains(&lens)) {
        return e;
    }
    if let Some(e) = eras.iter().find(|e| keys(e).iter().any(|k| text.contains(k.as_str()))) {
        return e;
    }
    let want = d()["derived"][g(&pf, "power").as_str()].as_str().unwrap_or("mythic");
    eras.iter().find(|e| e["id"] == want).unwrap()
}

fn word(e: &Value, kind: &str) -> String {
    let w = g(e, kind);
    if w.is_empty() { g(e, "manual") } else { w }
}

// ---------------------------------------------------------------- the save

fn text(root: &Path) -> String { ascend::read(root, d()["file"].as_str().unwrap_or("LEARNING.md")) }

/// LEARNING.md learning-item rows (the latest row per item + n, first-seen order).
pub fn items(root: &Path) -> Vec<Value> {
    let mut out: Vec<Value> = vec![];
    for r in ascend::table_rows(&text(root), &["item", "n", "teaches"]) {
        let k = (g(&r, "item").to_lowercase(), g(&r, "n"));
        match out.iter_mut().find(|x| (g(x, "item").to_lowercase(), g(x, "n")) == k) {
            Some(x) => *x = r,
            None => out.push(r),
        }
    }
    out
}

pub fn inscriptions(root: &Path) -> Vec<Value> {
    ascend::table_rows(&text(root), &["on", "mark", "curse"]).into_iter().filter(|r| g(r, "state") == "active").collect()
}

pub(crate) fn carried(root: &Path) -> Vec<String> {
    if !crate::core::store::is_file(&root.join("CHARACTER.md")) {
        return vec![];
    }
    crate::items::charsheet::parse(root).items.iter().map(|it| it.item.to_lowercase()).collect()
}

/// The carried learning item's rows (n order).
pub fn mine(root: &Path, name: &str) -> Vec<Value> {
    let low = name.trim().to_lowercase();
    if low.is_empty() || !carried(root).contains(&low) {
        return vec![];
    }
    let mut v: Vec<Value> = items(root).into_iter().filter(|r| g(r, "item").to_lowercase() == low).collect();
    v.sort_by_key(|r| num(&g(r, "n")));
    v
}

fn key(r: &Value) -> String { format!("learn:{}#{}", slug(&g(r, "item")), g(r, "n")) }

fn row_op(vals: Value, m: Option<Value>) -> Value {
    let mut op = json!({"op": "row", "file": d()["file"], "values": vals, "why": WHY});
    match m {
        Some(m) => op["match"] = m,
        None => op["create"] = if op["values"].get("item").is_some() { d()["head"].clone() } else { d()["ihead"].clone() },
    }
    op
}

fn known(root: &Path) -> Vec<String> { crate::power::ladder::skills(root, "").into_iter().map(|s| s.skill).collect() }

fn realm_gate(root: &Path, gi: usize) -> i64 {
    let has = crate::power::power::profile_of(root)["ladder"].as_array().is_some_and(|a| !a.is_empty());
    if has { li("realm_need", gi) } else { 0 }
}

/// (name, about) of what a row teaches: the AI's, the Smith's hidden one (now revealed), or the code name.
fn name_of(root: &Path, r: &Value) -> (String, String) {
    let tc = g(r, "teaches");
    if !tc.is_empty() && tc != "?" {
        return (tc, String::new());
    }
    if let Some(s) = crate::power::smith::name_for(root, &key(r)) {
        if s["state"] == "hidden" || s["state"] == "shown" {
            let x = crate::power::smith::reveal(root, &key(r), "", "", 0);
            return (g(&x, "name"), g(&x, "about"));
        }
    }
    (crate::power::smith::template_name(&atoms(&g(r, "atoms"))), String::new())
}

/// The row's skill at rank 1: sheet row + skillfx define_g (atoms) with the grade's envelope floor.
fn learn(root: &Path, r: &Value) -> Value {
    let (nm, about) = name_of(root, r);
    let sid = crate::power::practice::normalize_skill(&nm, &[]).0;
    if known(root).contains(&sid) {
        return err(fill(&t("known"), &[("skill", nm)]));
    }
    let eff = if g(r, "effect").is_empty() || g(r, "effect") == "-" { fill(&t("desc"), &[("item", g(r, "item"))]) } else { g(r, "effect") };
    let dd = crate::power::skillfx::define_g(root, &nm, &json!({"effect": eff, "atoms": atoms(&g(r, "atoms"))}), 1, 1).to_value();
    if let Some(e) = dd["error"].as_str() {
        return err(e.to_string());
    }
    let fl = li("floor", gi(r));
    let mut dops = dd["ops"].as_array().cloned().unwrap_or_default();
    for o in dops.iter_mut() {
        if fl > 0 && o["file"] == crate::power::skillfx::file() && o["values"].get("atoms").is_some() {
            let cur = num(&g(&o["values"], "floor"));
            o["values"]["floor"] = json!(fl.max(cur).to_string());
        }
    }
    let mut ops: Vec<Value> = crate::power::practice::sheet_ops(&crate::power::practice::read(root, "CHARACTER.md"), &nm, &sid, None, 1, false)
        .iter().map(|o| o.to_value()).collect();
    for o in ops.iter_mut() {
        if o["values"].get("desc").is_some() {
            o["values"]["desc"] = json!(fill(&t("desc"), &[("item", g(r, "item"))]));
        }
    }
    ops.extend(dops);
    json!({"ops": ops, "name": nm, "about": about})
}

fn learned_note(name: &str, item: &str, about: &str) -> String {
    fill(&t("learned"), &[("skill", name.into()), ("rank", rank_name(1)), ("item", item.into()),
        ("about", if about.is_empty() { String::new() } else { format!(" ({about})") }), ("fx", t("fx_learn"))])
}

// ---------------------------------------------------------------- a new learning item (loot::add hook)

fn teaches(l: &Value) -> Vec<Value> {
    match &l["teaches"] {
        Value::Object(_) => vec![l["teaches"].clone()],
        Value::Array(a) => a.iter().filter(|x| x.is_object()).cloned().collect(),
        _ => vec![],
    }
}

/// loot::add's hook for a prop with a `learn` block -> {rarity, kind (CHARACTER item kind), ops, note} or {error}.
pub fn on_loot(root: &Path, name: &str, prop: &Value) -> Value {
    let l = if prop["learn"].is_object() { prop["learn"].clone() } else { json!({}) };
    let kind = sv(&l["kind"]).trim().to_lowercase();
    if !d()["kinds"].as_array().unwrap().iter().any(|k| k == kind.as_str()) {
        return err(t("bad_kind"));
    }
    let e = era(root);
    if kind == "instant" && g(e, "instant").is_empty() {
        return err(fill(&t("no_instant"), &[("manual", g(e, "manual"))]));
    }
    if kind == "memory" && g(e, "memory").is_empty() {
        return err(t("no_memory"));
    }
    let mut rarity = sv(&prop["rarity"]).trim().to_lowercase();
    if !RAR.contains(&rarity.as_str()) {
        rarity = RAR[0].into();
    }
    let (mut tier, mut cnt) = (String::new(), 0usize);
    if kind == "inheritance" {
        tier = crate::power::rewards::current_tier(root);
        if tier.is_empty() {
            return err(t("no_deed"));
        }
        let x = &d()["inherit"][tier.as_str()];
        cnt = x[0].as_u64().unwrap_or(1) as usize;
        rarity = x[1].as_str().unwrap_or("common").to_string();
    }
    let gix = RAR.iter().position(|x| *x == rarity).unwrap_or(0);
    if kind != "inheritance" {
        cnt = if kind == "grimoire" { li("teach_max", gix) as usize } else { 1 };
    }
    let kn = known(root);
    let mut ents: Vec<(String, Vec<String>, String)> = vec![];
    if kind == "memory" {
        let txt = clean(&l["memory"], ci("effect_max") as usize);
        if txt.is_empty() {
            return err(t("no_memtext"));
        }
        ents.push(("-".into(), vec![], txt));
    } else {
        for tt in teaches(&l).into_iter().take(cnt) {
            let a = match &tt["atoms"] {
                Value::String(s) => json!(s.split(',').collect::<Vec<_>>()),
                Value::Array(x) => json!(x),
                _ => json!([]),
            };
            let at: Vec<String> = crate::power::skillatoms::validate(&a)["atoms"].as_array().into_iter().flatten()
                .filter_map(|x| x.as_str()).map(String::from).collect();
            if at.is_empty() {
                continue;
            }
            let nm = clean(&tt["name"], ci("name_max") as usize);
            if !nm.is_empty() && kn.contains(&crate::power::practice::normalize_skill(&nm, &[]).0) {
                return err(fill(&t("known"), &[("skill", nm)]));
            }
            let at: Vec<String> = at.into_iter().collect::<std::collections::BTreeSet<_>>().into_iter().collect();
            let eff = clean(&tt["effect"], ci("effect_max") as usize);
            ents.push((if nm.is_empty() { "?".into() } else { nm }, at, if eff.is_empty() { "-".into() } else { eff }));
        }
    }
    if ents.is_empty() {
        return err(fill(&t("no_teach"), &[("name", name.into())]));
    }
    let form = if kind == "memory" { "install".to_string() } else if kind == "instant" { g(e, "form") } else { "study".into() };
    let (mut unl, mut owner, mut line) = ("-".to_string(), String::new(), String::new());
    if kind == "manual" { // a manual whose atoms ARE a predicted node of an owned skill opens that node
        let k = crate::power::skillatoms::kind_key(&ents[0].1);
        for o in crate::power::evomap::map(root)["owned"].as_array().into_iter().flatten() {
            let hit = o["next"].as_array().into_iter().flatten().any(|n| n["kind_key"] == k.as_str());
            if hit && unl == "-" {
                unl = k.clone();
                owner = g(o, "name");
                line = crate::power::skillatoms::kind_line(&ents[0].1);
            }
        }
    }
    let mut rows: Vec<Value> = vec![];
    for (i, (nm, at, eff)) in ents.iter().enumerate() {
        let kk = crate::power::skillatoms::kind_key(at);
        rows.push(json!({"item": name, "n": (i + 1).to_string(), "kind": kind, "form": form, "grade": rarity, "teaches": nm,
            "atoms": if kk.is_empty() { "-".to_string() } else { kk }, "effect": eff,
            "rank": (if kind == "grimoire" || kind == "inheritance" { li("grimoire_rank", gix) } else { 1 }).to_string(),
            "unlocks": if i == 0 { unl.clone() } else { "-".into() }, "sessions": "0",
            "need": (if form == "study" { li("need", gix) } else { 0 }).to_string(), "state": "sealed"}));
    }
    let mut extra_ops: Vec<Value> = vec![];
    let mut extra = String::new();
    if kind == "inheritance" { // the master's first technique passes to the hero at once
        let got = learn(root, &rows[0]);
        if got.get("error").is_some() {
            return got;
        }
        extra_ops.extend(got["ops"].as_array().cloned().unwrap_or_default());
        rows[0]["teaches"] = got["name"].clone();
        rows[0]["state"] = json!("learned");
        extra = format!(" {} {}", fill(&t("inherit"), &[("word", word(e, &kind)), ("tier", tier.clone()), ("n", rows.len().to_string()),
            ("grade", rarity.clone())]), learned_note(&g(&got, "name"), name, &g(&got, "about")));
    }
    let mut ops: Vec<Value> = rows.iter().map(|r| row_op(r.clone(), None)).collect();
    ops.extend(extra_ops);
    let (cls, gw) = (d()["ware"][gix][0].as_str().unwrap_or("").to_string(), d()["ware"][gix][1].as_u64().unwrap_or(0) as usize);
    let note = if unl != "-" {
        fill(&t("added_unlock"), &[("word", word(e, &kind)), ("grade", rarity.clone()), ("owner", owner), ("line", line)])
    } else if kind == "memory" {
        fill(&t("added_memory"), &[("word", word(e, &kind)), ("grade", rarity.clone())])
    } else {
        let what: Vec<String> = rows.iter().map(|r| {
            let tc = g(r, "teaches");
            format!("{} ({})", if tc == "?" { t("unread") } else { tc }, crate::power::skillatoms::kind_line(&atoms(&g(r, "atoms"))))
        }).collect();
        fill(&t("added"), &[("word", word(e, &kind)), ("grade", rarity.clone()), ("what", what.join(", ")), ("cls", cls),
            ("g", GRADES[gw].into())])
    };
    let ck = if form == "consume" { "consumable" } else if form == "install" { "trinket" } else { "misc" };
    json!({"rarity": rarity, "kind": ck, "ops": ops, "note": note + &extra})
}

// ---------------------------------------------------------------- study / install / remove / inscribe

fn roll(what: &str, cap: i64, target: i64, seed: u32, cursor: u32) -> Value {
    crate::core::pipeline::roll_checks(&json!({"checks": [{"actor": "hero", "action": what, "stakes": "learning", "capability": cap,
        "situational": 0, "target": target, "opposed_by": "", "opp_capability": 0, "opp_situational": 0}]}), seed, cursor)
        .into_iter().next().unwrap_or(Value::Null)
}

fn pick(rows: &[Value], which: &Value) -> Option<Value> {
    let w = sv(which).trim().to_lowercase();
    if !w.is_empty() {
        return rows.iter().find(|r| g(r, "teaches").to_lowercase() == w || g(r, "n") == w).cloned();
    }
    rows.iter().find(|r| g(r, "state") != "learned").cloned()
}

/// python ascend._hurt: a vital loss of pct of max (rounded up), never below 1 left. -> (ops, track, loss).
fn hurt(root: &Path, pct: i64) -> (Vec<Value>, String, i64) {
    let tr = ascend::tracks(root, &crate::power::power::profile_of(root));
    let Some(v) = tr.iter().find(|x| x.0 == "vital") else { return (vec![], "health".into(), 0) };
    let loss = ((v.3 * pct + 99) / 100).min(v.2 - 1).max(0);
    let ops = if loss > 0 { vec![json!({"op": "stat", "key": v.1, "delta": -loss, "why": "tribulation (ascend, code)"})] } else { vec![] };
    (ops, v.1.clone(), loss)
}

fn mind_cap(root: &Path) -> i64 {
    let a = ascend::attrs(root, &crate::power::power::profile_of(root));
    crate::power::skillatoms::capability(a["mind"].as_i64().unwrap_or(0), a["spirit"].as_i64().unwrap_or(0))
}

fn not_item(c: &Value) -> Value { err(fill(&t("not_item"), &[("name", clean(&c["item"], 60))])) }

fn realm_err(root: &Path, r: &Value) -> Option<Value> {
    let need = realm_gate(root, gi(r));
    let have = ascend::realm(root);
    (need > have).then(|| err(fill(&t("realm"), &[("name", g(r, "item")), ("grade", g(r, "grade")), ("realm", need.to_string()),
        ("have", have.to_string())])))
}

pub fn study(root: &Path, c: &Value, cursor: Option<u32>, seed: Option<u32>, level: Option<&str>) -> Value {
    let rows = mine(root, &sv(&c["item"]));
    if rows.is_empty() {
        return not_item(c);
    }
    if g(&rows[0], "form") == "install" {
        return err(fill(&t("install_it"), &[("name", g(&rows[0], "item"))]));
    }
    let kg = crate::items::loot::karma_gate(root, &g(&rows[0], "item")); // karma.md gates (a holy sutra, a demonic grimoire)
    if !kg.is_empty() {
        return err(kg);
    }
    let r = match pick(&rows, &c["skill"]) {
        Some(r) if g(&r, "state") != "learned" => r,
        _ => return err(fill(&t("done_all"), &[("name", g(&rows[0], "item"))])),
    };
    if let Some(e) = realm_err(root, &r) {
        return e;
    }
    let item = g(&r, "item");
    let m = json!({"item": item, "n": g(&r, "n")});
    if g(&r, "form") == "consume" { // a skill book / rune: learned at once, spent
        let got = learn(root, &r);
        if got.get("error").is_some() {
            return got;
        }
        let note = format!("{} {}", learned_note(&g(&got, "name"), &item, &g(&got, "about")), fill(&t("used_up"), &[("item", item.clone())]));
        let mut ops = vec![json!({"op": "item", "name": item, "qty": -1, "why": WHY})];
        ops.extend(got["ops"].as_array().cloned().unwrap_or_default());
        ops.push(row_op(json!({"teaches": got["name"], "state": "learned"}), Some(m)));
        return json!({"ops": ops, "note": note, "fx": [{"event": "level_up", "archetype": "Learned", "rank": got["name"]}]});
    }
    let lv = level.unwrap_or_else(|| crate::world::difficulty::read(root));
    let cal = crate::core::clock::calendar(root);
    let dur = sv(&c["duration"]).trim().to_string();
    let want = if dur.is_empty() { None } else { crate::core::clock::parse_duration(&dur, &cal) };
    // live 12-16: no duration = the time this turn already passed (engine "spent"); python learning.study
    let spent = if want.is_none() { c["spent"].as_i64().filter(|x| *x > 0).unwrap_or(0) } else { 0 };
    if want.is_none() && spent == 0 {
        return err(t("no_duration"));
    }
    let sm = ci("session_minutes");
    if want.unwrap_or(spent) < sm {
        return err(fill(&t("short"), &[("mins", sm.to_string())]));
    }
    let (minutes, stopped, whys, mut ops): (i64, bool, Vec<String>, Vec<Value>) = if spent > 0 {
        // the turn's clock already moved and ticked the needs: count its sessions, pass nothing again
        ((spent / sm).min(ci("max_sessions")) * sm, false, vec![], vec![])
    } else {
        let t0 = crate::core::clock::now(root);
        let res = match crate::core::clock::pass_time(root, &((want.unwrap_or(0) / sm).min(ci("max_sessions")) * sm).to_string(), "timeskip") {
            Ok(p) => p,
            Err(e) => return err(e),
        };
        let t1 = t0 + res.minutes;
        crate::world::needs::tick(root, t0, t1);
        let ops = crate::world::needs::effects(root, Some(lv), Some((t0, t1)))["ops"].as_array().cloned().unwrap_or_default();
        (res.minutes, res.stopped, res.due.iter().map(|e| e.4.clone()).collect(), ops)
    };
    let (seed, cursor) = ascend::seed_cursor(root, seed, cursor);
    let cap = mind_cap(root);
    let tg = crate::world::difficulty::adjust_target(li("target", gi(&r)), lv);
    let (mut rolls, mut cc, mut prog, mut said) = (vec![], cursor, 0, vec![]);
    for _ in 0..minutes / sm {
        let o = roll("comprehension", cap, tg, seed, cc);
        prog += d()["progress"][g(&o, "degree").as_str()].as_i64().unwrap_or(0);
        said.push(fill(&t("session"), &[("total", o["total"].to_string()), ("target", tg.to_string()), ("degree", g(&o, "degree"))]));
        rolls.push(json!([cc, o, cc + 2]));
        cc += 2;
    }
    let need = num(&g(&r, "need"));
    let have = need.min(num(&g(&r, "sessions")) + prog);
    let spent = crate::core::clock::span_text(minutes, &cal);
    let mut note = fill(&t("study"), &[("item", item.clone()), ("spent", spent.clone()), ("n", rolls.len().to_string()),
        ("rolls", if said.is_empty() { "-".into() } else { said.join("; ") }), ("have", have.to_string()), ("need", need.to_string())]);
    if stopped {
        let w = whys;
        let why = if w.is_empty() { "a timed event".to_string() } else { w.join("; ") };
        note += &format!(" {}", fill(&t("interrupted"), &[("item", item.clone()), ("spent", spent), ("why", why)]));
    }
    let mut vals = json!({"sessions": have.to_string(), "state": "studying"});
    let mut fx = vec![];
    let unl = g(&r, "unlocks");
    if have >= need && !unl.is_empty() && unl != "-" {
        vals["state"] = json!("learned");
        let ua = atoms(&unl);
        note += &format!(" {}", fill(&t("unlocked"), &[("item", item.clone()), ("owner", owner_of(root, &unl)),
            ("line", crate::power::skillatoms::kind_line(&ua)), ("atoms", ua.join(", ")), ("fx", t("fx_learn"))]));
        fx.push(json!({"event": "level_up", "archetype": "Studied", "rank": item}));
    } else if have >= need {
        let got = learn(root, &r);
        if got.get("error").is_some() {
            return got;
        }
        ops.extend(got["ops"].as_array().cloned().unwrap_or_default());
        vals["state"] = json!("learned");
        vals["teaches"] = got["name"].clone();
        note += &format!(" {}", learned_note(&g(&got, "name"), &item, &g(&got, "about")));
        fx.push(json!({"event": "level_up", "archetype": "Learned", "rank": got["name"]}));
    }
    ops.push(row_op(vals, Some(m)));
    json!({"ops": ops, "note": note, "rolls": rolls, "cursor": cc, "fx": fx})
}

fn owner_of(root: &Path, key: &str) -> String {
    crate::power::evomap::map(root)["owned"].as_array().into_iter().flatten()
        .find(|o| o["next"].as_array().into_iter().flatten().any(|n| n["kind_key"] == key))
        .map_or("?".into(), |o| g(o, "name"))
}

fn slots(root: &Path) -> (i64, i64) {
    let mut seen: Vec<String> = vec![];
    for r in items(root) {
        let k = g(&r, "item").to_lowercase();
        if g(&r, "state") == "installed" && !seen.contains(&k) { seen.push(k); }
    }
    (seen.len() as i64, ci("chip_slots") + ascend::realm(root))
}

fn what(r: &Value) -> String {
    if g(r, "kind") == "memory" {
        return "a memory".into();
    }
    let tc = g(r, "teaches");
    format!("{} at {}", if tc.is_empty() || tc == "?" { t("unread") } else { tc }, rank_name(num(&g(r, "rank"))))
}

pub fn install(root: &Path, c: &Value, cursor: Option<u32>, seed: Option<u32>, level: Option<&str>) -> Value {
    let rows = mine(root, &sv(&c["item"]));
    if rows.is_empty() {
        return not_item(c);
    }
    let mut r = rows[0].clone();
    if g(&r, "form") != "install" {
        return err(fill(&t("study_it"), &[("name", g(&r, "item"))]));
    }
    if g(&r, "state") == "installed" {
        return err(fill(&t("installed"), &[("name", g(&r, "item"))]));
    }
    let e = era(root); // full-4: an era with no chips installs none, whatever the item row says (the GM's word too)
    if g(e, "instant").is_empty() && g(e, "memory").is_empty() {
        return err(fill(&t("no_instant"), &[("manual", g(e, "manual"))]));
    }
    let kg = crate::items::loot::karma_gate(root, &g(&r, "item")); // karma.md gates
    if !kg.is_empty() {
        return err(kg);
    }
    if let Some(e) = realm_err(root, &r) {
        return e;
    }
    let (used, mx) = slots(root);
    if used >= mx {
        return err(fill(&t("slots"), &[("used", used.to_string()), ("max", mx.to_string())]));
    }
    let lv = level.unwrap_or_else(|| crate::world::difficulty::read(root));
    let (seed, cursor) = ascend::seed_cursor(root, seed, cursor);
    let tg = crate::world::difficulty::adjust_target(li("glitch_target", gi(&r)), lv);
    let a = ascend::attrs(root, &crate::power::power::profile_of(root));
    let o = roll("install", ascend::cap(&a, "vigor", "spirit"), tg, seed, cursor);
    let mut ops = vec![];
    let mut vals = json!({"state": "installed", "sessions": "1"});
    let rl = if o["degree"] == "failure" || o["degree"] == "complication" {
        let (h, vital, loss) = hurt(root, ci("glitch_vital_pct"));
        ops.extend(h);
        fill(&t("glitch"), &[("vital", vital), ("loss", loss.to_string())])
    } else { t("clean") };
    if g(&r, "kind") == "memory" && g(&r, "sessions") == "0" { // the memory joins what the hero knows (knows-scoped)
        ops.push(json!({"op": "row", "file": "KNOWLEDGE.md", "why": WHY, "values": {"owner": "@protagonist", "status": "known",
            "class": "character-known", "content": fill(&t("memory_row"), &[("item", g(&r, "item")), ("text", g(&r, "effect"))]),
            "source": g(&r, "item")}}));
    } else if g(&r, "kind") != "memory" && g(&r, "teaches") == "?" {
        let (nm, _) = name_of(root, &r);
        vals["teaches"] = json!(nm);
        r["teaches"] = json!(nm);
    }
    ops.push(row_op(vals, Some(json!({"item": g(&r, "item"), "n": g(&r, "n")}))));
    json!({"ops": ops, "rolls": [[cursor, o, cursor + 2]], "cursor": cursor + 2,
           "note": format!("{} {}", fill(&t("install"), &[("item", g(&r, "item")), ("used", (used + 1).to_string()), ("max", mx.to_string()),
               ("what", what(&r)), ("roll", rl)]), t("fx_install")),
           "fx": [{"event": "item_get", "name": g(&r, "item"), "rarity": g(&r, "grade")}]})
}

pub fn remove(root: &Path, c: &Value) -> Value {
    let pick = [&c["item"], &c["mark"], &c["place"]].into_iter().find(|v| truthy(v)).cloned().unwrap_or(Value::Null);
    let name = clean(&pick, 60);
    let rows = mine(root, &name);
    if !rows.is_empty() && g(&rows[0], "form") == "install" {
        let r = &rows[0];
        if g(r, "state") != "installed" {
            return err(fill(&t("not_installed"), &[("name", g(r, "item"))]));
        }
        return json!({"ops": [row_op(json!({"state": "sealed"}), Some(json!({"item": g(r, "item"), "n": g(r, "n")})))],
                      "note": fill(&t("uninstall"), &[("item", g(r, "item")), ("what", what(r))])});
    }
    let low = name.to_lowercase();
    let Some(m) = inscriptions(root).into_iter().find(|x| g(x, "kind") == "mark" && {
        let on = g(x, "on").to_lowercase();
        low == g(x, "name").to_lowercase() || low == on || low == strip_body(&on)
    }) else { return err(fill(&t("no_mark"), &[("name", name)])) };
    let cu = g(&m, "curse");
    if !cu.is_empty() && cu != "-" && c["broken"] != true {
        return err(fill(&t("cursed"), &[("name", g(&m, "name")), ("breaks", cu)]));
    }
    let (mut ops, vital, loss) = hurt(root, ci("remove_vital_pct"));
    ops.push(row_op(json!({"state": "removed"}), Some(json!({"on": g(&m, "on"), "state": "active"}))));
    json!({"ops": ops, "note": fill(&t("unmark"), &[("name", g(&m, "name")), ("place", strip_body(&g(&m, "on"))), ("vital", vital),
        ("loss", loss.to_string())])})
}

/// [(lower, name, qty, item|res)]: CHARACTER items + STATE resources (first wins). Python ascend._carried.
fn have_all(root: &Path) -> Vec<(String, String, i64, &'static str)> {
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

/// {ops} spending the offered materials, or {error}: at least `need` units.
fn spend(root: &Path, mats: &Value, need: i64) -> Value {
    if need <= 0 {
        return json!({"ops": []});
    }
    let have = have_all(root);
    let (mut want, mut units): (Vec<(String, i64)>, i64) = (vec![], 0);
    for x in mats.as_array().into_iter().flatten() {
        let (nm, q) = match x {
            Value::String(s) => (s.clone(), 1),
            Value::Object(_) => (sv(&x["name"]), x.get("qty").map_or(Some(1), |q| q.as_i64()).filter(|q| *q > 0).unwrap_or(1)),
            _ => (String::new(), 0),
        };
        let k = nm.trim().to_lowercase();
        if !k.is_empty() {
            match want.iter_mut().find(|w| w.0 == k) { Some(w) => w.1 += q, None => want.push((k, q)) }
            units += q;
        }
    }
    if units < need {
        return err(fill(&t("materials"), &[("n", need.to_string())]));
    }
    let mut ops = vec![];
    for (nm, q) in want {
        match have.iter().find(|h| h.0 == nm) {
            Some(h) if h.2 >= q => ops.push(if h.3 == "item" { json!({"op": "item", "name": h.1, "qty": -q, "why": WHY}) }
                                            else { json!({"op": "stat", "key": h.1, "delta": -q, "why": WHY}) }),
            Some(h) => return err(fill(&t("bad_res"), &[("name", h.1.clone()), ("qty", q.to_string())])),
            None => return err(fill(&t("bad_res"), &[("name", nm), ("qty", q.to_string())])),
        }
    }
    json!({"ops": ops})
}

/// A rune on carried loot (rarity caps the rank, LOOT-01; one per item), or a MARK on the body (marks_max).
pub fn inscribe(root: &Path, c: &Value) -> Value {
    let place = clean(&c["place"], 40);
    let body = !place.is_empty() || sv(&c["item"]).trim().to_lowercase() == "body";
    let sk = clean(&c["skill"], 60);
    let k = if sk.is_empty() { None } else { Some(crate::power::skillfx::kind_of(root, &sk)) };
    if let Some(k) = &k {
        if g(k, "sid").is_empty() || k["atoms"].as_array().map_or(true, |a| a.is_empty()) || k["rank"].as_i64().unwrap_or(0) < 1 {
            return err(t("no_skill"));
        }
    }
    let (on, kind, need, mkind, group, breaks, name, rar);
    if body {
        if place.is_empty() {
            return err(t("no_place"));
        }
        if inscriptions(root).iter().filter(|x| g(x, "kind") == "mark").count() as i64 >= ci("marks_max") {
            return err(fill(&t("marks_full"), &[("max", ci("marks_max").to_string())]));
        }
        let mk = if c["mark"].is_object() { c["mark"].clone() } else { json!({}) };
        mkind = sv(&mk["kind"]).trim().to_lowercase();
        group = clean(&mk["group"], 60);
        let kinds: Vec<String> = d()["mark_kinds"].as_array().unwrap().iter().filter_map(|x| x.as_str()).map(String::from).collect();
        if truthy(&mk) && !kinds.contains(&mkind) {
            return err(fill(&t("bad_mark"), &[("kinds", kinds.join(", "))]));
        }
        if k.is_none() && group.is_empty() {
            return err(t("no_skill"));
        }
        let r0 = { let x = sv(&c["rarity"]); if x.is_empty() { "uncommon".to_string() } else { x } }.trim().to_lowercase();
        rar = if RAR.contains(&r0.as_str()) { r0 } else { "uncommon".into() };
        on = format!("body:{place}");
        kind = "mark";
        need = ci("mark_materials");
        let cu = match &c["curse"] {
            Value::Object(_) => c["curse"].clone(),
            Value::String(s) => json!({"breaks": s}),
            _ => json!({}),
        };
        breaks = clean(&cu["breaks"], 120);
        if truthy(&c["curse"]) && breaks.is_empty() {
            return err(t("no_breaks"));
        }
        let n0 = clean(&c["name"], 60);
        name = if n0.is_empty() { word(era(root), "mark") } else { n0 };
    } else {
        let Some((row, _it)) = crate::items::loot::find(root, &sv(&c["item"])) else {
            return err(fill(&t("no_gear"), &[("name", clean(&c["item"], 60))]));
        };
        rar = row.rarity.clone();
        let ri = RAR.iter().position(|x| *x == rar).unwrap_or(0);
        if li("rune_cap", ri) == 0 {
            return err(fill(&t("no_cap"), &[("name", row.item.clone()), ("rarity", rar)]));
        }
        if inscriptions(root).iter().any(|x| g(x, "on").to_lowercase() == row.item.to_lowercase()) {
            return err(fill(&t("taken"), &[("name", row.item.clone())]));
        }
        let Some(kk) = &k else { return err(t("no_skill")) };
        on = row.item.clone();
        kind = "rune";
        need = li("materials", ri);
        mkind = String::new();
        group = String::new();
        breaks = String::new();
        let n0 = clean(&c["name"], 60);
        name = if n0.is_empty() { format!("{} rune", g(kk, "name")) } else { n0 };
    }
    let sp = spend(root, &c["materials"], need);
    if sp.get("error").is_some() {
        return sp;
    }
    let ri = RAR.iter().position(|x| *x == rar).unwrap_or(0);
    let rank = k.as_ref().map_or(0, |k| k["rank"].as_i64().unwrap_or(0).min(li("rune_cap", ri)));
    let or_dash = |s: &str| if s.is_empty() { "-".to_string() } else { s.to_string() };
    let vals = json!({"on": on, "kind": kind, "name": name,
        "skill": k.as_ref().map_or("-".into(), |k| g(k, "name")),
        "atoms": k.as_ref().map_or("-".into(), |k| k["atoms"].as_array().into_iter().flatten().filter_map(|x| x.as_str()).collect::<Vec<_>>().join("+")),
        "rank": if k.is_some() { rank.to_string() } else { "-".into() }, "group": or_dash(&group), "mark": or_dash(&mkind),
        "curse": or_dash(&breaks), "state": "active"});
    let parts: Vec<String> = [k.as_ref().map_or(String::new(), |k| format!("{} at {}", g(k, "name"), rank_name(rank))),
        if group.is_empty() { String::new() } else { format!("{mkind} mark of {group}") },
        if breaks.is_empty() { String::new() } else { format!("cursed until {breaks}") }].into_iter().filter(|x| !x.is_empty()).collect();
    let mut ops = sp["ops"].as_array().cloned().unwrap_or_default();
    ops.push(row_op(vals, None));
    json!({"ops": ops, "note": format!("{} {}", fill(&t("inscribed"), &[("name", name.clone()), ("on", strip_body(&on)),
        ("what", parts.join(", "))]), t("fx_mark")), "fx": [{"event": "item_get", "name": name, "rarity": rar}]})
}

/// The engine's dispatch for study / install / remove / inscribe (rolls as [before, outcome, after]).
pub fn run(root: &Path, op: &str, c: &Value, cursor: Option<u32>) -> Value {
    match op {
        "study" => study(root, c, cursor, None, None),
        "install" => install(root, c, cursor, None, None),
        "remove" => remove(root, c),
        _ => inscribe(root, c),
    }
}

// ---------------------------------------------------------------- reads: marks, CODE FACTS, Smith, evolution map

/// THE APPEARANCE CONTRACT: the hero's active body marks, oldest first: [{name, place, kind (gang|sect|noble|holy|
/// guild|clan|crew|order|brand|''), group ('' = none), skill ('' = none), rank (0 = none), cursed}]. Twin: marks.
pub fn marks(root: &Path) -> Vec<Value> {
    let nd = |s: String| if s == "-" { String::new() } else { s };
    inscriptions(root).iter().filter(|x| g(x, "kind") == "mark").map(|x| json!({"name": g(x, "name"),
        "place": strip_body(&g(x, "on")), "kind": nd(g(x, "mark")), "group": nd(g(x, "group")), "skill": nd(g(x, "skill")),
        "rank": num(&g(x, "rank")), "cursed": !g(x, "curse").is_empty() && g(x, "curse") != "-"})).collect()
}

pub fn facts_lines(root: &Path) -> String {
    if !crate::core::store::is_file(&root.join("CHARACTER.md")) {
        return String::new();
    }
    let e = era(root);
    let ws: Vec<String> = ["manual", "instant", "grimoire", "inheritance", "memory", "mark"].iter()
        .filter(|k| !g(e, k).is_empty()).map(|k| format!("{k} = {}", g(e, k))).collect();
    let pf = crate::power::power::profile_of(root);
    let pl: Vec<String> = pf["learning"].as_array().into_iter().flatten().filter_map(|x| x.as_str()).map(String::from).collect();
    let also = if pl.is_empty() { String::new() } else { format!(" (also: {})", pl.join(", ")) };
    let mut out = vec![fill(&t("facts_era"), &[("words", ws.join("; ") + &also)])];
    let car = carried(root);
    let cap = mind_cap(root);
    let lv = crate::world::difficulty::read(root);
    let (used, mx) = slots(root);
    let lr = crate::items::loot::loot_rows(root);
    let mut its = items(root);
    its.sort_by(|a, b| (g(a, "item").to_lowercase(), num(&g(a, "n"))).cmp(&(g(b, "item").to_lowercase(), num(&g(b, "n")))));
    for r in &its {
        if !car.contains(&g(r, "item").to_lowercase()) {
            continue;
        }
        let tc = g(r, "teaches");
        let nm = if tc.is_empty() || tc == "?" { t("unread") } else { tc };
        let unl = g(r, "unlocks");
        if g(r, "form") == "install" {
            let eb = lr.get(&g(r, "item").to_lowercase()).map(crate::items::loot::edge_bits).unwrap_or_default();
            let k = if g(r, "state") == "installed" { "facts_installed" } else { "facts_uninstalled" };
            out.push(fill(&t(k), &[("item", g(r, "item")), ("what", what(r)), ("used", used.to_string()), ("max", mx.to_string()),
                ("price", if eb.is_empty() { String::new() } else { format!("; {}", eb.join(", ")) })]));
        } else if g(r, "state") == "learned" && !unl.is_empty() && unl != "-" {
            let ua = atoms(&unl);
            out.push(fill(&t("facts_studied"), &[("item", g(r, "item")), ("line", crate::power::skillatoms::kind_line(&ua)), ("atoms", ua.join(", "))]));
        } else if g(r, "state") != "learned" && g(r, "form") == "study" {
            let rg = realm_gate(root, gi(r));
            let k = if g(r, "kind") == "grimoire" || g(r, "kind") == "inheritance" { "facts_grimoire" } else { "facts_study" };
            out.push(fill(&t(k), &[("item", g(r, "item")), ("grade", g(r, "grade")), ("word", word(e, &g(r, "kind"))),
                ("what", format!("{nm}:")), ("skill", nm.clone()), ("rank", rank_name((num(&g(r, "rank")) - 1).max(1))),
                ("rank1", rank_name(1)), ("have", g(r, "sessions")), ("need", g(r, "need")),
                ("target", crate::world::difficulty::adjust_target(li("target", gi(r)), lv).to_string()), ("cap", format!("{cap:+}")),
                ("mins", ci("session_minutes").to_string()),
                ("gate", if rg > ascend::realm(root) { fill(&t("facts_gate"), &[("realm", rg.to_string())]) } else { String::new() })]));
        }
    }
    for x in inscriptions(root) {
        if g(&x, "kind") == "rune" {
            out.push(fill(&t("facts_rune"), &[("on", g(&x, "on")), ("skill", g(&x, "skill")), ("rank", rank_name(num(&g(&x, "rank"))))]));
        } else {
            out.push(fill(&t("facts_mark"), &[("name", g(&x, "name")), ("place", strip_body(&g(&x, "on"))),
                ("group", if g(&x, "group") != "-" { format!(" ({} mark of {})", g(&x, "mark"), g(&x, "group")) } else { String::new() }),
                ("skill", if g(&x, "skill") != "-" { format!(", {} at {}", g(&x, "skill"), rank_name(num(&g(&x, "rank")))) } else { String::new() }),
                ("curse", if g(&x, "curse") != "-" { format!(", cursed until {}", g(&x, "curse")) } else { String::new() })]));
        }
    }
    out.join("\n")
}

/// skill-smith.md `learn` jobs: unnamed teachings of learning items not yet learned and not yet named.
pub fn smith_jobs(root: &Path) -> Vec<Value> {
    let have: Vec<String> = crate::power::smith::names(root).iter().map(|r| g(r, "key")).collect();
    items(root).iter().filter(|r| g(r, "teaches") == "?" && g(r, "state") != "learned" && g(r, "atoms") != "-" && !have.contains(&key(r)))
        .map(|r| json!({"kind": "learn", "key": key(r), "owner": g(r, "item"), "edge": "learn",
            "line": format!("{} ({} {}) teaches {}", g(r, "item"), g(r, "grade"), g(r, "kind"), crate::power::skillatoms::kind_line(&atoms(&g(r, "atoms"))))}))
        .collect()
}

/// evomap::map hook: a node a studied manual opened shows it; the carried grimoires' unlearned skills -> m["grimoire"].
pub fn decorate(root: &Path, m: &mut Value) {
    let rs = items(root);
    let done: Vec<(String, String)> = rs.iter().filter(|r| g(r, "state") == "learned" && !g(r, "unlocks").is_empty() && g(r, "unlocks") != "-")
        .map(|r| (g(r, "unlocks"), g(r, "item"))).collect();
    if let Some(os) = m["owned"].as_array_mut() {
        for o in os.iter_mut() {
            if let Some(ns) = o["next"].as_array_mut() {
                for n in ns.iter_mut() {
                    // python dict: the last studied item per node wins
                    if let Some((_, it)) = done.iter().rev().find(|(k, _)| n["kind_key"] == k.as_str()) {
                        n["unlock"] = json!(fill(&t("studied_unlock"), &[("item", it.clone())]));
                    }
                }
            }
        }
    }
    let car = carried(root);
    let gr: Vec<Value> = rs.iter().filter(|r| (g(r, "kind") == "grimoire" || g(r, "kind") == "inheritance") && g(r, "state") != "learned"
        && car.contains(&g(r, "item").to_lowercase())).map(|r| {
            let tc = g(r, "teaches");
            json!({"item": g(r, "item"), "skill": if tc.is_empty() || tc == "?" { t("unread") } else { tc },
                   "line": crate::power::skillatoms::kind_line(&atoms(&g(r, "atoms"))), "rank": rank_name((num(&g(r, "rank")) - 1).max(1))})
        }).collect();
    if !gr.is_empty() {
        m["grimoire"] = json!(gr);
    }
}

/// The Grimoire tab's "in your grimoire" section (evomap::rows style).
pub fn grimoire_rows(m: &Value) -> Vec<Value> {
    let Some(gr) = m["grimoire"].as_array().filter(|a| !a.is_empty()) else { return vec![] };
    let r = |t: String, s: &str| json!({"t": t, "s": s, "k": "", "o": -1});
    let mut out = vec![r(String::new(), "blank"), r(t("grimoire_head"), "head")];
    for x in gr {
        out.push(r(fill(&t("grimoire_row"), &[("skill", g(x, "skill")), ("line", g(x, "line"))]), "seen"));
        out.push(r(fill(&t("grimoire_sub"), &[("item", g(x, "item")), ("rank", g(x, "rank"))]), "unlock"));
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::core::records::{self, J};

    fn call(root: &Path, f: &str, a: &Value) -> Value {
        match f {
            "era" => era(root)["id"].clone(),
            "steps" => {
                let mut out = vec![];
                for s in a["steps"].as_array().unwrap() {
                    let x = &s["args"];
                    let cur = Some(x["cursor"].as_u64().unwrap_or(0) as u32);
                    let r = match s["fn"].as_str().unwrap() {
                        "loot" => crate::items::loot::add(root, x),
                        "study" => study(root, x, cur, Some(1), Some("fair")),
                        "install" => install(root, x, cur, Some(1), Some("fair")),
                        "remove" => remove(root, x),
                        "inscribe" => inscribe(root, x),
                        "use" => crate::items::loot::use_item(root, x["name"].as_str().unwrap()),
                        "facts" => json!(facts_lines(root)),
                        "marks" => json!(marks(root)),
                        "evomap" => {
                            let m = crate::power::evomap::map(root);
                            let rows: Vec<Value> = crate::power::evomap::rows(&m).into_iter().map(|r| r["t"].clone()).collect();
                            json!({"grimoire": m.get("grimoire").cloned().unwrap_or(json!([])), "rows": rows[rows.len().saturating_sub(4)..]})
                        }
                        f => panic!("{f}"),
                    };
                    let ops: Vec<J> = r["ops"].as_array().map(|v| v.iter().map(J::from).collect()).unwrap_or_default();
                    if !ops.is_empty() {
                        let rep = records::apply(root, &ops, &json!({})).unwrap();
                        assert!(rep.rejected.is_empty(), "{:?}", rep.rejected);
                    }
                    out.push(r);
                }
                let mut files = serde_json::Map::new();
                for f in ["LEARNING.md", "CHARACTER.md"] {
                    if crate::core::store::is_file(&root.join(f)) {
                        files.insert(f.into(), json!(crate::core::store::read_to_string(&root.join(f)).unwrap()));
                    }
                }
                out.push(Value::Object(files));
                json!(out)
            }
            _ => panic!("{f}"),
        }
    }

    #[test]
    fn learning_vectors() {
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/learning_vectors.json")).unwrap();
        crate::power::ascend::tests::run_vectors(&v, "learning", &call);
    }

    #[test]
    fn learning_rules() {
        assert_eq!(slug("Jade Slip of the  North!"), "jade-slip-of-the-north");
        assert_eq!(clean(&json!("  a |  b "), 60), "a / b");
        assert_eq!(d()["eras"].as_array().unwrap().len(), 6);
    }
}
