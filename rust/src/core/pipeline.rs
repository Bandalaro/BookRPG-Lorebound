//! Stage 4A of app-driven turns (docs/features/app-driven-turns.md): the pure pieces of the three-role turn
//! pipeline PLAN -> (app dice) -> NARRATE -> BOOKKEEP. No network, no engine. Twin: python/rpgtui/core/pipeline.py
//! (the reference) — same prompts, schema and role->rules-parts map from the shared pipeline.json.
use serde_json::{json, Value};

const DATA: &str = include_str!("../../../python/rpgtui/data/pipeline.json");

pub fn data() -> Value {
    crate::ai::prompts::resolve_tree(serde_json::from_str(DATA).expect("pipeline.json parses"))
}

/// Rules parts for Sandbox.rules(), in order.
pub fn parts(role: &str) -> Vec<String> {
    data()["roles"][role]["parts"].as_array().map_or(vec![], |a| a.iter().filter_map(|p| p.as_str().map(str::to_string)).collect())
}

/// {name} -> values[name] in ONE pass (substituted text is never re-scanned); unknown names stay.
pub fn fill(template: &str, values: &[(&str, &str)]) -> String {
    let mut out = String::with_capacity(template.len());
    let mut rest = template;
    while let Some(i) = rest.find('{') {
        out.push_str(&rest[..i]);
        let tail = &rest[i + 1..];
        let name_len = tail.find(|c: char| !(c.is_alphanumeric() || c == '_')).unwrap_or(tail.len());
        let name = &tail[..name_len];
        match values.iter().find(|(k, _)| *k == name) {
            Some((_, v)) if name_len > 0 && tail[name_len..].starts_with('}') => {
                out.push_str(v);
                rest = &tail[name_len + 1..];
            }
            _ => {
                out.push('{');
                rest = tail;
            }
        }
    }
    out.push_str(rest);
    out
}

/// [system, user] chat messages for one role ("plan" | "narrate" | "bookkeep"). rng: the RNG note BOOKKEEP saves
/// (rng_note); the other roles ignore it.
#[allow(clippy::too_many_arguments)]
pub fn build_messages(role: &str, rules: &str, player: &str, memory: &str, plan: &Value, outcomes: &[Value], scene: &str, rng: &str) -> Vec<Value> {
    let p = data();
    let t = &p["templates"][role];
    let schema = p["plan_schema"].to_string();
    let plan = if plan.is_object() { plan.to_string() } else { "{}".to_string() };
    let outs = outcomes_text(outcomes);
    let v = [
        ("rules", rules), ("schema", schema.as_str()), ("formatting", p["formatting"].as_str().unwrap_or("")), ("player", player),
        ("memory", memory), ("plan", plan.as_str()), ("outcomes", outs.as_str()), ("scene", scene), ("rng", rng),
    ];
    vec![
        json!({"role": "system", "content": fill(t["system"].as_str().unwrap_or(""), &v)}),
        json!({"role": "user", "content": fill(t["user"].as_str().unwrap_or(""), &v)}),
    ]
}

// ------------------------------------------------------------------ plan parse + validate
/// "" when v matches schema s (subset: type/enum/required/properties/items). Extra keys ignored.
fn validate(v: &Value, s: &Value, path: &str) -> String {
    let ty = s["type"].as_str().unwrap_or("");
    match ty {
        "object" => {
            let Some(o) = v.as_object() else { return format!("{path}: expected object") };
            for k in s["required"].as_array().into_iter().flatten().filter_map(Value::as_str) {
                let Some(x) = o.get(k) else { return format!("{path}.{k}: missing") };
                let e = validate(x, &s["properties"][k], &format!("{path}.{k}"));
                if !e.is_empty() {
                    return e;
                }
            }
            String::new()
        }
        "array" => {
            let Some(a) = v.as_array() else { return format!("{path}: expected array") };
            for (i, x) in a.iter().enumerate() {
                let e = validate(x, &s["items"], &format!("{path}[{i}]"));
                if !e.is_empty() {
                    return e;
                }
            }
            String::new()
        }
        _ => {
            let ok = match ty {
                "string" => v.is_string(),
                "boolean" => v.is_boolean(),
                "integer" => v.is_i64() || v.is_u64(),
                _ => false,
            };
            if !ok {
                return format!("{path}: expected {ty}");
            }
            if let Some(en) = s["enum"].as_array() {
                if !en.contains(v) {
                    let names: Vec<&str> = en.iter().filter_map(Value::as_str).collect();
                    return format!("{path}: must be one of {}", names.join(", "));
                }
            }
            String::new()
        }
    }
}

/// The balanced {...} starting at byte i (string-aware), or None if it never closes.
fn object_at(t: &str, i: usize) -> Option<&str> {
    let (mut depth, mut in_str, mut esc) = (0i32, false, false);
    for (j, c) in t.bytes().enumerate().skip(i) {
        if in_str {
            if esc {
                esc = false;
            } else if c == b'\\' {
                esc = true;
            } else if c == b'"' {
                in_str = false;
            }
        } else if c == b'"' {
            in_str = true;
        } else if c == b'{' {
            depth += 1;
        } else if c == b'}' {
            depth -= 1;
            if depth == 0 {
                return Some(&t[i..=j]);
            }
        }
    }
    None
}

/// A missing check target = standard difficulty; an unreadable knowledge class = gm-secret (the safe side: never shown
/// to the player, never handed to the hero), never the enum's first value (player-visible). Twin: python DEFAULTS.
fn default_by_name(name: &str) -> Option<Value> {
    Some(match name { "target" => json!(10), "mode" => json!("PLAY"), "firewall" => json!("ok"), "class" => json!("gm-secret"),
                      "action_kind" => json!("other"), "check" => json!(-1), "use" => json!(true), _ => return None }) // other: a plan without a kind still costs time
}

/// Lenient repair toward the schema, so one missing or mistyped field does not cost the whole plan: missing required
/// keys get a default (by name, else "" / [] / 0 / false / the first enum value), digit strings become integers, a bad
/// enum value becomes its case-insensitive match or the default, a single object where an array belongs becomes a
/// one-item array. Every change is noted ("plan.checks[0].target: default"). Twin: python coerce.
pub(crate) fn coerce(v: Value, s: &Value, path: &str, notes: &mut Vec<String>) -> Value {
    let ty = s["type"].as_str().unwrap_or("");
    let name = path.rsplit('.').next().unwrap_or(path);
    let mut note = |what: &str| notes.push(format!("{path}: {what}"));
    match ty {
        "object" => {
            let mut out = match v {
                Value::Object(o) => o,
                _ => { note("replaced"); Default::default() }
            };
            for k in s["required"].as_array().into_iter().flatten().filter_map(Value::as_str) {
                let sub = &s["properties"][k];
                let x = match out.remove(k) {
                    Some(x) => x,
                    None => { notes.push(format!("{path}.{k}: default")); default_for(sub, k) }
                };
                out.insert(k.to_string(), coerce(x, sub, &format!("{path}.{k}"), notes));
            }
            Value::Object(out)
        }
        "array" => {
            let v = if v.is_object() { note("wrapped"); json!([v]) } else { v };
            let Value::Array(a) = v else { note("replaced"); return json!([]) };
            Value::Array(a.into_iter().enumerate().map(|(i, x)| coerce(x, &s["items"], &format!("{path}[{i}]"), notes)).collect())
        }
        "integer" => {
            if v.is_i64() || v.is_u64() { return v; }
            let f = match &v {
                Value::Number(n) => n.as_f64(),
                Value::String(t) => t.trim().trim_start_matches('+').parse::<f64>().ok(),
                _ => None,
            };
            match f.filter(|f| f.is_finite()) {
                Some(f) => { note("integer"); json!(f.trunc() as i64) }
                None => { note("default"); default_for(s, name) }
            }
        }
        "boolean" => {
            if v.is_boolean() { return v; }
            note("boolean");
            json!(["true", "yes", "1"].contains(&crate::core::records::py_str(&(&v).into()).trim().to_lowercase().as_str()))
        }
        _ => {
            let v = match v {
                Value::String(t) => t,
                other => {
                    note("string");
                    match &other {
                        Value::Null => String::new(),
                        Value::Object(_) | Value::Array(_) => crate::core::records::py_dumps(&(&other).into()),
                        _ => crate::core::records::py_str(&(&other).into()),
                    }
                }
            };
            match s["enum"].as_array() {
                Some(en) if !en.iter().any(|e| e.as_str() == Some(v.as_str())) => {
                    note("enum");
                    let want = crate::core::records::ascii_text(&v).trim().to_lowercase(); // GM typography -> ASCII (python)
                    en.iter().find(|e| e.as_str().is_some_and(|e| e.to_lowercase() == want)).cloned().unwrap_or_else(|| default_for(s, name))
                }
                _ => json!(v),
            }
        }
    }
}

/// The value a missing / unreadable field gets. Twin: python _default.
fn default_for(s: &Value, name: &str) -> Value {
    let ty = s["type"].as_str().unwrap_or("");
    let en = s["enum"].as_array();
    if let Some(d) = default_by_name(name) {
        if ty != "string" || en.is_none_or(|e| e.contains(&d)) { return d; }
    }
    if let Some(first) = en.and_then(|e| e.first()) { return first.clone(); }
    match ty {
        "object" => coerce(json!({}), s, name, &mut Vec::new()),
        "array" => json!([]),
        "integer" => json!(0),
        "boolean" => json!(false),
        _ => json!(""),
    }
}

/// The first {...} in the reply that parses as JSON, repaired toward the plan schema (`coerce`; what it changed is
/// appended to `notes`). Code fences and prose around it are skipped; a <think> block is dropped first. Only no JSON,
/// invalid JSON or unclosed JSON is an error now. Twin: python parse_plan.
pub fn parse_plan(text: &str, notes: &mut Vec<String>) -> Result<Value, String> {
    let t = match text.rfind("</think>") {
        Some(k) => &text[k + "</think>".len()..],
        None => text,
    };
    let schema = data()["plan_schema"].clone();
    let mut first_err = String::new();
    // ponytail: tries each '{' in turn (quadratic on brace-heavy junk); replies are a few KB, fine.
    for (i, _) in t.match_indices('{') {
        let Some(obj) = object_at(t, i) else {
            if first_err.is_empty() {
                first_err = "unclosed JSON object".into();
            }
            continue;
        };
        match serde_json::from_str::<Value>(obj) {
            Ok(plan) if !plan.is_object() => {
                if first_err.is_empty() {
                    first_err = "the JSON is not an object".into();
                }
            }
            Ok(plan) => {
                let plan = coerce(plan, &schema, "plan", notes);
                let e = validate(&plan, &schema, "plan");
                return if e.is_empty() { Ok(plan) } else { Err(e) };
            }
            Err(e) => {
                if first_err.is_empty() {
                    first_err = format!("invalid JSON: {e}");
                }
            }
        }
    }
    Err(if first_err.is_empty() { "no JSON object found".into() } else { first_err })
}

pub fn repair_prompt(bad_text: &str, error: &str) -> String {
    let p = data();
    let n = p["repair_bad_chars"].as_u64().unwrap_or(2000) as usize;
    let bad: String = bad_text.chars().take(n).collect();
    fill(p["repair"].as_str().unwrap_or(""), &[("error", error), ("bad", &bad)])
}

/// token-cuts.md cut 6: the request carries the schema as structured output (Ollama format, OpenAI response_format,
/// Bedrock forced tool), so its copy in the prompt text becomes one short line. Twin: python schema_once.
pub fn schema_once(msgs: &[Value], schema: &Value) -> Vec<Value> {
    let (s, note) = (schema.to_string(), data()["schema_attached"].as_str().unwrap_or("").to_string());
    msgs.iter().map(|m| match m["content"].as_str() {
        Some(c) => { let mut m = m.clone(); m["content"] = json!(c.replace(&s, &note)); m }
        None => m.clone(),
    }).collect()
}

/// Structured-output payload: "ollama" -> the `format` value; "openai" -> `response_format`; else None
/// (Anthropic / Bedrock: parse + one repair retry).
/// schema: another JSON schema + its name (the crew's agents); None = the plan schema.
pub fn schema_for(server: &str, schema: Option<(&str, &Value)>) -> Option<Value> {
    let (name, s) = schema.map_or(("turn_plan", data()["plan_schema"].clone()), |(n, s)| (n, s.clone()));
    match server {
        "ollama" => Some(s),
        "openai" => Some(json!({"type": "json_schema", "json_schema": {"name": name, "strict": true, "schema": s}})),
        _ => None,
    }
}

// ------------------------------------------------------------------ dice (app-side resolution)
// The skill's own engine RNG (skills/rpg-engine/engine/lib/prng.mjs, "mirrors the real engine's prng.ts";
// resolution §1: "its Mulberry32 stream replaces the ledger"): Mulberry32 over the seed, one draw per die,
// die = 1 + floor(u * sides); rng_cursor = draws so far. Integer-only so Python and Rust agree.

/// prng.mjs seedFrom: FNV-1a over UTF-16 code units (JS charCodeAt).
pub fn seed_from(text: &str) -> u32 {
    text.encode_utf16().fold(2166136261u32, |h, u| (h ^ u as u32).wrapping_mul(16777619))
}

pub struct Mulberry32(u32);

impl Mulberry32 {
    pub fn new(seed: u32, cursor: u32) -> Self {
        let mut r = Mulberry32(seed);
        for _ in 0..cursor {
            r.next_u32();
        }
        r
    }
    pub fn next_u32(&mut self) -> u32 {
        self.0 = self.0.wrapping_add(0x6D2B79F5);
        let a = self.0;
        let mut t = (a ^ (a >> 15)).wrapping_mul(a | 1);
        t = t.wrapping_add((t ^ (t >> 7)).wrapping_mul(t | 61)) ^ t;
        t ^ (t >> 14)
    }
    pub fn d6(&mut self) -> i64 {
        ((self.next_u32() as u64 * 6) >> 32) as i64 + 1
    }
}

/// resolution §3 Degrees of success (= engine lib/resolution.mjs degreeOf). "catastrophic" is
/// profile-permitted only, so the app never assigns it.
pub fn degree(margin: i64) -> &'static str {
    if margin >= 5 {
        "exceptional success"
    } else if margin >= 0 {
        "full success"
    } else if margin >= -3 {
        "partial success" // success-at-cost when the fiction supports it
    } else {
        "failure" // failure with consequence
    }
}

/// resolution §2: SITUATIONAL is bounded to ±3 total.
fn clamp3(n: i64) -> i64 {
    n.clamp(-3, 3)
}

/// resolution §2 the check: RESULT = 2d6 + CAPABILITY + SITUATIONAL vs T, margin = RESULT - T.
/// §8 opposed (opposed_by set): both sides roll 2d6 + cap + sit, the higher total wins, the margin sets
/// severity, a tie is a complication. Dice in plan order: actor 2d6, then opponent 2d6.
/// Call only on a plan that passed parse_plan (fields present and typed).
pub fn roll_checks(plan: &Value, seed: u32, cursor: u32) -> Vec<Value> {
    let mut rng = Mulberry32::new(seed, cursor);
    let mut out = vec![];
    for c in plan["checks"].as_array().into_iter().flatten() {
        let i = |k: &str| c[k].as_i64().unwrap_or(0);
        let s = |k: &str| c[k].as_str().unwrap_or("").to_string();
        let dice = [rng.d6(), rng.d6()];
        let sit = clamp3(i("situational"));
        let total = dice[0] + dice[1] + i("capability") + sit;
        let mut o = json!({"actor": s("actor"), "action": s("action"), "stakes": s("stakes"), "dice": dice,
            "capability": i("capability"), "situational": sit, "target": i("target"), "total": total,
            "opposed_by": s("opposed_by"), "opp_dice": [], "opp_total": 0});
        let margin;
        let deg;
        if !s("opposed_by").is_empty() {
            let od = [rng.d6(), rng.d6()];
            let osit = clamp3(i("opp_situational"));
            let ot = od[0] + od[1] + i("opp_capability") + osit;
            o["opp_dice"] = json!(od);
            o["opp_capability"] = json!(i("opp_capability"));
            o["opp_situational"] = json!(osit);
            o["opp_total"] = json!(ot);
            margin = total - ot;
            deg = if margin == 0 { "complication" } else { degree(margin) };
        } else {
            margin = total - i("target");
            deg = degree(margin);
        }
        o["margin"] = json!(margin);
        o["degree"] = json!(deg);
        out.push(o);
    }
    out
}

/// The WRAPPER FORMATTING roll line: total and outcome only, never the formula.
pub fn dice_line(o: &Value) -> String {
    let d = o["degree"].as_str().unwrap_or("");
    let short = if d == "full success" { "success" } else { d };
    format!("[roll {} — {}]", o["total"].as_i64().unwrap_or(0), short)
}

/// test 1c: a roll line copied with its math from DICE -> the plain dice line; a math line with no [roll ...] part
/// becomes one from its total + degree (or goes). Twin: python pipeline.clean_rolls.
pub fn clean_rolls(text: &str) -> String {
    const DEGREES: [&str; 5] = ["exceptional success", "full success", "partial success", "failure", "success"];
    text.split('\n').map(|ln| {
        let low = ln.to_lowercase();
        if !(low.contains("2d6") && low.contains("capability") && low.contains("situational") && low.contains("total")) {
            return ln.to_string();
        }
        if let Some(i) = ln.find("[roll") {
            if let Some(j) = ln[i..].find(']') { return ln[i..i + j + 1].to_string(); }
        }
        let total = low.find("total ").and_then(|k| {
            let r = &low[k + 6..];
            let n: String = r.chars().enumerate().take_while(|(x, c)| c.is_ascii_digit() || (*x == 0 && *c == '-')).map(|(_, c)| c).collect();
            if n.chars().any(|c| c.is_ascii_digit()) { Some(n) } else { None }
        });
        match (total, DEGREES.iter().find(|d| low.contains(*d))) {
            (Some(t), Some(d)) => format!("[roll {t} — {}]", if *d == "full success" { "success" } else { d }),
            _ => String::new(),
        }
    }).collect::<Vec<_>>().join("\n")
}

fn klass(degree: &str) -> &'static str {
    let d = degree.to_lowercase();
    if d.contains("fail") { "fail" } else if d.contains("partial") || d.contains("complication") { "mixed" } else { "win" }
}

/// The app's dice rule the story: each `[roll N — x]` tag, in order, becomes the code roll's dice_line; tags past the
/// code rolls go; code rolls the story never tagged close it. -> (text, clash): clash = a tag whose outcome class
/// (win / mixed / fail) differed from the code roll. Twin: python pipeline.sync_rolls (its _ROLL regex, by hand).
pub fn sync_rolls(text: &str, outcomes: &[Value]) -> (String, bool) {
    let lines: Vec<String> = outcomes.iter().map(dice_line).collect();
    let (mut out, mut rest, mut used, mut clash) = (String::new(), text, 0usize, false);
    while let Some(i) = rest.find("[roll") {
        let after = &rest[i + 5..];
        // \s+ -?\d+ \s* [—–-]+ \s* ([^\]]*) \]
        let tag = (|| {
            let a = after.trim_start();
            if a.len() == after.len() { return None; }
            let a = a.strip_prefix('-').unwrap_or(a);
            let nd = a.bytes().take_while(u8::is_ascii_digit).count();
            if nd == 0 { return None; }
            let b = a[nd..].trim_start();
            let c = b.trim_start_matches(['—', '–', '-']);
            if c.len() == b.len() { return None; }
            let c = c.trim_start();
            c.find(']').map(|j| (c[..j].to_string(), rest.len() - c.len() + j + 1))
        })();
        match tag {
            None => { out.push_str(&rest[..i + 5]); rest = after; }
            Some((degree, end)) => {
                out.push_str(&rest[..i]);
                if used < lines.len() {
                    clash |= klass(&degree) != klass(outcomes[used]["degree"].as_str().unwrap_or(""));
                    out.push_str(&lines[used]);
                    used += 1;
                }
                rest = &rest[end..];
            }
        }
    }
    out.push_str(rest);
    if used < lines.len() { out = format!("{}\n\n{}", out.trim_end(), lines[used..].join("\n")); }
    while out.contains("\n\n\n") { out = out.replace("\n\n\n", "\n\n"); }
    (out.trim().to_string(), clash)
}

/// engine-fixes-2026-12-15.md (paid GUI round 1): the move asks what the hero remembers of their own past ("What exactly
/// did Fat Bao tell me ...?"): ends with ?, no quote mark, a question word first, a past word, a self word, no you / your
/// (a question put to someone in the scene). Word sets from pipeline.json recall. Twin: python pipeline.is_recall.
pub fn is_recall(mv: &str) -> bool {
    let (d, t) = (data(), mv.trim());
    let set = |k: &str| -> Vec<String> { d["recall"][k].as_array().into_iter().flatten().filter_map(|x| x.as_str().map(String::from)).collect() };
    let (starts, past, me, other) = (set("starts"), set("past"), set("self"), set("other"));
    let low = t.to_lowercase();
    let w: Vec<String> = low.split(|c: char| !(c.is_ascii_lowercase() || c.is_ascii_digit())).filter(|x| !x.is_empty()).map(String::from).collect();
    t.ends_with('?') && !set("quotes").iter().any(|q| t.contains(q.as_str()))
        && w.first().is_some_and(|f| starts.contains(f)) && w.iter().any(|x| past.contains(x))
        && w.iter().any(|x| me.contains(x)) && !w.iter().any(|x| other.contains(x))
}

/// The DICE section NARRATE / BOOKKEEP read.
/// Dice the app drew for these outcomes (rng_cursor advances by this).
pub fn drawn(outcomes: &[Value]) -> u32 {
    outcomes.iter().map(|o| (o["dice"].as_array().map_or(0, Vec::len) + o["opp_dice"].as_array().map_or(0, Vec::len)) as u32).sum()
}

pub fn rng_note(before: u32, outcomes: &[Value]) -> String {
    let n = drawn(outcomes);
    fill(data()["rng"].as_str().unwrap_or(""), &[("before", &before.to_string()), ("drawn", &n.to_string()), ("after", &(before + n).to_string())])
}

pub fn outcomes_text(outcomes: &[Value]) -> String {
    if outcomes.is_empty() {
        return data()["no_rolls"].as_str().unwrap_or("").to_string();
    }
    let mut lines = vec![];
    for o in outcomes {
        let n = |k: &str| o[k].as_i64().unwrap_or(0);
        let st = |k: &str| o[k].as_str().unwrap_or("").to_string();
        let d = |k: &str, j: usize| o[k][j].as_i64().unwrap_or(0);
        let vs = if st("opposed_by").is_empty() {
            format!("T{}", n("target"))
        } else {
            format!("{} {} (2d6 {}+{}, capability {}, situational {:+})", st("opposed_by"), n("opp_total"), d("opp_dice", 0), d("opp_dice", 1), n("opp_capability"), n("opp_situational"))
        };
        let mut line = format!(
            "{} {}: {} — 2d6 {}+{}, capability {}, situational {:+}, total {} vs {}, margin {:+}, {}.",
            dice_line(o), st("actor"), st("action"), d("dice", 0), d("dice", 1), n("capability"), n("situational"), n("total"), vs, n("margin"), st("degree")
        );
        if !st("stakes").is_empty() {
            line.push_str(&format!(" Stakes: {}", st("stakes")));
        }
        lines.push(line);
    }
    lines.join("\n")
}

#[cfg(test)]
mod tests {
    use super::*;
    use sha2::{Digest, Sha256};

    fn vectors() -> Value {
        serde_json::from_str(include_str!("../../../python/rpgtui/data/pipeline_vectors.json")).unwrap()
    }

    #[test]
    fn sync_rolls_twin() { // python pipeline.check has the same cases
        let win = vec![json!({"total": 13, "degree": "full success"})];
        assert_eq!(sync_rolls("A [roll 8 — failure]: b.\n[roll 8 — failure]", &win), ("A [roll 13 — success]: b.".into(), true));
        assert_eq!(sync_rolls("A.", &win), ("A.\n\n[roll 13 — success]".into(), false));
        assert_eq!(sync_rolls("A [roll 9 — success] b.", &[]), ("A  b.".into(), false));
    }

    #[test]
    fn is_recall_vectors() { // paid GUI round 1: the hero's own past is memory, never a roll
        for c in vectors()["is_recall"].as_array().unwrap() {
            assert_eq!(is_recall(c[0].as_str().unwrap()), c[1].as_bool().unwrap(), "{c}");
        }
    }

    #[test]
    fn clean_rolls_twin() { // python pipeline.check has the same case
        let leak = "a\n[roll 10 — partial success] @protagonist: haggle — 2d6 1+5, capability 3, situational +1, total 10 vs \
                    npc:fat-bao 11 (2d6 3+2, capability 4, situational +2), margin -1, partial success. Stakes: x\n\
                    @protagonist: sneak — 2d6 4+1, capability 6, situational +1, total 12 vs T11, margin +1, full success.\n\
                    2d6 capability, situational, total: no numbers\nShe has capability 3.";
        assert_eq!(clean_rolls(leak), "a\n[roll 10 — partial success]\n[roll 12 — success]\n\nShe has capability 3.");
    }

    #[test]
    fn pipeline_rng_matches_skill_engine() {
        let v = vectors();
        for c in v["mulberry32"].as_array().unwrap() {
            let mut r = Mulberry32::new(c["seed"].as_u64().unwrap() as u32, 0);
            let got: Vec<u64> = c["u32"].as_array().unwrap().iter().map(|_| r.next_u32() as u64).collect();
            let want: Vec<u64> = c["u32"].as_array().unwrap().iter().map(|x| x.as_u64().unwrap()).collect();
            assert_eq!(got, want);
        }
        for c in v["seed_from"].as_array().unwrap() {
            let seed = seed_from(c["text"].as_str().unwrap());
            assert_eq!(seed as u64, c["seed"].as_u64().unwrap());
            let mut r = Mulberry32::new(seed, 3);
            assert_eq!(json!([r.d6(), r.d6()]), c["roll42"]);
        }
    }

    #[test]
    fn pipeline_rolls_match_python() {
        let v = vectors();
        for c in v["rolls"].as_array().unwrap() {
            let got = roll_checks(&json!({"checks": c["checks"]}), c["seed"].as_u64().unwrap() as u32, c["cursor"].as_u64().unwrap() as u32);
            let exp = c["expect"].as_array().unwrap();
            assert_eq!(got.len(), exp.len());
            for (g, e) in got.iter().zip(exp) {
                for (k, val) in e.as_object().unwrap() {
                    assert_eq!(&g[k], val, "{} {k}", c["name"]);
                }
            }
            assert_eq!(outcomes_text(&got), c["text"].as_str().unwrap());
        }
        let plan = json!({"checks": v["rolls"][0]["checks"]});
        assert_eq!(roll_checks(&plan, 7, 0), roll_checks(&plan, 7, 0));
        let mut r = Mulberry32::new(7, 2);
        assert_eq!(roll_checks(&plan, 7, 2)[0]["dice"], json!([r.d6(), r.d6()]));
        let bands: Vec<&str> = [6, 5, 4, 0, -1, -3, -4].iter().map(|m| degree(*m)).collect();
        assert_eq!(bands, ["exceptional success", "exceptional success", "full success", "full success", "partial success", "partial success", "failure"]);
        assert_eq!((clamp3(9), clamp3(-5)), (3, -3));
        assert_eq!(dice_line(&json!({"total": 9, "degree": "full success"})), "[roll 9 — success]");
        assert_eq!(dice_line(&json!({"total": 4, "degree": "failure"})), "[roll 4 — failure]");
    }

    #[test]
    fn pipeline_parse_and_repair() {
        let v = vectors();
        let plan = &v["plan"];
        let good = plan.to_string();
        let pp = |t: &str| parse_plan(t, &mut Vec::new());
        assert_eq!(pp(&good).unwrap(), *plan);
        assert_eq!(pp(&format!("```json\n{good}\n```")).unwrap(), *plan);
        assert_eq!(pp(&format!("<think>maybe {{x}}</think>Here:\n{good}\nHope that helps {{ok}}.")).unwrap(), *plan);
        assert_eq!(pp(&format!("note {{not json}} then {good}")).unwrap(), *plan);
        assert_eq!(pp("no json here").unwrap_err(), "no JSON object found");
        assert_eq!(pp("{\"mode\": \"PLAY\", ").unwrap_err(), "unclosed JSON object");
        assert!(pp("{'mode': 'PLAY'}").unwrap_err().starts_with("invalid JSON"));
        // lenient: one bad field never costs the plan; every repair is noted (twin of python pipeline.check)
        let with = |k: &str, val: Value| { let mut p = plan.clone(); p[k] = val; p.to_string() };
        let mut notes = Vec::new();
        let p = parse_plan(&with("mode", json!("FIGHT")), &mut notes).unwrap();
        assert_eq!((p["mode"].as_str(), notes), (Some("PLAY"), vec!["plan.mode: enum".to_string()]));
        assert_eq!(pp(&with("mode", json!("dialogue"))).unwrap()["mode"], "DIALOGUE", "case-insensitive enum");
        let mut bad = plan.clone();
        bad["checks"][0]["target"] = json!("10");
        let mut notes = Vec::new();
        assert_eq!(parse_plan(&bad.to_string(), &mut notes).unwrap()["checks"][0]["target"], 10);
        assert_eq!(notes, ["plan.checks[0].target: integer"]);
        bad["checks"][0]["target"] = json!(true);
        assert_eq!(pp(&bad.to_string()).unwrap()["checks"][0]["target"], 10, "bool is not an integer: default T10");
        let mut bad = plan.clone();
        bad["scene"].as_object_mut().unwrap().remove("backdrop");
        bad["checks"][0].as_object_mut().unwrap().remove("target");
        let mut notes = Vec::new();
        let p = parse_plan(&bad.to_string(), &mut notes).unwrap();
        assert_eq!((p["scene"]["backdrop"].as_str(), p["checks"][0]["target"].as_i64()), (Some(""), Some(10)));
        assert_eq!(notes, ["plan.checks[0].target: default", "plan.scene.backdrop: default"]);
        let mut bad = plan.clone();
        bad["knowledge"] = json!([{"who": "npc:x", "learns": "the vault code", "class": "secret-ish", "channel": "overheard"}]);
        assert_eq!(pp(&bad.to_string()).unwrap()["knowledge"][0]["class"], "gm-secret", "unreadable class -> the safe side");
        bad["checks"] = bad["checks"][0].clone();
        assert!(pp(&bad.to_string()).unwrap()["checks"].is_array(), "a single object where an array belongs");
        let p = pp("{\"mode\": \"PLAY\"}").unwrap();
        assert!(p["firewall"] == "ok" && p["checks"] == json!([]) && p["scene"]["changed"] == false, "a bare plan is filled");
        assert!(pp(&with("extra", json!(1))).is_ok(), "extra keys tolerated");
        for c in v["parse"].as_array().unwrap() {
            let r = pp(c["text"].as_str().unwrap());
            assert_eq!(r.is_ok(), c["ok"].as_bool().unwrap(), "{c}");
            let err = r.err().unwrap_or_default();
            assert!(err.starts_with(c["err"].as_str().unwrap()), "{c} -> {err}");
        }
        let rp = repair_prompt(&"x".repeat(5000), "plan.mode: missing");
        assert!(rp.contains("(plan.mode: missing)") && rp.ends_with(&"x".repeat(2000)) && !rp.contains(&"x".repeat(2001)));
    }

    #[test]
    fn pipeline_prompts_match_python() {
        let v = vectors();
        let plan = &v["plan"];
        let outs = roll_checks(plan, 42, 0);
        for role in ["plan", "narrate", "bookkeep"] {
            let m = build_messages(role, "R", "go", "M", plan, &outs, "S", &rng_note(4, &outs));
            assert_eq!((m[0]["role"].as_str(), m[1]["role"].as_str()), (Some("system"), Some("user")));
            let joined = format!("{}\n{}", m[0]["content"].as_str().unwrap(), m[1]["content"].as_str().unwrap());
            let sha = hex::encode(Sha256::digest(joined.as_bytes()));
            assert_eq!(sha, v["prompt_sha"][role].as_str().unwrap(), "{role} prompt bytes differ from Python");
            let lit = build_messages(role, "RULES {player} BODY", "I pick the lock.", "", plan, &outs, "", "");
            assert!(lit[0]["content"].as_str().unwrap().contains("RULES {player} BODY"), "rules not re-scanned");
            assert!(lit[1]["content"].as_str().unwrap().contains("I pick the lock."));
        }
        let n = build_messages("narrate", "R", "", "", plan, &outs, "", "N0TE");
        assert!(!n[1]["content"].as_str().unwrap().contains("N0TE") && n[0]["content"].as_str().unwrap().contains(data()["formatting"].as_str().unwrap()));
        let note = rng_note(4, &outs);
        assert!(note.contains("was 4;") && note.contains(&format!("rng_cursor {} in STATE.md", 4 + drawn(&outs))));
        assert!(n[0]["content"].as_str().unwrap().contains("FULL CREATIVE BUDGET"));
        assert!(n[1]["content"].as_str().unwrap().contains(&dice_line(&outs[0])));
        let b = build_messages("bookkeep", "R", "", "", &Value::Null, &[], "The lock clicks.", &note);
        assert!(b[1]["content"].as_str().unwrap().contains(&note));
        assert!(b[0]["content"].as_str().unwrap().contains("@@SAVE"));
        assert!(b[1]["content"].as_str().unwrap().contains("(no rolls this turn)"));
        assert_eq!(parts("plan"), ["begin", "s0", "s1", "s2", "s3", "s4"]);
        assert_eq!(parts("narrate"), ["begin", "s0", "s3", "s5"]);
        assert_eq!(parts("bookkeep"), ["begin", "s0", "s4", "s6", "s7", "s8", "s9"]);
        assert_eq!(schema_for("ollama", None).unwrap(), data()["plan_schema"]);
        assert_eq!(schema_for("openai", None).unwrap()["json_schema"]["strict"], json!(true));
        assert!(schema_for("bedrock", None).is_none());
    }
}
