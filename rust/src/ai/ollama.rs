//! Ollama done right (docs/features/app-driven-turns.md, stage 3). Twin: python rpgtui/ai/ollama.py; constants and the
//! player notices: python/rpgtui/data/ollama.json. Ollama's /v1 API cannot set num_ctx (4K default under 24 GiB VRAM)
//! and overflow is SILENT, so an Ollama server on the openai-compatible path is spoken to natively: POST {root}/api/chat
//! (NDJSON) with options.num_ctx, num_predict, keep_alive, think false. History stays in openai shape (to_ollama converts).
use crate::core::config::Config;
use serde_json::{json, Value};
use std::collections::HashMap;
use std::sync::{Mutex, OnceLock};

pub fn o() -> &'static Value {
    static O: OnceLock<Value> = OnceLock::new();
    O.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/ollama.json")).expect("ollama.json"))
}

pub fn text(k: &str) -> &'static str {
    o()[k].as_str().unwrap_or("")
}

fn probed() -> &'static Mutex<HashMap<String, bool>> {
    static P: OnceLock<Mutex<HashMap<String, bool>>> = OnceLock::new();
    P.get_or_init(Default::default)
}

/// Pre-set a probe result (tests: the mock server only speaks POST).
#[cfg(test)]
pub fn remember(root: &str, is_ollama: bool) {
    probed().lock().unwrap().insert(root.to_string(), is_ollama);
}

/// http://host:11434/v1/ -> http://host:11434 (the native API lives at the server root).
pub fn root(base_url: &str) -> String {
    let b = base_url.trim().trim_end_matches('/');
    b.strip_suffix("/v1").unwrap_or(b).to_string()
}

fn port(base_url: &str) -> Option<u16> {
    reqwest::Url::parse(base_url.trim()).ok()?.port_or_known_default()
}

fn probe(root: &str) -> bool {
    let secs = o()["probe_timeout"].as_f64().unwrap_or(1.5);
    let Ok(http) = reqwest::blocking::Client::builder().timeout(std::time::Duration::from_secs_f64(secs)).build() else { return false };
    http.get(format!("{root}/api/version")).send().ok().filter(|r| r.status().is_success())
        .and_then(|r| r.json::<Value>().ok()).is_some_and(|v| v["version"].is_string())
}

/// The Ollama root for this config, or None. Port 11434 = Ollama; other custom endpoints are probed once
/// (GET /api/version); the known cloud presets never are. Twin: python ollama.detect.
pub fn detect(cfg: &Config) -> Option<String> {
    if cfg.provider != "openai" || cfg.base_url.trim().is_empty() {
        return None;
    }
    let r = root(&cfg.base_url);
    if port(&cfg.base_url) == Some(o()["port"].as_u64().unwrap_or(11434) as u16) {
        return Some(r);
    }
    if !cfg.is_custom_endpoint() {
        return None;
    }
    let known = probed().lock().unwrap().get(&r).copied();
    let yes = known.unwrap_or_else(|| {
        let y = probe(&r);
        probed().lock().unwrap().insert(r.clone(), y);
        y
    });
    yes.then_some(r)
}

/// Settings / env value > the local profile's num_ctx > ollama.json num_ctx. Twin: python num_ctx.
pub fn num_ctx(cfg: &Config) -> u64 {
    if cfg.ollama_num_ctx > 0 { return cfg.ollama_num_ctx as u64; }
    match crate::ai::lowend::profile(&cfg.local_profile) {
        Some(lp) => lp.num("num_ctx"),
        None => o()["num_ctx"].as_u64().unwrap_or(32768),
    }
}

/// chars / chars_per_token of every message's content + tool-call arguments (system included: messages[0]).
pub fn est_tokens(messages: &[Value]) -> u64 {
    let chars: usize = messages.iter().map(|m| {
        m["content"].as_str().map_or(0, |s| s.chars().count())
            + m["tool_calls"].as_array().into_iter().flatten()
                .map(|tc| tc["function"]["arguments"].as_str().map_or(0, |s| s.chars().count())).sum::<usize>()
    }).sum();
    (chars as f64 / o()["chars_per_token"].as_f64().unwrap_or(3.5)) as u64
}

/// openai-shape history -> /api/chat messages: tool-call arguments as objects, tool results named.
pub fn to_ollama(messages: &[Value]) -> Vec<Value> {
    let mut names: HashMap<String, Value> = HashMap::new();
    messages.iter().map(|m| match m["role"].as_str().unwrap_or("") {
        "assistant" => {
            let mut d = json!({"role": "assistant", "content": m["content"].as_str().unwrap_or("")});
            let calls: Vec<Value> = m["tool_calls"].as_array().into_iter().flatten().map(|tc| {
                let f = &tc["function"];
                names.insert(tc["id"].as_str().unwrap_or("").to_string(), f["name"].clone());
                let args: Value = serde_json::from_str(f["arguments"].as_str().unwrap_or("")).unwrap_or_else(|_| json!({}));
                json!({"function": {"name": f["name"], "arguments": args}})
            }).collect();
            if !calls.is_empty() { d["tool_calls"] = json!(calls); }
            d
        }
        "tool" => json!({"role": "tool", "content": m["content"].as_str().unwrap_or(""),
                         "tool_name": names.get(m["tool_call_id"].as_str().unwrap_or("")).cloned().unwrap_or(json!(""))}),
        role => json!({"role": role, "content": m["content"].as_str().unwrap_or("")}),
    }).collect()
}

/// tools: the openai function list (Ollama takes the same JSON schema shape).
pub fn body(cfg: &Config, messages: &[Value], tools: &Value) -> Value {
    body_with(cfg, messages, tools, None, "prose")
}

/// body() with a lower num_predict cap (a local profile's JSON / single-call cap) and the call kind (json | single |
/// prose: the profile's sampling). A local profile adds num_thread (CPU presets) and its keep_alive; think is always
/// false (a thinking model that ignores it is stripped by ThinkStrip). Twin: python body.
pub fn body_with(cfg: &Config, messages: &[Value], tools: &Value, predict: Option<u64>, kind: &str) -> Value {
    let lp = crate::ai::lowend::profile(&cfg.local_profile);
    let np = predict.map_or(cfg.max_tokens as u64, |p| p.min(cfg.max_tokens as u64));
    let mut opts = json!({"num_ctx": num_ctx(cfg), "num_predict": np});
    let mut keep = o()["keep_alive"].clone();
    if let Some(lp) = &lp {
        if let Some(n) = crate::ai::lowend::threads(&lp.p, None) { opts["num_thread"] = json!(n); }
        for (k, v) in crate::ai::lowend::sampling(&lp.p, kind) { opts[k] = v; }
        keep = lp.p["keep_alive"].clone();
    }
    json!({"model": cfg.model, "messages": to_ollama(messages), "tools": tools, "stream": true, "think": false,
           "keep_alive": keep, "options": opts})
}

/// GET /api/ps after a call: {size, size_vram} of the loaded model; None when the server does not say. Twin: python ps.
pub fn ps(root: &str, model: &str) -> Option<Value> {
    let secs = o()["probe_timeout"].as_f64().unwrap_or(1.5);
    let http = reqwest::blocking::Client::builder().timeout(std::time::Duration::from_secs_f64(secs)).build().ok()?;
    let v: Value = http.get(format!("{root}/api/ps")).send().ok()?.json().ok()?;
    let base = model.split(':').next().unwrap_or("");
    v["models"].as_array()?.iter().find(|m| m["name"] == model || m["model"] == model
        || m["name"].as_str().is_some_and(|n| n.split(':').next() == Some(base)))
        .map(|m| json!({"size": m["size"].as_u64().unwrap_or(0), "size_vram": m["size_vram"].as_u64().unwrap_or(0)}))
}

/// /api/ps is asked under a local profile, or with RPGTUI_OLLAMA_PS=1. Twin: python want_ps.
pub fn want_ps(cfg: &Config) -> bool {
    crate::ai::lowend::profile(&cfg.local_profile).is_some() || std::env::var("RPGTUI_OLLAMA_PS").is_ok_and(|v| v == "1")
}

// reasoning blocks a model may write even with think:false: qwen3 <think>...</think>; Gemma 4 <|channel>thought...<channel|>
const OPENS: [&str; 2] = ["<think>", "<|channel>thought"];
const CLOSES: [&str; 2] = ["</think>", "<channel|>"];

/// One ThinkStrip event.
pub enum Strip {
    Delta(String),
    Discard,
}

/// A thinking model's reasoning never reaches the player, a JSON parse or the save. feed(text) -> events: Delta, or
/// Discard when a CLOSING tag arrives with no opening one (everything streamed so far was reasoning). A block is dropped
/// wherever it starts; a partial tag at a chunk end is held. think / out = reasoning / visible chars. Twin: python
/// ollama.ThinkStrip.
#[derive(Default)]
pub struct ThinkStrip {
    hold: String,
    close: &'static str,
    pub think: usize,
    pub out: usize,
}

fn clen(s: &str) -> usize {
    s.chars().count()
}

/// Length of the longest end of buf that is a proper start of one of the tags (ASCII tags: bytes = chars).
fn partial(buf: &str, tags: &[&str]) -> usize {
    let mx = tags.iter().map(|t| t.len()).max().unwrap_or(1) - 1;
    for k in (1..=mx.min(clen(buf))).rev() {
        if tags.iter().any(|t| t.len() > k && buf.ends_with(&t[..k])) {
            return k;
        }
    }
    0
}

impl ThinkStrip {
    pub fn feed(&mut self, text: &str) -> Vec<Strip> {
        let mut buf = std::mem::take(&mut self.hold) + text;
        let mut ev = Vec::new();
        let all: Vec<&'static str> = OPENS.iter().chain(CLOSES.iter()).copied().collect();
        while !buf.is_empty() {
            if !self.close.is_empty() {
                match buf.find(self.close) {
                    None => {
                        let k = partial(&buf, &[self.close]);
                        self.think += clen(&buf) - k;
                        self.hold = buf[buf.len() - k..].to_string();
                        return ev;
                    }
                    Some(i) => {
                        self.think += clen(&buf[..i]) + self.close.len();
                        buf = buf[i + self.close.len()..].trim_start().to_string();
                        self.close = "";
                        continue;
                    }
                }
            }
            // the earliest tag; on a tie the first in OPENS + CLOSES order (python min over (index, tag) pairs)
            let hit = all.iter().filter_map(|t| buf.find(t).map(|i| (i, *t))).min();
            let Some((i, tag)) = hit else {
                let k = partial(&buf, &all);
                let vis = buf[..buf.len() - k].to_string();
                self.hold = buf[buf.len() - k..].to_string();
                if !vis.is_empty() {
                    self.out += clen(&vis);
                    ev.push(Strip::Delta(vis));
                }
                return ev;
            };
            if CLOSES.contains(&tag) {
                self.think += self.out + clen(&buf[..i]) + tag.len();
                self.out = 0;
                ev.push(Strip::Discard);
                buf = buf[i + tag.len()..].trim_start().to_string();
                continue;
            }
            if !buf[..i].trim().is_empty() {
                self.out += clen(&buf[..i]);
                ev.push(Strip::Delta(buf[..i].to_string()));
            } else {
                self.think += clen(&buf[..i]);
            }
            self.think += tag.len();
            self.close = CLOSES[OPENS.iter().position(|o| *o == tag).unwrap_or(0)];
            buf = buf[i + tag.len()..].to_string();
        }
        ev
    }

    /// The stream ended: held text that never became a tag is shown (an unclosed block stays hidden).
    pub fn finish(&mut self) -> String {
        let h = std::mem::take(&mut self.hold);
        if !self.close.is_empty() {
            self.think += clen(&h);
            return String::new();
        }
        self.out += clen(&h);
        h
    }
}

/// Whole-text ThinkStrip: what a player would be left with. Twin: python strip_think.
#[allow(dead_code)] // the vectors + any whole-text caller
pub fn strip_think(text: &str) -> String {
    let mut t = ThinkStrip::default();
    let mut out = String::new();
    for e in t.feed(text) {
        match e { Strip::Delta(s) => out.push_str(&s), Strip::Discard => out.clear() }
    }
    out + &t.finish()
}


/// One streamed reply's pieces (twin: python ollama.chat events).
pub enum Piece {
    Delta(String),
    /// an orphan closing reasoning tag: drop what was streamed so far (it was reasoning)
    Discard,
    Call(String, Value),
    Done(Value),
}

/// Every native call: ollamactl::robust around chat_once (a stopped local Ollama started, one retry on a crash / 5xx /
/// reset, then one model for every role + a notice; low-end-phase-CDE.md section D). Twin: python ollama.chat.
pub fn chat(http: &reqwest::blocking::Client, cfg: &Config, root: &str, body: &Value, mut on: impl FnMut(Piece)) -> Result<(), String> {
    crate::ai::ollamactl::robust(root, body["model"].as_str().unwrap_or(""), |o: &mut dyn FnMut(Piece)| chat_once(http, cfg, root, body, o), &mut on)
}

/// POST {root}/api/chat and feed every NDJSON piece to `on` until done.
fn chat_once(http: &reqwest::blocking::Client, cfg: &Config, root: &str, body: &Value, mut on: impl FnMut(Piece)) -> Result<(), String> {
    use std::io::BufRead;
    let mut req = http.post(format!("{root}/api/chat")).header("content-type", "application/json");
    if !cfg.openai_api_key.is_empty() {
        req = req.header("authorization", format!("Bearer {}", cfg.openai_api_key));
    }
    let resp = req.json(body).send().map_err(|e| format!("network error: {e}"))?;
    if !resp.status().is_success() {
        let code = resp.status();
        return Err(format!("API {code}: {}", resp.text().unwrap_or_default().chars().take(500).collect::<String>()));
    }
    let mut ts = ThinkStrip::default();
    let t0 = std::time::Instant::now();
    for line in std::io::BufReader::new(resp).lines() {
        let line = line.map_err(|e| format!("stream read error: {e}"))?;
        crate::core::engine::live(t0)?; // phase6-robustness.md: Esc / the overall reply cap
        if line.trim().is_empty() { continue; }
        let v: Value = serde_json::from_str(&line).map_err(|e| format!("bad stream event: {e}"))?;
        if let Some(e) = v["error"].as_str() {
            return Err(format!("API stream error: {e}"));
        }
        let msg = &v["message"];
        if let Some(t) = msg["content"].as_str().filter(|t| !t.is_empty()) {
            for e in ts.feed(t) {
                on(match e { Strip::Delta(s) => Piece::Delta(s), Strip::Discard => Piece::Discard });
            }
        }
        if let Some(t) = msg["thinking"].as_str() { // a server that splits the reasoning out: counted, never shown
            ts.think += clen(t);
        }
        for tc in msg["tool_calls"].as_array().into_iter().flatten() {
            let f = &tc["function"];
            let args = match &f["arguments"] {
                Value::String(s) => serde_json::from_str(if s.is_empty() { "{}" } else { s }).unwrap_or_else(|_| json!({})),
                a @ Value::Object(_) => a.clone(),
                _ => json!({}),
            };
            on(Piece::Call(f["name"].as_str().unwrap_or("").to_string(), args));
        }
        if v["done"].as_bool() == Some(true) {
            let tail = ts.finish();
            if !tail.is_empty() { on(Piece::Delta(tail)); }
            let mut v = v;
            v["_think"] = json!(ts.think);
            v["_out"] = json!(ts.out);
            on(Piece::Done(v));
            break;
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn detect_by_port_and_cached_probe() {
        assert_eq!(root("http://localhost:11434/v1/"), "http://localhost:11434");
        assert_eq!(root("http://h:8080/x/v1"), "http://h:8080/x");
        let c = |u: &str| Config { provider: "openai".into(), base_url: u.into(), model: "m".into(), ..Config::default() };
        assert_eq!(detect(&c("http://localhost:11434/v1")).as_deref(), Some("http://localhost:11434"));
        assert_eq!(detect(&c("https://api.openai.com/v1")), None, "cloud presets never probed");
        // a real probe against a one-shot local server answering GET /api/version
        use std::io::{Read, Write};
        let l = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let url = format!("http://{}/v1", l.local_addr().unwrap());
        let t = std::thread::spawn(move || {
            let (mut s, _) = l.accept().unwrap();
            let mut buf = [0u8; 2048];
            let n = s.read(&mut buf).unwrap();
            let req = String::from_utf8_lossy(&buf[..n]).into_owned();
            let body = "{\"version\":\"0.12.0\"}";
            let _ = write!(s, "HTTP/1.1 200 OK\r\ncontent-type: application/json\r\ncontent-length: {}\r\nconnection: close\r\n\r\n{body}", body.len());
            req
        });
        assert_eq!(detect(&c(&url)), Some(root(&url)));
        assert!(t.join().unwrap().starts_with("GET /api/version "));
        assert_eq!(detect(&c(&url)), Some(root(&url)), "cached: the server is gone, no second probe");
        remember("http://127.0.0.1:9", false);
        assert_eq!(detect(&c("http://127.0.0.1:9/v1")), None);
        assert_eq!(num_ctx(&Config::default()), 32768);
        assert_eq!(num_ctx(&Config { ollama_num_ctx: 8192, ..Config::default() }), 8192);
    }
}
