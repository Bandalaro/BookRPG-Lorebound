//! Per-turn metrics log (v2-C): one JSON line per player turn appended to ~/.rpgtui/metrics.log, never the UI.
//! Twin: python rpgtui/core/metrics.py. Counters are thread-local: a turn runs start-to-finish on one thread.
use serde_json::{json, Value};
use std::cell::RefCell;
use std::path::Path;
use std::sync::atomic::{AtomicUsize, Ordering};

#[derive(Default)]
struct Turn {
    rounds: usize,
    tools: Vec<String>,
    prompt_chars_max: usize,
    block_files: usize,
    /// Ollama num_ctx sent / largest prompt_eval_count reported (stage 3); null off Ollama / unknown
    ctx: Option<u64>,
    prompt_tokens: Option<u64>,
    /// pipeline (stage 4): secs per role, the plan-repair round ran, the turn fell back to app mode
    roles: serde_json::Map<String, Value>,
    repair: bool,
    fallback: bool,
    /// crew mode: small | medium | full (agent-crew.md)
    crew: String,
    /// why the Director's plan failed (repair / fallback), "" = it parsed; the fields the lenient parse repaired
    plan_error: String,
    plan_fixed: Vec<String>,
    /// provider-reported usage summed over the turn's calls (None = never reported); the campaign slug. tokens.rs reads both
    tokens_in: Option<u64>,
    tokens_out: Option<u64>,
    /// token-cuts.md: of tokens_in, the part served from the provider's prompt cache; one {role, in, out, cached} per call
    tokens_cached: Option<u64>,
    tok_calls: Vec<Value>,
    campaign: String,
    /// referee.md must-fix 5: secs from send() start to the first non-blank streamed text (None = none)
    first: Option<f64>,
    /// low-end phase A: native Ollama calls (lowend::call_record), /api/ps after the first one, the single call's
    /// repairs, the local profile name. Twin: python Turn.calls / gpu / single / line profile.
    calls: Vec<Value>,
    gpu: Option<Value>,
    ps_tried: bool,
    single: Option<Value>,
    /// expressive pack: {cliches, dialogue, filled} (local profile only). Twin: python Turn.expressive
    expressive: Option<Value>,
    /// test 1b: the Scene Writer repair {faults, after, kept} (crew turns). Twin: python Turn.scene_fix
    scene_fix: Option<Value>,
    profile: String,
    /// the engine's own notes [kind, text]: opening, recall ... (the first 20). Twin: python Turn.events
    events: Vec<Value>,
}

thread_local! { static ROLE: RefCell<String> = RefCell::new("call".into()); }
static IDLE: std::sync::Mutex<Vec<Value>> = std::sync::Mutex::new(Vec::new());

/// The role of this thread's next model calls (calls[].role). Twin: python metrics.role.
pub fn set_role(name: &str) {
    ROLE.with(|r| *r.borrow_mut() = name.to_string());
}

/// One native Ollama call ended (its final chunk). Returns true the first time this turn (the caller asks /api/ps).
pub fn call(done: &Value) -> bool {
    let role = ROLE.with(|r| r.borrow().clone());
    CUR.with(|c| {
        let mut c = c.borrow_mut();
        c.calls.push(crate::ai::lowend::call_record(&role, done));
        !std::mem::replace(&mut c.ps_tried, true)
    })
}

pub fn gpu(v: Option<Value>) {
    CUR.with(|c| c.borrow_mut().gpu = v);
}

pub fn expressive(v: Value) {
    CUR.with(|c| c.borrow_mut().expressive = Some(v));
}

pub fn scene_fix(v: Value) {
    CUR.with(|c| c.borrow_mut().scene_fix = Some(v));
}

pub fn single(v: Value) {
    CUR.with(|c| c.borrow_mut().single = Some(v));
}

pub fn profile(name: &str) {
    CUR.with(|c| c.borrow_mut().profile = name.trim().to_lowercase());
}

/// One engine note for the log line's events, [kind, text[:200]], the first 20 kept (paid GUI round 1: python used to
/// drop them). Twin: python Turn.event's custom kinds.
pub fn event(kind: &str, text: &str) {
    CUR.with(|c| {
        let mut c = c.borrow_mut();
        if c.events.len() < 20 {
            c.events.push(json!([kind, text.chars().take(200).collect::<String>()]));
        }
    });
}

/// The idle wave's calls (its own thread's turn): the next turn's line carries them (idle_calls).
pub fn stash_idle() {
    // Ollama timings, else the API calls' tokens (token-cuts.md). Twin: python stash_idle(side.calls or side.tok_calls)
    let calls = CUR.with(|c| { let mut c = c.borrow_mut(); let a = std::mem::take(&mut c.calls); if a.is_empty() { std::mem::take(&mut c.tok_calls) } else { a } });
    if let Ok(mut i) = IDLE.lock() { *i = calls; }
}

fn take_idle() -> Vec<Value> {
    IDLE.lock().map(|mut i| std::mem::take(&mut *i)).unwrap_or_default()
}

/// The turn's first shown text arrived `secs` after send() started (kept only the first time). Twin: python Turn.first.
pub fn first(secs: f64) {
    CUR.with(|c| {
        let mut c = c.borrow_mut();
        if c.first.is_none() {
            c.first = Some(secs);
        }
    });
}

/// A worker thread's counters (crew wave 1 runs agents on their own threads): `take` there, `merge` on the turn's.
pub struct Part(Turn);

pub fn take() -> Part {
    Part(CUR.with(|c| std::mem::take(&mut *c.borrow_mut())))
}

pub fn merge(p: Part) {
    let p = p.0;
    CUR.with(|c| {
        let mut c = c.borrow_mut();
        c.rounds += p.rounds;
        c.prompt_chars_max = c.prompt_chars_max.max(p.prompt_chars_max);
        c.repair |= p.repair;
        if p.ctx.is_some() { c.ctx = p.ctx; }
        if let Some(t) = p.prompt_tokens { c.prompt_tokens = Some(c.prompt_tokens.unwrap_or(0).max(t)); }
        c.roles.extend(p.roles);
        if !p.plan_error.is_empty() { c.plan_error = p.plan_error; }
        c.plan_fixed.extend(p.plan_fixed);
        if let Some(t) = p.tokens_in { c.tokens_in = Some(c.tokens_in.unwrap_or(0) + t); }
        if let Some(t) = p.tokens_out { c.tokens_out = Some(c.tokens_out.unwrap_or(0) + t); }
        if let Some(t) = p.tokens_cached { c.tokens_cached = Some(c.tokens_cached.unwrap_or(0) + t); }
        c.tok_calls.extend(p.tok_calls);
        c.calls.extend(p.calls);
        if c.gpu.is_none() { c.gpu = p.gpu; }
        c.ps_tried |= p.ps_tried;
        if p.single.is_some() { c.single = p.single; }
        if p.expressive.is_some() { c.expressive = p.expressive; }
        if p.scene_fix.is_some() { c.scene_fix = p.scene_fix; }
    });
}

/// One model call's reported usage (None = not reported). Twin: python Turn.usage.
#[allow(dead_code)]
pub fn usage(tokens_in: Option<u64>, tokens_out: Option<u64>) {
    usage_c(tokens_in, tokens_out, None)
}

/// `usage` + the input tokens read from the provider's prompt cache (token-cuts.md). Twin: python Turn.usage(.., cached).
pub fn usage_c(tokens_in: Option<u64>, tokens_out: Option<u64>, cached: Option<u64>) {
    let role = ROLE.with(|r| r.borrow().clone());
    CUR.with(|c| {
        let mut c = c.borrow_mut();
        if tokens_in.is_some() || tokens_out.is_some() {
            c.tok_calls.push(serde_json::json!({"role": role, "in": tokens_in, "out": tokens_out, "cached": cached}));
        }
        if let Some(t) = cached { c.tokens_cached = Some(c.tokens_cached.unwrap_or(0) + t); }
        if let Some(t) = tokens_in { c.tokens_in = Some(c.tokens_in.unwrap_or(0) + t); }
        if let Some(t) = tokens_out { c.tokens_out = Some(c.tokens_out.unwrap_or(0) + t); }
    });
}

/// The campaign slug this turn plays in (tokens.rs totals by it).
#[allow(dead_code)]
pub fn campaign(slug: &str) {
    CUR.with(|c| c.borrow_mut().campaign = slug.to_string());
}

pub fn crew(size: &str) {
    CUR.with(|c| c.borrow_mut().crew = size.to_string());
}

thread_local! { static CUR: RefCell<Turn> = RefCell::new(Turn::default()); }
static TURN_NO: AtomicUsize = AtomicUsize::new(0);

/// Start a player turn: reset the counters.
pub fn begin() {
    CUR.with(|c| *c.borrow_mut() = Turn::default());
}

/// One model call: `body` is the request sent (same size rule as compaction::log_prompt).
pub fn round(body: &Value) {
    let sys = body["system"].as_str().or(body["system"][0]["text"].as_str()).map_or(0, |s| s.chars().count());
    let size = sys + body["messages"].to_string().chars().count();
    CUR.with(|c| {
        let mut c = c.borrow_mut();
        c.rounds += 1;
        c.prompt_chars_max = c.prompt_chars_max.max(size);
    });
}

/// Files an app-driven @@SAVE block wrote (ERROR lines not counted). Twin: python Turn.block_files.
pub fn block_files(n: usize) {
    CUR.with(|c| c.borrow_mut().block_files += n);
}

/// A native Ollama round: the num_ctx sent and the server's prompt_eval_count (when it reported one).
pub fn ollama(ctx: u64, prompt_tokens: Option<u64>) {
    CUR.with(|c| {
        let mut c = c.borrow_mut();
        c.ctx = Some(ctx);
        if let Some(p) = prompt_tokens { c.prompt_tokens = Some(c.prompt_tokens.unwrap_or(0).max(p)); }
    });
}

/// Pipeline: one role's wall seconds (2 decimals, as python round(v, 2)).
pub fn role(name: &str, secs: f64) {
    CUR.with(|c| { c.borrow_mut().roles.insert(name.into(), json!((secs * 100.0).round() / 100.0)); });
}

/// Pipeline: the plan-repair round ran / the plan stayed bad and the turn ran in app mode.
pub fn repair() {
    CUR.with(|c| c.borrow_mut().repair = true);
}
/// The Director's plan failed: the first error, then " | after repair: <error>" when the repair failed too.
pub fn plan_error(add: &str) {
    CUR.with(|c| c.borrow_mut().plan_error.push_str(add));
}
/// Fields the lenient plan parse repaired (pipeline::coerce notes).
pub fn plan_fixed(notes: Vec<String>) {
    CUR.with(|c| c.borrow_mut().plan_fixed.extend(notes));
}
pub fn fallback() {
    CUR.with(|c| c.borrow_mut().fallback = true);
}

/// One tool call, in call order.
pub fn tool(name: &str) {
    CUR.with(|c| c.borrow_mut().tools.push(name.to_string()));
}

/// Scene key after the turn: `"{scene}|{hud::place(position)}"` from STATE.md, lower-cased and
/// whitespace-collapsed; "" with no campaign / no STATE (setup). Twin: python compaction.scene_key.
/// ponytail: rs-A's compaction twin may replace this; same readers (validate::state_map + hud) either way.
pub fn scene_key(campaign: Option<&Path>) -> String {
    let Some(dir) = campaign.filter(|c| crate::core::store::is_file(&c.join("STATE.md"))) else { return String::new() };
    let st = crate::core::validate::state_map(dir);
    let get = |k: &str| crate::ui::hud::strip_tags(crate::core::validate::map_get(&st, k).unwrap_or(""));
    let key = format!("{}|{}", get("scene"), crate::ui::hud::place(&get("position"))).to_lowercase();
    key.split_whitespace().collect::<Vec<_>>().join(" ")
}

/// Close the turn and build its log line.
#[allow(clippy::too_many_arguments)]
pub fn finish(provider: &str, model: &str, nudge: bool, saved: bool, prose_chars: usize, scene: &str, secs: f64, mode: &str) -> String {
    let n = TURN_NO.fetch_add(1, Ordering::Relaxed) + 1;
    let t = CUR.with(|c| std::mem::take(&mut *c.borrow_mut()));
    json!({
        "ts": local_iso(), "app": "rust", "provider": provider, "model": model, "turn": n,
        "rounds": t.rounds, "tools": t.tools, "nudge": nudge, "saved": saved,
        "prompt_chars_max": t.prompt_chars_max, "prose_chars": prose_chars, "scene": scene,
        "secs": (secs * 100.0).round() / 100.0, "first_secs": t.first.map(|f| (f * 100.0).round() / 100.0), "mode": mode, "block_files": t.block_files,
        "ctx": t.ctx, "prompt_tokens": t.prompt_tokens, "roles": t.roles, "repair": t.repair, "fallback": t.fallback, "crew": t.crew,
        "plan_error": t.plan_error, "plan_fixed": t.plan_fixed.iter().take(20).collect::<Vec<_>>(),
        "campaign": t.campaign, "tokens_in": t.tokens_in, "tokens_out": t.tokens_out, "tokens_cached": t.tokens_cached, "tok_calls": t.tok_calls,
        "calls": t.calls, "gpu": t.gpu, "idle_calls": take_idle(), "single": t.single.unwrap_or_else(|| json!({})), "expressive": t.expressive.unwrap_or_else(|| json!({})), "scene_fix": t.scene_fix.unwrap_or_else(|| json!({})),
        "profile": t.profile, "events": t.events,
    })
    .to_string()
}

/// Append one line to ~/.rpgtui/metrics.log (tests keep it in memory instead).
pub fn append(line: &str) {
    #[cfg(test)]
    LAST.with(|l| *l.borrow_mut() = line.to_string());
    #[cfg(not(test))]
    {
        use std::io::Write;
        let Some(home) = crate::core::config::user_home() else { return };
        let dir = home.join(".rpgtui");
        let _ = std::fs::create_dir_all(&dir);
        if let Ok(mut f) = std::fs::OpenOptions::new().create(true).append(true).open(dir.join("metrics.log")) {
            let _ = writeln!(f, "{line}");
        }
    }
}

#[cfg(test)]
thread_local! { pub static LAST: RefCell<String> = RefCell::new(String::new()); }

/// Local wall time as "YYYY-MM-DDTHH:MM:SS" (python: datetime.now().isoformat(timespec="seconds")).
pub fn local_iso() -> String {
    #[cfg(windows)]
    {
        #[repr(C)]
        struct SystemTime([u16; 8]); // year, month, weekday, day, hour, min, sec, ms
        extern "system" {
            fn GetLocalTime(t: *mut SystemTime);
        }
        let mut t = SystemTime([0; 8]);
        unsafe { GetLocalTime(&mut t) };
        let s = t.0;
        format!("{:04}-{:02}-{:02}T{:02}:{:02}:{:02}", s[0], s[1], s[3], s[4], s[5], s[6])
    }
    #[cfg(not(windows))]
    {
        // ponytail: unix seconds off Windows (no tz without a dep); the app ships for Windows.
        std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0).to_string()
    }
}

#[cfg(test)]
mod tests {
    #[test]
    fn scene_key_from_state() {
        let d = std::env::temp_dir().join(format!("rpgtui-metrics-{}", std::process::id()));
        std::fs::create_dir_all(&d).unwrap();
        std::fs::write(d.join("STATE.md"), "| field | value |\n|---|---|\n| scene | The  Gate |\n| position | location=Old Mill, posture=standing |\n").unwrap();
        assert_eq!(super::scene_key(Some(&d)), "the gate|old mill"); // same vector as python metrics self-test
        assert_eq!(super::scene_key(None), "");
        let _ = std::fs::remove_dir_all(&d);
    }
}
