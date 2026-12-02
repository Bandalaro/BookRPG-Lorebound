//! Low-end mode, phase B (docs/features/low-end-phase-AB.md): the pure pieces. Twin: python rpgtui/ai/lowend.py;
//! presets, budgets, prompts and the single-call schema: python/rpgtui/data/lowend.json (+ prompts/lowend/).
//! Vectors: python/rpgtui/data/lowend_vectors.json (byte-identical prompt assembly in both apps).
use serde_json::{json, Value};
use std::collections::HashSet;
use std::sync::OnceLock;

pub fn d() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| crate::ai::prompts::resolve_tree(serde_json::from_str(include_str!("../../../python/rpgtui/data/lowend.json")).expect("lowend.json")))
}

pub fn schema() -> &'static Value {
    &d()["single_schema"]
}

pub const STORY: &str = "story";
const END_RULES: &str = "\n\n=== end rules ===";

/// A profile's budgets (chars; recall / cast = counts).
#[derive(Clone, Debug, PartialEq)]
pub struct Budget {
    pub rules: usize,
    pub campaign: usize,
    pub files: usize,
    pub scene_files: usize,
    pub facts: usize,
    pub menu: usize,
    pub recall: usize,
    pub last_scene: usize,
    pub card: usize,
    pub cast: usize,
}

impl Budget {
    fn of(v: &Value) -> Budget {
        let n = |k: &str| v[k].as_u64().unwrap_or(0) as usize;
        Budget { rules: n("rules"), campaign: n("campaign"), files: n("files"), scene_files: n("scene_files"), facts: n("facts"),
                 menu: n("menu"), recall: n("recall"), last_scene: n("last_scene"), card: n("card"), cast: n("cast") }
    }

    /// The FILES cap of a section ("files" | "scene_files").
    pub fn files_cap(&self, which: &str) -> usize {
        if which == "scene_files" { self.scene_files } else { self.files }
    }
}

/// A local profile: its preset (lowend.json profiles.<name>) + name + budget.
#[derive(Clone, Debug)]
#[allow(dead_code)]
pub struct Profile {
    pub name: String,
    pub p: Value,
    pub b: Budget,
}

impl Profile {
    pub fn num(&self, k: &str) -> u64 {
        self.p[k].as_u64().unwrap_or(0)
    }
    pub fn single(&self) -> bool {
        self.p["single_call"].as_bool().unwrap_or(false)
    }
}

/// The preset named by cfg.local_profile (case/space-insensitive); None when blank or unknown (today's behaviour).
/// Twin: python profile.
pub fn profile(name: &str) -> Option<Profile> {
    let name = name.trim().to_lowercase();
    let p = d()["profiles"].get(&name)?.clone();
    let b = Budget::of(&d()["budgets"][p["budget"].as_str().unwrap_or("")]);
    Some(Profile { name, p, b })
}

/// num_thread for a CPU preset: 'physical' = logical / 2 when there are 4+ (SMT assumed), else logical.
/// ponytail: the SMT guess; phase C's hardware probe (physical core count) replaces it. Twin: python threads.
pub fn threads(p: &Value, logical: Option<usize>) -> Option<u64> {
    if p["num_thread"].as_str() != Some("physical") {
        return None;
    }
    let n = logical.unwrap_or_else(|| std::thread::available_parallelism().map_or(1, |n| n.get())).max(1);
    Some(if n >= 4 { (n / 2).max(1) } else { n } as u64)
}

/// Ollama sampling options for a call kind (json | single | prose): the profile's own, else lowend.json's.
pub fn sampling(p: &Value, kind: &str) -> serde_json::Map<String, Value> {
    let s = if p["sampling"].is_object() { &p["sampling"] } else { &d()["sampling"] };
    s[kind].as_object().cloned().unwrap_or_default()
}

/// Relevance words: the index's word reader (looks::toks) over the texts, 4+ letters.
pub fn words(texts: &[&str]) -> HashSet<String> {
    crate::memory::ftsindex::looks::toks(&texts.join(" ")).into_iter().filter(|w| w.chars().count() >= 4).collect()
}

fn clen(s: &str) -> usize {
    s.chars().count()
}

/// Budget trim (cap in chars; 0 = no budget): everything when it fits; else the first `keep` chunks, then the others
/// by relevance (distinct `want` words in the chunk, most first; ties by position) while they still fit, each joined by
/// `sep` chars. Kept chunks stay in their original order. Twin: python pick.
pub fn pick(chunks: &[String], cap: usize, want: &HashSet<String>, keep: usize, sep: usize) -> Vec<String> {
    let n = chunks.len();
    let size = |idx: &[usize]| idx.iter().map(|&i| clen(&chunks[i])).sum::<usize>() + sep * idx.len().saturating_sub(1);
    let all: Vec<usize> = (0..n).collect();
    if cap == 0 || size(&all) <= cap {
        return chunks.to_vec();
    }
    let score: Vec<usize> = chunks.iter().map(|c| {
        if want.is_empty() { 0 } else { crate::memory::ftsindex::looks::toks(c).into_iter().collect::<HashSet<_>>().intersection(want).count() }
    }).collect();
    let k = keep.min(n);
    let mut chosen: Vec<usize> = (0..k).collect();
    let mut total = size(&chosen);
    let mut rest: Vec<usize> = (k..n).collect();
    rest.sort_by_key(|&i| (std::cmp::Reverse(score[i]), i));
    for i in rest {
        let add = clen(&chunks[i]) + if chosen.is_empty() { 0 } else { sep };
        if total + add <= cap {
            chosen.push(i);
            total += add;
        }
    }
    chosen.sort();
    chosen.into_iter().map(|i| chunks[i].clone()).collect()
}

pub fn pick_lines(text: &str, cap: usize, want: &HashSet<String>, keep: usize) -> String {
    if text.is_empty() { return String::new(); }
    let lines: Vec<String> = text.split('\n').map(str::to_string).collect();
    pick(&lines, cap, want, keep, 1).join("\n")
}

/// The shared prefix: rule sections (already in prefix_parts order) whole while they fit b.rules, the CAMPAIGN.md lines
/// that fit b.campaign (in order), the consequence dial. Nothing per-turn. Twin: python prefix.
pub fn prefix(sections: &[String], campaign: &str, dial: &str, rules_cap: usize, campaign_cap: usize) -> String {
    let secs: Vec<String> = sections.iter().filter(|s| !s.is_empty()).cloned().collect();
    let none = HashSet::new();
    let rules = pick(&secs, rules_cap, &none, 0, 2).join("\n\n");
    let c = campaign.replace("\r\n", "\n");
    let camp = if c.trim().is_empty() { String::new() } else {
        let lines: Vec<String> = c.trim().split('\n').map(str::to_string).collect();
        pick(&lines, campaign_cap, &none, 0, 1).join("\n")
    };
    let camp = if camp.is_empty() { d()["no_campaign"].as_str().unwrap_or("").to_string() } else { camp };
    let dial = if dial.is_empty() { String::new() } else { format!("\n\n{dial}") };
    crate::core::pipeline::fill(d()["prefix"].as_str().unwrap_or(""), &[("rules", &rules), ("campaign", &camp), ("dial", &dial)])
}

/// Drop every EMPTY '=== rules (...) ===' / '=== end rules ===' block. Twin: python strip_rules.
pub fn strip_rules(text: &str) -> String {
    let mut t = text.to_string();
    loop {
        let Some(e) = t.find(END_RULES) else { return t };
        let Some(s) = t[..e].rfind("=== rules") else { return t };
        if t[s..e].contains('\n') { return t; }
        t = format!("{}{}", t[..s].trim_end(), &t[e + END_RULES.len()..]);
    }
}

/// [system, user, ...rest] -> [system = the shared prefix, user = the role's own instructions + its user text, ...rest].
/// Twin: python shape.
pub fn shape(msgs: &[Value], pre: &str) -> Vec<Value> {
    if msgs.first().is_none_or(|m| m["role"] != "system") {
        return msgs.to_vec();
    }
    let role = strip_rules(msgs[0]["content"].as_str().unwrap_or("")).trim().to_string();
    let user = msgs.get(1).and_then(|m| m["content"].as_str()).unwrap_or("");
    let mut out = vec![json!({"role": "system", "content": pre}),
                       json!({"role": "user", "content": if user.is_empty() { role } else { format!("{role}\n\n{user}") }})];
    out.extend(msgs.iter().skip(2).cloned());
    out
}

// ---------------------------------------------------------------- the single call
/// Streamed structured reply in -> the decoded text of its top-level `story` string as it arrives. Twin: python SceneTap.
#[derive(Default)]
pub struct SceneTap {
    mode: u8, // 0 scan, 1 value, 2 done
    depth: i64,
    in_str: bool,
    esc: bool,
    cur: Option<String>,
    last: Option<String>,
    pending: bool,
    u: Option<String>,
    hi: Option<u32>,
    pub found: bool,
}

impl SceneTap {
    pub fn new() -> Self {
        Self::default()
    }

    fn cp(&mut self, cp: u32, out: &mut String) {
        if (0xD800..0xDC00).contains(&cp) {
            if self.hi.is_some() { out.push('\u{FFFD}'); }
            self.hi = Some(cp);
            return;
        }
        if (0xDC00..0xE000).contains(&cp) {
            match self.hi.take() {
                Some(h) => out.push(char::from_u32(0x10000 + ((h - 0xD800) << 10) + (cp - 0xDC00)).unwrap_or('\u{FFFD}')),
                None => out.push('\u{FFFD}'),
            }
            return;
        }
        if self.hi.take().is_some() { out.push('\u{FFFD}'); }
        out.push(char::from_u32(cp).unwrap_or('\u{FFFD}'));
    }

    pub fn feed(&mut self, text: &str) -> String {
        let mut out = String::new();
        for ch in text.chars() {
            if self.mode == 2 { break; }
            if self.mode == 1 {
                if let Some(u) = &mut self.u {
                    u.push(ch);
                    if u.chars().count() == 4 {
                        let h = self.u.take().unwrap_or_default();
                        let v = u32::from_str_radix(&h, 16).unwrap_or(0xFFFD);
                        self.cp(v, &mut out);
                    }
                    continue;
                }
                if self.esc {
                    self.esc = false;
                    if ch == 'u' { self.u = Some(String::new()); continue; }
                    let c = match ch { 'n' => '\n', 't' => '\t', 'r' => '\r', 'b' => '\u{8}', 'f' => '\u{c}', c => c };
                    self.cp(c as u32, &mut out);
                    continue;
                }
                if ch == '\\' {
                    self.esc = true;
                } else if ch == '"' {
                    if self.hi.take().is_some() { out.push('\u{FFFD}'); }
                    self.mode = 2;
                } else {
                    self.cp(ch as u32, &mut out);
                }
                continue;
            }
            if self.in_str {
                if self.esc {
                    self.esc = false;
                } else if ch == '\\' {
                    self.esc = true;
                } else if ch == '"' {
                    self.in_str = false;
                    self.last = self.cur.take();
                    continue;
                }
                if let Some(c) = &mut self.cur { c.push(ch); }
                continue;
            }
            match ch {
                '"' => {
                    if self.pending {
                        (self.mode, self.found, self.pending) = (1, true, false);
                        continue;
                    }
                    (self.in_str, self.cur, self.last) = (true, if self.depth == 1 { Some(String::new()) } else { None }, None);
                }
                '{' | '[' => { self.depth += 1; (self.pending, self.last) = (false, None); }
                '}' | ']' => { self.depth -= 1; (self.pending, self.last) = (false, None); }
                ':' => { self.pending = self.depth == 1 && self.last.as_deref() == Some(STORY); self.last = None; }
                c if !c.is_whitespace() => { (self.pending, self.last) = (false, None); }
                _ => {}
            }
        }
        out
    }
}

/// A cut-off JSON text closed. Twin: python close_json.
pub fn close_json(s: &str) -> String {
    let (mut stack, mut in_str, mut esc) = (Vec::new(), false, false);
    for c in s.chars() {
        if in_str {
            if esc { esc = false } else if c == '\\' { esc = true } else if c == '"' { in_str = false }
        } else if c == '"' {
            in_str = true;
        } else if c == '{' || c == '[' {
            stack.push(if c == '{' { '}' } else { ']' });
        } else if (c == '}' || c == ']') && !stack.is_empty() {
            stack.pop();
        }
    }
    let mut out = if esc { s[..s.len() - 1].to_string() } else { s.to_string() };
    if in_str { out.push('"'); }
    let mut out = out.trim_end().to_string();
    if out.ends_with(',') { out = out[..out.len() - 1].trim_end().to_string(); }
    if out.ends_with(':') { out.push_str("null"); }
    out.extend(stack.iter().rev());
    out
}

fn loads_obj(s: &str) -> Option<serde_json::Map<String, Value>> {
    match serde_json::Deserializer::from_str(s).into_iter::<Value>().next() {
        Some(Ok(Value::Object(o))) => Some(o),
        _ => None,
    }
}

/// (the reply's JSON object, where it starts (byte), how it was read: "" | "closed" | "cut"). Twin: python first_object.
pub fn first_object(text: &str) -> Option<(serde_json::Map<String, Value>, usize, &'static str)> {
    let base = text.rfind("</think>").map_or(0, |k| k + "</think>".len());
    let mut from = base;
    while let Some(off) = text[from..].find('{') {
        let i = from + off;
        let s = &text[i..];
        if let Some(v) = loads_obj(s) { return Some((v, i, "")); }
        if let Some(v) = loads_obj(&close_json(s)) { return Some((v, i, "closed")); }
        let mut cut = s;
        for _ in 0..64 {
            match cut.rfind(',') {
                Some(j) if j > 0 => {
                    cut = &cut[..j];
                    if let Some(v) = loads_obj(&close_json(cut)) { return Some((v, i, "cut")); }
                }
                _ => break,
            }
        }
        from = i + 1;
    }
    None
}

fn s_of(v: &Value) -> String {
    let t = match v {
        Value::String(s) => s.clone(),
        Value::Null | Value::Object(_) | Value::Array(_) => String::new(),
        Value::Bool(b) => if *b { "True".into() } else { "False".into() },
        other => crate::core::records::py_str(&other.into()),
    };
    t.split_whitespace().collect::<Vec<_>>().join(" ")
}

/// The single call's reply -> {plan, intents, changes, story, notes, json}. Twin: python parse_single.
pub fn parse_single(text: &str, ids: &[String]) -> Value {
    let mut notes: Vec<String> = Vec::new();
    let (v, at, how) = match first_object(text) {
        Some((v, at, how)) => {
            if !how.is_empty() { notes.push(format!("json: {how}")); }
            (v, Some(at), how)
        }
        None => {
            notes.push("story: no JSON (the whole reply is the story)".into());
            (serde_json::Map::new(), None, "none")
        }
    };
    let full = &crate::core::pipeline::data()["plan_schema"];
    let sc = schema();
    let keys: Vec<&str> = sc["required"].as_array().into_iter().flatten().filter_map(Value::as_str)
        .filter(|k| full["properties"].get(*k).is_some()).collect();
    let mut props = serde_json::Map::new();
    for k in &keys { props.insert(k.to_string(), sc["properties"][*k].clone()); }
    let sub = json!({"type": "object", "required": keys, "properties": props});
    let part: serde_json::Map<String, Value> = keys.iter().filter_map(|k| v.get(*k).map(|x| (k.to_string(), x.clone()))).collect();
    let plan = crate::core::pipeline::coerce(Value::Object(part), &sub, "plan", &mut notes);
    let plan = crate::core::pipeline::coerce(plan, full, "plan", &mut Vec::new());
    let story = match v.get(STORY) {
        Some(Value::String(s)) if !s.trim().is_empty() => s.clone(),
        _ => {
            let s = match at {
                Some(a) if a > 0 => text[..a].trim().to_string(),
                Some(_) => String::new(),
                None => text.trim().to_string(),
            };
            if !v.is_empty() { notes.push("plan.story: default".into()); }
            s
        }
    };
    let mut got: Vec<(String, Value)> = Vec::new();
    if let Some(Value::Array(a)) = v.get("npcs") {
        for x in a {
            let Value::Object(o) = x else { continue };
            let g = |k: &str| o.get(k).map_or(String::new(), s_of);
            let npc = g("npc").to_lowercase();
            let (wants, does, says, feels) = (g("wants"), g("does"), g("says"), g("feels"));
            if ids.contains(&npc) && !got.iter().any(|(n, _)| *n == npc) && !(does.is_empty() && wants.is_empty() && says.is_empty()) {
                got.push((npc.clone(), json!({"npc": npc, "wants": wants, "does": does, "says": says, "feels": feels,
                                              "toward_hero": "", "hides": "", "pronouns": ""})));
            }
        }
    }
    let intents: Vec<Value> = ids.iter().filter_map(|i| got.iter().find(|(n, _)| n == i).map(|(_, x)| x.clone())).collect();
    let changes: Vec<Value> = match v.get("changes") {
        Some(Value::Array(a)) => a.iter().filter(|c| c.is_object()).cloned().collect(),
        Some(_) => { notes.push("plan.changes: replaced".into()); vec![] }
        None => vec![],
    };
    json!({"plan": plan, "intents": intents, "changes": changes, "story": story, "notes": notes, "json": how})
}

/// The next n 2d6 pairs of the campaign's dice stream (the same draws roll_checks will make). Twin: python dice_offer.
pub fn dice_offer(seed: u32, cursor: u32, n: Option<usize>) -> String {
    let mut rng = crate::core::pipeline::Mulberry32::new(seed, cursor);
    let n = n.unwrap_or(d()["dice_pairs"].as_u64().unwrap_or(4) as usize);
    (0..n).map(|_| { let (a, b) = (rng.d6(), rng.d6()); format!("[{a}+{b}]") }).collect::<Vec<_>>().join(" ")
}

/// Strip, then cut at n chars with "…". Twin: python _cap.
pub fn cap(text: &str, n: usize) -> String {
    let t = text.trim();
    if clen(t) <= n { t.to_string() } else { format!("{}…", t.chars().take(n).collect::<String>().trim_end()) }
}

/// The single call's CAST: (id, name, card) of each NPC, card capped, at most `cast` NPCs. Twin: python cast_text.
pub fn cast_text(inputs: &[(String, String, String)], card: usize, cast: usize) -> String {
    let out: Vec<String> = inputs.iter().take(cast).map(|(id, name, c)| format!("--- {name} ({id}) ---\n{}", cap(c, card))).collect();
    if out.is_empty() { d()["no_cast"].as_str().unwrap_or("").to_string() } else { out.join("\n\n") }
}

/// The single call in legacy shape [system = the role's instructions, user = its data]. Twin: python single_messages.
#[allow(clippy::too_many_arguments)]
pub fn single_messages(rules: &str, player: &str, last_scene: &str, cast: &str, dice: &str, memory: &str, tables: &str,
                       ops: &str, length: &str) -> Vec<Value> {
    let kinds = schema()["properties"]["action_kind"]["enum"].as_array().into_iter().flatten().filter_map(Value::as_str)
        .collect::<Vec<_>>().join(", ");
    let formatting = crate::core::pipeline::data()["formatting"].as_str().unwrap_or("").to_string();
    let v = [("rules", rules), ("kinds", kinds.as_str()), ("formatting", formatting.as_str()), ("ops", ops), ("tables", tables),
             ("player", player), ("last_scene", last_scene), ("cast", cast), ("dice", dice), ("memory", memory)];
    let t = &d()["single"];
    let system = crate::core::pipeline::fill(t["system"].as_str().unwrap_or(""), &v);
    let system = if length.is_empty() { system } else { format!("{system}\n\n{length}") };
    vec![json!({"role": "system", "content": system}), json!({"role": "user", "content": crate::core::pipeline::fill(t["user"].as_str().unwrap_or(""), &v)})]
}

fn round1(x: f64) -> f64 {
    (x * 10.0).round() / 10.0
}

/// Ollama's final chunk -> one metrics entry (phase A). Twin: python call_record.
pub fn call_record(role: &str, done: &Value) -> Value {
    let n = |k: &str| done[k].as_u64().unwrap_or(0);
    let ms = |k: &str| (n(k) + 500_000) / 1_000_000;
    let (pn, en, pd, ed) = (n("prompt_eval_count"), n("eval_count"), n("prompt_eval_duration"), n("eval_duration"));
    let (th, out) = (n("_think"), n("_out"));
    let rate = |c: u64, d: u64| if d > 0 { json!(round1(c as f64 / (d as f64 / 1e9))) } else { json!(0) };
    json!({"role": role, "load_ms": ms("load_duration"), "prompt_n": pn, "prompt_ms": ms("prompt_eval_duration"),
           "eval_n": en, "eval_ms": ms("eval_duration"), "pp": rate(pn, pd), "tg": rate(en, ed),
           "think_chars": th, "think_n": if th > 0 { (en * th + (th + out) / 2) / (th + out) } else { 0 }})
}

#[cfg(test)]
mod tests {
    use super::*;

    fn strs(v: &Value) -> Vec<String> {
        v.as_array().unwrap().iter().map(|x| x.as_str().unwrap().to_string()).collect()
    }

    /// JSON equality that treats 1500 and 1500.0 alike (python round() gives floats, serde keeps ints).
    fn same(a: &Value, b: &Value) -> bool {
        match (a, b) {
            (Value::Number(x), Value::Number(y)) => x.as_f64() == y.as_f64(),
            (Value::Array(x), Value::Array(y)) => x.len() == y.len() && x.iter().zip(y).all(|(p, q)| same(p, q)),
            (Value::Object(x), Value::Object(y)) => x.len() == y.len() && x.iter().all(|(k, p)| y.get(k).is_some_and(|q| same(p, q))),
            _ => a == b,
        }
    }

    #[test]
    fn vectors() {
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/lowend_vectors.json")).unwrap();
        let (c, w) = (&v["cases"], &v["want"]);
        let check = |k: &str, got: Value| assert!(same(&got, &w[k]), "{k}:\n got {got}\nwant {}", w[k]);
        check("pick", json!(c["pick"].as_array().unwrap().iter().map(|x| {
            let want: HashSet<String> = strs(&x[2]).into_iter().collect();
            pick(&strs(&x[0]), x[1].as_u64().unwrap() as usize, &want, x[3].as_u64().unwrap() as usize, x[4].as_u64().unwrap() as usize)
        }).collect::<Vec<_>>()));
        check("prefix", json!(c["prefix"].as_array().unwrap().iter().map(|x| {
            let b = &c["budgets"][x[3].as_str().unwrap()];
            prefix(&strs(&x[0]), x[1].as_str().unwrap(), x[2].as_str().unwrap(), b["rules"].as_u64().unwrap() as usize, b["campaign"].as_u64().unwrap() as usize)
        }).collect::<Vec<_>>()));
        check("strip", json!(strs(&c["strip"]).iter().map(|t| strip_rules(t)).collect::<Vec<_>>()));
        check("shape", json!(c["shape"].as_array().unwrap().iter().map(|x| shape(x[0].as_array().unwrap(), x[1].as_str().unwrap())).collect::<Vec<_>>()));
        check("tap", json!(c["tap"].as_array().unwrap().iter().map(|f| { let mut t = SceneTap::new(); strs(f).iter().map(|x| t.feed(x)).collect::<Vec<_>>() }).collect::<Vec<_>>()));
        check("close", json!(strs(&c["close"]).iter().map(|s| close_json(s)).collect::<Vec<_>>()));
        let ids = strs(&c["single_ids"]);
        check("single", json!(strs(&c["single"]).iter().map(|t| parse_single(t, &ids)).collect::<Vec<_>>()));
        check("dice", json!(c["dice"].as_array().unwrap().iter().map(|x| dice_offer(x[0].as_u64().unwrap() as u32, x[1].as_u64().unwrap() as u32, Some(x[2].as_u64().unwrap() as usize))).collect::<Vec<_>>()));
        check("messages", json!(c["messages"].as_array().unwrap().iter().map(|x| { let a = strs(x); single_messages(&a[0], &a[1], &a[2], &a[3], &a[4], &a[5], &a[6], &a[7], &a[8]) }).collect::<Vec<_>>()));
        check("cast", json!(c["cast"].as_array().unwrap().iter().map(|x| {
            let ins: Vec<(String, String, String)> = x[0].as_array().unwrap().iter().map(|i| (i["id"].as_str().unwrap().into(), i["name"].as_str().unwrap().into(), i["card"].as_str().unwrap().into())).collect();
            cast_text(&ins, x[1]["card"].as_u64().unwrap() as usize, x[1]["cast"].as_u64().unwrap() as usize)
        }).collect::<Vec<_>>()));
        check("call", json!(c["call"].as_array().unwrap().iter().map(|x| call_record("director", x)).collect::<Vec<_>>()));
        check("threads", json!(c["threads"].as_array().unwrap().iter().map(|x| threads(&d()["profiles"][x[0].as_str().unwrap()], Some(x[1].as_u64().unwrap() as usize))).collect::<Vec<_>>()));
        check("sampling", json!(c["sampling"].as_array().unwrap().iter().map(|x| Value::Object(sampling(&d()["profiles"][x[0].as_str().unwrap()], x[1].as_str().unwrap()))).collect::<Vec<_>>()));
        check("think", json!(c["think"].as_array().unwrap().iter().map(|f| {
            let mut t = crate::ai::ollama::ThinkStrip::default();
            let feeds = strs(f);
            let mut out: Vec<Value> = feeds.iter().map(|x| json!(t.feed(x).into_iter().map(|e| match e {
                crate::ai::ollama::Strip::Delta(s) => json!(["delta", s]), crate::ai::ollama::Strip::Discard => json!(["discard", ""]) }).collect::<Vec<_>>())).collect();
            out.push(json!(t.finish()));
            out.push(json!(t.think));
            out.push(json!(t.out));
            out.push(json!(crate::ai::ollama::strip_think(&feeds.concat())));
            out
        }).collect::<Vec<_>>()));
        assert!(profile("").is_none() && profile("nope").is_none());
        let lp = profile(" CPU8 ").unwrap();
        assert!(lp.name == "cpu8" && lp.single() && lp.b.recall == 4);
    }
}
