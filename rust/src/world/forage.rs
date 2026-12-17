//! Search / forage / scavenge finds (docs/features/forage-finds.md, power-system.md §7). The AI's {op: forage, focus?,
//! approach, role?, place?, set_name?} or the /forage command: one seeded 2d6 find roll + capability from the focus's
//! two roles (trials::swap_ok may swap one) vs target x the dial; degree -> [rarity step, count], rarity capped by the
//! place's danger + dungeon floor depth + the dial; `tries` a day per place, then picked clean for `restock_days`; a
//! success with doubles is a set PIECE, the last piece -> a rewards deed. FORAGE.md is code-owned (Records row ops).
//! Tuning + text: python/rpgtui/data/forage.json. Twin: python rpgtui/world/forage.py (vectors data/forage_vectors.json).
use crate::power::ascend::{fill, num};
use serde_json::{json, Value};
use std::path::Path;
use std::sync::{Mutex, OnceLock};

fn d() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/forage.json")).expect("forage.json"))
}

fn role_list() -> &'static Vec<String> {
    static R: OnceLock<Vec<String>> = OnceLock::new();
    R.get_or_init(|| {
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/trials.json")).expect("trials.json");
        strs(&v["role_list"])
    })
}

fn t(k: &str) -> String { d()["text"][k].as_str().unwrap_or("").to_string() }
fn n(k: &str) -> i64 { d()[k].as_i64().unwrap_or(0) }
fn strs(v: &Value) -> Vec<String> { v.as_array().into_iter().flatten().filter_map(|x| x.as_str().map(String::from)).collect() }
fn sv(v: &Value, k: &str) -> String { v[k].as_str().unwrap_or("").to_string() }
fn rar() -> Vec<String> { crate::items::loot::rar() }
fn roles_of(f: &str) -> Vec<String> { strs(&d()["focus"][f]["roles"]) }

/// " a b c " of the lowercase ASCII alnum words (python _toks).
fn toks(s: &str) -> String {
    let low: String = s.to_lowercase().chars().map(|c| if c.is_ascii_lowercase() || c.is_ascii_digit() { c } else { ' ' }).collect();
    format!(" {} ", low.split_whitespace().collect::<Vec<_>>().join(" "))
}

// ---------------------------------------------------------------- pure rules (the parity vectors)

/// A focus key (herbs / game / salvage / clues / loot)?
pub fn is_focus(w: &str) -> bool { d()["focus"].get(w).is_some() }

/// A focus key from the AI's focus word, else a word in focus + approach, else the default.
pub fn focus_of(focus: &str, approach: &str) -> String {
    let f = focus.trim().to_lowercase();
    if d()["focus"].get(&f).is_some() {
        return f;
    }
    let tx = toks(&format!("{f} {approach}"));
    strs(&d()["focus_order"]).into_iter()
        .find(|k| strs(&d()["focus"][k.as_str()]["words"]).iter().any(|w| tx.contains(&format!(" {w} "))))
        .unwrap_or_else(|| d()["focus_default"].as_str().unwrap_or("loot").to_string())
}

/// The rarity index a find may reach: danger_cap[danger] + depth steps + the dial (0..legendary).
pub fn cap(danger: i64, depth: i64, level: &str) -> i64 {
    let dc = d()["danger_cap"].as_array().unwrap();
    let dn = danger.clamp(0, dc.len() as i64 - 1) as usize;
    let deep = d()["depth_cap"].as_array().into_iter().flatten()
        .filter(|x| depth >= x[0].as_i64().unwrap_or(0)).map(|x| x[1].as_i64().unwrap_or(0)).max().unwrap_or(0);
    let s = dc[dn].as_i64().unwrap_or(0) + deep + d()["dial_cap"][level].as_i64().unwrap_or(0);
    s.clamp(0, rar().len() as i64 - 1)
}

/// [% any find (partial or better), % good find (full or better)] for 2d6 + capability vs target.
pub fn odds(capability: i64, target: i64) -> [i64; 2] {
    let hit = |m: i64| (1..=6).flat_map(|a| (1..=6).map(move |b| a + b)).filter(|s| s + capability - target >= m).count() as i64;
    [hit(-3) * 100 / 36, hit(0) * 100 / 36]
}

/// degree + dice + the cap -> {rarity, count, piece}; count 0 = nothing.
pub fn outcome(degree: &str, dice: &[i64], top: i64) -> Value {
    let dg = &d()["degree"][degree];
    let (step, count) = (dg[0].as_i64().unwrap_or(0), dg[1].as_i64().unwrap_or(0));
    let piece = strs(&d()["piece_degrees"]).iter().any(|x| x == degree) && dice.len() == 2 && dice[0] == dice[1];
    json!({"rarity": if count > 0 { rar()[step.min(top) as usize].clone() } else { String::new() }, "count": count, "piece": piece})
}

// ---------------------------------------------------------------- FORAGE.md (code-owned)

fn file() -> String { d()["file"].as_str().unwrap_or("FORAGE.md").to_string() }

/// [(key, latest row)] of the FORAGE.md table keyed by `col` (first-seen order, latest row wins).
fn rows(root: &Path, col: &str, other: &str) -> Vec<(String, Value)> {
    let mut out: Vec<(String, Value)> = vec![];
    for r in crate::power::ascend::table_rows(&crate::power::ascend::read(root, &file()), &[col, other]) {
        let k = sv(&r, col);
        match out.iter_mut().find(|x| x.0 == k) {
            Some(x) => x.1 = r,
            None => out.push((k, r)),
        }
    }
    out
}

fn row_op(col: &str, vals: Value, old: &[(String, Value)]) -> Value {
    let key = sv(&vals, col);
    let mut op = json!({"op": "row", "file": file(), "values": vals, "why": "forage (code)",
                        "create": d()[if col == "place" { "head_places" } else { "head_sets" }]});
    if old.iter().any(|x| x.0 == key) {
        let mut m = serde_json::Map::new();
        m.insert(col.to_string(), json!(key));
        op["match"] = Value::Object(m);
    }
    op
}

// ---------------------------------------------------------------- where the hero is

/// {key, name, danger, depth} of the hero's spot (a dungeon room or the world place); None = nowhere code knows.
pub fn here(root: &Path) -> Option<Value> {
    crate::core::store::save_of(root)?;
    let h = crate::world::explore::pos(root).0;
    let worst = |pid: &str| crate::world::explore::routes(root, Some(pid)).iter().map(|x| x["danger"].as_i64().unwrap_or(0)).max().unwrap_or(0);
    if h.starts_with("room:") {
        if let Some(r) = crate::world::explore::room(root, &h) {
            let dg = crate::world::explore::dungeon(root, &sv(&r, "dungeon"))?;
            return Some(json!({"key": r["id"], "name": format!("{} ({})", sv(&r, "name"), sv(&dg, "name")),
                               "danger": worst(&sv(&dg, "place")).max(n("dungeon_danger")), "depth": r["floor"]}));
        }
    }
    let pid = crate::world::explore::origin(root);
    if pid.is_empty() {
        return None;
    }
    Some(json!({"key": pid, "name": crate::world::explore::name(root, &pid), "danger": worst(&pid), "depth": 0}))
}

/// (tries used today, clean_until minute) at a place.
fn stock(root: &Path, key: &str, now: i64) -> (i64, i64) {
    let day = now / crate::core::clock::day_minutes(&crate::core::clock::calendar(root));
    match rows(root, "place", "tries").into_iter().find(|x| x.0 == key) {
        Some((_, r)) => (if num(&sv(&r, "day")) == day { num(&sv(&r, "tries")) } else { 0 }, num(&sv(&r, "clean_until"))),
        None => (0, 0),
    }
}

fn i(v: &Value) -> i64 { v.as_i64().unwrap_or(0) }

// ---------------------------------------------------------------- the find

/// One forage at the hero's spot. p = {focus?, approach?, role?, place?, set_name?}. -> {place, roll, drawn, cursor, find,
/// piece, deed, ops, note, minutes} or {error}: nothing changed, no dice drawn. Twin: forage.forage.
pub fn forage(root: &Path, p: &Value, seed: Option<u32>, cursor: Option<u32>, now: Option<i64>, level: Option<&str>) -> Value {
    let Some(save) = crate::core::store::save_of(root) else { return json!({"error": t("no_world")}) };
    let Some(h) = here(root) else { return json!({"error": t("no_place")}) };
    let (hkey, hname) = (sv(&h, "key"), sv(&h, "name"));
    let want = crate::core::records::clean(&crate::power::ascend::pys(&p["place"]));
    if !want.is_empty() && want.to_lowercase() != hkey.to_lowercase() && want.to_lowercase() != hname.to_lowercase() {
        let pid = crate::world::world::find(&save, &want);
        if !pid.is_empty() && pid != hkey {
            return json!({"error": fill(&t("elsewhere"), &[("here", hname), ("place", crate::world::explore::name(root, &pid))])});
        }
    }
    let now = now.unwrap_or_else(|| crate::core::clock::now(root));
    let cal = crate::core::clock::calendar(root);
    let dm = crate::core::clock::day_minutes(&cal);
    let (mut used, mut clean) = stock(root, &hkey, now);
    if clean > now {
        return json!({"error": fill(&t("clean"), &[("place", hname), ("date", crate::core::clock::render(clean, &cal))])});
    }
    let approach = crate::core::records::clean(&crate::power::ascend::pys(&p["approach"]));
    let focus = focus_of(&crate::power::ascend::pys(&p["focus"]), &approach);
    let (mut roles, mut swap) = (roles_of(&focus), String::new());
    let role = crate::power::ascend::pys(&p["role"]).trim().to_lowercase();
    if role_list().contains(&role) && !roles.contains(&role) {
        if crate::power::trials::swap_ok(&approach, &role, Some(root)) {
            roles = vec![role.clone(), roles[0].clone()];
            swap = fill(&t("swap"), &[("role", role)]);
        } else {
            swap = fill(&t("swap_no"), &[("role", role)]);
        }
    }
    let lv = level.unwrap_or_else(|| crate::world::difficulty::read(root));
    let pf = crate::power::power::profile_of(root);
    let a = crate::power::ascend::attrs(root, &pf);
    let top = cap(i(&h["danger"]), i(&h["depth"]), lv);
    let (seed, cursor) = crate::power::ascend::seed_cursor(root, seed, cursor);
    let ob = crate::core::pipeline::roll_checks(&json!({"checks": [{"actor": "hero", "action": format!("forage {focus}"), "stakes": "a find",
        "capability": crate::power::ascend::cap(&a, &roles[0], &roles[1]), "situational": 0,
        "target": crate::world::difficulty::adjust_target(n("target"), lv), "opposed_by": "", "opp_capability": 0, "opp_situational": 0}]}),
        seed, cursor).into_iter().next().unwrap_or(Value::Null);
    let dice: Vec<i64> = ob["dice"].as_array().into_iter().flatten().map(i).collect();
    let o = outcome(&sv(&ob, "degree"), &dice, top);
    let words = strs(&pf["finds"]).join(", ");
    let cat = sv(&d()["focus"][focus.as_str()], "category");
    let find = if i(&o["count"]) > 0 {
        json!({"focus": focus, "category": cat, "rarity": o["rarity"], "count": o["count"]})
    } else { Value::Null };
    let mut result = if find.is_null() { t("nothing") } else {
        fill(&t("found"), &[("count", o["count"].to_string()), ("rarity", sv(&o, "rarity")), ("category", cat),
                            ("words", if words.is_empty() { String::new() } else { fill(&t("words"), &[("words", words)]) })])
    };
    let day = now / dm;
    used += 1;
    let places = rows(root, "place", "tries");
    let left = if used >= n("tries") {
        clean = (day + n("restock_days")) * dm;
        fill(&t("picked"), &[("place", hname.clone()), ("date", crate::core::clock::render(clean, &cal))])
    } else {
        fill(&t("left"), &[("n", (n("tries") - used).to_string()), ("tries", n("tries").to_string())])
    };
    let mut ops = vec![row_op("place", json!({"place": hkey, "day": day.to_string(), "tries": used.to_string(),
        "clean_until": (if used >= n("tries") { clean } else { 0 }).to_string()}), &places)];
    let (mut piece, mut deed) = (Value::Null, Value::Null);
    if o["piece"] == json!(true) && !find.is_null() {
        let sets = rows(root, "set", "have");
        piece = match sets.iter().find(|(_, s)| num(&sv(s, "have")) < num(&sv(s, "of"))) {
            Some((_, s)) => json!({"set": s["set"], "name": s["name"], "have": num(&sv(s, "have")) + 1, "of": num(&sv(s, "of"))}),
            None => {
                let mx = n("name_max") as usize;
                let mut name: String = crate::core::records::clean(&crate::power::ascend::pys(&p["set_name"])).chars().take(mx).collect();
                if name.is_empty() {
                    name = fill(&t("set_default"), &[("place", hname.clone())]).chars().take(mx).collect();
                }
                json!({"set": format!("set-{}", sets.len() + 1), "name": name, "have": 1,
                       "of": if dice[0] >= n("set_three_at") { 3 } else { 2 }})
            }
        };
        ops.push(row_op("set", json!({"set": piece["set"], "name": piece["name"], "have": piece["have"].to_string(),
                                       "of": piece["of"].to_string()}), &sets));
        let pv = |k: &str| match &piece[k] { Value::String(s) => s.clone(), x => x.to_string() };
        result += &fill(&t("piece"), &[("set", pv("set")), ("name", pv("name")), ("have", pv("have")), ("of", pv("of"))]);
        if i(&piece["have"]) >= i(&piece["of"]) {
            let mut dp = d()["set_deed"][pv("of").as_str()].clone();
            dp["what"] = json!(format!("completed {}", pv("name")));
            deed = crate::power::rewards::deed(&dp)["deed"].clone();
            if deed.is_object() {
                let tier = sv(&deed, "tier");
                result += &fill(&t("complete"), &[("name", pv("name")), ("of", pv("of")), ("tier", tier.clone()),
                    ("floor", crate::power::rewards::floor_text(&crate::power::rewards::floors(&tier, lv)))]);
            }
        }
    }
    let note = fill(&t("note"), &[("focus", focus.clone()), ("roles", roles.join("+")), ("swap", swap), ("place", hname),
        ("total", ob["total"].to_string()), ("target", ob["target"].to_string()), ("degree", sv(&ob, "degree")),
        ("result", result), ("left", left)]);
    json!({"place": hkey, "roll": ob, "drawn": 2, "cursor": cursor + 2, "find": find, "piece": piece, "deed": deed, "ops": ops,
           "note": note, "minutes": n("minutes")})
}

/// engine-fixes-2026-12-15.md (paid GUI round 1): a /forage find -> {op: the code-made loot request (<rarity> <the
/// focus's plain item>, data fallback), line: the shown line}; None = no count or no fallback (clues are never an item).
/// engine queues it (CMD_FINDS) for the turn that narrates the find. Twin: python forage.fallback.
pub fn fallback(find: &Value) -> Option<Value> {
    if !crate::core::records::J::from(&find["count"]).truthy() {
        return None;
    }
    let fb = d()["fallback"].get(find["focus"].as_str()?)?;
    let name = format!("{} {}", sv(find, "rarity"), sv(fb, "item"));
    let line = fill(&t("found_code"), &[("count", find["count"].to_string()), ("name", name.clone())]);
    Some(json!({"op": {"op": "loot", "name": name, "kind": fb["kind"], "rarity": find["rarity"], "qty": find["count"],
                       "why": "forage find (code)"}, "line": line}))
}

static DONE: Mutex<Vec<String>> = Mutex::new(Vec::new());

/// engine dispatch: the AI's {op: forage, ...}; one per turn (a second in the same turn is refused).
pub fn run(root: &Path, c: &Value, cursor: Option<u32>) -> Value {
    let lt = crate::core::validate::state_map(root).into_iter().find(|(k, _)| k == "last_turn").map(|x| x.1).unwrap_or_default();
    let k = format!("{}|{lt}", root.display());
    let mut done = DONE.lock().unwrap_or_else(|p| p.into_inner());
    if done.contains(&k) {
        return json!({"error": t("once")});
    }
    let r = forage(root, c, None, cursor, None, None);
    if r.get("error").is_none() {
        done.push(k);
        let cut = done.len().saturating_sub(16);
        done.drain(..cut);
    }
    r
}

// ---------------------------------------------------------------- CODE FACTS

/// clock::register: here's tries / cap / best odds (or picked clean), other places picked clean (max 3), open sets.
pub fn facts_lines(root: &Path) -> String { facts_at(root, None) }

pub fn facts_at(root: &Path, now: Option<i64>) -> String {
    let Some(h) = here(root) else { return String::new() };
    let (hkey, hname) = (sv(&h, "key"), sv(&h, "name"));
    let now = now.unwrap_or_else(|| crate::core::clock::now(root));
    let (cal, lv) = (crate::core::clock::calendar(root), crate::world::difficulty::read(root));
    let (used, clean) = stock(root, &hkey, now);
    let mut lines = vec![];
    if clean > now {
        lines.push(fill(&t("fact_clean"), &[("place", hname), ("date", crate::core::clock::render(clean, &cal))]));
    } else {
        let pf = crate::power::power::profile_of(root);
        let a = crate::power::ascend::attrs(root, &pf);
        let mut best = (String::new(), i64::MIN);
        for f in strs(&d()["focus_order"]) {
            let r = roles_of(&f);
            let c = crate::power::ascend::cap(&a, &r[0], &r[1]);
            if c > best.1 {
                best = (f, c);
            }
        }
        let o = odds(best.1, crate::world::difficulty::adjust_target(n("target"), lv));
        let words = strs(&pf["finds"]).join(", ");
        lines.push(fill(&t("fact"), &[("place", hname), ("left", (n("tries") - used).to_string()), ("tries", n("tries").to_string()),
            ("cap", rar()[cap(i(&h["danger"]), i(&h["depth"]), lv) as usize].clone()), ("focus", best.0), ("any", o[0].to_string()),
            ("good", o[1].to_string()), ("words", if words.is_empty() { String::new() } else { format!("; finds: {words}") })]));
    }
    let other: Vec<String> = rows(root, "place", "tries").into_iter()
        .filter(|(k, r)| *k != hkey && num(&sv(r, "clean_until")) > now)
        .map(|(k, r)| format!("{} until {}", if k.starts_with("room:") { k.clone() } else { crate::world::explore::name(root, &k) },
                              crate::core::clock::render(num(&sv(&r, "clean_until")), &cal)))
        .take(3).collect();
    if !other.is_empty() {
        lines.push(fill(&t("fact_picked"), &[("list", other.join("; "))]));
    }
    let sets: Vec<String> = rows(root, "set", "have").into_iter().filter(|(_, s)| num(&sv(s, "have")) < num(&sv(s, "of")))
        .map(|(_, s)| format!("{} {}/{}", sv(&s, "name"), sv(&s, "have"), sv(&s, "of"))).collect();
    if !sets.is_empty() {
        lines.push(fill(&t("fact_sets"), &[("list", sets.join("; "))]));
    }
    lines.join("\n")
}

#[cfg(test)]
mod tests {
    use super::*;
    const V: &str = include_str!("../../../python/rpgtui/data/forage_vectors.json");

    #[test]
    fn forage_vectors() {
        let v: Value = serde_json::from_str(V).unwrap();
        let w = &v["want"];
        for (c, want) in v["focus"].as_array().unwrap().iter().zip(w["focus"].as_array().unwrap()) {
            assert_eq!(json!(focus_of(c[0].as_str().unwrap(), c[1].as_str().unwrap())), *want, "{c}");
        }
        for (c, want) in v["cap"].as_array().unwrap().iter().zip(w["cap"].as_array().unwrap()) {
            assert_eq!(json!(cap(i(&c[0]), i(&c[1]), c[2].as_str().unwrap())), *want, "{c}");
        }
        for (c, want) in v["odds"].as_array().unwrap().iter().zip(w["odds"].as_array().unwrap()) {
            assert_eq!(json!(odds(i(&c[0]), i(&c[1]))), *want, "{c}");
        }
        for (c, want) in v["outcome"].as_array().unwrap().iter().zip(w["outcome"].as_array().unwrap()) {
            let dice: Vec<i64> = c[1].as_array().unwrap().iter().map(i).collect();
            assert_eq!(outcome(c[0].as_str().unwrap(), &dice, i(&c[2])), *want, "{c}");
        }
    }

    #[test]
    fn forage_fallback() { // python forage.check has the same cases
        let fb = fallback(&json!({"focus": "herbs", "category": "x", "rarity": "uncommon", "count": 2})).unwrap();
        assert_eq!(fb["op"], json!({"op": "loot", "name": "uncommon herbs", "kind": "consumable", "rarity": "uncommon", "qty": 2,
                                    "why": "forage find (code)"}));
        assert_eq!(fb["line"], "Found (code): 2 x uncommon herbs");
        assert!(fallback(&json!({"focus": "clues", "rarity": "common", "count": 1})).is_none() && fallback(&Value::Null).is_none());
    }

    #[test]
    fn forage_scenario() {
        let v: Value = serde_json::from_str(V).unwrap();
        let (sc, w) = (&v["scenario"], &v["want"]);
        let dir = std::env::temp_dir().join(format!("lb_forage_{}", std::process::id())).join("vale");
        let _ = std::fs::remove_dir_all(&dir);
        let save = crate::core::store::Save::open(&dir).unwrap();
        assert!(crate::world::world::store_world(&save, &sc["world"], None).unwrap().is_empty());
        for (name, text) in sc["files"].as_object().unwrap() {
            crate::core::store::write(&dir.join(name), text.as_str().unwrap()).unwrap();
        }
        assert_eq!(crate::world::explore::add_route(&dir, &sc["route"])["errors"], w["route"]);
        let tm = i(&sc["now"]);
        let lv = sc["level"].as_str().unwrap();
        assert_eq!(facts_at(&dir, Some(tm)), w["facts0"].as_str().unwrap());
        for (k, run) in sc["runs"].as_array().unwrap().iter().enumerate() {
            let r = forage(&dir, &run[2], Some(i(&run[0]) as u32), Some(i(&run[1]) as u32), Some(tm), Some(lv));
            assert_eq!(r, w["runs"][k], "run {k}");
            if let Some(ops) = r["ops"].as_array() {
                let js: Vec<crate::core::records::J> = ops.iter().map(crate::core::records::J::from).collect();
                crate::core::records::apply(&dir, &js, &json!({})).unwrap();
            }
        }
        assert_eq!(facts_at(&dir, Some(tm)), w["facts1"].as_str().unwrap());
        assert_eq!(facts_at(&dir, Some(tm + n("restock_days") * 1440)), w["facts2"].as_str().unwrap());
        drop(save);
        let _ = std::fs::remove_dir_all(dir.parent().unwrap());
    }
}
