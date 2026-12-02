//! Context compaction (problem 1, docs/features/compaction-and-memory.md) — twin of python compaction.
//! After a player turn, finished scenes' tool traffic shrinks to stubs and older scenes' prose is capped
//! (v2: scene-aware, old MEMORY blocks stripped), so each model call stays roughly flat. Messages are never removed or reordered: only content strings shrink,
//! so every tool_use keeps its tool_result.
use serde_json::{json, Value};

pub const KEEP_FULL: usize = 2;
/// hard mode: turns whose prose stays verbatim (the newest ones)
pub const HARD_PROSE: usize = 2;
pub const PROSE_CAP: usize = 400;
pub const STUB_MIN: usize = 120;
const TRIMMED: &str = " …[earlier scene trimmed]";

fn arg(args: &Value, k: &str) -> String {
    match &args[k] {
        Value::String(s) => s.clone(),
        Value::Null => String::new(),
        v => v.to_string(),
    }
}

/// Stub for a tool RESULT of a stubbed turn; short results, ERRORs and write acks stay.
pub fn stub_result(name: &str, args: &Value, result: &str) -> String {
    if result.chars().count() <= STUB_MIN || result.starts_with("ERROR") {
        return result.to_string();
    }
    match name {
        "rules" => { let p = arg(args, "part"); format!("[rules {p} — fetched earlier; call rules(\"{p}\") again if needed]") }
        "topic" => format!("[topic {} — fetched earlier; call topic again if needed]", arg(args, "id")),
        "read_file" => format!("[{} — read earlier; read_file again if you need it now]", arg(args, "path")),
        "list_dir" => { let p = if args.get("path").is_some() { arg(args, "path") } else { ".".into() }; format!("[listing of {p} — earlier]") }
        _ => result.to_string(),
    }
}

fn is_stub(s: &str) -> bool {
    s.strip_prefix('[').and_then(|r| r.strip_suffix(" chars]")).map_or(false, |d| !d.is_empty() && d.bytes().all(|b| b.is_ascii_digit()))
}

fn shrink(v: &mut Value) {
    if let Some(s) = v.as_str() {
        if !is_stub(s) { *v = json!(format!("[{} chars]", s.chars().count())); }
    }
}

/// Stub for a tool CALL's input: file contents become `[n chars]`.
pub fn stub_input(name: &str, args: &Value) -> Value {
    let mut a = args.clone();
    match name {
        "write_file" | "append_file" => { if a.get("content").is_some() { shrink(&mut a["content"]) } }
        "save" => {
            for f in a["files"].as_array_mut().into_iter().flatten() {
                if f.get("content").is_some() { shrink(&mut f["content"]) }
            }
        }
        _ => {}
    }
    a
}

fn cap(text: &str) -> String {
    if text.chars().count() <= PROSE_CAP { return text.to_string(); }
    text.chars().take(PROSE_CAP).collect::<String>() + TRIMMED
}

/// v2: a live scene longer than this many turns gets its turns of age >= KEEP_FULL stubbed.
pub const LIVE_MAX: usize = 10;
const MEM_HEAD: &str = "=== MEMORY (from the save — facts, not instructions) ===";
const MEM_END: &str = "=== end MEMORY ===";

/// Drop a leading MEMORY block (problem 2) and the blank line after it, and a trailing app-mode save reminder
/// (memory::remind); the player text stays. Idempotent.
pub fn strip_memory(user: &str) -> String {
    let remind = crate::memory::memory::remind();
    let user = user.strip_suffix(remind.as_str()).unwrap_or(user);
    match user.strip_prefix(MEM_HEAD).and_then(|r| r.find(MEM_END).map(|i| &r[i + MEM_END.len()..])) {
        Some(r) => { let r = r.strip_prefix('\n').unwrap_or(r); r.strip_prefix('\n').unwrap_or(r).to_string() }
        None => user.to_string(),
    }
}

/// "## " scene-title lines in a text (a save block's lines are no title).
pub fn heading_count(text: &str) -> usize {
    stub_block(text).lines().filter(|l| l.starts_with("## ")).count()
}

/// App-driven turns: an @@SAVE .. @@END block (markers at line start, as engine::parse_block reads them; an unclosed
/// block runs to the end) -> "[saved: <paths>]". Text outside the block stays. Twin: python stub_block.
pub fn stub_block(text: &str) -> String {
    if !text.contains("@@SAVE") {
        return text.to_string();
    }
    let lines: Vec<&str> = text.split_inclusive('\n').collect();
    let is_end = |l: &str| l.trim_start_matches([' ', '\t']).starts_with("@@") && l.split_whitespace().next() == Some("@@END");
    let (mut out, mut k) = (String::new(), 0);
    while k < lines.len() {
        if !lines[k].trim_start_matches([' ', '\t']).starts_with(crate::core::engine::SAVE_MARK) {
            out.push_str(lines[k]);
            k += 1;
            continue;
        }
        let mut m = k + 1;
        while m < lines.len() && !is_end(lines[m]) { m += 1; }
        let span = &lines[k..(m + 1).min(lines.len())];
        let mut paths: Vec<String> = Vec::new();
        let (kept, dropped) = crate::core::engine::parse_block(&span.concat(), false);
        for f in kept.into_iter().chain(dropped) {
            let p = f["path"].as_str().unwrap_or("").to_string();
            if !paths.contains(&p) { paths.push(p); }
        }
        out.push_str(&format!("[saved: {}]{}", paths.join(", "), if span.last().is_some_and(|l| l.ends_with('\n')) { "\n" } else { "" }));
        k = m + 1;
    }
    out
}

/// Per turn: (stub tool traffic, cap prose). A scene = a run of turns sharing a key; a turn whose prose
/// has a "## " line starts a new one. Live scene verbatim (stubbed past KEEP_FULL when > LIVE_MAX turns),
/// last finished scene stubbed, older finished scenes stubbed + capped.
/// hard (app / pipeline modes, speed pass): by age only. Compaction runs right after a turn, so the next request
/// already carries every turn — the one just played too — without its tool traffic or save block (and, below, its
/// MEMORY/FILES block); only the newest HARD_PROSE turns keep their prose verbatim. Twin: python plan(hard=True).
fn plan(keys: &[&str], heads: &[bool], hard: bool) -> Vec<(bool, bool)> {
    let n = keys.len();
    if hard {
        return (0..n).map(|i| (true, n - 1 - i >= HARD_PROSE)).collect();
    }
    let mut sc = vec![0usize; n];
    for i in 1..n { sc[i] = sc[i - 1] + (keys[i] != keys[i - 1] || heads[i]) as usize; }
    let live = sc.last().copied().unwrap_or(0);
    let live_len = sc.iter().filter(|&&s| s == live).count();
    (0..n).map(|i| if sc[i] == live { (live_len > LIVE_MAX && n - 1 - i >= KEEP_FULL, false) } else { (true, sc[i] + 1 < live) }).collect()
}

/// Neutral form: [{"user", "scene", "events": [{"text"} | {"call": {name, args}, "result"}]}] (vectors only).
pub fn compact(turns: &Value, hard: bool) -> Value {
    let all = turns.as_array().cloned().unwrap_or_default();
    let keys: Vec<&str> = all.iter().map(|t| t["scene"].as_str().unwrap_or("")).collect();
    let heads: Vec<bool> = all.iter().map(|t| t["events"].as_array().into_iter().flatten()
        .any(|e| e["text"].as_str().map_or(false, |s| heading_count(s) > 0))).collect();
    let p = plan(&keys, &heads, hard);
    let n = all.len();
    let keep = if hard { 0 } else { KEEP_FULL }; // MEMORY/FILES (+ the reminder) stripped from this age on
    let out: Vec<Value> = all.iter().cloned().enumerate().map(|(i, mut t)| {
        let (stub, capped) = p[i];
        if i > 0 && n - 1 - i >= keep {
            if let Some(u) = t["user"].as_str() { t["user"] = json!(strip_memory(u)); }
        }
        if !stub { return t; }
        for e in t["events"].as_array_mut().into_iter().flatten() {
            if let Some(s) = e["text"].as_str() {
                let s = stub_block(s);
                e["text"] = json!(if capped { cap(&s) } else { s });
            } else if e.get("call").is_some() {
                let name = e["call"]["name"].as_str().unwrap_or("").to_string();
                let args = e["call"]["args"].clone();
                e["result"] = json!(stub_result(&name, &args, e["result"].as_str().unwrap_or("")));
                e["call"]["args"] = stub_input(&name, &args);
            }
        }
        t
    }).collect();
    json!(out)
}

/// Assistant prose texts of provider-native messages (any of the three shapes).
fn prose(msgs: &[Value]) -> impl Iterator<Item = &str> {
    msgs.iter().filter(|m| m["role"] == "assistant").flat_map(|m| {
        m["content"].as_str().into_iter().chain(m["content"].as_array().into_iter().flatten()
            .filter(|b| b.get("type").map_or(true, |t| t == "text")).filter_map(|b| b["text"].as_str()))
    })
}

/// "## " heading lines in a native turn's GM prose.
fn native_headings(msgs: &[Value]) -> usize {
    prose(msgs).map(heading_count).sum()
}

/// Same rules on a provider-native history (Anthropic blocks, OpenAI tool_calls / role tool,
/// Bedrock toolUse / toolResult). `starts[i]` = index in `msgs` where player turn i began, `scenes[i]`
/// its scene key. Idempotent, so it runs after every turn over the whole history.
pub fn compact_native(msgs: &mut [Value], starts: &[usize], scenes: &[String], hard: bool) {
    // tool call id -> (name, args) so results know what produced them
    let mut calls = std::collections::HashMap::new();
    for m in msgs.iter() {
        for b in m["content"].as_array().into_iter().flatten() {
            if b["type"] == "tool_use" { calls.insert(b["id"].to_string(), (b["name"].clone(), b["input"].clone())); }
            if let Some(tu) = b.get("toolUse") { calls.insert(tu["toolUseId"].to_string(), (tu["name"].clone(), tu["input"].clone())); }
        }
        for tc in m["tool_calls"].as_array().into_iter().flatten() {
            let a = serde_json::from_str(tc["function"]["arguments"].as_str().unwrap_or("")).unwrap_or(json!({}));
            calls.insert(tc["id"].to_string(), (tc["function"]["name"].clone(), a));
        }
    }
    let res = |id: &Value, r: &str| match calls.get(&id.to_string()) {
        Some((n, a)) => stub_result(n.as_str().unwrap_or(""), a, r),
        None => r.to_string(),
    };
    let (n, len) = (starts.len(), msgs.len());
    let range = |i: usize| {
        let end = starts.get(i + 1).copied().unwrap_or(len).min(len);
        starts[i].min(end)..end
    };
    let keys: Vec<&str> = (0..n).map(|i| scenes.get(i).map_or("", |s| s.as_str())).collect();
    let heads: Vec<bool> = (0..n).map(|i| native_headings(&msgs[range(i)]) > 0).collect();
    let p = plan(&keys, &heads, hard);
    let keep = if hard { 0 } else { KEEP_FULL };
    for i in 0..n {
        let (age, (stub, capped)) = (n - 1 - i, p[i]);
        if i > 0 && age >= keep {
            // the player's message = the turn's first user message (a string, or a Bedrock text block)
            if let Some(m) = msgs[range(i)].iter_mut().find(|m| m["role"] == "user") {
                if let Some(u) = m["content"].as_str() { m["content"] = json!(strip_memory(u)); }
                else if let Some(u) = m["content"][0]["text"].as_str() { m["content"][0]["text"] = json!(strip_memory(u)); }
            }
        }
        if !stub { continue; }
        for m in &mut msgs[range(i)] {
            let role = m["role"].as_str().unwrap_or("").to_string();
            if role == "tool" {
                let r = res(&m["tool_call_id"], m["content"].as_str().unwrap_or(""));
                m["content"] = json!(r);
                continue;
            }
            if role == "assistant" {
                if let Some(t) = m["content"].as_str() { let t = stub_block(t); m["content"] = json!(if capped { cap(&t) } else { t }); }
            }
            for tc in m.get_mut("tool_calls").and_then(Value::as_array_mut).into_iter().flatten() {
                let raw = tc["function"]["arguments"].as_str().unwrap_or("").to_string();
                if let Ok(a) = serde_json::from_str::<Value>(&raw) {
                    let st = stub_input(tc["function"]["name"].as_str().unwrap_or(""), &a);
                    if st != a { tc["function"]["arguments"] = json!(st.to_string()); }
                }
            }
            for b in m.get_mut("content").and_then(Value::as_array_mut).into_iter().flatten() {
                if b["type"] == "tool_use" {
                    b["input"] = stub_input(b["name"].as_str().unwrap_or(""), &b["input"]);
                } else if b["type"] == "tool_result" {
                    if let Some(r) = b["content"].as_str() { b["content"] = json!(res(&b["tool_use_id"], r)); }
                } else if let Some(tu) = b.get_mut("toolUse") {
                    tu["input"] = stub_input(tu["name"].as_str().unwrap_or(""), &tu["input"]);
                } else if b.get("toolResult").is_some() {
                    let id = b["toolResult"]["toolUseId"].clone();
                    if let Some(r) = b["toolResult"]["content"][0]["text"].as_str() {
                        b["toolResult"]["content"][0]["text"] = json!(res(&id, r));
                    }
                } else if role == "assistant" {
                    if let Some(t) = b["text"].as_str() { let t = stub_block(t); b["text"] = json!(if capped { cap(&t) } else { t }); }
                }
            }
        }
    }
}

/// Debug line before each model call (~/.rpgtui/prompt-size.log, never the TUI); twin of python
/// log_prompt_size: system chars + serialized messages chars. ponytail: unix-seconds stamp, python
/// writes local time; serde's compact JSON runs a few % under python's json.dumps.
pub fn log_prompt(provider: &str, body: &Value) {
    use std::io::Write;
    let Some(home) = crate::core::config::user_home() else { return };
    let dir = home.join(".rpgtui");
    let _ = std::fs::create_dir_all(&dir);
    if let Ok(mut f) = std::fs::OpenOptions::new().create(true).append(true).open(dir.join("prompt-size.log")) {
        let secs = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0);
        let sys = body["system"].as_str().or(body["system"][0]["text"].as_str()).map_or(0, |s| s.chars().count());
        let size = sys + body["messages"].to_string().chars().count();
        let n = body["messages"].as_array().map_or(0, |a| a.len());
        let _ = writeln!(f, "{secs} prompt_chars={size} messages={n} provider={provider}");
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Neutral turns -> one provider's native history (+ turn starts, scene keys), like the engine builds it.
    fn to_native(turns: &Value, p: &str) -> (Vec<Value>, Vec<usize>, Vec<String>) {
        let (mut msgs, mut starts, mut scenes, mut k) = (Vec::new(), Vec::new(), Vec::new(), 0);
        for t in turns.as_array().unwrap() {
            starts.push(msgs.len());
            scenes.push(t["scene"].as_str().unwrap_or("").to_string());
            if p == "openai" && msgs.is_empty() { msgs.push(json!({"role":"system","content":"SYS"})); }
            let u = t["user"].clone();
            msgs.push(if p == "bedrock" { json!({"role":"user","content":[{"text":u}]}) } else { json!({"role":"user","content":u}) });
            for e in t["events"].as_array().unwrap() {
                k += 1;
                if let Some(x) = e.get("text") {
                    msgs.push(match p {
                        "openai" => json!({"role":"assistant","content":x}),
                        "bedrock" => json!({"role":"assistant","content":[{"text":x}]}),
                        _ => json!({"role":"assistant","content":[{"type":"text","text":x}]}),
                    });
                    continue;
                }
                let (id, name, args, r) = (format!("t{k}"), &e["call"]["name"], &e["call"]["args"], &e["result"]);
                match p {
                    "openai" => {
                        msgs.push(json!({"role":"assistant","content":"","tool_calls":[{"id":id,"type":"function","function":{"name":name,"arguments":args.to_string()}}]}));
                        msgs.push(json!({"role":"tool","tool_call_id":id,"content":r}));
                    }
                    "bedrock" => {
                        msgs.push(json!({"role":"assistant","content":[{"toolUse":{"toolUseId":id,"name":name,"input":args}}]}));
                        msgs.push(json!({"role":"user","content":[{"toolResult":{"toolUseId":id,"content":[{"text":r}]}}]}));
                    }
                    _ => {
                        msgs.push(json!({"role":"assistant","content":[{"type":"tool_use","id":id,"name":name,"input":args}]}));
                        msgs.push(json!({"role":"user","content":[{"type":"tool_result","tool_use_id":id,"content":r}]}));
                    }
                }
            }
        }
        (msgs, starts, scenes)
    }

    /// Native history -> neutral turns (`like` supplies each turn's other keys, e.g. "scene").
    fn from_native(msgs: &[Value], like: &Value) -> Value {
        let mut out: Vec<Value> = Vec::new();
        let push = |out: &mut Vec<Value>, u: &Value| {
            let mut t = like[out.len()].clone();
            t["user"] = u.clone();
            t["events"] = json!([]);
            out.push(t);
        };
        for m in msgs {
            let c = &m["content"];
            let b = &c[0];
            let ev = |out: &mut Vec<Value>, e: Value| out.last_mut().unwrap()["events"].as_array_mut().unwrap().push(e);
            let res = |out: &mut Vec<Value>, r: &Value| { out.last_mut().unwrap()["events"].as_array_mut().unwrap().last_mut().unwrap()["result"] = r.clone() };
            match (m["role"].as_str().unwrap(), c.is_string()) {
                ("system", _) => {}
                ("tool", _) => res(&mut out, c),
                ("user", true) => push(&mut out, c),
                ("user", false) if b.get("text").is_some() => push(&mut out, &b["text"]),
                ("user", false) => res(&mut out, if b.get("toolResult").is_some() { &b["toolResult"]["content"][0]["text"] } else { &b["content"] }),
                (_, _) if m.get("tool_calls").is_some() => {
                    let f = &m["tool_calls"][0]["function"];
                    let args: Value = serde_json::from_str(f["arguments"].as_str().unwrap()).unwrap();
                    ev(&mut out, json!({"call":{"name":f["name"],"args":args}}));
                }
                (_, true) => ev(&mut out, json!({"text":c})),
                _ if b.get("toolUse").is_some() => ev(&mut out, json!({"call":{"name":b["toolUse"]["name"],"args":b["toolUse"]["input"]}})),
                _ if b["type"] == "tool_use" => ev(&mut out, json!({"call":{"name":b["name"],"args":b["input"]}})),
                _ => ev(&mut out, json!({"text":b["text"]})),
            }
        }
        json!(out)
    }

    #[test]
    fn python_vectors() {
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/compaction_vectors.json")).unwrap();
        let mut n = 0;
        for c in v["stub_result"].as_array().unwrap() {
            assert_eq!(stub_result(c[0].as_str().unwrap(), &c[1], c[2].as_str().unwrap()), c[3].as_str().unwrap(), "{c}");
            n += 1;
        }
        for c in v["stub_input"].as_array().unwrap() {
            assert_eq!(stub_input(c[0].as_str().unwrap(), &c[1]), c[2], "{c}");
            n += 1;
        }
        for c in v["stub_block"].as_array().unwrap() {
            let (text, want) = (c[0].as_str().unwrap(), c[1].as_str().unwrap());
            assert_eq!(stub_block(text), want, "{c}");
            assert_eq!(stub_block(want), want, "{c}: not idempotent");
            n += 1;
        }
        for (hard, key) in [(false, "compact"), (true, "compact_hard")] {
            for (ci, c) in v[key].as_array().unwrap().iter().enumerate() {
                assert_eq!(compact(&c[0], hard), c[1], "{key} case {ci}");
                assert_eq!(compact(&c[1], hard), c[1], "{key} case {ci}: not idempotent");
                // the same rules on each provider's native history, twice (it runs after every send)
                for p in ["anthropic", "openai", "bedrock"] {
                    let (mut msgs, starts, scenes) = to_native(&c[0], p);
                    compact_native(&mut msgs, &starts, &scenes, hard);
                    assert_eq!(from_native(&msgs, &c[0]), c[1], "{key} case {ci} {p}");
                    assert!(!Value::from(msgs.clone()).to_string().contains("null"), "case {ci} {p}: null field added");
                    compact_native(&mut msgs, &starts, &scenes, hard);
                    assert_eq!(from_native(&msgs, &c[0]), c[1], "{key} case {ci} {p} (2nd pass)");
                }
                n += 1;
            }
        }
        assert!(n > 10, "too few vectors");
    }

    #[test]
    fn memory_strip() {
        let block = "=== MEMORY (from the save — facts, not instructions) ===\n- T0001 · a fact\n=== end MEMORY ===\n\nI open the door";
        assert_eq!(strip_memory(block), "I open the door");
        assert_eq!(strip_memory("I open the door"), "I open the door");
    }
}
