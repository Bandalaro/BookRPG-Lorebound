//! ladder.rs — the generalized skill ladder (docs/features/skill-ladder.md). Twin of python/rpgtui/power/ladder.py; both
//! pinned by python/rpgtui/data/ladder_vectors.json, tuned by python/rpgtui/data/ladder.json (`cargo test ladder`).
//!
//! Skills are free (the AI invents any); EFFECTS are a closed tag list. A skill carries 1 primary + up to 2 secondary
//! tags, stored in SKILLTAGS.md through Records ops `tag_skill` / `evolve` return. Code systems ask `level(root, tag)`:
//! rank of a tag = best skill carrying it (primary full, secondary rank - 1, never stacked; ranks from practice.rs).
//! `read` / `risky` = opposed seeded rolls (pipeline::roll_checks, ledger-ready), `allowed` = access gates.
#![allow(dead_code)] // wired by the integration step (situation / trade / tavern_games / cookfish / arena / ...)

use crate::items::charsheet;
use crate::power::practice;
use crate::core::records::{cells, tables, J};
use serde_json::{json, Value};
use std::collections::{HashMap, HashSet};
use std::path::Path;
use std::sync::OnceLock;

fn cfg() -> &'static Value {
    static C: OnceLock<Value> = OnceLock::new();
    C.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/ladder.json")).expect("ladder.json"))
}
fn ci(k: &str) -> i64 {
    cfg()[k].as_i64().unwrap_or(0)
}
fn at(k: &str, r: i64) -> i64 {
    cfg()[k][r as usize].as_i64().unwrap_or(0)
}
fn txt(k: &str) -> String {
    cfg()["text"][k].as_str().unwrap_or("").to_string()
}
pub fn file() -> &'static str {
    cfg()["file"].as_str().unwrap_or("SKILLTAGS.md")
}
fn max_rank() -> i64 {
    cfg()["bonus"].as_array().map_or(5, |a| a.len() as i64 - 1)
}

fn key(s: &str) -> String {
    s.to_lowercase()
        .split(|c: char| !(c.is_ascii_lowercase() || c.is_ascii_digit()))
        .filter(|w| !w.is_empty())
        .collect::<Vec<_>>()
        .join("_")
}

fn aliases() -> &'static HashMap<String, String> {
    static A: OnceLock<HashMap<String, String>> = OnceLock::new();
    A.get_or_init(|| {
        let mut m = HashMap::new();
        for (t, v) in cfg()["tags"].as_object().into_iter().flatten() {
            m.insert(key(t), t.clone());
            for a in v["aliases"].as_array().into_iter().flatten().filter_map(|x| x.as_str()) {
                m.insert(key(a), t.clone());
            }
        }
        m
    })
}

/// A tag word or alias -> the tag ("" = not on the list).
pub fn canon(s: &str) -> String {
    aliases().get(&key(s)).cloned().unwrap_or_default()
}

/// A skill that only has a description (world-ripple.md 5): its tags by alias match, no model call. Left to right, the
/// longest word run that is a tag or alias wins (a plain plural falls back to its singular); first max_tags kept.
/// [] = ask the AI once in the idle wave, else narrative-only. Twin: python ladder.auto_tags.
pub fn auto_tags(description: &str) -> Vec<String> {
    let k = key(description);
    let w: Vec<&str> = k.split('_').filter(|x| !x.is_empty()).collect();
    let most = aliases().keys().map(|a| a.split('_').count()).max().unwrap_or(1);
    let (mut out, mut i): (Vec<String>, usize) = (vec![], 0);
    while i < w.len() && (out.len() as i64) < ci("max_tags") {
        let (mut n, mut t) = (most.min(w.len() - i), String::new());
        while n > 0 && t.is_empty() {
            t = aliases().get(&w[i..i + n].join("_")).cloned().unwrap_or_default();
            if t.is_empty() && n == 1 {
                if let Some(one) = w[i].strip_suffix('s') {
                    t = aliases().get(one).cloned().unwrap_or_default();
                }
            }
            if t.is_empty() {
                n -= 1;
            }
        }
        if !t.is_empty() && !out.contains(&t) {
            out.push(t);
        }
        i += n.max(1);
    }
    out
}

fn fill(s: &str, v: &[(&str, String)]) -> String {
    let mut s = s.to_string();
    for (k, x) in v {
        s = s.replace(&format!("{{{k}}}"), x);
    }
    s
}

fn clean(s: &str) -> String {
    s.replace(['[', ']', ';', '|'], " ").split_whitespace().collect::<Vec<_>>().join(" ")
}

/// python str(v) for the JSON values the AI sends (strings as-is).
fn vs(v: &Value) -> String {
    match v {
        Value::String(s) => s.clone(),
        Value::Null => String::new(),
        x => x.to_string(),
    }
}

fn read_file(root: &Path, rel: &str) -> String {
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

fn rn(r: i64) -> String {
    practice::rank_name(r)
}

fn obj(kv: Vec<(&str, J)>) -> J {
    J::Obj(kv.into_iter().map(|(k, v)| (k.to_string(), v)).collect())
}

fn err(msg: String) -> J {
    obj(vec![("error", J::Str(msg))])
}

// ---------------------------------------------------------------- tags

/// The AI's tags -> (tags, first = primary; notes): unknown dropped, duplicates merged, max_tags kept.
pub fn validate_tags(items: &[String]) -> (Vec<String>, Vec<String>) {
    let (mut tags, mut notes) = (Vec::<String>::new(), Vec::new());
    for p in items {
        let p = p.trim();
        let t = canon(p);
        if p.is_empty() || (!t.is_empty() && tags.contains(&t)) {
            continue;
        }
        if t.is_empty() {
            notes.push(fill(&txt("unknown"), &[("tag", p.to_string())]));
        } else if tags.len() as i64 >= ci("max_tags") {
            notes.push(fill(&txt("over"), &[("max", ci("max_tags").to_string()), ("tag", t)]));
        } else {
            tags.push(t);
        }
    }
    (tags, notes)
}

/// validate_tags on a JSON proposal: a list, or a comma string.
pub fn validate_value(v: &Value) -> (Vec<String>, Vec<String>) {
    let items: Vec<String> = match v {
        Value::String(s) => s.split(',').map(String::from).collect(),
        Value::Array(a) => a.iter().map(vs).collect(),
        _ => vec![],
    };
    validate_tags(&items)
}

// ---------------------------------------------------------------- reading the save

#[derive(Clone, Debug, PartialEq)]
pub struct Tech { pub name: String, pub tag: String, pub rank: i64 }

/// "Ghost Deal [sleight 2]; Card Sense [gamble 4]" -> techniques.
fn techs(cell: &str) -> Vec<Tech> {
    let mut out = vec![];
    for part in cell.split(';') {
        let part = part.trim();
        let Some(i) = part.rfind('[') else { continue };
        if !part.ends_with(']') {
            continue;
        }
        let w: Vec<&str> = part[i + 1..part.len() - 1].split_whitespace().collect();
        let name = part[..i].trim();
        if w.len() == 2 && !canon(w[0]).is_empty() && w[1].chars().all(|c| c.is_ascii_digit()) && !w[1].is_empty()
            && !name.is_empty() {
            out.push(Tech { name: name.to_string(), tag: canon(w[0]), rank: w[1].parse().unwrap_or(0) });
        }
    }
    out
}

#[derive(Clone, Debug)]
pub struct Row { pub actor: String, pub skill: String, pub name: String, pub tags: Vec<String>, pub techniques: Vec<Tech>, pub grown: i64 }

/// SKILLTAGS.md rows (tags re-validated).
pub fn rows(root: &Path) -> Vec<Row> {
    let text = read_file(root, file());
    let lines: Vec<&str> = text.split('\n').collect();
    let mut out = vec![];
    for t in tables(&text) {
        if !["actor", "skill", "tags"].iter().all(|c| t.col(c).is_some()) {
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
            let items: Vec<String> = g("tags").split(',').map(String::from).collect();
            out.push(Row { actor, skill, name, tags: validate_tags(&items).0, techniques: techs(&g("techniques")), grown: int(&g("grown")) });
        }
    }
    out
}

fn actor_of(root: &Path, actor: &str) -> String {
    let a = actor.trim();
    if a.is_empty() { practice::hero_id(root) } else { a.to_string() }
}

#[derive(Clone, Debug)]
pub struct Skill { pub skill: String, pub name: String, pub tags: Vec<String>, pub auto: bool, pub techniques: Vec<Tech>, pub grown: i64, pub row: bool, pub rank: i64 }

/// Every skill the actor has, tagged or not: SKILLTAGS rows, then (hero) sheet skills, then ledger rows, one per id.
/// ponytail: rank_of re-reads the save per skill; cache per turn if a system calls level() in a hot loop.
pub fn skills(root: &Path, actor: &str) -> Vec<Skill> {
    let actor = actor_of(root, actor);
    let tagged: Vec<Row> = rows(root).into_iter().filter(|r| r.actor == actor).collect();
    let mut names: Vec<String> = tagged.iter().map(|r| r.name.clone()).collect();
    let mut descs: HashMap<String, String> = HashMap::new();
    if actor == practice::hero_id(root) && crate::core::store::is_file(&root.join("CHARACTER.md")) {
        let sheet = charsheet::parse(root).skills;
        names.extend(sheet.iter().map(|s| s.name.clone()));
        descs.extend(sheet.into_iter().map(|s| (s.name, s.desc)));
    }
    names.extend(practice::ledger_text(&read_file(root, practice::ledger_file())).into_iter().filter(|r| r.actor == actor).map(|r| r.name));
    let mut out: Vec<Skill> = vec![];
    let mut seen = HashSet::new();
    for n in names {
        let known: Vec<String> = out.iter().map(|o| o.name.clone()).collect();
        let (sid, name) = practice::normalize_skill(&n, &known);
        if sid.is_empty() || !seen.insert(sid.clone()) {
            continue;
        }
        let row = tagged.iter().find(|r| r.skill == sid);
        let sk = match row {
            Some(r) => Skill { skill: sid, name: r.name.clone(), tags: r.tags.clone(), auto: false, techniques: r.techniques.clone(),
                               grown: r.grown, row: true, rank: practice::rank_of(root, &actor, &r.name).0 },
            None => {
                let c = canon(&sid);
                let tags = if c.is_empty() { auto_tags(descs.get(&n).map_or("", |d| d.as_str())) } else { vec![c] };
                Skill { skill: sid, rank: practice::rank_of(root, &actor, &name).0, name, tags,
                        auto: true, techniques: vec![], grown: 0, row: false }
            }
        };
        out.push(sk);
    }
    out
}

/// The skill's rank on `tag` (primary full, secondary - secondary_drop, not carried 0).
fn on(sk: &Skill, tag: &str) -> i64 {
    match sk.tags.iter().position(|t| t == tag) {
        None => 0,
        Some(0) => sk.rank,
        Some(_) => (sk.rank - ci("secondary_drop")).max(0),
    }
}

// ---------------------------------------------------------------- the ladder

fn tier(r: i64) -> i64 {
    cfg()["info_at"].as_array().into_iter().flatten().filter(|x| r >= x.as_i64().unwrap_or(i64::MAX)).count() as i64
}

fn eff(r: i64) -> i64 {
    at("efficiency", r).min(ci("efficiency_cap"))
}

/// (rank, skill) of the best skill carrying `tag` (first wins a tie); tag already canonical.
fn best(root: &Path, t: &str, actor: &str) -> (i64, String) {
    let (mut r, mut name) = (0, String::new());
    if !t.is_empty() {
        for sk in skills(root, actor) {
            let x = on(&sk, t);
            if x > r {
                r = x;
                name = sk.name.clone();
            }
        }
    }
    (r, name)
}

/// {tag, rank, skill, bonus, info_tier, efficiency}.
pub fn level(root: &Path, tag: &str, actor: &str) -> Value {
    let t = canon(tag);
    let (r, name) = best(root, &t, actor);
    json!({"tag": t, "rank": r, "skill": name, "bonus": at("bonus", r), "info_tier": tier(r), "efficiency": eff(r)})
}

/// 0 none, 1 odds, 2 best move, 3 hidden info (info_names).
pub fn info_tier(root: &Path, tag: &str, actor: &str) -> i64 {
    tier(best(root, &canon(tag), actor).0)
}

/// % less time / cost / wear.
pub fn efficiency(root: &Path, tag: &str, actor: &str) -> i64 {
    eff(best(root, &canon(tag), actor).0)
}

/// need = [tag, min_rank] (a system's access entry) or a technique name. -> {ok, reason}.
pub fn allowed(root: &Path, need: &Value, actor: &str) -> Value {
    if let Value::String(s) = need {
        let name = clean(s).to_lowercase();
        for sk in skills(root, actor) {
            for te in &sk.techniques {
                if te.name.to_lowercase() == name {
                    let have = on(&sk, &te.tag);
                    let k = if have >= te.rank { "tech_ok" } else { "tech_low" };
                    let v = [("name", te.name.clone()), ("tag", te.tag.clone()), ("rank", rn(te.rank)), ("have", rn(have))];
                    return json!({"ok": have >= te.rank, "reason": fill(&txt(k), &v)});
                }
            }
        }
        return json!({"ok": false, "reason": fill(&txt("tech_none"), &[("name", clean(s))])});
    }
    let raw = vs(&need[0]);
    let t = canon(&raw);
    let need_r = need[1].as_i64().unwrap_or_else(|| vs(&need[1]).trim().parse().unwrap_or(0));
    if t.is_empty() {
        return json!({"ok": false, "reason": fill(&txt("unknown_need"), &[("tag", raw)])});
    }
    let (r, name) = best(root, &t, actor);
    let ok = r >= need_r;
    let skill = if ok { name } else if name.is_empty() { String::new() } else { format!(" ({name})") };
    let v = [("tag", t), ("have", rn(r)), ("rank", rn(need_r)), ("skill", skill)];
    json!({"ok": ok, "reason": fill(&txt(if ok { "ok" } else { "need" }), &v)})
}

fn opposed(root: &Path, tag: &str, opp_rank: i64, seed: u32, cursor: u32, actor: &str, opp: &str, kind: &str) -> Value {
    let t = canon(tag);
    if t.is_empty() {
        return json!({"error": fill(&txt("unknown_need"), &[("tag", tag.to_string())])});
    }
    let a = actor_of(root, actor);
    let (r, name) = best(root, &t, &a);
    let o_r = opp_rank.clamp(0, max_rank());
    let opp = if opp.trim().is_empty() { "opponent".to_string() } else { opp.trim().to_string() };
    let plan = json!({"checks": [{"actor": a, "action": format!("{kind} ({t})"), "stakes": "", "capability": r,
        "situational": 0, "target": 0, "opposed_by": opp, "opp_capability": o_r, "opp_situational": 0}]});
    let outs = crate::core::pipeline::roll_checks(&plan, seed, cursor);
    let n = crate::core::pipeline::drawn(&outs);
    json!({"tag": t, "rank": r, "skill": name, "opp_rank": o_r, "degree": outs[0]["degree"], "margin": outs[0]["margin"],
           "rolls": outs, "drawn": n, "cursor": cursor + n})
}

/// Opposed seeded roll: the actor's rank on `tag` vs the NPC's rank. -> {tag, rank, skill, opp_rank, degree, margin,
/// reveal (none / hint / tell / deep), rolls (diceledger::append), drawn, cursor} or {error}.
pub fn read(root: &Path, tag: &str, npc_rank: i64, seed: u32, cursor: u32, actor: &str, npc: &str) -> Value {
    let mut r = opposed(root, tag, npc_rank, seed, cursor, actor, npc, "read");
    if r.get("error").is_none() {
        r["reveal"] = cfg()["read_reveal"][r["degree"].as_str().unwrap_or("")].clone();
    }
    r
}

/// A risky action (cheat, stunt, bluff): outcome = clean / noticed / caught; consequences are the caller's data.
pub fn risky(root: &Path, tag: &str, opp_rank: i64, seed: u32, cursor: u32, actor: &str, opp: &str) -> Value {
    let mut r = opposed(root, tag, opp_rank, seed, cursor, actor, opp, "risky");
    if r.get("error").is_none() {
        r["outcome"] = cfg()["risky_outcome"][r["degree"].as_str().unwrap_or("")].clone();
    }
    r
}

// ---------------------------------------------------------------- tagging + evolving (ops for Records)

fn find(root: &Path, skill: &str, actor: &str) -> (String, String, Option<Skill>) {
    let sks = skills(root, actor);
    let known: Vec<String> = sks.iter().map(|s| s.name.clone()).collect();
    let (sid, name) = practice::normalize_skill(skill, &known);
    let sk = sks.into_iter().find(|s| s.skill == sid);
    (sid, name, sk)
}

fn strs(v: &[String]) -> J {
    J::Arr(v.iter().map(|x| J::s(x)).collect())
}

/// Tag a skill once. -> {ops, tags, notes, note} or {error, notes}.
pub fn tag_skill(root: &Path, skill: &str, tags: &Value, actor: &str) -> J {
    let a = actor_of(root, actor);
    let (sid, name, sk) = find(root, skill, &a);
    let (tags, notes) = validate_value(tags);
    let e = |m: String| obj(vec![("error", J::Str(m)), ("notes", strs(&notes))]);
    if sid.is_empty() {
        return e(txt("no_name"));
    }
    if let Some(s) = sk.as_ref().filter(|s| s.row) {
        return e(fill(&txt("tagged"), &[("skill", s.name.clone()), ("tags", s.tags.join(", "))]));
    }
    if tags.is_empty() {
        return e(fill(&txt("no_tags"), &[("skill", name)]));
    }
    let rank = sk.as_ref().map_or_else(|| practice::rank_of(root, &a, &name).0, |s| s.rank);
    let op = obj(vec![("op", J::s("row")), ("file", J::s(file())),
        ("values", obj(vec![("actor", J::s(&a)), ("skill", J::s(&sid)), ("name", J::s(&name)), ("tags", J::Str(tags.join(", "))),
                            ("techniques", J::s("")), ("grown", J::Str(rank.to_string()))])),
        ("why", J::s("ladder"))]);
    obj(vec![("ops", J::Arr(vec![op])), ("tags", strs(&tags)), ("notes", strs(&notes)),
             ("note", J::Str(fill(&txt("added_tags"), &[("skill", name), ("tags", tags.join(", "))])))])
}

/// An evolution at a rank-up. add = a tag (rank = the rank the skill just reached; one new tag per rank-up, max
/// max_tags) or a technique {name, tag} (rank = its threshold on that tag). -> {ops, note} or {error}.
pub fn evolve(root: &Path, skill: &str, add: &Value, rank: i64, actor: &str) -> J {
    let a = actor_of(root, actor);
    let (sid, name0, sk) = find(root, skill, &a);
    let sk = match sk {
        Some(s) if s.row => s,
        s => return err(fill(&txt("untagged"), &[("skill", s.map_or(name0, |s| s.name))])),
    };
    let name = sk.name.clone();
    let row_op = |values: J| obj(vec![("op", J::s("row")), ("file", J::s(file())),
        ("match", obj(vec![("actor", J::s(&a)), ("skill", J::s(&sid))])), ("values", values), ("why", J::s("ladder"))]);
    if let Value::Object(o) = add {
        let tn = clean(&o.get("name").map(vs).unwrap_or_default());
        let raw = o.get("tag").map(vs).unwrap_or_default();
        let tag = canon(&raw);
        if tn.is_empty() {
            return err(txt("no_name"));
        }
        if tag.is_empty() || !sk.tags.contains(&tag) {
            return err(fill(&txt("not_its_tag"), &[("skill", name), ("tag", if tag.is_empty() { raw } else { tag })]));
        }
        if !(1..=max_rank()).contains(&rank) {
            return err(fill(&txt("bad_rank"), &[("max", max_rank().to_string())]));
        }
        let have = on(&sk, &tag);
        if have < rank {
            return err(fill(&txt("too_low"), &[("skill", format!("{name} ({tag})")), ("have", rn(have)), ("rank", rn(rank))]));
        }
        if sk.techniques.iter().any(|te| te.name.to_lowercase() == tn.to_lowercase()) {
            return err(fill(&txt("has_tech"), &[("skill", name), ("name", tn)]));
        }
        let mut all = sk.techniques.clone();
        all.push(Tech { name: tn.clone(), tag: tag.clone(), rank });
        let cell = all.iter().map(|te| format!("{} [{} {}]", te.name, te.tag, te.rank)).collect::<Vec<_>>().join("; ");
        return obj(vec![("ops", J::Arr(vec![row_op(obj(vec![("techniques", J::Str(cell))]))])),
            ("note", J::Str(fill(&txt("new_tech"), &[("skill", name), ("name", tn), ("tag", tag), ("rank", rn(rank))])))]);
    }
    let raw = vs(add);
    let tag = canon(&raw);
    if tag.is_empty() {
        return err(fill(&txt("unknown"), &[("tag", raw)]));
    }
    if sk.tags.contains(&tag) {
        return err(fill(&txt("has_tag"), &[("skill", name), ("tag", tag)]));
    }
    if sk.tags.len() as i64 >= ci("max_tags") {
        return err(fill(&txt("full"), &[("skill", name), ("max", ci("max_tags").to_string())]));
    }
    if rank > sk.rank {
        return err(fill(&txt("too_low"), &[("skill", name), ("have", rn(sk.rank)), ("rank", rn(rank))]));
    }
    if rank <= sk.grown {
        return err(fill(&txt("grown"), &[("skill", name), ("rank", rn(sk.grown))]));
    }
    let mut tags = sk.tags.clone();
    tags.push(tag.clone());
    obj(vec![("ops", J::Arr(vec![row_op(obj(vec![("tags", J::Str(tags.join(", "))), ("grown", J::Str(rank.to_string()))]))])),
             ("note", J::Str(fill(&txt("new_tag"), &[("skill", name), ("tag", tag)])))])
}

// ---------------------------------------------------------------- CODE FACTS + the prompt

/// The hero's skills with tags + rank per tag (+ techniques), then the untagged ones. [] = no skills.
pub fn facts_lines(root: &Path) -> Vec<String> {
    let (mut out, mut bare) = (vec![], vec![]);
    for sk in skills(root, "") {
        if sk.tags.is_empty() {
            bare.push(sk.name.clone());
            continue;
        }
        let mut line = format!("- {}: {}", sk.name, sk.tags.iter().map(|t| format!("{t} {}", rn(on(&sk, t)))).collect::<Vec<_>>().join(", "));
        if sk.auto {
            line += &txt("facts_auto");
        }
        if !sk.techniques.is_empty() {
            let l = sk.techniques.iter().map(|te| format!("{} [{} {}]", te.name, te.tag, te.rank)).collect::<Vec<_>>().join(", ");
            line += &fill(&txt("facts_tech"), &[("list", l)]);
        }
        out.push(line);
    }
    if !bare.is_empty() {
        out.push(format!("- {}", fill(&txt("facts_untagged"), &[("list", bare.join(", "))])));
    }
    if out.is_empty() {
        return out;
    }
    let mut v = vec![txt("facts_head")];
    v.extend(out);
    v
}

/// The Director's tagging rules + the tag list (generated from ladder.json). Needs the prompt in prompts.blob.
pub fn prompt_text() -> String {
    let id = cfg()["prompt"].as_str().unwrap_or("").trim_start_matches(crate::ai::prompts::REF);
    let list: Vec<String> = cfg()["tags"].as_object().into_iter().flatten()
        .map(|(t, v)| format!("- {t}: {}", v["means"].as_str().unwrap_or(""))).collect();
    format!("{}\n{}", crate::ai::prompts::get(id), list.join("\n"))
}

// ---------------------------------------------------------------- tests (the shared vectors)

#[cfg(test)]
mod tests {
    use super::*;
    use crate::core::records;

    const V: &str = include_str!("../../../python/rpgtui/data/ladder_vectors.json");

    fn call(d: &Path, f: &str, a: &Value) -> J {
        let act = a["actor"].as_str().unwrap_or("");
        let st = |k: &str| a[k].as_str().unwrap_or("").to_string();
        let i = |k: &str| a[k].as_i64().unwrap_or(0);
        let rolled = |k: &str| (a[k].as_u64().unwrap_or(0)) as u32;
        let v = match f {
            "tag_skill" => return tag_skill(d, &st("skill"), &a["tags"], act),
            "evolve" => return evolve(d, &st("skill"), &a["add"], i("rank"), act),
            "level" => level(d, &st("tag"), act),
            "allowed" => allowed(d, &a["need"], act),
            "read" => read(d, &st("tag"), i("opp_rank"), rolled("seed"), rolled("cursor"), act, &st("opp")),
            "risky" => risky(d, &st("tag"), i("opp_rank"), rolled("seed"), rolled("cursor"), act, &st("opp")),
            "facts" => json!(facts_lines(d)),
            x => panic!("unknown fn {x}"),
        };
        J::from(&v)
    }

    #[test]
    fn ladder_tags() {
        let mut seen: HashMap<String, String> = HashMap::new();
        for (t, x) in cfg()["tags"].as_object().unwrap() {
            assert_eq!(t, &key(t));
            for a in std::iter::once(t.as_str()).chain(x["aliases"].as_array().unwrap().iter().map(|a| a.as_str().unwrap())) {
                assert_eq!(seen.entry(key(a)).or_insert_with(|| t.clone()), t, "alias {a}");
            }
        }
        assert_eq!(canon("Swordsmanship"), "melee");
        assert_eq!(canon("read-people"), "read_people");
        assert_eq!(techs("Ghost Deal [sleight 2]; bad; X [nope 1]; Card Sense [gamble 4]"),
                   vec![Tech { name: "Ghost Deal".into(), tag: "sleight".into(), rank: 2 }, Tech { name: "Card Sense".into(), tag: "gamble".into(), rank: 4 }]);
    }

    #[test]
    fn ladder_vectors() {
        let v: Value = serde_json::from_str(V).unwrap();
        for c in v["auto_tags"].as_array().unwrap() {
            assert_eq!(json!(auto_tags(c["in"].as_str().unwrap())), c["want"], "{c}");
        }
        for c in v["validate"].as_array().unwrap() {
            let (tags, notes) = validate_value(&c["in"]);
            assert_eq!(json!({"tags": tags, "notes": notes}), c["want"], "{c}");
        }
        for (k, case) in v["cases"].as_array().unwrap().iter().enumerate() {
            let d = std::env::temp_dir().join(format!("lbladder-{}-{k}", std::process::id()));
            let _ = std::fs::remove_dir_all(&d);
            std::fs::create_dir_all(&d).unwrap();
            for (rel, t) in v["fixtures"][case["fixture"].as_str().unwrap()].as_object().unwrap() {
                std::fs::write(d.join(rel), t.as_str().unwrap()).unwrap();
            }
            let name = case["name"].as_str().unwrap();
            for (i, step) in case["steps"].as_array().unwrap().iter().enumerate() {
                let got = call(&d, step["fn"].as_str().unwrap(), &step["args"]);
                assert_eq!(got.to_value(), case["want"][i], "{name} step {i} {}", step["fn"]);
                if let Some(J::Arr(ops)) = got.get("ops") {
                    let rep = records::apply(&d, ops, &json!({})).unwrap();
                    assert!(rep.rejected.is_empty(), "{name}: {:?}", rep.rejected);
                }
            }
            for (f, t) in case["files"].as_object().unwrap() {
                assert_eq!(std::fs::read_to_string(d.join(f)).unwrap(), t.as_str().unwrap(), "{name} {f}");
            }
            let _ = std::fs::remove_dir_all(&d);
        }
    }
}
