//! Situational difficulty (docs/features/situational-difficulty.md, Phase 2e). The New Game dial (difficulty.rs) is
//! the world's BASELINE harshness; this shifts each hero check from facts in the save, never from AI whim: condition
//! (hunger / fatigue via needs, wounds), gear, preparation vs rushing, who present is for / against the hero
//! (RELATIONSHIPS.md) and grudges with a live thread (THREADS.md). Bounded (cap); a prepared, rested, skilled hero is
//! never pushed past the baseline; the best roll always still wins; rewards are never touched.
//!
//! Turn order: difficulty::apply -> needs::apply -> situation::apply -> pipeline::roll_checks. The needs penalty is
//! counted inside the cap, never applied twice; it comes from the hook `set_needs` (main wires
//! `situation::set_needs(|r| needs::roll_penalty(r, None))`; unset = 0). Twin: python rpgtui/social/situation.py.
#![allow(dead_code)] // the orchestrator wires the callers (engine / main)
use crate::{items::charsheet, core::clock, world::difficulty, power::ladder, power::practice, core::records};
use serde_json::{json, Value};
use std::path::Path;
use std::sync::OnceLock;

fn d() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| crate::ai::prompts::resolve_tree(serde_json::from_str(include_str!("../../../python/rpgtui/data/situation.json")).expect("situation.json")))
}

fn dial() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| crate::ai::prompts::resolve_tree(serde_json::from_str(include_str!("../../../python/rpgtui/data/difficulty.json")).expect("difficulty.json")))
}

fn attr_words() -> &'static Vec<String> {
    static W: OnceLock<Vec<String>> = OnceLock::new();
    W.get_or_init(|| {
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/practice.json")).expect("practice.json");
        strs(&v["attribute_words"])
    })
}

type NeedsFn = fn(&Path) -> i64;
static NEEDS: OnceLock<NeedsFn> = OnceLock::new();

/// Wire the needs penalty once at startup (needs::roll_penalty(root, None)).
pub fn set_needs(f: NeedsFn) {
    let _ = NEEDS.set(f);
}

// ---------------------------------------------------------------- small helpers

fn n(k: &str) -> i64 { d()[k].as_i64().unwrap_or(0) }
fn f64_of(k: &str) -> f64 { d()[k].as_f64().unwrap_or(0.0) }
fn strs(v: &Value) -> Vec<String> { v.as_array().into_iter().flatten().filter_map(|x| x.as_str().map(String::from)).collect() }
fn txt(sec: &str, k: &str) -> &'static str { d()[sec][k].as_str().unwrap_or("") }

fn read(root: &Path, rel: &str) -> String {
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

fn num(s: &str) -> Option<f64> {
    let s = s.trim();
    if s.is_empty() || !s.chars().all(|c| "+-.0123456789".contains(c)) || !s.chars().any(|c| c.is_ascii_digit()) {
        return None;
    }
    s.parse().ok()
}

fn fill(t: &str, v: &[(&str, String)]) -> String {
    let mut s = t.to_string();
    for (k, x) in v {
        s = s.replace(&format!("{{{k}}}"), x);
    }
    s
}

fn alnum_words(s: &str) -> Vec<String> {
    s.to_lowercase().chars().map(|c| if c.is_ascii_lowercase() || c.is_ascii_digit() { c } else { ' ' }).collect::<String>()
        .split_whitespace().map(String::from).collect()
}

fn toks(text: &str) -> String {
    format!(" {} ", alnum_words(text).join(" "))
}

/// An id or a name -> the RELATIONSHIPS key ("Garrick Vale" -> npc:garrick-vale).
pub(crate) fn key(npc: &str) -> String {
    let n = npc.trim().to_lowercase();
    if n.contains(':') || n.starts_with('@') { n } else { format!("npc:{}", charsheet::slug(&n)) }
}

/// npc:garrick-vale -> Garrick Vale; a plain name stays as written.
pub fn name_of(npc: &str) -> String {
    let s = npc.trim();
    let Some((_, rest)) = s.split_once(':') else { return s.to_string() };
    rest.replace(['-', '_'], " ").split_whitespace().map(|w| {
        let mut c = w.chars();
        c.next().map(|f| f.to_uppercase().collect::<String>() + c.as_str()).unwrap_or_default()
    }).collect::<Vec<_>>().join(" ")
}

fn variants(npc: &str) -> Vec<String> {
    let k = key(npc);
    let words = alnum_words(k.split_once(':').map_or(k.as_str(), |(_, r)| r));
    let mut out = vec![alnum_words(&k).join(" ")];
    if !words.is_empty() {
        out.push(words.join(" "));
        if words[0].len() >= 4 {
            out.push(words[0].clone());
        }
    }
    out
}

fn is_sep(line: &str) -> bool {
    let s = line.trim();
    s.starts_with('|') && s.contains('-') && s.chars().all(|c| "|-: ".contains(c))
}

type Row = Vec<(String, String)>;

fn get<'a>(r: &'a Row, k: &str) -> &'a str {
    r.iter().rev().find(|(x, _)| x == k).map_or("", |(_, v)| v.as_str())
}

/// Table rows under the last header that has all `need` columns (rows after a blank line still count).
fn rows(text: &str, need: &[&str]) -> Vec<Row> {
    let lines: Vec<&str> = text.split('\n').collect();
    let (mut head, mut out): (Option<Vec<String>>, Vec<Row>) = (None, Vec::new());
    for (i, ln) in lines.iter().enumerate() {
        let s = ln.trim();
        if !s.starts_with('|') || is_sep(ln) {
            continue;
        }
        if i + 1 < lines.len() && is_sep(lines[i + 1]) {
            let h: Vec<String> = records::cells(ln).into_iter().map(|c| c.to_lowercase()).collect();
            head = need.iter().all(|k| h.iter().any(|x| x == k)).then_some(h);
            continue;
        }
        if let Some(h) = &head {
            let c = records::cells(ln);
            let mut r: Row = h.iter().enumerate().map(|(j, k)| (k.clone(), c.get(j).cloned().unwrap_or_default())).collect();
            r.push(("_line".into(), s.to_string()));
            out.push(r);
        }
    }
    out
}

// ---------------------------------------------------------------- facts from the save

pub struct Wounds { pub key: String, pub cur: i64, pub max: i64, pub n: i64 }
pub struct Thread { pub id: String, pub opened: i64, pub toks: String }
type Axes = Vec<(String, f64)>;

pub struct Facts {
    pub turn: i64,
    pub hero: String,
    pub warn_turns: i64,
    pub needs: i64,
    pub wounds: Option<Wounds>,
    pub present: Vec<String>,
    pub rels: Vec<(String, Axes)>,
    pub threads: Vec<Thread>,
    pub gear_toks: String,
    pub ledger: Vec<practice::Row>,
    pub dress: Option<Value>, // appearance-dress.md: the hero's look vs this place's dress code (None = neutral)
}

/// {source id (lower): axes} toward the hero; latest non-blank cell per axis wins.
fn relations(root: &Path, hero: &str) -> Vec<(String, Axes)> {
    let tg = ["@protagonist".to_string(), "hero".to_string(), hero.to_lowercase()];
    let axes: Vec<String> = d()["rel_axes"].as_object().map(|m| m.keys().cloned().collect()).unwrap_or_default();
    let mut out: Vec<(String, Axes)> = Vec::new();
    for r in rows(&read(root, "RELATIONSHIPS.md"), &["source", "target"]) {
        if !tg.contains(&get(&r, "target").trim().to_lowercase()) {
            continue;
        }
        let src = get(&r, "source").trim().to_lowercase();
        let i = match out.iter().position(|(s, _)| *s == src) {
            Some(i) => i,
            None => { out.push((src, Vec::new())); out.len() - 1 }
        };
        for a in &axes {
            if let Some(v) = num(get(&r, a)) {
                let ax = &mut out[i].1;
                match ax.iter_mut().find(|(k, _)| k == a) {
                    Some(x) => x.1 = v,
                    None => ax.push((a.clone(), v)),
                }
            }
        }
    }
    out
}

fn threads(root: &Path) -> Vec<Thread> {
    let mut by: Vec<(String, Row)> = Vec::new();
    for r in rows(&read(root, "THREADS.md"), &["id", "status"]) {
        let id = get(&r, "id").trim().to_string();
        if id.is_empty() {
            continue;
        }
        match by.iter_mut().find(|(k, _)| *k == id) {
            Some(x) => x.1 = r,
            None => by.push((id, r)),
        }
    }
    let closed = strs(&d()["closed_status"]);
    by.into_iter().filter_map(|(id, r)| {
        let st = get(&r, "status").trim().to_lowercase().split_whitespace().next().unwrap_or("").to_string();
        (!closed.contains(&st)).then(|| Thread { id, opened: int(get(&r, "opened")), toks: toks(get(&r, "_line")) })
    }).collect()
}

/// The first health track in STATE `tracks` ("health=4/6") with what it costs.
pub fn wounds(tracks: &str) -> Option<Wounds> {
    for part in tracks.split([',', ';']) {
        let p = part.trim();
        for k in strs(&d()["health_tracks"]) {
            if !p.to_lowercase().starts_with(&k) {
                continue;
            }
            let rest = p.get(k.len()..).unwrap_or("").trim_start();
            let Some(rest) = rest.strip_prefix('=').or_else(|| rest.strip_prefix(':')) else { continue };
            let r = rest.trim_start();
            let a: String = r.chars().take_while(|c| c.is_ascii_digit()).collect();
            let r = r[a.len()..].trim_start();
            let Some(r) = r.strip_prefix('/') else { continue };
            let b: String = r.trim_start().chars().take_while(|c| c.is_ascii_digit()).collect();
            let (Ok(cur), Ok(max)) = (a.parse::<i64>(), b.parse::<i64>()) else { continue };
            let n = d()["wounds"].as_array().into_iter().flatten()
                .find(|w| max > 0 && cur * 100 <= max * w[0].as_i64().unwrap_or(0)).map_or(0, |w| w[1].as_i64().unwrap_or(0));
            return Some(Wounds { key: k, cur, max, n });
        }
    }
    None
}

/// Everything assess() reads, gathered once per plan. `needs_penalty` None = the wired needs hook (or 0).
pub fn facts(root: &Path, needs_penalty: Option<i64>) -> Facts {
    let has = crate::core::store::is_file(&root.join("STATE.md"));
    let st = if has { records::state_map_text(&read(root, "STATE.md")) } else { Vec::new() };
    let sg = |k: &str| st.iter().find(|(x, _)| x == k).map_or(String::new(), |(_, v)| v.clone());
    let hero = if has { practice::hero_id(root) } else { "hero".into() };
    let sheet = charsheet::parse(root);
    let present: Vec<String> = sg("present").trim_matches('"').split([',', ';']).map(|x| x.trim().trim_matches('"').to_string())
        .filter(|x| !x.is_empty() && !["none", "-", "nobody"].contains(&x.to_lowercase().as_str())).collect();
    let level = difficulty::read(root);
    let items: Vec<String> = sheet.items.iter().map(|i| i.item.clone()).collect();
    Facts {
        turn: int(&sg("last_turn")) + 1,
        warn_turns: dial()["levels"][level]["warn_turns"].as_i64().unwrap_or(2),
        needs: needs_penalty.unwrap_or_else(|| NEEDS.get().map_or(0, |f| f(root))),
        wounds: wounds(&sg("tracks")),
        present,
        rels: relations(root, &hero),
        threads: threads(root),
        gear_toks: toks(&format!("{} {}", items.join(" "), sg("resources"))),
        ledger: practice::ledger_text(&read(root, practice::ledger_file())).into_iter().filter(|r| r.actor == hero).collect(),
        dress: if has { crate::social::appearance::fit(root, None, None) } else { None },
        hero,
    }
}

fn ax_get(ax: &Axes, k: &str) -> f64 {
    ax.iter().find(|(x, _)| x == k).map_or(0.0, |(_, v)| *v)
}

/// ("ally" | "hostile" | "", axes) of an NPC toward the hero.
pub fn disposition<'a>(f: &'a Facts, npc: &str) -> (&'static str, Option<&'a Axes>) {
    let find = |k: &str| f.rels.iter().find(|(s, a)| s == k && !a.is_empty()).map(|(_, a)| a);
    let Some(ax) = find(&key(npc)).or_else(|| find(&npc.trim().to_lowercase())) else { return ("", None) };
    let mut ws: Vec<(&String, &Value)> = d()["rel_axes"].as_object().map(|m| m.iter().collect()).unwrap_or_default();
    ws.sort_by(|a, b| a.0.cmp(b.0));
    let s: f64 = ws.iter().fold(0.0, |acc, (k, w)| acc + ax_get(ax, k) * w.as_f64().unwrap_or(0.0));
    (if s >= f64_of("ally_at") { "ally" } else if s <= f64_of("hostile_at") { "hostile" } else { "" }, Some(ax))
}

fn grudge_axes(ax: &Axes) -> bool {
    ax_get(ax, "trust") <= f64_of("grudge_trust_at") || ax_get(ax, "rivalry") >= f64_of("grudge_rivalry_at")
}

fn thread_for<'a>(f: &'a Facts, npc: &str) -> Option<&'a Thread> {
    let vs = variants(npc);
    f.threads.iter().find(|t| vs.iter().any(|v| t.toks.contains(&format!(" {v} "))))
}

pub fn is_hero(f: &Facts, actor: &str) -> bool {
    let a = actor.trim().to_lowercase();
    strs(&d()["hero_ids"]).contains(&a) || a == f.hero.to_lowercase() || a.starts_with('@')
}

/// "stealth 3 + body 1" -> ["stealth"] (attribute words dropped).
pub fn skill_terms(capability_from: &str) -> Vec<String> {
    let mut out: Vec<String> = Vec::new();
    for t in capability_from.to_lowercase().replace(" and ", "+").split(['+', ',', ';', '&', '/']) {
        let w = t.chars().map(|c| if c.is_ascii_lowercase() || c == ' ' { c } else { ' ' }).collect::<String>()
            .split_whitespace().collect::<Vec<_>>().join(" ");
        if !w.is_empty() && !attr_words().contains(&w) && !out.contains(&w) {
            out.push(w);
        }
    }
    out
}

/// skill-ladder.md: a check's skill term -> its ladder tag: a sheet / tagged skill of that name -> its primary tag,
/// else the tag the word names (ladder::canon); "" = none.
pub fn term_tag(root: &Path, term: &str) -> String {
    let sid = practice::normalize_skill(term, &[]).0;
    let sk = if sid.is_empty() { None } else { ladder::skills(root, "").into_iter().find(|s| s.skill == sid) };
    match sk.and_then(|s| s.tags.first().cloned()) {
        Some(t) => t,
        None => ladder::canon(term),
    }
}

// ---------------------------------------------------------------- the assessment

/// A faction id or name -> its plain words ("gang:red-knives" / "Red Knives" -> "red knives").
fn fname(s: &str) -> String {
    let s = s.trim().trim_matches(|c| c == '`' || c == '*');
    toks(if crate::memory::ftsindex::looks::is_id(s) { crate::memory::ftsindex::looks::slug_of(s) } else { s }).trim().to_string()
}

/// FACTIONS.md enmity (the AI writes `rivals:` / `enemies:` on a faction entry; either side naming the other is
/// enough) -> the plain names of every faction hostile to `group`, in file order.
pub fn enemies_of(root: &Path, group: &str) -> Vec<String> {
    let (g, mut out) = (fname(group), Vec::<String>::new());
    let fl = strs(&d()["enmity_fields"]);
    for e in crate::memory::ftsindex::looks::entries(&read(root, "FACTIONS.md")) {
        let get = |k: &str| e.fields.iter().find(|(x, _)| x == k).map_or("", |(_, v)| v.as_str());
        let mut me: Vec<String> = [fname(&e.id), fname(get("name"))].into_iter().filter(|x| !x.is_empty()).collect();
        me.sort();
        me.dedup();
        let foes: Vec<String> = fl.iter().flat_map(|k| get(k).split([',', ';']).map(fname).collect::<Vec<_>>())
            .filter(|x| !x.is_empty()).collect();
        let pick = if me.contains(&g) { foes } else if foes.contains(&g) { me } else { vec![] };
        for x in pick {
            if !out.contains(&x) && x != g {
                out.push(x);
            }
        }
    }
    out
}

/// On a social / fear check: a body mark of a group whose enemy the NPC's card or this place names -> +1 (harder),
/// inside the cap. appearance::mark_mod is the friendly twin (-1).
pub fn rival_mark_mod(root: &Path, npc: &str, terms: &[String]) -> Option<Value> {
    if crate::social::fame::shift_for("infamy", "legendary", true, &terms.join(" ")) == 0 {
        return None;
    }
    let mk: Vec<Value> = crate::power::learning::marks(root).into_iter().filter(|m| !m["group"].as_str().unwrap_or("").is_empty()).collect();
    if mk.is_empty() {
        return None;
    }
    let card = if npc.is_empty() { String::new() } else {
        let k = key(npc);
        crate::social::crew::cards(root).into_iter().find(|(c, _)| *c == k).map(|(_, t)| t).unwrap_or_default()
    };
    let text = toks(&format!("{card} {}", crate::social::appearance::place_text(root)));
    for m in &mk {
        let grp = m["group"].as_str().unwrap_or("");
        if let Some(r) = enemies_of(root, grp).into_iter().find(|x| text.contains(&format!(" {x} "))) {
            let v = [("mark", m["name"].as_str().unwrap_or("").to_string()), ("group", grp.to_string()), ("rival", r), ("n", "1".into())];
            return Some(md("rival_mark", 1, fill(txt("why", "rival_mark"), &v), String::new()));
        }
    }
    None
}

fn md(k: &str, shift: i64, why: String, play: String) -> Value {
    json!({"key": k, "shift": shift, "why": why, "play": play})
}

fn i(c: &Value, k: &str, dflt: i64) -> i64 { c.get(k).and_then(Value::as_i64).unwrap_or(dflt) }
fn s(c: &Value, k: &str) -> String { c.get(k).and_then(Value::as_str).unwrap_or("").to_string() }

/// One hero check -> {shift, needs, total, mods[], why[]}; None for an NPC's own check.
pub fn assess(root: &Path, check: &Value, plan: &Value, f: &Facts) -> Option<Value> {
    if !is_hero(f, &s(check, "actor")) {
        return None;
    }
    let (cap, sit, t) = (i(check, "capability", 0), i(check, "situational", 0).clamp(-3, 3), i(check, "target", 10));
    let opp = s(check, "opposed_by").trim().to_string();
    let (oc, osit) = (i(check, "opp_capability", 0), i(check, "opp_situational", 0).clamp(-3, 3));
    let terms = skill_terms(&s(check, "capability_from"));
    let mut mods: Vec<Value> = Vec::new();
    if f.needs != 0 {
        mods.push(md("needs", f.needs, fill(txt("why", "needs"), &[("n", f.needs.to_string())]), String::new()));
    }
    let w = f.wounds.as_ref().filter(|w| w.n != 0);
    if let Some(w) = w {
        let v = [("key", w.key.clone()), ("cur", w.cur.to_string()), ("max", w.max.to_string()), ("n", w.n.to_string())];
        mods.push(md("wounds", w.n, fill(txt("why", "wounds"), &v), String::new()));
    }
    let fed = crate::items::cookfish::well_fed(root, None);   // fishing-cooking.md: a fine / exquisite dish eaten lately
    if fed != 0 {
        mods.push(md("fed", -fed, fill(txt("why", "fed"), &[("n", (-fed).to_string())]), String::new()));
    }
    let g = &d()["skills"]["gear"];   // skill-ladder.md: the gear map is keyed by TAG (a sheet skill: its primary tag)
    for term in &terms {   // gear: one missing tool is enough to say so
        let tag = term_tag(root, term);
        if let Some(words) = g.get(&tag).map(strs) {
            if !words.iter().any(|w| f.gear_toks.contains(&format!(" {w} "))) {
                let v = [("gear", words.first().cloned().unwrap_or_default()), ("skill", term.clone()), ("n", "1".into())];
                mods.push(md("gear", 1, fill(txt("why", "gear"), &v), String::new()));
                break;
            }
        }
    }
    let dn = crate::social::appearance::presence_shift(f.dress.as_ref(), &terms);
    if let (true, Some(dr)) = (dn != 0, f.dress.as_ref()) { // appearance-dress.md: dressed for the place (or not), inside the cap
        mods.push(md("dress", dn, crate::social::appearance::why(dr, dn), String::new()));
    }
    let outmatched = !opp.is_empty() && oc - cap >= n("outmatched_gap");
    if outmatched {
        let v = [("name", name_of(&opp)), ("opp", oc.to_string()), ("cap", cap.to_string())];
        mods.push(md("outmatched", 0, fill(txt("why", "outmatched"), &v), fill(txt("play", "outmatched"), &v[..1])));
    }
    let tag = { let c = s(check, "prep"); if c.is_empty() { s(plan, "prep") } else { c } }.trim().to_lowercase();
    let trained = terms.iter().find(|term| f.ledger.iter().any(|r| r.minutes > 0 && r.last_turn >= f.turn - n("train_recent_turns")
        && r.skill == practice::normalize_skill(term, &[r.name.clone()]).0)).cloned();
    let prepared = trained.is_some() || tag == "prepared";
    let fx = |h: &str| crate::power::skillfx::vali(root, &format!("situation.{h}"), n(h), None);
    let pn = if prepared { fx("prepared") } else { 0 };
    if let Some(sk) = &trained {
        mods.push(md("prepared", pn, fill(txt("why", "trained"), &[("skill", sk.clone()), ("n", pn.to_string())]), String::new()));
    } else if prepared {
        mods.push(md("prepared", pn, fill(txt("why", "prepared"), &[("n", pn.to_string())]), String::new()));
    } else if tag == "rushed" {
        match (!opp.is_empty()).then(|| thread_for(f, &opp)).flatten() {
            Some(th) if f.turn - th.opened < f.warn_turns => {
                mods.push(md("unwarned", 0, fill(txt("why", "unwarned"), &[("thread", th.id.clone())]), String::new()));
            }
            _ => {
                let k = if outmatched { fx("rushed_outmatched") } else { fx("rushed") };
                mods.push(md("rushed", k, fill(txt("why", "rushed"), &[("n", k.to_string())]), txt("play", "rushed").to_string()));
            }
        }
    }
    let opp_key = if opp.is_empty() { String::new() } else { key(&opp) };
    let mut involved: Vec<String> = Vec::new();
    let actors = plan["actors"].as_array().into_iter().flatten().map(|x| x.as_str().unwrap_or("").to_string());
    let reacts = plan["npc_reactions"].as_array().into_iter().flatten().map(|r| s(r, "npc"));
    for x in actors.chain(reacts).chain(f.present.iter().cloned()) {
        let k = key(&x);
        if !x.trim().is_empty() && !is_hero(f, &x) && k != opp_key && !involved.contains(&k) {
            involved.push(k);
        }
    }
    involved.sort();
    let (rc, mut rel) = (n("rel_cap"), 0i64);
    for k in &involved {
        let (kind, _) = disposition(f, k);
        if kind.is_empty() {
            continue;
        }
        let (want, mk) = if kind == "hostile" { (1, "obstruct") } else { (-1, "ally") };
        let v = (-rc - rel).max((rc - rel).min(want));
        rel += v;
        if v != 0 {
            let nm = [("name", name_of(k)), ("n", want.to_string())];
            mods.push(md(mk, want, fill(txt("why", mk), &nm), fill(txt("play", mk), &nm[..1])));
        }
    }
    if !opp.is_empty() {
        let (_, ax) = disposition(f, &opp);
        if let (Some(th), Some(ax)) = (thread_for(f, &opp), ax) {
            if grudge_axes(ax) {
                let v = [("name", name_of(&opp)), ("thread", th.id.clone()), ("n", "1".into())];
                mods.push(md("grudge", 1, fill(txt("why", "grudge"), &v), fill(txt("play", "grudge"), &v)));
            }
        }
    }
    // reputation / karma / marks: each +-1, all inside the cap below (twin: python situation.assess)
    let who = { let o = s(check, "opposed_by"); if o.trim().is_empty() { s(check, "npc") } else { o } }.trim().to_string();
    let first = !who.is_empty() && disposition(f, &who).1.is_none();
    let extra = [crate::social::fame::situation_mod(root, check),
                 if first { crate::social::karma::situation_mod(root, check, &who) } else { None },
                 crate::social::appearance::mark_mod(root, &who, &terms), rival_mark_mod(root, &who, &terms)];
    mods.extend(extra.into_iter().flatten());
    let need = f.needs;
    let mut sh: i64 = mods.iter().filter(|m| m["key"] != "needs").map(|m| m["shift"].as_i64().unwrap_or(0)).sum();
    let mut notes: Vec<String> = Vec::new();
    let (cd, cu) = (fx("cap_down"), fx("cap_up"));
    let (lo, hi) = (cd - need, cu - need);
    if sh < lo || sh > hi {
        sh = sh.max(lo).min(hi);
        let c = if sh == hi { cu } else { cd };
        notes.push(fill(txt("why", "cap"), &[("cap", format!("{c:+}"))]));
    }
    let best = terms.iter().map(|term| ladder::level(root, &term_tag(root, term), "")["rank"].as_i64().unwrap_or(0)).max().unwrap_or(0);
    let skilled = best >= d()["skills"]["skilled"][1].as_i64().unwrap_or(3) || (!opp.is_empty() && cap >= oc);
    if prepared && need == 0 && w.is_none() && skilled && sh > 0 {
        sh = 0;
        notes.push(txt("why", "floor").to_string());
    }
    let bound = if opp.is_empty() { 12 + cap + sit - t } else { cap + sit + 9 - oc - osit };
    if sh > bound.max(0) {
        sh = bound.max(0);
        notes.push(txt("why", "norig").to_string());
    }
    if opp.is_empty() && t + sh < 2 {
        sh = 2 - t;
        notes.push(txt("why", "tfloor").to_string());
    }
    let mut why: Vec<Value> = mods.iter().map(|m| m["why"].clone()).collect();
    why.extend(notes.into_iter().map(Value::from));
    Some(json!({"shift": sh, "needs": need, "total": sh + need, "mods": mods, "why": why}))
}

/// After difficulty::apply and needs::apply, before pipeline::roll_checks: shift each hero check in place (T for an
/// unopposed check, opp_capability for an opposed one). Returns the assessments ({check: index, ...}).
/// A hero check aimed at a carded NPC with no RELATIONSHIPS row yet (karma.md "just met") -> the neutral row op that
/// makes them 'met' from the next turn on (the first impression counts on this turn only); None otherwise.
pub fn first_meeting(root: &Path, check: &Value, f: &Facts) -> Option<Value> {
    let who = { let o = s(check, "opposed_by"); if o.trim().is_empty() { s(check, "npc") } else { o } }.trim().to_string();
    if who.is_empty() || is_hero(f, &who) || disposition(f, &who).1.is_some() {
        return None;
    }
    let k = key(&who);
    if !crate::social::crew::cards(root).iter().any(|(c, _)| *c == k) {
        return None;
    }
    Some(json!({"op": "row", "file": "RELATIONSHIPS.md", "why": "first meeting (situation, code)",
                "values": {"source": k, "target": "@protagonist", "trust": "0.00", "affection": "0.00"}}))
}

pub fn apply(plan: &mut Value, root: &Path, f: &Facts) -> Vec<Value> {
    let snapshot = plan.clone();
    let mut out = Vec::new();
    let mut met: Vec<String> = Vec::new();
    let Some(checks) = plan.get_mut("checks").and_then(Value::as_array_mut) else { return out };
    for (idx, c) in checks.iter_mut().enumerate() {
        let Some(mut a) = assess(root, c, &snapshot, f) else { continue };
        if let Some(op) = first_meeting(root, c, f) {   // drained into this turn's commit (skillfx::take_pending)
            let src = op["values"]["source"].as_str().unwrap_or("").to_string();
            if !met.contains(&src) {
                met.push(src);
                crate::power::skillfx::PENDING.lock().unwrap_or_else(|p| p.into_inner()).push(crate::core::records::J::from(&op));
            }
        }
        let sh = a["shift"].as_i64().unwrap_or(0);
        if sh != 0 {
            if s(c, "opposed_by").trim().is_empty() {
                c["target"] = json!(i(c, "target", 10) + sh);
            } else {
                c["opp_capability"] = json!(i(c, "opp_capability", 0) + sh);
            }
        }
        a["check"] = json!(idx);
        out.push(a);
    }
    out
}

/// What the Director / Scene Writer must play out (one line each, no repeats); "" when nothing.
pub fn director_lines(assessments: &[Value]) -> String {
    let mut seen: Vec<String> = Vec::new();
    for a in assessments {
        for m in a["mods"].as_array().into_iter().flatten() {
            let p = m["play"].as_str().unwrap_or("");
            if !p.is_empty() && !seen.iter().any(|x| x == p) {
                seen.push(p.to_string());
            }
        }
    }
    if seen.is_empty() {
        return String::new();
    }
    std::iter::once(d()["director_head"].as_str().unwrap_or("").to_string()).chain(seen.iter().map(|p| format!("- {p}")))
        .collect::<Vec<_>>().join("\n")
}

/// One check's "why" for the player / the why view.
pub fn why_text(a: &Value) -> String {
    let why: Vec<&str> = a["why"].as_array().into_iter().flatten().filter_map(Value::as_str).collect();
    if why.is_empty() { String::new() } else { format!("Situation {:+}: {}", a["total"].as_i64().unwrap_or(0), why.join("; ")) }
}

/// The Director rule lines for checks[].prep and no double counting.
pub fn prompt_lines() -> String {
    strs(&d()["prompt"]).join("\n")
}

/// clock::register(situation::facts_lines): wounds + who present is for / against the hero ("- " lines).
pub fn facts_lines(root: &Path) -> String {
    if !crate::core::store::is_file(&root.join("STATE.md")) {
        return String::new();
    }
    let f = facts(root, Some(0));
    let mut lines = Vec::new();
    if let Some(w) = f.wounds.as_ref().filter(|w| w.n != 0) {
        let v = [("key", w.key.clone()), ("cur", w.cur.to_string()), ("max", w.max.to_string()), ("n", w.n.to_string())];
        lines.push(fill(txt("facts", "wounds"), &v));
    }
    let (mut pro, mut con) = (Vec::new(), Vec::new());
    for x in &f.present {
        if is_hero(&f, x) {
            continue;
        }
        let (kind, ax) = disposition(&f, x);
        let th = thread_for(&f, x);
        let grudge = th.filter(|_| ax.is_some_and(grudge_axes));
        if kind == "ally" {
            pro.push(name_of(&key(x)));
        } else if kind == "hostile" || grudge.is_some() {
            con.push(name_of(&key(x)) + &grudge.map_or(" (distrusts the hero)".to_string(), |t| format!(" (grudge: {})", t.id)));
        }
    }
    if !pro.is_empty() {
        lines.push(fill(txt("facts", "for"), &[("names", pro.join(", "))]));
    }
    if !con.is_empty() {
        lines.push(fill(txt("facts", "against"), &[("names", con.join(", "))]));
    }
    if let Some(dr) = f.dress.as_ref() { // appearance-dress.md: the look line + the present NPCs' first looks (also /standing)
        let others: Vec<String> = f.present.iter().filter(|x| !is_hero(&f, x)).cloned().collect();
        lines.push(crate::social::appearance::facts_lines(root, Some(dr), &others));
    }
    lines.join("\n")
}

/// Register the CODE FACTS provider (main calls this once with the other tracks' register lines).
pub fn register() {
    clock::register(facts_lines);
}

#[cfg(test)]
mod tests {
    use super::*;
    const V: &str = include_str!("../../../python/rpgtui/data/situation_vectors.json");

    #[test]
    fn situation_vectors() {
        let v: Value = serde_json::from_str(V).unwrap();
        for (k, case) in v["cases"].as_array().unwrap().iter().enumerate() {
            let dir = std::env::temp_dir().join(format!("lb_situation_{}_{k}", std::process::id())).join("camp");
            let _ = std::fs::remove_dir_all(&dir);
            std::fs::create_dir_all(&dir).unwrap();
            for (rel, text) in case["files"].as_object().unwrap() {
                std::fs::write(dir.join(rel), text.as_str().unwrap()).unwrap();
            }
            let mut plan = case["plan"].clone();
            let f = facts(&dir, Some(case["needs"].as_i64().unwrap_or(0)));
            let got = apply(&mut plan, &dir, &f);
            let w = &case["want"];
            let name = case["name"].as_str().unwrap();
            assert_eq!(Value::from(got.clone()), w["assessments"], "{name}: assessments");
            assert_eq!(plan, w["plan"], "{name}: plan");
            assert_eq!(director_lines(&got), w["director"].as_str().unwrap(), "{name}: director");
            assert_eq!(facts_lines(&dir), w["facts"].as_str().unwrap(), "{name}: facts");
            let _ = std::fs::remove_dir_all(dir.parent().unwrap());
        }
    }

    #[test]
    fn situation_helpers() {
        assert_eq!(skill_terms("Stealth 3 + body 1 and Lockpicking (2)"), vec!["stealth", "lockpicking"]);
        assert_eq!(name_of("npc:garrick-vale"), "Garrick Vale");
        assert_eq!(key("Garrick Vale"), "npc:garrick-vale");
        let w = wounds("health=2/6, stress=0/5").unwrap();
        assert_eq!((w.key.as_str(), w.cur, w.max, w.n), ("health", 2, 6, 1));
        assert_eq!(wounds("Health: 1/6").unwrap().n, 2);
        assert!(wounds("stress=0/5").is_none());
    }
}
