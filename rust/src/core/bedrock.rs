//! AWS Bedrock Converse via hand-rolled SigV4 (service `bedrock`). One path serves
//! both Claude (`us.anthropic.claude…`) and Qwen (`…qwen…`) inference-profile ids —
//! mirrors engine.py's `_send_bedrock_converse`. Pure Rust: no aws-sdk / ring / openssl.
use crate::core::config::Config;
use crate::core::engine::Ev;
use crate::core::tools::Sandbox;
use hmac::{Hmac, Mac};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};

type HmacSha256 = Hmac<Sha256>;

const SERVICE: &str = "bedrock";
const ALGO: &str = "AWS4-HMAC-SHA256";

fn sha256_hex(data: &[u8]) -> String {
    hex::encode(Sha256::digest(data))
}

fn hmac(key: &[u8], msg: &[u8]) -> Vec<u8> {
    let mut m = HmacSha256::new_from_slice(key).expect("hmac accepts any key length");
    m.update(msg);
    m.finalize().into_bytes().to_vec()
}

/// Percent-encode the model id for the URL path. AWS treats ':' as reserved here;
/// '.' and '-' are safe (unreserved). Everything else unreserved stays literal.
fn encode_model_id(id: &str) -> String {
    let mut out = String::with_capacity(id.len());
    for b in id.bytes() {
        match b {
            b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'.' | b'-' | b'_' | b'~' => out.push(b as char),
            _ => out.push_str(&format!("%{b:02X}")),
        }
    }
    out
}

/// SigV4 signature for a POST. Returns (authorization header value, canonical request hash).
/// Signed headers are fixed: content-type;host;x-amz-date. `amz_date` is YYYYMMDDTHHMMSSZ,
/// `date_stamp` is YYYYMMDD. Pure SigV4 — tested against AWS's published `get-vanilla` vector.
#[allow(clippy::too_many_arguments)]
fn sign(
    access_key: &str,
    secret_key: &str,
    region: &str,
    service: &str,
    host: &str,
    canonical_uri: &str,
    content_type: &str,
    amz_date: &str,
    date_stamp: &str,
    payload_hash: &str,
) -> (String, String) {
    sign_req("POST", "", access_key, secret_key, region, service, host, canonical_uri, content_type, amz_date, date_stamp, payload_hash)
}

/// SigV4 for any method; `query` is the canonical (key-sorted, encoded) query string.
#[allow(clippy::too_many_arguments)]
fn sign_req(
    method: &str,
    query: &str,
    access_key: &str,
    secret_key: &str,
    region: &str,
    service: &str,
    host: &str,
    canonical_uri: &str,
    content_type: &str,
    amz_date: &str,
    date_stamp: &str,
    payload_hash: &str,
) -> (String, String) {
    // Canonical request
    let canonical_headers =
        format!("content-type:{content_type}\nhost:{host}\nx-amz-date:{amz_date}\n");
    let signed_headers = "content-type;host;x-amz-date";
    let canonical_request = format!(
        "{method}\n{canonical_uri}\n{query}\n{canonical_headers}\n{signed_headers}\n{payload_hash}"
    );
    let cr_hash = sha256_hex(canonical_request.as_bytes());

    // String to sign
    let scope = format!("{date_stamp}/{region}/{service}/aws4_request");
    let string_to_sign = format!("{ALGO}\n{amz_date}\n{scope}\n{cr_hash}");

    // Signing key: HMAC chain seeded with "AWS4"+secret
    let k_date = hmac(format!("AWS4{secret_key}").as_bytes(), date_stamp.as_bytes());
    let k_region = hmac(&k_date, region.as_bytes());
    let k_service = hmac(&k_region, service.as_bytes());
    let k_signing = hmac(&k_service, b"aws4_request");
    let signature = hex::encode(hmac(&k_signing, string_to_sign.as_bytes()));

    let auth = format!(
        "{ALGO} Credential={access_key}/{scope}, SignedHeaders={signed_headers}, Signature={signature}"
    );
    (auth, cr_hash)
}

/// UTC (amz_date, date_stamp) for `secs` since the Unix epoch — civil-date conversion
/// (Howard Hinnant's algorithm) so we need neither chrono nor a timezone db.
fn utc_stamps(secs: u64) -> (String, String) {
    let days = (secs / 86_400) as i64;
    let rem = secs % 86_400;
    let (hh, mm, ss) = (rem / 3600, (rem % 3600) / 60, rem % 60);
    // days since 1970-01-01 -> civil y/m/d
    let z = days + 719_468;
    let era = if z >= 0 { z } else { z - 146_096 } / 146_097;
    let doe = (z - era * 146_097) as i64; // [0, 146096]
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365; // [0, 399]
    let y = yoe + era * 400;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100); // [0, 365]
    let mp = (5 * doy + 2) / 153; // [0, 11]
    let d = doy - (153 * mp + 2) / 5 + 1; // [1, 31]
    let m = if mp < 10 { mp + 3 } else { mp - 9 }; // [1, 12]
    let year = if m <= 2 { y + 1 } else { y };
    let amz = format!("{year:04}{m:02}{d:02}T{hh:02}{mm:02}{ss:02}Z");
    let stamp = format!("{year:04}{m:02}{d:02}");
    (amz, stamp)
}

/// Claude + Qwen system inference-profile ids available to these credentials in `region`
/// (e.g. us.anthropic.claude-sonnet-4-5-20250929-v1:0) — live from Bedrock, so ids are real
/// and current. Twin of python config.list_bedrock_models. Blocking; call off the UI thread.
pub fn list_models(region: &str, access_key: &str, secret_key: &str) -> Result<Vec<String>, String> {
    let region = if region.is_empty() { "us-east-1" } else { region };
    let host = format!("bedrock.{region}.amazonaws.com");
    let (uri, query) = ("/inference-profiles", "maxResults=1000&typeEquals=SYSTEM_DEFINED");
    let secs = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_err(|e| format!("clock: {e}"))?.as_secs();
    let (amz_date, date_stamp) = utc_stamps(secs);
    let (auth, _) = sign_req("GET", query, access_key, secret_key, region, SERVICE, &host, uri, "application/json",
                             &amz_date, &date_stamp, &sha256_hex(b""));
    let resp = crate::core::engine::http_client()
        .get(format!("https://{host}{uri}?{query}"))
        .header("host", &host)
        .header("content-type", "application/json")
        .header("x-amz-date", &amz_date)
        .header("authorization", auth)
        .send()
        .map_err(|e| format!("network error: {e}"))?;
    if !resp.status().is_success() {
        let code = resp.status();
        return Err(format!("Bedrock {code}: {}", resp.text().unwrap_or_default()));
    }
    Ok(profile_ids(&resp.json().map_err(|e| format!("bad response: {e}"))?))
}

/// inferenceProfileSummaries -> sorted Claude/Qwen ids
fn profile_ids(v: &Value) -> Vec<String> {
    let mut ids: Vec<String> = v["inferenceProfileSummaries"].as_array().map(|a| a.iter()
        .filter_map(|p| p["inferenceProfileId"].as_str())
        .filter(|id| { let l = id.to_lowercase(); l.contains("anthropic.claude") || l.contains("qwen") })
        .map(String::from).collect()).unwrap_or_default();
    ids.sort();
    ids
}

/// Converse tool config from the shared tool schemas (same ones the Anthropic/OpenAI paths use).
fn bedrock_tools(arr: &Value) -> Value {
    let tools: Vec<Value> = arr
        .as_array()
        .unwrap()
        .iter()
        .map(|t| {
            json!({"toolSpec": {
                "name": t["name"],
                "description": t["description"],
                "inputSchema": {"json": t["input_schema"]},
            }})
        })
        .collect();
    json!(tools)
}

// tests: a local fake Converse server for this thread's calls
#[cfg(test)]
thread_local! {
    pub(crate) static TEST_URL: std::cell::RefCell<Option<String>> = const { std::cell::RefCell::new(None) };
}

/// One ConverseStream call; returns the raw (binary event-stream) response to decode.
fn converse_stream_call(cfg: &Config, body: &Value, http: &reqwest::blocking::Client) -> Result<reqwest::blocking::Response, String> {
    let host = format!("bedrock-runtime.{}.amazonaws.com", cfg.aws_region);
    let uri = format!("/model/{}/converse-stream", encode_model_id(&cfg.model));
    let payload = serde_json::to_vec(body).map_err(|e| format!("encode body: {e}"))?;
    let secs = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_err(|e| format!("clock: {e}"))?.as_secs();
    let (amz_date, date_stamp) = utc_stamps(secs);
    let (auth, _) = sign(&cfg.aws_access_key_id, &cfg.aws_secret_access_key, &cfg.aws_region, SERVICE, &host, &uri,
                         "application/json", &amz_date, &date_stamp, &sha256_hex(&payload));
    #[cfg(test)]
    let base = TEST_URL.with(|u| u.borrow().clone()).unwrap_or_else(|| format!("https://{host}"));
    #[cfg(not(test))]
    let base = format!("https://{host}");
    // phase6-robustness.md: throttling / 5xx / a dropped connection retried like the other providers (engine::retried)
    crate::core::engine::retried(|| http
        .post(format!("{base}{uri}"))
        .header("host", &host)
        .header("content-type", "application/json")
        .header("x-amz-date", &amz_date)
        .header("authorization", auth.clone())
        .body(payload.clone())
        .send())
        .map_err(|e| e.replacen("API ", "Bedrock ", 1))
}

/// One frame of AWS's binary `application/vnd.amazon.eventstream`:
/// total_len u32 | headers_len u32 | prelude_crc u32 | headers | payload | message_crc u32.
/// Returns (headers as strings, payload), or None at a clean end of stream.
/// ponytail: CRCs are not re-checked — TLS already guarantees integrity; add crc32 if ever needed.
pub fn read_frame(r: &mut impl std::io::Read) -> Result<Option<(std::collections::HashMap<String, String>, Vec<u8>)>, String> {
    let mut pre = [0u8; 12];
    match r.read_exact(&mut pre) {
        Ok(()) => {}
        Err(e) if e.kind() == std::io::ErrorKind::UnexpectedEof => return Ok(None),
        Err(e) => return Err(format!("stream read error: {e}")),
    }
    let total = u32::from_be_bytes(pre[0..4].try_into().unwrap()) as usize;
    let hlen = u32::from_be_bytes(pre[4..8].try_into().unwrap()) as usize;
    if total < 16 + hlen {
        return Err("bad event-stream frame".into());
    }
    let mut rest = vec![0u8; total - 12];
    r.read_exact(&mut rest).map_err(|e| format!("stream read error: {e}"))?;
    let (hdr, payload) = (&rest[..hlen], rest[hlen..rest.len() - 4].to_vec());
    let mut headers = std::collections::HashMap::new();
    let mut i = 0;
    while i < hdr.len() {
        let nlen = hdr[i] as usize;
        let name = String::from_utf8_lossy(&hdr[i + 1..i + 1 + nlen]).into_owned();
        i += 1 + nlen;
        let ty = hdr[i];
        i += 1;
        let fixed = match ty { 0 | 1 => Some(0), 2 => Some(1), 3 => Some(2), 4 => Some(4), 5 | 8 => Some(8), 9 => Some(16), _ => None };
        match fixed {
            Some(n) => i += n,
            None => {
                // 6 = bytes, 7 = string: u16 length + data
                let l = u16::from_be_bytes([hdr[i], hdr[i + 1]]) as usize;
                if ty == 7 {
                    headers.insert(name, String::from_utf8_lossy(&hdr[i + 2..i + 2 + l]).into_owned());
                }
                i += 2 + l;
            }
        }
    }
    Ok(Some((headers, payload)))
}

/// Run one player turn through Bedrock ConverseStream + the sandboxed tool loop, streaming
/// prose to `emit` (twin of engine.py `_send_bedrock_converse`). `messages` is the persisted
/// Converse history (content-block shape), mutated in place; `cut` = the last reply hit the token limit.
/// Converse needs user/assistant alternation: a failed call never leaves the history ending on a user
/// message (STUCK closes it), else every later turn is rejected too.
#[allow(clippy::too_many_arguments)]
pub fn send(
    cfg: &Config,
    http: &reqwest::blocking::Client,
    sandbox: &Sandbox,
    system: &str,
    tool_list: &Value,
    messages: &mut Vec<Value>,
    user: &str,
    emit: &mut dyn FnMut(Ev),
    cut: &mut bool,
) -> Result<(), String> {
    let r = send_rounds(cfg, http, sandbox, system, tool_list, messages, user, emit, cut);
    if r.is_err() && messages.last().is_some_and(|m| m["role"] == "user") {
        messages.push(json!({"role": "assistant", "content": [{"text": crate::core::engine::STUCK}]}));
    }
    r
}

#[allow(clippy::too_many_arguments)]
fn send_rounds(
    cfg: &Config,
    http: &reqwest::blocking::Client,
    sandbox: &Sandbox,
    system: &str,
    tool_list: &Value,
    messages: &mut Vec<Value>,
    user: &str,
    emit: &mut dyn FnMut(Ev),
    cut: &mut bool,
) -> Result<(), String> {
    messages.push(json!({"role": "user", "content": [{"text": user}]}));
    let tools = bedrock_tools(tool_list);
    for round in 0..crate::core::engine::MAX_ROUNDS {
        if sandbox.looping() { break; }
        emit(Ev::Status(crate::core::engine::WRITING.into()));
        emit(Ev::Mark);
        let body = json!({
            "system": [{"text": system}],
            "messages": messages,
            "toolConfig": {"tools": tools},
            "inferenceConfig": {"maxTokens": cfg.max_tokens},
        });
        crate::memory::compaction::log_prompt("bedrock", &body);
        crate::core::metrics::round(&body);
        let mut resp = converse_stream_call(cfg, &body, http)?;
        let mut blocks: std::collections::BTreeMap<usize, Value> = Default::default();
        let mut inputs: std::collections::BTreeMap<usize, String> = Default::default();
        let (mut text, mut stop) = (String::new(), String::new());
        let t0 = std::time::Instant::now();
        while let Some((h, payload)) = read_frame(&mut resp)? {
            crate::core::engine::live(t0)?; // phase6-robustness.md: Esc / the overall reply cap
            let v: Value = serde_json::from_slice(&payload).unwrap_or(Value::Null);
            if h.get(":message-type").map(String::as_str) == Some("exception") {
                return Err(format!("Bedrock {}: {}", h.get(":exception-type").cloned().unwrap_or_default(),
                                   v["message"].as_str().unwrap_or("stream error")));
            }
            let i = v["contentBlockIndex"].as_u64().unwrap_or(0) as usize;
            match h.get(":event-type").map(String::as_str) {
                Some("contentBlockStart") => {
                    if let Some(tu) = v["start"].get("toolUse") {
                        blocks.insert(i, json!({"toolUse": {"toolUseId": tu["toolUseId"], "name": tu["name"], "input": {}}}));
                    }
                }
                Some("contentBlockDelta") => {
                    let d = &v["delta"];
                    if let Some(t) = d["text"].as_str() {
                        let b = blocks.entry(i).or_insert_with(|| json!({"text": ""}));
                        let cur = b["text"].as_str().unwrap_or("").to_string() + t;
                        b["text"] = json!(cur);
                        text.push_str(t);
                        emit(Ev::Delta(t.to_string()));
                    } else if let Some(p) = d["toolUse"]["input"].as_str() {
                        inputs.entry(i).or_default().push_str(p);
                    }
                }
                Some("messageStop") => stop = v["stopReason"].as_str().unwrap_or("").to_string(),
                Some("metadata") => usage(&v),
                _ => {}
            }
        }
        for (i, s) in inputs {
            if let Some(b) = blocks.get_mut(&i) {
                b["toolUse"]["input"] = serde_json::from_str(if s.is_empty() { "{}" } else { &s }).unwrap_or_else(|_| json!({}));
            }
        }
        *cut = stop == "max_tokens";
        let content: Vec<Value> = blocks.into_values().filter(|b| b.get("text").map_or(true, |t| !t.as_str().unwrap_or("").trim().is_empty())).collect();
        if content.is_empty() {
            // never an empty assistant message (Converse rejects the next call); silent after tool rounds
            let stuck = json!([{"text": crate::core::engine::STUCK}]);
            return if round == 0 { crate::core::engine::stuck(messages, stuck, emit) } else {
                messages.push(json!({"role": "assistant", "content": stuck}));
                Ok(())
            };
        }
        messages.push(json!({"role": "assistant", "content": content.clone()}));
        let tool_uses: Vec<&Value> = content.iter().filter_map(|b| b.get("toolUse")).collect();
        let more = stop == "tool_use" && !tool_uses.is_empty();
        crate::core::engine::after_message(&text, more, emit);
        if !more {
            return Ok(());
        }
        let mut results = Vec::new();
        for tu in tool_uses {
            let out = sandbox.dispatch(tu["name"].as_str().unwrap_or(""), &tu["input"]);
            results.push(json!({"toolResult": {"toolUseId": tu["toolUseId"], "content": [{"text": out}]}}));
        }
        messages.push(json!({"role": "user", "content": results}));
    }
    crate::core::engine::stuck(messages, json!([{"text": crate::core::engine::STUCK}]), emit)
}

/// The metadata event's usage -> this turn's metrics (input incl. cache read / write). Twin: python converse usage.
/// Bedrock Converse takes a cachePoint for Claude and Nova models only (AWS prompt-caching docs, 2026-11). Twin: python
/// engine.converse_caches.
pub fn caches(model: &str) -> bool {
    let m = model.to_lowercase();
    m.contains("anthropic.") || m.contains("amazon.nova")
}

fn usage(v: &Value) {
    let u = &v["usage"];
    let n = |k: &str| u[k].as_u64().unwrap_or(0);
    let inp = u["inputTokens"].as_u64().map(|i| i + n("cacheReadInputTokens") + n("cacheWriteInputTokens"));
    crate::core::metrics::usage_c(inp, u["outputTokens"].as_u64(), u["cacheReadInputTokens"].as_u64());
}

/// One short ConverseStream reply with no tools (New Game dice; see engine::complete).
pub fn complete(cfg: &Config, http: &reqwest::blocking::Client, system: &str, user: &str, max_tokens: u32) -> Result<String, String> {
    stream_chat(cfg, http, system, &[json!({"role": "user", "content": user})], max_tokens, None, None, &mut |_| {}, &mut false)
}

/// One ConverseStream call over plain {role, content: text} messages (pipeline roles, New Game dice); each text piece
/// to `on`, the whole text back; `cut` = it stopped at the token limit. tool = (name, json schema, the session's "this
/// model takes a forced tool" flag): while the flag holds, one forced tool whose input is the schema is the structured
/// reply (Bedrock has no response_format) and its streamed input is the text; a call refused naming the tool clears
/// the flag and is asked again without (parse + lenient repair instead). Twin: python _once (converse branch).
#[allow(clippy::too_many_arguments)]
pub fn stream_chat(cfg: &Config, http: &reqwest::blocking::Client, system: &str, messages: &[Value], max_tokens: u32,
                   tool: Option<(&str, &Value, &std::sync::atomic::AtomicBool)>, full: Option<(&str, &[Value])>, on: &mut dyn FnMut(&str),
                   cut: &mut bool) -> Result<String, String> {
    use std::sync::atomic::Ordering::Relaxed;
    let msgs: Vec<Value> = messages.iter().map(|m| json!({"role": m["role"], "content": [{"text": m["content"]}]})).collect();
    // token-cuts.md cut 1: a cache checkpoint after the (stable) system on the models Bedrock caches for (Claude, Nova);
    // other models (Qwen, ...) have no explicit prompt caching on Converse: nothing extra is sent
    let mut sys = vec![json!({"text": system})];
    if caches(&cfg.model) { sys.push(json!({"cachePoint": {"type": "default"}})); }
    let mut body = json!({"system": sys, "messages": msgs, "inferenceConfig": {"maxTokens": max_tokens}});
    let tool = tool.filter(|t| t.2.load(Relaxed));
    if let Some((name, schema, _)) = tool {
        body["toolConfig"] = json!({"tools": [{"toolSpec": {"name": name, "description": "Reply with the result.", "inputSchema": {"json": schema}}}],
                                    "toolChoice": {"tool": {"name": name}}});
    }
    let mut resp = match converse_stream_call(cfg, &body, http) {
        Err(e) if tool.is_some() && e.to_lowercase().contains("tool") => {
            tool.map(|t| t.2.store(false, Relaxed)); // this model takes no forced tool (session)
            body.as_object_mut().map(|o| o.remove("toolConfig"));
            if let Some((s, m)) = full { // the prompt WITH its schema text (token-cuts.md cut 6 left it out for the tool)
                body["system"][0]["text"] = json!(s);
                body["messages"] = json!(m.iter().map(|m| json!({"role": m["role"], "content": [{"text": m["content"]}]})).collect::<Vec<_>>());
            }
            converse_stream_call(cfg, &body, http)?
        }
        r => r?,
    };
    let mut text = String::new();
    let t0 = std::time::Instant::now();
    while let Some((h, payload)) = read_frame(&mut resp)? {
        crate::core::engine::live(t0)?; // phase6-robustness.md: Esc / the overall reply cap
        let v: Value = serde_json::from_slice(&payload).unwrap_or(Value::Null);
        if h.get(":message-type").map(String::as_str) == Some("exception") {
            return Err(format!("Bedrock {}: {}", h.get(":exception-type").cloned().unwrap_or_default(),
                               v["message"].as_str().unwrap_or("stream error")));
        }
        match h.get(":event-type").map(String::as_str) {
            Some("contentBlockDelta") => if let Some(t) = v["delta"]["text"].as_str().filter(|t| !t.is_empty())
                .or(v["delta"]["toolUse"]["input"].as_str().filter(|t| !t.is_empty())) {
                text.push_str(t);
                on(t);
            },
            Some("messageStop") => *cut = v["stopReason"] == "max_tokens",
            Some("metadata") => usage(&v),
            _ => {}
        }
    }
    Ok(text)
}

/// Unit-asserts the SigV4 primitives against AWS's `get-vanilla` vector. Called from the
/// app's --selftest (also covered by `cargo test`).
pub fn selftest() {
    run_get_vanilla();
    println!("bedrock sigv4 selftest ok (get-vanilla vector)");
}

/// AWS SigV4 `get-vanilla` test-suite vector. The canonical request there is a GET with a
/// single `host` header; our `sign()` is POST-with-fixed-headers, so we check the shared
/// primitives (string-to-sign, signing key, signature) directly against the published values.
fn run_get_vanilla() {
    let secret = "wJalrXUtnFEMI/K7MDENG+bPxRfiCYEXAMPLEKEY";
    let region = "us-east-1";
    let service = "service";
    let amz_date = "20150830T123600Z";
    let date_stamp = "20150830";

    // Published get-vanilla canonical request:
    //   GET\n/\n\nhost:example.amazonaws.com\nx-amz-date:20150830T123600Z\n\n
    //   host;x-amz-date\ne3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
    let canonical_request = "GET\n/\n\nhost:example.amazonaws.com\nx-amz-date:20150830T123600Z\n\nhost;x-amz-date\ne3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855";
    let cr_hash = sha256_hex(canonical_request.as_bytes());
    assert_eq!(
        cr_hash, "bb579772317eb040ac9ed261061d46c1f17a8133879d6129b6e1c25292927e63",
        "canonical-request hash mismatch"
    );

    let scope = format!("{date_stamp}/{region}/{service}/aws4_request");
    let string_to_sign = format!("{ALGO}\n{amz_date}\n{scope}\n{cr_hash}");
    assert_eq!(
        string_to_sign,
        "AWS4-HMAC-SHA256\n20150830T123600Z\n20150830/us-east-1/service/aws4_request\nbb579772317eb040ac9ed261061d46c1f17a8133879d6129b6e1c25292927e63",
        "string-to-sign mismatch"
    );

    let k_date = hmac(format!("AWS4{secret}").as_bytes(), date_stamp.as_bytes());
    let k_region = hmac(&k_date, region.as_bytes());
    let k_service = hmac(&k_region, service.as_bytes());
    let k_signing = hmac(&k_service, b"aws4_request");
    let signature = hex::encode(hmac(&k_signing, string_to_sign.as_bytes()));
    // Verified three independent ways (this code, openssl HMAC chain, openssl canonical
    // rebuild) to agree on this value for the get-vanilla vector. NOTE: the signature
    // quoted in the task prompt (…aec0ff06acbf0) is a transcription slip — the first 42
    // hex match; the true tail is …aae1d763fbf31.
    assert_eq!(
        signature, "5fa00fa31553b73ebf1942676e86291e8372ff2a2260956d9b8aae1d763fbf31",
        "get-vanilla signature mismatch"
    );
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn sigv4_get_vanilla_vector() {
        run_get_vanilla();
    }

    #[test]
    fn event_stream_frames_decode() {
        // build two frames exactly as AWS lays them out, then decode them back
        fn frame(event: &str, payload: &str) -> Vec<u8> {
            let mut h = Vec::new();
            for (k, v) in [(":event-type", event), (":message-type", "event")] {
                h.push(k.len() as u8); h.extend(k.as_bytes()); h.push(7);
                h.extend((v.len() as u16).to_be_bytes()); h.extend(v.as_bytes());
            }
            let total = 12 + h.len() + payload.len() + 4;
            let mut f = Vec::new();
            f.extend((total as u32).to_be_bytes()); f.extend((h.len() as u32).to_be_bytes()); f.extend([0u8; 4]);
            f.extend(&h); f.extend(payload.as_bytes()); f.extend([0u8; 4]);
            f
        }
        let mut bytes = frame("contentBlockDelta", r#"{"contentBlockIndex":0,"delta":{"text":"Rain "}}"#);
        bytes.extend(frame("messageStop", r#"{"stopReason":"end_turn"}"#));
        let mut r = std::io::Cursor::new(bytes);
        let (h, p) = read_frame(&mut r).unwrap().unwrap();
        assert_eq!(h[":event-type"], "contentBlockDelta");
        assert_eq!(serde_json::from_slice::<Value>(&p).unwrap()["delta"]["text"], "Rain ");
        let (h, _) = read_frame(&mut r).unwrap().unwrap();
        assert_eq!(h[":event-type"], "messageStop");
        assert!(read_frame(&mut r).unwrap().is_none());
    }

    #[test]
    fn profile_ids_filters_and_sorts() {
        let v = json!({"inferenceProfileSummaries": [
            {"inferenceProfileId": "us.meta.llama3-70b"},
            {"inferenceProfileId": "us.anthropic.claude-sonnet-4-5-20250929-v1:0"},
            {"inferenceProfileId": "us.anthropic.claude-haiku-4-5-20251001-v1:0"},
            {"inferenceProfileId": "us.qwen.qwen3-32b-v1:0"}]});
        assert_eq!(profile_ids(&v), vec!["us.anthropic.claude-haiku-4-5-20251001-v1:0", "us.anthropic.claude-sonnet-4-5-20250929-v1:0", "us.qwen.qwen3-32b-v1:0"]);
    }

    #[test]
    fn get_with_query_signs_the_query() {
        // the query is part of the canonical request -> different query, different signature
        let a = sign_req("GET", "a=1", "AK", "SK", "us-east-1", "bedrock", "h", "/x", "application/json", "20150830T123600Z", "20150830", &sha256_hex(b""));
        let b = sign_req("GET", "a=2", "AK", "SK", "us-east-1", "bedrock", "h", "/x", "application/json", "20150830T123600Z", "20150830", &sha256_hex(b""));
        assert_ne!(a.0, b.0);
        // the POST wrapper still produces exactly what it did before
        assert_eq!(sign("AK", "SK", "r", "s", "h", "/", "t", "d", "ds", "p").0, sign_req("POST", "", "AK", "SK", "r", "s", "h", "/", "t", "d", "ds", "p").0);
    }

    #[test]
    fn sign_end_to_end_signature_matches_primitives() {
        // Feed get-vanilla's secret/date/region/service through sign() and confirm the
        // Authorization header's Signature equals an independent recompute over sign()'s
        // own canonical request — i.e. the HMAC chain inside sign() is wired correctly.
        let (auth, cr_hash) = sign(
            "AKIDEXAMPLE",
            "wJalrXUtnFEMI/K7MDENG+bPxRfiCYEXAMPLEKEY",
            "us-east-1",
            "service",
            "example.amazonaws.com",
            "/",
            "application/json",
            "20150830T123600Z",
            "20150830",
            &sha256_hex(b""),
        );
        let scope = "20150830/us-east-1/service/aws4_request";
        let sts = format!("{ALGO}\n20150830T123600Z\n{scope}\n{cr_hash}");
        let k_date = hmac(b"AWS4wJalrXUtnFEMI/K7MDENG+bPxRfiCYEXAMPLEKEY", b"20150830");
        let k_region = hmac(&k_date, b"us-east-1");
        let k_service = hmac(&k_region, b"service");
        let k_signing = hmac(&k_service, b"aws4_request");
        let expect = hex::encode(hmac(&k_signing, sts.as_bytes()));
        assert!(auth.contains(&format!("Signature={expect}")), "auth={auth}");
    }

    #[test]
    fn utc_stamps_known_epoch() {
        // 1440938160 = 2015-08-30T12:36:00Z (the get-vanilla timestamp).
        let (amz, stamp) = utc_stamps(1_440_938_160);
        assert_eq!(amz, "20150830T123600Z");
        assert_eq!(stamp, "20150830");
    }

    #[test]
    fn model_id_percent_encodes_colon() {
        assert_eq!(
            encode_model_id("us.anthropic.claude-sonnet-4-5-20250929-v1:0"),
            "us.anthropic.claude-sonnet-4-5-20250929-v1%3A0"
        );
    }
}
