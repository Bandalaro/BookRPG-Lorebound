//! Low-end mode, expressive pack for single-model machines (docs/features/low-end-phase-CDE.md): the pure pieces.
//! Twin: python rpgtui/ui/expressive.py; data: python/rpgtui/data/expressive.json (+ prompts/lowend/expressive-*.md,
//! style-head.md, style/). Only used under a local_profile. Vectors: python/rpgtui/data/expressive_vectors.json.
use serde_json::{json, Value};
use std::sync::OnceLock;

pub fn d() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| crate::ai::prompts::resolve_tree(serde_json::from_str(include_str!("../../../python/rpgtui/data/expressive.json")).expect("expressive.json")))
}

fn s(v: &Value) -> &str {
    v.as_str().unwrap_or("")
}

fn strs(v: &Value) -> Vec<String> {
    v.as_array().into_iter().flatten().map(|x| s(x).to_string()).collect()
}

fn num(v: &Value) -> usize {
    v.as_u64().unwrap_or(0) as usize
}

/// A copy of `base` with plan_fields added (required: right before `story` when there is one, else at the end).
/// Twin: python schema.
pub fn schema(base: &Value) -> Value {
    let mut out = base.clone();
    let mut req = strs(&base["required"]);
    let add: Vec<String> = strs(&d()["plan_order"]).into_iter().filter(|k| !req.contains(k)).collect();
    let at = req.iter().position(|k| k == "story").unwrap_or(req.len());
    req.splice(at..at, add);
    out["required"] = json!(req);
    for k in strs(&d()["plan_order"]) {
        out["properties"][&k] = d()["plan_fields"][&k].clone();
    }
    out
}

/// Turn tags ([T0042]) dropped, whitespace collapsed, trailing separators trimmed. Twin: python _clean.
fn clean(t: &str) -> String {
    let c: Vec<char> = t.chars().collect();
    let (mut out, mut i) = (String::new(), 0);
    while i < c.len() {
        if c[i] == '[' && c.get(i + 1) == Some(&'T') {
            let mut j = i + 2;
            while j < c.len() && c[j].is_ascii_digit() { j += 1; }
            if j > i + 2 && c.get(j) == Some(&']') {
                i = j + 1;
                continue;
            }
        }
        out.push(c[i]);
        i += 1;
    }
    out.split_whitespace().collect::<Vec<_>>().join(" ").trim_matches(|ch| " ;,".contains(ch)).to_string()
}

fn cap(t: &str, n: usize) -> String {
    if t.chars().count() <= n { t.to_string() } else { format!("{}…", t.chars().take(n).collect::<String>().trim_end()) }
}

fn cells(line: &str) -> Vec<String> {
    line.trim().trim_matches('|').split('|').map(|c| c.trim().to_string()).collect()
}

/// The first '| key | value |' row or 'key: value' line. Twin: python _value.
fn value(text: &str, key: &str) -> String {
    for ln in text.split('\n') {
        let t = ln.trim();
        if t.starts_with('|') {
            let c = cells(t);
            if c.len() >= 2 && c[0].to_lowercase() == key {
                let v = clean(&c[1]);
                if !v.is_empty() { return v; }
            }
        } else {
            let t = t.trim_start_matches(|ch| "-* ".contains(ch)).replace("**", "");
            if t.to_lowercase().starts_with(&format!("{key}:")) {
                let v = clean(t.get(key.len() + 1..).unwrap_or(""));
                if !v.is_empty() { return v; }
            }
        }
    }
    String::new()
}

/// The NPC's latest RELATIONSHIPS row toward the hero: its filled feeling columns. Twin: python _toward_hero.
fn toward_hero(nid: &str, rels: &str) -> String {
    let v = &d()["voice"];
    let (idc, hero) = (strs(&v["id_cols"]), strs(&v["hero"]));
    let (mut head, mut got): (Option<Vec<String>>, String) = (None, String::new());
    for ln in rels.split('\n') {
        if !ln.trim().starts_with('|') { continue; }
        let raw = cells(ln);
        let c: Vec<String> = raw.iter().map(|x| x.to_lowercase()).collect();
        if c.iter().any(|x| idc.contains(x)) {
            head = Some(c);
            continue;
        }
        let Some(h) = &head else { continue };
        if c.iter().all(|x| x.chars().all(|ch| "-: ".contains(ch))) { continue; }
        let row: Vec<(&String, &String)> = h.iter().zip(raw.iter()).collect();
        let get = |k: &str| row.iter().find(|(a, _)| a.as_str() == k).map(|(_, b)| b.to_lowercase());
        let ids: Vec<String> = idc.iter().filter(|k| k.as_str() != "turn").map(|k| get(k).unwrap_or_default()).collect();
        let src = get("source").or_else(|| get("from")).or_else(|| get("a")).unwrap_or_default();
        if (nid.is_empty() || src == nid) && ids.iter().any(|x| hero.contains(x)) {
            got = row.iter().filter(|(k, b)| !idc.contains(k) && !clean(b).is_empty())
                .map(|(k, b)| format!("{k} {}", clean(b))).collect::<Vec<_>>().join(", ");
        }
    }
    got
}

/// One VOICE line from stored NPC data ("" = nothing known). Twin: python voice_card.
pub fn voice_card(card: &str, rels: &str, agenda: &str, nid: &str) -> String {
    let v = &d()["voice"];
    let text = format!("{agenda}\n{card}");
    let pc = num(&v["part_cap"]);
    let cue = crate::social::crew::type_cue(card); // distinct-npcs.md: the personality type + its voice cue first
    let mut parts = if cue.is_empty() { Vec::new() } else { vec![format!("type: {cue}")] };
    for p in v["parts"].as_array().into_iter().flatten() {
        if let Some(x) = strs(&p[1]).iter().map(|k| value(&text, k)).find(|x| !x.is_empty()) {
            parts.push(format!("{}: {}", s(&p[0]), cap(&x, pc)));
        }
    }
    let th = toward_hero(nid, rels);
    if !th.is_empty() {
        parts.push(format!("toward the hero: {}", cap(&th, pc)));
    }
    if parts.is_empty() { String::new() } else { cap(&format!("VOICE: {}", parts.join("; ")), num(&v["cap"])) }
}

/// The card with its VOICE line first. Twin: python voiced.
pub fn voiced(card: &str, rels: &str, agenda: &str, nid: &str) -> String {
    let v = voice_card(card, rels, agenda, nid);
    if v.is_empty() { card.to_string() } else { format!("{v}\n{card}") }
}

/// '- Name (id)' per present NPC (+ ': VOICE ...' from the card's first line). Inputs: (id, name, card).
pub fn cast_lines(inputs: &[(String, String, String)], voices: bool) -> String {
    inputs.iter().map(|(id, name, card)| {
        let first = card.split('\n').next().unwrap_or("");
        let tail = match first.strip_prefix("VOICE: ") { Some(t) if voices => format!(": {t}"), _ => String::new() };
        format!("- {name} ({id}){tail}")
    }).collect::<Vec<_>>().join("\n")
}

pub fn director_text(inputs: &[(String, String, String)], voices: bool) -> String {
    let c = cast_lines(inputs, voices);
    crate::core::pipeline::fill(s(&d()["director"]), &[("cast", if c.is_empty() { s(&d()["no_cast"]) } else { &c })])
}

pub fn scene_text(inputs: &[(String, String, String)], voices: bool) -> String {
    let lines = if voices { cast_lines(inputs, true) } else { String::new() };
    let vs = if !lines.is_empty() && lines.contains(": ") { format!("\n{}\n{lines}", s(&d()["voices_head"])) } else { String::new() };
    let cl = strs(&d()["cliches"]).iter().take(num(&d()["cliche_hint"])).map(|c| format!("\"{c}\"")).collect::<Vec<_>>().join(", ");
    crate::core::pipeline::fill(s(&d()["scene"]), &[("cliches", &cl), ("voices", &vs)])
}

fn ws(v: &Value) -> String {
    v.as_str().map(|t| t.split_whitespace().collect::<Vec<_>>().join(" ")).unwrap_or_default()
}

fn list(v: &Value, n: usize, dflt: &[String]) -> Vec<String> {
    let mut got: Vec<String> = v.as_array().into_iter().flatten().map(ws).filter(|x| !x.is_empty()).take(n).collect();
    got.extend(dflt.iter().skip(got.len()).take(n.saturating_sub(got.len())).cloned());
    got
}

/// The reply's expressive fields for the present cast [(id, name)], every blank one defaulted -> (fields, notes).
/// Twin: python fill.
pub fn fill(v: &Value, cast: &[(String, String)]) -> (Value, Vec<String>) {
    let dflt = &d()["defaults"];
    let mut notes = Vec::new();
    let raw: Vec<&Value> = v["feelings"].as_array().into_iter().flatten().filter(|x| x.is_object()).collect();
    let mut feelings = Vec::new();
    for (nid, name) in cast {
        let bare = nid.split_once(':').map_or(nid.as_str(), |(_, r)| r).to_lowercase(); // small models drop "npc:"
        let hit = raw.iter().find(|x| { let n = ws(&x["npc"]).to_lowercase(); n == nid.to_lowercase() || n == name.to_lowercase() || n == bare });
        if hit.is_none() { notes.push(format!("feelings.{nid}: default")); }
        let mut e = serde_json::Map::new();
        e.insert("npc".into(), json!(nid));
        for k in strs(&d()["feeling_keys"]) {
            let got = hit.map(|h| ws(&h[&k])).unwrap_or_default();
            if hit.is_some() && got.is_empty() { notes.push(format!("feelings.{nid}.{k}: default")); }
            e.insert(k.clone(), json!(if got.is_empty() { s(&dflt[&k]).to_string() } else { got }));
        }
        feelings.push(Value::Object(e));
    }
    let hook = ws(&v["hook"]);
    if hook.is_empty() { notes.push("hook: default".into()); }
    let mut out = json!({"feelings": feelings, "hook": if hook.is_empty() { s(&dflt["hook"]).to_string() } else { hook }});
    for (k, n) in [("sensory", 3), ("choices", 2)] {
        let got = list(&v[k], n, &strs(&dflt[k]));
        if got != list(&v[k], n, &[]) { notes.push(format!("{k}: default")); }
        out[k] = json!(got);
    }
    (out, notes)
}

/// The style tone from CAMPAIGN.md's tone, then genre words; else the default. Twin: python tone.
pub fn tone(campaign: &str) -> String {
    let st = &d()["style"];
    for key in ["tone", "genre"] {
        let low = value(campaign, key).to_lowercase();
        let words: Vec<&str> = low.split(|c: char| !c.is_ascii_lowercase()).filter(|w| !w.is_empty()).collect();
        for t in st["tones"].as_array().into_iter().flatten() {
            if strs(&t[1]).iter().any(|k| words.contains(&k.as_str())) {
                return s(&t[0]).to_string();
            }
        }
    }
    s(&st["default"]).to_string()
}

/// The style-example slot for the shared prefix ("" while the file and the default's are placeholders).
/// files: tone -> text (None = the shipped prompts); cap: None = expressive.json's. Twin: python style.
pub fn style_with(campaign: &str, files: Option<&Value>, cap_n: Option<usize>) -> String {
    let st = &d()["style"];
    let files = files.unwrap_or(&st["files"]);
    for name in [tone(campaign), s(&st["default"]).to_string()] {
        let text = s(&files[&name]).trim();
        if !text.is_empty() && !text.to_lowercase().starts_with(s(&st["placeholder"])) {
            return format!("\n\n{}\n{}", s(&st["head"]), cap(text, cap_n.unwrap_or(num(&st["cap"]))));
        }
    }
    String::new()
}

pub fn style(campaign: &str) -> String {
    style_with(campaign, None, None)
}

/// Stock phrases found + dialogue marks that are not straight double quotes (metrics only). Twin: python check.
pub fn check(scene: &str) -> Value {
    let low = scene.to_lowercase();
    let bad = scene.matches('\u{201c}').count() + scene.matches('\u{201d}').count()
        + scene.split('\n').filter(|l| { let t = l.trim_start(); t.starts_with('\u{2014}') || t.starts_with('\u{2013}') }).count();
    json!({"cliches": strs(&d()["cliches"]).into_iter().filter(|c| low.contains(c.as_str())).collect::<Vec<_>>(), "dialogue": bad})
}

/// The metrics entry: check(scene) + the fill notes (first 20).
pub fn report(scene: &str, notes: &[String]) -> Value {
    let mut r = check(scene);
    r["filled"] = json!(notes.iter().take(20).collect::<Vec<_>>());
    r
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn vectors() {
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/expressive_vectors.json")).unwrap();
        let (c, w) = (&v["cases"], &v["want"]);
        let check_k = |k: &str, got: Value| assert_eq!(got, w[k], "{k}");
        let arr = |k: &str| c[k].as_array().unwrap().clone();
        check_k("voice", json!(arr("voice").iter().map(|a| voice_card(s(&a[0]), s(&a[1]), s(&a[2]), s(&a[3]))).collect::<Vec<_>>()));
        check_k("voiced", json!(arr("voice").iter().map(|a| voiced(s(&a[0]), s(&a[1]), s(&a[2]), s(&a[3]))).collect::<Vec<_>>()));
        check_k("schema", json!(arr("schema").iter().map(schema).collect::<Vec<_>>()));
        let ins: Vec<(String, String, String)> = arr("inputs").iter().map(|i| (s(&i["id"]).into(), s(&i["name"]).into(), s(&i["card"]).into())).collect();
        check_k("cast_lines", json!([cast_lines(&ins, true), cast_lines(&ins, false), cast_lines(&[], true)]));
        check_k("director", json!([director_text(&ins, true), director_text(&ins, false), director_text(&[], true)]));
        check_k("scene", json!([scene_text(&ins, true), scene_text(&ins, false), scene_text(&[], true)]));
        let cast: Vec<(String, String)> = arr("cast").iter().map(|x| (s(&x[0]).into(), s(&x[1]).into())).collect();
        check_k("fill", json!(arr("fill").iter().map(|x| { let (f, n) = fill(x, &cast); json!([f, n]) }).collect::<Vec<_>>()));
        check_k("tone", json!(arr("tone").iter().map(|t| tone(s(t))).collect::<Vec<_>>()));
        let sc = c["style_cap"].as_u64().map(|n| n as usize);
        check_k("style", json!(arr("style").iter().map(|x| style_with(s(&x[0]), Some(&x[1]), sc)).collect::<Vec<_>>()));
        check_k("style_shipped", json!(style("| tone | grim |")));
        check_k("check", json!(arr("check").iter().map(|t| check(s(t))).collect::<Vec<_>>()));
        let (f, _) = fill(&json!({"feelings": [{"npc": "nella-saye", "feeling": "anxious"}]}), &[("npc:nella-saye".into(), "Nella".into())]);
        assert_eq!(f["feelings"][0]["feeling"], json!("anxious"), "the id without its npc: prefix matches");
        let req = strs(&schema(crate::ai::lowend::schema())["required"]);
        assert_eq!(req.iter().position(|k| k == "choices").unwrap() + 1, req.iter().position(|k| k == "story").unwrap());
    }
}
