//! Referee — Phase 5 (docs/features/referee.md). Twin: python rpgtui/memory/referee.py (the spec; parity vectors in
//! python/rpgtui/data/referee_vectors.json). CODE ONLY, no model call: catches too nice / too harsh / reward famine /
//! status quo (+ ARC-02) / wrong info / agency on a turn's AI change requests + rolls + intents + scene, and returns
//! the corrected ops for records::apply, the next turn's Director nudges, one in-story correction line, a small
//! player note and the REFEREE.md log row (inside `ops`). Plus the 30 s gate summary from metrics.log.
#![allow(dead_code)] // the orchestrator wires the callers (engine / main)
use crate::memory::knows::{toks, turn_no};
use crate::core::pipeline::fill;
use crate::core::records::{self, cells, py_dumps, py_str, tables, J};
use serde_json::{json, Map, Value};
use std::collections::{BTreeMap, BTreeSet};
use std::path::Path;
use std::sync::OnceLock;

fn r() -> &'static Value {
    static R: OnceLock<Value> = OnceLock::new();
    R.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/referee.json")).expect("referee.json"))
}

fn t(k: &str) -> &'static str {
    r()["text"][k].as_str().unwrap_or("")
}

fn list(k: &str) -> Vec<&'static str> {
    r()[k].as_array().map(|a| a.iter().filter_map(|x| x.as_str()).collect()).unwrap_or_default()
}

fn has(k: &str, x: &str) -> bool {
    list(k).iter().any(|y| *y == x)
}

fn level(l: &str) -> &'static Value {
    let k = l.trim().to_lowercase();
    let lv = &r()["levels"];
    if lv.get(&k).is_some() { &lv[k.as_str()] } else { &lv[r()["default"].as_str().unwrap_or("fair")] }
}

fn li(l: &Value, k: &str) -> i64 {
    l[k].as_i64().unwrap_or(0)
}

/// JSON number written the way python's _n does: integral -> int.
fn nv(v: f64) -> Value {
    if v.fract() == 0.0 && v.is_finite() && v.abs() < 1e15 { json!(v as i64) } else { json!(v) }
}

/// python float(v) for a JSON value (None when it would raise).
fn num(v: Option<&Value>) -> Option<f64> {
    match v? {
        Value::Number(n) => n.as_f64(),
        Value::Bool(b) => Some(if *b { 1.0 } else { 0.0 }),
        Value::String(s) => s.trim().parse::<f64>().ok(),
        _ => None,
    }
}

fn truthy(v: Option<&Value>) -> bool {
    match v {
        None | Some(Value::Null) => false,
        Some(Value::Bool(b)) => *b,
        Some(Value::Number(n)) => n.as_f64().is_some_and(|f| f != 0.0),
        Some(Value::String(s)) => !s.is_empty(),
        Some(Value::Array(a)) => !a.is_empty(),
        Some(Value::Object(o)) => !o.is_empty(),
    }
}

/// python str(v) of a JSON value ("" for a missing / null one).
fn vs(v: &Value) -> String {
    if v.is_null() { String::new() } else { py_str(&J::from(v)) }
}

fn s(v: Option<&Value>) -> String {
    v.map(vs).unwrap_or_default()
}

pub fn lev(a: &str, b: &str) -> usize {
    let b: Vec<char> = b.chars().collect();
    let mut prev: Vec<usize> = (0..=b.len()).collect();
    for (i, ca) in a.chars().enumerate() {
        let mut cur = vec![i + 1];
        for (j, cb) in b.iter().enumerate() {
            cur.push((prev[j + 1] + 1).min(cur[j] + 1).min(prev[j] + usize::from(ca != *cb)));
        }
        prev = cur;
    }
    prev[b.len()]
}

/// python re.match(r"-?\d+(?:\.\d+)?", s.strip())
fn lead_num(s: &str) -> Option<f64> {
    let s = s.trim();
    let b = s.as_bytes();
    let mut i = usize::from(b.first() == Some(&b'-'));
    let d0 = i;
    while i < b.len() && b[i].is_ascii_digit() {
        i += 1;
    }
    if i == d0 {
        return None;
    }
    if i + 1 < b.len() && b[i] == b'.' && b[i + 1].is_ascii_digit() {
        i += 1;
        while i < b.len() && b[i].is_ascii_digit() {
            i += 1;
        }
    }
    s[..i].parse().ok()
}

const BREAKS: &str = ".!?\"\n:;([*_'“”‘’—";

/// (word, mid-sentence) per ASCII alnum run; mid = the last non-blank char before it is no sentence break.
pub fn words(text: &str) -> Vec<(String, bool)> {
    let b = text.as_bytes();
    let (mut out, mut i) = (Vec::new(), 0);
    while i < b.len() {
        if !b[i].is_ascii_alphanumeric() {
            i += 1;
            continue;
        }
        let st = i;
        while i < b.len() && b[i].is_ascii_alphanumeric() {
            i += 1;
        }
        let prev = text[..st].trim_end_matches([' ', '\t']).chars().last();
        out.push((text[st..i].to_string(), prev.is_some_and(|c| !BREAKS.contains(c))));
    }
    out
}

fn id_of(x: &str) -> String {
    let l = x.trim().to_lowercase();
    l.split('@').next().unwrap_or("").to_string()
}

// ---------------------------------------------------------------- facts from the save

fn read(root: &Path, rel: &str) -> String {
    let p = root.join(rel);
    if !crate::core::store::is_file(&p) {
        return String::new();
    }
    String::from_utf8_lossy(&crate::core::store::read(&p).unwrap_or_default()).replace("\r\n", "\n").replace('\r', "\n")
}

fn rows(text: &str, need: &[&str]) -> Vec<BTreeMap<String, String>> {
    let lines: Vec<&str> = text.split('\n').collect();
    let mut out = Vec::new();
    for tb in tables(text) {
        if need.iter().all(|c| tb.head.iter().any(|h| h == c)) {
            for &i in &tb.rows {
                out.push(tb.head.iter().cloned().zip(cells(lines[i])).collect());
            }
        }
    }
    out
}

fn hero(text: &str) -> String {
    for ln in text.split('\n') {
        if ln.trim().starts_with('|') {
            let cs = cells(ln);
            if cs.len() > 1 && cs[0].to_lowercase() == "name" {
                let v = cs[1].find(|c: char| "(/;,".contains(c)).map_or(cs[1].as_str(), |i| &cs[1][..i]).trim().to_string();
                if !v.is_empty() {
                    return v;
                }
            }
        }
    }
    "the hero".into()
}

/// Everything review() needs, read once from the save (game.db or folder) as plain JSON.
/// STATE tracks now {name: (value, max)} (the engine diffs them around a file-writing save). Twin: tracks(root).
pub fn tracks(root: &Path) -> BTreeMap<String, (f64, Option<f64>)> {
    let st = records::state_map_text(&read(root, "STATE.md"));
    tracks_of(&st.iter().find(|(x, _)| x == "tracks").map(|(_, v)| v.clone()).unwrap_or_default())
}

fn tracks_of(cell: &str) -> BTreeMap<String, (f64, Option<f64>)> {
    let mut out = BTreeMap::new();
    for part in cell.split(',') {
        let (name, rest) = part.split_once('=').unwrap_or((part, ""));
        if let (false, Some(v)) = (name.trim().is_empty(), lead_num(rest)) {
            out.insert(name.trim().to_lowercase(), (v, rest.split_once('/').and_then(|(_, m)| lead_num(m))));
        }
    }
    out
}

/// A row / section / append in one of these files counts as story movement (R moved_files).
pub fn moved_file(name: &str) -> bool {
    has("moved_files", name)
}

/// A hero roll that went badly (python BAD_HERO).
pub fn bad_hero(degree: &str) -> bool {
    matches!(degree, "partial success" | "failure" | "complication")
}

/// Case-insensitive replace (python re.sub(re.escape(pat), with, s, flags=re.I) for plain names).
fn replace_ci(s: &str, pat: &str, with: &str) -> String {
    let (sc, pc): (Vec<char>, Vec<char>) = (s.chars().collect(), pat.to_lowercase().chars().collect());
    if pc.is_empty() { return s.to_string(); }
    let (mut out, mut i) = (String::new(), 0);
    while i < sc.len() {
        if i + pc.len() <= sc.len() && sc[i..i + pc.len()].iter().zip(&pc).all(|(a, b)| a.to_lowercase().eq(std::iter::once(*b))) {
            out.push_str(with);
            i += pc.len();
        } else {
            out.push(sc[i]);
            i += 1;
        }
    }
    out
}

/// test 1c: the crew's preparation (world line, off-screen moves, due events, pushes) named an NPC the hero never
/// met and the Scene Writer copied it into a cutaway. The same test as review()'s "a stranger named": an NPC whose
/// id / name is in no known file and no non-secret KNOWLEDGE row, and not in `seen` (the move + the last scene), is
/// shown by role only. Twin: python referee.mask_unmet.
pub fn mask_unmet(root: &Path, text: &str, seen: &str) -> String {
    if text.trim().is_empty() { return text.to_string(); }
    let cards = crate::social::crew::cards(root);
    let seen = seen.to_lowercase();
    let mut out = text.to_string();
    let strip = |s: &str| s.trim_matches([' ', ',', ';', '.', '-']).to_string();
    for x in facts(root)["npcs"].as_array().cloned().unwrap_or_default() {
        let (name, nid) = (x["name"].as_str().unwrap_or(""), x["id"].as_str().unwrap_or(""));
        let nl = name.to_lowercase();
        if x["known"].as_bool() == Some(true) || name.chars().count() < 3
            || (!out.to_lowercase().contains(&nl) && !out.contains(nid)) || seen.contains(&nl) {
            continue;
        }
        let card = cards.iter().find(|(k, _)| k == nid).map(|(_, c)| c.as_str()).unwrap_or("");
        let ident = card.split('\n').find(|ln| ln.trim().to_lowercase().starts_with("identity:"))
            .and_then(|ln| ln.splitn(2, ':').nth(1)).unwrap_or("");
        let ident = ident.replace(name, "").split_whitespace().collect::<Vec<_>>().join(" ").replace(" ,", ",");
        let ident = strip(&strip(&ident).chars().take(80).collect::<String>());
        let desc = if ident.is_empty() { t("unmet").to_string() } else { format!("{} ({ident})", t("unmet")) };
        out = replace_ci(&out, name, &desc).replace(nid, &desc);
    }
    out
}

pub fn facts(root: &Path) -> Value {
    let st = records::state_map_text(&read(root, "STATE.md"));
    let sget = |k: &str| st.iter().find(|(x, _)| x == k).map(|(_, v)| v.clone()).unwrap_or_default();
    let mut tracks = Map::new();
    for (k, (v, mx)) in tracks_of(&sget("tracks")) {
        tracks.insert(k, json!([nv(v), mx.map_or(Value::Null, nv)]));
    }
    let mut clock = Map::new();
    for k in list("clock_keys") {
        if let Some(v) = lead_num(&sget(k)) {
            clock.insert(k.to_string(), nv(v));
        }
    }
    let mut blob = list("known_files").iter().map(|f| read(root, f).to_lowercase()).collect::<Vec<_>>().join(" ");
    let mut know = Vec::new();
    for c in rows(&read(root, "KNOWLEDGE.md"), &["owner", "content"]) {
        let g = |k: &str| c.get(k).cloned().unwrap_or_default();
        let (cls, status) = (g("class").to_lowercase(), g("status").to_lowercase());
        if g("content").is_empty() || status == "false" {
            continue;
        }
        if cls != "gm-secret" {
            blob += &format!(" {}", g("content").to_lowercase());
        }
        let keys: BTreeSet<String> = toks(&g("content")).into_iter().filter(|k| k.len() >= 4).collect();
        know.push(json!({"owner": id_of(&g("owner")), "cls": cls, "keys": keys}));
    }
    let mut npcs = Vec::new();
    for (nid, card) in crate::social::crew::cards(root) {
        let name = crate::social::crew::name(&card, &nid);
        let mut dead = false;
        for ln in card.split('\n') {
            let s = ln.trim().trim_start_matches(['|', '-', '*', ' ']).to_lowercase();
            for k in list("status_keys") {
                if let Some(rest) = s.strip_prefix(k) {
                    let tt = toks(rest);
                    let sep = rest.trim_start_matches([' ', '*']).chars().next();
                    dead = dead || (!tt.is_empty() && has("dead_words", &tt[0]) && matches!(sep, Some(':') | Some('|')));
                }
            }
        }
        let known = blob.contains(&nid) || blob.contains(&name.to_lowercase());
        npcs.push(json!({"id": nid, "name": name, "dead": dead, "known": known}));
    }
    let ch = read(root, "CHARACTER.md");
    let chl: Vec<&str> = ch.split('\n').collect();
    let mut items = Value::Null;
    if let Some(tb) = tables(&ch).into_iter().find(|tb| tb.head.iter().any(|h| h == "item")) {
        let col = tb.head.iter().position(|h| h == "item").unwrap_or(0);
        let set: BTreeSet<String> = tb.rows.iter().map(|&i| cells(chl[i]).get(col).cloned().unwrap_or_default().to_lowercase())
            .filter(|x| !x.is_empty()).collect();
        items = json!(set);
    }
    let (mut arc, mut on) = (Value::Null, false);
    for ln in &chl {
        if ln.starts_with("## ") {
            on = ln.trim().to_lowercase().starts_with("## arc");
        } else if on && ln.trim().trim_start_matches(['|', '-', '*', ' ']).to_lowercase().starts_with("stage") && turn_no(ln) != 0 {
            arc = json!(turn_no(ln));
        }
    }
    let mut hist = Vec::new();
    for c in rows(&read(root, "REFEREE.md"), &["catches", "moved", "turn"]) {
        let g = |k: &str| nv(c.get(k).and_then(|v| v.trim().parse::<f64>().ok()).unwrap_or(0.0));
        hist.push(json!({"turn": turn_no(c.get("turn").map_or("", String::as_str)), "effort": g("effort"), "gain": g("gain"),
                         "moved": g("moved"), "catches": c.get("catches").cloned().unwrap_or_default()}));
    }
    let proper: BTreeSet<String> = list("proper_files").iter().flat_map(|f| words(&read(root, f)))
        .filter(|(w, _)| w.as_bytes()[0].is_ascii_uppercase()).map(|(w, _)| w.to_lowercase()).collect();
    json!({"hero": hero(&ch), "tracks": tracks, "clock": clock, "items": items, "npcs": npcs, "know": know,
           "arc_turn": arc, "history": hist, "proper": proper})
}

// ---------------------------------------------------------------- review (pure)
// The change requests stay `J` (python dict order): Records writes a new table's columns and its delta lines in
// that order, so the ops must reach records::apply exactly as python's would.

fn js(v: Option<&J>) -> String {
    match v {
        None | Some(J::Null) => String::new(),
        Some(v) => py_str(v),
    }
}

fn jn(v: Option<&J>) -> Option<f64> {
    match v? {
        J::Num(n) => n.as_f64(),
        J::Bool(b) => Some(if *b { 1.0 } else { 0.0 }),
        J::Str(s) => s.trim().parse::<f64>().ok(),
        _ => None,
    }
}

fn jop(c: &J) -> &str {
    match c.get("op") {
        Some(J::Str(s)) => s.as_str(),
        _ => "",
    }
}

fn jnum(v: f64) -> J {
    J::from(&nv(v))
}

fn set(c: &mut J, k: &str, v: J) {
    if let J::Obj(o) = c {
        records::put(o, k, v);
    }
}

fn obj(kv: &[(&str, J)]) -> J {
    J::Obj(kv.iter().map(|(k, v)| (k.to_string(), v.clone())).collect())
}

fn is_npc(o: &Value) -> bool {
    s(o.get("actor")).trim().to_lowercase().starts_with("npc:")
}

/// (harm this stat op deals, "down" | "up" | "").
fn harm(c: &J, tracks: &Value) -> (f64, &'static str) {
    if jop(c) != "stat" {
        return (0.0, "");
    }
    let k = js(c.get("key")).trim().to_lowercase();
    let d = if has("harm_down", &k) { "down" } else if has("harm_up", &k) { "up" } else { return (0.0, "") };
    let h = if c.has("delta") {
        jn(c.get("delta")).map_or(0.0, |v| if d == "down" { -v } else { v })
    } else if let (Some(sv), Some(cur)) = (jn(c.get("set")), tracks.get(&k).and_then(|t| t[0].as_f64())) {
        if d == "down" { cur - sv } else { sv - cur }
    } else {
        0.0
    };
    (h.max(0.0), d)
}

fn is_cost(c: &J, tracks: &Value) -> bool {
    if !matches!(c, J::Obj(_)) {
        return false;
    }
    let op = jop(c);
    // live 12-16: hunger / fatigue ops are refused (code-owned), never a paid cost (python _is_cost)
    if op == "stat" && crate::world::needs::NEEDS.contains(&js(c.get("key")).trim().to_lowercase().as_str()) {
        return false;
    }
    harm(c, tracks).0 > 0.0
        || (op == "stat" && jn(c.get("delta")).unwrap_or(0.0) < 0.0)
        || (op == "item" && jn(c.get("qty")).unwrap_or(0.0) < 0.0)
        || { let why = js(c.get("why")).to_lowercase(); list("cost_words").iter().any(|w| why.contains(w)) }
}

/// (least cost owed, degree) for a roll that went against the hero; (0, "") when it did not.
fn owed_of(o: &Value, l: &Value) -> (i64, String) {
    let deg = s(o.get("degree"));
    let owed = &l["owed"];
    if !is_npc(o) {
        return owed.get(&deg).and_then(|v| v.as_i64()).map_or((0, String::new()), |a| (a, deg));
    }
    match deg.as_str() {
        "full success" => (li(owed, "partial success"), deg),
        "exceptional success" => (li(owed, "failure"), deg),
        _ => (0, String::new()),
    }
}

/// What review() returns: `ops` go to records::apply (with `rejected` as ctx "rejected"), the rest as python's dict.
pub struct Review {
    pub ops: Vec<J>,
    pub rejected: Vec<(String, String)>,
    pub findings: Vec<Value>,
    pub nudges: Vec<String>,
    pub say: String,
    pub note: String,
    pub row: J,
}

impl Review {
    /// python's return dict (the parity vectors compare this).
    pub fn to_value(&self) -> Value {
        json!({"ops": self.ops.iter().map(J::to_value).collect::<Vec<_>>(),
               "rejected": self.rejected.iter().map(|(a, b)| json!([a, b])).collect::<Vec<_>>(),
               "findings": self.findings, "nudges": self.nudges, "say": self.say, "note": self.note,
               "row": self.row.to_value()})
    }
}

/// `turn`: python's turn dict (turn, rolls, intents, scene, player, present, agency, code_gain, code_moved);
/// `changes`: its "changes" list, order kept (records::parse_changes gives these).
pub fn review(turn: &Value, changes: &[J], f: &Value, lvl: &str) -> Review {
    let (l, fr) = (level(lvl), &r()["fairness"]);
    let empty = json!({});
    let tracks = if f["tracks"].is_object() { &f["tracks"] } else { &empty };
    let n = num(turn.get("turn")).unwrap_or(0.0) as i64;
    let npc_list: Vec<Value> = f["npcs"].as_array().cloned().unwrap_or_default();
    let npcs: BTreeMap<String, &Value> = npc_list.iter().map(|x| (s(x.get("id")), x)).collect();
    let is_dead = |id: &str| npcs.get(id).is_some_and(|x| x["dead"].as_bool() == Some(true));
    let present: BTreeSet<String> = turn["present"].as_array().map(|a| a.iter().map(|p| id_of(&vs(p))).collect()).unwrap_or_default();
    let arr = |k: &str| turn[k].as_array().cloned().unwrap_or_default();
    let (mut ops, mut rejected, mut finds): (Vec<J>, Vec<(String, String)>, Vec<Value>) = Default::default();
    let (mut nudges, mut fixes, mut says): (Vec<String>, Vec<String>, Vec<String>) = Default::default();
    let find = |finds: &mut Vec<Value>, kind: &str, d: String| finds.push(json!({"kind": kind, "detail": d}));
    let reject = |rejected: &mut Vec<(String, String)>, finds: &mut Vec<Value>, c: &J, why: String, kind: &str| {
        rejected.push((py_dumps(c), format!("referee: {why}")));
        finds.push(json!({"kind": kind, "detail": why}));
    };
    // an npc id the save does not know, one edit or two from exactly one it does -> that one (name drift)
    let canon = |finds: &mut Vec<Value>, rf: &str| -> String {
        let rid = id_of(rf);
        if !rid.starts_with("npc:") || npcs.contains_key(&rid) {
            return rf.to_string();
        }
        let near: Vec<&Value> = npc_list.iter().filter(|x| lev(&rid, &s(x.get("id"))) <= 2).collect();
        if near.len() != 1 {
            return rf.to_string();
        }
        let to = s(near[0].get("id"));
        finds.push(json!({"kind": "wrong-info", "detail": format!("name drift {rid} -> {to}")}));
        format!("{to}{}", rf.trim().chars().skip(rid.chars().count()).collect::<String>())
    };

    // 1. wrong info in the requests: drift fixed, dead actors / uncarried items / clock backwards rejected
    for c0 in changes {
        if !matches!(c0, J::Obj(_)) {
            ops.push(c0.clone());
            continue;
        }
        let mut c = c0.clone();
        let op = jop(&c).to_string();
        if op == "party" && c.get("npc").is_some_and(J::truthy) {
            let v = canon(&mut finds, &js(c.get("npc")));
            set(&mut c, "npc", J::s(&v));
        }
        if op == "row" {
            for col in list("ref_cols") {
                if let J::Obj(o) = &mut c {
                    if let Some((_, J::Obj(vals))) = o.iter_mut().find(|(k, _)| k == "values") {
                        for (k, v) in vals.iter_mut() {
                            if k.trim().to_lowercase() == col {
                                if let J::Str(sv) = v {
                                    *sv = canon(&mut finds, sv);
                                }
                            }
                        }
                    }
                }
            }
        }
        let mut dead: Option<String> = None;
        if op == "party" && is_dead(&id_of(&js(c.get("npc")))) && js(c.get("act")) != "leave" {
            dead = Some(id_of(&js(c.get("npc"))));
        }
        if op == "row" {
            if let Some(J::Obj(m)) = c.get("values") {
                dead = m.iter().find(|(k, v)| has("actor_cols", &k.trim().to_lowercase()) && is_dead(&id_of(&py_str(v))))
                    .map(|(_, v)| id_of(&py_str(v)));
            }
        }
        if let Some(d) = dead {
            reject(&mut rejected, &mut finds, &c, format!("{d} is dead"), "wrong-info");
            continue;
        }
        if let Some(items) = f["items"].as_array() {
            let name = js(c.get("name"));
            if op == "item" && !c.get("new").is_some_and(J::truthy)
                && !items.iter().any(|x| x.as_str() == Some(name.trim().to_lowercase().as_str())) {
                reject(&mut rejected, &mut finds, &c, format!("item {name} is not carried"), "wrong-info");
                continue;
            }
        }
        let file = c.get("file").map_or("STATE.md".to_string(), py_str);
        if op == "field" && file.trim() == "STATE.md" {
            let k = js(c.get("key")).trim().to_lowercase();
            if let (Some(old), Some(new)) = (f["clock"].get(&k).and_then(|v| v.as_f64()), lead_num(&js(c.get("value")))) {
                if new < old {
                    reject(&mut rejected, &mut finds, &c, format!("{k} goes backwards ({} -> {})", records::fmt(old), records::fmt(new)), "wrong-info");
                    continue;
                }
            }
        }
        ops.push(c);
    }

    // 2. too harsh: harm on a turn the dice favoured, harm over the dial's cap
    let rolls = arr("rolls");
    let bad: Vec<(&Value, i64, String)> = rolls.iter().map(|o| { let (a, d) = owed_of(o, l); (o, a, d) }).filter(|x| x.1 > 0).collect();
    let hero_good = rolls.iter().any(|o| !is_npc(o) && matches!(s(o.get("degree")).as_str(), "full success" | "exceptional success"));
    let won = !rolls.is_empty() && bad.is_empty() && hero_good;
    let cap = if won { li(l, "success_harm") } else { li(l, "harm_cap") };
    let (mut allow, mut capped, mut kept) = (cap as f64, false, Vec::new());
    for mut c in ops {
        let (h, d) = harm(&c, tracks);
        if h <= 0.0 {
            kept.push(c);
            continue;
        }
        let take = h.min(allow);
        allow -= take;
        if take == h {
            kept.push(c);
            continue;
        }
        capped = true;
        let key = js(c.get("key"));
        if take <= 0.0 {
            let why = format!("harm {} on {key} over the cap of {cap}{}", records::fmt(h), if won { " (the rolls succeeded)" } else { "" });
            reject(&mut rejected, &mut finds, &c, why, "too-harsh");
            continue;
        }
        if c.has("delta") {
            set(&mut c, "delta", jnum(if d == "down" { -take } else { take }));
        } else {
            let cur = tracks[key.trim().to_lowercase().as_str()][0].as_f64().unwrap_or(0.0);
            set(&mut c, "set", jnum(if d == "down" { cur - take } else { cur + take }));
        }
        find(&mut finds, "too-harsh", format!("harm {} on {key} cut to {} (cap {cap})", records::fmt(h), records::fmt(take)));
        kept.push(c);
    }
    let mut ops = kept;
    if capped {
        fixes.push(fill(t("cap_note"), &[("cap", &cap.to_string())]));
    }

    // 3. too nice: a roll went against the hero and nothing cost anything
    if !bad.is_empty() && !ops.iter().any(|c| is_cost(c, tracks)) {
        let (o, amt, deg) = bad.iter().fold(&bad[0], |m, x| if x.1 > m.1 { x } else { m }); // python max keeps the first
        let action = s(o.get("action"));
        if let Some(track) = list("cost_tracks").into_iter().find(|k| tracks.get(*k).is_some()) {
            let up = has("harm_up", track);
            ops.push(obj(&[("op", J::s("stat")), ("key", J::s(track)), ("delta", jnum((if up { *amt } else { -amt }) as f64)),
                           ("why", J::s("referee: owed cost"))]));
            fixes.push(fill(t("owed_note"), &[("track", track), ("sign", if up { "+" } else { "-" }), ("n", &amt.to_string()), ("degree", deg)]));
        } else {
            nudges.push(fill(t("owed_nudge"), &[("degree", deg), ("action", &action)]));
        }
        find(&mut finds, "too-nice", format!("{deg} at '{action}' cost nothing"));
    }

    // 4. reward famine (resolution §6 sustained negative VelocityError)
    let effort = rolls.iter().filter(|o| !is_npc(o)).count() as f64;
    let mut gain = num(turn.get("code_gain")).unwrap_or(0.0);
    for c in ops.iter().filter(|c| matches!(c, J::Obj(_))) {
        let (k, v) = (js(c.get("key")).trim().to_lowercase(), jn(c.get("delta")));
        if jop(c) == "stat" && v.is_some_and(|v| v > 0.0) && (k == "dp" || (!has("harm_down", &k) && !has("harm_up", &k))) {
            gain += if k == "dp" { v.unwrap_or(0.0) } else { 1.0 };
        }
        if jop(c) == "item" && (c.get("new").is_some_and(J::truthy) || jn(c.get("qty")).unwrap_or(0.0) > 0.0) {
            gain += 1.0;
        }
    }
    let hist: Vec<Value> = f["history"].as_array().cloned().unwrap_or_default();
    let catches = |h: &Value| s(h.get("catches"));
    let hn = |h: &Value, k: &str| num(h.get(k)).unwrap_or(0.0);
    let mut win: Vec<&Value> = Vec::new();
    for h in hist.iter().rev() {
        if win.len() as i64 >= li(fr, "window") - 1 || catches(h).contains("famine") {
            break;
        }
        win.push(h);
    }
    let e_sum = effort + win.iter().map(|h| hn(h, "effort")).sum::<f64>();
    let g_sum = gain + win.iter().map(|h| hn(h, "gain")).sum::<f64>();
    let turns = (win.len() + 1).to_string();
    if win.len() as i64 + 1 >= li(fr, "window") && e_sum >= li(fr, "effort") as f64 && g_sum < li(fr, "floor") as f64 {
        let fdp = li(fr, "floor_dp");
        ops.push(obj(&[("op", J::s("stat")), ("key", J::s("dp")), ("delta", jnum(fdp as f64)), ("new", J::Bool(true)),
                       ("why", J::s("referee: fairness floor"))]));
        gain += fdp as f64;
        fixes.push(fill(t("floor_note"), &[("n", &fdp.to_string()), ("effort", &records::fmt(e_sum)), ("turns", &turns)]));
        nudges.push(fill(t("floor_nudge"), &[("turns", &turns)]));
        find(&mut finds, "famine", format!("{} efforts, gain {} in {turns} turns", records::fmt(e_sum), records::fmt(g_sum)));
    }

    // 5. status quo: no clock / thread / new fact (+ ARC-02 frozen hero arc)
    let mut moved = truthy(turn.get("code_moved"));
    for c in ops.iter().filter(|c| matches!(c, J::Obj(_))) {
        if matches!(jop(c), "row" | "section" | "append") && has("moved_files", js(c.get("file")).trim()) {
            moved = true;
        }
        if jop(c) == "stat" && js(c.get("key")).to_lowercase().contains("clock") {
            moved = true;
        }
    }
    let mut still = 0;
    for h in hist.iter().rev() {
        if hn(h, "moved") != 0.0 || catches(h).split(',').any(|x| x == "stall") {
            break;
        }
        still += 1;
    }
    if !moved && still + 1 >= li(l, "stall_turns") {
        let who = npc_list.iter().find(|x| x["dead"].as_bool() != Some(true) && !present.contains(&s(x.get("id"))))
            .map_or("someone with a stake".to_string(), |x| s(x.get("name")));
        nudges.push(fill(t("stall_clock"), &[("turns", &(still + 1).to_string())]));
        nudges.push(fill(t("stall_npc"), &[("name", &who)]));
        nudges.push(t("stall_event").to_string());
        find(&mut finds, "stall", format!("{} turns without a clock, thread or new fact", still + 1));
    }
    if let Some(arc) = f["arc_turn"].as_i64() {
        let w = li(l, "arc_window");
        let recent = &hist[hist.len().saturating_sub((w - 1).max(0) as usize)..];
        if n - arc >= w && !recent.iter().any(|h| catches(h).contains("arc-stall")) {
            let since = format!("T{arc:04}");
            nudges.push(fill(t("arc_nudge"), &[("since", &since)]));
            find(&mut finds, "arc-stall", format!("hero arc stage frozen since {since}"));
        }
    }

    // 6. wrong info on the page: dead NPC acting, a stranger named, a misspelt name, an NPC using a fact it never learned
    let intents = arr("intents");
    for it in &intents {
        if let Some(x) = npcs.get(&id_of(&s(it.get("npc")))).filter(|x| x["dead"].as_bool() == Some(true)) {
            let name = s(x.get("name"));
            find(&mut finds, "wrong-info", format!("{} is dead but acted", s(x.get("id"))));
            says.push(fill(t("say_dead"), &[("name", &name)]));
            nudges.push(fill(t("dead_nudge"), &[("name", &name)]));
        }
    }
    let shown = s(turn.get("scene"));
    let sw = words(&uncorrected(&shown));
    let player: BTreeSet<String> = words(&s(turn.get("player"))).into_iter().map(|(w, _)| w.to_lowercase()).collect();
    let exact: BTreeSet<&str> = sw.iter().map(|(w, _)| w.as_str()).collect();
    let first = |x: &Value| words(&s(x.get("name"))).into_iter().next().map(|(w, _)| w).unwrap_or_default();
    let mut firsts: BTreeMap<String, usize> = BTreeMap::new();
    for x in &npc_list {
        *firsts.entry(first(x)).or_default() += 1;
    }
    // paid run 12-16: the turn that introduces an NPC also records the meeting (STATE present, a KNOWLEDGE row); the
    // save is read before that commit, so this turn's own changes count as known (no "still a stranger" correction)
    let mut met: Vec<String> = Vec::new();
    for c in changes {
        let (op, vals) = (js(c.get("op")), c.get("values").filter(|v| matches!(v, J::Obj(_))));
        if op == "field" && js(c.get("key")).to_lowercase() == "present" {
            if let Some(J::Str(v)) = c.get("value") { met.push(v.clone()); }
        } else if op == "row" && js(c.get("file")).ends_with("KNOWLEDGE.md")
            && js(vals.and_then(|v| v.get("class"))).to_lowercase() != "gm-secret" {
            if let Some(J::Obj(o)) = vals {
                met.extend(o.iter().filter_map(|(_, v)| if let J::Str(t) = v { Some(t.clone()) } else { None }));
            }
        }
    }
    let met = met.join(" ").to_lowercase();
    for x in &npc_list {
        let (w, id) = (first(x), s(x.get("id")));
        if w.len() >= 3 && firsts[&w] == 1 && exact.contains(w.as_str()) && !player.contains(&w.to_lowercase()) && !present.contains(&id)
            && x["known"].as_bool() != Some(true) && x["dead"].as_bool() != Some(true)
            && !met.contains(&id) && !met.contains(&s(x.get("name")).to_lowercase()) {
            find(&mut finds, "wrong-info", format!("narration names {id}, whom the hero never met"));
            says.push(fill(t("say_unknown"), &[("name", &s(x.get("name")))]));
        }
    }
    let mut names: BTreeMap<String, String> = BTreeMap::new();
    for nm in npc_list.iter().map(|x| s(x.get("name"))).chain([s(f.get("hero"))]) {
        for (w, _) in words(&nm) {
            if w.len() >= 4 {
                names.insert(w.to_lowercase(), w);
            }
        }
    }
    let proper: BTreeSet<String> = f["proper"].as_array().map(|a| a.iter().map(vs).collect()).unwrap_or_default();
    let mut seen = BTreeSet::new();
    for (w, mid) in &sw {
        let lw = w.to_lowercase();
        if !mid || !w.as_bytes()[0].is_ascii_uppercase() || w.len() < 4 || names.contains_key(&lw) || proper.contains(&lw)
            || has("name_stop", &lw) || player.contains(&lw) || seen.contains(&lw) {
            continue;
        }
        let near: Vec<&String> = names.keys().filter(|k| lev(&lw, k) == 1).collect();
        if near.len() == 1 {
            let right = names[near[0]].clone();
            seen.insert(lw);
            find(&mut finds, "wrong-info", format!("narration spells {right} as {w}"));
            says.push(fill(t("say_drift"), &[("right", &right), ("wrong", w)]));
        }
    }
    let know: Vec<(String, String, BTreeSet<String>)> = f["know"].as_array().map(|a| a.iter().map(|r| {
        (s(r.get("owner")), s(r.get("cls")), r["keys"].as_array().map(|k| k.iter().map(vs).collect()).unwrap_or_default())
    }).collect()).unwrap_or_default();
    for it in &intents {
        let nid = id_of(&s(it.get("npc")));
        let said: BTreeSet<String> = toks(&format!("{} {}", s(it.get("says")), s(it.get("does")))).into_iter().filter(|k| k.len() >= 4).collect();
        let own: Vec<&BTreeSet<String>> = know.iter().filter(|r| r.0 == nid).map(|r| &r.2).collect();
        for (owner, cls, ks) in &know {
            if *owner == nid || cls == "player-visible" || ks.len() < 3 || 5 * said.intersection(ks).count() < 4 * ks.len() {
                continue;
            }
            if own.iter().any(|o| !o.is_empty() && 5 * ks.intersection(o).count() >= 3 * ks.len().min(o.len())) {
                continue;
            }
            find(&mut finds, "wrong-info", format!("{nid} used a fact it never learned ({owner}, {cls})"));
            let name = npcs.get(&nid).map_or(nid.clone(), |x| s(x.get("name")));
            says.push(fill(t("say_leak"), &[("name", &name)]));
            break;
        }
    }

    // 7. agency breaks the existing guard caught: logged here too
    for a in arr("agency") {
        find(&mut finds, "agency", vs(&a));
    }

    let kinds: BTreeSet<String> = finds.iter().map(|x| s(x.get("kind"))).collect();
    let fix: String = records::clean(&fixes.join("; ")).chars().take(160).collect();
    // sorted keys: python writes the same order, so a new REFEREE.md gets the same columns in both apps
    let row = obj(&[("catches", J::s(&if kinds.is_empty() { "-".to_string() } else { kinds.into_iter().collect::<Vec<_>>().join(",") })),
                    ("effort", J::s(&records::fmt(effort))), ("fix", J::s(if fix.is_empty() { "-" } else { &fix })),
                    ("gain", J::s(&records::fmt(gain))), ("moved", J::s(if moved { "1" } else { "0" }))]);
    ops.push(obj(&[("op", J::s("row")), ("file", J::s("REFEREE.md")), ("values", row.clone()), ("why", J::s("referee"))]));
    let note = if fixes.is_empty() { String::new() } else { fill(t("note"), &[("fixes", &fixes.join("; "))]) };
    Review { ops, rejected, findings: finds, nudges, say: says.into_iter().find(|x| !shown.contains(x.as_str())).unwrap_or_default() /* never the same correction twice running */, note, row }
}

// ---------------------------------------------------------------- app glue

pub fn check(root: &Path, turn: &Value, changes: &[J], lvl: &str) -> Review {
    review(turn, changes, &facts(root), lvl)
}

/// The nudges + the in-story correction into the next turn's Director prep (crew::prep_text renders dept "referee").
// ---------------------------------------------------------------- skill audit (skillfx.md must-fix 8)

fn norm(s: &str) -> String {
    toks(s).into_iter().collect::<BTreeSet<_>>().into_iter().collect::<Vec<_>>().join(" ")
}

/// 'res crow favour -1; roll perceive +2' -> {'res crow favour': 1, 'roll perceive': 2} (sizes by part).
fn shape_nums(shape: &str) -> BTreeMap<String, f64> {
    let mut out = BTreeMap::new();
    for part in shape.split(';') {
        let t = part.trim_end();
        let Some(ws) = t.rfind(char::is_whitespace) else { continue };
        let numtok = &t[ws + 1..];
        let body = numtok.strip_prefix(['+', '-']).unwrap_or(numtok);
        let (a, b) = body.split_once('.').map_or((body, None), |(a, b)| (a, Some(b)));
        let digits = |x: &str| !x.is_empty() && x.bytes().all(|c| c.is_ascii_digit());
        if !digits(a) || b.is_some_and(|b| !digits(b)) {
            continue;
        }
        if let Ok(v) = numtok.parse::<f64>() {
            out.insert(t[..ws].trim().to_lowercase(), v.abs());
        }
    }
    out
}

/// Pure: this commit's skill events ({kind invoke|use, skill, reason, shape, prec}) + modifier notes against the
/// SKILLLOG history ([{kind, skill, reason, day}]) -> {findings, nudges}. Twin: skill_review (cfg = R skill).
pub fn skill_review(events: &[Value], notes: &[Value], log: &[Value], day: &str, cfg: Option<&Value>) -> Value {
    let c = cfg.unwrap_or(&r()["skill"]);
    let ci = |k: &str| c[k].as_f64().unwrap_or(0.0);
    let (mut finds, mut nudges) = (vec![], vec![]);
    let today = log.iter().filter(|h| s(h.get("kind")) == "invoke" && s(h.get("day")) == day).count();
    let inv: Vec<&Value> = events.iter().filter(|e| s(e.get("kind")) == "invoke").collect();
    let ipd = ci("invokes_per_day") as usize;
    if !inv.is_empty() && today + inv.len() > ipd {
        let n = (today + inv.len()).to_string();
        finds.push(json!({"kind": "invoke-rate", "detail": format!("{n} invokes on day {day}")}));
        nudges.push(fill(t("invoke_rate"), &[("n", &n), ("max", &ipd.to_string())]));
    }
    let w = ci("reason_window") as usize;
    let mut recent: Vec<String> = log[log.len().saturating_sub(w)..].iter()
        .filter(|h| s(h.get("kind")) == "invoke").map(|h| norm(&s(h.get("reason")))).collect();
    for e in &inv {
        let rr = norm(&s(e.get("reason")));
        let cnt = recent.iter().filter(|x| **x == rr).count();
        if !rr.is_empty() && (cnt + 1) as f64 >= ci("same_reason") {
            let sk = s(e.get("skill"));
            finds.push(json!({"kind": "invoke-reason", "detail": format!("{sk}: the same reason {}x", cnt + 1)}));
            nudges.push(fill(t("invoke_reason"), &[("skill", &sk)]));
            break;
        }
        recent.push(rr);
    }
    for e in events {
        if s(e.get("kind")) != "use" || !truthy(e.get("prec")) {
            continue;
        }
        let (a, b) = (shape_nums(&s(e.get("prec"))), shape_nums(&s(e.get("shape"))));
        for (k, av) in &a {
            let Some(bv) = b.get(k) else { continue };
            let (lo, hi) = (av.min(*bv), av.max(*bv));
            if hi >= ci("drift_min") && hi >= ci("drift_ratio") * lo.max(1.0) {
                let sk = s(e.get("skill"));
                let (was, now) = (records::fmt(*av), records::fmt(*bv));
                finds.push(json!({"kind": "precedent-drift", "detail": format!("{sk}: {k} {was} -> {now}")}));
                nudges.push(fill(t("drift_nudge"), &[("skill", &sk), ("what", k), ("was", &was), ("now", &now)]));
                break;
            }
        }
    }
    // combinatorial-skills.md phase 2: a combo leaned on every beat / fusions piling up -> soft findings, no punishment
    let cut = |x: String| x.chars().take(60).collect::<String>();
    let cw = ci("combo_window") as usize;
    let mut recent: Vec<String> = log[log.len().saturating_sub(cw)..].iter()
        .filter(|h| s(h.get("kind")) == "combo").map(|h| cut(s(h.get("skill")))).collect();
    for e in events.iter().filter(|e| s(e.get("kind")) == "combo") {
        let k = cut(s(e.get("skill")));
        let n = recent.iter().filter(|x| **x == k).count() + 1;
        if n as f64 >= ci("combo_repeat") {
            finds.push(json!({"kind": "combo-loop", "detail": format!("{k}: {n}x running")}));
            nudges.push(fill(t("combo_loop"), &[("skill", &k), ("n", &n.to_string())]));
            break;
        }
        recent.push(k);
    }
    let fu = events.iter().filter(|e| s(e.get("kind")) == "fuse").count();
    let fday = log.iter().filter(|h| s(h.get("kind")) == "fuse" && s(h.get("day")) == day).count();
    if fu > 0 && (fday + fu) as f64 > ci("fuses_per_day") {
        let n = (fday + fu).to_string();
        finds.push(json!({"kind": "fuse-rate", "detail": format!("{n} fusions on day {day}")}));
        nudges.push(fill(t("fuse_rate"), &[("n", &n), ("day", day), ("max", &(ci("fuses_per_day") as i64).to_string())]));
    }
    let mut seen = BTreeSet::new();
    for n in notes {
        let x = s(Some(n));
        if seen.insert(x.clone()) {
            finds.push(json!({"kind": "mod-stack", "detail": x.chars().take(120).collect::<String>()}));
        }
    }
    json!({"findings": finds, "nudges": nudges})
}

/// SKILLLOG.md rows (code-written: one per invoke / skill use).
pub fn skill_log(root: &Path) -> Vec<Value> {
    let f = r()["skill"]["log"].as_str().unwrap_or("SKILLLOG.md");
    rows(&read(root, f), &["kind", "skill", "day"]).into_iter().map(|m| json!(m)).collect()
}

/// skill_review over the save's log -> {findings, nudges, ops (this commit's SKILLLOG rows, J in python key order)}.
pub fn skill_audit(root: &Path, events: &[Value], notes: &[Value], day: i64) -> J {
    if events.is_empty() && notes.is_empty() {
        return J::from(&json!({"findings": [], "nudges": [], "ops": []}));
    }
    let day = day.to_string();
    let got = skill_review(events, notes, &skill_log(root), &day, None);
    let f = r()["skill"]["log"].as_str().unwrap_or("SKILLLOG.md");
    let cl = |e: &Value, k: &str, n: usize| J::Str(records::clean(&s(e.get(k))).chars().take(n).collect());
    let ops: Vec<J> = events.iter().map(|e| J::Obj(vec![
        ("op".into(), J::s("row")), ("file".into(), J::s(f)), ("why".into(), J::s("referee")),
        ("values".into(), J::Obj(vec![("kind".into(), J::Str(s(e.get("kind")))), ("skill".into(), cl(e, "skill", 60)),
                                      ("reason".into(), cl(e, "reason", 120)), ("shape".into(), cl(e, "shape", 120)),
                                      ("day".into(), J::Str(day.clone()))]))])).collect();
    J::Obj(vec![("findings".into(), J::from(&got["findings"])), ("nudges".into(), J::from(&got["nudges"])), ("ops".into(), J::Arr(ops))])
}

/// The scene without the app's own correction lines: they name the thing they correct, so reading them back asked for the
/// same correction every turn (12-25: 26 of 58 scenes). Twin: python referee.uncorrected.
pub fn uncorrected(scene: &str) -> String {
    scene.split('\n').filter(|l| !l.contains(t("say_head"))).collect::<Vec<_>>().join("\n")
}

/// What the storyteller is told when the player digs at a fact still hidden (records::asks_secret).
pub fn hidden_note() -> String { t("hidden_note").to_string() }

/// The in-story correction when the story paid the hero more than code allowed (needs::gain_guard).
pub fn say_purse(have: i64, coin: &str) -> String {
    fill(t("say_purse"), &[("have", &have.to_string()), ("coin", coin)])
}

/// The in-story correction when the story agreed to a gain only the player's words made (needs::claim_guard).
pub fn say_claim(name: &str) -> String {
    fill(t("say_claim"), &[("name", name)])
}

/// B4b: the in-story correction when the story had the hero wear a ware not owned. Twin: python referee.say_unowned.
pub fn say_unowned(name: &str) -> String {
    fill(t("say_unowned"), &[("name", name)])
}

pub fn commit(root: &Path, next_turn: i64, rep: &Review) {
    if !rep.nudges.is_empty() || !rep.say.is_empty() {
        crate::social::crew::put_prep(root, next_turn, "referee", &J::from(&json!({"pushes": rep.nudges, "say": rep.say})));
    }
}

/// /audit: every REFEREE.md row that caught something, oldest first.
pub fn audit_lines(root: &Path) -> Vec<String> {
    rows(&read(root, "REFEREE.md"), &["catches"]).into_iter()
        .filter(|c| !matches!(c.get("catches").map(String::as_str), None | Some("") | Some("-")))
        .map(|c| format!("{}  {}  — {}", c.get("turn").map_or("?", String::as_str), c["catches"], c.get("fix").map_or("-", String::as_str)))
        .chain(crate::memory::guard::audit_lines(root)) // content-guard.md: the content guard's refusals (GUARD.md)
        .collect()
}

// ---------------------------------------------------------------- the 30 s gate (metrics.log)

fn r2(v: f64) -> f64 {
    (v * 100.0 + 0.5).floor() / 100.0
}

fn stats(xs: &[f64]) -> Value {
    if xs.is_empty() {
        return json!({"n": 0, "mean": 0.0, "worst": 0.0});
    }
    let sum: f64 = xs.iter().sum();
    json!({"n": xs.len(), "mean": r2(sum / xs.len() as f64), "worst": r2(xs.iter().cloned().fold(f64::MIN, f64::max))})
}

/// Per-turn timing from metrics.log lines: full scene (`secs`) and first text (`first_secs`), overall and per mode.
pub fn speed(lines: &[&str], slug: &str) -> Value {
    let (mut full, mut first, mut by) = (Vec::new(), Vec::new(), BTreeMap::<String, Vec<f64>>::new());
    for ln in lines {
        let Ok(r) = serde_json::from_str::<Value>(ln) else { continue };
        let Some(sec) = num(r.get("secs")).filter(|_| r.is_object()) else { continue };
        if !slug.is_empty() && r.get("campaign").and_then(|v| v.as_str()) != Some(slug) {
            continue;
        }
        full.push(sec);
        if let Some(x) = num(r.get("first_secs")) {
            first.push(x);
        }
        let mode = if truthy(r.get("mode")) { s(r.get("mode")) } else { "?".into() };
        let key = if truthy(r.get("crew")) { format!("{mode}/{}", s(r.get("crew"))) } else { mode };
        by.entry(key).or_default().push(sec);
    }
    let gate = r()["speed_gate_secs"].clone();
    let g = gate.as_f64().unwrap_or(30.0);
    let by: Map<String, Value> = by.iter().map(|(k, v)| (k.clone(), stats(v))).collect();
    json!({"gate": gate, "full": stats(&full), "first": stats(&first), "over": full.iter().filter(|x| **x > g).count(), "by_mode": by})
}

pub fn speed_lines(path: Option<&Path>, slug: &str) -> Vec<String> {
    let p = path.map(Path::to_path_buf).or_else(|| crate::core::config::user_home().map(|h| h.join(".rpgtui").join("metrics.log")));
    let text = p.and_then(|p| std::fs::read(p).ok()).map(|b| String::from_utf8_lossy(&b).into_owned()).unwrap_or_default();
    let sp = speed(&text.lines().collect::<Vec<_>>(), slug);
    let pf = |v: &Value| records::py_float(v.as_f64().unwrap_or(0.0));
    if sp["full"]["n"].as_u64() == Some(0) {
        return vec!["Speed: no timed turns yet.".into()];
    }
    let mut out = vec![format!("Speed: {} turns, scene mean {}s / worst {}s, {} over the {}s gate", sp["full"]["n"],
                               pf(&sp["full"]["mean"]), pf(&sp["full"]["worst"]), sp["over"], sp["gate"])];
    if sp["first"]["n"].as_u64() != Some(0) {
        out.push(format!("  first text mean {}s / worst {}s", pf(&sp["first"]["mean"]), pf(&sp["first"]["worst"])));
    }
    for (k, v) in sp["by_mode"].as_object().into_iter().flatten() {
        out.push(format!("  {k}: {} turns, mean {}s / worst {}s", v["n"], pf(&v["mean"]), pf(&v["worst"])));
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    const V: &str = include_str!("../../../python/rpgtui/data/referee_vectors.json");

    #[test]
    fn referee_vectors() {
        let v: Value = serde_json::from_str(V).unwrap();
        let vj = J::parse(V).unwrap(); // the change lists in file order (python dict order)
        let Some(J::Arr(cases_j)) = vj.get("cases") else { panic!("cases") };
        for (c, cj) in v["cases"].as_array().unwrap().iter().zip(cases_j) {
            let changes = match cj.get("turn").and_then(|t| t.get("changes")) { Some(J::Arr(a)) => a.clone(), _ => vec![] };
            let got = review(&c["turn"], &changes, &c["facts"], c["level"].as_str().unwrap());
            assert_eq!(got.to_value(), c["expect"], "{}", c["name"]);
        }
        let lines: Vec<&str> = v["speed"]["lines"].as_array().unwrap().iter().map(|x| x.as_str().unwrap()).collect();
        assert_eq!(speed(&lines, ""), v["speed"]["expect"]);
        assert_eq!(speed(&lines, "a"), v["speed"]["expect_a"]);
    }

    #[test]
    fn referee_helpers() {
        assert_eq!(lev("npc:ann-vy", "npc:ann-vey"), 1);
        assert_eq!(lev("kitten", "sitting"), 3);
        assert_eq!(lead_num(" 12/5"), Some(12.0));
        assert_eq!(lead_num("x"), None);
        let w: Vec<(String, bool)> = words("He said \"Mira\" and Kael");
        assert_eq!(w.iter().map(|(a, b)| (a.as_str(), *b)).collect::<Vec<_>>(),
                   vec![("He", false), ("said", true), ("Mira", false), ("and", false), ("Kael", true)]);
    }

    #[test]
    fn referee_facts_fixture() {
        let d = std::env::temp_dir().join(format!("lbref-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(&d).unwrap();
        let files = [
            ("STATE.md", "| field | value |\n|---|---|\n| tracks | health=4/5, stress=1/6 |\n| dp | 0 |\n| absolute_day | 12 |\n"),
            ("CHARACTER.md", "| field | value |\n|---|---|\n| name | Kael Dorn |\n\n| item | qty | kind | slot | note |\n|---|---|---|---|---|\n| Rope | 1 | tool | pack | |\n\n## Arc\n- stage: denial [T0003]\n"),
            ("NPCS.md", "## npc:ann-vey\n| name | Ann Vey |\n\n## npc:marcen\nstatus: dead [T0100]\n"),
            ("JOURNAL.md", "- [T0002] day 2 — met Ann Vey at the Harrow inn.\n"),
            ("KNOWLEDGE.md", "| owner | status | content | class | turn |\n|---|---|---|---|---|\n| @protagonist | known | the ledger is buried in the cellar vault | gm-secret | T0002 |\n"),
        ];
        for (rel, text) in files {
            std::fs::write(d.join(rel), text).unwrap();
        }
        let f = facts(&d);
        assert_eq!(f["tracks"], json!({"health": [4, 5], "stress": [1, 6]}));
        assert_eq!(f["clock"], json!({"absolute_day": 12}));
        assert_eq!(f["items"], json!(["rope"]));
        assert_eq!(f["arc_turn"], json!(3));
        assert_eq!(f["hero"], json!("Kael Dorn"));
        assert_eq!(f["npcs"][0], json!({"id": "npc:ann-vey", "name": "Ann Vey", "dead": false, "known": true}));
        assert_eq!(f["npcs"][1]["dead"], json!(true));
        assert_eq!(f["know"][0]["keys"], json!(["buried", "cellar", "ledger", "vault"]));
        assert!(f["proper"].as_array().unwrap().contains(&json!("harrow")));
        { // test 1c: an unmet NPC in the crew's preparation is shown by role only (python _fixture_check twin)
            let d2 = d.join("unmet");
            std::fs::create_dir_all(&d2).unwrap();
            for (rel, text) in files { std::fs::write(d2.join(rel), text).unwrap(); }
            let npcs = format!("{}\n## npc:yao-shenlu\nidentity: Emperor Yao Shenlu, 61, Son of Heaven\n", files.iter().find(|(r, _)| *r == "NPCS.md").unwrap().1);
            std::fs::write(d2.join("NPCS.md"), npcs).unwrap();
            let prep = "OFF-SCREEN npc:yao-shenlu: Yao Shenlu signs an edict. Ann Vey sells silk.";
            let u = "someone the hero has not met (Emperor, 61, Son of Heaven)";
            assert_eq!(mask_unmet(&d2, prep, ""), format!("OFF-SCREEN {u}: {u} signs an edict. Ann Vey sells silk."));
            assert_eq!(mask_unmet(&d2, prep, "I bow to Yao Shenlu."), prep);
            assert_eq!(mask_unmet(&d2, "", ""), "");
        }
        let changes = vec![J::parse(r#"{"op": "party", "act": "join", "npc": "npc:marcen"}"#).unwrap()];
        let rep = check(&d, &json!({"turn": 4, "rolls": [{"actor": "@protagonist", "action": "x", "degree": "failure"}]}), &changes, "fair");
        let out = records::apply(&d, &rep.ops, &json!({"rejected": rep.rejected})).unwrap();
        assert_eq!(out.rejected.len(), 1);
        assert!(std::fs::read_to_string(d.join("STATE.md")).unwrap().contains("stress=3/6"));
        assert_eq!(facts(&d)["history"][0]["catches"], json!("too-nice,wrong-info"));
        assert!(audit_lines(&d)[0].starts_with("T0001"));
        let _ = std::fs::remove_dir_all(&d);
    }
}
