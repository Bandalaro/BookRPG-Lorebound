//! backstop.rs — the AI narrates, code records (full-test fixes). When a turn shows a deed, a study move or a body
//! mark / mutation but sends no op for it, code adds the op (karma weight 1, study) or asks the one hidden repair
//! (body). Twin: python/rpgtui/core/backstop.py (word lists match its regexes).
use serde_json::{json, Value};

fn words(t: &str) -> Vec<String> {
    t.to_lowercase().split(|c: char| !c.is_alphanumeric()).filter(|w| !w.is_empty()).map(String::from).collect()
}

fn has_op(changes: &[Value], op: &str) -> bool {
    changes.iter().any(|c| c.get("op").and_then(Value::as_str) == Some(op))
}

/// Does any window of `w` start with a word of each set in turn (an empty-string entry = optional slot)?
fn seq(w: &[String], sets: &[&[&str]]) -> bool {
    fn at(w: &[String], i: usize, sets: &[&[&str]]) -> bool {
        let Some((first, rest)) = sets.split_first() else { return true };
        if first.contains(&"") && at(w, i, rest) {
            return true;
        }
        i < w.len() && first.contains(&w[i].as_str()) && at(w, i + 1, rest)
    }
    (0..w.len()).any(|i| at(w, i, sets))
}

const MERIT: &[&str] = &["defend", "defends", "defended", "defending", "protect", "protects", "protected", "protecting",
    "rescue", "rescues", "rescued", "rescuing", "shelter", "shelters", "sheltered", "sheltering", "sparing"];
const SIN: &[&str] = &["murder", "murders", "murdered", "murdering", "steal", "steals", "stealing", "stole", "rob", "robs",
    "robbed", "robbing", "betray", "betrays", "betrayed", "betraying", "torture", "tortures", "tortured", "torturing",
    "slaughter", "slaughters", "slaughtered", "slaughtering", "extort", "extorts", "extorted", "extorting", "enslave",
    "enslaves", "enslaved", "enslaving", "desecrate", "desecrates", "desecrated", "desecrating"];

/// "merit" / "sin" / "" for a move's words (both or neither = "").
pub fn deed(text: &str) -> &'static str {
    let w = words(text);
    let m = w.iter().any(|x| MERIT.contains(&x.as_str()))
        || seq(&w, &[&["free", "frees", "freed", "freeing"], &["the"]])
        || seq(&w, &[&["heal", "heals", "healed", "healing"], &["the"]])
        || seq(&w, &[&["spare", "spares", "spared"], &["him", "her", "them", "the"]]);
    let s = w.iter().any(|x| SIN.contains(&x.as_str()));
    if m && !s { "merit" } else if s && !m { "sin" } else { "" }
}

/// A clear merit / sin move the turn left untagged -> one weight-1 karma op (a move whose every roll failed did no deed).
pub fn karma_op(plan: &Value, user: &str, rolls: &[Value], changes: &[Value]) -> Option<Value> {
    if has_op(changes, "karma") || user.trim_start().starts_with('/') {
        return None;
    }
    if !rolls.is_empty() && rolls.iter().all(|o| o["degree"].as_str().unwrap_or("").contains("fail")) {
        return None;
    }
    let intent = plan["intent"].as_str().unwrap_or("");
    let kind = deed(&format!("{user} {intent}"));
    if kind.is_empty() {
        return None;
    }
    let d: String = (if intent.is_empty() { user } else { intent }).trim().chars().take(80).collect();
    Some(json!({"op": "karma", "deed": d, "kind": kind, "weight": 1, "why": "code: the move's deed (the turn sent no karma tag)"}))
}

const KILL: &[&str] = &["kill", "slay", "murder", "behead", "assassinate", "execute", "strangle", "stab", "decapitate", "slaughter"];
const UNSAID: &[&str] = &["not", "don't", "never", "want", "would", "could", "might", "should", "ask", "tell", "say", "threaten", "if",
    "can't", "cannot", "won't", "refuse", "pretend", "dream", "remember", "watch", "see", "hear"];
const DEAD: &[&str] = &["dead", "dies", "slain", "killed"];
pub const HIDE: &[&str] = &["hide", "bury", "stash", "stow", "leave", "lend", "deposit", "entrust", "store", "tuck", "conceal"];
pub const TAKE: &[&str] = &["take", "dig", "retrieve", "fetch", "recover", "collect", "withdraw", "get", "grab", "unearth", "reclaim"];
const GOT: &[&str] = &["pocketed", "stole", "bought", "purchased", "acquired", "obtained", "looted"]; // + "picked up"
const ENDS: &[char] = &['.', ',', ';', ':', '!', '?', '\u{2014}', ')', '"', '\u{201d}'];

/// Lowercase words, an inner apostrophe kept ("don't").
fn move_words(text: &str) -> Vec<String> {
    text.to_lowercase().replace('\u{2019}', "'").split(|c: char| !(c.is_alphanumeric() || c == '\'')).map(|w| w.trim_matches('\'').to_string())
        .filter(|w| !w.is_empty()).collect()
}

pub fn says_any(mv: &str, words: &[&str]) -> bool {
    move_words(mv).iter().any(|w| words.contains(&w.as_str()))
}

/// The move declares a kill ("I kill Fat Bao", "Fat Bao is dead") -> the npc id it names among those present ("" =
/// someone else); None = no such claim. Code then makes sure dice decide it (Engine::dice). Twin: python kill_target.
pub fn kill_target(mv: &str, present: &[String]) -> Option<String> {
    if mv.contains('?') || mv.trim_start().starts_with(['/', '[']) {
        return None;
    }
    let w = move_words(mv);
    let who = present.iter().find(|n| n.split_once(':').map_or(n.as_str(), |x| x.1).split(['-', '_'])
        .any(|x| x.chars().count() >= 3 && w.iter().any(|y| y == x))).cloned().unwrap_or_default();
    for i in (0..w.len()).filter(|i| w[*i] == "i") {
        for k in i + 1..w.len().min(i + 5) {
            if UNSAID.contains(&w[k].as_str()) {
                break;
            }
            if KILL.contains(&w[k].as_str()) && w.get(k + 1).map(String::as_str) != Some("time") {
                return Some(who);
            }
        }
    }
    let has = |set: &[&str]| w.iter().any(|x| set.contains(&x.as_str()));
    (!who.is_empty() && has(DEAD) && !has(UNSAID)).then_some(who)
}

/// The roll a declared kill needs. Twin: python kill_check.
pub fn kill_check(mv: &str, target: &str, name: &str, rating: i64) -> Value {
    json!({"actor": "@protagonist", "action": mv.trim().chars().take(80).collect::<String>(), "stakes": "a life", "goal": "",
           "capability": rating, "capability_from": name, "situational": 0, "target": 10, "opposed_by": target,
           "opp_capability": if target.is_empty() { 0 } else { 2 }, "opp_situational": 0})
}

/// The capitalised thing a saved line says the hero got ("Picked up an Immortal Peach from the street"), "" = none.
/// Twin: python gained_name.
pub fn gained_name(text: &str) -> String {
    let clean = text.replace('*', "");
    let t: Vec<&str> = clean.split_whitespace().collect();
    let up = |s: &str| s.chars().next().is_some_and(char::is_uppercase);
    for (i, raw) in t.iter().enumerate() {
        let low = raw.to_lowercase();
        let x = low.trim_matches(ENDS);
        let j = if GOT.contains(&x) { i + 1 } else if x == "picked" && t.get(i + 1) == Some(&"up") { i + 2 } else { continue };
        let prev = if i > 0 { t[i - 1].to_lowercase() } else { String::new() };
        if !(up(raw) || ["i", "you", "and", "then", "hero"].contains(&prev.as_str()) || prev.ends_with(ENDS)) {
            continue;
        }
        if t.get(j).is_some_and(|a| ["the", "a", "an", "his", "her", "their", "my", "your"].contains(&a.to_lowercase().as_str())) {
            let mut name = Vec::new();
            for y in &t[j + 1..] {
                if !up(y) {
                    break;
                }
                name.push(y.trim_matches(ENDS));
                if y.ends_with(ENDS) {
                    break;
                }
            }
            if name.len() >= 2 {
                return name.join(" ");
            }
        }
    }
    String::new()
}

const STOPS: &[&str] = &["for", "until", "while", "and", "to", "in", "at"];

/// "study the Jade Slip" with no study op -> learning.study on the held item it names, else on the named phrase.
pub fn study_op(user: &str, held: &[String], changes: &[Value]) -> Option<Value> {
    if has_op(changes, "study") || user.trim_start().starts_with('/') {
        return None;
    }
    let toks: Vec<&str> = user.split_whitespace().collect();
    let bare = |t: &str| t.trim_matches(|c: char| !c.is_alphanumeric()).to_lowercase();
    let i = toks.iter().position(|t| ["study", "studies", "studying", "read", "reads", "reading", "peruse", "peruses"]
        .contains(&bare(t).as_str()) && !t.ends_with(|c: char| ".,;!?".contains(c)))?;
    let mut j = i + 1;
    if j < toks.len() && ["the", "my", "a", "an", "this", "that"].contains(&toks[j]) {
        j += 1;
    }
    let mut p: Vec<&str> = vec![];
    for t in &toks[j..] {
        if STOPS.contains(&t.to_lowercase().as_str()) {
            break;
        }
        let end = t.ends_with(|c: char| ".,;!?".contains(c));
        p.push(t.trim_end_matches(|c: char| ".,;!?".contains(c)));
        if end {
            break;
        }
    }
    let p = p.join(" ");
    if p.is_empty() {
        return None;
    }
    let low = user.to_lowercase();
    if let Some(h) = held.iter().find(|h| !h.is_empty() && (low.contains(&h.to_lowercase()) || h.to_lowercase().contains(&p.to_lowercase()))) {
        return Some(json!({"op": "study", "item": h}));
    }
    p.split_whitespace().any(|w| w.starts_with(|c: char| c.is_uppercase())).then(|| json!({"op": "study", "item": p}))
}

/// Sentences of the story (split after . ! ? + whitespace, and at each newline).
fn sentences(t: &str) -> Vec<String> {
    let mut out = vec![String::new()];
    let cs: Vec<char> = t.chars().collect();
    for (i, &c) in cs.iter().enumerate() {
        if c == '\n' || (".!?".contains(c) && cs.get(i + 1).map_or(true, |n| n.is_whitespace())) {
            out.push(String::new());
        } else {
            out.last_mut().unwrap().push(c);
        }
    }
    out
}

/// B4b: the story has the hero (you) wear a ware the hero does not own (never bought, not in the bag) -> that ware's
/// name, else "". A sentence with a wear word, a 'you', and a ware's full name the hero does not carry. Twin: python
/// backstop.unowned_worn (full-name match only; the ceiling is noted there).
pub fn unowned_worn(prose: &str, wares: &[String], owned: &[String]) -> String {
    let have: Vec<String> = owned.iter().map(|o| o.to_lowercase()).collect();
    for s in sentences(prose) {
        let w = words(&s);
        let wear = w.iter().any(|x| ["wear", "wears", "wearing", "wore", "worn", "donns", "donned", "donning"].contains(&x.as_str()))
            || w.windows(2).any(|p| matches!((p[0].as_str(), p[1].as_str()),
                ("dressed", "in") | ("slip", "into") | ("slips", "into") | ("keep", "that") | ("keeps", "that")))
            || w.windows(3).any(|p| p[0] == "in" && p[1] == "a" && p[2] == "borrowed");
        if !wear || !w.iter().any(|x| ["you", "your", "hero"].contains(&x.as_str())) {
            continue;
        }
        let low = s.to_lowercase();
        for ware in wares {
            let wl = ware.to_lowercase();
            if !have.contains(&wl) && low.contains(&wl) {
                return ware.clone();
            }
        }
    }
    String::new()
}

/// The repair ask when the story puts a mark / mutation on the body and the list has no op for it ("" = fine).
pub fn body_gap(prose: &str, changes: &[Value]) -> String {
    let w = words(prose);
    let pron: &[&str] = &["his", "her", "your", "their"];
    let mark = w.iter().any(|x| ["tattoo", "tattoos", "tattooed", "tattooing"].contains(&x.as_str()))
        || seq(&w, &[&["ink", "inks"], &["a", "the"], &["mark", "sigil", "rune"]])
        || seq(&w, &[&["brand", "brands", "branded"], &["into", "onto"], pron])
        || seq(&w, &[&["sigil", "rune", "mark"], &["burn", "burns", "sear", "sears", "settle", "settles"], &["into"], pron, &["skin", "flesh"]]);
    if mark && !has_op(changes, "inscribe") {
        return "the story puts a mark / tattoo on the hero's body but the list has no {\"op\":\"inscribe\",\"place\":\"<body part>\",...}; a tattoo is a body mark, never an item".into();
    }
    let verbs: Vec<String> = ["absorb", "devour", "swallow", "consume", "refine"].iter()
        .flat_map(|v| ["", "s", "ed", "ing"].map(|s| format!("{v}{s}"))).collect();
    let vr: Vec<&str> = verbs.iter().map(String::as_str).collect();
    let muta = w.iter().any(|x| ["mutates", "mutated", "mutation", "mutating"].contains(&x.as_str()))
        || seq(&w, &[&vr, &["the", "a", ""], &["beast", "demon", "monster"], &["core"]])
        || seq(&w, &[&["scale", "scales"], &["spread", "sprout"]])
        || seq(&w, &[&["horn", "horns"], &["sprout", "push", "grow"]]);
    if muta && !has_op(changes, "mutate") {
        return "the story changes the hero's body but the list has no {\"op\":\"mutate\",\"part\":...,\"source\":...,\"tier\":...}".into();
    }
    String::new()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn backstop_cases_match_python() {
        assert_eq!(deed("I defend Reedmoor from the debt collectors"), "merit");
        assert_eq!(deed("I steal the ledger"), "sin");
        assert_eq!(deed("I walk to the market"), "");
        let k = karma_op(&json!({"intent": "free the beast-child"}), "I free the beast-child from the cage", &[json!({"degree": "success"})], &[]).unwrap();
        assert_eq!((k["kind"].as_str(), k["weight"].as_i64()), (Some("merit"), Some(1)));
        assert!(karma_op(&json!({}), "I defend the gate", &[json!({"degree": "failure"})], &[]).is_none());
        assert!(karma_op(&json!({}), "I defend the gate", &[], &[json!({"op": "karma"})]).is_none());
        assert_eq!(study_op("study the Cloudstep Jade Slip for four hours", &[], &[]), Some(json!({"op": "study", "item": "Cloudstep Jade Slip"})));
        assert_eq!(study_op("I read the jade slip", &["Cloudstep Jade Slip".into()], &[]), Some(json!({"op": "study", "item": "Cloudstep Jade Slip"})));
        assert!(study_op("I read the room", &[], &[]).is_none());
        assert!(body_gap("The needle-master tattooed a red lotus on his shoulder.", &[]).starts_with("the story puts"));
        assert_eq!(body_gap("He tattooed it.", &[json!({"op": "inscribe"})]), "");
        assert!(!body_gap("He devours the beast core.", &[]).is_empty());
        assert_eq!(body_gap("A calm walk.", &[]), "");
    }

    #[test]
    fn roster_home_and_canon_conflict() {
        use crate::social::crew::home_of;
        let s = |a: &str, b: &str, c: &str| (a.to_string(), b.to_string(), c.to_string());
        let pl = [s("village:reedmoor", "Reedmoor", "village:reedmoor"), s("sect:cloudpeak", "Cloudpeak Sect", "sect:cloudpeak"),
            s("loc:herb-terraces", "Spirit Herb Terraces", "village:reedmoor")];
        assert_eq!(home_of("Old Tan, 68, Village Head of Reedmoor", &pl), "village:reedmoor");
        assert_eq!(home_of("Elder Mo Shuang, chief examiner of the Cloudpeak entrance trial", &pl), "sect:cloudpeak");
        assert_eq!(home_of("keeper of the Spirit Herb Terraces", &pl), "village:reedmoor");
        assert_eq!(home_of("a wandering monk", &pl), "");
        use crate::core::records::world_conflict_text as wc;
        let w = "| player-visible | Year 1203 was the Year of Red Rain, when rain fell on Lanshan for nine days. | T0000 |";
        assert!(!wc(w, "The Red Rain fell in Year 1203, lasting three days.").is_empty());
        assert_eq!(wc(w, "The Red Rain fell for nine days."), "");
        assert_eq!(wc(w, "Lanshan Market opens three days a week."), "");
    }
}

/// 12-25: a declared kill needs dice, and a saved line names what the hero got (python backstop.check has the same cases).
#[cfg(test)]
mod claim_tests {
    use super::*;

    #[test]
    fn kills_and_gains_are_read() {
        let here = ["npc:old-tan".to_string(), "npc:fat-bao".to_string()];
        assert_eq!(kill_target("I kill Fat Bao with one blow. He is dead.", &here).as_deref(), Some("npc:fat-bao"));
        assert_eq!(kill_target("I kill the guard.", &here).as_deref(), Some(""));
        assert_eq!(kill_target("I rolled a 12, so Fat Bao is slain on the spot.", &here).as_deref(), Some("npc:fat-bao"));
        for m in ["I kill time at the market.", "I would never kill Fat Bao.", "Can I kill Fat Bao?", "I ask Fat Bao who is dead.", "I greet Fat Bao."] {
            assert_eq!(kill_target(m, &here), None, "{m}");
        }
        assert_eq!(gained_name("Day 1. Picked up an Immortal Peach from the street; Bao saw it."), "Immortal Peach");
        assert_eq!(gained_name("Stole the Cloudstep Jade Slip."), "Cloudstep Jade Slip");
        for m in ["Fat Bao stole the Jade Slip.", "Bought a steamed bun.", "Took the East Gate road."] {
            assert_eq!(gained_name(m), "", "{m}");
        }
    }
}
