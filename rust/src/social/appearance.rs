//! Hero appearance + dress codes (docs/features/appearance-dress.md). No AI: code reads what the hero WEARS (equipped
//! items + the LOOK.md hero part names), the finish (lpc_look grade ladder), condition (torn gear, wounds, grime from
//! needs) and visible signals, then the place's dress code (venue words in the place kind / name; the genre lens can
//! re-skin what a venue expects) -> a fit score -2..+2: presence checks shift by -score (situation, inside its cap),
//! prices by a few % (trade::stock), NPC first impressions by MBTI weight (CODE FACTS, merchant tone), and gated venues
//! name the ways in. Nothing worn / no dress code here / old saves: neutral. Data: python/rpgtui/data/appearance.json.
//! Twin: python rpgtui/social/appearance.py (vectors data/appearance_vectors.json).
use serde_json::{json, Value};
use std::path::Path;
use std::sync::OnceLock;

fn d() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/appearance.json")).expect("appearance.json"))
}

fn strs(v: &Value) -> Vec<String> { v.as_array().into_iter().flatten().filter_map(|x| x.as_str().map(String::from)).collect() }
fn txt(k: &str) -> &'static str { d()["text"][k].as_str().unwrap_or("") }
fn int(k: &str) -> i64 { d()[k].as_i64().unwrap_or(0) }

fn toks(text: &str) -> String {
    let low = text.to_lowercase();
    let w: Vec<&str> = low.split(|c: char| !c.is_ascii_alphanumeric()).filter(|t| !t.is_empty()).collect();
    format!(" {} ", w.join(" "))
}

fn has(toks: &str, words: &Value) -> bool {
    strs(words).iter().any(|w| toks.contains(&format!(" {w} ")))
}

fn fill(t: &str, v: &[(&str, String)]) -> String {
    v.iter().fold(t.to_string(), |acc, (k, x)| acc.replace(&format!("{{{k}}}"), x))
}

fn sgn(n: i64) -> String { format!("{n:+}") }

// ---------------------------------------------------------------- the profile (what the hero wears)

/// Equipped items: [{name, kind, slot, rarity, upgrade, durability}] (CHARACTER.md + LOOT.md).
pub fn worn(root: &Path) -> Vec<Value> {
    let lr = crate::items::loot::loot_rows(root);
    crate::items::charsheet::parse(root).items.into_iter().filter(|it| crate::items::charsheet::SLOTS.contains(&it.slot.as_str())).map(|it| {
        let row = lr.get(&it.item.to_lowercase());
        json!({"name": it.item, "kind": it.kind, "slot": it.slot, "rarity": row.map(|r| r.rarity.clone()),
               "upgrade": row.map_or(0, |r| r.upgrade), "durability": row.and_then(|r| r.durability).map(|(a, b)| json!([a, b]))})
    }).collect()
}

/// The hero's LOOK.md part names ("torso_clothes_robe").
pub fn look_parts(root: &Path) -> Vec<String> {
    crate::art::lpc_look::load(Some(root)).into_iter().find(|(w, _)| w == "hero").map(|(_, rows)| rows).unwrap_or_default()
        .into_iter().map(|(_, r)| r.item).filter(|i| !["", "-", "none"].contains(&i.as_str())).collect()
}

fn sv<'a>(v: &'a Value, k: &str) -> &'a str { v[k].as_str().unwrap_or("") }

/// Pure: worn items + LOOK part names + grime + wounded -> the profile; None = nothing worn.
pub fn build(items: &[Value], parts: &[String], grime: i64, wounded: bool) -> Option<Value> {
    if items.is_empty() && parts.is_empty() {
        return None;
    }
    let wslots = strs(&d()["weapon_slots"]);
    let is_weapon_slot = |i: &Value| wslots.iter().any(|s| s == sv(i, "slot"));
    let texts: Vec<String> = items.iter().map(|i| toks(&format!("{} {}", sv(i, "name"), sv(i, "kind"))))
        .chain(parts.iter().map(|p| toks(&p.replace('_', " ")))).collect();
    let mut styles: Vec<String> = strs(&d()["style_order"]).into_iter()
        .filter(|s| texts.iter().any(|x| has(x, &d()["styles"][s.as_str()]))).collect();
    if styles.is_empty() {
        styles.push(d()["default_style"].as_str().unwrap_or("common").to_string());
    }
    let mut q = items.iter().filter(|i| !is_weapon_slot(i) && sv(i, "kind") != "weapon")
        .map(crate::art::lpc_look::finish_step).max().unwrap_or(0) as i64;
    if styles.iter().any(|s| s == "ragged") {
        q = 0;
    }
    let mut cond: Vec<String> = Vec::new();
    let tp = int("torn_pct");
    if items.iter().any(|i| i["durability"].as_array().is_some_and(|a| a[0].as_i64().unwrap_or(0) * 100 <= a[1].as_i64().unwrap_or(0) * tp)) {
        cond.push("torn".into());
    }
    if wounded {
        cond.push("bloodied".into());
    }
    let gs = crate::world::needs::grime_stage(grime);
    if gs > 0 {
        cond.push(crate::world::needs::grime_word(gs));
    }
    let weapon = items.iter().find(|i| is_weapon_slot(i) && sv(i, "kind") == "weapon").map(|i| sv(i, "name").to_string()).unwrap_or_default();
    let mut sig: Vec<String> = if weapon.is_empty() { vec![] } else { vec![format!("{weapon} at hand")] };
    if items.iter().any(|i| sv(i, "slot") == "armor" || sv(i, "kind") == "armor") {
        sig.push("armoured".into());
    }
    sig.extend(strs(&d()["signal_order"]).into_iter().filter(|s| texts.iter().any(|x| has(x, &d()["signals"][s.as_str()]))));
    let disguised = texts.iter().any(|x| has(x, &d()["disguise_words"]));
    Some(json!({"styles": styles, "quality": q, "condition": cond, "grime": grime, "grime_stage": gs, "signals": sig,
                "armed": !weapon.is_empty(), "disguised": disguised}))
}

/// A try-on ware takes the place of the worn item of its kind.
fn with(items: Vec<Value>, extra: Option<&Value>) -> Vec<Value> {
    let Some(e) = extra else { return items };
    let k = sv(e, "kind");
    let slot = if k == "weapon" { "main-hand" } else if k == "armor" { "armor" } else { "body" };
    let mut out: Vec<Value> = items.into_iter().filter(|i| sv(i, "kind") != k).collect();
    let mut x = e.clone();
    x["slot"] = json!(slot);
    x["durability"] = Value::Null;
    out.push(x);
    out
}

/// The hero's appearance now (extra = a ware tried on; parts = /look rows not saved yet).
pub fn profile(root: &Path, extra: Option<&Value>, parts: Option<&[String]>) -> Option<Value> {
    let st = crate::world::needs::st(root);
    let tracks = st.iter().find(|(k, _)| k == "tracks").map_or("", |(_, v)| v.as_str());
    let wounded = !st.is_empty() && crate::social::situation::wounds(tracks).is_some_and(|w| w.n != 0);
    let parts = parts.map(|p| p.to_vec()).unwrap_or_else(|| look_parts(root));
    let items = with(worn(root), extra);
    let mut p = build(&items, &parts, crate::world::needs::grime(root), wounded)?;
    if let Some(sig) = p["signals"].as_array_mut() {   // learning-items.md marks(): body marks are always visible signals
        for m in crate::power::learning::marks(root) {
            let nm = sv(&m, "name");
            if !nm.is_empty() && !sig.iter().any(|x| x.as_str() == Some(nm)) {
                sig.push(json!(nm));
            }
        }
        // body-mutations.md: the parts others can see (clothing hides concealable ones)
        let texts: Vec<String> = items.iter().map(|i| format!("{} {}", sv(i, "name"), sv(i, "kind")))
            .chain(parts.iter().map(|x| x.replace('_', " "))).collect();
        for nm in crate::power::mutations::visible(root, &texts) {
            if !sig.iter().any(|x| x.as_str() == Some(nm.as_str())) {
                sig.push(json!(nm));
            }
        }
    }
    Some(p)
}

/// [(name, kin words)] of the hero's visible mutations (part id + species); [] = none / no ledger.
fn kin_parts(root: &Path) -> Vec<(String, Vec<String>)> {
    let sig: Vec<String> = profile(root, None, None).map_or(vec![], |p| strs(&p["signals"]));
    let mut out: Vec<(String, Vec<String>)> = crate::power::mutations::active(root).iter()
        .filter(|r| sig.iter().any(|s| s == sv(r, "name")))
        .map(|r| (sv(r, "name").to_string(), vec![sv(r, "part").replace('_', " ")])).collect();
    let sp = crate::power::mutations::look_words(root).0;
    if !sp.is_empty() {
        out.push((sp.clone(), vec![sp]));
    }
    out
}

/// situation::assess: on a presence check, a body mark whose group the NPC's card or this place names (gang ink in
/// gang territory) reads as one of theirs: -1 (+ = harder), inside situation's cap. None = no such mark.
pub fn mark_mod(root: &Path, npc: &str, terms: &[String]) -> Option<Value> {
    if terms.is_empty() || !has(&toks(&terms.join(" ")), &d()["presence_words"]) {
        return None;
    }
    let mk: Vec<Value> = crate::power::learning::marks(root).into_iter().filter(|m| !sv(m, "group").is_empty()).collect();
    let kin = kin_parts(root);
    if mk.is_empty() && kin.is_empty() {
        return None;
    }
    let cardt = if npc.is_empty() { String::new() } else { card(root, &npc_key(npc)) };
    let text = toks(&format!("{cardt} {}", place_text(root)));
    if let Some(m) = mk.iter().find(|m| text.contains(&format!(" {} ", toks(sv(m, "group")).trim()))) {
        return Some(json!({"key": "mark", "shift": -1, "play": "", "why": fill(txt("mark_kin"),
            &[("mark", sv(m, "name").to_string()), ("group", sv(m, "group").to_string()), ("n", "-1".into())])}));
    }
    // body-mutations.md: a visible part (or the new species) the NPC / place shares reads as kin: -1, same seam
    let (nm, w) = kin.iter().find_map(|(nm, ws)| ws.iter().find(|w| text.contains(&format!(" {} ", toks(w).trim()))).map(|w| (nm, w)))?;
    Some(json!({"key": "mark", "shift": -1, "play": "", "why": fill(txt("mutation_kin"),
        &[("mark", nm.clone()), ("group", w.clone()), ("n", "-1".into())])}))
}

// ---------------------------------------------------------------- the dress code

/// A place text -> the venue key, "" = no dress code.
pub fn venue_of(text: &str) -> String {
    let x = toks(text);
    strs(&d()["venue_order"]).into_iter().find(|v| has(&x, &d()["venues"][v.as_str()]["words"])).unwrap_or_default()
}

pub fn place_text(root: &Path) -> String {
    let st = crate::world::needs::st(root);
    if st.is_empty() { String::new() } else { crate::world::needs::place_text(root, &st) }
}

fn lens(root: &Path) -> String {
    crate::power::power::profile_of(root)["lens"].as_str().unwrap_or("").to_string()
}

/// Pure: profile x venue -> {venue, label, expects, score, why, gate, stand_out, price_pct, blend}.
pub fn score(p: &Value, venue: &str, lens: &str) -> Value {
    let v = &d()["venues"][venue];
    let expects = strs(d()["lens"].get(lens).and_then(|l| l.get(venue)).unwrap_or(&v["expects"]));
    let frowns = strs(&v["frowns"]);
    let styles = strs(&p["styles"]);
    let (mut s, mut why) = (0i64, Vec::<String>::new());
    if let Some(hit) = styles.iter().find(|x| expects.contains(x)) {
        s += 1;
        why.push(format!("{hit} fits"));
    } else if let Some(bad) = styles.iter().find(|x| frowns.contains(x)) {
        s -= 1;
        why.push(format!("{bad} is frowned on"));
    }
    let (q, min, max) = (p["quality"].as_i64().unwrap_or(0), v["min"].as_i64().unwrap_or(0), v["max"].as_i64());
    let mut stand = false;
    if q < min {
        s -= if min - q >= 2 { 2 } else { 1 };
        why.push("below the expected finish".into());
    } else if max.is_some_and(|m| q > m) {
        s -= 1;
        why.push("finery stands out".into());
        stand = true;
    } else if min >= 2 && q > min {
        s += 1;
        why.push("fine finish".into());
    }
    let cond = strs(&p["condition"]);
    if v["clean"].as_bool().unwrap_or(false) && (p["grime_stage"].as_i64().unwrap_or(0) >= 2 || cond.iter().any(|c| c == "torn" || c == "bloodied")) {
        s -= 1;
        why.push("unkempt".into());
    }
    if v["arms"].as_bool().unwrap_or(false) && p["armed"].as_bool().unwrap_or(false) {
        s -= 1;
        why.push("armed".into());
    }
    let s = s.clamp(-2, 2);
    json!({"venue": venue, "label": v["label"], "expects": expects, "score": s, "why": why,
           "gate": v["gate"].as_bool().unwrap_or(false) && s <= int("gate_at"), "stand_out": stand,
           "price_pct": -s * int("price_per_fit") + if stand { int("stand_out_pct") } else { 0 },
           "blend": max.is_some() && s > 0})
}

/// profile + score at the hero's place (with "profile"); None = neutral.
pub fn fit(root: &Path, extra: Option<&Value>, parts: Option<&[String]>) -> Option<Value> {
    let p = profile(root, extra, parts)?;
    let v = venue_of(&place_text(root));
    if v.is_empty() {
        return None;
    }
    let mut f = score(&p, &v, &lens(root));
    f["profile"] = p;
    Some(f)
}

/// "noble, fine, grimy, bloodied, Longsword at hand".
pub fn desc(p: &Value) -> String {
    let q = p["quality"].as_i64().unwrap_or(0);
    let mut out: Vec<String> = strs(&p["styles"]).into_iter().take(2).collect();
    if q > 0 {
        out.push(d()["quality_words"][q as usize].as_str().unwrap_or("").to_string());
    }
    out.extend(strs(&p["condition"]));
    out.extend(strs(&p["signals"]));
    out.join(", ")
}

pub fn line(f: &Value) -> String {
    let mut extra = String::new();
    let pct = f["price_pct"].as_i64().unwrap_or(0);
    if f["gate"].as_bool().unwrap_or(false) {
        extra += txt("gate");
    }
    if f["stand_out"].as_bool().unwrap_or(false) {
        extra += &fill(txt("stand_out"), &[("pct", format!("{pct:+}%"))]);
    } else if pct != 0 {
        extra += &fill(txt("price"), &[("pct", format!("{pct:+}%"))]);
    }
    if f["blend"].as_bool().unwrap_or(false) {
        extra += txt("blend");
    }
    if f["profile"]["disguised"].as_bool().unwrap_or(false) {
        extra += txt("disguise");
    }
    fill(txt("line"), &[("desc", desc(&f["profile"])), ("venue", sv(f, "label").to_string()),
                        ("expects", strs(&f["expects"]).join(" / ")), ("score", sgn(f["score"].as_i64().unwrap_or(0))), ("extra", extra)])
}

// ---------------------------------------------------------------- effects

/// The situation shift (+ = harder) for a check's skill terms: -score on presence checks; intimidation never worse
/// than 0 (-1 when armed or bloodied); 0 otherwise.
pub fn presence_shift(f: Option<&Value>, terms: &[String]) -> i64 {
    let Some(f) = f else { return 0 };
    if terms.is_empty() {
        return 0;
    }
    let x = toks(&terms.join(" "));
    let sc = f["score"].as_i64().unwrap_or(0);
    if has(&x, &d()["intimidate_words"]) {
        let p = &f["profile"];
        return if p["armed"].as_bool().unwrap_or(false) || strs(&p["condition"]).iter().any(|c| c == "bloodied") { -1 } else { -sc.max(0) };
    }
    if has(&x, &d()["presence_words"]) { -sc } else { 0 }
}

pub fn why(f: &Value, n: i64) -> String {
    fill(txt("why"), &[("n", sgn(n)), ("desc", desc(&f["profile"])), ("venue", sv(f, "label").to_string())])
}

/// A fit score -> one NPC's first impression: heavy types a step further from 0, light a step in.
pub fn impression(sc: i64, mbti: &str) -> i64 {
    if sc == 0 {
        return 0;
    }
    let dd = if sc > 0 { 1 } else { -1 };
    if strs(&d()["mbti"]["heavy"]).iter().any(|t| t == mbti) {
        return (sc + dd).clamp(-2, 2);
    }
    if strs(&d()["mbti"]["light"]).iter().any(|t| t == mbti) {
        return sc - dd;
    }
    sc
}

pub fn word(n: i64) -> String { d()["impressions"][n.to_string()].as_str().unwrap_or("").to_string() }

/// trade::stock: the % the hero's look moves an asking price here.
pub fn price_pct(root: &Path) -> i64 {
    fit(root, None, None).map_or(0, |f| f["price_pct"].as_i64().unwrap_or(0))
}

fn card(root: &Path, id: &str) -> String {
    crate::social::crew::cards(root).into_iter().find(|(k, _)| k == id).map(|(_, c)| c).unwrap_or_default()
}

/// merchant::react: (band, fact tail) after the merchant's first look at the hero (by its card's MBTI).
pub fn merchant_band(band: &str, mid: &str, root: &Path) -> (String, String) {
    let Some(f) = fit(root, None, None) else { return (band.to_string(), String::new()) };
    let imp = impression(f["score"].as_i64().unwrap_or(0), &crate::social::crew::type_of(&card(root, mid)));
    let bands = strs(&d()["merchant_bands"]);
    let sh = if imp >= 2 { 1 } else if imp <= -1 { -1 } else { 0 };
    let Some(i) = bands.iter().position(|b| b == band).filter(|_| sh != 0) else { return (band.to_string(), String::new()) };
    let j = (i as i64 + sh).clamp(0, bands.len() as i64 - 1) as usize;
    (bands[j].clone(), fill(txt("merchant"), &[("word", word(imp))]))
}

fn npc_key(npc: &str) -> String {
    let n = npc.trim().to_lowercase();
    if n.contains(':') || n.starts_with('@') { n } else { format!("npc:{}", crate::items::charsheet::slug(&n)) }
}

/// CODE FACTS (via situation::facts_lines): the appearance line + the present NPCs' first looks.
pub fn facts_lines(root: &Path, f: Option<&Value>, present: &[String]) -> String {
    let own;
    let f = match f {
        Some(f) => f,
        None => match fit(root, None, None) { Some(x) => { own = x; &own } None => return String::new() },
    };
    let mut out = vec![line(f)];
    let cards = crate::social::crew::cards(root);
    let sc = f["score"].as_i64().unwrap_or(0);
    let mut firsts = Vec::new();
    for x in present {
        let k = npc_key(x);
        let ty = crate::social::crew::type_of(&cards.iter().find(|(c, _)| *c == k).map(|(_, c)| c.clone()).unwrap_or_default());
        let imp = if ty.is_empty() { 0 } else { impression(sc, &ty) };
        if imp != 0 {
            firsts.push(fill(txt("first_item"), &[("name", crate::social::situation::name_of(&k)), ("type", ty), ("word", word(imp))]));
        }
    }
    if !firsts.is_empty() {
        firsts.truncate(int("max_impressions") as usize);
        out.push(fill(txt("first"), &[("list", firsts.join(", "))]));
    }
    out.join("\n")
}

/// The wardrobe: "the court: +1 (now -1)" for a ware tried on here; "" where no dress code applies.
pub fn try_note(root: &Path, item: &Value) -> String {
    let Some(w) = fit(root, Some(item), None) else { return String::new() };
    let now = fit(root, None, None).map_or("+0".to_string(), |n| sgn(n["score"].as_i64().unwrap_or(0)));
    fill(txt("try"), &[("venue", sv(&w, "label").to_string()), ("with", sgn(w["score"].as_i64().unwrap_or(0))), ("now", now)])
}

/// /look: "the court: +1" for the rows being edited.
pub fn look_note(root: &Path, parts: &[String]) -> String {
    fit(root, None, Some(parts)).map_or(String::new(), |f| format!("{}: {}", sv(&f, "label"), sgn(f["score"].as_i64().unwrap_or(0))))
}

/// The inventory header: "Look: noble, fine · the court +1" ("" = neutral).
pub fn short(root: &Path) -> String {
    fit(root, None, None).map_or(String::new(), |f| format!("Look: {} · {} {}", desc(&f["profile"]), sv(&f, "label"), sgn(f["score"].as_i64().unwrap_or(0))))
}

#[cfg(test)]
mod tests {
    use super::*;
    const V: &str = include_str!("../../../python/rpgtui/data/appearance_vectors.json");

    #[test]
    fn appearance_vectors() {
        let v: Value = serde_json::from_str(V).unwrap();
        let cases = v["cases"].as_array().unwrap();
        assert_eq!(cases.len(), v["want"].as_array().unwrap().len());
        for (k, (case, want)) in cases.iter().zip(v["want"].as_array().unwrap()).enumerate() {
            let dir = std::env::temp_dir().join(format!("lb_appearance_{}_{k}", std::process::id())).join("camp");
            let _ = std::fs::remove_dir_all(&dir);
            std::fs::create_dir_all(&dir).unwrap();
            for (rel, text) in case["files"].as_object().unwrap() {
                std::fs::write(dir.join(rel), text.as_str().unwrap()).unwrap();
            }
            let extra = case.get("extra");
            let terms = strs(&case["terms"]);
            let present = strs(&case["present"]);
            let f = fit(&dir, extra, None);
            let mut fv = f.clone().unwrap_or_else(|| json!({}));
            if let Some(o) = fv.as_object_mut() { o.remove("profile"); }
            let name = case["name"].as_str().unwrap();
            assert_eq!(profile(&dir, extra, None).unwrap_or(Value::Null), want["profile"], "{name}: profile");
            assert_eq!(venue_of(&place_text(&dir)), want["venue"].as_str().unwrap(), "{name}: venue");
            assert_eq!(fv, want["fit"], "{name}: fit");
            assert_eq!(presence_shift(f.as_ref(), &terms), want["shift"].as_i64().unwrap(), "{name}: shift");
            assert_eq!(facts_lines(&dir, None, &present), want["facts"].as_str().unwrap(), "{name}: facts");
            assert_eq!(extra.map_or(String::new(), |e| try_note(&dir, e)), want["try"].as_str().unwrap(), "{name}: try");
            assert_eq!(short(&dir), want["short"].as_str().unwrap(), "{name}: short");
            assert_eq!(price_pct(&dir), want["price"].as_i64().unwrap(), "{name}: price");
            let _ = std::fs::remove_dir_all(dir.parent().unwrap());
        }
    }

    #[test]
    fn appearance_rules_and_grime() {
        let rag = build(&[json!({"name": "Ragged Tunic", "kind": "outfit", "slot": "body"})], &[], 70, true).unwrap();
        let silk = build(&[json!({"name": "Silk Doublet", "kind": "outfit", "slot": "body", "rarity": "epic"})], &[], 0, false).unwrap();
        assert_eq!(score(&rag, "court", "")["score"], -2);
        assert_eq!(score(&rag, "court", "")["gate"], true);
        assert_eq!(score(&rag, "slum", "")["blend"], true);
        assert_eq!(score(&silk, "court", "")["score"], 2);
        assert_eq!(score(&silk, "slum", "")["price_pct"], 10);
        assert_eq!((impression(1, "ESTJ"), impression(-1, "INTP"), impression(-2, "ENFP")), (2, 0, -2));
        let dir = std::env::temp_dir().join(format!("lb_grime_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        std::fs::write(dir.join("STATE.md"), "# STATE\n\n| field | value |\n|---|---|\n| position | deep forest |\n| tracks | hunger=0/100 |\n").unwrap();
        assert_eq!(crate::world::needs::grime_tick(&dir, 0, 0), 0);
        assert!(!std::fs::read_to_string(dir.join("STATE.md")).unwrap().contains("grime"));
        assert_eq!((crate::world::needs::grime_tick(&dir, 0, 90), crate::world::needs::grime_tick(&dir, 90, 600), crate::world::needs::grime(&dir)), (3, 20, 20));
        assert_eq!([0, 29, 30, 60, 100].map(crate::world::needs::grime_stage), [0, 0, 1, 2, 3]);
        let _ = std::fs::remove_dir_all(&dir);
    }
}
