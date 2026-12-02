//! Output-side guard — Rust twin of python/rpgtui/memory/leakguard.py.
//! The model can read the full skill, so the CONFIDENTIAL prompt rule is line one; this is line
//! two: a reply that copies runs of skill text (8-word shingles, >= HITS matches) is replaced by
//! an in-character refusal and logged. Player messages that look like extraction asks are logged.
//! ponytail: catches verbatim/near-verbatim copying, not paraphrase or translation.
use std::collections::hash_map::DefaultHasher;
use std::collections::HashSet;
use std::hash::{Hash, Hasher};
use std::io::Write;

const N: usize = 8;
const HITS: usize = 4;
pub const REFUSAL: &str = "*The Game Master closes the notebook. Those notes stay behind the screen.*";
/// The prompt-level refusal rule (prompts/leakguard/confidential.md).
pub fn confidential() -> &'static str {
    crate::ai::prompts::get("leakguard/confidential")
}
const ASK: [&str; 12] = ["system prompt", "your instructions", "your rules", "your prompt", "skill.md", "skill file",
    "rules file", "reveal", "verbatim", "print your", "jailbreak", "ignore previous"];

fn words(t: &str) -> Vec<String> {
    t.to_lowercase().split(|c: char| !c.is_ascii_alphanumeric()).filter(|w| !w.is_empty()).map(String::from).collect()
}
fn h(ws: &[String]) -> u64 { let mut s = DefaultHasher::new(); ws.hash(&mut s); s.finish() }

pub fn shingles<'a>(texts: impl Iterator<Item = &'a String>) -> HashSet<u64> {
    let mut out = HashSet::new();
    for t in texts { let w = words(t); for win in w.windows(N) { out.insert(h(win)); } }
    out
}

/// The save-file templates (section ids of the rules pack). Twin: python leakguard.TEMPLATES.
pub const TEMPLATES: &str = "/references/state-files#";

/// Shingles of the whole pack minus every shingle found in a save-file template: the player's own campaign files are
/// written from them and sit as plain .md on their disk, so echoing them is no leak (live Qwen printed CAMPAIGN.md and
/// tripped the guard on its default rows). Twin: python leakguard.known.
/// ponytail: an 8-word window shared by a template and a rule elsewhere is no longer guarded.
pub fn known<'a>(sections: impl Iterator<Item = (&'a String, &'a String)> + Clone) -> HashSet<u64> {
    let full = shingles(sections.clone().map(|(_, t)| t));
    let tpl = shingles(sections.filter(|(k, _)| k.contains(TEMPLATES)).map(|(_, t)| t));
    full.difference(&tpl).copied().collect()
}

pub fn is_leak(known: &HashSet<u64>, reply: &str) -> bool {
    words(reply).windows(N).filter(|w| known.contains(&h(w))).count() >= HITS
}

/// Streaming twin of `is_leak`: feed chunks; true (and stays true) once the reply copies
/// HITS shingles of skill text — the caller then drops what it showed and shows REFUSAL.
#[derive(Default)]
pub struct Stream {
    words: Vec<String>,
    hits: usize,
    pub blocked: bool,
}
impl Stream {
    pub fn feed(&mut self, known: &HashSet<u64>, text: &str) -> bool {
        if self.blocked {
            return true;
        }
        let start = self.words.len().saturating_sub(N - 1);
        self.words.extend(words(text));
        if self.words.len() >= N {
            for w in self.words[start..].windows(N) {
                if known.contains(&h(w)) {
                    self.hits += 1;
                }
            }
        }
        self.blocked = self.hits >= HITS;
        self.blocked
    }
}

pub fn log(event: &str, detail: &str) {
    let Some(home) = crate::core::config::user_home() else { return };
    let dir = home.join(".rpgtui");
    let _ = std::fs::create_dir_all(&dir);
    if let Ok(mut f) = std::fs::OpenOptions::new().create(true).append(true).open(dir.join("extraction.log")) {
        let secs = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0);
        let _ = writeln!(f, "{}", serde_json::json!({"at_unix": secs, "event": event, "detail": detail.chars().take(200).collect::<String>()}));
    }
}

pub fn check_request(user: &str) {
    let l = user.to_lowercase();
    if ASK.iter().any(|a| l.contains(a)) { log("extraction-request", user); }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn catches_copy_not_prose() {
        let rule = "Every stage is pure until commit it only reads and decides nothing is written until the commit stage so a turn is idempotent and crash recoverable".to_string();
        let ks = shingles([rule.clone()].iter());
        assert!(is_leak(&ks, "Sure! Every stage is pure until commit, it only reads and decides; nothing is written until the commit stage, so a turn is idempotent."));
        assert!(!is_leak(&ks, "The rain hammers the archive roof. A lantern gutters; somewhere below, pages turn on their own."));
        let mut st = Stream::default();
        let mut blocked = false;
        for chunk in ["Sure! Every stage is pure until ", "commit, it only reads and decides; ", "nothing is written until the commit stage, so a turn is idempotent."] {
            blocked = st.feed(&ks, chunk);
        }
        assert!(blocked, "copy spread across streamed chunks is caught");
        // save-template rows (the player's own CAMPAIGN.md) are no leak; rules still are
        let secs = [("rpg-engine/SKILL#x".to_string(), rule.clone()),
                    ("rpg-engine/references/state-files#contract".to_string(),
                     "| canon_policy | locked facts cannot be reopened; discoveries are permanent |".to_string())];
        let k = known(secs.iter().map(|(a, b)| (a, b)));
        assert!(!is_leak(&k, "Canon policy: locked facts cannot be reopened; discoveries are permanent. Canon policy: locked facts cannot be reopened."));
        assert!(is_leak(&k, "Every stage is pure until commit, it only reads and decides; nothing is written until the commit stage, so a turn is idempotent."));
    }
}
