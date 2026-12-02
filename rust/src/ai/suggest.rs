//! New Game dice (docs/features/new-game-dice.md): one short NON-tool, non-GM call that invents a value
//! for one Character Forge field. Twin: python/rpgtui/ai/suggest.py — same prompts + cleanup (shared JSON).
use crate::core::config::Config;
use serde_json::Value;
use std::hash::{BuildHasher, Hasher};

const PROMPTS: &str = include_str!("../../../python/rpgtui/data/suggest_prompts.json");

/// The 9 AI dice fields, in form order (= the JSON's order).
pub const FIELDS: [&str; 9] = ["own-genre", "camp-name", "pitch", "hero-name", "hero-role", "hero-age", "hero-look", "hero-personality", "hero-goal"];
pub const NOT_CONFIGURED: &str = "Set up a provider in Settings (ctrl+s) to roll ideas.";

fn prompts() -> Value {
    crate::ai::prompts::resolve_tree(serde_json::from_str(PROMPTS).expect("suggest_prompts.json parses"))
}

/// A provider is set up enough to call (same test the game uses: key / base URL + model).
pub fn configured(cfg: &Config) -> bool {
    cfg.is_ready()
}

/// Uniform-ish random in 0..n from the stdlib's per-instance random hasher keys (no rand crate).
pub fn rand_below(n: usize) -> usize {
    let mut h = std::collections::hash_map::RandomState::new().build_hasher();
    h.write_u128(std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |d| d.as_nanos()));
    (h.finish() % n.max(1) as u64) as usize
}

/// The New Game label from either the label or the content_rating value (unknown = Standard).
pub fn rating_text(r: &str) -> &'static str {
    crate::core::validate::RATINGS.iter().find(|(v, t, _)| r == *v || r == *t).map_or("Standard", |x| x.1)
}

/// (system, user, max_tokens) for one field. `filled` = (field id, value) of the form.
pub fn build(field: &str, genre: &str, rating: &str, filled: &[(&str, String)], previous: &str, nonce: u32) -> Result<(String, String, u32), String> {
    let p = prompts();
    let f = &p["fields"][field];
    if f.is_null() {
        return Err(format!("unknown field {field}"));
    }
    let labels = &p["context_labels"];
    let lines: Vec<String> = filled.iter()
        .filter(|(id, v)| *id != field && !v.trim().is_empty())
        .filter_map(|(id, v)| labels[*id].as_str().map(|l| format!("- {l}: {}", v.trim())))
        .collect();
    let filled = if lines.is_empty() { "(nothing yet)".to_string() } else { lines.join("\n") };
    let previous = if previous.trim().is_empty() { "(none)" } else { previous.trim() };
    let user = p["user"].as_str().unwrap_or("")
        .replace("{genre}", genre)
        .replace("{rating}", rating_text(rating))
        .replace("{filled}", &filled)
        .replace("{previous}", previous)
        .replace("{nonce}", &nonce.to_string())
        .replace("{label}", f["label"].as_str().unwrap_or(field))
        .replace("{instruction}", f["instruction"].as_str().unwrap_or(""));
    Ok((p["system"].as_str().unwrap_or("").to_string(), user, p["max_tokens"].as_u64().unwrap_or(80) as u32))
}

/// The JSON's "cleanup" rule: first non-empty line, no markdown, no 'Label:' prefix, no wrapping quotes,
/// cut to max_chars at a word boundary. Empty -> error.
pub fn cleanup(field: &str, reply: &str) -> Result<String, String> {
    let p = prompts();
    let max = p["max_chars"].as_u64().unwrap_or(160) as usize;
    let line = reply.lines().map(str::trim).find(|l| !l.is_empty()).unwrap_or("");
    let mut s: String = line.chars().filter(|c| !matches!(c, '*' | '_' | '#' | '`')).collect::<String>().trim().to_string();
    for label in [&p["fields"][field]["label"], &p["context_labels"][field]].iter().filter_map(|l| l.as_str()) {
        let pre = format!("{label}:");
        if s.len() >= pre.len() && s.is_char_boundary(pre.len()) && s[..pre.len()].eq_ignore_ascii_case(&pre) {
            s = s[pre.len()..].trim().to_string();
        }
    }
    const Q: [char; 6] = ['"', '\'', '\u{201c}', '\u{201d}', '\u{2018}', '\u{2019}'];
    if s.starts_with(Q) {
        s = s.trim_matches(Q).trim().to_string();
    }
    if s.chars().count() > max {
        let cut: String = s.chars().take(max).collect();
        s = match cut.rfind(char::is_whitespace) { Some(i) if i > 0 => cut[..i].trim_end_matches([' ', ',', ';', ':', '-']).to_string(), _ => cut };
    }
    if s.is_empty() { Err("the model returned nothing".into()) } else { Ok(s) }
}

/// Invent a value for `field` (one of FIELDS) on the configured provider.
pub fn suggest(cfg: &Config, field: &str, genre: &str, rating: &str, filled: &[(&str, String)], previous: &str) -> Result<String, String> {
    if !configured(cfg) {
        return Err(NOT_CONFIGURED.into());
    }
    let (system, user, max) = build(field, genre, rating, filled, previous, 100_000 + rand_below(900_000) as u32)?;
    let system = crate::memory::guard::rated(&system, &crate::memory::guard::rating_line(rating)); // content-guard.md: rating line
    let reply = crate::core::engine::complete(cfg, &system, &user, max)?;
    cleanup(field, &reply)
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn prompt_building() {
        let filled = [("own-genre", "x".to_string()), ("camp-name", "Jade Debt".to_string()), ("pitch", "  ".to_string()), ("hero-name", "Lin".to_string())];
        let (sys, user, max) = build("hero-name", "Wuxia", "mature-18", &filled, "Lin", 123456).unwrap();
        assert!(sys.starts_with("You invent starting details") && max == 80);
        assert!(user.contains("World / genre: Wuxia\nContent rating: Mature 18+."));
        assert!(user.contains("(stay consistent with these):\n- Campaign: Jade Debt\nDo not repeat"), "{user}");
        assert!(!user.contains("Hero name: Lin") && user.contains("earlier suggestion: Lin\nVariety token: 123456"));
        assert!(user.ends_with("Field to invent: hero name. A name that fits the world: a given name, optionally a family name or an epithet."));
        let (_, user, _) = build("pitch", "Horror", "Standard", &[], "", 1).unwrap();
        assert!(user.contains("Content rating: Standard.") && user.contains(":\n(nothing yet)\n") && user.contains("suggestion: (none)\n"));
        assert!(build("nope", "", "", &[], "", 1).is_err());
    }

    #[test]
    fn cleanup_tricky_replies() {
        let c = |f: &str, r: &str| cleanup(f, r);
        assert_eq!(c("hero-name", "\"Kael Varn\""), Ok("Kael Varn".into()));
        assert_eq!(c("hero-name", "\u{201c}Kael Varn\u{201d}"), Ok("Kael Varn".into()));
        assert_eq!(c("hero-name", "\u{2018}Kael\u{2019}"), Ok("Kael".into()));
        assert_eq!(c("hero-name", "Hero name: Kael"), Ok("Kael".into()));
        assert_eq!(c("hero-name", "HERO NAME: \"Kael\""), Ok("Kael".into()));
        assert_eq!(c("camp-name", "**Campaign title:** The Ember Road"), Ok("The Ember Road".into()));
        assert_eq!(c("camp-name", "# The `Ember` Road"), Ok("The Ember Road".into()));
        assert_eq!(c("pitch", "\n\n  A storm.  \nSecond line"), Ok("A storm.".into()));
        assert_eq!(c("hero-role", "Role: rookie hacker"), Ok("rookie hacker".into()), "context label too");
        assert_eq!(c("hero-name", "Kael 'the Blade'"), Ok("Kael 'the Blade'".into()), "inner quotes kept");
        let long = "word ".repeat(50);
        let out = c("pitch", &long).unwrap();
        assert!(out.chars().count() <= 160 && out.ends_with("word") && !out.ends_with(' '));
        assert_eq!(c("pitch", "  \n \"\" \n"), Err("the model returned nothing".into()));
        assert_eq!(c("pitch", ""), Err("the model returned nothing".into()));
    }

    #[test]
    fn not_configured() {
        let mut cfg = Config::default();
        cfg.anthropic_api_key.clear();
        assert!(!configured(&cfg));
        assert_eq!(suggest(&cfg, "pitch", "", "", &[], ""), Err(NOT_CONFIGURED.into()));
    }

    #[test]
    fn mock_round_trip_anthropic_and_openai() {
        use crate::core::engine::stream_tests::serve;
        // openai: per-config base_url
        let d = |v: Value| format!("data: {v}\n\n");
        let body = [d(json!({"choices":[{"delta":{"content":"Hero name: \u{201c}Kael"}}]})), d(json!({"choices":[{"delta":{"content":" Varn\u{201d}\nextra"}}]})), "data: [DONE]\n\n".into()].concat();
        let mut cfg = Config::default();
        (cfg.provider, cfg.model, cfg.base_url) = ("openai".into(), "m".into(), serve(vec![body]));
        assert_eq!(suggest(&cfg, "hero-name", "Wuxia", "Standard", &[], ""), Ok("Kael Varn".into()));
        // anthropic: ANTHROPIC_BASE_URL, serialized with the engine stream test
        let _g = crate::core::engine::ENV_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        let ev = |v: Value| format!("event: x\ndata: {v}\n\n");
        let body = [ev(json!({"type":"content_block_start","index":0,"content_block":{"type":"text","text":""}})),
            ev(json!({"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":"**The Ember"}})),
            ev(json!({"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":" Road**"}})),
            ev(json!({"type":"message_stop"}))].concat();
        std::env::set_var("ANTHROPIC_BASE_URL", serve(vec![body]));
        let mut cfg = Config::default();
        (cfg.model, cfg.anthropic_api_key) = ("m".into(), "x".into());
        let r = suggest(&cfg, "camp-name", "Horror", "Standard", &[], "");
        std::env::remove_var("ANTHROPIC_BASE_URL");
        assert_eq!(r, Ok("The Ember Road".into()));
    }
}
