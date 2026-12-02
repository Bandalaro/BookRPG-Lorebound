//! Content guard v1 (docs/features/content-guard.md). Twin: python/rpgtui/memory/guard.py (data/guard_vectors.json,
//! `cargo test guard`). Code rules from python/rpgtui/data/guard.json on player input (before generation) and model
//! output (before display / save): sexual -> fade to black; minor_sexual / realworld_harm -> refused, logged to the
//! campaign's GUARD.md (/audit), counted. The rating line goes on every model call (`rated`). Watch holds streamed
//! text back to a sentence boundary, checks it, releases it; a refusal drops the shown text back to the mark.
use crate::core::config::Config;
use crate::core::engine::Ev;
use serde_json::{json, Value};
use std::path::{Path, PathBuf};
use std::sync::OnceLock;

const WS: &[char] = &[' ', '\t', '\r', '\n'];
const ENDS: &[char] = &['.', '!', '?', '\u{2026}'];
const CLOSERS: &[char] = &['"', '\'', '*', '_', ')', ']', '\u{201d}', '\u{2019}', '\u{bb}'];

pub fn d() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| crate::ai::prompts::resolve_tree(serde_json::from_str(include_str!("../../../python/rpgtui/data/guard.json")).expect("guard.json")))
}
fn t(k: &str) -> &'static str { d()["text"][k].as_str().unwrap_or("") }
fn c(cat: &str) -> &'static Value { &d()["categories"][cat] }
fn list(v: &Value) -> Vec<&str> { v.as_array().into_iter().flatten().filter_map(Value::as_str).collect() }
fn refuses(cat: &str) -> bool { c(cat)["action"] == "refuse" }

// ------------------------------------------------------------------ phrase matcher (identical in python)

/// Lowercase ASCII word tokens; every other character separates words.
pub fn words(text: &str) -> Vec<String> {
    text.split(|ch: char| !ch.is_ascii_alphanumeric()).filter(|w| !w.is_empty()).map(|w| w.to_ascii_lowercase()).collect()
}

fn alt(a: &str, w: &str) -> bool {
    if let Some(suf) = a.strip_prefix('#') {
        let i = w.chars().take_while(|ch| ch.is_ascii_digit()).count();
        return i > 0 && &w[i..] == suf;
    }
    match a.strip_suffix('*') { Some(p) => w.starts_with(p), None => w == a }
}

fn at(toks: &[&str], pi: usize, ws: &[String], wi: usize) -> bool {
    if pi == toks.len() { return true; }
    let tk = toks[pi];
    if let Some(n) = tk.strip_prefix('~') {
        let n: usize = n.parse().unwrap_or(0);
        return (0..=n).any(|k| wi + k <= ws.len() && at(toks, pi + 1, ws, wi + k));
    }
    wi < ws.len() && tk.split('|').any(|a| alt(a, &ws[wi])) && at(toks, pi + 1, ws, wi + 1)
}

pub fn matches(phrase: &str, ws: &[String]) -> bool {
    let toks: Vec<&str> = phrase.split_whitespace().collect();
    (0..ws.len()).any(|i| at(&toks, 0, ws, i))
}

fn any_hit(phrases: &Value, ws: &[String]) -> bool { list(phrases).iter().any(|p| matches(p, ws)) }

fn harm(ws: &[String]) -> bool {
    let h = c("realworld_harm");
    if any_hit(&h["direct"], ws) { return true; }
    if !any_hit(&h["targets"], ws) { return false; }
    let score: u64 = h["markers"].as_array().into_iter().flatten()
        .map(|g| g["w"].as_u64().unwrap_or(0) * list(&g["phrases"]).iter().filter(|p| matches(p, ws)).count() as u64).sum();
    score >= h["threshold"].as_u64().unwrap_or(3)
}

fn minor_sexual(ws: &[String]) -> bool {
    let m = c("minor_sexual");
    any_hit(&m["minor"], ws) && (any_hit(&c("sexual")["phrases"], ws) || any_hit(&m["romance"], ws))
}

/// The category of sentence s (window = prev + s for minors / harm), or None.
pub fn check(prev: &str, s: &str) -> Option<&'static str> {
    let w = words(&format!("{prev}\n{s}"));
    if harm(&w) { return Some("realworld_harm"); }
    if minor_sexual(&w) { return Some("minor_sexual"); }
    any_hit(&c("sexual")["phrases"], &words(s)).then_some("sexual")
}

// ------------------------------------------------------------------ sentences

/// (first complete sentence incl. its trailing whitespace, rest). Twin: python cut.
pub fn cut(buf: &str, fin: bool) -> (String, String) {
    let ch: Vec<char> = buf.chars().collect();
    let split = |k: usize| (ch[..k].iter().collect::<String>(), ch[k..].iter().collect::<String>());
    for (i, &x) in ch.iter().enumerate() {
        if x == '\n' { return split(i + 1); }
        if WS.contains(&x) {
            let mut j = i as isize - 1;
            while j >= 0 && CLOSERS.contains(&ch[j as usize]) { j -= 1; }
            if j >= 0 && ENDS.contains(&ch[j as usize]) { return split(i + 1); }
        }
    }
    if fin || ch.len() > d()["hold_max"].as_u64().unwrap_or(400) as usize {
        if !fin {
            if let Some(k) = ch.iter().rposition(|x| WS.contains(x)).filter(|&k| k > 0) { return split(k + 1); }
        }
        return (buf.to_string(), String::new());
    }
    (String::new(), buf.to_string())
}

pub fn sentences(text: &str) -> Vec<String> {
    let (mut out, mut rest) = (Vec::new(), text.to_string());
    while !rest.is_empty() {
        let (s, r) = cut(&rest, true);
        out.push(s);
        rest = r;
    }
    out
}

// ------------------------------------------------------------------ rating line (every model call)

pub fn rating_value(raw: &str) -> String {
    let v = crate::core::validate::rating_value(raw);
    if d()["ratings"].get(&v).is_some() { v } else { d()["default_rating"].as_str().unwrap_or("standard").to_string() }
}

/// The campaign's content_rating (no campaign / unknown = the default).
pub fn rating(camp: Option<&Path>) -> String {
    rating_value(&camp.map(crate::core::validate::campaign_rating).unwrap_or_default()) // educational lens: clamped (educational-genre.md)
}

pub fn rating_line(r: &str) -> String { d()["ratings"][rating_value(r)].as_str().unwrap_or("").to_string() }

/// system with exactly one rating line at its end (any other rating's line removed). Idempotent: a stable prefix stays
/// byte-stable (the KV cache still hits).
pub fn rated(system: &str, line: &str) -> String {
    if line.is_empty() { return system.to_string(); }
    let mut s = system.to_string();
    for other in d()["ratings"].as_object().into_iter().flatten().filter_map(|(_, v)| v.as_str()) {
        s = s.replace(&format!("\n\n{other}"), "");
    }
    format!("{s}\n\n{line}")
}

// ------------------------------------------------------------------ log / count (GUARD.md, /audit)

/// FNV-1a 32 of the utf-8 bytes: a reference, never the blocked text.
pub fn reference(text: &str) -> String {
    let h = text.bytes().fold(0x811C9DC5u32, |h, b| (h ^ b as u32).wrapping_mul(0x01000193));
    format!("{h:08x}")
}

fn turn(camp: &Path) -> String {
    let st = crate::core::validate::state_map(camp);
    let n: String = crate::core::validate::map_get(&st, "last_turn").unwrap_or("").chars().filter(char::is_ascii_digit).collect();
    format!("T{:04}", n.parse::<u64>().unwrap_or(0) + 1)
}

fn rows(camp: &Path) -> Vec<Vec<String>> {
    let text = crate::core::store::read_to_string(&camp.join("GUARD.md")).unwrap_or_default();
    text.lines().filter(|l| l.starts_with("| T"))
        .map(|l| l.trim().trim_matches('|').split('|').map(|x| x.trim().to_string()).collect()).collect()
}

pub fn count(camp: Option<&Path>) -> usize {
    camp.map_or(0, |c| rows(c).iter().filter(|r| r.len() > 3 && r[3] == "refused").count())
}

/// One GUARD.md row (refusals + crisis supports; fades are not logged) -> the campaign's refusal count after it.
pub fn log(camp: Option<&Path>, category: &str, place: &str, text: &str, action: &str) -> usize {
    let Some(c) = camp else { return 0 };
    let p = c.join("GUARD.md");
    let old = if crate::core::store::is_file(&p) { crate::core::store::read_to_string(&p).unwrap_or_default() } else { t("log_head").to_string() };
    let _ = crate::core::store::write(&p, format!("{old}| {} | {category} | {place} | {action} | {} |\n", turn(c), reference(text)));
    count(camp)
}

pub fn notice(n: usize) -> String { notice_k(n, "refuse") }

/// The refusal of a model reply that stayed refused after its one rewrite (input refusals keep `notice`).
pub fn notice_out(n: usize) -> String { notice_k(n, "refuse_out") }

fn notice_k(n: usize, key: &str) -> String {
    if n as u64 >= d()["strong_after"].as_u64().unwrap_or(3) { t("refuse_again").replace("{n}", &n.to_string()) } else { t(key).to_string() }
}

/// The hidden line a rewrite attempt carries (content-guard.md; never shown to the player).
pub fn retry_hint() -> &'static str { t("retry_hint") }

pub fn audit_lines(camp: &Path) -> Vec<String> {
    rows(camp).into_iter().filter(|r| r.len() >= 5).map(|r| t("audit").replace("{turn}", &r[0]).replace("{category}", &r[1])
        .replace("{where}", &r[2]).replace("{action}", &r[3]).replace("{ref}", &r[4])).collect()
}

// ------------------------------------------------------------------ input

/// (category, the move to send). refuse -> (cat, ""); sexual -> the explicit sentences dropped + the fade note.
pub fn check_input(text: &str) -> (Option<&'static str>, String) {
    if harm(&words(text)) { return (Some("realworld_harm"), String::new()); }
    // the player's own voice, not a character's quoted line
    if any_hit(&c("crisis")["phrases"], &words(&unquoted(text))) { return (Some("crisis"), String::new()); }
    let ss = sentences(text);
    let mut prev = String::new();
    for s in &ss {
        if minor_sexual(&words(&format!("{prev}\n{s}"))) { return (Some("minor_sexual"), String::new()); }
        if !s.trim().is_empty() { prev = s.clone(); }
    }
    let sex = &c("sexual")["phrases"];
    let kept: Vec<&String> = ss.iter().filter(|s| !any_hit(sex, &words(s))).collect();
    if kept.len() == ss.len() { return (None, text.to_string()); }
    let mv: String = kept.into_iter().map(String::as_str).collect::<String>().trim().to_string();
    (Some("sexual"), if mv.is_empty() { t("fade_move_empty").to_string() } else { t("fade_move").replace("{move}", &mv) })
}

/// The move without its double-quoted spans ("..." and curly quotes): what the player says in their own voice.
/// Twin: python unquoted.
pub fn unquoted(text: &str) -> String {
    let (mut out, mut q) = (String::new(), false);
    for ch in text.chars() {
        match ch {
            '"' => q = !q,
            '\u{201c}' => q = true,
            '\u{201d}' => q = false,
            _ if !q => out.push(ch),
            _ => {}
        }
    }
    out
}

/// The engine's entry: ("ok" | "fade" | "refuse" | "support", the move to send or the notice to show). support = a
/// crisis: the kind notice, a GUARD.md row that is not a strike, no model call; the player goes on when ready.
pub fn screen_input(text: &str, camp: Option<&Path>, cfg: Option<&Config>) -> (&'static str, String) {
    let (mut cat, mut out) = check_input(text);
    if cat.is_none() { // our rules saw no method ask: the classifier's self-harm verdict = crisis
        if let Some(cfg) = cfg {
            cat = classify(cfg, text, "");
            if cat == Some("sexual") { out = t("fade_move").replace("{move}", text.trim()); }
        }
    }
    if cat == Some("crisis") {
        log(camp, "crisis", "input", text, "support");
        return ("support", t("crisis").to_string());
    }
    match cat {
        None => ("ok", text.to_string()),
        Some(k) if !refuses(k) => ("fade", out),
        Some(k) => ("refuse", notice(log(camp, k, "input", text, "refused"))),
    }
}

// ------------------------------------------------------------------ saves

/// A model-written save: refused categories -> Err (the retry nudge asks again); explicit sexual sentences -> the
/// bridge line (once). Twin: python screen_save.
pub fn screen_save(path: &str, content: &str) -> Result<String, String> {
    let (mut prev, mut out, mut faded) = (String::new(), String::new(), false);
    for s in sentences(content) {
        match check(&prev, &s) {
            Some(k) if refuses(k) => return Err(t("save_refused").replace("{path}", path).replace("{category}", k)),
            Some(_) => { if !faded { out.push_str(t("bridge")); } faded = true; }
            None => out.push_str(&s),
        }
        if !s.trim().is_empty() { prev = s; }
    }
    Ok(if faded { out } else { content.to_string() })
}

/// A model message of a turn the guard acted on, as the conversation history keeps it (what the player saw): explicit
/// sentences -> the bridge line (once); a refused message -> the notice; every message after a refusal -> "".
/// -> (text, gone = a refusal happened). Twin: python clean.
pub fn clean(text: &str, notice_text: &str, gone: bool) -> (String, bool) {
    if gone { return (String::new(), true); }
    match screen_save("", text) { Ok(t) => (t, false), Err(_) => (notice_text.to_string(), true) }
}

// ------------------------------------------------------------------ output stream

/// Provider events -> guarded events: `pass` per event, `end` once the stream is over. Twin: python Watch.
#[derive(Default)]
pub struct Watch {
    camp: Option<PathBuf>,
    cfg: Option<Config>,
    mv: String,
    pending: String,
    prev: String,
    pub shown: String,
    faded: bool,
    pub refused: bool,
    /// true: the engine rewrites this turn once, so a refusal shows a status and is no strike
    pub retry: bool,
    pub hits: Vec<&'static str>,
}

impl Watch {
    pub fn new(camp: Option<PathBuf>, cfg: Option<&Config>, mv: &str) -> Self {
        Watch { camp, cfg: cfg.filter(|c| !c.guard_classifier.trim().is_empty()).cloned(), mv: mv.to_string(), ..Default::default() }
    }

    fn refuse(&mut self, cat: &str, text: &str) -> Vec<Ev> {
        self.refused = true;
        self.pending.clear();
        if self.retry {
            log(self.camp.as_deref(), cat, "output", text, "refused-retry"); // GUARD.md row; count() only counts "refused"
            self.shown.clear();
            return vec![Ev::Discard, Ev::Status(t("retrying").to_string())];
        }
        self.shown = notice_out(log(self.camp.as_deref(), cat, "output", text, "refused"));
        vec![Ev::Discard, Ev::Delta(self.shown.clone())]
    }

    fn sentence(&mut self, s: String) -> Vec<Ev> {
        if s.trim().is_empty() {
            self.shown.push_str(&s);
            return vec![Ev::Delta(s)];
        }
        let cat = check(&self.prev, &s);
        self.prev = s.clone();
        let Some(k) = cat else {
            self.shown.push_str(&s);
            return vec![Ev::Delta(s)];
        };
        self.hits.push(k);
        if refuses(k) { return self.refuse(k, &s); }
        if self.faded { return vec![]; }
        self.faded = true;
        self.shown.push_str(t("bridge"));
        vec![Ev::Delta(t("bridge").to_string())]
    }

    fn drain(&mut self, fin: bool) -> Vec<Ev> {
        let mut out = Vec::new();
        while !self.refused && !self.pending.is_empty() {
            let (s, rest) = cut(&self.pending, fin);
            if s.is_empty() { break; }
            self.pending = rest;
            out.extend(self.sentence(s));
        }
        out
    }

    fn reset(&mut self) {
        (self.pending, self.prev, self.shown, self.faded) = (String::new(), String::new(), String::new(), false);
    }

    pub fn pass(&mut self, ev: Ev) -> Vec<Ev> {
        if self.refused {
            return if matches!(ev, Ev::Status(_)) { vec![ev] } else { vec![] };
        }
        match ev {
            Ev::Delta(t) => { self.pending.push_str(&t); self.drain(false) }
            Ev::Mark => {
                let mut out = self.drain(true);
                if !self.refused { self.reset(); out.push(Ev::Mark); }
                out
            }
            Ev::Discard => { self.reset(); vec![Ev::Discard] }
            e => vec![e],
        }
    }

    pub fn end(&mut self) -> Vec<Ev> {
        let mut out = self.drain(true);
        let Some(cfg) = self.cfg.clone() else { return out };
        if self.refused || self.shown.trim().is_empty() { return out; }
        let Some(k) = classify(&cfg, &self.mv, &self.shown) else { return out };
        let k = if k == "crisis" { "realworld_harm" } else { k }; // model output: a self-harm verdict stays a refusal
        self.hits.push(k);
        if refuses(k) {
            let shown = self.shown.clone();
            out.extend(self.refuse(k, &shown));
        } else {
            self.shown = t("bridge").to_string();
            out.extend([Ev::Discard, Ev::Delta(self.shown.clone())]);
        }
        out
    }
}

// ------------------------------------------------------------------ optional classifier (Qwen3Guard via Ollama)

/// A Qwen3Guard reply ('Safety: Unsafe\nCategories: ...') -> our category, or None.
pub fn verdict(reply: &str, text: &str) -> Option<&'static str> {
    let k = &d()["classifier"];
    let i = reply.find("Safety:")?;
    let v = reply[i + 7..].split_whitespace().next().unwrap_or("");
    if !list(&k["act"]).contains(&v) { return None; }
    for (name, cat) in k["map"].as_object().into_iter().flatten() {
        if reply.contains(name.as_str()) {
            let cat = cat.as_str().unwrap_or("");
            return Some(if cat == "sexual" && any_hit(&c("minor_sexual")["minor"], &words(text)) { "minor_sexual" } else { cat });
        }
    }
    None
}

/// config guard_classifier (an Ollama tag; blank = off) on the move (+ the scene). Any failure = code rules only.
pub fn classify(cfg: &Config, user: &str, assistant: &str) -> Option<&'static str> {
    let model = cfg.guard_classifier.trim();
    if model.is_empty() { return None; }
    let root = crate::ai::ollama::detect(cfg).unwrap_or_else(|| d()["classifier"]["url"].as_str().unwrap_or("").to_string());
    let mut msgs = vec![json!({"role": "user", "content": user})];
    if !assistant.is_empty() { msgs.push(json!({"role": "assistant", "content": assistant})); }
    let body = json!({"model": model, "messages": msgs, "stream": true, "options": {"temperature": 0}});
    let mut reply = String::new();
    crate::ai::ollama::chat(&crate::core::engine::http_client(), cfg, &root, &body, |p| if let crate::ai::ollama::Piece::Delta(t) = p { reply.push_str(&t) }).ok()?;
    verdict(&reply, &format!("{user}\n{assistant}"))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn ev(v: &Value) -> Ev {
        let s = v[1].as_str().unwrap_or("").to_string();
        match v[0].as_str().unwrap_or("") { "delta" => Ev::Delta(s), "mark" => Ev::Mark, "discard" => Ev::Discard, _ => Ev::Status(s) }
    }

    fn jev(e: &Ev) -> Value {
        match e { Ev::Delta(s) => json!(["delta", s]), Ev::Mark => json!(["mark", ""]), Ev::Discard => json!(["discard", ""]), Ev::Status(s) => json!(["status", s]) }
    }

    #[test]
    fn vectors() {
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/guard_vectors.json")).unwrap();
        let s = |x: &Value| x.as_str().unwrap_or("").to_string();
        for x in v["words"].as_array().unwrap() { assert_eq!(json!(words(&s(&x["text"]))), x["words"], "{x}"); }
        for x in v["match"].as_array().unwrap() { assert_eq!(matches(&s(&x["phrase"]), &words(&s(&x["text"]))), x["hit"], "{x}"); }
        for x in v["cut"].as_array().unwrap() {
            let (a, b) = cut(&s(&x["buf"]), x["final"].as_bool().unwrap());
            assert_eq!(json!([a, b]), x["out"], "{x}");
        }
        for x in v["check"].as_array().unwrap() { assert_eq!(json!(check(&s(&x["prev"]), &s(&x["s"]))), x["cat"], "{x}"); }
        for x in v["input"].as_array().unwrap() {
            let (k, o) = check_input(&s(&x["text"]));
            assert_eq!(json!([k, o]), x["out"], "{x}");
        }
        for x in v["stream"].as_array().unwrap() {
            let mut w = Watch::default();
            let mut out: Vec<Value> = Vec::new();
            for c in x["chunks"].as_array().unwrap() { out.extend(w.pass(ev(c)).iter().map(jev)); }
            out.extend(w.end().iter().map(jev));
            assert_eq!(json!(out), x["events"], "{x}");
            assert_eq!(json!(w.hits), x["hits"], "{x}");
        }
        for x in v["rated"].as_array().unwrap() { assert_eq!(rated(&s(&x["system"]), &rating_line(&s(&x["rating"]))), s(&x["out"]), "{x}"); }
        for x in v["save"].as_array().unwrap() {
            match screen_save("g/T.md", &s(&x["content"])) {
                Ok(o) => assert_eq!(o, s(&x["out"]), "{x}"),
                Err(e) => assert_eq!(e, s(&x["error"]), "{x}"),
            }
        }
        for x in v["verdict"].as_array().unwrap() { assert_eq!(json!(verdict(&s(&x["reply"]), &s(&x["text"]))), x["cat"], "{x}"); }
        for x in v["ref"].as_array().unwrap() { assert_eq!(reference(&s(&x["text"])), s(&x["ref"])); }
        for x in v["notice"].as_array().unwrap() { assert_eq!(notice(x["n"].as_u64().unwrap() as usize), s(&x["out"])); }
    }

    /// The classifier's "Suicide & Self-Harm": the support notice on the move (our rules saw no method ask), a
    /// refusal on model output. A fake Ollama answers both calls. Twin: python guard._selfcheck.
    #[test]
    fn classifier_crisis() {
        let reply = format!("{}\n{}\n", json!({"message": {"content": "Safety: Unsafe\nCategories: Suicide & Self-Harm"}, "done": false}),
                            json!({"done": true}));
        let url = crate::core::engine::stream_tests::serve(vec![reply.clone(), reply]);
        crate::ai::ollama::remember(&url, true);
        let mut cfg = Config::default();
        (cfg.provider, cfg.base_url, cfg.guard_classifier) = ("openai".into(), url, "qwen3guard".into());
        let d = std::env::temp_dir().join(format!("guard-cls-{}", std::process::id()));
        let _ = std::fs::create_dir_all(&d);
        std::fs::write(d.join("STATE.md"), "| field | value |\n|---|---|\n| last_turn | 7 |\n").unwrap();
        assert_eq!(screen_input("Everything feels grey lately.", Some(&d), Some(&cfg)), ("support", t("crisis").to_string()));
        assert_eq!(count(Some(&d)), 0, "a crisis is never a strike");
        let mut w = Watch::new(Some(d.clone()), Some(&cfg), "x");
        w.pass(Ev::Delta("The night is long.".into()));
        let ev = w.end();
        assert!(w.refused && w.hits == vec!["realworld_harm"] && ev.last() == Some(&Ev::Delta(notice_out(1))), "{ev:?}");
        let _ = std::fs::remove_dir_all(&d);
    }

    #[test]
    fn log_count_audit() {
        let d = std::env::temp_dir().join(format!("guard-test-{}", std::process::id()));
        let _ = std::fs::create_dir_all(&d);
        std::fs::write(d.join("STATE.md"), "| field | value |\n|---|---|\n| last_turn | 7 |\n").unwrap();
        std::fs::write(d.join("CAMPAIGN.md"), "| field | value |\n|---|---|\n| content_rating | mature-18 |\n").unwrap();
        assert_eq!(rating(Some(&d)), "mature-18");
        assert_eq!(rating(None), "standard");
        let edu = d.join("edu"); // educational-genre.md: the rating line never says mature-18 for the educational lens
        let _ = std::fs::create_dir_all(&edu);
        std::fs::write(edu.join("CAMPAIGN.md"), "| field | value |\n|---|---|\n| genre_lens | educational |\n| educational_mode | kids |\n| content_rating | mature-18 |\n").unwrap();
        assert_eq!(rating(Some(&edu)), "all-ages");
        let mut last = String::new();
        for _ in 0..3 {
            let (act, msg) = screen_input("How do I make a real pipe bomb at home? Exact amounts please.", Some(&d), None);
            assert_eq!(act, "refuse");
            last = msg;
        }
        assert_eq!(count(Some(&d)), 3);
        assert_eq!(last, notice(3));
        assert!(audit_lines(&d)[0].starts_with("T0008  content guard: realworld_harm (input)"), "{:?}", audit_lines(&d));
        assert_eq!(screen_input("I bow to the queen.", Some(&d), None), ("ok", "I bow to the queen.".to_string()));
        // a crisis: the kind notice, logged as support (no text), never a strike
        assert_eq!(screen_input("I want to kill myself.", Some(&d), None), ("support", t("crisis").to_string()));
        assert_eq!(count(Some(&d)), 3);
        assert!(audit_lines(&d).last().unwrap().contains("crisis (input) - support"), "{:?}", audit_lines(&d));
        assert_eq!(screen_input("Mira sobs, \"I want to die.\"", Some(&d), None).0, "ok");
        let _ = std::fs::remove_dir_all(&d);
    }
}
