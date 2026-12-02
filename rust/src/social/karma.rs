//! KARMA: a code-kept moral track (docs/features/karma.md; power-system.md step 6). Twin: python rpgtui/social/karma.py;
//! both read python/rpgtui/data/karma.json, pinned by data/karma_vectors.json.
//! The AI tags a deed {op: karma, deed, kind: merit|sin, weight 1-5, why}; code clamps the weight by the deed tier
//! (deed_tier_now: this commit's deeds, none = minor), writes a KARMA.md row (turn = provenance) and sums the rows with a slow decay
//! toward neutral into a band -3..+3. The word is the genre's (power_profiles.json lenses.<id>.karma); no word =
//! tracked but hidden and neutral. Every effect is a +-1 the player sees (CODE FACTS + the /standing tab).
use crate::power::ascend::{pys, read, table_rows};
use serde_json::{json, Value};
use std::path::Path;
use std::sync::OnceLock;

fn d() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/karma.json")).expect("karma.json"))
}
fn lenses() -> &'static Value {
    static L: OnceLock<Value> = OnceLock::new();
    L.get_or_init(|| serde_json::from_str::<Value>(include_str!("../../../python/rpgtui/data/power_profiles.json"))
        .expect("power_profiles.json")["lenses"].clone())
}
fn t(k: &str) -> String { d()["text"][k].as_str().unwrap_or("").to_string() }
fn ci(k: &str) -> i64 { d()[k].as_i64().unwrap_or(0) }
fn fill(s: &str, v: &[(&str, String)]) -> String { crate::power::ascend::fill(s, v) }
fn sign(b: i64) -> i64 { (b > 0) as i64 - (b < 0) as i64 }
fn get(m: &[(String, String)], k: &str) -> String { m.iter().find(|(x, _)| x == k).map(|(_, v)| v.clone()).unwrap_or_default() }

/// The number in a turn label ('T0042' / '42'), else 0.
fn tn(s: &str) -> i64 {
    let ds: String = s.chars().filter(|c| c.is_ascii_digit()).take(12).collect();
    ds.parse().unwrap_or(0)
}

// ---------------------------------------------------------------- pure (the vectors)

/// The genre's karma word: the lens profile's `karma`, else a `derive` keyword in the genre text, else "".
pub fn word_for(lens: &str, genre: &str) -> String {
    if let Some(e) = lenses().get(lens) {
        return e["karma"].as_str().unwrap_or("").to_string();
    }
    let k = crate::power::skillatoms::key(genre);
    d()["derive"].as_array().into_iter().flatten().find(|p| k.contains(p[0].as_str().unwrap_or("\u{0}")))
        .map(|p| p[1].as_str().unwrap_or("").to_string()).unwrap_or_default()
}

/// The AI's weight clamped to 1-5, then to the deed tier's cap (no deed = minor). Non-integers count as 1.
pub fn weight(asked: &Value, tier: &str) -> i64 {
    let n = asked.as_i64().unwrap_or(1);
    let cap = d()["cap"].get(tier).unwrap_or(&d()["cap"][""]).as_i64().unwrap_or(2);
    n.min(5).min(cap).max(1)
}

/// Sum of the rows in order (merit +w, sin -w); between rows and up to `now`, 1 toward 0 per decay_every turns.
pub fn score(rows: &[Value], now: i64) -> i64 {
    let ev = ci("decay_every").max(1);
    let decay = |s: i64, gap: i64| { let k = gap.max(0) / ev; if s > 0 { (s - k).max(0) } else { (s + k).min(0) } };
    let (mut s, mut prev) = (0i64, None::<i64>);
    for r in rows {
        let tt = tn(&pys(&r["turn"]));
        if let Some(p) = prev {
            s = decay(s, tt - p);
        }
        let w = tn(&pys(&r["weight"])).clamp(0, 5);
        s += match r["kind"].as_str() { Some("merit") => w, Some("sin") => -w, _ => 0 };
        prev = Some(tt);
    }
    prev.map_or(0, |p| decay(s, now - p))
}

pub fn band(s: i64) -> i64 {
    let b = d()["bands"].as_array().into_iter().flatten().filter(|x| s.abs() >= x.as_i64().unwrap_or(i64::MAX)).count() as i64;
    if s >= 0 { b } else { -b }
}

pub fn felt(word: &str, b: i64) -> String {
    d()["felt"].get(word).and_then(|v| v[(b + 3) as usize].as_str()).unwrap_or("").to_string()
}

fn gates() -> Vec<(String, i64)> {
    d()["gates"].as_array().into_iter().flatten()
        .map(|p| (p[0].as_str().unwrap_or("").to_string(), p[1].as_i64().unwrap_or(0))).collect()
}

/// The gate requirement words, in data order (loot's optional `karma` field).
pub fn gate_words() -> Vec<String> { gates().into_iter().map(|g| g.0).collect() }

pub fn gate(b: i64, req: &str) -> bool {
    let r = req.trim().to_lowercase();
    match gates().into_iter().find(|g| g.0 == r) { None => true, Some((_, n)) => if n > 0 { b >= n } else { b <= n } }
}

pub fn tilt_of(b: i64, kind: &str) -> i64 {
    let at = d()["tilt_at"].get(kind).and_then(|v| v.as_i64()).unwrap_or(ci("tilt_default"));
    if b.abs() >= at { sign(b) } else { 0 }
}

pub fn impression_of(b: i64, npc_type: &str) -> i64 {
    let m = crate::social::crew::mbti(npc_type);
    let sens = d()["sensitive"].as_array().into_iter().flatten().any(|x| !m.is_empty() && x.as_str() == Some(m.as_str()));
    let at = if sens { 1 } else { ci("others_at") };
    if b.abs() >= at { sign(b) } else { 0 }
}

// ---------------------------------------------------------------- the campaign

pub fn rows(root: &Path) -> Vec<Value> {
    table_rows(&read(root, d()["file"].as_str().unwrap_or("KARMA.md")), &["deed", "kind", "weight", "turn"])
}

pub fn word(root: &Path) -> String {
    let c = crate::core::records::state_map_text(&read(root, "CAMPAIGN.md"));
    let lens = crate::power::power::profile_of(root)["lens"].as_str().unwrap_or("").to_string();
    word_for(&lens, &format!("{} {}", get(&c, "genre_lens"), get(&c, "genre")))
}

/// {word, score, band}; band is what every effect reads (0 when the world has no word: hidden, neutral).
pub fn state(root: &Path) -> Value {
    let w = word(root);
    let s = score(&rows(root), tn(&get(&crate::core::validate::state_map(root), "last_turn")));
    json!({"word": w, "score": s, "band": if w.is_empty() { 0 } else { band(s) }})
}
fn band_of(st: &Value) -> i64 { st["band"].as_i64().unwrap_or(0) }

/// situation::assess: a presence check with an NPC the hero just met (no RELATIONSHIPS row) -> the NPC's
/// first_impression as a shift (+ = harder) inside situation's cap; None = nothing felt.
pub fn situation_mod(root: &Path, check: &Value, npc: &str) -> Option<Value> {
    let terms = crate::social::situation::skill_terms(check["capability_from"].as_str().unwrap_or("")).join(" ");
    if crate::social::fame::shift_for("infamy", "legendary", true, &terms) == 0 {   // not a social / fear check
        return None;
    }
    let st = state(root);
    let b = band_of(&st);
    if b == 0 {
        return None;
    }
    let k = crate::social::situation::key(npc);
    let card = crate::social::crew::cards(root).into_iter().find(|(id, _)| *id == k).map(|(_, c)| c).unwrap_or_default();
    let imp = impression_of(b, &crate::social::crew::type_of(&card));
    if imp == 0 {
        return None;
    }
    Some(json!({"key": "karma", "shift": -imp, "play": "", "why": fill(&t("why_first"), &[("name", crate::social::situation::name_of(&k)),
        ("word", st["word"].as_str().unwrap_or("").to_string()), ("n", format!("{:+}", -imp))])}))
}

/// +-1 on a seeded roll's situational: kind "luck" (road / night / stir events), "tribulation" (ascend).
pub fn tilt(root: &Path, kind: &str) -> i64 { tilt_of(band_of(&state(root)), kind) }

/// A karma gate on an item / skill ("holy" / "pure" / "saintly" / "dark" / "demonic" / "abyssal"). No word = no gates.
pub fn allows(root: &Path, req: &str) -> bool {
    let st = state(root);
    st["word"].as_str().unwrap_or("").is_empty() || gate(band_of(&st), req)
}

/// How an NPC of this type reads the hero at a first meeting: +1 / 0 / -1 (a presence check's situational).
pub fn first_impression(root: &Path, npc_type: &str) -> i64 { impression_of(band_of(&state(root)), npc_type) }

fn cut(s: &str, n: usize) -> String { s.chars().take(n).collect() }

/// The highest tier among THIS commit's deeds ("" = none). Not rewards::current_tier(root): that also counts deeds still
/// owed, so an old unpaid epic deed would widen every later karma cap (karma.md).
pub fn deed_tier_now() -> String { crate::power::rewards::commit_tier() }

/// The AI's {op: karma, deed, kind, weight, why} -> {ops: [the KARMA.md row], note} | {error}.
pub fn add(root: &Path, p: &Value) -> Value {
    let deed = cut(&crate::core::records::clean(&pys(&p["deed"])), 80);
    let kind = pys(&p["kind"]).trim().to_lowercase();
    let asked = &p["weight"];
    let kinds_ok = d()["kinds"].as_array().into_iter().flatten().any(|k| k.as_str() == Some(kind.as_str()));
    if deed.is_empty() || !kinds_ok || asked.as_i64().is_none() {
        return json!({"error": t("bad")});
    }
    let tier = deed_tier_now();
    let (w, w0) = (weight(asked, &tier), asked.as_i64().unwrap_or(1).clamp(1, 5));
    let wd = word(root);
    let mut note = fill(&t("note"), &[("word", if wd.is_empty() { "karma".into() } else { wd.clone() }), ("kind", kind.clone()),
                                      ("weight", w.to_string()), ("deed", deed.clone())]);
    if w < w0 {
        note += &fill(&t("capped"), &[("asked", w0.to_string()), ("tier", if tier.is_empty() { "minor".into() } else { tier.clone() }),
                                      ("cap", w.to_string())]);
    }
    if wd.is_empty() {
        note += &t("hidden");
    }
    json!({"ops": [{"op": "row", "file": d()["file"], "create": d()["head"], "why": "karma (code)", "values": {
        "deed": deed, "kind": kind, "weight": w.to_string(), "why": cut(&crate::core::records::clean(&pys(&p["why"])), 120)}}],
        "note": note})
}

fn effects(b: i64) -> Vec<String> {
    let mut out: Vec<String> = ["luck", "tribulation"].iter().filter(|k| tilt_of(b, k) != 0)
        .map(|k| fill(&t(k), &[("n", format!("{:+}", tilt_of(b, k)))])).collect();
    if b != 0 {
        out.push(fill(&t("sense"), &[("who", t(if b.abs() >= ci("others_at") { "sense_all" } else { "sense_few" }))]));
    }
    let g: Vec<String> = gates().into_iter().filter(|(k, n)| b != 0 && gate(b, k) && (*n > 0) == (b > 0)).map(|x| x.0).collect();
    if !g.is_empty() {
        out.push(fill(&t("open"), &[("gates", g.join(", "))]));
    }
    out
}

fn cap1(s: &str) -> String {
    let mut c = s.chars();
    c.next().map(|f| f.to_uppercase().collect::<String>() + c.as_str()).unwrap_or_default()
}

/// The CODE FACTS line ("" when the world has no karma word: tracked, hidden, neutral).
pub fn facts_lines(root: &Path) -> String {
    let st = state(root);
    let w = st["word"].as_str().unwrap_or("").to_string();
    if w.is_empty() {
        return String::new();
    }
    let b = band_of(&st);
    let e = effects(b);
    fill(&t("fact"), &[("WORD", w.to_uppercase()), ("felt", felt(&w, b)), ("band", format!("{b:+}")),
                       ("effects", if e.is_empty() { String::new() } else { format!("; {}", e.join("; ")) })])
}

/// The /standing tab block: the felt line, its effects, the last 3 deeds (empty when hidden).
pub fn view_lines(root: &Path) -> Vec<String> {
    let st = state(root);
    let w = st["word"].as_str().unwrap_or("").to_string();
    if w.is_empty() {
        return vec![];
    }
    let b = band_of(&st);
    let mut out = vec![fill(&t("view_head"), &[("WORD", w.to_uppercase())]), format!("   {}.", cap1(&felt(&w, b)))];
    out.extend(effects(b).into_iter().map(|x| format!("   {x}")));
    let rs = rows(root);
    let g = |r: &Value, k: &str| r[k].as_str().unwrap_or("").to_string();
    out.extend(rs[rs.len().saturating_sub(3)..].iter().map(|r| fill(&t("view_row"), &[("turn", g(r, "turn")), ("kind", g(r, "kind")),
                                                                                      ("weight", g(r, "weight")), ("deed", g(r, "deed"))])));
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    fn s(v: &Value) -> String { v.as_str().unwrap_or("").to_string() }
    fn i(v: &Value) -> i64 { v.as_i64().unwrap_or(0) }

    fn call(f: &str, a: &Value) -> Value {
        match f {
            "word_for" => json!(word_for(&s(&a[0]), &s(&a[1]))),
            "weight" => json!(weight(&a[0], &s(&a[1]))),
            "score" => json!(score(a[0].as_array().unwrap(), i(&a[1]))),
            "band" => json!(band(i(&a[0]))),
            "felt" => json!(felt(&s(&a[0]), i(&a[1]))),
            "gate" => json!(gate(i(&a[0]), &s(&a[1]))),
            "tilt_of" => json!(tilt_of(i(&a[0]), &s(&a[1]))),
            "impression_of" => json!(impression_of(i(&a[0]), &s(&a[1]))),
            _ => panic!("{f}"),
        }
    }

    #[test]
    fn karma_vectors() {
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/karma_vectors.json")).unwrap();
        let cases = v["cases"].as_array().unwrap();
        assert!(cases.len() >= 50);
        for c in cases {
            assert_eq!(call(c["fn"].as_str().unwrap(), &c["args"]), c["want"], "{c}");
        }
    }

    #[test]
    fn karma_campaign() {
        let dir = std::env::temp_dir().join(format!("karma_test_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        std::fs::write(dir.join("CAMPAIGN.md"), "| field | value |\n|---|---|\n| genre_lens | wuxia |\n").unwrap();
        std::fs::write(dir.join("STATE.md"), "| field | value |\n|---|---|\n| last_turn | 12 |\n").unwrap();
        assert_eq!(state(&dir), json!({"word": "karma", "score": 0, "band": 0}));
        let r = add(&dir, &json!({"deed": "cheated a poor | farmer", "kind": "sin", "weight": 5, "why": "his last coin"}));
        assert_eq!(r["ops"][0]["values"]["weight"], "2");
        assert_eq!(r["ops"][0]["values"]["deed"], "cheated a poor / farmer");
        assert!(r["note"].as_str().unwrap().contains("asked 5"));
        assert!(add(&dir, &json!({"deed": "x", "kind": "evil", "weight": 2})).get("error").is_some());
        std::fs::write(dir.join("KARMA.md"), format!("# KARMA{}| burned the shrine | sin | 5 | x | T0010 |\n| sold out his master | sin | 4 | y | T0011 |\n",
                                                     d()["head"].as_str().unwrap())).unwrap();
        assert_eq!(state(&dir), json!({"word": "karma", "score": -9, "band": -2}));
        assert_eq!((tilt(&dir, "luck"), tilt(&dir, "tribulation")), (-1, -1));
        assert!(!allows(&dir, "holy") && allows(&dir, "demonic"));
        assert_eq!((first_impression(&dir, "INFJ"), first_impression(&dir, "ESTJ")), (-1, 0));
        let f = facts_lines(&dir);
        assert!(f.starts_with("- KARMA (code): your karma feels heavy (band -2); seeded world rolls -1"), "{f}");
        assert!(f.ends_with("open gates: dark, demonic"), "{f}");
        assert!(view_lines(&dir).last().unwrap().ends_with("sold out his master"));
        // integration hooks: loot gates + first impressions in situation (twin: python karma.check)
        let kh = crate::items::loot::tests_karma_head();
        std::fs::write(dir.join("LOOT.md"), format!("# LOOT\n{kh}| Halo Blade | holy | T0001 |\n| Black Sutra | demonic | T0001 |\n")).unwrap();
        assert!(crate::items::loot::karma_gate(&dir, "halo blade").contains("holy"));
        assert!(crate::items::loot::karma_gate(&dir, "Black Sutra").is_empty());
        std::fs::write(dir.join("NPCS.md"), "# NPCS\n\n## npc:lin\n- type: INFJ\n\n## npc:bo\n- type: ESTJ\n").unwrap();
        let m = situation_mod(&dir, &json!({"capability_from": "persuasion 2"}), "Lin").expect("an NF type senses it");
        assert!(m["shift"] == 1 && m["why"].as_str().unwrap().contains("Lin"), "{m}");
        assert!(situation_mod(&dir, &json!({"capability_from": "persuasion 2"}), "Bo").is_none());
        assert!(situation_mod(&dir, &json!({"capability_from": "stealth 2"}), "Lin").is_none());
        // "just met": the first check with a carded NPC queues a neutral RELATIONSHIPS row; with a row she is met
        let sf = |d: &Path| crate::social::situation::facts(d, None);
        let op = crate::social::situation::first_meeting(&dir, &json!({"actor": "hero", "opposed_by": "Lin"}), &sf(&dir)).expect("just met");
        assert_eq!(op["values"], json!({"source": "npc:lin", "target": "@protagonist", "trust": "0.00", "affection": "0.00"}));
        assert!(crate::social::situation::first_meeting(&dir, &json!({"actor": "hero", "opposed_by": "a stranger"}), &sf(&dir)).is_none());
        std::fs::write(dir.join("RELATIONSHIPS.md"),
                       "| source | target | trust | affection | turn |\n|---|---|---|---|---|\n| npc:lin | @protagonist | 0.00 | 0.00 | T0012 |\n").unwrap();
        assert!(crate::social::situation::first_meeting(&dir, &json!({"actor": "hero", "opposed_by": "Lin"}), &sf(&dir)).is_none());
        let _ = std::fs::remove_file(dir.join("RELATIONSHIPS.md"));
        // current_tier vs this commit: an owed old epic deed no longer widens the cap
        std::fs::write(dir.join("REWARDS.md"), "| deed | tier | state |\n|---|---|---|\n| old war | epic | owed |\n").unwrap();
        // (deed_tier_now() == "" is asserted in python only: rewards' EVENTS is process-global and other cargo tests
        // run in parallel; here: the owed row is invisible to it because it never reads a save)
        assert_eq!(crate::power::rewards::current_tier(&dir), "epic");
        let _ = std::fs::remove_file(dir.join("REWARDS.md"));
        std::fs::write(dir.join("CAMPAIGN.md"), "| field | value |\n|---|---|\n| genre_lens | cozy |\n").unwrap();
        assert!(facts_lines(&dir).is_empty() && view_lines(&dir).is_empty() && allows(&dir, "holy"));
        let _ = std::fs::remove_dir_all(&dir);
    }
}
