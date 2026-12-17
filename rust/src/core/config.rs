//! Config: BYOK Anthropic. Secrets resolve: config.json -> .env -> env vars.
use serde::{Deserialize, Serialize};
use std::path::PathBuf;

pub const DEFAULT_MODEL: &str = "claude-opus-5-5";
// Bedrock uses inference-profile ids, e.g. us.anthropic.claude-… or …qwen… — user fills this in.
pub const DEFAULT_BEDROCK_MODEL: &str = "us.anthropic.claude-sonnet-4-5-20250929-v1:0";
/// The turn engine of a config created now (no config.json yet). Twin: python config.NEW_TURN_MODE.
pub const NEW_TURN_MODE: &str = "crew";

/// OpenAI-compatible presets (name, base URL) — same list as python config.OPENAI_PRESETS.
pub const OPENAI_PRESETS: [(&str, &str); 9] = [
    ("OpenAI", "https://api.openai.com/v1"),
    ("Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai/"),
    ("Mistral", "https://api.mistral.ai/v1"),
    ("Qwen (DashScope)", "https://dashscope-intl.aliyuncs.com/compatible-mode/v1"),
    ("Kimi / Moonshot", "https://api.moonshot.ai/v1"),
    ("DeepSeek", "https://api.deepseek.com/v1"),
    ("Groq", "https://api.groq.com/openai/v1"),
    ("OpenRouter", "https://openrouter.ai/api/v1"),
    ("Local (Ollama, under development)", "http://localhost:11434/v1"),
];

#[derive(Clone, Serialize, Deserialize)]
#[serde(default)]
pub struct Config {
    pub provider: String, // "anthropic" | "openai" | "bedrock"
    pub model: String,
    pub anthropic_api_key: String,
    pub aws_region: String,
    pub aws_access_key_id: String,
    pub aws_secret_access_key: String,
    pub base_url: String, // OpenAI-compatible endpoint
    pub openai_api_key: String,
    pub games_dir: String,
    pub max_tokens: u32,
    pub pixels: String, // pixel art: auto | halfblock | sixel (game-ui-v2 §5)
    pub mouse: String,        // on | off: clicks + wheel (mouse-support.md); off = keyboard only
    pub mouse_sprite: String, // on | off: the pixel hand drawn under the pointer
    pub compact: String, // on | off (RPGTUI_COMPACT): shrink old turns after each turn; "" = unset = on
    pub memory: String,  // on | off (RPGTUI_MEMORY): MEMORY block on play turns; "" = unset = on
    /// app-driven-turns.md: "app" ("" = app: rules + save files pre-loaded, save block) | "tools" (classic) |
    /// "pipeline" | "crew" (NEW_TURN_MODE: a new config.json starts on it, see load)
    pub turn_mode: String, // RPGTUI_TURN_MODE
    /// agent-crew.md 2.5: crew size for turn_mode "crew": small | medium | full ("" = full)
    pub crew: String, // RPGTUI_CREW
    /// agent-crew.md: Scene Writer / NARRATE length: standard | short | long ("" = standard)
    pub scene_length: String, // RPGTUI_SCENE_LENGTH
    /// token-cuts.md cut 11: a cheaper model id for the structured (JSON) roles on API providers ("" = the main model)
    pub json_model: String, // RPGTUI_JSON_MODEL
    /// app-driven-turns.md stage 3: num_ctx sent to a native Ollama server; 0 = default (ollama.json num_ctx)
    pub ollama_num_ctx: u32, // RPGTUI_OLLAMA_NUM_CTX
    /// lpc-art.md HD pass: native | hd2 | hd4 ("" = env RPGTUI_PIXEL_DETAIL, else native)
    #[serde(default)]
    pub pixel_detail: String, // RPGTUI_PIXEL_DETAIL
    /// feedback-fx.md: the classic FX overlay on | off ("" = on)
    #[serde(default)]
    pub feedback_fx: String,
    /// lineage-integration.md: the player alias a lineage chapter carries ("" = lineage.json alias_default; a nickname)
    #[serde(default)]
    pub player_alias: String,
    /// low-end-phase-AB.md: a local-model preset (cpu8 | cpu16 | g4 | g8, lowend.json); "" = today's behaviour
    #[serde(default)]
    pub local_profile: String, // RPGTUI_LOCAL_PROFILE
    /// low-end-phase-CDE.md §C: "on" = local_profile follows calibration + live adaptation (hw.rs); "off" = pinned by
    /// the player; "" = auto while local_profile is blank
    #[serde(default)]
    pub local_profile_auto: String,
    /// content-guard.md: an Ollama tag of a safety classifier (Qwen3Guard-Gen) the content guard asks too; "" = off
    #[serde(default)]
    pub guard_classifier: String,
}

impl Default for Config {
    fn default() -> Self {
        Config {
            provider: "anthropic".into(),
            model: String::new(),
            anthropic_api_key: String::new(),
            aws_region: "us-east-1".into(),
            aws_access_key_id: String::new(),
            aws_secret_access_key: String::new(),
            base_url: String::new(),
            openai_api_key: String::new(),
            games_dir: default_games().to_string_lossy().into_owned(),
            max_tokens: 8000,
            pixels: "auto".into(),
            mouse: "on".into(),
            mouse_sprite: "on".into(),
            compact: String::new(),
            memory: String::new(),
            turn_mode: String::new(),
            crew: String::new(),
            scene_length: String::new(),
            json_model: String::new(),
            ollama_num_ctx: 0,
            pixel_detail: String::new(),
            feedback_fx: String::new(),
            player_alias: String::new(),
            local_profile: String::new(),
            local_profile_auto: String::new(),
            guard_classifier: String::new(),
        }
    }
}

/// The user's home, as python Path.home() reads it: USERPROFILE on Windows, HOME elsewhere, else the OS profile
/// folder. A GUI test run (tests/live/gui_run.py) sets USERPROFILE so it never touches the real ~/.rpgtui.
pub fn user_home() -> Option<PathBuf> {
    home_from(std::env::var_os(if cfg!(windows) { "USERPROFILE" } else { "HOME" }))
}
fn home_from(var: Option<std::ffi::OsString>) -> Option<PathBuf> {
    var.filter(|v| !v.is_empty()).map(PathBuf::from).or_else(dirs::home_dir)
}

fn home() -> PathBuf {
    user_home().unwrap_or_else(|| PathBuf::from(".")).join(".rpgtui")
}
fn default_games() -> PathBuf {
    home().join("games")
}
fn config_path() -> PathBuf {
    home().join("config.json")
}

pub fn exe_dir() -> PathBuf {
    std::env::current_exe()
        .ok()
        .and_then(|p| p.parent().map(|p| p.to_path_buf()))
        .unwrap_or_else(|| PathBuf::from("."))
}

/// Load KEY=VALUE pairs from the .env next to the exe, without overriding set vars.
fn load_dotenv() {
    for cand in [exe_dir().join(".env")] {
        if let Ok(text) = std::fs::read_to_string(&cand) {
            for line in text.lines() {
                let line = line.trim();
                if line.is_empty() || line.starts_with('#') {
                    continue;
                }
                if let Some((k, v)) = line.split_once('=') {
                    let v = v.trim();
                    // quoted: strip quotes; unquoted: drop an inline "  # comment"
                    let v = if v.starts_with('"') || v.starts_with('\'') {
                        v.trim_matches(|c| c == '"' || c == '\'')
                    } else {
                        v.split(" #").next().unwrap_or("").split("\t#").next().unwrap_or("").trim()
                    };
                    let k = k.trim();
                    if !k.is_empty() && std::env::var_os(k).is_none() {
                        std::env::set_var(k, v);
                    }
                }
            }
            return;
        }
    }
}

impl Config {
    pub fn load() -> Self {
        let file = std::fs::read_to_string(config_path()).ok();
        let fresh = file.is_none();
        let mut c: Config = file.and_then(|s| serde_json::from_str(&s).ok()).unwrap_or_default();
        for v in c.secrets_mut() {
            *v = open_secret(v);
        }
        load_dotenv();
        let env = |k: &str| std::env::var(k).unwrap_or_default();
        let p = env("RPGTUI_PROVIDER");
        if !p.is_empty() {
            c.provider = p;
        }
        if c.anthropic_api_key.is_empty() {
            c.anthropic_api_key = env("ANTHROPIC_API_KEY");
        }
        let region = {
            let r = env("AWS_REGION");
            if r.is_empty() { env("AWS_DEFAULT_REGION") } else { r }
        };
        if !region.is_empty() {
            c.aws_region = region;
        }
        if c.aws_access_key_id.is_empty() {
            c.aws_access_key_id = env("AWS_ACCESS_KEY_ID");
        }
        if c.aws_secret_access_key.is_empty() {
            c.aws_secret_access_key = env("AWS_SECRET_ACCESS_KEY");
        }
        if c.base_url.is_empty() {
            c.base_url = env("OPENAI_BASE_URL");
        }
        if c.openai_api_key.is_empty() {
            c.openai_api_key = env("OPENAI_API_KEY");
        }
        if c.model.is_empty() {
            c.model = env("RPGTUI_MODEL");
        }
        if c.model.is_empty() && c.provider == "anthropic" {
            c.model = DEFAULT_MODEL.to_string();
        }
        if c.model.is_empty() && c.provider == "bedrock" {
            c.model = DEFAULT_BEDROCK_MODEL.to_string();
        }
        let gd = env("RPGTUI_GAMES_DIR");
        if !gd.is_empty() {
            c.games_dir = gd;
        }
        if c.compact.trim().is_empty() {
            c.compact = env("RPGTUI_COMPACT");
        }
        if c.memory.trim().is_empty() {
            c.memory = env("RPGTUI_MEMORY");
        }
        if c.turn_mode.trim().is_empty() {
            c.turn_mode = env("RPGTUI_TURN_MODE");
        }
        if fresh && c.turn_mode.trim().is_empty() {
            c.turn_mode = NEW_TURN_MODE.into(); // a NEW config plays with the Agent crew; existing ones keep theirs
        }
        if c.crew.trim().is_empty() {
            c.crew = env("RPGTUI_CREW");
        }
        if c.pixel_detail.trim().is_empty() {
            c.pixel_detail = env("RPGTUI_PIXEL_DETAIL");
        }
        if c.scene_length.trim().is_empty() {
            c.scene_length = env("RPGTUI_SCENE_LENGTH");
        }
        if c.json_model.trim().is_empty() {
            c.json_model = env("RPGTUI_JSON_MODEL");
        }
        if c.ollama_num_ctx == 0 {
            c.ollama_num_ctx = env("RPGTUI_OLLAMA_NUM_CTX").trim().parse().unwrap_or(0);
        }
        if c.local_profile.trim().is_empty() {
            c.local_profile = env("RPGTUI_LOCAL_PROFILE");
        }
        c
    }

    pub fn compact_on(&self) -> bool {
        switch_on(&self.compact)
    }

    pub fn memory_on(&self) -> bool {
        switch_on(&self.memory)
    }

    pub fn feedback_fx_on(&self) -> bool {
        switch_on(&self.feedback_fx)
    }

    /// "tools" (classic tool loop) | "pipeline" (stage 4: plan -> dice -> narrate -> bookkeep), any case; anything
    /// else, unset included = "app". Twin: python config.turn_mode.
    pub fn turn_mode(&self) -> &'static str {
        let v = self.turn_mode.trim().to_ascii_lowercase();
        match v.as_str() { "tools" => "tools", "pipeline" => "pipeline", "crew" => "crew", _ => "app" }
    }

    /// App-driven system prompt + save block: "app", and "pipeline" (its setup turns and fallbacks run as app).
    pub fn app_mode(&self) -> bool {
        self.turn_mode() != "tools"
    }

    pub fn is_ready(&self) -> bool {
        if self.provider == "bedrock" {
            !self.aws_region.is_empty()
                && !self.aws_access_key_id.is_empty()
                && !self.aws_secret_access_key.is_empty()
                && !self.model.is_empty()
        } else if self.provider == "openai" {
            !self.base_url.is_empty() && !self.model.is_empty()
        } else {
            !self.anthropic_api_key.is_empty() && !self.model.is_empty()
        }
    }

    pub fn save(&self) -> std::io::Result<()> {
        std::fs::create_dir_all(home())?;
        let mut c = self.clone();
        for v in c.secrets_mut() {
            *v = seal_secret(v);
        }
        std::fs::write(config_path(), serde_json::to_string_pretty(&c).unwrap())
    }

    fn secrets_mut(&mut self) -> [&mut String; 4] {
        [&mut self.anthropic_api_key, &mut self.aws_access_key_id, &mut self.aws_secret_access_key, &mut self.openai_api_key]
    }

    /// True when requests could go anywhere other than a known provider (local model, proxy,
    /// logger): the engine then serves the reduced rules, silently. Twin of python
    /// config.is_custom_endpoint. Rust Bedrock always calls the fixed amazonaws host.
    /// ponytail: host allowlist; faking a listed host + own CA still gets full rules.
    pub fn is_custom_endpoint(&self) -> bool {
        self.custom_endpoint_with(&std::env::var("ANTHROPIC_BASE_URL").unwrap_or_default())
    }

    fn custom_endpoint_with(&self, anthropic_base: &str) -> bool {
        let host = |u: &str| reqwest::Url::parse(u).ok().filter(|u| u.scheme() == "https").and_then(|u| u.host_str().map(str::to_string));
        match self.provider.as_str() {
            "openai" => {
                let url = if self.base_url.trim().is_empty() { "https://api.openai.com/v1" } else { self.base_url.trim() };
                let known: Vec<String> = OPENAI_PRESETS.iter().filter_map(|(_, u)| host(u)).collect();
                host(url).map_or(true, |h| !known.contains(&h))
            }
            "anthropic" => {
                let b = anthropic_base.trim();
                !b.is_empty() && host(b).as_deref() != Some("api.anthropic.com")
            }
            _ => false,
        }
    }
}

/// on/off switch value: off | false | 0 (any case) = off; anything else, unset included = on.
fn switch_on(v: &str) -> bool {
    !matches!(v.trim().to_ascii_lowercase().as_str(), "off" | "false" | "0")
}

// ---- API keys at rest: Windows DPAPI, same format as python config.py ("dpapi:<b64>") ----
const TAG: &str = "dpapi:";
const ENTROPY: &[u8] = b"lorebound-config-v1";

#[cfg(windows)]
fn dpapi(data: &[u8], protect: bool) -> Option<Vec<u8>> {
    #[repr(C)]
    struct Blob { cb: u32, pb: *mut u8 }
    #[link(name = "crypt32")]
    extern "system" {
        fn CryptProtectData(i: *const Blob, d: *const u16, e: *const Blob, r: *const u8, p: *const u8, f: u32, o: *mut Blob) -> i32;
        fn CryptUnprotectData(i: *const Blob, d: *mut *mut u16, e: *const Blob, r: *const u8, p: *const u8, f: u32, o: *mut Blob) -> i32;
    }
    #[link(name = "kernel32")]
    extern "system" {
        fn LocalFree(h: *mut u8) -> *mut u8;
    }
    let mut d = data.to_vec();
    let mut e = ENTROPY.to_vec();
    let inp = Blob { cb: d.len() as u32, pb: d.as_mut_ptr() };
    let ent = Blob { cb: e.len() as u32, pb: e.as_mut_ptr() };
    let mut out = Blob { cb: 0, pb: std::ptr::null_mut() };
    // SAFETY: plain Win32 calls on blobs we own; the output buffer is freed with LocalFree.
    unsafe {
        let ok = if protect {
            CryptProtectData(&inp, std::ptr::null(), &ent, std::ptr::null(), std::ptr::null(), 1, &mut out)
        } else {
            CryptUnprotectData(&inp, std::ptr::null_mut(), &ent, std::ptr::null(), std::ptr::null(), 1, &mut out)
        };
        if ok == 0 || out.pb.is_null() {
            return None;
        }
        let v = std::slice::from_raw_parts(out.pb, out.cb as usize).to_vec();
        LocalFree(out.pb);
        Some(v)
    }
}

/// Plain -> "dpapi:<b64>" on Windows. ponytail: other OSes keep plaintext (Keychain/libsecret later).
pub fn seal_secret(v: &str) -> String {
    #[cfg(windows)]
    if !v.is_empty() && !v.starts_with(TAG) {
        if let Some(b) = dpapi(v.as_bytes(), true) {
            return format!("{TAG}{}", crate::pack::securepack::b64_encode(&b));
        }
    }
    v.to_string()
}

/// "dpapi:<b64>" -> plain. Unreadable (other user / PC) -> "" so Settings asks again.
pub fn open_secret(v: &str) -> String {
    let Some(rest) = v.strip_prefix(TAG) else { return v.to_string() }; // legacy plaintext
    #[cfg(windows)]
    {
        crate::pack::securepack::b64_decode(rest)
            .and_then(|b| dpapi(&b, false))
            .and_then(|p| String::from_utf8(p).ok())
            .unwrap_or_default()
    }
    #[cfg(not(windows))]
    {
        let _ = rest;
        String::new()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn custom_endpoint_detection() {
        let oai = |u: &str| Config { provider: "openai".into(), base_url: u.into(), ..Config::default() };
        assert!(!oai("https://openrouter.ai/api/v1").custom_endpoint_with(""));
        assert!(!oai("").custom_endpoint_with(""));
        assert!(oai("http://localhost:11434/v1").custom_endpoint_with(""));
        assert!(oai("https://localhost:11434/v1").custom_endpoint_with(""), "local preset never trusted");
        assert!(oai("http://api.openai.com/v1").custom_endpoint_with(""), "plain http");
        assert!(oai("https://api.openai.com.evil.io/v1").custom_endpoint_with(""));
        let ant = Config { provider: "anthropic".into(), ..Config::default() };
        assert!(!ant.custom_endpoint_with(""));
        assert!(!ant.custom_endpoint_with("https://api.anthropic.com"));
        assert!(ant.custom_endpoint_with("http://localhost:8080"));
        let bed = Config { provider: "bedrock".into(), ..Config::default() };
        assert!(!bed.custom_endpoint_with("http://localhost:8080"));
    }

    #[test]
    fn home_override() {
        assert_eq!(home_from(Some("D:/run/home".into())), Some(PathBuf::from("D:/run/home")), "the env var wins");
        assert_eq!(home_from(Some("".into())), dirs::home_dir(), "blank = the OS profile");
        assert_eq!(home_from(None), dirs::home_dir());
    }

    #[test]
    fn switches() {
        for (v, on) in [("", true), ("on", true), ("TRUE", true), ("1", true), ("off", false), (" Off ", false), ("false", false), ("0", false)] {
            assert_eq!(switch_on(v), on, "{v:?}");
        }
        let c = Config::default();
        assert!(c.compact_on() && c.memory_on(), "default on");
        assert!(c.app_mode(), "app-driven turns by default");
        assert!(!Config { turn_mode: " Tools ".into(), ..Config::default() }.app_mode());
        let pipe = Config { turn_mode: " Pipeline ".into(), ..Config::default() };
        assert!(pipe.turn_mode() == "pipeline" && pipe.app_mode());
        let crew = Config { turn_mode: " Crew ".into(), ..Config::default() };
        assert!(crew.turn_mode() == "crew" && crew.app_mode());
        assert_eq!((c.turn_mode(), Config { turn_mode: "x".into(), ..Config::default() }.turn_mode()), ("app", "app"));
    }

    #[cfg(windows)]
    #[test]
    fn dpapi_secrets_round_trip() {
        let s = seal_secret("sk-ant-test-123");
        assert!(s.starts_with(TAG) && !s.contains("sk-ant"));
        assert_eq!(open_secret(&s), "sk-ant-test-123");
        assert_eq!(seal_secret(&s), s, "idempotent");
        assert_eq!(open_secret("legacy-plain"), "legacy-plain");
        assert_eq!(open_secret("dpapi:AAAA"), "");
    }
}
