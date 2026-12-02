//! TESTS: sect tests, class advancement, guild exams, academy entrance... (docs/features/ladder-breakthroughs-trials.md;
//! power-system.md §5). Twin: python rpgtui/power/trials.py; both read python/rpgtui/data/trials.json, pinned by
//! data/trials_vectors.json. trial_start fixes 3-5 stages + targets (grade x dial); trial_stage rolls one stage per turn
//! (ingenuity may swap its role when the approach names it); the last stage places the hero by score (a TITLES row, a
//! deed at the place's tier, rivals placed near for the AI to name) or sets a retry date. TRIALS.md is code-owned.
use crate::power::ascend::{self, fill, g, num, pys};
use serde_json::{json, Value};
use std::path::Path;
use std::sync::OnceLock;

fn d() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/trials.json")).expect("trials.json"))
}

fn t(k: &str) -> String { d()["text"][k].as_str().unwrap_or("").to_string() }
fn ci(k: &str) -> i64 { d()[k].as_i64().unwrap_or(0) }

fn name_max() -> usize {
    static N: OnceLock<usize> = OnceLock::new();
    *N.get_or_init(|| serde_json::from_str::<Value>(include_str!("../../../python/rpgtui/data/loot.json")).ok()
        .and_then(|v| v["name_max"].as_u64()).unwrap_or(60) as usize)
}

/// python re.sub(pattern, sep, s.lower()) for [^a-z0-9]+.
fn squash(s: &str, sep: char) -> String {
    let mut out = String::new();
    let mut gap = false;
    for ch in s.to_lowercase().chars() {
        if ch.is_ascii_lowercase() || ch.is_ascii_digit() {
            out.push(ch);
            gap = false;
        } else if !gap {
            out.push(sep);
            gap = true;
        }
    }
    out
}

fn slug(s: &str) -> String {
    let x: String = squash(s, '-').trim_matches('-').chars().take(40).collect();
    if x.is_empty() { "trial".into() } else { x }
}

pub fn rows(root: &Path) -> Vec<Value> {
    ascend::table_rows(&ascend::read(root, d()["file"].as_str().unwrap_or("TRIALS.md")), &["trial", "state"])
}

fn latest(root: &Path) -> Vec<Value> {
    let mut last: Vec<(String, Value)> = vec![];
    for r in rows(root) {
        let k = g(&r, "trial");
        match last.iter_mut().find(|x| x.0 == k) { Some(e) => e.1 = r, None => last.push((k, r)) }
    }
    last.into_iter().map(|x| x.1).collect()
}

pub fn open_trial(root: &Path) -> Option<Value> {
    latest(root).into_iter().find(|r| r["state"] == "open")
}

pub fn kind_of(kind: &Value, institution: &str) -> String {
    let k = pys(kind).trim().to_lowercase();
    if d()["kinds"].get(&k).is_some() {
        return k;
    }
    let text = format!("{k} {institution}").to_lowercase();
    for kw in d()["kind_words"].as_array().into_iter().flatten() {
        if kw[1].as_array().into_iter().flatten().any(|w| text.contains(w.as_str().unwrap_or("\u{0}"))) {
            return kw[0].as_str().unwrap_or("rank").to_string();
        }
    }
    "rank".into()
}

pub fn n_stages(grade: i64) -> usize { 3 + (grade >= 3) as usize + (grade >= ci("grade_max")) as usize }

pub fn target(grade: i64, level: &str) -> i64 { crate::world::difficulty::adjust_target(ci("target_base") + grade, level) }

fn role_list() -> Vec<String> { d()["role_list"].as_array().into_iter().flatten().filter_map(|x| x.as_str().map(String::from)).collect() }

pub fn best_role(a: &Value) -> String {
    let mut best = String::new();
    let mut bv = i64::MIN;
    for r in role_list() {
        let v = a[r.as_str()].as_i64().unwrap_or(0);
        if v > bv {
            bv = v;
            best = r;
        }
    }
    best
}

fn stage_roles(stage: &str, a: &Value) -> Vec<String> {
    if stage == "aptitude" {
        return vec![best_role(a)];
    }
    d()["roles"][stage].as_array().into_iter().flatten().filter_map(|x| x.as_str().map(String::from)).collect()
}

fn cap(a: &Value, roles: &[String]) -> i64 {
    if roles.len() > 1 { ascend::cap(a, &roles[0], &roles[1]) } else { crate::power::skillatoms::capability(a[roles[0].as_str()].as_i64().unwrap_or(0), 0) }
}

/// The ingenuity rule: the approach text names the role or a world attribute word feeding it.
pub fn swap_ok(approach: &str, role: &str, root: Option<&Path>) -> bool {
    let text = format!(" {} ", squash(approach, ' '));
    if text.contains(&format!(" {role} ")) {
        return true;
    }
    let Some(root) = root else { return false };
    let pf = crate::power::power::profile_of(root);
    let names: Vec<String> = if crate::core::store::is_file(&root.join("CHARACTER.md")) {
        crate::items::charsheet::parse(root).attributes.into_iter().map(|a| a.name).collect()
    } else { vec![] };
    names.iter().any(|w| crate::power::power::role_of(w, &names, Some(&pf)).iter().any(|r| r == role)
        && text.contains(&format!(" {} ", squash(w, ' ').trim())))
}

/// [min %, label, tier, title] of the highest place the score reaches (Null = failed).
pub fn placement(kind: &str, pct: i64) -> Value {
    let mut got = Value::Null;
    for p in d()["kinds"][kind]["places"].as_array().into_iter().flatten() {
        if pct >= p[0].as_i64().unwrap_or(0) {
            got = p.clone();
        }
    }
    got
}

fn stage_text(stages: &[String], i: usize, grade: i64, a: &Value, lv: &str) -> (String, String, i64) {
    (stages[i].clone(), stage_roles(&stages[i], a).join("/"), target(grade, lv))
}

fn split(s: &str) -> Vec<String> { s.split(',').filter(|x| !x.trim().is_empty()).map(String::from).collect() }

/// The AI's {op: trial_start, institution, grade?, kind?}.
pub fn start(root: &Path, p: &Value, level: Option<&str>) -> Value {
    let inst: String = crate::core::records::clean(&pys(&p["institution"])).chars().take(60).collect();
    if inst.is_empty() {
        return json!({"error": t("no_inst")});
    }
    if let Some(o) = open_trial(root) {
        return json!({"error": fill(&t("open"), &[("institution", g(&o, "institution"))])});
    }
    let lv = level.unwrap_or_else(|| crate::world::difficulty::read(root));
    let sl = slug(&inst);
    let mine: Vec<Value> = rows(root).into_iter()
        .filter(|r| g(r, "trial").rsplit_once(':').map_or("", |x| x.0) == format!("trial:{sl}")).collect();
    if let Some(l) = mine.last() {
        let ra = num(&g(l, "retry_after"));
        if l["state"] == "failed" && ra > crate::core::clock::now(root) {
            return json!({"error": fill(&t("wait"), &[("institution", inst), ("date", crate::core::clock::render(ra, &crate::core::clock::calendar(root)))])});
        }
    }
    let grade = p["grade"].as_i64().map_or(1, |x| x.clamp(1, ci("grade_max")));
    let kind = kind_of(&p["kind"], &inst);
    let once = ascend::once(root);
    if !once.is_empty() {
        return json!({"error": once});
    }
    let stages: Vec<String> = d()["kinds"][kind.as_str()]["stages"].as_array().into_iter().flatten()
        .filter_map(|x| x.as_str().map(String::from)).take(n_stages(grade)).collect();
    let a = ascend::attrs(root, &crate::power::power::profile_of(root));
    let (st, roles, tg) = stage_text(&stages, 0, grade, &a, lv);
    let mut ids: Vec<String> = mine.iter().map(|r| g(r, "trial")).collect();
    ids.sort();
    ids.dedup();
    let tid = format!("trial:{sl}:{}", ids.len() + 1);
    json!({"ops": [{"op": "row", "file": d()["file"], "create": d()["head"], "why": "trial (code)", "values": {
        "trial": tid, "institution": inst, "kind": kind, "grade": grade.to_string(), "stages": stages.join(","), "scores": "",
        "state": "open", "placement": "", "retry_after": ""}}],
        "note": fill(&t("start"), &[("institution", inst.clone()), ("kind", kind.clone()), ("grade", grade.to_string()),
            ("stages", stages.join(", ")), ("stage", st), ("roles", roles), ("target", tg.to_string())])})
}

/// The AI's {op: trial_stage, approach, role?}: the open trial's next stage.
pub fn stage(root: &Path, p: &Value, cursor: Option<u32>, seed: Option<u32>, level: Option<&str>) -> Value {
    let Some(o) = open_trial(root) else { return json!({"error": t("none")}) };
    let approach = crate::core::records::clean(&pys(&p["approach"]));
    if approach.is_empty() {
        return json!({"error": t("no_approach")});
    }
    let once = ascend::once(root);
    if !once.is_empty() {
        return json!({"error": once});
    }
    let lv = level.unwrap_or_else(|| crate::world::difficulty::read(root));
    let pf = crate::power::power::profile_of(root);
    let a = ascend::attrs(root, &pf);
    let stages = split(&g(&o, "stages"));
    let grade = { let x = num(&g(&o, "grade")); if x == 0 { 1 } else { x } };
    let mut scores: Vec<i64> = split(&g(&o, "scores")).iter().map(|x| num(x)).collect();
    let (i, inst, kind) = (scores.len(), g(&o, "institution"), g(&o, "kind"));
    let sname = stages[i].clone();
    let mut roles = stage_roles(&sname, &a);
    let mut swap = String::new();
    let want = pys(&p["role"]).trim().to_lowercase();
    if role_list().contains(&want) && !roles.contains(&want) {
        if swap_ok(&approach, &want, Some(root)) {
            swap = fill(&t("swap"), &[("role", want.clone())]);
            roles = vec![want];
        } else {
            swap = fill(&t("swap_no"), &[("role", want)]);
        }
    }
    let (seed, cursor) = ascend::seed_cursor(root, seed, cursor);
    let ob = ascend::roll(&format!("trial {sname}"), cap(&a, &roles), 0, target(grade, lv), seed, cursor);
    let pts = d()["degree_points"][ob["degree"].as_str().unwrap_or("")].as_i64().unwrap_or(0);
    scores.push(pts);
    let (mut ops, mut extra): (Vec<Value>, Vec<String>) = (vec![], vec![]);
    if sname == "aptitude" {
        let aff: Vec<String> = role_list().iter().map(|r| format!("{r} {}", a[r.as_str()].as_i64().unwrap_or(0))).collect();
        extra.push(fill(&t("affinity"), &[("aff", aff.join(" · "))]));
    }
    if sname == "endurance" {
        if let Some(s) = ascend::tracks(root, &pf).into_iter().find(|x| x.0 == "stamina") {
            ops.push(json!({"op": "stat", "key": s.1, "delta": -grade, "why": "trial endurance (code)"}));
            extra.push(fill(&t("strain"), &[("pool", s.1), ("n", grade.to_string())]));
        }
    }
    let mut note = fill(&t("stage"), &[("institution", inst.clone()), ("i", (i + 1).to_string()), ("n", stages.len().to_string()),
        ("stage", sname.clone()), ("roll", ascend::roll_text("", &ob).trim().to_string()), ("pts", pts.to_string()), ("swap", swap)]);
    for x in extra {
        note.push(' ');
        note.push_str(&x);
    }
    let sc: Vec<String> = scores.iter().map(|x| x.to_string()).collect();
    let mut vals = json!({"scores": sc.join(",")});
    let mut out = json!({"rolls": [[cursor, ob, cursor + 2]], "cursor": cursor + 2});
    if i + 1 < stages.len() {
        let (st, rs, tg) = stage_text(&stages, i + 1, grade, &a, lv);
        note += &fill(&t("next"), &[("stage", st), ("roles", rs), ("target", tg.to_string())]);
    } else {
        let pct = (scores.iter().sum::<i64>() * 100 / (3 * stages.len() as i64)).min(100);
        let pl = placement(&kind, pct);
        let places = d()["kinds"][kind.as_str()]["places"].as_array().cloned().unwrap_or_default();
        if !pl.is_null() {
            let k = places.iter().position(|x| *x == pl).unwrap_or(0);
            let title: String = fill(pl[3].as_str().unwrap_or(""), &[("institution", inst.clone())]).chars().take(name_max()).collect();
            let tr = crate::items::loot::add_title(root, &json!({"title": title, "perk": "renown", "reason": format!("{inst} trial")}), None);
            if let Some(o2) = tr["ops"].as_array() {
                ops.extend(o2.iter().cloned());
                out["title"] = json!(title);
            }
            let tier = pl[2].as_str().unwrap_or("minor");
            let mut dp = d()["deed"][tier].clone();
            dp["what"] = json!(format!("{} at {inst}", pl[1].as_str().unwrap_or("")));
            let dd = crate::power::rewards::deed(&dp);
            if dd.get("deed").is_some() {
                out["deed"] = dd;
            }
            vals["state"] = json!("passed");
            vals["placement"] = pl[1].clone();
            note += &format!("\n{}", fill(&t("placed"), &[("institution", inst.clone()), ("pct", pct.to_string()),
                ("label", pl[1].as_str().unwrap_or("").into()), ("tier", tier.into()),
                ("above", places.get(k + 1).map_or_else(|| t("rival_top"), |x| x[1].as_str().unwrap_or("").into())),
                ("below", if k > 0 { places[k - 1][1].as_str().unwrap_or("").into() } else { t("rival_none") })]));
            if crate::items::loot::class_of(root, None).is_null() { // the institution grants a class (catalog menu, CLASS-01 store)
                let (gops, gnote) = grant_class(root, &inst, &kind, &p["archetype"], &a);
                ops.extend(gops);
                note += &gnote;
            }
        } else {
            let retry = crate::core::clock::now(root) + ci("retry_days") * grade * 1440;
            vals["state"] = json!("failed");
            vals["retry_after"] = json!(retry.to_string());
            note += &format!("\n{}", fill(&t("failed"), &[("institution", inst.clone()), ("pct", pct.to_string()),
                ("date", crate::core::clock::render(retry, &crate::core::clock::calendar(root)))]));
        }
    }
    ops.push(json!({"op": "row", "file": d()["file"], "match": {"trial": g(&o, "trial")}, "values": vals, "why": "trial (code)"}));
    out["ops"] = json!(ops);
    out["note"] = json!(note);
    out
}

/// clock::register provider: the open trial's next stage, or a pending retry date ("" otherwise).
pub fn facts_lines(root: &Path) -> String {
    if let Some(o) = open_trial(root) {
        let stages = split(&g(&o, "stages"));
        let scores = split(&g(&o, "scores"));
        if scores.len() >= stages.len() {
            return String::new();
        }
        let grade = { let x = num(&g(&o, "grade")); if x == 0 { 1 } else { x } };
        let (st, rs, tg) = stage_text(&stages, scores.len(), grade, &ascend::attrs(root, &crate::power::power::profile_of(root)), crate::world::difficulty::read(root));
        let line = fill(&t("fact"), &[("institution", g(&o, "institution")), ("kind", g(&o, "kind")), ("grade", grade.to_string()),
            ("i", (scores.len() + 1).to_string()), ("n", stages.len().to_string()), ("stage", st), ("roles", rs), ("target", tg.to_string()),
            ("scores", if scores.is_empty() { "-".into() } else { scores.join(",") })]);
        // skill-smith.md: the Institution writer's record (examiners, creed) once it exists
        return match crate::power::institution::get(root, &g(&o, "institution")) {
            Some(rec) => format!("{line}\n{}", crate::power::institution::facts_line(&rec)),
            None => line,
        };
    }
    let now = crate::core::clock::now(root);
    match latest(root).into_iter().filter(|r| r["state"] == "failed" && num(&g(r, "retry_after")) > now).last() {
        Some(w) => fill(&t("retry_fact"), &[("institution", g(&w, "institution")),
            ("date", crate::core::clock::render(num(&g(&w, "retry_after")), &crate::core::clock::calendar(root)))]),
        None => String::new(),
    }
}

/// The lens text catalog resolves: the profile's lens id, else the campaign's genre words.
pub fn lens_of(root: &Path) -> String {
    let lens = crate::power::power::profile_of(root)["lens"].as_str().unwrap_or("").to_string();
    if !lens.is_empty() {
        return lens;
    }
    let c = crate::core::records::state_map_text(&ascend::read(root, "CAMPAIGN.md"));
    let cg = |k: &str| c.iter().find(|(x, _)| x == k).map(|(_, v)| v.clone()).unwrap_or_default();
    format!("{} {}", cg("genre_lens"), cg("genre")).trim().to_string()
}

/// A placement for a classless hero: the archetype the AI named if this institution can grant it
/// (catalog::trial_classes), else the best fit to the hero's roles (primary x2 + secondary; first on a tie); stored
/// through loot::set_class(card proposal). -> (ops, note).
fn grant_class(root: &Path, inst: &str, kind: &str, archetype: &Value, a: &Value) -> (Vec<Value>, String) {
    let lens = lens_of(root);
    let cards = crate::world::catalog::trial_classes(&lens, &format!("{inst} {kind}"));
    let want = archetype.as_str().filter(|x| !x.trim().is_empty()).and_then(|x| crate::world::catalog::class_for(&lens, x));
    let mut card = want.filter(|w| cards.iter().any(|c| c["id"] == w["id"]));
    if card.is_none() {
        let score = |c: &Value| 2 * a[c["roles"][0].as_str().unwrap_or("")].as_i64().unwrap_or(0) + a[c["roles"][1].as_str().unwrap_or("")].as_i64().unwrap_or(0);
        let mut best: Option<&Value> = None;
        for c in &cards {
            if best.map_or(true, |b| score(c) > score(b)) {
                best = Some(c);
            }
        }
        card = best.cloned();
    }
    let Some(card) = card else { return (vec![], t("class_ask")) };
    let r = crate::items::loot::set_class(root, &card["proposal"], None);
    if r.get("error").is_some() {
        return (vec![], t("class_ask"));
    }
    let skills: Vec<String> = card["proposal"]["skills"].as_array().into_iter().flatten().filter_map(|x| x.as_str().map(String::from)).collect();
    (r["ops"].as_array().cloned().unwrap_or_default(),
     fill(&t("class_granted"), &[("name", g(&card["proposal"], "archetype")), ("skills", skills.join(", ")), ("institution", inst.into())]))
}

// ---------------------------------------------------------------- foes (the bestiary in play)

fn ft(k: &str) -> String { d()["foes"]["text"][k].as_str().unwrap_or("").to_string() }
fn bestiary() -> &'static Value {
    static B: OnceLock<Value> = OnceLock::new();
    B.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/bestiary.json")).expect("bestiary.json"))
}

pub(crate) fn foe_rows(root: &Path) -> Vec<Value> {
    ascend::table_rows(&ascend::read(root, d()["foes"]["file"].as_str().unwrap_or("FOES.md")), &["foe", "family", "state"])
}

fn foe_card(root: &Path, r: &Value) -> Option<Value> {
    let mut c = crate::world::catalog::monster(&g(r, "family"), &g(r, "role"), &g(r, "tier"), &lens_of(root), num(&g(r, "seed")))?;
    if !g(r, "name").is_empty() {
        c["name"] = r["name"].clone();
    }
    c["foe"] = r["foe"].clone();
    Some(c)
}

/// The foes of the filled, uncleared dungeon room the hero stands in as cards (catalog::room_foe reads each foe text;
/// the lair's first foe is its boss). Id `foe:<room slug>-<n>`, seed = dice seed + room num * 10 + n. Foes with a
/// FOES.md row (`seen`) are left out. Twin: python room_foes.
pub fn room_foes(root: &Path, seen: &[String]) -> Vec<Value> {
    let rid = crate::world::explore::pos(root).0;
    let Some(r) = rid.strip_prefix("room:").and_then(|_| crate::world::explore::room(root, &rid)) else { return vec![] };
    let truthy = |v: &Value| v.as_i64().map_or(v == &json!(true), |n| n != 0);
    if r["state"] != "filled" || truthy(&r["cleared"]) {
        return vec![];
    }
    let mut out = vec![];
    for (i, t) in r["contents"]["foes"].as_array().into_iter().flatten().enumerate() {
        let t = t.as_str().unwrap_or("");
        let fid = format!("foe:{}-{}", &rid[5..], i + 1);
        let sd = crate::games::diceledger::seed_of(root) as i64 + r["num"].as_i64().unwrap_or(0) * 10 + i as i64;
        let Some(f) = crate::world::catalog::room_foe(t, truthy(&r["final"]) && i == 0).filter(|_| !seen.contains(&fid)) else { continue };
        if let Some(mut c) = crate::world::catalog::monster(&g(&f, "family"), &g(&f, "role"), &g(&f, "tier"), &lens_of(root), sd) {
            let nm: String = crate::core::records::clean(t).chars().take(60).collect();
            if !nm.is_empty() {
                c["name"] = json!(nm);
            }
            c["foe"] = json!(fid);
            c["room"] = json!(rid);
            c["seed"] = json!(sd);
            out.push(c);
        }
    }
    out
}

/// Cards of the foes present: FOES.md rows in state present, in order, then the foes of the dungeon room the hero
/// stands in (room_foes).
pub fn present(root: &Path) -> Vec<Value> {
    let mut last: Vec<(String, Value)> = vec![];
    for r in foe_rows(root) {
        let k = g(&r, "foe");
        match last.iter_mut().find(|x| x.0 == k) { Some(e) => e.1 = r, None => last.push((k, r)) }
    }
    let seen: Vec<String> = last.iter().map(|x| x.0.clone()).collect();
    let mut out: Vec<Value> = last.into_iter().filter(|x| x.1["state"] == "present").filter_map(|x| foe_card(root, &x.1)).collect();
    out.extend(room_foes(root, &seen));
    out
}

/// The AI's {op: foe, family, role, tier, name?} (a fight starts) or {op: foe, act: slain|gone, id}.
pub fn foe(root: &Path, p: &Value) -> Value {
    let f = &d()["foes"];
    let act = pys(&p["act"]).trim().to_lowercase();
    let here = present(root);
    if !act.is_empty() {
        if act != "slain" && act != "gone" {
            return json!({"error": ft("act")});
        }
        let fid = pys(&p["id"]).trim().to_string();
        let Some(c) = here.iter().find(|x| x["foe"] == fid.as_str()) else {
            return json!({"error": fill(&ft("none"), &[("id", if fid.is_empty() { "?".into() } else { fid })])});
        };
        let hunt = g(&c["hunt"], "tier");
        let row = if c.get("room").is_some() { // a room foe has no FOES.md row yet: its end writes one
            json!({"op": "row", "file": f["file"], "create": f["head"], "why": "foe (code)", "values": {
                "foe": fid, "family": c["family"], "role": c["role"], "tier": c["tier"], "name": c["name"],
                "seed": c["seed"].as_i64().unwrap_or(0).to_string(), "state": act}})
        } else {
            json!({"op": "row", "file": f["file"], "match": {"foe": fid}, "values": {"state": act}, "why": "foe (code)"})
        };
        let mut out = json!({"ops": [row],
                             "note": fill(&ft(&act), &[("name", g(c, "name")), ("hunt", hunt.clone())])});
        if act == "slain" && f["deed"].get(&hunt).is_some() {
            let mut dp = f["deed"][hunt.as_str()].clone();
            dp["what"] = json!(format!("{} slain", g(c, "name")));
            let dd = crate::power::rewards::deed(&dp);
            if dd.get("deed").is_some() {
                out["deed"] = dd;
            }
        }
        return out;
    }
    let rows = foe_rows(root);
    let seed = crate::games::diceledger::seed_of(root) as i64 + rows.len() as i64;
    let (fam, role, tier) = (pys(&p["family"]).trim().to_lowercase(), pys(&p["role"]).trim().to_lowercase(), pys(&p["tier"]).trim().to_lowercase());
    let Some(c) = crate::world::catalog::monster(&fam, &role, &tier, &lens_of(root), seed) else {
        let b = bestiary();
        let fams: Vec<String> = b["families"].as_array().into_iter().flatten().map(|x| g(x, "id")).collect();
        let roles: Vec<String> = b["roles"].as_object().map(|o| o.keys().cloned().collect()).unwrap_or_default();
        let tiers: Vec<String> = b["tier_order"].as_array().into_iter().flatten().filter_map(|x| x.as_str().map(String::from)).collect();
        return json!({"error": fill(&ft("bad"), &[("families", fams.join(", ")), ("roles", roles.join(", ")), ("tiers", tiers.join(", "))])});
    };
    if here.len() as i64 >= f["max_present"].as_i64().unwrap_or(6) {
        return json!({"error": fill(&ft("full"), &[("n", here.len().to_string())])});
    }
    let fid = format!("foe:{}", rows.len() + 1);
    let nm: String = crate::core::records::clean(&pys(&p["name"])).chars().take(60).collect();
    let name = if nm.is_empty() { g(&c, "name") } else { nm };
    let mut note = fill(&ft("here"), &[("id", fid.clone()), ("name", name.clone()), ("family", fam.clone()), ("role", role.clone()), ("tier", tier.clone())]);
    let ce = crate::world::catalog::codex_entry(&c);
    if crate::core::store::is_save(root) && !crate::world::codex::all_entries(root).iter().any(|e| e["id"] == ce["id"]) {
        let r = crate::world::codex::add(root, &ce); // first meeting: the family's entry, locked until learned
        if r["errors"].as_array().map_or(true, |e| e.is_empty()) {
            note += &fill(&ft("codex"), &[("title", g(&ce, "title"))]);
        }
    }
    json!({"ops": [{"op": "row", "file": f["file"], "create": f["head"], "why": "foe (code)", "values": {
        "foe": fid, "family": fam, "role": role, "tier": tier, "name": name, "seed": seed.to_string(), "state": "present"}}],
        "note": note})
}

/// clock::register provider: catalog::facts_lines for the foes present + their ids ("" none).
pub fn foes_facts(root: &Path) -> String {
    let cs = present(root);
    if cs.is_empty() {
        return String::new();
    }
    let list: Vec<String> = cs.iter().map(|c| format!("{} = {}", g(c, "foe"), g(c, "name"))).collect();
    format!("{}\n{}", crate::world::catalog::facts_lines(root, &cs), fill(&ft("ids"), &[("list", list.join(", "))]))
}

/// engine dispatch for breakthrough / trial_start / trial_stage / foe.
pub fn run(root: &Path, op: &str, c: &Value, cursor: Option<u32>) -> Value {
    let mut p = c.clone();
    if let Some(o) = p.as_object_mut() {
        o.remove("op");
        o.remove("why");
    }
    match op {
        "foe" => foe(root, &p),
        "breakthrough" => ascend::breakthrough(root, &p, cursor, None, None),
        "trial_start" => start(root, &p, None),
        _ => stage(root, &p, cursor, None, None),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn call(root: &Path, f: &str, a: &Value) -> Value {
        match f {
            "kind_of" => json!(kind_of(&a["kind"], a["institution"].as_str().unwrap())),
            "placement" => placement(a["kind"].as_str().unwrap(), a["pct"].as_i64().unwrap()),
            "swap_ok" => json!(swap_ok(a["approach"].as_str().unwrap(), a["role"].as_str().unwrap(), if a["save"] == true { Some(root) } else { None })),
            "facts" => json!(facts_lines(root)),
            "foe" => foe(root, &a["p"]),
            "foes_facts" => json!(foes_facts(root)),
            "start" => { ascend::clear_once(); start(root, &a["p"], a["level"].as_str()) }
            "stage" => { ascend::clear_once(); stage(root, &a["p"], Some(0), Some(a["seed"].as_u64().unwrap_or(1) as u32), a["level"].as_str()) }
            _ => panic!("{f}"),
        }
    }

    #[test]
    fn trials_vectors() {
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/trials_vectors.json")).unwrap();
        crate::power::ascend::tests::run_vectors(&v, "trials", &call);
    }

    #[test]
    fn trials_rules() {
        assert_eq!((n_stages(1), n_stages(3), n_stages(5)), (3, 4, 5));
        assert_eq!(kind_of(&json!(""), "Azure Cloud Sect"), "sect");
        assert!(placement("sect", 34).is_null());
        assert!(swap_ok("I read the seal with my mind", "mind", None) && !swap_ok("I punch it", "mind", None));
        assert_eq!(best_role(&json!({"mind": 3, "spirit": 3})), "mind");
    }

    /// dungeon room foes are present cards (python: trials._room_check, same fixture)
    #[test]
    fn trials_room_foes() {
        let t = std::env::temp_dir().join(format!("lbtrials-room-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&t);
        let src = t.join("src");
        std::fs::create_dir_all(&src).unwrap();
        std::fs::write(src.join("CAMPAIGN.md"), "# CAMPAIGN
| field | value |
|---|---|
| genre | dark fantasy |
| rng_seed | 7 |
").unwrap();
        std::fs::write(src.join("STATE.md"), "# STATE
| field | value |
|---|---|
| character_id | mira |
| position | location=room:barrow-1-2 |
").unwrap();
        std::fs::write(src.join("EXPLORE.md"), concat!("# Explore

## dungeon

| id | place | name | theme | boss | floors | state | since |
",
            "|---|---|---|---|---|---|---|---|
| dungeon:barrow | loc:barrow | The Barrow | a damp tomb | the Barrow-King | [\"The Halls\"] | open | 0 |

",
            "## room

| id | dungeon | floor | num | name | key | final | state | cleared | contents | since |
|---|---|---|---|---|---|---|---|---|---|---|
",
            "| room:barrow-1-2 | dungeon:barrow | 1 | 2 | Bone Hall |  | 0 | filled | 0 | {\"desc\":\"Niches of skulls.\",\"foes\":[\"Ghoul sentry\",\"Ghoul caster\",\"a strange glimmer\"],\"items\":[],\"keys\":[],\"traps\":[]} | 0 |
")).unwrap();
        let db = t.join("db");
        let save = crate::core::store::import_folder(&src, Some(&db)).unwrap();
        let got: Vec<(String, String, String, String, String)> = present(&db).iter()
            .map(|c| (g(c, "foe"), g(c, "family"), g(c, "role"), g(c, "tier"), g(c, "name"))).collect();
        let w = |a: &str, r: &str, n: &str| (a.to_string(), "undead".to_string(), r.to_string(), "standard".to_string(), n.to_string());
        assert_eq!(got, vec![w("foe:barrow-1-2-1", "brute", "Ghoul sentry"), w("foe:barrow-1-2-2", "caster", "Ghoul caster")]);
        assert!(foes_facts(&db).contains("foe:barrow-1-2-2 = Ghoul caster"));
        let r = foe(&db, &json!({"act": "slain", "id": "foe:barrow-1-2-1"}));
        assert!(r["ops"][0]["values"]["state"] == "slain" && r["ops"][0]["create"].is_string(), "{r}");
        let ops: Vec<crate::core::records::J> = r["ops"].as_array().unwrap().iter().map(crate::core::records::J::from).collect();
        crate::core::records::apply(&db, &ops, &json!({})).unwrap();
        assert_eq!(present(&db).iter().map(|c| g(c, "foe")).collect::<Vec<_>>(), vec!["foe:barrow-1-2-2"]);
        save.close();
        crate::core::store::close_under(&t);
        let _ = std::fs::remove_dir_all(&t);
    }
}
