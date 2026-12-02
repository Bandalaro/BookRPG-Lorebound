//! The Skill-smith (docs/features/skill-smith.md): a background crew role in the idle wave, never in the player's
//! wait. Code plans the jobs (<= smith.max_items per call, ONE call per wave), the model only invents words: rename (a
//! reached node with a code name), tag (a bare hero skill: atoms -> SKILLFX ## Kinds, ladder tags), node (PRE-NAME
//! the nearest predicted evolution-map nodes, stored HIDDEN), enemy (a witnessed skill still named by its id), learn
//! (learning-item hook). Hidden names live in game.db `smith_name` (no .md copy, never in a prompt) until `reveal`.
//! Twin: python rpgtui/power/smith.py (parity: data/smith_vectors.json).
use crate::core::records::J;
use serde_json::{json, Value};
use std::collections::HashSet;
use std::path::Path;
use std::sync::OnceLock;

pub const SQL: &str = "CREATE TABLE IF NOT EXISTS smith_name (key TEXT PRIMARY KEY, owner TEXT, edge TEXT, name TEXT, about TEXT, turn INTEGER, state TEXT)";
const FX: &str = "SKILLFX.md";

pub fn s() -> &'static Value {
    &crate::social::crew::c()["smith"]
}

fn sn(k: &str) -> usize {
    s()[k].as_u64().unwrap_or(0) as usize
}

fn fxcfg() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/skillfx.json")).expect("skillfx.json"))
}

fn strs(v: &Value) -> Vec<String> {
    v.as_array().into_iter().flatten().filter_map(|x| x.as_str().map(String::from)).collect()
}

fn st(v: &Value) -> String {
    v.as_str().unwrap_or("").to_string()
}

/// python " ".join(v.split()).replace("|", "/")[:n].strip() (strings only)
fn clean(v: &Value, n: usize) -> String {
    let Some(t) = v.as_str() else { return String::new() };
    t.split_whitespace().collect::<Vec<_>>().join(" ").replace('|', "/").chars().take(n).collect::<String>().trim().to_string()
}

/// The code name of a node with no stored name: element + form words (else verb + delivery, else wild), title case,
/// at most template_words words. Twin: python template_name.
pub fn template_name(atoms: &[String]) -> String {
    let ids = |axes: &[&str]| -> Vec<String> {
        let set: std::collections::BTreeSet<&String> = atoms.iter().collect();
        axes.iter().flat_map(|ax| set.iter().filter(|a| a.split(':').next() == Some(*ax))
            .map(|a| a.split_once(':').map_or(String::new(), |x| x.1.to_string())).collect::<Vec<_>>()).collect()
    };
    let mut words = ids(&["element", "form"]);
    if words.is_empty() { words = ids(&["verb", "delivery"]); }
    if words.is_empty() { words = ids(&["wild"]); }
    let ws: Vec<String> = words.iter().flat_map(|x| x.split(['-', '_', ' ']).filter(|w| !w.is_empty()).map(String::from).collect::<Vec<_>>())
        .take(sn("template_words")).map(|w| { let mut c = w.chars(); c.next().map_or(String::new(), |f| f.to_uppercase().collect::<String>() + c.as_str()) }).collect();
    if ws.is_empty() { st(&s()["template_none"]) } else { ws.join(" ") }
}

// ---------------------------------------------------------------- the hidden name table

/// Every stored name WITH the hidden ones (gm-secret: code and the Smith only, never the player).
pub fn names(root: &Path) -> Vec<Value> {
    let Some(sv) = crate::core::store::save_of(root) else { return vec![] };
    sv.tx(|c| {
        let _ = c.execute_batch(SQL);
        let mut q = c.prepare("SELECT key, owner, edge, name, about, turn, state FROM smith_name ORDER BY turn, key").map_err(|e| e.to_string())?;
        let v = q.query_map([], |r| {
            let g = |i: usize| r.get::<_, Option<String>>(i).map(|x| x.unwrap_or_default());
            Ok(json!({"key": g(0)?, "owner": g(1)?, "edge": g(2)?, "name": g(3)?, "about": g(4)?,
                      "turn": r.get::<_, Option<i64>>(5)?.unwrap_or(0), "state": g(6)?}))
        }).and_then(|x| x.collect::<Result<Vec<_>, _>>()).map_err(|e| e.to_string());
        v
    }).unwrap_or_default()
}

pub fn name_for(root: &Path, key: &str) -> Option<Value> {
    names(root).into_iter().find(|r| r["key"] == key)
}

fn exec(root: &Path, sql: &str, args: &[&dyn rusqlite::ToSql]) {
    if let Some(sv) = crate::core::store::save_of(root) {
        let _ = sv.tx(|c| {
            let _ = c.execute_batch(SQL);
            c.execute(sql, args).map(|_| ()).map_err(|e| e.to_string())
        });
    }
}

#[allow(clippy::too_many_arguments)]
fn put(root: &Path, key: &str, owner: &str, edge: &str, name: &str, about: &str, turn: i64, state: &str) {
    exec(root, "INSERT OR REPLACE INTO smith_name(key, owner, edge, name, about, turn, state) VALUES (?1,?2,?3,?4,?5,?6,?7)",
         &[&key, &owner, &edge, &name, &about, &turn, &state]);
}

/// The reached node `key` (its kind_key) -> {name, about, source}: the hidden name, now shown; none stored -> the
/// code name, stored as `template` (the Smith renames it next wave). The evolution map's reached-node moment calls
/// this. Twin: python reveal.
pub fn reveal(root: &Path, key: &str, owner: &str, edge: &str, turn: i64) -> Value {
    match name_for(root, key) {
        Some(r) if r["state"] != "template" => {
            if r["state"] == "hidden" {
                exec(root, "UPDATE smith_name SET state='shown', turn=?1 WHERE key=?2", &[&turn, &key]);
            }
            json!({"name": r["name"], "about": r["about"], "source": "smith"})
        }
        Some(r) => json!({"name": r["name"], "about": "", "source": "template"}),
        None => {
            let at: Vec<String> = key.split('+').filter(|a| !a.is_empty()).map(String::from).collect();
            let name = template_name(&at);
            put(root, key, owner, edge, &name, "", turn, "template");
            json!({"name": name, "about": "", "source": "template"})
        }
    }
}

// ---------------------------------------------------------------- planning (code only)

/// learning-items.md: the unnamed teachings of the hero's learning items (named HIDDEN until studied).
pub fn learning_jobs(root: &Path) -> Vec<Value> {
    crate::power::learning::smith_jobs(root)
}

fn unnamed(w: &Value) -> bool {
    let n = st(&w["name"]);
    n.is_empty() || n == st(&w["skill"]) || !n.chars().any(|c| c.is_ascii_uppercase() || c == ' ')
}

/// This wave's Smith jobs, best first, at most max_items (rename > tag > node > enemy > learn, per tier). Twin: jobs.
pub fn jobs(root: &Path, tier: &str) -> Vec<Value> {
    let kinds = strs(&s()["tiers"][tier]);
    if kinds.is_empty() || crate::core::store::save_of(root).is_none() {
        return vec![];
    }
    let m = crate::power::evomap::map(root);
    let have = names(root);
    let has = |k: &str| have.iter().any(|r| r["key"] == k);
    let mut out: Vec<Value> = have.iter().filter(|r| r["state"] == "template").map(|r| {
        let at: Vec<String> = st(&r["key"]).split('+').filter(|a| !a.is_empty()).map(String::from).collect();
        json!({"kind": "rename", "key": r["key"], "owner": r["owner"], "edge": r["edge"], "old": r["name"],
               "line": crate::power::skillatoms::kind_line(&at)})
    }).collect();
    let bare: HashSet<String> = crate::power::ladder::skills(root, "").into_iter().filter(|s| s.tags.is_empty()).map(|s| s.skill).collect();
    let owned = m["owned"].as_array().cloned().unwrap_or_default();
    for o in &owned {
        let sid = st(&o["skill"]);
        let placed = o["placed"].as_bool().unwrap_or(false);
        if (placed || bare.contains(&sid)) && !has(&format!("tag:{sid}")) {
            out.push(json!({"kind": "tag", "key": sid, "owner": m["hero"], "name": o["name"], "rank": o["rank"],
                            "atoms": placed, "tags": bare.contains(&sid)}));
        }
    }
    let mut os: Vec<&Value> = if kinds.iter().any(|k| k == "node") { owned.iter().collect() } else { vec![] };
    os.sort_by_key(|o| (-o["used"].as_i64().unwrap_or(0), -o["rank"].as_i64().unwrap_or(0))); // stable
    if tier != "full" { os.truncate(1); } // medium: the hero's most-used skill only
    let mut nodes: Vec<(i64, usize, usize, &Value, &Value)> = vec![];
    for (i, o) in os.iter().enumerate() {
        for (j, n) in o["next"].as_array().into_iter().flatten().enumerate() {
            nodes.push((n["distance"].as_i64().unwrap_or(0), i, j, o, n));
        }
    }
    nodes.sort_by_key(|x| (x.0, x.1, x.2));
    let mut seen: HashSet<String> = have.iter().map(|r| st(&r["key"])).collect();
    for (_, _, _, o, n) in nodes {
        let k = st(&n["kind_key"]);
        if seen.insert(k.clone()) {
            out.push(json!({"kind": "node", "key": k, "owner": o["skill"], "edge": n["edge"], "parent": o["name"],
                            "parent_line": o["kind_line"], "line": st(&n["kind_line"]).replace("??? · ", ""), "unlock": n["unlock"]}));
        }
    }
    if kinds.iter().any(|k| k == "enemy") {
        for w in m["witnessed"].as_array().into_iter().flatten() {
            let k = strs(&w["atoms"]).join("+");
            if unnamed(w) && !has(&k) {
                out.push(json!({"kind": "enemy", "key": k, "owner": w["actor"], "skill": w["skill"], "line": w["kind_line"]}));
            }
        }
    }
    if kinds.iter().any(|k| k == "learn") { out.extend(learning_jobs(root)); }
    let mut out: Vec<Value> = out.into_iter().filter(|j| kinds.contains(&st(&j["kind"]))).take(sn("max_items")).collect();
    for (i, j) in out.iter_mut().enumerate() {
        j["id"] = json!(format!("{}{}", &st(&j["kind"])[..1], i + 1));
    }
    out
}

fn taken(root: &Path, m: &Value) -> Vec<String> {
    let mut t: Vec<String> = m["owned"].as_array().into_iter().flatten().chain(m["witnessed"].as_array().into_iter().flatten())
        .map(|x| st(&x["name"])).chain(names(root).into_iter().filter(|r| r["state"] == "hidden" || r["state"] == "shown").map(|r| st(&r["name"])))
        .collect::<std::collections::BTreeSet<_>>().into_iter().collect();
    t.sort_by_key(|x| x.to_lowercase()); // stable: python sorted(key=str.lower)
    t
}

/// [system (stable), user (this wave's data + jobs)] for one Smith call. Twin: messages.
pub fn messages(root: &Path, items: &[Value]) -> Vec<Value> {
    let m = crate::power::evomap::map(root);
    let lines: Vec<String> = items.iter().map(|j| {
        let want = match (j["atoms"] == true, j["tags"] == true) { (true, true) => "atoms and tags", (true, false) => "atoms", (false, true) => "tags", _ => "" };
        let vals: Vec<(String, String)> = j.as_object().into_iter().flatten()
            .map(|(k, v)| (k.clone(), match v { Value::String(x) => x.clone(), Value::Bool(b) => if *b { "True".into() } else { "False".into() }, x => x.to_string() }))
            .chain([("want".to_string(), want.to_string())]).collect();
        let vr: Vec<(&str, &str)> = vals.iter().map(|(k, v)| (k.as_str(), v.as_str())).collect();
        crate::core::pipeline::fill(&st(&s()["lines"][st(&j["kind"]).as_str()]), &vr)
    }).collect();
    let tag_list = if items.iter().any(|j| j["kind"] == "tag" && j["tags"] == true) {
        let pt = crate::power::ladder::prompt_text();
        format!("{}\n{}", st(&s()["tag_list"]), pt.rsplit_once("Tags:\n").map_or("", |x| x.1))
    } else { String::new() };
    let owned = m["owned"].as_array().into_iter().flatten().map(|o| format!("{} ({})", st(&o["name"]), st(&o["kind_line"]))).collect::<Vec<_>>().join("; ");
    let genre = st(&m["genre"]);
    let (schema, taken) = (s()["schema"].to_string(), taken(root, &m).join(", "));
    let or = |x: &str| if x.is_empty() { "-".to_string() } else { x.to_string() };
    let (genre, owned, taken, jobs) = (or(&genre), or(&owned), or(&taken), lines.join("\n"));
    let v = [("schema", schema.as_str()), ("genre", &genre), ("owned", &owned), ("taken", &taken), ("tag_list", &tag_list), ("jobs", &jobs)];
    crate::social::crew::role_messages("smith", &v)
}

/// A SKILLFX ## Kinds row for an untagged skill (skillfx's own row shape: atoms, kind, line).
fn kinds_op(root: &Path, hero: &str, sid: &str, atoms: &[String], rank: i64) -> Vec<J> {
    let c = crate::power::skillatoms::compose(&json!(atoms), rank.max(1), 0, &Value::Null);
    let kk = st(&c["kind_key"]);
    if kk.is_empty() { return vec![]; }
    let vals = vec![("atoms".to_string(), J::s(&kk)), ("kind".into(), J::s(&st(&c["id"]))), ("line".into(), J::s(&st(&c["line"])))];
    let text = String::from_utf8_lossy(&crate::core::store::read(&root.join(FX)).unwrap_or_default()).replace("\r\n", "\n");
    let lines: Vec<&str> = text.split('\n').collect();
    let hit = crate::core::records::tables(&text).iter().filter(|t| t.head.iter().any(|h| h == "atoms")).any(|t| t.rows.iter().any(|&i| {
        let cs = crate::core::records::cells(lines[i]);
        let g = |k: &str| t.head.iter().position(|h| h == k).and_then(|p| cs.get(p)).cloned().unwrap_or_default();
        g("actor") == hero && g("skill") == sid
    }));
    let m = |k: &str, v: &str| (k.to_string(), J::s(v));
    if hit {
        return vec![J::Obj(vec![m("op", "row"), m("file", FX), ("match".into(), J::Obj(vec![m("actor", hero), m("skill", sid)])),
                                ("values".into(), J::Obj(vals)), m("why", "smith")])];
    }
    let mut v2 = vec![m("actor", hero), m("skill", sid)];
    v2.extend(vals);
    vec![J::Obj(vec![m("op", "row"), m("file", FX), ("values".into(), J::Obj(v2)),
                     m("create", fxcfg()["kinds_head"].as_str().unwrap_or("")), m("why", "smith")])]
}

/// The Smith's reply -> stored names / tag ops: {stored, errors, ops (Records ops for the caller to apply), renamed
/// [[old, new, about]], dup}. Twin: python keep.
pub fn keep(root: &Path, items: &[Value], reply: &Value, turn: i64) -> (usize, Vec<String>, Vec<J>, Vec<[String; 3]>, usize) {
    let got: Vec<&Value> = reply["items"].as_array().into_iter().flatten().filter(|x| x.is_object()).collect();
    let m = crate::power::evomap::map(root);
    let mut taken: HashSet<String> = taken(root, &m).into_iter().map(|x| x.to_lowercase()).collect();
    let (mut stored, mut errors, mut ops, mut renamed, mut dup) = (0, vec![], vec![], vec![], 0);
    for j in items {
        let id = st(&j["id"]);
        // python dict by id: the LAST answer with an id wins
        let Some(a) = got.iter().rev().find(|x| match &x["id"] { Value::String(s) => *s == id, Value::Null => false, v => v.to_string() == id }) else {
            errors.push(format!("{id}: no answer"));
            continue;
        };
        if j["kind"] == "tag" {
            let mut o: Vec<J> = vec![];
            if j["atoms"] == true {
                let at = strs(&crate::power::skillatoms::validate(&json!(a["atoms"].as_array().cloned().unwrap_or_default()))["atoms"]);
                if !at.is_empty() { o = kinds_op(root, &st(&j["owner"]), &st(&j["key"]), &at, j["rank"].as_i64().unwrap_or(0)); }
            }
            if j["tags"] == true && a["tags"].as_array().is_some_and(|t| !t.is_empty()) {
                let tags: Vec<String> = a["tags"].as_array().unwrap().iter().map(|x| match x { Value::String(s) => s.clone(), v => v.to_string() }).collect();
                if let Some(J::Arr(x)) = crate::power::ladder::tag_skill(root, &st(&j["name"]), &json!(tags), "").get("ops") { o.extend(x.iter().cloned()); }
            }
            put(root, &format!("tag:{}", st(&j["key"])), &st(&j["owner"]), "tag", "", "", turn, "tagged"); // answered: never asked again
            if !o.is_empty() {
                ops.extend(o);
                stored += 1;
            }
            continue;
        }
        let (name, about) = (clean(&a["name"], sn("name_max")), clean(&a["about"], sn("about_max")));
        if name.is_empty() {
            errors.push(format!("{id}: no name"));
            continue;
        }
        if taken.contains(&name.to_lowercase()) {
            dup += 1;
            errors.push(format!("{id}: \"{name}\" is taken, give another name"));
            continue;
        }
        taken.insert(name.to_lowercase());
        let state = match st(&j["kind"]).as_str() { "rename" | "enemy" => "shown", _ => "hidden" };
        let edge = j["edge"].as_str().unwrap_or("witnessed");
        put(root, &st(&j["key"]), &st(&j["owner"]), edge, &name, &about, turn, state);
        if j["kind"] == "rename" {
            renamed.push([st(&j["old"]), name, about]);
        }
        stored += 1;
    }
    (stored, errors, ops, renamed, dup)
}

/// The Director's prep lines for this wave's renames (a story-safe rename note).
pub fn renamed_lines(renamed: &[[String; 3]]) -> Vec<String> {
    renamed.iter().map(|[o, n, a]| crate::core::pipeline::fill(&st(&s()["renamed"]), &[("old", o), ("new", n), ("about", a)])).collect()
}

#[cfg(test)]
mod tests {
    use super::*;
    const V: &str = include_str!("../../../python/rpgtui/data/smith_vectors.json");

    #[test]
    fn smith_vectors() {
        let v: Value = serde_json::from_str(V).unwrap();
        for c in v["cases"].as_array().unwrap() {
            let a = &c["args"];
            let got = match c["fn"].as_str().unwrap() {
                "template_name" => json!(template_name(&strs(&a["atoms"]))),
                "inst_template" => crate::power::institution::template(&st(&a["name"]), &st(&a["kind"]), &st(&a["lens"])),
                f => panic!("{f}"),
            };
            assert_eq!(got, c["expect"], "{c}");
        }
    }

    #[test]
    fn smith_scenario() {
        let dir = std::env::temp_dir().join(format!("lb_smith_{}", std::process::id())).join("vale");
        let _ = std::fs::remove_dir_all(&dir);
        let save = crate::core::store::Save::open(&dir).unwrap();
        for (n, t) in [("STATE.md", "| field | value |\n|---|---|\n| character_id | hero |\n| last_turn | T0004 |\n"),
                       ("CAMPAIGN.md", "| field | value |\n|---|---|\n| genre | fantasy |\n"),
                       ("CHARACTER.md", "# Hero\n## Skills\n| skill | rank |\n|---|---|\n| Ember Lance | 2 |\n"),
                       (FX, "# SKILLFX\n\n## Kinds\n| actor | skill | atoms | kind | line | floor | turn |\n|---|---|---|---|---|---|---|\n| npc:vex | shadow-step | move+shadow+self | x | x |  | T0002 |\n")] {
            crate::core::store::write(&dir.join(n), t).unwrap();
        }
        assert!(jobs(&dir, "single").is_empty());
        let kinds = |t: &str| jobs(&dir, t).iter().map(|j| st(&j["kind"])).collect::<Vec<_>>();
        assert!(kinds("small").iter().all(|k| k == "tag"));
        assert!(kinds("medium").iter().all(|k| k == "tag" || k == "node"));
        let js = jobs(&dir, "full");
        assert_eq!(js[0]["id"], "t1");
        assert!(js.len() <= 3);
        let ms = messages(&dir, &js);
        assert!(ms[1]["content"].as_str().unwrap().contains("TAG LIST") && ms[1]["content"].as_str().unwrap().contains("Ember Lance"));
        let reply = json!({"items": [{"id": "t1", "atoms": ["strike", "fire", "spear"], "tags": []},
                                     {"id": js[1]["id"], "name": "Cinder Wake", "about": "a trail of embers"},
                                     {"id": js[2]["id"], "name": "Ember Lance", "about": "dup"}]});
        let (stored, _e, ops, _r, dup) = keep(&dir, &js, &reply, 4);
        assert_eq!((stored, dup), (2, 1));
        crate::core::records::apply_to(&dir, &ops, &json!({"mode": "SMITH"}), false).unwrap();
        assert!(crate::core::store::read_to_string(&dir.join(FX)).unwrap().contains("fire"));
        let k1 = st(&js[1]["key"]);
        assert_eq!(name_for(&dir, &k1).unwrap()["state"], "hidden");
        assert_eq!(reveal(&dir, &k1, "", "", 5), json!({"name": "Cinder Wake", "about": "a trail of embers", "source": "smith"}));
        let k = "element:frost+form:lance+verb:harm";
        assert_eq!(reveal(&dir, k, "ember-lance", "shift", 5)["name"], "Frost Lance");
        let rn: Vec<Value> = jobs(&dir, "small").into_iter().filter(|j| j["kind"] == "rename").collect();
        let (_, _, _, renamed, _) = keep(&dir, &rn, &json!({"items": [{"id": "r1", "name": "Rime Fang", "about": "a spear of winter"}]}), 6);
        assert_eq!(renamed, vec![["Frost Lance".to_string(), "Rime Fang".into(), "a spear of winter".into()]]);
        assert_eq!(name_for(&dir, k).unwrap()["state"], "shown");
        assert!(jobs(&dir, "full").iter().all(|j| j["kind"] != "tag"));
        save.close();
        drop(save);
        crate::core::store::rm_tree(dir.parent().unwrap());
    }
}
