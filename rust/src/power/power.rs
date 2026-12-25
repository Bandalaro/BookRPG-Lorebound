//! power.rs — POWER PROFILES + POOLS (docs/features/power-profiles.md; power-system.md §1-2). Twin of
//! python/rpgtui/power/power.py; both read python/rpgtui/data/power_profiles.json and are pinned by power_vectors.json.
//!
//! A profile says, per genre lens, which bars a hero has and what they are FOR (pool roles vital / power / stamina /
//! strain), the world's power ceiling (skillatoms::ceiling unless the lens overrides it), genre attribute words ->
//! roles, and short word lists later phases use. Unknown genres get a DERIVED profile. Old saves: numbers unchanged.
#![allow(dead_code)] // role_of / pool_for_atoms: the skillfx cost seam + genesis attribute map (later phases)

use crate::power::skillatoms::key;
use serde_json::{json, Value};
use std::path::Path;
use std::sync::OnceLock;

fn d() -> &'static Value {
    static C: OnceLock<Value> = OnceLock::new();
    C.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/power_profiles.json")).expect("power_profiles.json"))
}
fn strs(v: &Value) -> Vec<String> {
    v.as_array().into_iter().flatten().filter_map(|x| x.as_str()).map(String::from).collect()
}
fn txt(k: &str) -> String {
    d()["text"][k].as_str().unwrap_or("").to_string()
}
fn tiers() -> Vec<String> {
    strs(&d()["tiers"])
}
fn sv(v: &Value, k: &str) -> String {
    v[k].as_str().unwrap_or("").to_string()
}

fn build(lens: &str, e: &Value) -> Value {
    let mut pools = d()["defaults"]["pools"].as_object().cloned().unwrap_or_default();
    for (k, v) in e["pools"].as_object().into_iter().flatten() {
        pools.insert(k.clone(), v.clone());
    }
    let power = match e["power"].as_str() { Some(p) => p.to_string(), None => crate::power::skillatoms::ceiling(lens) };
    let list = |k: &str| json!(strs(&e[k]));
    json!({"lens": lens, "derived": false, "power": power, "roles": e["roles"].as_object().cloned().unwrap_or_default(),
           "pools": pools, "ladder": list("ladder"), "tests": list("tests"), "learning": list("learning"), "finds": list("finds")})
}

/// A lens id / pantheon id / typed genre -> its profile; nothing known -> DERIVED (skillatoms tier, health / stamina /
/// a keyword power word or none, empty lists).
pub fn profile_for(text: &str) -> Value {
    let (l, al) = (&d()["lenses"], &d()["aliases"]);
    let k = key(text);
    if l.get(&k).is_some() {
        return build(&k, &l[&k]);
    }
    if let Some(a) = al[&k].as_str() {
        return build(a, &l[a]);
    }
    if let Some(lens) = crate::art::lpc_words::lens_of(text).filter(|x| l.get(x).is_some()) {
        return build(&lens, &l[&lens]);
    }
    if let Some(a) = k.split('-').find_map(|w| al[w].as_str()) {
        return build(a, &l[a]);
    }
    let mut pools = d()["defaults"]["pools"].as_object().cloned().unwrap_or_default();
    if let Some(w) = d()["derive"].as_array().into_iter().flatten().find(|p| k.contains(p[0].as_str().unwrap_or("\u{0}"))) {
        pools.insert("power".into(), w[1].clone());
    }
    json!({"lens": "", "derived": true, "power": crate::power::skillatoms::ceiling(text), "roles": {}, "pools": pools,
           "ladder": [], "tests": [], "learning": [], "finds": []})
}

fn map_of(root: &Path, name: &str) -> Vec<(String, String)> {
    crate::core::records::state_map_text(&crate::core::store::read_to_string(&root.join(name)).unwrap_or_default()) // a Save's files too
}
fn get(m: &[(String, String)], k: &str) -> String {
    m.iter().find(|(x, _)| x == k).map(|(_, v)| v.clone()).unwrap_or_default()
}

/// A per-campaign override (CAMPAIGN.md `power_profile`): `tier=mythic; power=qi; strain=heat; ladder=A, B` (tier =
/// ceiling; vital / power / stamina / strain = pool words, `none` drops a pool; ladder = realm names). Twin: python.
pub fn override_profile(p: &Value, cell: &str) -> Value {
    let mut p = p.clone();
    let roles = strs(&d()["pool_roles"]);
    for part in cell.split(';') {
        let Some((k, v)) = part.split_once('=') else { continue };
        let (k, v) = (k.trim().to_lowercase(), v.split_whitespace().collect::<Vec<_>>().join(" "));
        if v.is_empty() {
            continue;
        }
        let lv = v.to_lowercase();
        if k == "tier" && tiers().contains(&lv) {
            p["power"] = json!(lv);
        } else if roles.contains(&k) {
            let none = lv == "none" || lv == "-";
            if let Some(o) = p["pools"].as_object_mut() {
                if !none {
                    o.insert(k, json!(lv));
                } else if k != "vital" {
                    o.remove(&k);
                }
            }
        } else if k == "ladder" {
            p["ladder"] = json!(v.split(',').map(str::trim).filter(|x| !x.is_empty()).collect::<Vec<_>>());
        }
    }
    p
}

/// CAMPAIGN.md `role_map` (`force=Might, finesse=Agility, ...`) -> {role: world word}.
pub fn parse_roles(cell: &str) -> Value {
    let roles = strs(&crate::power::skillatoms::d()["roles"]);
    let mut got = serde_json::Map::new();
    for part in cell.split(',') {
        if let Some((k, v)) = part.split_once('=') {
            let (k, v) = (k.trim().to_lowercase(), v.split_whitespace().collect::<Vec<_>>().join(" "));
            if roles.contains(&k) && !v.is_empty() {
                got.insert(k, json!(v));
            }
        }
    }
    Value::Object(got)
}

/// (name, rating) of the attribute the hero fights with: the world's force word, else the best one. For a roll code adds
/// itself (backstop::kill_check). Twin: python power.fight_stat.
pub fn fight_stat(root: &Path) -> (String, i64) {
    let (at, p) = (crate::items::charsheet::parse(root).attributes, profile_of(root));
    let best = at.iter().map(|x| x.rating).max();
    at.iter().find(|x| p["roles"][x.name.to_lowercase().as_str()] == "force").or_else(|| at.iter().find(|x| Some(x.rating) == best))
        .map_or((String::new(), 1), |x| (x.name.clone(), x.rating))
}

/// The campaign's profile: an exact genre_lens id wins, else lens + genre text (old saves: derived); then the
/// campaign's stored override (`power_profile`) and role map (`role_map`, read by role_of) from CAMPAIGN.md.
pub fn profile_of(root: &Path) -> Value {
    let mut p = profile_base(root);
    let c = map_of(root, "CAMPAIGN.md");
    let pp = get(&c, "power_profile");
    if !pp.trim().is_empty() {
        p = override_profile(&p, &pp);
    }
    let rm = parse_roles(&get(&c, "role_map"));
    if rm.as_object().is_some_and(|o| !o.is_empty()) {
        p["role_map"] = rm;
    }
    p
}

fn cell_of(p: &Value) -> String {
    let mut parts = vec![format!("tier={}", sv(p, "power"))];
    for r in strs(&d()["pool_roles"]) {
        let w = sv(&p["pools"], &r);
        if !w.is_empty() {
            parts.push(format!("{r}={w}"));
        }
    }
    let lad = strs(&p["ladder"]);
    if !lad.is_empty() {
        parts.push(format!("ladder={}", lad.join(", ")));
    }
    parts.join("; ")
}

/// GENESIS (when the New Game's CAMPAIGN.md is locked): store the campaign's power profile and role map in
/// CAMPAIGN.md; never overwrites a stored row; the role map waits for CHARACTER.md attributes. -> rows written.
pub fn stamp(root: &Path) -> Vec<String> {
    let f = root.join("CAMPAIGN.md");
    if !crate::core::store::is_file(&f) {
        return vec![];
    }
    let c = map_of(root, "CAMPAIGN.md");
    let mut text = crate::core::store::read_to_string(&f).unwrap_or_default();
    let mut done = vec![];
    if get(&c, "power_profile").trim().is_empty() {
        text = crate::core::tools::patch_row(&text, "power_profile", &cell_of(&profile_of(root)));
        done.push("power_profile".to_string());
    }
    let names: Vec<String> = if crate::core::store::is_file(&root.join("CHARACTER.md")) {
        crate::items::charsheet::parse(root).attributes.into_iter().map(|a| a.name).collect()
    } else { vec![] };
    if get(&c, "role_map").trim().is_empty() && !names.is_empty() {
        let pf = profile_of(root);
        let mut m: Vec<(String, String)> = vec![];
        for n in &names {
            for r in role_of(n, &names, Some(&pf)) {
                m.retain(|(x, _)| *x != r);
                m.push((r, n.clone()));
            }
        }
        let cell: Vec<String> = strs(&crate::power::skillatoms::d()["roles"]).into_iter()
            .filter_map(|r| m.iter().find(|(x, _)| *x == r).map(|(_, n)| format!("{r}={n}"))).collect();
        text = crate::core::tools::patch_row(&text, "role_map", &cell.join(", "));
        done.push("role_map".to_string());
    }
    if !done.is_empty() {
        let _ = crate::core::store::write(&f, text);
    }
    done
}

/// skillatoms::success on the check path: a hero check whose capability_from names a TAGGED hero skill is fought at
/// least at success(its atoms, the hero's role attributes) + the skill's rank. -> (capability, line or ""). Raises
/// only. ponytail: the first tagged skill named wins. Twin: python skill_success.
pub fn skill_success(root: &Path, check: &Value) -> (i64, String) {
    let cap = check["capability"].as_i64().unwrap_or(0);
    for t in crate::social::situation::skill_terms(check["capability_from"].as_str().unwrap_or("")) {
        let k = crate::power::skillfx::kind_of(root, &t);
        let atoms = strs(&k["atoms"]);
        if !sv(&k, "sid").is_empty() && !atoms.is_empty() {
            let n = crate::power::skillatoms::success(&atoms, &crate::power::ascend::attrs(root, &profile_of(root))) + k["rank"].as_i64().unwrap_or(0);
            if n > cap {
                return (n, txt("success").replace("{skill}", &sv(&k, "name")).replace("{roles}", &crate::power::skillatoms::roles(&atoms).join("+"))
                    .replace("{n}", &n.to_string()).replace("{was}", &cap.to_string()));
            }
            return (cap, String::new());
        }
    }
    (cap, String::new())
}

fn profile_base(root: &Path) -> Value {
    let c = map_of(root, "CAMPAIGN.md");
    let lens = key(&get(&c, "genre_lens"));
    if d()["lenses"].get(&lens).is_some() { profile_for(&lens) } else { profile_for(&format!("{} {}", get(&c, "genre_lens"), get(&c, "genre"))) }
}

/// The roles a world attribute word feeds, given all the world's words (profile words read as their role's canonical
/// word, then skillatoms::role_map maps + falls back).
pub fn role_of(word: &str, words: &[String], profile: Option<&Value>) -> Vec<String> {
    if let Some(rm) = profile.and_then(|p| p["role_map"].as_object()).filter(|o| !o.is_empty()) { // the stored genesis map
        return strs(&crate::power::skillatoms::d()["roles"]).into_iter()
            .filter(|r| rm.get(r).and_then(|w| w.as_str()).is_some_and(|w| key(w) == key(word))).collect();
    }
    let mut ws: Vec<String> = words.to_vec();
    if !ws.iter().any(|w| w == word) {
        ws.push(word.to_string());
    }
    let canon: Vec<(String, String)> = d()["role_canon"].as_array().into_iter().flatten()
        .map(|p| (p[0].as_str().unwrap_or("").to_string(), p[1].as_str().unwrap_or("").to_string())).collect();
    let pr: Vec<(String, String)> = profile.and_then(|p| p["roles"].as_object()).into_iter().flatten()
        .map(|(w, r)| (key(w), r.as_str().unwrap_or("").to_string())).collect();
    let (mut back, mut cw): (Vec<(String, String)>, Vec<String>) = (vec![], vec![]);
    for w in &ws {
        let c = match pr.iter().find(|(k, _)| *k == key(w)) {
            Some((_, r)) => canon.iter().find(|(x, _)| x == r).map(|(_, c)| c.clone()).unwrap_or_else(|| w.clone()),
            None => w.clone(),
        };
        if !back.iter().any(|(x, _)| *x == c) {
            back.push((c.clone(), w.clone()));
        }
        cw.push(c);
    }
    let m = crate::power::skillatoms::role_map(&json!(cw));
    canon.iter().filter_map(|(r, _)| {
        let c = m[r.as_str()].as_str()?;
        let orig = back.iter().find(|(x, _)| x == c).map_or(c, |(_, o)| o.as_str());
        (orig == word).then(|| r.clone())
    }).collect()
}

/// A track name -> 'vital' | 'power' | 'stamina' | 'strain' | '': the profile's own pool words first (exact), then the
/// shared pool words as substrings in pool_roles order (the HUD colour words).
pub fn pool_role(track: &str, profile: Option<&Value>) -> String {
    let n = track.trim().to_lowercase();
    if n.is_empty() {
        return String::new();
    }
    let roles = strs(&d()["pool_roles"]);
    if let Some(p) = profile {
        if let Some(r) = roles.iter().find(|r| p["pools"][r.as_str()].as_str().is_some_and(|w| key(w) == key(&n))) {
            return r.clone();
        }
    }
    roles.into_iter().find(|r| strs(&d()["pool_words"][r.as_str()]).iter().any(|w| n.contains(w.as_str()))).unwrap_or_default()
}

/// THE SKILL COST SEAM (twin of python pool_for_atoms): roles = skillatoms::roles(atoms), tier = skillatoms::power.
/// power pool when the profile has one AND (tier above mundane, or primary spirit, or mind / presence in a mundane /
/// heightened world); else stamina. tracks given -> the hero's track of that role, missing power -> stamina, missing
/// stamina -> 'fatigue' (needs.rs). Returns {pool, word}.
pub fn pool_for_atoms(roles: &[String], profile: &Value, tier: &str, tracks: Option<&[String]>) -> Value {
    pool_for_atoms_k(roles, profile, tier, tracks, &[])
}

/// A supernatural / mythic world: a non-tool element, or a spirit-role element / form / body atom = a power use.
fn magic(atoms: &[String], profile: &Value) -> bool {
    let ts = tiers();
    let wi = ts.iter().position(|x| *x == sv(profile, "power")).unwrap_or(0);
    if wi < ts.iter().position(|x| *x == sv(d(), "magic_world")).unwrap_or(0) {
        return false;
    }
    let tool = strs(&d()["tool_elements"]);
    let heal = strs(&d()["magic_verbs"]); // heal = restore / regrow: in a magic world healing costs mana (user 2026-11-29)
    atoms.iter().any(|a| a.strip_prefix("element:").is_some_and(|e| !tool.iter().any(|t| t == e)))
        || atoms.iter().any(|a| a.strip_prefix("verb:").is_some_and(|v| heal.iter().any(|t| t == v)))
        || atoms.iter().any(|a| matches!(a.split(':').next(), Some("element" | "form" | "body"))
            && crate::power::skillatoms::roles(std::slice::from_ref(a)) == ["spirit"])
}

/// pool_for_atoms() that also knows the skill's atoms (python's atoms=): the world-tier rule above.
pub fn pool_for_atoms_k(roles: &[String], profile: &Value, tier: &str, tracks: Option<&[String]>, atoms: &[String]) -> Value {
    let p = roles.first().map(String::as_str).unwrap_or("");
    let ts = tiers();
    let ti = ts.iter().position(|x| x == tier).unwrap_or(0);
    let wi = ts.iter().position(|x| *x == sv(profile, "power")).unwrap_or(0);
    let has_power = profile["pools"]["power"].as_str().is_some_and(|w| !w.is_empty());
    // healing outside a magic world is first aid: stamina, even though heal is a spirit-role verb (user 2026-11-29)
    let heal = strs(&d()["magic_verbs"]);
    let aid = wi < ts.iter().position(|x| *x == sv(d(), "magic_world")).unwrap_or(0)
        && atoms.iter().any(|a| a.strip_prefix("verb:").is_some_and(|v| heal.iter().any(|t| t == v)));
    let mut want = if has_power && !aid && (ti > 0 || p == "spirit" || (matches!(p, "mind" | "presence") && wi <= 1) || magic(atoms, profile)) { "power" } else { "stamina" };
    let Some(names) = tracks else {
        return json!({"pool": want, "word": profile["pools"][want].as_str().unwrap_or("")});
    };
    let find = |w: &str| names.iter().find(|t| pool_role(t, Some(profile)) == w).cloned();
    let mut hit = find(want);
    if hit.is_none() && want == "power" {
        want = "stamina";
        hit = find(want);
    }
    json!({"pool": want, "word": hit.unwrap_or_else(|| sv(&d()["defaults"], "stamina_fallback"))})
}

fn tracks(root: &Path) -> Vec<crate::ui::hud::Track> {
    crate::ui::hud::parse_tracks(&get(&map_of(root, "STATE.md"), "tracks"), &get(&map_of(root, "CAMPAIGN.md"), "tracks"))
        .into_iter().filter(|t| t.value.is_some()).collect()
}


/// fact + maxes {track: max} (facts_lines): each bar's max shows (it grows per realm: ascend.rs).
pub fn fact_m(profile: &Value, tracks: &[String], maxes: &Value) -> String {
    let mut ps: Vec<(String, String)> = tracks.iter().map(|t| (t.clone(), pool_role(t, Some(profile)))).filter(|x| !x.1.is_empty()).collect();
    if ps.is_empty() {
        ps = strs(&d()["pool_roles"]).into_iter().filter_map(|r| profile["pools"][r.as_str()].as_str().map(|w| (w.to_string(), r.clone()))).collect();
    }
    let pools = ps.iter().map(|(w, r)| match maxes[w.as_str()].as_i64() {
        Some(m) => txt("pool_max").replace("{word}", w).replace("{role}", r).replace("{max}", &m.to_string()),
        None => txt("pool").replace("{word}", w).replace("{role}", r),
    }).collect::<Vec<_>>().join(", ");
    let pools = if pools.is_empty() { txt("none") } else { pools };
    let tr = if tracks.is_empty() { None } else { Some(tracks) };
    let pay = |r: &str| {
        let w = sv(&pool_for_atoms(&[r.to_string()], profile, "mundane", tr), "word");
        if w.is_empty() { txt("none") } else { w }
    };
    let lens = sv(profile, "lens");
    txt("fact").replace("{lens}", if lens.is_empty() { "derived" } else { &lens }).replace("{tier}", &sv(profile, "power"))
        .replace("{pools}", &pools).replace("{body}", &pay("force")).replace("{spirit}", &pay("spirit"))
}

/// CODE FACTS provider (registered in engine.rs, python clock.FACTS order): one POWER line once a save has STATE.md.
pub fn facts_lines(root: &Path) -> String {
    if !crate::core::store::is_file(&root.join("STATE.md")) {
        return String::new();
    }
    let ts = tracks(root);
    let mx: serde_json::Map<String, Value> = ts.iter().filter_map(|t| t.max.filter(|m| *m != 0.0).map(|m| (t.name.clone(), json!(m as i64)))).collect();
    fact_m(&profile_of(root), &ts.into_iter().map(|t| t.name).collect::<Vec<_>>(), &Value::Object(mx))
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::Map;

    fn prof(a: &Value) -> Option<Value> {
        a["lens"].as_str().map(profile_for)
    }

    fn call(f: &str, a: &Value) -> Value {
        match f {
            "profile" => profile_for(&sv(a, "text")),
            "role_of" => json!(role_of(&sv(a, "word"), &strs(&a["words"]), prof(a).as_ref())),
            "pool_role" => json!(pool_role(&sv(a, "track"), prof(a).as_ref())),
            "pool_for_atoms" => {
                let t = a["tracks"].as_array().map(|_| strs(&a["tracks"]));
                pool_for_atoms_k(&strs(&a["roles"]), &prof(a).unwrap(), a["tier"].as_str().unwrap_or("mundane"), t.as_deref(), &strs(&a["atoms"]))
            }
            "fact" => json!(fact_m(&prof(a).unwrap(), &strs(&a["tracks"]), &a["maxes"])),
            "override" => override_profile(&prof(a).unwrap(), &sv(a, "cell")),
            "role_map" => {
                let rm = parse_roles(&sv(a, "cell"));
                let mut p = prof(a).unwrap();
                p["role_map"] = rm.clone();
                json!({"map": rm, "roles": role_of(&sv(a, "word"), &strs(&a["words"]), Some(&p))})
            }
            x => panic!("unknown fn {x}"),
        }
    }

    #[test]
    fn power_vectors() {
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/power_vectors.json")).unwrap();
        let cases = v["cases"].as_array().unwrap();
        assert!(cases.len() >= 20);
        for c in cases {
            assert_eq!(call(c["fn"].as_str().unwrap(), &c["args"]), c["want"], "{}", c["name"]);
        }
    }

    /// stamp (genesis) + the stored override / role map + skill_success (python: power._genesis_check)
    #[test]
    fn power_genesis() {
        let t = std::env::temp_dir().join(format!("lbpower-gen-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&t);
        std::fs::create_dir_all(&t).unwrap();
        let camp = "# CAMPAIGN\n| field | value |\n|---|---|\n| genre | wuxia |\n| genre_lens | wuxia |\n| locked | true |\n";
        std::fs::write(t.join("CAMPAIGN.md"), camp).unwrap();
        std::fs::write(t.join("CHARACTER.md"), "# CHARACTER - Lin\n\n## Attributes\n| attribute | rating | desc |\n|---|---|---|\n| Martial might | 3 | |\n| Qi | 2 | |\n| Face | 1 | |\n\n## Skills\n| skill | rating | desc |\n|---|---|---|\n| Iron Palm | 2 | |\n").unwrap();
        std::fs::write(t.join("STATE.md"), "# STATE\n| field | value |\n|---|---|\n| character_id | lin |\n").unwrap();
        std::fs::write(t.join("SKILLFX.md"), "# SKILLFX\n\n## Kinds\n| actor | skill | atoms | kind | line | floor | turn |\n|---|---|---|---|---|---|---|\n| lin | iron-palm | verb:harm+delivery:touch+element:spirit | x | y |  |  |\n").unwrap();
        assert_eq!(stamp(&t), vec!["power_profile", "role_map"]);
        assert!(stamp(&t).is_empty(), "once, never overwritten");
        let c = map_of(&t, "CAMPAIGN.md");
        assert!(get(&c, "power_profile").starts_with("tier=supernatural; vital=health; power=qi; stamina=stamina; ladder="), "{c:?}");
        assert_eq!(get(&c, "role_map"), "force=Martial might, finesse=Martial might, mind=Qi, spirit=Qi, vigor=Martial might, presence=Face");
        std::fs::write(t.join("CAMPAIGN.md"), format!("{camp}| power_profile | tier=mythic; power=none; strain=heat |\n| role_map | force=Qi, presence=Face |\n")).unwrap();
        let p = profile_of(&t);
        assert!(p["power"] == "mythic" && p["pools"].get("power").is_none() && p["pools"]["strain"] == "heat" && !strs(&p["ladder"]).is_empty());
        assert_eq!(role_of("Qi", &[], Some(&p)), vec!["force"]);
        assert!(role_of("Martial might", &[], Some(&p)).is_empty());
        assert_eq!(skill_success(&t, &json!({"capability": 1, "capability_from": "Qi + Iron Palm"})),
                   (4, "Iron Palm succeeds on force+spirit: capability 1 -> 4 (code)".to_string()));
        assert_eq!(skill_success(&t, &json!({"capability": 7, "capability_from": "Iron Palm"})), (7, String::new()));
        assert_eq!(skill_success(&t, &json!({"capability": 2, "capability_from": "Face"})), (2, String::new()));
        let _ = std::fs::remove_dir_all(&t);
    }

    /// a db-backed save root: profile_of / facts_lines read its CAMPAIGN / STATE (python: power.demo SAVE_FIXTURE)
    #[test]
    fn power_save_root() {
        let t = std::env::temp_dir().join(format!("lbpower-store-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&t);
        let src = t.join("src");
        std::fs::create_dir_all(&src).unwrap();
        std::fs::write(src.join("CAMPAIGN.md"), "# CAMPAIGN\n| field | value |\n|---|---|\n| genre | wuxia |\n| genre_lens | wuxia |\n").unwrap();
        std::fs::write(src.join("STATE.md"), "# STATE\n| field | value |\n|---|---|\n| character_id | lin |\n| tracks | health=10/10, qi=8/8 |\n").unwrap();
        let db = t.join("db");
        let save = crate::core::store::import_folder(&src, Some(&db)).unwrap();
        let p = profile_of(&db);
        assert!(p["lens"] == "wuxia" && p["derived"] != true, "{p}");
        assert!(facts_lines(&db).contains("qi=power max 8"), "{}", facts_lines(&db));
        save.close();
        crate::core::store::close_under(&t);
        let _ = std::fs::remove_dir_all(&t);
    }

    #[test]
    fn power_rules() {
        let l: &Map<String, Value> = d()["lenses"].as_object().unwrap();
        for (k, e) in l {
            for (r, w) in build(k, e)["pools"].as_object().unwrap() {
                assert_eq!(pool_role(w.as_str().unwrap(), None), *r, "{k}: every profile pool word is a shared word");
            }
        }
        assert_eq!(profile_for("norse")["lens"], "mythic");
        assert_eq!(pool_for_atoms(&["presence".into()], &profile_for("fantasy"), "mundane", None)["pool"], "stamina");
    }
}
