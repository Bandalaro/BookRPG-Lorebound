//! fusion.rs — SYNERGY + FUSION, phase 2 of combinatorial skills (docs/features/combinatorial-skills.md). Twin of
//! python/rpgtui/power/fusion.py; both pinned by python/rpgtui/data/fusion_vectors.json, knobs + texts in skillatoms.json.
//!
//! combo: two skills in one beat -> the code-owned reaction (skillatoms::react) + two skill_use requests (the lead
//! carries the AI's changes at its envelope moved by the reaction step; both pay). fuse: two Adept+ skills -> a NEW
//! skill at the lower source rank - rank_drop (sheet row + skillfx define_g, kind merged from the AI's tags + both
//! sources), the sources stay. run: the engine's one dispatch line. A refusal is {error}: the usual nudge path.

use crate::{power::practice, power::skillatoms, power::skillfx};
use serde_json::{json, Value};
use std::path::Path;

fn d() -> &'static Value {
    static C: std::sync::OnceLock<Value> = std::sync::OnceLock::new();
    C.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/skillatoms.json")).expect("skillatoms.json"))
}
fn tx(k: &str) -> String {
    d()["text"][k].as_str().unwrap_or("").to_string()
}
fn fill(s: &str, v: &[(&str, String)]) -> String {
    v.iter().fold(s.to_string(), |s, (k, x)| s.replace(&format!("{{{k}}}"), x))
}
fn vs(v: &Value) -> String {
    v.as_str().unwrap_or("").to_string()
}
fn strs(v: &Value) -> Vec<String> {
    v.as_array().into_iter().flatten().filter_map(|x| x.as_str()).map(String::from).collect()
}
fn err(e: String) -> Value {
    json!({"error": e})
}

/// The request's two skills -> [kind_of a, kind_of b], or None (missing / the same skill twice).
fn two(root: &Path, c: &Value) -> Option<[Value; 2]> {
    let sk = c["skills"].as_array().filter(|a| a.len() == 2)?;
    let names: Vec<&str> = sk.iter().filter_map(|x| x.as_str()).filter(|x| !x.trim().is_empty()).collect();
    if names.len() != 2 {
        return None;
    }
    let (a, b) = (skillfx::kind_of(root, names[0]), skillfx::kind_of(root, names[1]));
    let (sa, sb) = (vs(&a["sid"]), vs(&b["sid"]));
    (!sa.is_empty() && !sb.is_empty() && sa != sb).then_some([a, b])
}

fn event(kind: &str, ks: &[Value; 2], reason: &str, shape: &str) -> Value {
    let mut ids = [vs(&ks[0]["sid"]), vs(&ks[1]["sid"])];
    ids.sort();
    json!({"kind": kind, "skill": ids.join("+"), "reason": reason, "shape": shape, "prec": ""})
}

/// '<- sid@rank ...': the ranks a fuse / tag event was made at (the once-per-rank memory in SKILLLOG).
fn at(ks: &[&Value]) -> String {
    format!("<- {}", ks.iter().map(|k| format!("{}@{}", vs(&k["sid"]), k["rank"].as_i64().unwrap_or(0))).collect::<Vec<_>>().join(" "))
}

/// This skill already made a `kind` (fuse / tag) event at its current rank (SKILLLOG rows).
fn done(root: &Path, kind: &str, k: &Value) -> bool {
    let me = format!("{}@{}", vs(&k["sid"]), k["rank"].as_i64().unwrap_or(0));
    crate::memory::referee::skill_log(root).iter().any(|h| {
        h["kind"] == kind && vs(&h["reason"]).split_once("<-").is_some_and(|(_, r)| r.split_whitespace().any(|x| x == me))
    })
}

fn flags(c: &Value) -> Value {
    if c["flags"].as_array().is_some_and(|a| !a.is_empty()) { c["flags"].clone() } else { json!([]) }
}

/// Two skills in one beat -> {uses, step, react, note, events} | {error}.
pub fn combo(root: &Path, c: &Value) -> Value {
    let Some(ks) = two(root, c) else { return err(tx("combo_two")) };
    let dist = c.get("distance").cloned().unwrap_or(json!(0));
    let mut ctx = skillfx::context(root);
    ctx["flags"] = flags(c);
    ctx["distance"] = dist.clone();
    for k in &ks { // both must be usable BEFORE either pays (no half combo)
        let u = skillfx::usable(root, &vs(&k["name"]), &ctx);
        if u["ok"] != json!(true) {
            return err(vs(&u["reason"]));
        }
    }
    let rx = skillatoms::react(&ks[0]["atoms"], &ks[1]["atoms"]);
    let what = fill(&tx(&vs(&rx["result"])), &[("pair", vs(&rx["pair"])), ("into", vs(&rx["into"]))]);
    let note = fill(&tx("combo"), &[("a", vs(&ks[0]["name"])), ("b", vs(&ks[1]["name"])), ("what", what.clone())]);
    let sit = if c["situation"].is_string() { c["situation"].clone() } else { json!("") };
    let changes = if c["changes"].is_array() { c["changes"].clone() } else { json!([]) };
    let lead = json!({"op": "skill_use", "flags": flags(c), "distance": dist, "skill": ks[0]["name"], "situation": sit, "changes": changes});
    let second = json!({"op": "skill_use", "flags": flags(c), "distance": dist, "skill": ks[1]["name"]});
    let reason = if vs(&rx["pair"]).is_empty() { vs(&rx["result"]) } else { format!("{} {}", vs(&rx["result"]), vs(&rx["pair"])) };
    json!({"uses": [lead, second], "step": rx["step"], "react": rx, "note": note, "events": [event("combo", &ks, &reason, &what)]})
}

/// Canonical atoms, first come first kept inside the axis limits: the AI's tags first, then each source's kind.
fn merge(lists: &[Vec<String>]) -> Vec<String> {
    let mut out: Vec<String> = vec![];
    let mut n = std::collections::HashMap::<String, i64>::new();
    for a in lists.iter().flatten() {
        let ax = a.split_once(':').map_or(a.as_str(), |x| x.0).to_string();
        let lim = d()["limits"][ax.as_str()].as_i64().unwrap_or(0);
        if !out.contains(a) && *n.get(&ax).unwrap_or(&0) < lim {
            *n.entry(ax).or_insert(0) += 1;
            out.push(a.clone());
        }
    }
    out
}

/// Two Adept+ skills -> a NEW skill (the AI's name / effect / tags) at the lower source rank - rank_drop.
pub fn fuse(root: &Path, c: &Value) -> Value {
    let Some(ks) = two(root, c) else { return err(tx("fuse_two")) };
    let f = &d()["fusion"];
    let min = f["min_rank"].as_i64().unwrap_or(3);
    for k in &ks {
        let r = k["rank"].as_i64().unwrap_or(0);
        if r < min {
            return err(fill(&tx("fuse_rank"), &[("skill", vs(&k["name"])), ("have", practice::rank_name(r)), ("need", practice::rank_name(min))]));
        }
        if done(root, "fuse", k) { // one fusion per rank-up per source
            return err(fill(&tx("fuse_again"), &[("skill", vs(&k["name"])), ("rank", practice::rank_name(r))]));
        }
    }
    let nm: String = c["name"].as_str().unwrap_or("").split_whitespace().collect::<Vec<_>>().join(" ").chars().take(60).collect();
    if nm.is_empty() {
        return err(tx("fuse_name"));
    }
    let new = skillfx::kind_of(root, &nm);
    let (nsid, nname) = (vs(&new["sid"]), vs(&new["name"]));
    if nsid.is_empty() || new["rank"].as_i64().unwrap_or(0) > 0 || new["defined"] == json!(true)
        || ks.iter().any(|k| vs(&k["sid"]) == nsid) {
        return err(fill(&tx("fuse_exists"), &[("skill", if nname.is_empty() { nm } else { nname })]));
    }
    let rank = (ks[0]["rank"].as_i64().unwrap_or(0).min(ks[1]["rank"].as_i64().unwrap_or(0)) - f["rank_drop"].as_i64().unwrap_or(1)).max(1);
    let tags = match &c["atoms"] {
        Value::String(s) => json!(s.split(',').collect::<Vec<_>>()),
        Value::Array(a) => json!(a),
        _ => json!([]),
    };
    let mut prop = c.clone();
    if let Some(o) = prop.as_object_mut() {
        for k in ["op", "act", "why", "skills", "name"] {
            o.remove(k);
        }
    }
    prop["atoms"] = json!(merge(&[strs(&skillatoms::validate(&tags)["atoms"]), strs(&ks[0]["atoms"]), strs(&ks[1]["atoms"])]));
    let dd = skillfx::define_g(root, &nname, &prop, rank, rank).to_value();
    if let Some(e) = dd["error"].as_str() {
        return err(e.to_string());
    }
    let mut ops: Vec<Value> = practice::sheet_ops(&practice::read(root, "CHARACTER.md"), &nname, &nsid, None, rank, false)
        .iter().map(|o| o.to_value()).collect();
    for o in ops.iter_mut() { // the sheet row says where the skill came from (practice writes "learned by practice")
        if o["values"].get("desc").is_some() {
            o["values"]["desc"] = json!(fill(&tx("fused_desc"), &[("a", vs(&ks[0]["name"])), ("b", vs(&ks[1]["name"]))]));
        }
    }
    ops.extend(dd["ops"].as_array().cloned().unwrap_or_default());
    let mut parts = vec![fill(&tx("fused"), &[("a", vs(&ks[0]["name"])), ("b", vs(&ks[1]["name"])), ("skill", nname.clone()),
                                              ("rank", practice::rank_name(rank))]), vs(&dd["note"])];
    parts.extend(strs(&dd["notes"]));
    json!({"ops": ops, "note": parts.join("; "), "rank": rank, "events": [event("fuse", &ks, &format!("{nname} {}", at(&[&ks[0], &ks[1]])), &vs(&dd["kind"]["line"]))]})
}

/// {"op":"skill_tag","skill","atoms"}: new tags for a defined hero skill without a rank-up, once per rank. The kind
/// row is written the way skillfx define / upgrade write it (compose at the rank + flaws; the floor stays). Twin:
/// python retag.
pub fn retag(root: &Path, c: &Value) -> Value {
    let k = skillfx::kind_of(root, c["skill"].as_str().unwrap_or(""));
    let tags = c.get("atoms").cloned().unwrap_or(Value::Null);
    let (sid, name, rank) = (vs(&k["sid"]), vs(&k["name"]), k["rank"].as_i64().unwrap_or(0));
    if sid.is_empty() || k["defined"] != json!(true) || strs(&skillatoms::validate(&tags)["atoms"]).is_empty() {
        return err(tx("tag_none"));
    }
    if done(root, "tag", &k) {
        return err(fill(&tx("tag_again"), &[("skill", name), ("rank", practice::rank_name(rank))]));
    }
    let hero = practice::hero_id(root);
    let file = skillfx::file();
    let text = practice::read(root, file);
    let lines: Vec<&str> = text.split('\n').collect();
    let (mut nflaws, mut has_kind) = (0i64, false);
    for t in crate::core::records::tables(&text) {
        let h = &t.head;
        let is = |c: &str| h.iter().any(|x| x == c);
        let kinds = is("atoms");
        let skills = !kinds && !is("hook") && !is("situation") && !is("res") && is("effect");
        for &i in &t.rows {
            let row: std::collections::HashMap<&str, String> = h.iter().map(|x| x.as_str()).zip(crate::core::records::cells(lines[i])).collect();
            let get = |c: &str| row.get(c).cloned().unwrap_or_default();
            if get("actor") != hero || get("skill") != sid {
                continue;
            }
            if kinds {
                has_kind = true;
            } else if skills {
                nflaws = get("flaws").split(';').filter(|p| {
                    let p = p.trim();
                    let txt = match (p.rfind('['), p.ends_with(']')) {
                        (Some(i), true) if !p[i + 1..p.len() - 1].is_empty()
                            && p[i + 1..p.len() - 1].chars().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '_') => p[..i].trim_end(),
                        _ => p,
                    };
                    !txt.is_empty()
                }).count() as i64;
            }
        }
    }
    let comp = skillatoms::compose(&tags, rank, nflaws, &Value::Null);
    let vals = json!({"atoms": comp["kind_key"], "kind": comp["id"], "line": comp["line"]});
    let op = if has_kind {
        json!({"op": "row", "file": file, "match": {"actor": hero, "skill": sid}, "values": vals, "why": "skillfx"})
    } else {
        let mut v = vals.clone();
        v["actor"] = json!(hero);
        v["skill"] = json!(sid);
        json!({"op": "row", "file": file, "values": v, "create": skillfx_cfg()["kinds_head"], "why": "skillfx"})
    };
    let mut parts = vec![fill(&tx("tagged"), &[("skill", name), ("line", vs(&comp["line"]))])];
    parts.extend(strs(&comp["notes"]));
    json!({"ops": [op], "note": parts.join("; "),
           "events": [{"kind": "tag", "skill": sid, "reason": at(&[&k]), "shape": comp["line"], "prec": ""}]})
}

fn skillfx_cfg() -> &'static Value {
    static C: std::sync::OnceLock<Value> = std::sync::OnceLock::new();
    C.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/skillfx.json")).expect("skillfx.json"))
}

/// The engine's dispatch for skill_combo / skill_fuse -> (result {ops, note, events} | {error}, cursor).
/// use_(request, step, cursor) runs one skill_use through the engine's normal path.
pub fn run(root: &Path, c: &Value, cursor: Option<u32>, use_: &mut dyn FnMut(&Value, i64, Option<u32>) -> (Value, Option<u32>))
           -> (Value, Option<u32>) {
    if c["op"] == "skill_fuse" {
        return (fuse(root, c), cursor);
    }
    if c["op"] == "skill_tag" {
        return (retag(root, c), cursor);
    }
    let r = combo(root, c);
    if r.get("error").is_some() {
        return (r, cursor);
    }
    let (mut ops, mut notes, mut cursor) = (vec![], vec![vs(&r["note"])], cursor);
    for (i, u) in r["uses"].as_array().cloned().unwrap_or_default().iter().enumerate() {
        let (g, cur) = use_(u, if i == 0 { r["step"].as_i64().unwrap_or(0) } else { 0 }, cursor);
        cursor = cur;
        if let Some(e) = g["error"].as_str() {
            if i == 0 { // usable() said yes a moment ago; a lead that still fails refuses the whole beat
                return (err(e.to_string()), cursor);
            }
            notes.push(e.to_string());
            continue;
        }
        ops.extend(g["ops"].as_array().cloned().unwrap_or_default());
        notes.extend(std::iter::once(vs(&g["note"])).chain(strs(&g["notes"])).filter(|x| !x.is_empty()));
    }
    (json!({"ops": ops, "note": notes.join("; "), "events": r["events"]}), cursor)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::core::records::{self, J};

    fn call(root: &Path, f: &str, a: &Value) -> Value {
        match f {
            "define" => skillfx::define(root, a["skill"].as_str().unwrap(), &a["proposal"], a["rank"].as_i64().unwrap()).to_value(),
            "combo" => combo(root, a),
            "fuse" => fuse(root, a),
            "retag" => retag(root, a),
            "run" => {
                let mut use_ = |u: &Value, st: i64, cur: Option<u32>| {
                    let ch: Vec<J> = u["changes"].as_array().into_iter().flatten().map(J::from).collect();
                    let ctx = json!({"situation": u["situation"].as_str().unwrap_or(""), "step": st});
                    (skillfx::adjudicate(root, u["skill"].as_str().unwrap(), &ch, &ctx).to_value(), cur)
                };
                run(root, a, Some(0), &mut use_).0
            }
            "react" => skillatoms::react(&a["a"], &a["b"]),
            "review" => crate::memory::referee::skill_review(a["events"].as_array().unwrap(), &[], a["log"].as_array().unwrap(),
                                                     &a["day"].to_string(), None),
            x => panic!("unknown fn {x}"),
        }
    }

    #[test]
    fn fusion_vectors() {
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/fusion_vectors.json")).unwrap();
        for (k, case) in v["cases"].as_array().unwrap().iter().enumerate() {
            let d = std::env::temp_dir().join(format!("lbfusion-{}-{k}", std::process::id()));
            let _ = std::fs::remove_dir_all(&d);
            std::fs::create_dir_all(&d).unwrap();
            for (rel, t) in v["fixtures"][case["fixture"].as_str().unwrap()].as_object().unwrap() {
                std::fs::write(d.join(rel), t.as_str().unwrap()).unwrap();
            }
            let name = case["name"].as_str().unwrap();
            for (i, step) in case["steps"].as_array().unwrap().iter().enumerate() {
                let got = call(&d, step["fn"].as_str().unwrap(), &step["args"]);
                assert_eq!(got, case["want"][i], "{name} step {i} {}", step["fn"]);
                let ops: Vec<J> = got["ops"].as_array().into_iter().flatten().map(J::from).collect();
                if !ops.is_empty() {
                    let rep = records::apply(&d, &ops, &json!({})).unwrap();
                    assert!(rep.rejected.is_empty(), "{name}: {:?}", rep.rejected);
                }
                if let Some(ev) = got["events"].as_array().filter(|e| !e.is_empty()) { // the commit's SKILLLOG rows
                    let au = crate::memory::referee::skill_audit(&d, ev, &[], 1).to_value();
                    let ops: Vec<J> = au["ops"].as_array().into_iter().flatten().map(J::from).collect();
                    records::apply(&d, &ops, &json!({})).unwrap();
                }
            }
            for (f, t) in case["files"].as_object().unwrap() {
                assert_eq!(std::fs::read_to_string(d.join(f)).unwrap(), t.as_str().unwrap(), "{name} {f}");
            }
            let _ = std::fs::remove_dir_all(&d);
        }
    }
}
