//! BODY / MUTATIONS (docs/features/body-mutations.md; power-system.md step 6). Twin: python rpgtui/power/mutations.py; both
//! read python/rpgtui/data/mutations.json, pinned by data/mutations_vectors.json.
//! The AI picks a catalogue part, a source and a tier and proposes the price ({op: mutate, part, name, source, tier, gift,
//! drawback, visibility, look, skill?, species?}); code gates the source, caps active rows at 1 + realm, refuses a
//! drawback below the tier floor, clamps the gift, sets the cure tier and raises the instability meter (0..120).
//! Crossing 100 rolls one seeded crisis (2d6 on the dice stream), then the meter drops to 70 (+ the overflow). At 120
//! every check carries -1 until stabilised. Drawbacks always bite (loot::check_bonus, outside the +3 cap); visible
//! parts are appearance signals; the look words grow the LPC sprite (lpc_look::hero_row).
use crate::power::ascend::{g, pys, read, table_rows};
use crate::items::loot::{mods_cell, parse_mods};
use serde_json::{json, Value};
use std::path::Path;
use std::sync::{Mutex, OnceLock};

fn d() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/mutations.json")).expect("mutations.json"))
}
fn t(k: &str) -> String { d()["text"][k].as_str().unwrap_or("").to_string() }
fn ci(k: &str) -> i64 { d()[k].as_i64().unwrap_or(0) }
fn fill(s: &str, v: &[(&str, String)]) -> String { crate::power::ascend::fill(s, v) }
fn strs(v: &Value) -> Vec<String> { v.as_array().into_iter().flatten().filter_map(|x| x.as_str().map(String::from)).collect() }
fn file() -> &'static str { d()["file"].as_str().unwrap_or("MUTATIONS.md") }
fn tiers() -> Vec<String> { strs(&d()["tiers"]) }
fn vis_list() -> Vec<String> { strs(&d()["vis"]) }
fn at(k: &str, i: i64) -> i64 { d()[k][i.max(0) as usize].as_i64().unwrap_or(0) }
fn part(id: &str) -> Option<&'static Value> { d()["parts"].as_array()?.iter().find(|p| p["id"] == id) }
fn ps(p: &Value, k: &str) -> String { p[k].as_str().unwrap_or("").to_string() }
const WHY: &str = "mutation (code)";

fn tn(s: &str) -> i64 {
    let ds: String = s.chars().filter(|c| c.is_ascii_digit()).take(12).collect();
    ds.parse().unwrap_or(0)
}
fn ti(tier: &str) -> i64 { tiers().iter().position(|x| x == tier).map_or(-1, |i| i as i64) }
/// python records._clean(v)[:n].strip() for a string, else "".
fn clean(v: &Value, n: usize) -> String {
    match v { Value::String(s) => crate::core::records::clean(s).chars().take(n).collect::<String>().trim().to_string(), _ => String::new() }
}
/// python loot._int(v): the first -?\d+ in str(v).
fn pint(v: &Value) -> i64 {
    let s = match v { Value::String(s) => s.clone(), Value::Number(n) => n.to_string(), Value::Null | Value::Bool(_) => String::new(), o => o.to_string() };
    let b = s.as_bytes();
    let Some(i) = b.iter().position(|c| c.is_ascii_digit()) else { return 0 };
    let j = b[i..].iter().position(|c| !c.is_ascii_digit()).map_or(b.len(), |k| i + k);
    let n: i64 = s[i..j].parse().unwrap_or(0);
    if i > 0 && b[i - 1] == b'-' { -n } else { n }
}

// ---------------------------------------------------------------- pure (the vectors)

/// Instability a new mutation adds: gain[tier] x source_pct / 100 (floored).
pub fn gain(tier: &str, source: &str) -> i64 {
    at("gain", ti(tier)) * d()["source_pct"].get(source).and_then(Value::as_i64).unwrap_or(100) / 100
}

/// minor | deep | permanent: pact / evolution are permanent; edge or an epic+ tier is deep; else minor.
pub fn cure_tier(tier: &str, source: &str) -> &'static str {
    let c = &d()["cure"];
    if strs(&c["permanent_sources"]).iter().any(|x| x == source) {
        return "permanent";
    }
    if strs(&c["deep_sources"]).iter().any(|x| x == source) || ti(tier) >= ti(c["deep_from"].as_str().unwrap_or("")) { "deep" } else { "minor" }
}

pub fn floor_for(tier: &str, source: &str) -> i64 {
    at("drawback_floor", ti(tier)) + d()["floor_plus"].get(source).and_then(Value::as_i64).unwrap_or(0)
}

/// A gift / drawback proposal ('stealth-1, persuasion-1; price words' or {stats: {k: n}, text}) -> ([(skill id, n signed
/// by `sign`)] in the given order, first max_mods, a repeated id keeps the first; price text).
pub fn mods(v: &Value, sign: i64) -> (Vec<(String, i64)>, String) {
    let (raw, text): (Vec<(String, i64)>, Value) = match v {
        Value::Object(o) => (o.get("stats").and_then(Value::as_object).map_or(vec![], |s| s.iter().map(|(k, x)| (k.clone(), pint(x))).collect()),
                             o.get("text").cloned().unwrap_or(Value::Null)),
        Value::String(s) => { let (m, _, tx) = parse_mods(s); (m, Value::String(tx)) }
        _ => (vec![], Value::Null),
    };
    let mut out: Vec<(String, i64)> = vec![];
    for (k, n) in raw {
        let sid = crate::power::practice::normalize_skill(&k, &[]).0;
        if !sid.is_empty() && n != 0 && !out.iter().any(|x| x.0 == sid) {
            out.push((sid, n.abs() * sign));
        }
    }
    out.truncate(ci("max_mods") as usize);
    (out, clean(&text, 80))
}

/// A drawback's weight: each -n counts n, price words count 1.
pub fn weight(ms: &[(String, i64)], text: &str) -> i64 { ms.iter().map(|x| x.1.abs()).sum::<i64>() + !text.is_empty() as i64 }

/// '+1 intimidation, -1 stealth: price words' ('-' = nothing).
pub fn say(cell: &str) -> String {
    let (ms, _, text) = parse_mods(cell);
    let s = ms.iter().map(|(k, n)| format!("{n:+} {k}")).collect::<Vec<_>>().join(", ");
    let out = s.clone() + if !s.is_empty() && !text.is_empty() { ": " } else { "" } + &text;
    if out.is_empty() { "-".into() } else { out }
}

/// The meter now: below decay_below it falls 1 per decay_every turns since it last changed (never below 0).
pub fn current(stored: i64, last: i64, now: i64) -> i64 {
    if stored < ci("decay_below") { (stored - (now - last).max(0) / ci("decay_every").max(1)).max(0) } else { stored }
}

pub fn band(n: i64) -> String {
    d()["bands"].as_array().into_iter().flatten().filter(|b| n >= b[0].as_i64().unwrap_or(0))
        .last().and_then(|b| b[1].as_str()).unwrap_or("").to_string()
}

/// good | defect | control from the crisis 2d6 total.
pub fn crisis_kind(total: i64) -> &'static str {
    if total >= ci("crisis_good_at") { "good" } else if total <= ci("crisis_control_at_most") { "control" } else { "defect" }
}

/// The meter after a gain to `raw`: a crossing drops it to crisis_after + the overflow; capped at max.
pub fn after(raw: i64, crossed: bool) -> i64 {
    ci("max").min(if crossed { ci("crisis_after") + raw - ci("crisis_at") } else { raw })
}

/// A crisis' good twist: the largest -n of a drawback cell 1 smaller (a 0 drops; weight stays >= 1).
pub fn ease(cell: &str) -> String {
    let (mut ms, _, text) = parse_mods(cell);
    if ms.is_empty() {
        return cell.to_string();
    }
    let mut i = 0;
    for j in 1..ms.len() {
        if ms[j].1.abs() > ms[i].1.abs() { i = j; }
    }
    ms[i].1 += 1;
    let ms: Vec<(String, i64)> = ms.into_iter().filter(|m| m.1 != 0).collect();
    mods_cell(&ms, "", &text, 0)
}

// ---------------------------------------------------------------- the save

pub fn rows(root: &Path) -> Vec<Value> { table_rows(&read(root, file()), &["id", "part", "status"]) }

pub fn active(root: &Path) -> Vec<Value> { rows(root).into_iter().filter(|r| r["status"] == "active").collect() }

/// The ## Instability field (python dict: the last row wins).
fn field(root: &Path, k: &str) -> String {
    table_rows(&read(root, file()), &["field", "value"]).into_iter().rev().find(|r| g(r, "field") == k).map(|r| g(&r, "value")).unwrap_or_default()
}

fn now_turn(root: &Path) -> i64 {
    if !crate::core::store::is_file(&root.join("STATE.md")) {
        return 0;
    }
    tn(&crate::core::validate::state_map(root).into_iter().find(|(k, _)| k == "last_turn").map(|x| x.1).unwrap_or_default())
}

pub fn instability(root: &Path) -> i64 { current(tn(&field(root, "instability")), tn(&field(root, "last_change_turn")), now_turn(root)) }

fn species(root: &Path) -> Option<Value> { table_rows(&read(root, file()), &["from", "to"]).pop() }

pub struct St { pub rows: Vec<Value>, pub n: i64, pub cap: i64, pub realm: i64, pub inst: i64, pub band: String, pub lost_until: i64, pub species: Option<Value> }

pub fn state(root: &Path) -> St {
    let (act, r) = (active(root), crate::power::ascend::realm(root));
    let inst = instability(root);
    St { n: act.len() as i64, rows: act, cap: 1 + r, realm: r, inst, band: band(inst), lost_until: tn(&field(root, "lost_control_until")), species: species(root) }
}

static DONE: Mutex<Vec<String>> = Mutex::new(Vec::new());   // "<root>|<turn>" that already ran a mutate op

fn once(root: &Path) -> String {
    let k = format!("{}|{}", root.display(), now_turn(root));
    let mut v = DONE.lock().unwrap_or_else(|p| p.into_inner());
    if v.contains(&k) {
        return t("once");
    }
    v.push(k);
    let n = v.len();
    if n > 16 { v.drain(..n - 16); }
    String::new()
}

#[cfg(test)]
fn clear_once() { DONE.lock().unwrap_or_else(|p| p.into_inner()).clear(); }

fn row_op(vals: Value, mtch: Option<Value>) -> Value {
    let mut op = json!({"op": "row", "file": file(), "values": vals, "why": WHY, "create": d()["head"]});
    if let Some(m) = mtch {
        op["match"] = m;
    }
    op
}

fn inst_ops(vals: &[(&str, String)]) -> Vec<Value> {
    vals.iter().map(|(k, v)| row_op(json!({"value": v}), Some(json!({"field": k})))).collect()
}

#[allow(clippy::too_many_arguments)]
fn new_row(rid: &str, part: &str, name: &str, tier: &str, source: &str, gift: &str, drawback: &str, vis: &str, cure: &str, look: &str, skill: &str) -> Value {
    row_op(json!({"id": rid, "part": part, "name": name, "tier": tier, "source": source, "gift": gift, "drawback": drawback,
                  "visibility": vis, "cure": cure, "look": look, "skill": skill, "status": "active"}), None)
}

fn edge_open(root: &Path) -> bool {
    crate::power::evomap::map(root)["owned"].as_array().into_iter().flatten()
        .any(|o| o["next"].as_array().into_iter().flatten().any(|n| n["edge"] == "mutate"))
}

fn free_part(src: &str, taken: &[String]) -> String {
    strs(&d()["defects"][src]).into_iter().find(|x| !taken.contains(x)).unwrap_or_default()
}

struct Crisis { ops: Vec<Value>, what: String, total: i64, rolls: Value, cursor: u32 }

/// The seeded crisis roll; act = the active rows before this op, taken = their parts + the new one (it counts toward the cap).
#[allow(clippy::too_many_arguments)]
fn crisis(root: &Path, source: &str, turn: i64, act: &[Value], taken: &[String], cap: i64, seed: Option<u32>, cursor: Option<u32>) -> Crisis {
    let (seed, cursor) = crate::power::ascend::seed_cursor(root, seed, cursor);
    let o = crate::core::pipeline::roll_checks(&json!({"checks": [{"actor": "hero", "action": "crisis", "stakes": "mutation", "capability": 0,
        "situational": 0, "target": ci("crisis_good_at"), "opposed_by": "", "opp_capability": 0, "opp_situational": 0}]}), seed, cursor)
        .into_iter().next().unwrap_or(Value::Null);
    let total = o["total"].as_i64().unwrap_or(0);
    let (kind, room) = (crisis_kind(total), (act.len() as i64) + 1 < cap);
    let mut ops = vec![];
    let fp = free_part(source, taken);
    let t0 = tiers()[0].clone();
    let what = if kind == "good" {
        let r = act.iter().rev().find(|r| { let (m, _, tx) = parse_mods(&g(r, "drawback")); weight(&m, &tx) >= 2 });
        if let Some(r) = r {
            let new = ease(&g(r, "drawback"));
            ops.push(row_op(json!({"drawback": new}), Some(json!({"id": g(r, "id")}))));
            fill(&t("crisis_good_drawback"), &[("name", g(r, "name")), ("old", say(&g(r, "drawback"))), ("new", say(&new))])
        } else if room && !fp.is_empty() {
            let gc = mods_cell(&mods(&d()["crisis_gift"][source], 1).0, "", "", 0);
            let pn = part(&fp).map(|p| ps(p, "name")).unwrap_or_default();
            ops.push(new_row(&format!("{fp}-{turn}"), &fp, &fill(&t("gift_name"), &[("part", pn)]), &t0, source, &gc, "-", &vis_list()[0], "minor", "-", "-"));
            fill(&t("crisis_good_gift"), &[("gift", say(&gc)), ("part", fp.clone())])
        } else {
            t("crisis_good_none")
        }
    } else if kind == "defect" && room && !fp.is_empty() {
        let p = part(&fp).cloned().unwrap_or(Value::Null);
        let ((gm, gt), (dm, dt)) = (mods(&p["defect"]["gift"], 1), mods(&p["defect"]["drawback"], -1));
        let (gc, dr) = (mods_cell(&gm, "", &gt, 0), mods_cell(&dm, "", &dt, 0));
        let lk = ps(&p, "look");
        ops.push(new_row(&format!("{fp}-{turn}"), &fp, &ps(&p, "name"), &t0, source, &gc, &dr, &ps(&p, "vis"), "minor",
                         if lk.is_empty() { "-" } else { &lk }, "-"));
        fill(&t("crisis_defect"), &[("name", ps(&p, "name")), ("gift", say(&gc)), ("drawback", say(&dr))])
    } else {
        let cal = crate::core::clock::calendar(root);
        let until = crate::core::clock::now(root) + ci("control_days") * crate::core::clock::day_minutes(&cal);
        ops.extend(inst_ops(&[("lost_control_until", until.to_string())]));
        fill(&t("crisis_control"), &[("days", ci("control_days").to_string()), ("date", crate::core::clock::render(until, &cal))])
    };
    Crisis { ops, what, total, rolls: json!([[cursor, o, cursor + 2]]), cursor: cursor + 2 }
}

fn err(s: String) -> Value { json!({"error": s}) }
fn low(v: &Value) -> String { pys(v).trim().to_lowercase() }

/// The AI's {op: mutate, ...} -> {ops, note, rolls?, cursor?} | {error}.
pub fn add(root: &Path, p: &Value, cursor: Option<u32>, seed: Option<u32>) -> Value {
    let (pid, source, tier) = (low(&p["part"]), low(&p["source"]), low(&p["tier"]));
    let (tl, vl) = (tiers(), vis_list());
    if pid.is_empty() || !strs(&d()["sources"]).contains(&source) || !tl.contains(&tier) {
        return err(t("bad"));
    }
    let Some(pt) = part(&pid) else {
        let all: Vec<String> = d()["parts"].as_array().into_iter().flatten().map(|x| ps(x, "id")).collect();
        return err(fill(&t("bad_part"), &[("part", pid), ("parts", all.join(", "))]));
    };
    let pi = ti(&tier);
    if pi < ti(&ps(pt, "min_tier")) {
        return err(fill(&t("low_tier"), &[("part", pid), ("power", ps(pt, "power")), ("min", ps(pt, "min_tier"))]));
    }
    let st = state(root);
    if st.rows.iter().any(|r| g(r, "part") == pid) {
        return err(fill(&t("has_part"), &[("part", pid)]));
    }
    if st.n >= st.cap {
        return err(fill(&t("cap"), &[("n", st.n.to_string()), ("cap", st.cap.to_string()), ("realm", st.realm.to_string())]));
    }
    if let Some(mx) = d()["max_tier"].get(&source).and_then(Value::as_str) {
        if pi > ti(mx) {
            return err(fill(&t("max_tier"), &[("source", source), ("max", mx.into())]));
        }
    }
    if let Some(need) = d()["need_deed"].get(&source).and_then(Value::as_str) {
        let cur = crate::power::rewards::current_tier(root);
        let want = ti(need).max(pi);
        if ti(&cur) < want {
            return err(fill(&t("no_deed"), &[("source", source), ("need", tl[want as usize].clone()),
                                             ("tier", if cur.is_empty() { "none".into() } else { cur })]));
        }
    }
    if source == "edge" && !edge_open(root) {
        return err(t("no_edge"));
    }
    if source == "deviation" && !crate::power::ascend::deviation_open(root) {
        return err(t("no_deviation"));
    }
    let sp = low(&p["species"]);
    if !sp.is_empty() && source != "evolution" {
        return err(t("species_src"));
    }
    let sps = strs(&d()["species"]);
    if !sp.is_empty() && !sps.contains(&sp) {
        return err(fill(&t("bad_species"), &[("species", sp), ("list", sps.join(", "))]));
    }
    let (gm, gt) = mods(&p["gift"], 1);
    if gm.is_empty() {
        return err(t("no_gift"));
    }
    let gmax = at("gift_max", pi);
    let gc: Vec<(String, i64)> = gm.iter().map(|(k, n)| (k.clone(), (*n).min(gmax))).collect();
    let (dm, dt) = mods(&p["drawback"], -1);
    let (w, fl) = (weight(&dm, &dt), floor_for(&tier, &source));
    if w < fl {
        return err(fill(&t("floor"), &[("tier", tier), ("source", source), ("floor", fl.to_string()), ("w", w.to_string())]));
    }
    let o1 = once(root);
    if !o1.is_empty() {
        return err(o1);
    }
    let turn = now_turn(root) + 1;
    let asked = low(&p["visibility"]);
    let vi = vl.iter().position(|x| *x == asked).unwrap_or(0).max(vl.iter().position(|x| *x == ps(pt, "vis")).unwrap_or(0));
    let vis = vl[vi].clone();
    let cure = cure_tier(&tier, &source);
    let flav = clean(&p["look"], 80);
    let look = [ps(pt, "look"), flav].into_iter().filter(|x| !x.is_empty()).collect::<Vec<_>>().join("; ");
    let look = if look.is_empty() { "-".to_string() } else { look };
    let name = Some(clean(&p["name"], 40)).filter(|x| !x.is_empty()).unwrap_or_else(|| ps(pt, "name"));
    let skill = Some(clean(&p["skill"], 60)).filter(|x| !x.is_empty()).unwrap_or_else(|| "-".into());
    let gift = mods_cell(&gc, "", &gt, 0);
    let drawback = Some(mods_cell(&dm, "", &dt, 0)).filter(|x| !x.is_empty()).unwrap_or_else(|| "-".into());
    let mut ops = vec![new_row(&format!("{pid}-{turn}"), &pid, &name, &tier, &source, &gift, &drawback, &vis, cure, &look, &skill)];
    let a = st.inst;
    let raw = a + gain(&tier, &source);
    let crossed = a < ci("crisis_at") && ci("crisis_at") <= raw;
    let (mut extra, mut out) = (String::new(), serde_json::Map::new());
    if crossed {
        let mut taken: Vec<String> = st.rows.iter().map(|r| g(r, "part")).collect();
        taken.push(pid.clone());
        let c = crisis(root, &source, turn, &st.rows, &taken, st.cap, seed, cursor);
        ops.extend(c.ops);
        out.insert("rolls".into(), c.rolls);
        out.insert("cursor".into(), json!(c.cursor));
        extra = fill(&t("crisis"), &[("total", c.total.to_string()), ("what", c.what), ("after", after(raw, true).to_string())]);
    }
    let b = after(raw, crossed);
    ops.extend(inst_ops(&[("instability", b.to_string()), ("last_change_turn", turn.to_string())]));
    let mut note = fill(&t("note"), &[("name", name.clone()), ("part", pid.clone()), ("tier", tier.clone()), ("source", source.clone()),
        ("gift", say(&gift)), ("drawback", say(&drawback)), ("vis", vis), ("cure", cure.into()), ("a", a.to_string()), ("b", b.to_string()), ("band", band(b))]);
    if gc != gm {
        note += &fill(&t("clamped"), &[("asked", say(&mods_cell(&gm, "", "", 0))), ("got", say(&mods_cell(&gc, "", "", 0))), ("tier", tier.clone()), ("max", gmax.to_string())]);
    }
    if skill != "-" {
        note += &fill(&t("grants"), &[("skill", skill), ("rank", at("skill_rank", pi).to_string())]);
    }
    if !sp.is_empty() {
        let frm = if crate::core::store::is_file(&root.join("CHARACTER.md")) {
            let m = crate::core::records::state_map_text(&read(root, "CHARACTER.md"));
            let a = m.into_iter().find(|(k, _)| k == "ancestry").map(|x| x.1).unwrap_or_default();
            (if a.is_empty() { "human".to_string() } else { a }).trim().to_string()
        } else { "human".into() };
        ops.push(json!({"op": "row", "file": file(), "create": d()["species_head"], "why": WHY, "values": {"from": frm, "to": sp}}));
        ops.push(json!({"op": "field", "file": "CHARACTER.md", "key": "ancestry", "value": sp, "why": WHY}));
        if let Some(lk) = look_line(root) {   // the old species word -> the new one, else the new one leads the look line
            let new = match word_at(&lk, &frm) {
                Some((i, j)) => format!("{}{sp}{}", &lk[..i], &lk[j..]),
                None => if lk.is_empty() { sp.clone() } else { format!("{sp}, {lk}") },
            };
            ops.push(json!({"op": "field", "file": "CHARACTER.md", "key": "look", "value": new, "why": WHY}));
        }
        note += &fill(&t("species"), &[("to", sp), ("from", frm)]);
    }
    out.insert("ops".into(), Value::Array(ops));
    out.insert("note".into(), json!(note + &extra));
    Value::Object(out)
}

/// The byte span of the first whole-word, case-insensitive `w` in `s` (python re \bw\b, re.I).
fn word_at(s: &str, w: &str) -> Option<(usize, usize)> {
    let wc = |c: char| c.is_alphanumeric() || c == '_';
    let wl: Vec<char> = w.chars().flat_map(char::to_lowercase).collect();
    if wl.is_empty() {
        return None;
    }
    let cs: Vec<(usize, char)> = s.char_indices().collect();
    for i in 0..cs.len() {
        if i > 0 && wc(cs[i - 1].1) && wc(cs[i].1) { continue; }
        let (mut k, mut j) = (0, i);
        while k < wl.len() && j < cs.len() && cs[j].1.to_lowercase().eq(std::iter::once(wl[k])) { k += 1; j += 1; }
        if k == wl.len() && (j >= cs.len() || !(wc(cs[j].1) && wc(cs[j - 1].1))) {
            return Some((cs[i].0, cs.get(j).map_or(s.len(), |x| x.0)));
        }
    }
    None
}

/// CHARACTER.md's `look:` value (None = no look line).
fn look_line(root: &Path) -> Option<String> {
    read(root, "CHARACTER.md").split('\n').find(|ln| !ln.trim_start().starts_with('|') && ln.split_once(':').is_some_and(|(k, _)| k.trim() == "look"))
        .map(|ln| ln.split_once(':').map_or("", |x| x.1).trim().to_string())
}

fn find(root: &Path, key: &Value) -> Option<Value> {
    let k = low(key);
    if k.is_empty() {
        return None;
    }
    active(root).into_iter().find(|r| g(r, "id").to_lowercase() == k || g(r, "part") == k || g(r, "name").to_lowercase() == k)
}

/// {op: cure_mutation, id, by}: minor = healer / pill / quest / rite, deep = quest / rite, permanent = never.
pub fn cure(root: &Path, p: &Value) -> Value {
    let by = low(&p["by"]);
    let by_of = |c: &str| strs(&d()["cure"]["by"][c]);
    if pys(&p["id"]).is_empty() || !by_of("minor").contains(&by) {
        return err(t("cure_bad"));
    }
    let Some(r) = find(root, &p["id"]) else {
        return err(fill(&t("cure_none"), &[("id", clean(&json!(pys(&p["id"])), 40))]));
    };
    let ways = by_of(&g(&r, "cure"));
    if ways.is_empty() {
        return err(fill(&t("cure_perm"), &[("name", g(&r, "name")), ("source", g(&r, "source"))]));
    }
    if !ways.contains(&by) {
        return err(fill(&t("cure_by"), &[("cure", g(&r, "cure")), ("ways", ways.join(" / ")), ("by", by)]));
    }
    let a = instability(root);
    let b = (a - gain(&g(&r, "tier"), &g(&r, "source")) / 2).max(0);
    let mut ops = vec![row_op(json!({"status": "cured"}), Some(json!({"id": g(&r, "id")})))];
    ops.extend(inst_ops(&[("instability", b.to_string()), ("last_change_turn", (now_turn(root) + 1).to_string())]));
    let sk = g(&r, "skill");
    let mut note = fill(&t("cured"), &[("name", g(&r, "name")), ("by", by), ("a", a.to_string()), ("b", b.to_string())]);
    if !sk.is_empty() && sk != "-" {
        note += &fill(&t("cured_skill"), &[("skill", sk)]);
    }
    json!({"ops": ops, "note": note})
}

/// {op: mitigate, id, by}: a technique / tool shrinks a mutation's drawback by 1 (ease), never below weight 1, never
/// touches the gift; once per realm per mutation (Instability field `mitigated`: 'id@realm ...'). Python mutations.mitigate.
pub fn mitigate(root: &Path, p: &Value) -> Value {
    let by = clean(&json!(pys(&p["by"])), 40);
    if pys(&p["id"]).is_empty() || by.is_empty() {
        return err(t("mit_bad"));
    }
    let Some(r) = find(root, &p["id"]) else {
        return err(fill(&t("mit_none"), &[("id", clean(&json!(pys(&p["id"])), 40))]));
    };
    let rl = crate::power::ascend::realm(root);
    let key = format!("{}@{rl}", g(&r, "id"));
    let have = table_rows(&read(root, file()), &["field", "value"]).iter().any(|x| g(x, "field") == "mitigated");
    let mut done: Vec<String> = field(root, "mitigated").split_whitespace().map(String::from).collect();
    if done.contains(&key) {
        return err(fill(&t("mit_again"), &[("name", g(&r, "name")), ("realm", rl.to_string())]));
    }
    let old = g(&r, "drawback");
    let (m, _, tx) = parse_mods(&old);
    if weight(&m, &tx) <= 1 {
        return err(fill(&t("mit_floor"), &[("name", g(&r, "name"))]));
    }
    let new = ease(&old);
    done.push(key);
    let val = done.join(" ");
    let mark = if have { row_op(json!({"value": val}), Some(json!({"field": "mitigated"}))) } else { row_op(json!({"field": "mitigated", "value": val}), None) };
    json!({"ops": [row_op(json!({"drawback": new}), Some(json!({"id": g(&r, "id")}))), mark],
           "note": fill(&t("mitigated"), &[("name", g(&r, "name")), ("by", by), ("old", say(&old)), ("new", say(&new))])})
}

/// {op: stabilise, by: rest|rite|pill, amount?, item?}: rest / rite settle up to their cap a day, a carried pill by its grade.
pub fn stabilise(root: &Path, p: &Value) -> Value {
    let by = low(&p["by"]);
    if !["rest", "rite", "pill"].contains(&by.as_str()) {
        return err(t("stab_bad"));
    }
    let a = instability(root);
    if a <= 0 {
        return err(t("stab_zero"));
    }
    let mut ops = vec![];
    let mut used: Vec<String> = vec!["-".into(), "0".into(), "0".into()];
    let day = crate::core::clock::now(root).div_euclid(crate::core::clock::day_minutes(&crate::core::clock::calendar(root)).max(1)).to_string();
    let u: Vec<String> = field(root, "stab_used").split(':').map(String::from).collect();
    if u.len() == 3 && u[0] == day {
        used = u;
    }
    let amt = if by == "pill" {
        let want = low(&p["item"]);
        let it = crate::power::ascend::carried(root).into_iter().find(|x| x.0 == want);
        let Some(it) = it.filter(|x| x.3 == "item") else { return err(t("stab_pill")) };
        let rar = crate::items::loot::loot_rows(root).get(&it.1.to_lowercase()).map(|l| l.rarity.clone()).filter(|r| !r.is_empty()).unwrap_or_else(|| "common".into());
        ops.push(json!({"op": "item", "name": it.1, "qty": -1, "why": WHY}));
        d()["pill"].get(&rar).and_then(Value::as_i64).unwrap_or(d()["pill"]["common"].as_i64().unwrap_or(0))
    } else {
        let cap = d()["stabilise"][by.as_str()].as_i64().unwrap_or(0);
        let i = if by == "rest" { 1 } else { 2 };
        let left = cap - tn(&used[i]);
        if left <= 0 {
            return err(fill(&t("stab_cap"), &[("by", by), ("cap", cap.to_string())]));
        }
        let amt = match p["amount"].as_i64() { Some(x) if x > 0 => left.min(x), _ => left };
        used = vec![day.clone(), (tn(&used[1]) + if i == 1 { amt } else { 0 }).to_string(), (tn(&used[2]) + if i == 2 { amt } else { 0 }).to_string()];
        amt
    };
    let b = (a - amt).max(0);
    let mut vals = vec![("instability", b.to_string()), ("last_change_turn", (now_turn(root) + 1).to_string())];
    if by != "pill" {
        vals.push(("stab_used", used.join(":")));
    }
    ops.extend(inst_ops(&vals));
    json!({"ops": ops, "note": fill(&t("stabilised"), &[("by", by), ("a", a.to_string()), ("b", b.to_string()), ("band", band(b))])})
}

/// The engine's dispatch for mutate / cure_mutation / stabilise / mitigate (rolls as [[before, outcome, after]]).
pub fn run(root: &Path, op: &str, c: &Value, cursor: Option<u32>) -> Value {
    match op {
        "mutate" => add(root, c, cursor, None),
        "cure_mutation" => cure(root, c),
        "mitigate" => mitigate(root, c),
        _ => stabilise(root, c),
    }
}

// ---------------------------------------------------------------- reads: look, appearance, checks, skills, facts

/// (species ("" = none), [the active rows' catalogue look words]).
pub fn look_words(root: &Path) -> (String, Vec<String>) {
    let sp = species(root).map(|s| g(&s, "to")).unwrap_or_default();
    let words = active(root).iter().map(|r| g(r, "look").split(';').next().unwrap_or("").trim().to_string())
        .filter(|w| !w.is_empty() && w != "-").collect();
    (sp, words)
}

/// The names of the parts others see: obvious always, concealable unless the worn texts have a concealing word, hidden
/// never; at instability >= signs_at a hidden part shows like a concealable one.
pub fn visible(root: &Path, texts: &[String]) -> Vec<String> {
    let st = state(root);
    if st.rows.is_empty() {
        return vec![];
    }
    let cw = strs(&d()["conceal_words"]);
    let hid = texts.iter().any(|x| x.to_lowercase().split(|c: char| !c.is_alphanumeric()).any(|w| !w.is_empty() && cw.iter().any(|c| c == w)));
    let vl = vis_list();
    let mut out = vec![];
    for r in &st.rows {
        let mut v = vl.iter().position(|x| *x == g(r, "visibility")).unwrap_or(0);
        if st.inst >= ci("signs_at") {
            v = v.max(1);
        }
        if v == 2 || (v == 1 && !hid) {
            out.push(g(r, "name"));
        }
    }
    out
}

fn put(v: &mut Vec<(String, i64)>, k: String, n: i64) {
    match v.iter_mut().find(|x| x.0 == k) { Some(e) => e.1 = n, None => v.push((k, n)) }
}

/// (up [(name, best +n on these skills)], down [(name, sum -n)]) in python dict order; at max instability every check -1.
pub fn check_rows(root: &Path, sids: &[String]) -> (Vec<(String, i64)>, Vec<(String, i64)>) {
    let (mut up, mut down) = (vec![], vec![]);
    let st = state(root);
    for r in &st.rows {
        let gv = parse_mods(&g(r, "gift")).0.into_iter().filter(|(k, n)| sids.contains(k) && *n > 0).map(|x| x.1).max().unwrap_or(0);
        if gv != 0 {
            put(&mut up, g(r, "name"), gv);
        }
        let dv: i64 = parse_mods(&g(r, "drawback")).0.into_iter().filter(|(k, n)| sids.contains(k) && *n < 0).map(|x| -x.1).sum();
        if dv != 0 {
            put(&mut down, g(r, "name"), dv);
        }
    }
    if st.inst >= ci("max") {
        let k = t("check");
        let cur = down.iter().find(|x| x.0 == k).map_or(0, |x| x.1);
        put(&mut down, k, cur + 1);
    }
    (up, down)
}

/// [{skill, rank, from}] the active rows grant (skillfx ownership).
pub fn grants(root: &Path) -> Vec<Value> {
    active(root).iter().filter(|r| !matches!(g(r, "skill").as_str(), "" | "-"))
        .map(|r| json!({"skill": g(r, "skill"), "rank": at("skill_rank", ti(&g(r, "tier"))), "from": g(r, "name")})).collect()
}

pub fn facts_lines(root: &Path) -> String {
    let mut out = vec![];
    if crate::core::store::is_file(&root.join(file())) {
        let st = state(root);
        let lost = st.lost_until > crate::core::clock::now(root);
        if !st.rows.is_empty() || st.inst != 0 || lost {
            let ls = st.rows.iter().map(|r| fill(&t("fact_row"), &[("name", g(r, "name")), ("gift", say(&g(r, "gift"))), ("drawback", say(&g(r, "drawback")))]))
                .collect::<Vec<_>>().join("; ");
            let mut extra = if lost { fill(&t("fact_control"), &[("date", crate::core::clock::render(st.lost_until, &crate::core::clock::calendar(root)))]) } else { String::new() };
            if st.inst >= ci("max") {
                extra += &t("fact_max");
            }
            out.push(fill(&t("fact"), &[("n", st.n.to_string()), ("cap", st.cap.to_string()), ("list", if ls.is_empty() { ls } else { format!(" ({ls})") }),
                                        ("inst", st.inst.to_string()), ("band", st.band), ("extra", extra)]));
        }
    }
    if crate::core::store::is_file(&root.join("CHARACTER.md")) && crate::power::ascend::deviation_open(root) {
        let now = now_turn(root);
        if !rows(root).iter().any(|r| g(r, "source") == "deviation" && tn(&g(r, "turn")) >= now) {
            out.push(t("fact_deviation"));
        }
    }
    out.join("\n")
}

/// The /standing tab block ([] = no mutations, meter 0).
pub fn view_lines(root: &Path) -> Vec<String> {
    let st = state(root);
    if st.rows.is_empty() && st.inst == 0 && st.species.is_none() {
        return vec![];
    }
    let mut out = vec![fill(&t("view_head"), &[("n", st.n.to_string()), ("cap", st.cap.to_string()), ("inst", st.inst.to_string()), ("band", st.band.clone())])];
    out.extend(st.rows.iter().map(|r| fill(&t("view_row"), &[("name", g(r, "name")), ("part", g(r, "part")), ("tier", g(r, "tier")),
        ("source", g(r, "source")), ("vis", g(r, "visibility")), ("cure", g(r, "cure")), ("gift", say(&g(r, "gift"))), ("drawback", say(&g(r, "drawback")))])));
    if let Some(s) = &st.species {
        out.push(fill(&t("view_species"), &[("to", g(s, "to")), ("from", g(s, "from"))]));
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::core::records::J;

    fn s(v: &Value) -> String { v.as_str().unwrap_or("").to_string() }
    fn i(v: &Value) -> i64 { v.as_i64().unwrap_or(0) }
    fn pairs(v: &[(String, i64)]) -> Value { Value::Object(v.iter().map(|(k, n)| (k.clone(), json!(n))).collect()) }
    fn mv(v: &[(String, i64)]) -> Value { json!(v.iter().map(|(k, n)| json!([k, n])).collect::<Vec<_>>()) }

    fn call(root: &Path, f: &str, a: &Value) -> Value {
        let x = &a["args"];
        match f {
            "gain" => json!(gain(&s(&x[0]), &s(&x[1]))),
            "cure_tier" => json!(cure_tier(&s(&x[0]), &s(&x[1]))),
            "floor_for" => json!(floor_for(&s(&x[0]), &s(&x[1]))),
            "mods" => { let (m, tx) = mods(&x[0], i(&x[1])); json!([mv(&m), tx]) }
            "weight" => {
                let m: Vec<(String, i64)> = x[0].as_array().unwrap().iter().map(|p| (s(&p[0]), i(&p[1]))).collect();
                json!(weight(&m, &s(&x[1])))
            }
            "say" => json!(say(&s(&x[0]))),
            "current" => json!(current(i(&x[0]), i(&x[1]), i(&x[2]))),
            "band" => json!(band(i(&x[0]))),
            "crisis_kind" => json!(crisis_kind(i(&x[0]))),
            "after" => json!(after(i(&x[0]), x[1].as_bool().unwrap())),
            "ease" => json!(ease(&s(&x[0]))),
            "steps" => steps(root, &a["steps"]),
            _ => panic!("{f}"),
        }
    }

    fn steps(root: &Path, st: &Value) -> Value {
        clear_once();
        let mut out = vec![];
        for step in st.as_array().unwrap() {
            let (f, x) = (s(&step["fn"]), step.get("args").cloned().unwrap_or(json!({})));
            let strs_of = |k: &str| x[k].as_array().unwrap().iter().map(s).collect::<Vec<_>>();
            let r = match f.as_str() {
                "mutate" => add(root, &x, Some(x["cursor"].as_u64().unwrap_or(0) as u32), Some(1)),
                "cure_mutation" | "stabilise" | "mitigate" => run(root, &f, &x, None),
                "facts" => json!(facts_lines(root)),
                "view" => json!(view_lines(root)),
                "look" => { let (sp, w) = look_words(root); json!({"species": sp, "words": w}) }
                "visible" => json!(visible(root, &strs_of("texts"))),
                "check" => { let (u, d) = check_rows(root, &strs_of("sids")); json!({"up": pairs(&u), "down": pairs(&d)}) }
                "bonus" => crate::items::loot::check_bonus(root, &strs_of("terms")),
                "grants" => json!(grants(root)),
                "state" => { let q = state(root); json!({"n": q.n, "cap": q.cap, "realm": q.realm, "inst": q.inst, "band": q.band, "lost_until": q.lost_until}) }
                _ => panic!("{f}"),
            };
            if let Some(ops) = r["ops"].as_array().filter(|o| !o.is_empty()) {
                let js: Vec<J> = ops.iter().map(J::from).collect();
                let rep = crate::core::records::apply(root, &js, &json!({})).unwrap();
                assert!(rep.rejected.is_empty(), "{f}: {:?}", rep.rejected);
            }
            out.push(r);
        }
        let mut files = serde_json::Map::new();
        for f in [file(), "CHARACTER.md"] {
            if root.join(f).is_file() {
                files.insert(f.into(), json!(std::fs::read_to_string(root.join(f)).unwrap().replace("\r\n", "\n")));
            }
        }
        out.push(Value::Object(files));
        Value::Array(out)
    }

    #[test]
    fn mutations_vectors() {
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/mutations_vectors.json")).unwrap();
        assert_eq!(v["cases"].as_array().unwrap().len(), 82);
        crate::power::ascend::tests::run_vectors(&v, "mutations", &call);
    }

    /// A cured mutation's granted skill: its SKILLFX effect stays, shown NOT OWNED and refused by usable (python
    /// mutations._cured_skill_check).
    #[test]
    fn mutations_cured_skill() {
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/mutations_vectors.json")).unwrap();
        let dir = std::env::temp_dir().join(format!("mut_cured_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        for (f, t) in v["fixtures"]["hero"].as_object().unwrap() {
            std::fs::write(dir.join(f), s(t)).unwrap();
        }
        let apply = |r: &Value| {
            let js: Vec<J> = r["ops"].as_array().unwrap().iter().map(J::from).collect();
            assert!(crate::core::records::apply(&dir, &js, &json!({})).unwrap().rejected.is_empty());
        };
        apply(&add(&dir, &json!({"part": "eyes", "source": "exposure", "tier": "minor", "gift": "perception+1",
                                 "drawback": "persuasion-1; the eyes unsettle people", "skill": "Night Sight"}), Some(0), Some(1)));
        apply(&crate::power::skillfx::define(&dir, "Night Sight", &json!({"effect": "Sees in the dark."}), 1).to_value());
        let facts = || crate::power::skillfx::facts_lines(&dir, None).join(" ");
        let ok = || crate::power::skillfx::usable(&dir, "Night Sight", &json!({}))["ok"] == json!(true);
        assert!(!facts().contains("NOT OWNED") && ok());
        let r = cure(&dir, &json!({"id": "eyes", "by": "healer"}));
        assert!(s(&r["note"]).contains("Night Sight goes with it"), "{}", r["note"]);
        apply(&r);
        assert!(facts().contains("NOT OWNED") && !ok(), "{}", facts());
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn mutations_rules() {
        assert_eq!((gain("legendary", "exposure"), floor_for("major", "pact"), cure_tier("minor", "pact")), (67, 3, "permanent"));
        assert_eq!((current(40, 10, 35), current(60, 0, 99), after(137, true), after(130, false)), (38, 60, 107, 120));
        assert_eq!(ease("stealth-2, persuasion-1; x"), "stealth-1, persuasion-1; x");
        assert_eq!(mods(&json!({"stats": {"stealth": 1, "athletics": 2}}), -1).0, vec![("athletics".to_string(), -2), ("stealth".to_string(), -1)]);
        assert_eq!(word_at("a lean Human woman", "human"), Some((7, 12)));
        assert_eq!(word_at("humane", "human"), None);
    }
}
