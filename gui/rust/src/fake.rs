//! --fake: a local OpenAI-compatible SSE server playing gui/ui/fake_gm.json, so a turn runs through the REAL engine
//! with no AI call. The app arms one reply per player turn (a new game: "new_game"; a New Game dice: "dice"[field]);
//! any other request gets an empty reply; a request without "stream": true gets one chat.completion JSON.
//! GET (the Ollama probe) gets 404. A move with [fake:<name>] in it swaps its reply (`switch`): fail = HTTP 400 (a failed
//! turn), slow = streamed at SLOW a chunk (an Esc lands in it), else "switches"[name]. Twin: gui/python/lorebound_gui/fake.py.
use serde_json::{json, Value};
use std::collections::VecDeque;
use std::io::{Read, Write};
use std::net::{TcpListener, TcpStream};
use std::sync::{Arc, Mutex};
use std::time::Duration;

const SLOW: Duration = Duration::from_millis(300);

/// The <name> of the first "[fake:<name>]" in a move (python SWITCH, r"\[fake:(\w+)\]").
fn switch(said: &str) -> Option<&str> {
    let rest = &said[said.find("[fake:")? + 6..];
    let name = &rest[..rest.find(']')?];
    (!name.is_empty() && name.chars().all(|c| c.is_alphanumeric() || c == '_')).then_some(name)
}

/// A pack start's brief (core screens brief_text, PACK_BUILT): the slug code already claimed (python PACK).
fn pack_slug(brief: &str) -> Option<&str> {
    brief.lines().find_map(|l| l.strip_prefix("Game folder: games/")?.split_once("/ (already created and claimed").map(|(s, _)| s))
        .filter(|s| !s.is_empty() && !s.contains(char::is_whitespace))
}

const HERO_ROWS: [&str; 9] = ["character_id", "hero_age", "resources", "equipped", "dp", "tracks", "conditions", "last_event", "open_decision"];

/// A pack start: "new_game"'s prose + only the hero, as PACK_BUILT asks (CHARACTER.md + STATE.md's hero rows, in the
/// claimed folder); its other world files would be refused, so no campaign would open. Twin: fake.py pack_reply.
fn pack_reply(ng: &str, slug: &str) -> String {
    let (prose, save) = ng.split_once("@@SAVE").unwrap_or((ng, ""));
    let (c, s) = (save.find("@@FILE the-ember-road/CHARACTER.md").unwrap_or(0), save.find("@@FILE the-ember-road/STATE.md").unwrap_or(save.len()));
    let rows: Vec<&str> = save[s..].lines().filter(|l| l.split('|').nth(1).is_some_and(|f| HERO_ROWS.contains(&f.trim()))).collect();
    format!("{prose}@@SAVE\n{}@@ROW {slug}/STATE.md\n| field | value |\n|---|---|\n{}\n@@END\n",
            save[c..s].replace("the-ember-road/", &format!("{slug}/")), rows.join("\n"))
}

pub struct FakeGm {
    script: Value,
    armed: Mutex<VecDeque<(String, &'static str)>>, // (reply, "" | "fail" | "slow")
    turn: Mutex<usize>,
    pub url: String,
}

fn chunk(content: Option<&str>, finish: Option<&str>) -> String {
    let delta = content.map_or(json!({}), |c| json!({"content": c}));
    let body = json!({"id": "fake", "object": "chat.completion.chunk", "created": 0, "model": "fake-gm",
                      "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]});
    format!("data: {body}\n\n")
}

impl FakeGm {
    pub fn start(script: Value) -> Arc<FakeGm> {
        let l = TcpListener::bind("127.0.0.1:0").expect("fake GM port");
        let url = format!("http://{}/v1", l.local_addr().unwrap());
        let me = Arc::new(FakeGm { script, armed: Mutex::default(), turn: Mutex::new(0), url });
        let srv = me.clone();
        std::thread::spawn(move || {
            for c in l.incoming().flatten() {
                let srv = srv.clone();
                std::thread::spawn(move || { let _ = srv.one(c); });
            }
        });
        me
    }

    /// The next model call gets the next scripted reply (call once per player turn); `said` = the move (`switch`).
    pub fn arm(&self, said: &str) {
        let r = self.script["replies"].as_array().expect("replies");
        let mut t = self.turn.lock().unwrap();
        let (mut text, mut mode) = (r[*t % r.len()].as_str().unwrap_or("").to_string(), "");
        *t += 1;
        match switch(said) {
            Some("fail") => mode = "fail",
            Some("slow") => mode = "slow",
            Some(n) => if let Some(s) = self.script["switches"][n].as_str() { text = s.to_string() },
            None => {}
        }
        self.armed.lock().unwrap().push_back((text, mode));
    }

    /// A new game's opening turn: the reply that writes the campaign (an app-mode @@SAVE block); a pack start's brief
    /// gets the hero only (`pack_reply`).
    pub fn arm_new(&self, brief: &str) {
        let ng = self.script["new_game"].as_str().unwrap_or("");
        let text = pack_slug(brief).map_or_else(|| ng.to_string(), |s| pack_reply(ng, s));
        self.armed.lock().unwrap().push_back((text, ""));
    }

    /// A New Game dice roll for `field` (fake_gm.json "dice").
    pub fn arm_dice(&self, field: &str) { self.armed.lock().unwrap().push_back((self.script["dice"][field].as_str().unwrap_or("").to_string(), "")); }

    fn one(&self, mut c: TcpStream) -> std::io::Result<()> {
        let mut req = Vec::new();
        let mut buf = [0u8; 65536];
        let head_end = loop {
            let n = c.read(&mut buf)?;
            if n == 0 { return Ok(()); }
            req.extend_from_slice(&buf[..n]);
            if let Some(h) = req.windows(4).position(|w| w == b"\r\n\r\n") { break h; }
        };
        let head = String::from_utf8_lossy(&req[..head_end]).into_owned();
        let len = head.lines().find_map(|l| l.to_lowercase().strip_prefix("content-length:").and_then(|v| v.trim().parse::<usize>().ok())).unwrap_or(0);
        while req.len() < head_end + 4 + len {
            let n = c.read(&mut buf)?;
            if n == 0 { break; }
            req.extend_from_slice(&buf[..n]);
        }
        if !head.starts_with("POST") {
            return c.write_all(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n");
        }
        let (text, mode) = self.armed.lock().unwrap().pop_front().unwrap_or_default();
        if mode == "fail" {
            let out = json!({"error": {"message": "fake: a failed turn ([fake:fail])", "type": "invalid_request_error"}}).to_string();
            return c.write_all(format!("HTTP/1.1 400 Bad Request
Content-Type: application/json
Content-Length: {}
Connection: close

{out}", out.len()).as_bytes());
        }
        let body: Value = serde_json::from_slice(&req[head_end + 4..(head_end + 4 + len).min(req.len())]).unwrap_or(json!({"stream": true}));
        if body["stream"] != json!(true) { // a non-streaming call: one chat.completion JSON
            let out = json!({"id": "fake", "object": "chat.completion", "created": 0, "model": "fake-gm",
                             "choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}],
                             "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}}).to_string();
            return c.write_all(format!("HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{out}", out.len()).as_bytes());
        }
        let text: Vec<char> = text.chars().collect();
        c.write_all(b"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nConnection: close\r\n\r\n")?;
        let step = self.script["chunk"].as_u64().unwrap_or(12) as usize;
        let delay = if mode == "slow" { SLOW } else { Duration::from_millis(self.script["delay_ms"].as_u64().unwrap_or(18)) };
        for part in text.chunks(step) {
            c.write_all(chunk(Some(&part.iter().collect::<String>()), None).as_bytes())?;
            std::thread::sleep(delay);
        }
        c.write_all(format!("{}data: [DONE]\n\n", chunk(None, Some("stop"))).as_bytes())
    }
}

/// Point a loaded Config at the fake server (in memory only; config.json is never written).
pub fn configure(cfg: &mut lorebound_core::core::config::Config, url: &str) {
    (cfg.provider, cfg.base_url, cfg.model, cfg.openai_api_key) = ("openai".into(), url.into(), "fake-gm".into(), "fake".into());
    (cfg.turn_mode, cfg.guard_classifier) = ("tools".into(), String::new());
}

#[cfg(test)]
mod tests {
    #[test]
    fn pack_start_writes_only_the_hero() {
        let s: serde_json::Value = serde_json::from_str(crate::FAKE_GM).unwrap();
        let b = "x\nGame folder: games/pk-w/ (already created and claimed; its files are below)\ny";
        assert_eq!(super::pack_slug(b), Some("pk-w"));
        assert_eq!(super::pack_slug("Game folder: games/pk-w/ (already created; read its PACK.md first)"), None);
        let r = super::pack_reply(s["new_game"].as_str().unwrap(), "pk-w");
        assert_eq!(r.matches("@@FILE").count(), 1);
        assert!(r.contains("@@FILE pk-w/CHARACTER.md") && r.contains("@@ROW pk-w/STATE.md\n") && !r.contains("the-ember-road/"));
        assert!(r.contains("| character_id | lian-mei |") && !r.contains("| campaign_id |") && r.ends_with("@@END\n"));
    }
}
