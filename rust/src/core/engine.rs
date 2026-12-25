//! RPG engine: blocking Anthropic Messages API + the sandboxed tool loop.
//! The model's only tools are the file ops, so it can only play the RPG.
use crate::core::config::Config;
use crate::pack::skillpack;
use crate::core::tools::{tool_schemas, Sandbox};
use serde_json::{json, Value};
use std::path::PathBuf;

const API_URL: &str = "https://api.anthropic.com/v1/messages";

/// Messages endpoint; honours ANTHROPIC_BASE_URL like Anthropic's own SDKs (proxies, tests).
fn anthropic_url() -> String {
    match std::env::var("ANTHROPIC_BASE_URL") {
        Ok(b) if !b.trim().is_empty() => format!("{}/v1/messages", b.trim().trim_end_matches('/')),
        _ => API_URL.to_string(),
    }
}
const API_VERSION: &str = "2023-06-01";

/// last-resort cap on model calls per send_*; the real loop stop is Sandbox::looping() (STRIKES). Twin: python MAX_ROUNDS.
pub const MAX_ROUNDS: usize = 60;
pub const STUCK: &str = "*(The GM lost the thread for a moment. Say what you do next.)*";
pub const SAVING: &str = "● the GM is saving the turn…";
/// A played turn that wrote no file: the model narrated (often claiming "turn locked") but never committed, so
/// the save falls behind the story. Asked once, silently. Twin: python engine.COMMIT_NUDGE.
pub fn commit_nudge() -> &'static str {
    crate::ai::prompts::get("engine/commit-nudge")
}

pub const SAVE_MARK: &str = "@@SAVE";
/// A line starting with any of these (after whitespace / a "**" or "> " lead-in) starts the hidden save block.
pub const MARKS: [&str; 7] = [SAVE_MARK, "@@FILE", "@@APPEND", "@@SECTION", "@@ROW", "@@END", "@@CHANGES"]; // @@CHANGES: crew (records.rs)
/// Stands in for an empty model reply in a repair / nudge conversation (never sent empty). Twin: python EMPTY.
pub const EMPTY: &str = "(empty reply)";
/// A STATE rng_cursor above this is a corrupt row: the dice stream restarts at 0 (+ notice). Twin: python RNG_MAX.
pub const RNG_MAX: u32 = 1_000_000;

/// Stop reasons that mean the reply hit the token limit (anthropic / converse "max_tokens", openai / Ollama "length").
fn truncated(stop: &str) -> bool {
    stop == "max_tokens" || stop == "length"
}

/// A code-fence line (``` or ```text), or with `partial` an unfinished line that could still become one. Twin: python _fence.
fn fence(head: &str, partial: bool) -> bool {
    let s = head.trim_matches([' ', '\t', '\r', '\n']);
    s.strip_prefix("```").is_some_and(|r| r.chars().all(|c| c.is_ascii_alphanumeric() || c == '_' || c == '-'))
        || (partial && (s == "`" || s == "``"))
}

/// A line with its lead-in dropped: whitespace, then any "**" / "> " (a marker the model put in bold or a quote).
fn bare(line: &str) -> &str {
    let mut s = line.trim_start_matches([' ', '\t']);
    while let Some(r) = s.strip_prefix("**").or_else(|| s.strip_prefix("> ")) {
        s = r.trim_start_matches([' ', '\t']);
    }
    s
}

fn is_mark(line: &str) -> bool {
    let s = bare(line);
    MARKS.iter().any(|m| s.starts_with(m))
}

const CHANGES_IN: &str = "@@CHANGES";

/// How many chars of a partial line's end are the start of "@@CHANGES" (held back until the next chunk says).
fn tail_mark(line: &str) -> usize {
    (1..CHANGES_IN.len()).rev().find(|&n| line.ends_with(&CHANGES_IN[..n])).unwrap_or(0)
}

/// An unfinished line (no newline yet) that could still become a marker line.
fn could_mark(part: &str) -> bool {
    let s = bare(part);
    s == "*" || s == ">" || MARKS.iter().any(|m| m.starts_with(s))
}

/// A message's first paragraph up to this long, followed by a --- rule, is a planning note.
const LEAD_MAX: usize = 160;

/// paid run 12-16: "## T0004 – A Slow Morning" -> "## A Slow Morning"; a heading that is only a turn id -> "" (the line
/// goes); any other line -> None (unchanged). Twin: python engine._head_id.
fn head_id(line: &str) -> Option<String> {
    let s = line.trim_start_matches([' ', '\t']);
    let h = s.len() - s.trim_start_matches('#').len();
    let rest = s[h..].trim_start_matches([' ', '\t']);
    let cs: Vec<char> = rest.chars().collect();
    if h == 0 || cs.len() < 2 || !matches!(cs[0], 'T' | 't') {
        return None;
    }
    let mut k = 1;
    while k < cs.len() && cs[k].is_ascii_digit() {
        k += 1;
    }
    if k < 4 || cs.get(k).is_some_and(|c| c.is_alphanumeric()) {
        return None;
    }
    let tail = rest[k..].trim_start_matches([' ', '\t', '-', '–', '—', ':', '·', '.', '|']);
    Some(if tail.trim().is_empty() { String::new() } else { format!("{} {tail}", &s[..h]) })
}

/// paid run 12-16 ("Good, Qin Shou is ready. Now for the world.\n\n---\n\n<the opening>"): a message's first paragraph,
/// when short (LEAD_MAX) and followed by a ---/***/___ rule, is a planning note: it and the rule go. -> the text to show
/// from (buf itself when there is no note), None = undecided (final: the message ended, decide now). Twin: python
/// engine._lead_note.
fn lead_note(buf: &str, fin: bool) -> Option<String> {
    let lines: Vec<&str> = buf.split('\n').collect();
    let (full, part) = (&lines[..lines.len() - 1], lines[lines.len() - 1]);
    let blank = |l: &str| l.trim().is_empty();
    let mut i = 0;
    while i < full.len() && blank(full[i]) {
        i += 1;
    }
    let mut j = i;
    while j < full.len() && !blank(full[j]) {
        j += 1;
    }
    let para = full[i..j].join("\n");
    let n = |t: &str| t.chars().count();
    if n(&para) > LEAD_MAX || para.contains("@@") || para.trim_start().starts_with('#') || j - i > 1 { // a note is ONE line
        return Some(buf.to_string());
    }
    if j == full.len() {
        return (fin || part.contains("@@") || n(&para) + n(part) > LEAD_MAX).then(|| buf.to_string());
    }
    let mut k = j;
    while k < full.len() && blank(full[k]) {
        k += 1;
    }
    if k == full.len() {
        return (fin || part.contains("@@") || n(part.trim()) > 8).then(|| buf.to_string());
    }
    let d: Vec<char> = full[k].trim().chars().collect();
    if d.len() >= 3 && matches!(d[0], '-' | '*' | '_') && d.iter().all(|c| *c == d[0]) {
        let rest = lines[k + 1..].join("\n").trim_start_matches(['\r', '\n']).to_string();
        return (!rest.is_empty() || fin).then_some(rest);
    }
    Some(buf.to_string())
}

/// App-driven turns, stage 2: everything from a line starting with a block marker (@@SAVE, or a stray @@FILE /
/// @@APPEND / @@SECTION / @@END) on is hidden from the player and kept for parse_block. A partial line that could still
/// become a marker is held back, so no piece of it reaches the screen (or the corner loader) even split across stream
/// chunks. A code-fence line (``` / ```text) right before the block is hidden too (the one after @@END is inside the
/// captured block). The story's own text is tidied too: a planning note before a --- rule at a message's start goes
/// (lead_note), a heading loses its turn id (head_id). Twin: python engine.SaveFilter.
#[derive(Default)]
pub struct SaveFilter {
    hold: String,
    /// a message's first paragraph, held until lead_note decides
    lead: String,
    lead_done: bool,
    /// not at a line start
    mid: bool,
    cap: Option<String>,
    pub blocks: Vec<String>,
    /// per block: its message was cut off by the token limit (parse it as unclosed)
    pub cuts: Vec<bool>,
}

impl SaveFilter {
    /// Streamed text in -> the part safe to show.
    pub fn feed(&mut self, text: &str) -> String {
        if let Some(c) = &mut self.cap {
            c.push_str(text);
            return String::new();
        }
        let got;
        let mut text = text;
        if !self.lead_done {
            let all = std::mem::take(&mut self.lead) + text;
            match lead_note(&all, false) {
                None => {
                    self.lead = all;
                    return String::new();
                }
                Some(g) => (self.lead_done, got) = (true, g),
            }
            text = &got;
        }
        let buf = std::mem::take(&mut self.hold) + text;
        let (mut out, mut i) = (String::new(), 0);
        while i < buf.len() {
            let j = buf[i..].find('\n').map(|j| i + j);
            let end = j.map_or(buf.len(), |j| j + 1);
            let line = &buf[i..end];
            if let Some(k) = line.find(CHANGES_IN).filter(|_| self.mid || !is_mark(line)) {
                // full-1: a change list anywhere in a line (after `, #, -, prose) is still the block, never story
                out.push_str(line[..k].trim_end_matches([' ', '\t', '*', '#', '>', '`', '_', '-']));
                self.cap = Some(buf[i + k..].to_string());
                break;
            }
            let t = tail_mark(line);
            if j.is_none() && t > 0 && (self.mid || !could_mark(line)) {
                let p = line.len() - t;
                out.push_str(&line[..p]);
                (self.hold, self.mid) = (line[p..].to_string(), self.mid || p > 0);
                break;
            }
            if !self.mid {
                if is_mark(line) {
                    self.cap = Some(buf[i..].to_string());
                    break;
                }
                if j.is_none() && (could_mark(line) || fence(line, true) || line.trim_start_matches([' ', '\t']).starts_with('#')) {
                    self.hold = line.to_string();   // a heading waits for its whole line (head_id)
                    break;
                }
                if let Some(h) = head_id(line) {
                    out.push_str(&h);
                    i = end;
                    continue;
                }
                if j.is_some() && fence(line, false) {
                    // a ``` / ```text line right before the block is part of it: wait for the next line
                    let k = buf[end..].find('\n').map(|k| end + k);
                    let nxt = &buf[end..k.map_or(buf.len(), |k| k + 1)];
                    if is_mark(nxt) {
                        self.cap = Some(buf[end..].to_string());
                        break;
                    }
                    if k.is_none() && could_mark(nxt) {
                        self.hold = buf[i..].to_string();
                        break;
                    }
                }
            }
            out.push_str(line);
            (i, self.mid) = (end, j.is_none());
        }
        out
    }

    /// A message (or the turn) ended: a captured block is kept (`cut` = the provider stopped it at the token limit); a
    /// held partial marker is dropped, never shown. Returns held text that turned out to be prose (a fence line not
    /// followed by a block, a trailing ``` with no newline) — the caller shows it.
    pub fn finish(&mut self, cut: bool) -> String {
        let mut pre = String::new();
        if !self.lead_done {   // the message ended before lead_note decided: decide now
            self.lead_done = true;
            let lead = std::mem::take(&mut self.lead);
            pre = self.feed(&lead_note(&lead, true).unwrap_or(lead));
        }
        self.lead_done = false;   // the next message starts with its own first paragraph
        if let Some(c) = self.cap.take() {
            self.blocks.push(c);
            self.cuts.push(cut);
        }
        let h = std::mem::take(&mut self.hold);
        let (mut out, rest) = match h.find('\n') {
            Some(n) => (h[..n + 1].to_string(), &h[n + 1..]),
            None => (String::new(), h.as_str()),
        };
        if !rest.is_empty() && !could_mark(rest) {
            let t = if !self.mid || !out.is_empty() { head_id(rest) } else { None };
            out.push_str(t.as_deref().unwrap_or(rest));
        }
        self.mid = false;
        pre + &out
    }
}

/// @@SAVE / @@FILE path / @@APPEND path / @@SECTION path ## heading / @@END (markers at line start, a "**" or "> "
/// lead-in allowed) -> (Sandbox::save files, dropped). Content is the exact text between a marker line and the next
/// one; other @@ lines are content. An unclosed block (no @@END, or `cut`: the reply hit the token limit) drops its
/// last entry when it is an @@FILE / @@SECTION (it may be cut short: a partial file would overwrite a whole one); a
/// trailing @@APPEND keeps what it has. Twin: python parse_block.
pub fn parse_block(text: &str, cut: bool) -> (Vec<Value>, Vec<Value>) {
    let mut files: Vec<Value> = Vec::new();
    let (mut cur, mut closed) = (false, false);
    for line in text.split_inclusive('\n') {
        let b = bare(line);
        if b.starts_with("@@") {
            let mut t = b.trim();
            if line.trim_start_matches([' ', '\t']).starts_with("**") && t.ends_with("**") {
                t = t[..t.len() - 2].trim_end();
            }
            let (word, rest) = t.split_once(char::is_whitespace).unwrap_or((t, ""));
            match word {
                "@@FILE" | "@@APPEND" | "@@SECTION" | "@@ROW" => {
                    let (path, head) = if word == "@@SECTION" || word == "@@ROW" {
                        let r = rest.trim();
                        r.split_once(char::is_whitespace).map_or((r, ""), |(p, h)| (p, h.trim()))
                    } else { (rest.trim(), "") };
                    cur = !path.is_empty() && (word != "@@SECTION" || head.starts_with("## "));
                    if cur {
                        let mut f = json!({"path": path, "content": "", "append": word == "@@APPEND"});
                        if word == "@@SECTION" { f["section"] = json!(head); }
                        // "@@ROW path field" + a bare value also works
                        if word == "@@ROW" { f["rows"] = if head.is_empty() { json!(true) } else { json!(head) }; }
                        files.push(f);
                    }
                    continue;
                }
                "@@END" => { closed = true; break; }
                SAVE_MARK => continue,
                _ => {}
            }
        }
        if cur {
            if let Some(f) = files.last_mut() {
                let c = f["content"].as_str().unwrap_or("").to_string() + line;
                f["content"] = json!(c);
            }
        }
    }
    if (cut || !closed) && cur && files.last().is_some_and(|f| f["append"] != true) {
        let last = files.pop().unwrap();
        return (files, vec![last]);
    }
    (files, Vec::new())
}

/// STATE.md with its rng_cursor row set to `cursor` (the app owns the dice stream): tools::patch_row. Twin: python
/// engine.patch_cursor.
pub fn patch_cursor(state: &str, cursor: u32) -> String {
    crate::core::tools::patch_row(state, "rng_cursor", &cursor.to_string())
}

/// App mode has no topic tool: every ` [topic `id`]` pointer (and the space before it) is cut from the prompt.
/// Twin: python engine.cut_pointers.
pub fn cut_pointers(text: &str) -> String {
    let (mut out, mut rest) = (String::new(), text);
    while let Some(i) = rest.find("[topic `") {
        let tail = &rest[i + 8..];
        match tail.find(|c: char| c == '`' || c == '\n') {
            Some(j) if tail[j..].starts_with("`]") => {
                out.push_str(rest[..i].strip_suffix(' ').unwrap_or(&rest[..i]));
                rest = &tail[j + 2..];
            }
            _ => { out.push_str(&rest[..i + 8]); rest = tail; }
        }
    }
    out.push_str(rest);
    out
}

/// Structured output is turned off only when the server says it is the problem: a 400/422 naming the format (any
/// other error — auth, network, rate limit — is returned as it is). `err` is checked()'s "API <code> ...: <body>".
/// Twin: python engine.schema_rejected.
pub fn schema_rejected(err: &str) -> bool {
    let b = err.to_lowercase();
    (b.starts_with("api 400") || b.starts_with("api 422"))
        && ["response_format", "format", "json_schema"].iter().any(|k| b.contains(k))
}

/// legacy-ironman.md: New Game's Ironman choice for the next Engine::new (main.rs sets it before the game opens).
pub static NEW_IRONMAN: std::sync::Mutex<Option<bool>> = std::sync::Mutex::new(None);

pub struct Engine {
    cfg: Config,
    http: reqwest::blocking::Client,
    sandbox: Sandbox,
    system: String,
    messages: Vec<Value>,
    /// index in `messages` where each player turn began (compaction ages turns by these)
    turns: Vec<usize>,
    /// v2-A: each turn's scene key (metrics::scene_key after the turn), parallel to `turns`
    scenes: Vec<String>,
    known: std::collections::HashSet<u64>,
    /// app-driven turns (docs/features/app-driven-turns.md): the campaign the app opened (Load Game) — its play
    /// turns get the FILES section before the first write; set by main.rs right after new()
    pub loaded: Option<PathBuf>,
    /// "setup" | "play": which rules sit in the app-mode system prompt (rebuilt once, setup -> play)
    phase: &'static str,
    /// the classic system prompt (the app prompt is cut from it)
    classic: String,
    /// tools offered (Anthropic shape): app mode drops rules (+ the writers in stage 2)
    tools: Value,
    /// Ollama context notices already shown this session (pre-flight "full", post-flight "cut")
    noticed: (bool, bool),
    /// Ollama tool calls carry no id: call_<n>, unique per session
    calls: usize,
    /// consequence dial of the played campaign: difficulty::prompt_lines ("" before CAMPAIGN.md exists); see apply_dial
    dial: String,
    /// stage 4: play turns run PLAN -> dice -> NARRATE -> BOOKKEEP; setup turns and bad plans run as app mode
    pipe: bool,
    /// the FULL s5 rules (NARRATE gets them on every endpoint, reduced ones included: user decision 2026-11-20)
    s5_full: String,
    /// low-end-phase-AB.md: the local profile (None = today's behaviour), the shared prefix of the campaign being played,
    /// this turn's relevance words, the full s5 sections (the prefix picks whole sections)
    lp: Option<crate::ai::lowend::Profile>,
    pre: String,
    /// content-guard.md: the rating line every model call carries (send sets it from the campaign)
    rate: String,
    want: std::collections::HashSet<String>,
    /// the player's move text of the turn being played (price lines)
    mv: String,
    /// the world place the hero stood in when the play turn began (the travel-time floor)
    at0: String,
    scene0: String,
    /// ... and the road it had stopped on (STATE position road=; that road counts half done)
    road0: String,
    /// paid GUI round 1: this turn's shown reply was refused (content guard) or withheld (leak guard): no opening round
    guarded: bool,
    /// the last plan marked its beat dramatic: this turn's NPC agents may speak long and see the whole last scene
    dramatic: bool,
    s5_secs: Vec<String>,
    /// agent-crew.md: play turns run Director + cast agents (parallel) -> app dice -> Scene Writer -> Records
    crew: bool,
    /// the crew's idle wave of the last turn (tests join it)
    idle: Option<std::thread::JoinHandle<()>>,
    /// the server takes structured output (cleared when it rejects response_format); shared with the crew's threads
    schema_ok: std::sync::Arc<std::sync::atomic::AtomicBool>,
    /// Bedrock Converse takes a forced tool for structured replies (cleared on refusal); shared with the crew's threads
    tool_ok: std::sync::Arc<std::sync::atomic::AtomicBool>,
    /// the scene the player saw last (PLAN / NARRATE continue from it)
    last_scene: String,
    /// this turn ran as a pipeline turn (its BOOKKEEP owns saving: no commit nudge)
    piped: bool,
    /// the last model call stopped at the token limit (its save block may be cut short)
    cut: bool,
    /// play turns: block saves stay inside this campaign
    scope: Option<PathBuf>,
    pack: Option<PathBuf>, // group1: this setup turn is a pack start whose brief named the hero (code claimed the world)
    /// the turn's block save errors so far (send() retries them once, then one notice)
    errs: Vec<String>,
    /// content-guard.md: the reply was refused on the first attempt (send rewrites the turn once); the hidden hint
    /// the rewrite attempt carries ("" = none); true while that second attempt runs
    retry_due: bool,
    hint: String,
    retrying: bool,
    /// needs.effects pass-out note of the last commit: main.rs runs a forced sleep as the next turn (needs-rest.md)
    pub pass_out: String,
    /// Phase 2 per turn (send resets): the timed events fired this turn (code_prep adds; a crew / pipeline turn that
    /// falls back to app mode still hands them to the single GM), the single GM's time report (Some on an app-mode
    /// play turn: minutes / action_kind / practice rows taken out of its STATE.md save), the needs numbers to restore
    /// at its commit. Twin: python _due / _p2 / _keep.
    due: Vec<(String, String, String, String)>,
    p2: Option<std::collections::BTreeMap<String, String>>,
    keep: Option<crate::world::needs::Kept>,
    /// Phase 3 per turn (send resets): the single GM's change requests (its save block's trailing @@CHANGES list; python
    /// _p2["changes"]) and the skill terms of this turn's hero checks (loot::wear at the commit; python _wear)
    changes: Vec<crate::core::records::J>,
    wear: Vec<String>,
    /// Phase 5 per turn (send resets): the plan's pre-resolved skill acts (commit requests), the crew's NPC intents +
    /// who was present (the referee), the prep taken for this turn (its referee `say`), the STATE tracks before a
    /// file-writing save + the paths it saved (the referee's seen view). Twin: python _pre_reqs / _intents / _present /
    /// _prep / _pre_tracks / _saved_paths.
    pre_reqs: Vec<crate::core::records::J>,
    /// the single call's code rolls (scene_fix syncs its repair to them) + a tag that narrated the wrong outcome
    single_outs: Vec<Value>,
    dice_clash: bool,
    intents: Vec<Value>,
    present: Vec<String>,
    prep: std::collections::BTreeMap<String, crate::core::records::J>,
    /// phase6-update-audit.md #3: this turn's code_prep result + whether its prep rows were taken (once per turn: a
    /// crew / pipeline turn that falls back to app mode keeps them). Twin: python _cp / _prep is None.
    cp: Option<(String, Vec<(String, String, String, String)>)>,
    prep_taken: bool,
    /// phase6-robustness.md: esc while this engine's turn runs (main.rs holds a clone; send clears it)
    pub cancel: std::sync::Arc<std::sync::atomic::AtomicBool>,
    /// phase6-robustness.md: this turn's timed events + turn-keyed events to fire and the prep turn to drop, at its
    /// commit (a failed / cancelled turn leaves them for the retry). Twin: python _fire.
    fire: (Vec<String>, Vec<String>, Option<i64>),
    pre_tracks: Option<Tracks>,
    saved_paths: Vec<String>,
    /// legacy-ironman.md: New Game's Ironman choice (legacy::start at the first commit; main.rs sets it) and the last
    /// commit's legacy::on_turn ({ended, cause}: main.rs shows the death screen). Twin: python ironman / ended.
    pub ironman: Option<bool>,
    pub ended: Value,
}

/// Model calls stream for minutes on local models (a scene + save block, BOOKKEEP), and reqwest's blocking client
/// defaults to a 30 s timeout. reqwest blocking applies `timeout` per operation (the wait for the response headers and
/// each body read: blocking/client.rs execute, blocking/response.rs Read), so it is an idle limit, never a total
/// one: 15 s to connect, then up to HTTP_IDLE between bytes (= python's urllib timeout on the Ollama path, botocore
/// read_timeout). Every model call uses this client.
pub const HTTP_CONNECT: std::time::Duration = std::time::Duration::from_secs(15);
pub const HTTP_IDLE: std::time::Duration = std::time::Duration::from_secs(600);

pub fn http_client() -> reqwest::blocking::Client {
    reqwest::blocking::Client::builder().connect_timeout(HTTP_CONNECT).timeout(HTTP_IDLE).build()
        .unwrap_or_else(|_| reqwest::blocking::Client::new())
}

/// What the player sees of one turn: the @@SAVE filter (app mode), then the leak guard; `buf` keeps the text left on
/// screen (Discard applied, a leak replaced by the refusal). Twin: python RPGEngine._show.
#[derive(Default)]
struct Screen {
    app: bool,
    flt: SaveFilter,
    guard: crate::memory::leakguard::Stream,
    cg: crate::memory::guard::Watch,
    buf: String,
    mark: usize,
}

impl Screen {
    fn pass(&mut self, known: &std::collections::HashSet<u64>, user: &str, ev: Ev, emit: &mut dyn FnMut(Ev)) {
        let ev = if !self.app { ev } else {
            match ev {
                Ev::Delta(t) => {
                    let t = self.flt.feed(&t);
                    if t.is_empty() { return; }
                    Ev::Delta(t)
                }
                e @ (Ev::Mark | Ev::Discard) => {
                    let tail = self.flt.finish(false); // held text that turned out to be prose ends this message
                    if !tail.is_empty() { self.show(known, user, Ev::Delta(tail), emit); }
                    e
                }
                e => e,
            }
        };
        self.show(known, user, ev, emit)
    }

    /// The turn's last message ended (`cut` = the provider stopped it at the token limit): close the filter.
    fn end(&mut self, known: &std::collections::HashSet<u64>, user: &str, cut: bool, emit: &mut dyn FnMut(Ev)) {
        let tail = self.flt.finish(cut);
        if !tail.is_empty() { self.show(known, user, Ev::Delta(tail), emit); }
        for e in self.cg.end() { self.show1(known, user, e, emit); } // content guard: the held tail (+ classifier)
    }

    /// content-guard.md: text is held back to sentence ends, checked, then released (a refusal drops back to the mark).
    fn show(&mut self, known: &std::collections::HashSet<u64>, user: &str, ev: Ev, emit: &mut dyn FnMut(Ev)) {
        for e in self.cg.pass(ev) { self.show1(known, user, e, emit); }
    }

    fn show1(&mut self, known: &std::collections::HashSet<u64>, user: &str, ev: Ev, emit: &mut dyn FnMut(Ev)) {
        match ev {
            Ev::Delta(t) => {
                if self.guard.blocked {
                    return;
                }
                if self.guard.feed(known, &t) {
                    crate::memory::leakguard::log("output-blocked", user);
                    self.buf.truncate(self.mark);
                    self.buf.push_str(crate::memory::leakguard::REFUSAL);
                    emit(Ev::Discard);
                    emit(Ev::Delta(crate::memory::leakguard::REFUSAL.to_string()));
                } else {
                    self.buf.push_str(&t);
                    emit(Ev::Delta(t));
                }
            }
            Ev::Mark => { self.mark = self.buf.len(); emit(Ev::Mark) }
            Ev::Discard => { self.buf.truncate(self.mark); emit(Ev::Discard) }
            other => emit(other),
        }
    }
}

/// (seed, cursor, bad): seed_from(CAMPAIGN rng_seed) and STATE rng_cursor. No rng_seed -> seed_from(the campaign
/// folder name); no / non-ascii-digit rng_cursor -> 0; one above RNG_MAX -> 0 and `bad` = the value (a notice).
/// Twin: python RPGEngine._rng.
fn rng_of(camp: &std::path::Path) -> (u32, u32, String) {
    let field = |name: &str, key: &str| crate::core::store::read(&camp.join(name)).ok()
        .and_then(|b| crate::memory::ftsindex::looks::fields_of(&String::from_utf8_lossy(&b)).into_iter().find(|(k, _)| k == key).map(|(_, v)| v.trim().to_string()))
        .unwrap_or_default();
    let (seed, cur) = (field("CAMPAIGN.md", "rng_seed"), field("STATE.md", "rng_cursor"));
    let slug = camp.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default();
    let digits = !cur.is_empty() && cur.chars().all(|c| c.is_ascii_digit());
    let d = cur.trim_start_matches('0');
    let n: u32 = if digits && d.len() <= 7 { d.parse().unwrap_or(0) } else { 0 };
    let bad = if digits && (d.len() > 7 || n > RNG_MAX) { cur.chars().take(20).collect() } else { String::new() };
    (crate::core::pipeline::seed_from(if seed.is_empty() { &slug } else { &seed }), if bad.is_empty() { n } else { 0 }, bad)
}

/// Classic prompt with its SPEED + tools paragraphs swapped for the shared app wrapper, and the phase's rules
/// (setup | resume + s0..s9, reduced map on custom endpoints) right after the core rules. Twin: python _app_system.
fn app_system(classic: &str, sandbox: &Sandbox, phase: &str, reduced: bool) -> String {
    let t = crate::memory::memory::app_text;
    let (i, j) = (classic.find("SPEED —").unwrap_or(0), classic.find("=== core rules ===").unwrap_or(0));
    let k = classic.find("=== end core rules ===").map_or(classic.len(), |k| k + "=== end core rules ===".len());
    let parts: Vec<String> = if phase == "setup" { vec!["setup".into()] } else {
        std::iter::once("resume".to_string()).chain((0..10).map(|n| format!("s{n}"))).collect()
    };
    let mut rules: Vec<String> = parts.iter().map(|p| sandbox.stage_text(p)).filter(|t| !t.is_empty()).collect();
    // no topic tool: the rule files the pointers name are inlined instead — not on reduced (custom / local)
    // endpoints, whose small contexts are why they get the reduced map (+38-40K chars would undo it)
    if !reduced {
        let files: Vec<&str> = crate::memory::memory::app()["inline"][phase].as_array().into_iter().flatten().filter_map(|v| v.as_str()).collect();
        let have: Vec<&str> = std::iter::once("begin").chain(parts.iter().map(String::as_str)).collect();
        let refs = sandbox.ref_text(&files, &have);
        if !refs.is_empty() { rules.push(refs); }
    }
    let wrap = if phase == "setup" { format!("{}\n\n{}", t("wrapper"), t("setup")) } else { t("wrapper").to_string() };
    cut_pointers(&format!("{}{}\n\n{}\n\n{}\n{}\n{}{}", &classic[..i], wrap, &classic[j..k], t("rules_open"),
                          rules.join("\n\n"), t("rules_close"), &classic[k..]))
}

fn build_system(core: &str) -> String {
    let core = if core.is_empty() { "(embedded rules missing — rebuild with make_skillpack.py)" } else { core };
    let fx_list = crate::ui::fx::available_effects().join(", ");
    crate::ai::prompts::format(crate::ai::prompts::get("engine/wrapper-rust"),
                           &[("core", core), ("fx_list", &fx_list), ("confidential", crate::memory::leakguard::confidential())])
}

/// The Director's plan from its first reply, with ONE repair round when it does not parse; metrics get why it failed
/// (`plan_error`) and what the lenient parse repaired (`plan_fixed`). Twin: python _pipeline PLAN / _crew director().
fn plan_or_repair(text: &str, msgs: &[Value], call: &mut dyn FnMut(&[Value]) -> Result<String, String>) -> Result<Option<Value>, String> {
    use crate::core::pipeline as pl;
    let mut notes = Vec::new();
    let plan = pl::parse_plan(text, &mut notes);
    crate::core::metrics::plan_fixed(std::mem::take(&mut notes));
    let Err(err) = plan else { return Ok(plan.ok()) };
    crate::core::metrics::repair();
    crate::core::metrics::plan_error(&err);
    let mut m = msgs.to_vec();
    m.push(json!({"role": "assistant", "content": if text.is_empty() { EMPTY } else { text }}));
    m.push(json!({"role": "user", "content": pl::repair_prompt(text, &err)}));
    let plan = pl::parse_plan(&call(&m)?, &mut notes);
    crate::core::metrics::plan_fixed(notes);
    if let Err(e) = &plan {
        crate::core::metrics::plan_error(&format!(" | after repair: {e}"));
    }
    Ok(plan.ok())
}

/// The plan's `recall` terms (recall-upgrades.md), strings only. Twin: python plan.get("recall").
fn plan_recall(plan: &Value) -> Vec<String> {
    plan["recall"].as_array().into_iter().flatten().filter_map(|x| x.as_str().map(String::from)).collect()
}

fn plan_schema() -> (&'static str, Value) {
    ("turn_plan", crate::core::pipeline::data()["plan_schema"].clone())
}

/// One tool-less streamed call on the player's provider, usable from any thread (the crew's parallel agents and its
/// idle wave): [system, user, (assistant, user)...] -> (the whole text, it stopped at the token limit); each piece to
/// `on`. schema: (name, json schema) asked for where the server supports structured output (Ollama `format`, OpenAI
/// `response_format`); a server that rejects it (400/422 naming the format) is asked again without, and not asked
/// again this session. Metrics go to the calling thread's turn. Twin: python RPGEngine._once.
#[derive(Clone)]
struct Caller {
    cfg: Config,
    /// low-end-phase-AB.md: the shared prefix every call starts with under a local profile ("" = legacy shape)
    pre: String,
    /// content-guard.md: the rating line that ends every system prompt ("" = none)
    rate: String,
    http: reqwest::blocking::Client,
    schema_ok: std::sync::Arc<std::sync::atomic::AtomicBool>,
    tool_ok: std::sync::Arc<std::sync::atomic::AtomicBool>,
}

impl Caller {
    fn call(&self, msgs: &[Value], schema: Option<(&str, &Value)>, on: &mut dyn FnMut(&str)) -> Result<(String, bool), String> {
        use std::sync::atomic::Ordering::Relaxed;
        let lp = crate::ai::lowend::profile(&self.cfg.local_profile);
        let shaped;
        let msgs = if lp.is_some() && !self.pre.is_empty() { shaped = crate::ai::lowend::shape(msgs, &self.pre); &shaped[..] } else { msgs };
        // content-guard.md: the rating line ends every system prompt (constant per campaign: the prefix stays cached)
        let mut rated = msgs.to_vec();
        rated[0]["content"] = json!(crate::memory::guard::rated(msgs[0]["content"].as_str().unwrap_or(""), &self.rate));
        let full = rated.clone(); // with the schema text: a server that refuses structured output is asked again with this
        // token-cuts.md cut 6: the request carries the schema (Ollama format, OpenAI response_format, Bedrock forced
        // tool), so its copy in the prompt becomes one short line. Twin: python _once_raw / pipeline.schema_once.
        let structured = match self.cfg.provider.as_str() {
            "bedrock" => self.tool_ok.load(Relaxed),
            "openai" => self.schema_ok.load(Relaxed),
            _ => false,
        };
        if let (true, Some((_, sc))) = (structured, schema) {
            rated = crate::core::pipeline::schema_once(&rated, sc);
        }
        let msgs = &rated[..];
        let system = msgs[0]["content"].as_str().unwrap_or("").to_string();
        let rest = &msgs[1..];
        crate::core::metrics::round(&json!({"system": system, "messages": rest}));
        let mut text = String::new();
        let mut cut = false;
        // token-cuts.md cut 11: the structured (JSON) roles may run on a cheaper model (blank = the main one; never Ollama)
        let model = Some(self.cfg.json_model.trim()).filter(|m| schema.is_some() && !m.is_empty()).unwrap_or(&self.cfg.model).to_string();
        if self.cfg.provider == "bedrock" {
            let tool = schema.map(|(n, s)| (n, s, &*self.tool_ok));
            let cfg = Config { model: model.clone(), ..self.cfg.clone() };
            let fs = full[0]["content"].as_str().unwrap_or("").to_string();
            let t = crate::core::bedrock::stream_chat(&cfg, &self.http, &system, rest, self.cfg.max_tokens, tool, Some((&fs, &full[1..])), on, &mut cut)?;
            return Ok((t, cut));
        }
        let want = schema.filter(|_| self.schema_ok.load(Relaxed));
        if self.cfg.provider == "openai" {
            if let Some(root) = crate::ai::ollama::detect(&self.cfg) {
                let name = schema.map_or("", |s| s.0);
                // a local profile caps structured replies (the single call: its own cap) and samples per call kind
                let cap = lp.as_ref().filter(|_| schema.is_some()).map(|l| l.num(if name == "single" { "single_predict" } else { "json_predict" }));
                let kind = if name == "single" { "single" } else if schema.is_some() { "json" } else { "prose" };
                let mut body = crate::ai::ollama::body_with(&self.cfg, msgs, &json!([]), cap, kind);
                body.as_object_mut().map(|o| o.remove("tools"));
                if let Some(sc) = want {
                    body["format"] = crate::core::pipeline::schema_for("ollama", Some(sc)).unwrap_or(Value::Null);
                }
                let ctx = crate::ai::ollama::num_ctx(&self.cfg);
                crate::core::metrics::ollama(ctx, None);
                let mut got = 0;
                crate::ai::ollama::chat(&self.http, &self.cfg, &root, &body, |p| match p {
                    crate::ai::ollama::Piece::Delta(t) => { text.push_str(&t); on(&t); }
                    crate::ai::ollama::Piece::Discard => { text.clear(); on(DISCARD); } // an orphan </think>: all so far was reasoning
                    crate::ai::ollama::Piece::Done(v) => {
                        got = v["prompt_eval_count"].as_u64().unwrap_or(0);
                        cut = truncated(v["done_reason"].as_str().unwrap_or(""));
                        crate::core::metrics::usage(v["prompt_eval_count"].as_u64(), v["eval_count"].as_u64());
                        timings(&self.cfg, &root, &v);
                    }
                    crate::ai::ollama::Piece::Call(..) => {}
                })?;
                if got > 0 { crate::core::metrics::ollama(ctx, Some(got)); }
                return Ok((text, cut));
            }
            let mut body = json!({"model": model, "max_tokens": self.cfg.max_tokens, "messages": msgs, "stream": true,
                                  "stream_options": {"include_usage": true}});
            if let Some(sc) = want {
                body["response_format"] = crate::core::pipeline::schema_for("openai", Some(sc)).unwrap_or(Value::Null);
            }
            let resp = match post_openai(&self.http, &self.cfg, &body) {
                Err(e) if body.get("response_format").is_some() && schema_rejected(&e) => {
                    self.schema_ok.store(false, Relaxed); // this server has no json_schema response_format: parse + repair instead
                    body.as_object_mut().map(|o| o.remove("response_format"));
                    body["messages"] = json!(full);
                    post_openai(&self.http, &self.cfg, &body)?
                }
                r => r?,
            };
            let mut usage = (None, None, None);
            let r = sse(resp, |data| {
                let v: Value = serde_json::from_str(data).map_err(|e| format!("bad stream event: {e}"))?;
                usage_of(&v, &mut usage);
                if let Some(msg) = v["error"]["message"].as_str() {
                    return Err(format!("API stream error: {msg}"));
                }
                if let Some(f) = v["choices"][0]["finish_reason"].as_str() { cut = truncated(f); }
                if let Some(t) = v["choices"][0]["delta"]["content"].as_str().filter(|t| !t.is_empty()) {
                    text.push_str(t);
                    on(t);
                }
                Ok(())
            });
            crate::core::metrics::usage_c(usage.0, usage.1, usage.2);
            r?;
            return Ok((text, cut));
        }
        let body = json!({"model": model, "max_tokens": self.cfg.max_tokens, "stream": true, "messages": rest,
                          "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]});
        let mut usage = (None, None, None);
        let r = sse(post_anthropic(&self.http, &self.cfg, &body)?, |data| {
            let v: Value = serde_json::from_str(data).map_err(|e| format!("bad stream event: {e}"))?;
            usage_of(&v, &mut usage);
            if v["type"] == "error" {
                return Err(format!("API stream error: {}", v["error"]["message"].as_str().unwrap_or("unknown")));
            }
            if let Some(s) = v["delta"]["stop_reason"].as_str() { cut = truncated(s); }
            if let Some(t) = v["delta"]["text"].as_str().filter(|t| !t.is_empty()) {
                text.push_str(t);
                on(t);
            }
            Ok(())
        });
        crate::core::metrics::usage_c(usage.0, usage.1, usage.2);
        r?;
        Ok((text, cut))
    }

    /// A structured idle-wave reply: the first JSON object holding every required key of `schema`.
    fn ask(&self, msgs: &[Value], name: &str, schema: &Value) -> Option<crate::core::records::J> {
        self.ask_need(msgs, name, schema, schema)
    }

    /// `ask` with the structured output `schema`, accepting a reply that holds every required key of `need`.
    fn ask_need(&self, msgs: &[Value], name: &str, schema: &Value, need: &Value) -> Option<crate::core::records::J> {
        let text = self.call(msgs, Some((name, schema)), &mut |_| {}).ok()?.0;
        let req: Vec<&str> = need["required"].as_array().into_iter().flatten().filter_map(|v| v.as_str()).collect();
        crate::social::crew::objects(&text).into_iter().find(|v| matches!(v, crate::core::records::J::Obj(_)) && req.iter().all(|k| v.has(k)))
    }
}

/// `on` receives this instead of text when a reasoning block's orphan closing tag says everything streamed so far was
/// reasoning (the shown scene drops back to its mark). Twin: python _once ("discard", "").
pub const DISCARD: &str = "\u{0}discard";

/// A streamed piece -> the Screen event (DISCARD -> Discard).
fn piece(t: &str) -> Ev {
    if t == DISCARD { Ev::Discard } else { Ev::Delta(t.to_string()) }
}

/// Phase A: one native Ollama call's timings -> metrics calls[]; /api/ps once per turn (gpu). Twin: python _timings.
fn timings(cfg: &Config, root: &str, done: &Value) {
    if crate::core::metrics::call(done) && crate::ai::ollama::want_ps(cfg) {
        crate::core::metrics::gpu(crate::ai::ollama::ps(root, &cfg.model));
    }
}

/// The idle wave's rules parts (built on the turn's thread: the Sandbox stays there).
struct IdleRules {
    world: String,
    prep: String,
    /// the World Runner + Director prep merged (full crew, token-cuts.md cut 8): begin, s1, s6, s7 + the dial
    world_prep: String,
    /// a local profile's budget: the World Runner's off-screen cast (b.cast NPCs, cards capped at b.card)
    b: Option<crate::ai::lowend::Budget>,
}

/// agent-crew.md 2.4 IDLE WAVE, on its own thread while the player reads (its own thread-local metrics, never the
/// turn's cut flag). Every result is a prep row for turn+1 (take_prep drops it if the player was faster); failures
/// are silent. World Runner: off-screen NPCs + scheduled events; Heart: shared-turn scoring (code) and, for a pair
/// that is ready, one beat; Director prep: 2-3 pushes (full crew). Twin: python _idle_wave.
#[allow(clippy::too_many_arguments)]
fn idle_wave(caller: Caller, rules: IdleRules, camp: &std::path::Path, turn: i64, size: &str, moved: bool, present: &[String], scene: &str) {
    use crate::social::crew as cw;
    use crate::core::records::{put, J};
    crate::core::metrics::begin();
    let (world_mode, heart_mode, prep_on) = cw::idle_mode(size);
    let nxt = turn + 1;
    let last = cw::last_cap(scene, "idle_last_scene_cap"); // token-cuts.md cut 10
    let c = cw::c();
    let run_world = world_mode == "always" || (world_mode == "on_move" && moved);
    let merged = prep_on && run_world; // token-cuts.md cut 8: the Director prep rides the World Runner call
    let world = || {
        let st = crate::core::validate::state_map(camp);
        let mut off = cw::offscreen(camp, present);
        if let Some(b) = &rules.b {
            off.truncate(b.cast);
            for o in &mut off { o.card = crate::ai::lowend::cap(&o.card, b.card); }
        }
        let state: Vec<String> = ["world_date", "position", "scene", "present"].iter()
            .filter_map(|k| crate::core::validate::map_get(&st, k).filter(|v| !v.is_empty()).map(|v| format!("{k}: {v}"))).collect();
        let offs = off.iter().map(|o| format!("{} ({}):\n{}\nAGENDA: {}", o.name, o.id, o.card, o.agenda)).collect::<Vec<_>>().join("\n\n");
        let sch = &c[if merged { "world_prep_schema" } else { "world_schema" }];
        let (schema, mx, hz) = (sch.to_string(), cw::idle_n("offscreen_max").to_string(), cw::idle_n("event_horizon").to_string());
        let (threads, events, state) = (cw::threads_text(camp), cw::events_text(camp, turn), state.join("\n"));
        let offs = if offs.is_empty() { "(nobody)".to_string() } else { offs };
        let rl = if merged { &rules.world_prep } else { &rules.world };
        let mut msgs = cw::role_messages("world", &[("rules", rl), ("schema", &schema), ("max", &mx), ("horizon", &hz),
            ("last_scene", &last), ("threads", &threads), ("events", &events), ("state", &state), ("offscreen", &offs)]);
        if merged {
            msgs[0]["content"] = json!(format!("{}\n{}", msgs[0]["content"].as_str().unwrap_or(""), cw::text("world_pushes")));
        }
        let Some(mut w) = caller.ask_need(&msgs, "world", sch, &c["world_schema"]) else { return };
        if merged {
            let pushes = match w.get("pushes") { Some(J::Arr(a)) => a.iter().take(3).map(|x| J::Str(crate::core::records::py_str(x))).collect(), _ => vec![] };
            if let J::Obj(o) = &mut w { o.retain(|(k, _)| k != "pushes"); }
            cw::put_prep(camp, nxt, "director", &J::Obj(vec![("pushes".into(), J::Arr(pushes))]));
        }
        cw::schedule(camp, w.get("events"), turn);
        let ids: Vec<&str> = off.iter().map(|o| o.id.as_str()).collect();
        let mut moves = Vec::new();
        if let Some(J::Arr(os)) = w.get("offscreen") {
            for o in os {
                let Some(J::Str(npc)) = o.get("npc") else { continue };
                let npc = npc.to_lowercase();
                if !ids.contains(&npc.as_str()) { continue }
                let s = |k: &str| o.get(k).map_or(String::new(), crate::core::records::py_str);
                moves.push(cw::Intent::from([("npc".to_string(), npc), ("wants".into(), String::new()),
                    ("does".into(), format!("{} (at {})", s("does"), s("where"))), ("feels".into(), String::new())]));
            }
        }
        cw::save_agendas(camp, &moves, turn as u64);
        cw::put_prep(camp, nxt, "world", &w);
    };
    let heart = || {
        let Some((a, b)) = cw::heart_pairs(camp, present, turn, &heart_mode) else { return };
        let cs = cw::cards(camp);
        let cget = |x: &str| cs.iter().find(|(k, _)| k == x).map_or("", |(_, v)| v.as_str()).to_string();
        let card = |x: &str| { let k = cget(x); cw::cap(if k.is_empty() && x == cw::HERO { "(the hero: see CHARACTER.md)" } else { &k }, 1500) };
        let name = |x: &str| if x == cw::HERO { "the hero".to_string() } else { cw::name(&cget(x), x) };
        let n = cw::together(camp, &a, &b).to_string();
        let camp_text = crate::core::store::read_to_string(&camp.join("CAMPAIGN.md")).unwrap_or_default();
        let cm = crate::core::records::state_map_text(&camp_text.replace("\r\n", "\n"));
        let rating = Some(crate::core::validate::clamp_rating(&cm)).filter(|v| !v.is_empty()).unwrap_or_else(|| "standard".into());
        let schema = c["heart_schema"].to_string();
        let (an, bn, ac, bc, btw) = (name(&a), name(&b), card(&a), card(&b), cw::between(camp, &a, &b));
        let msgs = cw::role_messages("heart", &[("schema", &schema), ("rating", &rating), ("a", &a), ("b", &b), ("a_name", &an),
            ("b_name", &bn), ("a_card", &ac), ("b_card", &bc), ("between", &btw), ("together", &n)]);
        let Some(J::Obj(mut hb)) = caller.ask(&msgs, "heart", &c["heart_schema"]) else { return };
        if hb.iter().any(|(k, v)| k == "kind" && *v == J::s("none")) { return }
        put(&mut hb, "pair", J::Arr(vec![J::s(&a), J::s(&b)]));
        let shift = hb.iter().find(|(k, _)| k == "shift").map(|(_, v)| v.clone()).filter(J::truthy).unwrap_or(J::Obj(vec![]));
        put(&mut hb, "changes", J::Arr(cw::heart_changes(camp, &a, &b, &shift)));
        cw::put_prep(camp, nxt, "heart", &J::Obj(hb));
    };
    let director_prep = || {
        let (schema, threads, events) = (c["prep_schema"].to_string(), cw::threads_text(camp), cw::events_text(camp, turn));
        let msgs = cw::role_messages("prep", &[("rules", &rules.prep), ("schema", &schema), ("last_scene", &last),
            ("threads", &threads), ("events", &events)]);
        let Some(p) = caller.ask(&msgs, "prep", &c["prep_schema"]) else { return };
        let pushes = match p.get("pushes") { Some(J::Arr(a)) => a.iter().take(3).map(|x| J::Str(crate::core::records::py_str(x))).collect(), _ => vec![] };
        cw::put_prep(camp, nxt, "director", &J::Obj(vec![("pushes".into(), J::Arr(pushes))]));
    };
    // each job on its own thread with its own metrics (calls[].role), merged here; the next turn's line carries them
    let run = |role: &str, f: &(dyn Fn() + Sync)| { crate::core::metrics::begin(); crate::core::metrics::set_role(role); f(); crate::core::metrics::take() };
    let fw = || fill_world(&caller, camp, turn); // era-world.md: a stub reached is filled now
    // skill-smith.md: the Skill-smith (ONE call, <= 3 jobs, its tier's kinds) and the Institution writer (only when a
    // trial named an institution this turn); single = neither (code names / templates). Planned here (code only).
    let single = crate::ai::lowend::profile(&caller.cfg.local_profile).is_some_and(|l| l.single());
    let tier = if single { "single" } else { size };
    let saved = crate::core::store::save_of(camp).is_some();
    let sjobs = if saved { crate::power::smith::jobs(camp, tier) } else { vec![] };
    let cm = crate::core::records::state_map_text(&crate::core::store::read_to_string(&camp.join("CAMPAIGN.md")).unwrap_or_default().replace("\r\n", "\n"));
    let cg = |k: &str| cm.iter().find(|(x, _)| x == k).map(|(_, v)| v.clone()).unwrap_or_default();
    let genre = format!("{} {}", cg("genre_lens"), cg("genre")).trim().to_string();
    if let Some(ot) = crate::power::trials::open_trial(camp).filter(|_| saved) { // a trial's new institution: the code template, at once
        let inst = ot["institution"].as_str().unwrap_or("");
        if !inst.is_empty() && crate::power::institution::get(camp, inst).is_none() {
            crate::power::institution::institution(camp, inst, ot["kind"].as_str().unwrap_or(""), &genre);
        }
    }
    let pend = if tier != "single" && saved { crate::power::institution::pending(camp) } else { vec![] };
    let smith_job = || {
        let (mut left, mut lines) = (sjobs.clone(), Vec::new());
        json_ask(&caller, crate::power::smith::messages(camp, &sjobs), "smith", &crate::power::smith::s()["schema"], |reply| {
            let (_, errors, ops, renamed, _) = crate::power::smith::keep(camp, &left, reply, turn);
            if !ops.is_empty() { // tags of bare skills: code-made rows, applied to the current turn (no new turn file)
                let _ = crate::core::records::apply_to(camp, &ops, &json!({"mode": "SMITH"}), false);
            }
            lines.extend(crate::power::smith::renamed_lines(&renamed));
            let bad: Vec<String> = errors.iter().map(|e| e.split(':').next().unwrap_or("").to_string()).collect();
            left.retain(|j| bad.iter().any(|b| j["id"] == b.as_str()));
            errors
        });
        if !lines.is_empty() { // a story-safe rename note for the Director
            cw::put_prep(camp, nxt, "smith", &J::Obj(vec![("lines".into(), J::Arr(lines.into_iter().map(J::Str).collect()))]));
        }
    };
    let inst_job = || {
        let st = crate::core::validate::state_map(camp);
        let pos = crate::core::validate::map_get(&st, "position").unwrap_or("").to_string();
        for rec in &pend {
            json_ask(&caller, crate::power::institution::messages(rec, &genre, &pos), "institution", &crate::power::institution::i()["schema"],
                     |reply| crate::power::institution::keep(camp, rec, reply));
        }
    };
    let spent = usize::from(!sjobs.is_empty() && size == "small"); // small: the Smith takes the wave budget's one slot first
    let fp = || fill_phase3_spent(&caller, camp, turn, spent); // a merchant here / the quest giver, when needed
    std::thread::scope(|sc| {
        let mut hs = vec![sc.spawn(|| run("fill", &fw)), sc.spawn(|| run("fill", &fp)), sc.spawn(|| run("heart", &heart))];
        if !sjobs.is_empty() {
            hs.push(sc.spawn(|| run("smith", &smith_job)));
        }
        if !pend.is_empty() {
            hs.push(sc.spawn(|| run("institution", &inst_job)));
        }
        if run_world {
            hs.push(sc.spawn(|| run("world", &world)));
        }
        if prep_on && !merged {
            hs.push(sc.spawn(|| run("prep", &director_prep)));
        }
        for h in hs {
            if let Ok(p) = h.join() { crate::core::metrics::merge(p); }
        }
    });
    crate::core::metrics::stash_idle();
}

impl Engine {
    pub fn new(cfg: Config) -> Self {
        // custom / local endpoints get the reduced rules (silent; see config::is_custom_endpoint)
        let reduced = cfg.is_custom_endpoint();
        let pack = skillpack::load();
        let s5_secs: Vec<String> = pack.stages.get("s5").map(|ids| ids.iter().filter_map(|i| pack.sections.get(i))
            .map(|s| s.text.clone()).collect()).unwrap_or_default();
        let s5_full = s5_secs.join("\n\n");
        let sandbox = Sandbox::new(pack, PathBuf::from(&cfg.games_dir), reduced);
        let classic = build_system(&sandbox.stage_text("begin"));
        let app = cfg.app_mode();
        let system = if app { app_system(&classic, &sandbox, "setup", reduced) } else { classic.clone() };
        let names: Vec<&str> = crate::memory::memory::app()["tools"].as_array().into_iter().flatten().filter_map(|v| v.as_str()).collect();
        let tools = if app {
            json!(tool_schemas().as_array().unwrap().iter().filter(|t| names.contains(&t["name"].as_str().unwrap_or(""))).cloned().collect::<Vec<_>>())
        } else {
            tool_schemas()
        };
        // the leak filter always knows the FULL rules, whatever this session is served
        let known = crate::memory::leakguard::known(sandbox.all_sections());
        Engine {
            known,
            pipe: cfg.turn_mode() == "pipeline",
            s5_full,
            lp: crate::ai::lowend::profile(&cfg.local_profile),
            pre: String::new(),
            rate: crate::memory::guard::rating_line(""),
            want: Default::default(),
            mv: String::new(),
            at0: String::new(),
            scene0: String::new(),
            road0: String::new(),
            guarded: false,
            dramatic: false,
            s5_secs,
            crew: cfg.turn_mode() == "crew",
            idle: None,
            schema_ok: std::sync::Arc::new(std::sync::atomic::AtomicBool::new(true)),
            tool_ok: std::sync::Arc::new(std::sync::atomic::AtomicBool::new(true)),
            last_scene: String::new(),
            piped: false,
            cut: false,
            scope: None,
            pack: None,
            errs: Vec::new(),
            retry_due: false,
            hint: String::new(),
            retrying: false,
            http: http_client(),
            sandbox,
            system,
            messages: Vec::new(),
            turns: Vec::new(),
            scenes: Vec::new(),
            cfg,
            loaded: None,
            phase: "setup",
            classic,
            tools,
            noticed: (false, false),
            calls: 0,
            dial: String::new(),
            pass_out: String::new(),
            due: Vec::new(),
            p2: None,
            keep: None,
            changes: Vec::new(),
            wear: Vec::new(),
            pre_reqs: Vec::new(),
            single_outs: Vec::new(),
            dice_clash: false,
            intents: Vec::new(),
            present: Vec::new(),
            prep: Default::default(),
            cp: None,
            prep_taken: false,
            cancel: Default::default(),
            fire: Default::default(),
            pre_tracks: None,
            saved_paths: Vec::new(),
            ironman: NEW_IRONMAN.lock().unwrap_or_else(|p| p.into_inner()).take(),
            ended: Value::Null,
        }
    }

    /// App mode: setup -> play once per campaign: rebuild the system prompt (openai: replace messages[0]).
    /// low-end-phase-CDE.md §C: switch the local profile between turns (/calibrate). Twin: python set_profile.
    pub fn set_profile(&mut self, name: &str, auto: &str) {
        self.cfg.local_profile = name.into();
        self.cfg.local_profile_auto = auto.into();
        self.lp = crate::ai::lowend::profile(name);
        self.pre.clear();
    }

    fn set_phase(&mut self, phase: &'static str) {
        if phase == self.phase {
            return;
        }
        self.phase = phase;
        self.system = app_system(&self.classic, &self.sandbox, phase, self.cfg.is_custom_endpoint());
        if phase == "play" && !self.dial.is_empty() {
            self.system = format!("{}\n\n{}", self.system, self.dial);
        }
        if self.messages.first().is_some_and(|m| m["role"] == "system") {
            self.messages[0] = json!({"role": "system", "content": self.system});
        }
    }

    /// The campaign folder this session wrote to, if any (the HUD follows it).
    pub fn campaign(&self) -> Option<PathBuf> {
        self.sandbox.campaign()
    }

    /// Run one player turn through model + tools, streaming events to `emit`. Every provider
    /// path funnels through here, so the leak guard sits once on the shown text.
    /// Events (twin of python engine.send): Mark = new assistant message, Delta = streamed
    /// prose, Discard = drop text since the last Mark (a short pre-tool note, not the scene),
    /// Status = friendly status line. Tool traffic is never shown.
    pub fn send(&mut self, user: &str, emit: &mut dyn FnMut(Ev)) -> Result<(), String> {
        // phase6-robustness.md: Esc (CANCEL) stops the turn, nothing is saved, the turn leaves no trace in the history;
        // a turn that ended without its commit undoes its journalled doc writes (stage in send_guarded). Twin: python send.
        self.cancel.store(false, Relaxed);
        set_cancel_flag(Some(self.cancel.clone()));
        self.fire = Default::default();
        let (n0, t0, s0) = (self.messages.len(), self.turns.len(), self.scenes.len());
        (self.retry_due, self.retrying) = (false, false);
        let mut r = self.send_turn(user, emit);
        // content-guard.md: the reply was refused (output only; a refused move never gets here): discard the turn and run
        // the SAME move once more with a hidden rewrite hint. Every turn mode funnels through here. Twin: python send.
        if self.retry_due && r.is_ok() && !self.cancel.load(Relaxed) {
            self.unsaved();
            self.messages.truncate(n0);
            self.turns.truncate(t0);
            self.scenes.truncate(s0);
            (self.retrying, self.hint) = (true, crate::memory::guard::retry_hint().to_string());
            r = self.send_turn(user, emit);
            (self.retrying, self.hint) = (false, String::new());
        }
        set_cancel_flag(None);
        self.unsaved();
        if self.cancel.load(Relaxed) {
            self.messages.truncate(n0);
            self.turns.truncate(t0);
            self.scenes.truncate(s0);
            return Err(CANCELLED.into());
        }
        r
    }

    /// The turn ended without its commit (cancel, provider error, a failed commit): undo its journalled doc writes.
    fn unsaved(&mut self) {
        let Some(camp) = self.sandbox.campaign().or_else(|| self.loaded.clone()) else { return };
        if let Some(s) = crate::core::store::save_of(&camp) {
            // the typed view the HUD reads follows the docs back; a failure: load restores it then (open_campaign)
            if let Err(e) = s.restore().and_then(|n| if n > 0 { crate::core::store::refresh(&s) } else { Ok(()) }) {
                crate::core::metrics::event("restore_error", &e);
            }
        }
    }

    fn send_turn(&mut self, user: &str, emit: &mut dyn FnMut(Ev)) -> Result<(), String> {
        // content-guard.md: player input is checked before any generation (refused = no model call, no turn)
        let camp0 = self.sandbox.campaign().or_else(|| self.loaded.clone());
        let (act, said) = crate::memory::guard::screen_input(user, camp0.as_deref(), Some(&self.cfg));
        if act == "refuse" || act == "support" { // support: a crisis notice (content-guard.md), no model call
            emit(Ev::Mark);
            emit(Ev::Delta(said));
            return Ok(());
        }
        let user = said.as_str();
        self.rate = crate::memory::guard::rating_line(&crate::memory::guard::rating(camp0.as_deref()));
        self.turns.push(self.messages.len());
        let writes = self.sandbox.writes();
        self.sandbox.begin_turn();
        let (t0, mut nudge) = (std::time::Instant::now(), false);
        crate::core::metrics::begin();
        (self.due, self.p2) = (Vec::new(), None); // Phase 2: events fired this turn; the single GM's time report
        (self.changes, self.wear) = (Vec::new(), Vec::new()); // Phase 3: the single GM's requests; hero-check skill terms
        (self.pre_reqs, self.intents, self.present, self.prep) = (Vec::new(), Vec::new(), Vec::new(), Default::default()); // Phase 5
        (self.cp, self.prep_taken) = (None, false); // once per turn
        (self.pre_tracks, self.saved_paths) = (None, Vec::new());
        // metrics: chars of prose left on screen (Discard drops back to the last Mark)
        fn count(ev: &Ev, shown: &mut usize, mark: &mut usize, t0: std::time::Instant) {
            match ev {
                Ev::Mark => *mark = *shown,
                Ev::Delta(t) => {
                    // code-printed lines (the referee say "*..*\n\n", the shown notes "\n\n*..*") are not prose (python
                    // counts the model's scene only). ponytail: by shape; a model chunk of exactly that shape is missed too
                    let code = (t.starts_with('*') && t.ends_with("*\n\n")) || (t.starts_with("\n\n*") && t.ends_with('*'));
                    if !code {
                        *shown += t.chars().count();
                    }
                    // referee.md must-fix 5: secs to the first scene text
                    if !t.trim().is_empty() && !code {
                        crate::core::metrics::first(t0.elapsed().as_secs_f64());
                    }
                }
                Ev::Discard => *shown = *mark,
                Ev::Status(_) => {}
            }
        }
        let (mut shown, mut mark) = (0usize, 0usize);
        let mut r = self.send_guarded(user, &mut |ev: Ev| {
            count(&ev, &mut shown, &mut mark, t0);
            emit(ev)
        });
        // an existing campaign (or an app-mode setup turn) that saved nothing, or a block with failed saves: one silent
        // commit round (its text is never shown; the retry lists the errors); a pipeline turn's BOOKKEEP had its own
        let mut errs = std::mem::take(&mut self.errs);
        let setup = self.cfg.app_mode() && self.phase == "setup";
        // group1: a pack start nudges only while the new hero is missing, and asks for just that (the 12-16 run re-sent
        // every world file in a second 7K-token round); a refused world-file rewrite there is a metrics note, not a
        // retry. Twin: python _send.
        let need = self.pack.as_deref().map(crate::pack::worldpack::missing);
        if need.as_ref().is_some_and(|n| n.is_empty()) && !errs.is_empty() {
            crate::core::metrics::event("save_errors", &errs.join("; ").chars().take(300).collect::<String>());
            errs.clear();
        }
        let go = match &need {
            Some(n) => !n.is_empty(),
            None => !errs.is_empty() || ((self.sandbox.campaign().is_some() || setup) && self.sandbox.writes() == writes),
        };
        if r.is_ok() && !self.piped && !self.retry_due && go {
            emit(Ev::Status(SAVING.into()));
            let (app, mut nf) = (self.cfg.app_mode(), SaveFilter::default());
            nudge = true;
            self.sandbox.unstick();
            let need = need.unwrap_or_default();
            let why = if !need.is_empty() { format!("missing: {}", need.join("; ")) }
                else if !errs.is_empty() { format!("errors: {}", errs.join("; ")) } else { "nothing saved".into() };
            crate::core::metrics::event("nudge", &why.chars().take(300).collect::<String>()); // why the extra round ran
            let retry = crate::memory::memory::app_text("retry").replace("{errors}", &errs.join("\n"));
            let nudge_text = if !need.is_empty() {
                let list: Vec<String> = need.iter().map(|x| format!("- {x}")).collect();
                crate::memory::memory::app_text("pack_nudge").replace("{missing}", &list.join("\n"))
                    + &if errs.is_empty() { String::new() } else { format!("\n{retry}") }
            }
            else if !errs.is_empty() { retry }
                else if setup { crate::memory::memory::app_text("setup_nudge").to_string() }
                else if app { crate::memory::memory::app_text("nudge").to_string() } else { commit_nudge().to_string() };
            // errors come back through the Result; nudge text is never shown, only its @@SAVE block counts. content-guard.md:
            // its prose still goes through a Watch of its own so the history keeps it cleaned (scrub), like any model output
            let (n1, cw_camp) = (self.messages.len(), self.sandbox.campaign().or_else(|| self.loaded.clone()));
            let mut nw = crate::memory::guard::Watch::new(cw_camp, Some(&self.cfg), &nudge_text);
            let mut quiet = |ev: Ev| match ev {
                Ev::Delta(t) => {
                    let p = if app { nf.feed(&t) } else { t };
                    if !p.is_empty() { nw.pass(Ev::Delta(p)); }
                }
                e @ (Ev::Mark | Ev::Discard) => {
                    let tail = if app { nf.finish(false) } else { String::new() };
                    if !tail.is_empty() { nw.pass(Ev::Delta(tail)); }
                    nw.pass(e);
                }
                Ev::Status(_) => {}
            };
            r = self.send_raw(&nudge_text, &mut quiet);
            let tail = nf.finish(self.cut);
            if !tail.is_empty() { nw.pass(Ev::Delta(tail)); }
            nw.end();
            scrub(&mut self.messages[n1..], &nw, self.cfg.provider == "bedrock");
            self.errs = self.save_blocks(&mut nf);
        } else {
            self.errs = errs;
        }
        // paid GUI round 1 (engine-fixes-2026-12-15.md): a pack start answered with one plan line + save blocks showed no
        // scene. The campaign is saved now: drop that line, one more round writes the opening (its blocks are saved).
        // Twin: python RPGEngine._send (the opening round).
        let made = self.sandbox.campaign().is_some_and(|c| crate::core::store::is_file(&c.join("STATE.md")));
        let short = self.last_scene.trim().chars().count(); // send_guarded's shown text (python _show's return)
        if setup && r.is_ok() && !self.guarded && made && short < crate::memory::memory::app()["opening_min"].as_u64().unwrap_or(0) as usize {
            crate::core::metrics::event("opening", &format!("the setup reply showed {short} chars"));
            let mut out = |ev: Ev| { count(&ev, &mut shown, &mut mark, t0); emit(ev) };
            out(Ev::Discard); // the plan line goes (the text since the last mark; both UIs start a turn at mark 0)
            let known = std::mem::take(&mut self.known);
            let mut sc = Screen { app: true, cg: crate::memory::guard::Watch::new(camp0.clone(), Some(&self.cfg), user), ..Screen::default() };
            sc.cg.retry = !self.retrying; // the same rewrite rule as the setup reply's own Watch
            let n1 = self.messages.len();
            r = self.send_raw(crate::memory::memory::app_text("opening"), &mut |ev| sc.pass(&known, user, ev, &mut out));
            sc.end(&known, user, self.cut, &mut out);
            scrub(&mut self.messages[n1..], &sc.cg, self.cfg.provider == "bedrock");
            self.known = known;
            self.retry_due = sc.cg.retry && sc.cg.refused;
            if r.is_ok() {
                self.last_scene = crate::core::pipeline::clean_rolls(&sc.buf);
            }
            let more = self.save_blocks(&mut sc.flt);
            self.errs.extend(more);
        }
        if self.p2.is_some() && self.sandbox.writes() > writes { // phase2-app-mode.md: the code-owned commit
            if let Some(camp) = self.sandbox.campaign().or_else(|| self.loaded.clone()) {
                if let Err(e) = self.app_commit(&camp, user, emit) { // the turn is saved; the clock step must not lose it
                    emit(Ev::Status(crate::core::pipeline::fill(crate::core::pipeline::data()["bookkeep_error"].as_str().unwrap_or(""), &[("error", &e)])));
                }
            }
        }
        if !self.errs.is_empty() {
            emit(Ev::Status(notice(&std::mem::take(&mut self.errs))));
        }
        for n in crate::ai::ollamactl::take_notices() { emit(Ev::Status(n)); } // low-end-phase-CDE.md §D: a model fallback
        self.records(writes);
        // the turn is over (nudge included): shrink old turns' tool traffic / prose
        self.scenes.push(crate::core::metrics::scene_key(self.sandbox.campaign().as_deref()));
        if self.cfg.compact_on() { crate::memory::compaction::compact_native(&mut self.messages, &self.turns, &self.scenes, self.cfg.app_mode()); }
        // v2-C metrics line (secs include the nudge + compaction, as python)
        let scene = self.scenes.last().cloned().unwrap_or_default();
        // no line for a turn that failed out (python: send raised / was abandoned before its end)
        if r.is_ok() {
            if let Some(slug) = self.sandbox.campaign().or_else(|| self.loaded.clone()).and_then(|c| c.file_name().map(|n| n.to_string_lossy().into_owned())) {
                crate::core::metrics::campaign(&slug); // tokens.rs totals by it (/status)
            }
            let line = crate::core::metrics::finish(&self.cfg.provider, &self.cfg.model, nudge,
                self.sandbox.writes() > writes, shown, &scene, t0.elapsed().as_secs_f64(), self.cfg.turn_mode());
            crate::core::metrics::append(&line);
            // low-end-phase-CDE.md §C: the auto profile follows this turn's measured speed
            if let Ok(rec) = serde_json::from_str::<Value>(&line) {
                if crate::core::hw::live(&mut self.cfg, &rec).is_some() {
                    self.lp = crate::ai::lowend::profile(&self.cfg.local_profile);
                    self.pre.clear();
                }
            }
        } else {
            crate::core::metrics::begin();
        }
        r
    }

    /// Records (agent-crew.md 2.2): a turn that saved refreshes the typed view (stats, items, skills) the UI reads, and
    /// every BACKUP_EVERY turns takes a db backup. The docs already hold the turn (each write is committed). Twin:
    /// python RPGEngine._records.
    fn records(&self, writes: usize) {
        let Some(camp) = self.sandbox.campaign().or_else(|| self.loaded.clone()) else { return };
        if self.sandbox.writes() == writes { return; }
        let Some(save) = crate::core::store::save_of(&camp) else { return };
        // the turn is saved; a stale view must not break play (the first error is a metrics note)
        let fresh = crate::core::store::refresh(&save); // phase6-robustness.md: records apply derived already
        crate::core::clock::anchor(&camp); // test 1b: the setup / pack-start turn's first header already reads the anchored year
        crate::world::explore::note_visit(&camp); // B6: the hero's place is visited (fast travel) however the turn moved them
        let st =crate::core::validate::state_map(&camp);
        let n: String = crate::core::validate::map_get(&st, "last_turn").unwrap_or("").chars().filter(char::is_ascii_digit).collect();
        if let Err(e) = fresh.and(crate::core::store::maybe_backup(&save, n.parse().unwrap_or(0)).map(|_| ())) {
            crate::core::metrics::event("records_error", &e);
        }
    }

    fn send_guarded(&mut self, said: &str, emit: &mut dyn FnMut(Ev)) -> Result<(), String> {
        crate::memory::leakguard::check_request(said);
        self.piped = false;
        // the opened (loaded) campaign counts too; its play turns carry the FILES section
        let camp = self.sandbox.campaign().or_else(|| self.loaded.clone());
        let play = self.cfg.app_mode() && camp.as_ref().is_some_and(|c| crate::core::store::is_file(&c.join("STATE.md")));
        // before set_phase: the play prompt carries the dial (classic mode: only the campaign this session wrote)
        let dial_camp = if self.cfg.app_mode() { camp.clone() } else { self.sandbox.campaign() };
        self.apply_dial(dial_camp.as_deref());
        if self.cfg.app_mode() {
            self.set_phase(if play { "play" } else { "setup" });
        }
        let rated = crate::memory::guard::rated(&self.system, &self.rate); // content-guard.md: the rating line on the GM prompt
        if rated != self.system {
            self.system = rated;
            if self.messages.first().is_some_and(|m| m["role"] == "system") {
                self.messages[0] = json!({"role": "system", "content": self.system});
            }
        }
        self.scope = if play { camp.clone() } else { None }; // a block never writes outside the campaign being played
        self.pack = None;
        if let (true, Some(s)) = (play, camp.as_deref().and_then(crate::core::store::save_of)) {
            let _ = s.stage(); // phase6-robustness.md: this turn's doc writes count only once its commit lands
        }
        if let (true, Some(c)) = (play, camp.as_deref()) { // test 1c: play never runs on an unlocked all-zero hero
            let fixed = crate::core::records::hero_fallback(c);
            if !fixed.is_empty() {
                crate::core::metrics::event("hero_fallback", &fixed);
                emit(Ev::Status(format!("The hero sheet was unfinished: {fixed}.")));
            }
        }
        crate::core::metrics::set_role("gm");
        crate::core::metrics::profile(&self.cfg.local_profile);
        if let (true, Some(c)) = (play, camp.as_deref()) { // the relevance words: every tier (the request menu, token-cuts.md cut 4)
            self.pre = if self.lp.is_some() { self.prefix(c) } else { String::new() };
            let h = crate::ui::hud::Hud::load(c);
            self.want = crate::ai::lowend::words(&[said, &h.present.join(" "), &h.position]);
            self.mv = said.to_string();
        }
        // the travel-time floor: where the hero stood before any save of this turn moved them (+ the road a stopped
        // /travel left them on: paid GUI round 1)
        (self.at0, self.road0) = match (play, camp.as_deref()) {
            (true, Some(c)) if crate::core::store::save_of(c).is_some() => (crate::world::explore::origin(c), crate::world::explore::pos(c).1),
            _ => Default::default(),
        };
        if play {
            self.scene0 = self.last_scene.clone(); // the scene the player answers (needs::claim_guard)
        }
        let known = std::mem::take(&mut self.known);
        // stage 2: the @@SAVE block never reaches the screen (filtered before the leak guard and the corner loader)
        let mut scr = Screen { app: self.cfg.app_mode(), cg: crate::memory::guard::Watch::new(camp.clone(), Some(&self.cfg), said), ..Screen::default() };
        scr.cg.retry = !self.retrying; // the first attempt: a refusal is rewritten once, not shown
        self.retry_due = false;
        let mut r = Ok(());
        if (self.pipe || self.crew) && play {
            let cp = camp.clone().unwrap_or_else(|| PathBuf::from("."));
            let r2 = if self.crew || self.lp.as_ref().is_some_and(|l| l.single()) { self.crew_turn(said, &cp, &known, &mut scr, emit) } else { self.pipeline(said, &cp, &known, &mut scr, emit) };
            match r2 {
                Ok(true) => self.piped = true,
                Ok(false) => crate::core::metrics::fallback(), // the plan stayed bad: app mode (nothing was shown yet)
                Err(e) => {
                    self.record(said, STUCK); // keeps user/assistant alternation for later turns
                    r = Err(e);
                }
            }
        }
        if r.is_ok() && !self.piped {
            // problem 2: a play turn's first call carries the MEMORY block (never the nudge round)
            let mut user = if play {
                let u = crate::memory::memory::for_turn_b(camp.as_deref(), said, self.cfg.memory_on(), "files", self.lp.as_ref().map(|l| &l.b));
                self.sandbox.attach(crate::memory::memory::attached(&u));
                match camp.as_deref() {
                    Some(c) => {
                        let u = self.app_prep(c, u);
                        say(&self.prep, emit); // referee.md: the in-story correction first (before the GM's reply)
                        u
                    }
                    None => u,
                }
            } else if self.cfg.app_mode() { // test 1b: a pack start carries the unpacked folder's files (no ~15 read rounds)
                let (slug, hero) = crate::memory::memory::pack_game(said);
                let g = std::path::Path::new(&self.cfg.games_dir).join(&slug);
                let g = (!slug.is_empty() && g.join("PACK.md").is_file()).then_some(g);
                if let Some(g) = g.as_ref() {
                    if !crate::core::store::is_open(g) { let _ = crate::core::store::open_campaign(g); }
                    if !hero.is_empty() { // group1: the re-init is code's; the GM writes only the new hero + the opening
                        let done = crate::pack::worldpack::claim(g, &hero);
                        crate::core::metrics::event("pack_claim", &if done.is_empty() { "-".to_string() } else { done.join(", ") });
                        (self.pack, self.scope) = (Some(g.clone()), Some(g.clone())); // its blocks land in the pack's folder
                    }
                }
                let pf = g.as_deref().map(crate::memory::memory::pack_files).unwrap_or_default();
                self.sandbox.attach(crate::memory::memory::attached(&pf));
                if pf.is_empty() { said.to_string() } else { format!("{said}\n\n{pf}") }
            } else {
                crate::memory::memory::for_turn(self.sandbox.campaign().filter(|_| self.cfg.memory_on()).as_deref(), said)
            };
            // the last thing the model reads (after MEMORY/FILES + the move): save in the first reply
            if self.cfg.app_mode() { user.push_str(&crate::memory::memory::remind()); }
            if !self.hint.is_empty() { user.push_str("\n\n"); user.push_str(&self.hint); } // the rewrite attempt: hidden from the player
            let user = &user;
            let n0 = self.messages.len();
            r = self.send_raw(user, &mut |ev| scr.pass(&known, user, ev, emit));
            scr.end(&known, user, self.cut, emit);
            scrub(&mut self.messages[n0..], &scr.cg, self.cfg.provider == "bedrock");
            self.errs = self.save_blocks(&mut scr.flt);
        }
        self.known = known;
        self.retry_due = scr.cg.retry && scr.cg.refused;
        self.guarded = scr.cg.refused || scr.guard.blocked;
        if r.is_ok() {
            self.last_scene = crate::core::pipeline::clean_rolls(&scr.buf); // test 1c: roll math never stays in the stored prose
        }
        r
    }

    // ------------------------------------------------------------ stage 4: the three-role pipeline
    /// The role's rules parts (pipeline.json) from the Sandbox (reduced map on custom endpoints), except s5: NARRATE
    /// always gets the FULL narration rules. `resume` goes right after begin. Twin: python _role_rules.
    fn role_rules(&self, role: &str, resume: bool) -> String {
        if self.lp.is_some() { // the rules (and the dial) are in the shared prefix: only the role's own extras stay
            return if role == "plan" { crate::social::situation::prompt_lines() } else { String::new() };
        }
        let mut ps: Vec<String> = match crate::social::crew::c()["roles"][role]["parts"].as_array() {
            Some(a) => a.iter().filter_map(|p| p.as_str().map(str::to_string)).collect(),
            None => crate::core::pipeline::parts(role),
        };
        if resume { ps.insert(1.min(ps.len()), "resume".into()); }
        // s5 = the full narration rules; "<file>#<section>" = that one section (token-cuts.md cut 2: actor-lite NPC rules)
        let mut parts: Vec<String> = ps.iter().map(|p| if p == "s5" { self.s5_full.clone() }
                                                      else if p.contains('#') { self.sandbox.section_text(p) }
                                                      else { self.sandbox.stage_text(p) })
            .filter(|t| !t.is_empty()).collect();
        // consequence dial: the Director / narrator / Scene Writer / Director prep read the level + the fairness floor
        if matches!(role, "plan" | "narrate" | "scene" | "prep" | "world_prep") && !self.dial.is_empty() {
            parts.push(self.dial.clone());
        }
        if role == "plan" { // situational-difficulty.md: checks[].prep + no double counting
            parts.push(crate::social::situation::prompt_lines());
        }
        parts.join("\n\n")
    }

    /// low-end-phase-AB.md: the shared prefix for this campaign: rules sections in prefix_parts order (s5 = the full
    /// narration rules), CAMPAIGN.md lines, the consequence dial. Twin: python _prefix.
    fn prefix(&self, camp: &std::path::Path) -> String {
        let (mut secs, mut seen) = (Vec::new(), std::collections::HashSet::new());
        for part in crate::ai::lowend::d()["prefix_parts"].as_array().into_iter().flatten().filter_map(Value::as_str) {
            let pairs: Vec<(String, String)> = if part == "s5" {
                self.s5_secs.iter().enumerate().map(|(i, t)| (format!("s5\u{0}{i}"), t.clone())).collect()
            } else {
                self.sandbox.stage_sections(part)
            };
            for (i, t) in pairs {
                if seen.insert(i) { secs.push(t); }
            }
        }
        let camp_text = crate::core::store::read_to_string(&camp.join("CAMPAIGN.md")).unwrap_or_default();
        let b = &self.lp.as_ref().map(|l| l.b.clone()).unwrap_or(crate::ai::lowend::Budget { rules: 0, campaign: 0, files: 0, scene_files: 0,
            facts: 0, menu: 0, recall: 0, last_scene: 0, card: 0, cast: 0 });
        // + the expressive pack's style examples (stable per campaign: still cached; "" while a placeholder)
        crate::ai::lowend::prefix(&secs, &camp_text, &self.dial, b.rules, b.campaign) + &crate::ui::expressive::style(&camp_text)
    }

    /// The Phase 3 request menu: the parts that fit the budget (a local profile's, else lowend.json api_menu:
    /// token-cuts.md cut 4), the ops part always, the others most relevant first (the move, the cast, the place and,
    /// once there is one, the Director's plan). Twin: python _menu.
    fn menu(&self, camp: &std::path::Path, plan: Option<&Value>) -> String {
        self.menu_s(camp, plan, false)
    }

    /// `menu` with smith_tags (crew medium / full): the Skill-smith tags bare skills in the idle wave, so the tag rules
    /// leave the menu unless a rank-up asks for skill_evolve (token-cuts.md cut 4's Smith half). Twin: python _menu.
    fn menu_s(&self, camp: &std::path::Path, plan: Option<&Value>, smith_tags: bool) -> String {
        let mut want = self.want.clone();
        if let Some(p) = plan {
            want.extend(crate::ai::lowend::words(&[&p.to_string()]));
        }
        let mut parts = phase3_parts(camp);
        if smith_tags && !LADDER_ASK.load(std::sync::atomic::Ordering::Relaxed) {
            let lt = crate::power::ladder::prompt_text();
            parts.retain(|x| *x != lt);
        }
        if let Some(l) = &self.lp { // a local profile: its own small budget, as before
            return crate::ai::lowend::pick(&parts, l.b.menu, &want, 1, 1).join("\n");
        }
        // token-cuts.md cut 4 + the user's balance: the safety net first (menu_must), then the others by relevance
        let must = menu_must(&parts);
        let fixed: usize = parts.iter().zip(&must).filter(|(_, m)| **m).map(|(p, _)| p.chars().count() + 1).sum();
        let room = (crate::ai::lowend::d()["api_menu"].as_u64().unwrap_or(0) as usize).saturating_sub(fixed);
        let rest: Vec<String> = parts.iter().zip(&must).filter(|(_, m)| !**m).map(|(p, _)| p.clone()).collect();
        let chosen = if room > 0 { crate::ai::lowend::pick(&rest, room, &want, 0, 1) } else { vec![] };
        let mut nxt = chosen.into_iter().peekable();
        let mut out = Vec::new();
        for (p, m) in parts.iter().zip(&must) {
            if *m {
                out.push(p.clone());
            } else if nxt.peek() == Some(p) {
                out.push(nxt.next().unwrap());
            }
        }
        out.join("\n")
    }

    fn last_cap(&self) -> usize {
        self.lp.as_ref().map_or(crate::core::pipeline::data()["last_scene_cap"].as_u64().unwrap_or(6000) as usize, |l| l.b.last_scene)
    }

    fn budget(&self) -> Option<&crate::ai::lowend::Budget> {
        self.lp.as_ref().map(|l| &l.b)
    }

    /// consequence-dial.md: the campaign's CAMPAIGN.md `difficulty` -> self.dial (the roles above + the single-GM play
    /// prompt, classic and app mode). Twin: python _apply_dial.
    fn apply_dial(&mut self, camp: Option<&std::path::Path>) {
        let has = camp.is_some_and(|c| crate::core::store::is_file(&c.join("CAMPAIGN.md")));
        let dial = match camp { Some(c) if has => crate::world::difficulty::prompt_lines(crate::world::difficulty::read(c)), _ => String::new() };
        if dial == self.dial {
            return;
        }
        self.dial = dial;
        if !self.cfg.app_mode() {
            self.system = if self.dial.is_empty() { self.classic.clone() } else { format!("{}\n\n{}", self.classic, self.dial) };
        } else if self.phase == "play" {
            self.system = format!("{}\n\n{}", app_system(&self.classic, &self.sandbox, "play", self.cfg.is_custom_endpoint()), self.dial);
        } else {
            return;
        }
        if self.messages.first().is_some_and(|m| m["role"] == "system") {
            self.messages[0] = json!({"role": "system", "content": self.system});
        }
    }

    /// PLAN (hidden) -> app dice -> NARRATE (streamed, shown) -> BOOKKEEP (after the scene; its @@SAVE block is saved,
    /// never shown). Ok(false) = the plan stayed bad after one repair (nothing shown: the caller runs the turn in app
    /// mode). main.rs runs send() on a worker thread, so BOOKKEEP is the background step: the app keeps input
    /// disabled under SAVING until send() returns, so the next turn always waits for it. Twin: python _pipeline.
    fn pipeline(&mut self, user: &str, camp: &std::path::Path, known: &std::collections::HashSet<u64>, scr: &mut Screen,
                emit: &mut dyn FnMut(Ev)) -> Result<bool, String> {
        use crate::core::pipeline as pl;
        let d = pl::data();
        let txt = |k: &str| d[k].as_str().unwrap_or("").to_string();
        let full = crate::memory::memory::for_turn_b(Some(camp), user, self.cfg.memory_on(), "files", self.budget());
        let files = if full != user && full.ends_with(user) { full[..full.len() - user.len()].trim_end().to_string() } else { String::new() };
        let last = self.last_scene.trim();
        let cap = self.last_cap();
        let last: String = last.chars().skip(last.chars().count().saturating_sub(cap)).collect();
        let mem = if last.is_empty() { files.clone() } else {
            format!("{}\n\n{files}", pl::fill(&txt("last_scene"), &[("scene", &last)])).trim().to_string()
        };
        let turn_no = crate::core::records::next_turn(camp, &crate::core::validate::state_map(camp)).0 as i64; // the ledger's turn
        let (facts, due) = self.code_prep(camp);
        let prep = self.take_prep(camp, turn_no); // referee.md: the last commit's nudges + correction
        // test 1c: an NPC the hero never met is named by role only in what the narrator reads (no cutaway leak)
        let (notes, seen) = (crate::social::crew::prep_text(&prep, &due), format!("{user}\n{last}"));
        let prepped = crate::memory::referee::mask_unmet(camp, &notes, &seen);
        let told = crate::memory::referee::mask_unmet(camp, &crate::social::crew::scope_text(camp, &notes), &seen); // the narrator's
        let mem = [mem, prepped.clone(), facts.clone()].into_iter().filter(|x| !x.is_empty())
            .collect::<Vec<_>>().join("\n\n");
        // ---- PLAN
        let t0 = std::time::Instant::now();
        crate::core::metrics::set_role("plan");
        emit(Ev::Status(PREPARING.into()));
        let first_load = self.loaded.is_some() && self.turns.len() == 1;
        let msgs = pl::build_messages("plan", &self.role_rules("plan", first_load), user, &plan_mem(camp, &mem), &Value::Null, &[], "", "");
        let text = self.once(&msgs, true, &mut |_| {})?;
        let plan = plan_or_repair(&text, &msgs, &mut |m| self.once(m, true, &mut |_| {}))?;
        crate::core::metrics::role("plan", t0.elapsed().as_secs_f64());
        let Some(mut plan) = plan else { return Ok(false) };
        // ---- DICE (app code, the skill's Mulberry32 stream; the consequence dial shifts the targets first)
        let (seed, cursor, bad) = rng_of(camp);
        if !bad.is_empty() {
            emit(Ev::Status(crate::memory::memory::app_text("rng_reset").replace("{cursor}", &bad)));
        }
        let (outs, ledger, sit) = self.dice(&mut plan, camp, seed, cursor);
        // recall-upgrades.md: the plan's `recall` terms re-run the MEMORY facts for the narrator
        let rterms = plan_recall(&plan);
        let mem = if rterms.is_empty() || files.is_empty() { mem } else {
            let f2 = crate::memory::memory::for_turn_x(Some(camp), user, self.cfg.memory_on(), "files", self.budget(), &rterms);
            let f2 = if f2 != user && f2.ends_with(user) { f2[..f2.len() - user.len()].trim_end().to_string() } else { files.clone() };
            mem.replacen(&files, &f2, 1)
        };
        let mem = if prepped.is_empty() { mem } else { mem.replacen(&prepped, &told, 1) };
        // test 1c: the 1b briefs + checks here too (a recall question's facts; the scene checks + ONE repair)
        let focus = crate::social::crew::focus_text(camp, user).trim().to_string();
        let nmem = [focus.as_str(), mem.as_str(), sit.as_str()].into_iter().filter(|x| !x.is_empty()).collect::<Vec<_>>().join("\n\n");
        let h0 = crate::ui::hud::Hud::load(camp);
        let names: Vec<String> = crate::social::crew::cast(camp, &h0.present_seg, &format!("{user}\n{}", self.last_scene), &h0.position_raw, user).into_iter().map(|p| p.1).collect();
        // ---- NARRATE (the only call the player sees)
        let t0 = std::time::Instant::now();
        emit(Ev::Status(WRITING.into()));
        scr.pass(known, user, Ev::Mark, emit);
        say(&prep, emit); // referee.md must-fix 3: last turn's in-story correction, the first narrator line
        crate::core::metrics::set_role("narrate");
        let mut msgs = pl::build_messages("narrate", &self.role_rules("narrate", false), user, &crate::social::crew::no_secret_file(&nmem),
            &crate::social::crew::scope_plan(camp, &plan), &crate::social::crew::scope_outs(camp, &outs), "", "");
        let note = crate::social::crew::length_note(&self.cfg.scene_length);
        if !note.is_empty() {
            msgs[0]["content"] = json!(format!("{}\n\n{note}", msgs[0]["content"].as_str().unwrap_or("")));
        }
        self.once(&msgs, false, &mut |t| scr.pass(known, user, piece(t), emit))?;
        scr.end(known, user, self.cut, emit);
        self.scene_fix(&msgs, &prep, &h0.hero, &names, known, user, scr, emit, None);
        scr.flt.blocks.clear(); // a save block NARRATE wrote anyway is never shown and never saved: BOOKKEEP owns saving
        scr.flt.cuts.clear();
        crate::core::metrics::role("narrate", t0.elapsed().as_secs_f64());
        let scene = crate::core::pipeline::clean_rolls(&scr.buf[scr.mark..]); // test 1c: the badge shows the roll, never its math
        let mut saved: Vec<String> = Vec::new();
        if !scene.trim().is_empty() && !scr.guard.blocked && !scr.cg.refused {
            // ---- BOOKKEEP (after the scene is on screen; never shown)
            let t0 = std::time::Instant::now();
            emit(Ev::Status(SAVING.into()));
            let keep = crate::world::needs::keep(camp); // code-owned: BOOKKEEP never moves them
            crate::core::metrics::set_role("bookkeep");
            let menu = self.menu(camp, Some(&plan)); // Phase 3: the request menu (the block's trailing @@CHANGES list)
            let bmem = [files.as_str(), facts.as_str(), menu.as_str()].into_iter().filter(|x| !x.is_empty()).collect::<Vec<_>>().join("\n\n");
            let mut msgs = pl::build_messages("bookkeep", &self.role_rules("bookkeep", false), user, &bmem, &plan, &outs,
                                              &scene, &pl::rng_note(cursor, &ledger));
            let r = (|| -> Result<(), String> {
                let mut p3: Vec<crate::core::records::J> = Vec::new(); // the latest block's trailing @@CHANGES list
                let mut blk = |t: &str, cut: bool| {
                    let (t, ch) = take_changes(t);
                    if !ch.is_empty() {
                        p3 = ch;
                    }
                    parse_block(&t, cut)
                };
                let mut text = self.once(&msgs, false, &mut |_| {})?;
                let (mut got, mut dropped) = blk(&text, self.cut);
                if got.is_empty() && dropped.is_empty() { // one app-mode nudge on the bookkeep conversation
                    msgs.push(json!({"role": "assistant", "content": if text.is_empty() { EMPTY } else { &text }}));
                    msgs.push(json!({"role": "user", "content": crate::memory::memory::app_text("nudge")}));
                    text = self.once(&msgs, false, &mut |_| {})?;
                    (got, dropped) = blk(&text, self.cut);
                }
                if got.is_empty() && dropped.is_empty() {
                    emit(Ev::Status(pl::fill(&txt("bookkeep_error"), &[("error", "no save block")])));
                    return Ok(());
                }
                let pre = crate::memory::referee::tracks(camp); // phase5 gap 6: the referee judges what BOOKKEEP writes
                let (got, refused) = guard_files(camp, got); // practice-skills.md: the ledger / practised skills
                let mut errs;
                (saved, errs) = self.save(&got, &dropped);
                errs.splice(0..0, refused);
                if !errs.is_empty() { // one retry that lists what failed
                    msgs.push(json!({"role": "assistant", "content": if text.is_empty() { EMPTY } else { &text }}));
                    msgs.push(json!({"role": "user", "content": crate::memory::memory::app_text("retry").replace("{errors}", &errs.join("\n"))}));
                    let t = self.once(&msgs, false, &mut |_| {})?;
                    let (g, d) = blk(&t, self.cut);
                    let (g, refused) = guard_files(camp, g);
                    let ok;
                    (ok, errs) = self.save(&g, &d);
                    errs.splice(0..0, refused);
                    saved.extend(ok);
                }
                if !errs.is_empty() {
                    emit(Ev::Status(notice(&errs)));
                }
                if !saved.is_empty() { // the app owns the dice stream: STATE rng_cursor = where this turn's draws ended
                    patch_rng(camp, cursor + pl::drawn(&ledger) as u32);
                    let _ = crate::games::diceledger::append(camp, seed, turn_no, cursor, &ledger); // never fails the turn
                    // Phase 2 onto the turn BOOKKEEP wrote: clock, needs, practice (no second turn file)
                    let mut tv = self.turn_view(user, seen_view(camp, Some(&pre), &saved));
                    tv.scene = scene.clone(); // python: _show made NARRATE's scene _last_scene (the referee, touch_threads)
                    let (_rep, shown) = self.commit_all(camp, &plan, user, std::mem::take(&mut p3), json!({}), false, Some(keep), &outs, tv, true, |_| Ok(()))?;
                    if !shown.is_empty() {
                        emit(Ev::Delta(format!("\n\n{}", shown_md(&shown))));
                    }
                    fill_world(&self.caller(), camp, turn_no);
                    fill_phase3(&self.caller(), camp, turn_no);
                }
                Ok(())
            })();
            if let Err(e) = r {
                emit(Ev::Status(pl::fill(&txt("bookkeep_error"), &[("error", &e)])));
            }
            crate::core::metrics::role("bookkeep", t0.elapsed().as_secs_f64());
        } else { // nothing the player saw to save (an empty scene, or the leak guard withheld it)
            emit(Ev::Status(crate::memory::memory::app_text("no_scene").into()));
        }
        // the main conversation keeps a small, coherent record: the player's words + the scene (+ what was saved)
        let record = if saved.is_empty() { scene } else { format!("{scene}\n\n{}", pl::fill(&txt("saved"), &[("paths", &saved.join(", "))])) };
        self.record(user, &record);
        Ok(true)
    }

    /// agent-crew.md 2.4. WAVE 1 in parallel: the Director (pipeline's PLAN role) + the cast (one agent per NPC in the
    /// scene on the full crew, one for all on medium, none on small) -> app dice -> the Scene Writer streams the scene
    /// and ends it with a hidden @@CHANGES list -> Records applies it (one transaction, turn file by code) -> the idle
    /// wave starts in the background. Ok(false) = the plan stayed bad after one repair (nothing shown: the caller runs
    /// the turn in app mode). Twin: python _crew.
    fn crew_turn(&mut self, user: &str, camp: &std::path::Path, known: &std::collections::HashSet<u64>, scr: &mut Screen,
                 emit: &mut dyn FnMut(Ev)) -> Result<bool, String> {
        use crate::social::crew as cw;
        use crate::core::pipeline as pl;
        use crate::core::records::{self as rc, J};
        let d = pl::data();
        let txt = |k: &str| d[k].as_str().unwrap_or("").to_string();
        let single = self.lp.as_ref().is_some_and(|l| l.single());
        // low-end-phase-AB.md: one call; the idle wave counts heart turns only (code)
        let size = if single { "small".to_string() } else { cw::size(&self.cfg.crew) };
        crate::core::metrics::crew(if single { "single" } else { &size });
        let full = crate::memory::memory::for_turn_b(Some(camp), user, self.cfg.memory_on(), "files", self.budget());
        let files = if full != user && full.ends_with(user) { full[..full.len() - user.len()].trim_end().to_string() } else { String::new() };
        let last = self.last_scene.trim();
        let cap = self.last_cap();
        let last: String = last.chars().skip(last.chars().count().saturating_sub(cap)).collect();
        let mut mem = if last.is_empty() { files.clone() } else {
            format!("{}\n\n{files}", pl::fill(&txt("last_scene"), &[("scene", &last)])).trim().to_string()
        };
        // what the idle wave prepared while the player read (world, due events, a heart beat, director pushes)
        let h0 = crate::ui::hud::Hud::load(camp);
        let n_next = rc::next_turn(camp, &crate::core::validate::state_map(camp)).0 as i64;
        let prep = self.take_prep(camp, n_next);
        // turn-keyed crew events + the code clock's timed events whose minute has come, then the CODE FACTS
        let (facts, _) = self.code_prep(camp);
        let mut all_due = cw::due_events(camp, n_next, false); // fired by the commit
        self.fire.1.extend(all_due.iter().map(|d| d.0.clone()));
        all_due.extend(self.due.iter().cloned());
        self.due = all_due.clone(); // fired now: an app-mode fallback still hands them to the GM
        // test 1c: an NPC the hero never met is named by role only in what the narrator reads (no cutaway leak)
        let (notes, seen) = (cw::prep_text(&prep, &all_due), format!("{user}\n{last}"));
        let told = [crate::memory::referee::mask_unmet(camp, &cw::scope_text(camp, &notes), &seen), cw::scope_text(camp, &facts)] // the Scene Writer's
            .into_iter().filter(|x| !x.is_empty()).collect::<Vec<_>>().join("\n\n");
        let prepared = [crate::memory::referee::mask_unmet(camp, &notes, &seen), facts.clone()].into_iter().filter(|x| !x.is_empty()).collect::<Vec<_>>().join("\n\n");
        if !prepared.is_empty() {
            mem = format!("{mem}\n\n{prepared}").trim().to_string();
        }
        emit(Ev::Status(PREPARING.into()));
        let first_load = self.loaded.is_some() && self.turns.len() == 1;
        let mut plan_msgs = pl::build_messages("plan", &self.role_rules("plan", first_load), user, &plan_mem(camp, &mem), &Value::Null, &[], "", "");
        let people = cw::cast(camp, &h0.present_seg, &format!("{user}\n{}", self.last_scene), &h0.position_raw, user);
        let mut inputs: Vec<cw::NpcIn> = people.iter().map(|(n, nm)| { // a ghost: its own agenda (ghost-hero.md)
            if n.starts_with(&crate::social::ghost::key("id_prefix")) && crate::social::ghost::ghost(camp, n).is_some() { crate::social::ghost::agent_input(camp, n) }
            else { cw::npc_inputs(camp, n, nm) }
        }).collect();
        if let Some(b) = self.budget() { // a local profile: fewer NPCs, shorter cards (+ expressive: the VOICE line first, in budget)
            inputs.truncate(b.cast);
            for i in &mut inputs { i.card = crate::ai::lowend::cap(&crate::ui::expressive::voiced(&i.card, &i.rels, &i.agenda, &i.id), b.card); }
        }
        // expressive pack (profile only): the Director's REQUIRED feelings / hook / sensory / choices, the cast, its reply
        let ex_on = self.lp.is_some();
        let ex_in: Vec<(String, String, String)> = inputs.iter().map(|i| (i.id.clone(), i.name.clone(), i.card.clone())).collect();
        let ex_text = std::sync::Mutex::new(String::new());
        let ps = if ex_on { ("turn_plan", crate::ui::expressive::schema(&plan_schema().1)) } else { plan_schema() };
        if ex_on {
            let u = format!("{}\n\n{}", plan_msgs[1]["content"].as_str().unwrap_or(""), crate::ui::expressive::director_text(&ex_in, true));
            plan_msgs[1]["content"] = json!(u);
        }
        let (plan, intents, outs, ledger, seed, cursor, msgs, single_changes) = if single {
            crate::ui::whyview::record(camp, n_next, user, &inputs, self.cfg.memory_on());
            let r = self.single_turn(user, camp, known, scr, emit, &last, &prepared, &prep, &inputs)?;
            self.intents = r.1.iter().map(|i| json!(i)).collect();
            self.present = people.iter().map(|p| p.0.clone()).collect();
            // test 1c: the 1b scene checks + ONE repair on the single call too (its changes field stays)
            let names: Vec<String> = people.iter().map(|p| p.1.clone()).collect();
            let ids: Vec<String> = inputs.iter().map(|i| i.id.clone()).collect();
            let extra: Vec<String> = if self.dice_clash { vec!["dice".into()] } else { vec![] };
            self.scene_fix_x(&r.6, &prep, &h0.hero, &names, known, user, scr, emit, Some(&ids), &extra);
            r
        } else {
            // token-cuts.md cut 1: a stable NPC system (no CODE FACTS in it); each agent gets its own facts lines (cut 3)
            let npc_rules = if inputs.is_empty() { String::new() } else { self.role_rules("npc", false) };
            // wave 1 runs beside the Director: the last plan's `dramatic` lifts the NPC reply cap (120 -> 300) and
            // hands the NPC agents the whole last scene. Twin: python dram / self._dramatic
            let dramatic = self.dramatic;
            let dram = |f: String| if dramatic { [cw::text("npc_dramatic"), f].into_iter().filter(|x| !x.is_empty()).collect::<Vec<_>>().join("\n\n") } else { f };
            if size == "small" {
                inputs.clear();
            }
            crate::ui::whyview::record(camp, n_next, user, &inputs, self.cfg.memory_on()); // the `w` / `/why` view
            // ---- WAVE 1: each agent on its own thread (its metrics merged into this turn's)
            let caller = self.caller();
            let last_scene = self.last_scene.clone();
            let cf = cancel_flag(); // esc reaches the wave-1 agent threads too
            let timed = |role: String, f: &(dyn Fn() -> Result<Vec<cw::Intent>, String> + Sync)| {
                set_cancel_flag(cf.clone());
                crate::core::metrics::begin();
                crate::core::metrics::set_role(&role);
                let t0 = std::time::Instant::now();
                let r = f();
                crate::core::metrics::role(&role, t0.elapsed().as_secs_f64());
                (r, crate::core::metrics::take())
            };
            let director = || -> Result<Option<Value>, String> {
                set_cancel_flag(cf.clone());
                crate::core::metrics::begin();
                crate::core::metrics::set_role("director");
                let t0 = std::time::Instant::now();
                let sc = Some((ps.0, &ps.1));
                let text = caller.call(&plan_msgs, sc, &mut |_| {})?.0;
                *ex_text.lock().unwrap() = text.clone();
                let plan = plan_or_repair(&text, &plan_msgs, &mut |m| {
                    let t = caller.call(m, sc, &mut |_| {})?.0;
                    *ex_text.lock().unwrap() = t.clone();
                    Ok(t)
                })?;
                crate::core::metrics::role("director", t0.elapsed().as_secs_f64());
                Ok(plan)
            };
            let one = |inp: &cw::NpcIn| -> Result<Vec<cw::Intent>, String> {
                let msgs = cw::npc_messages(&npc_rules, user, &last_scene, inp, &dram(cw::npc_facts(&facts, &[(inp.id.clone(), inp.name.clone())])), dramatic);
                let text = caller.call(&msgs, Some(("npc_intent", &cw::c()["npc_schema"])), &mut |_| {})?.0;
                Ok(cw::parse_npc(&text, &inp.id).into_iter().map(|it| cw::scope_secrets(camp, it)).collect())
            };
            let group = || -> Result<Vec<cw::Intent>, String> {
                let who: Vec<(String, String)> = inputs.iter().map(|i| (i.id.clone(), i.name.clone())).collect();
                let msgs = cw::cast_messages(&npc_rules, user, &last_scene, &inputs, &dram(cw::npc_facts(&facts, &who)), dramatic);
                let text = caller.call(&msgs, Some(("cast", &cw::cast_schema())), &mut |_| {})?.0;
                Ok(cw::parse_cast(&text, &inputs.iter().map(|i| i.id.clone()).collect::<Vec<_>>()))
            };
            let (plan, intents) = std::thread::scope(|sc| {
                let dj = sc.spawn(|| { let r = director(); (r, crate::core::metrics::take()) });
                let mut jobs = Vec::new();
                if !inputs.is_empty() && size == "full" {
                    for inp in &inputs {
                        let role = format!("npc:{}", inp.id.split_once(':').map_or(inp.id.as_str(), |(_, r)| r));
                        let (timed, one) = (&timed, &one);
                        jobs.push(sc.spawn(move || timed(role, &|| one(inp))));
                    }
                } else if !inputs.is_empty() && size == "medium" {
                    let (timed, group) = (&timed, &group);
                    jobs.push(sc.spawn(move || timed("cast".into(), group)));
                }
                let mut intents = Vec::new();
                for j in jobs {
                    // one NPC agent failing never stops the turn (the Director's does)
                    match j.join() {
                        Ok((r, part)) => {
                            crate::core::metrics::merge(part);
                            match r {
                                Ok(v) => intents.extend(v),
                                Err(e) => crate::core::metrics::event("npc_error", &e),
                            }
                        }
                        Err(_) => crate::core::metrics::event("npc_error", "the NPC agent's thread failed"),
                    }
                }
                let (r, part) = dj.join().unwrap_or_else(|_| (Err("the Director's thread failed".into()), crate::core::metrics::take()));
                crate::core::metrics::merge(part);
                r.map(|p| (p, intents))
            }).map(|(p, i)| (p, i))?;
            let Some(mut plan) = plan else { return Ok(false) };
            self.dramatic = plan["dramatic"].as_bool().unwrap_or(false);
            // referee: dead actors, fact leaks
            self.intents = intents.iter().map(|i| json!(i)).collect();
            self.present = people.iter().map(|p| p.0.clone()).collect();
            // ---- DICE (app code; the consequence dial shifts the targets first)
            let (seed, cursor, bad) = rng_of(camp);
            if !bad.is_empty() {
                emit(Ev::Status(crate::memory::memory::app_text("rng_reset").replace("{cursor}", &bad)));
            }
            let (outs, ledger, sit) = self.dice(&mut plan, camp, seed, cursor);
            // ---- SCENE (the only call the player sees) + its hidden @@CHANGES list
            let t0 = std::time::Instant::now();
            emit(Ev::Status(WRITING.into()));
            scr.pass(known, user, Ev::Mark, emit);
            say(&prep, emit); // referee.md must-fix 3: last turn's in-story correction, the first narrator line
            // the Scene Writer's memory: last scene + its own files (no GM_SECRET: the Director keeps the full FILES) + prep
            crate::core::metrics::set_role("scene");
            let sfull = crate::memory::memory::for_turn_x(Some(camp), user, self.cfg.memory_on(), "scene_files", self.budget(),
                                                  &plan_recall(&plan)); // recall-upgrades.md: the Director's recall terms
            let sfiles = if sfull != user && sfull.ends_with(user) { sfull[..sfull.len() - user.len()].trim_end() } else { "" };
            let lastf = if last.is_empty() { String::new() } else { pl::fill(&txt("last_scene"), &[("scene", &last)]) };
            let menu = self.menu_s(camp, Some(&plan), size == "medium" || size == "full"); // Phase 3: the request menu (in the scene's @@CHANGES list)
            let smem = [lastf.as_str(), sfiles, told.as_str(), sit.as_str(), menu.as_str()].into_iter().filter(|x| !x.is_empty()).collect::<Vec<_>>().join("\n\n");
            let (mut splan, mut slen, mut ex_notes) = (plan.clone(), cw::length_note(&self.cfg.scene_length), Vec::new());
            if ex_on { // expressive pack: the plan's fields (code-defaulted) + what the scene must deliver
                let raw = crate::ai::lowend::first_object(&ex_text.lock().unwrap()).map_or(Value::Null, |o| Value::Object(o.0));
                let cast: Vec<(String, String)> = ex_in.iter().map(|i| (i.0.clone(), i.1.clone())).collect();
                let (fields, notes) = crate::ui::expressive::fill(&raw, &cast);
                ex_notes = notes;
                if let (Some(p), Some(f)) = (splan.as_object_mut(), fields.as_object()) {
                    p.extend(f.clone());
                }
                slen = [slen, crate::ui::expressive::scene_text(&ex_in, true)].into_iter().filter(|x| !x.is_empty()).collect::<Vec<_>>().join("\n\n");
            }
            // full-3: the Director read GM_SECRET; the Scene Writer gets its plan without a hidden fact (scope_plan)
            let msgs = cw::scene_messages(&self.role_rules("scene", false), user, &cw::scope_plan(camp, &splan), &cw::scope_intents(camp, &intents), &cw::scope_outs(camp, &outs), &smem,
                                          &cw::tables_text(camp), &slen, &cw::focus_text(camp, user)); // test 1b: a recall question's facts
            self.once(&msgs, false, &mut |t| scr.pass(known, user, piece(t), emit))?;
            scr.end(known, user, self.cut, emit);
            let names: Vec<String> = people.iter().map(|p| p.1.clone()).collect();
            self.scene_fix(&msgs, &prep, &h0.hero, &names, known, user, scr, emit, None);
            crate::core::metrics::role("scene", t0.elapsed().as_secs_f64());
            if ex_on {
                crate::core::metrics::expressive(crate::ui::expressive::report(&scr.buf[scr.mark..], &ex_notes));
            }
            (plan, intents, outs, ledger, seed, cursor, msgs, None)
        };
        let blocks: Vec<String> = scr.flt.blocks.drain(..).filter(|b| b.contains(rc::CHANGES_MARK)).collect();
        scr.flt.cuts.clear();
        let scene = crate::core::pipeline::clean_rolls(&scr.buf[scr.mark..]); // test 1c: the badge shows the roll, never its math
        let mut note = String::new();
        if !scene.trim().is_empty() && !scr.guard.blocked && !scr.cg.refused {
            emit(Ev::Status(SAVING.into()));
            let t0 = std::time::Instant::now();
            let r = (|| -> Result<(), String> {
                let (mut changes, mut err) = match blocks.last() { Some(b) => rc::parse_changes(b), None => (vec![], "missing".into()) };
                if let Some(sc) = &single_changes { // the single call: its changes field (code repaired it; no re-ask)
                    (changes, err) = (sc.clone(), String::new());
                }
                if !err.is_empty() { // one hidden repair: ask for just the list
                    crate::core::metrics::repair();
                    crate::core::metrics::set_role("repair");
                    let ask = if err == "missing" { cw::text("changes_missing") } else { pl::fill(&cw::text("changes_repair"), &[("error", &err)]) };
                    let said = format!("{scene}\n{}", blocks.last().map_or("", String::as_str)).trim().to_string();
                    let mut m2 = msgs.clone();
                    m2.push(json!({"role": "assistant", "content": if said.is_empty() { EMPTY } else { &said }}));
                    m2.push(json!({"role": "user", "content": ask}));
                    let text = self.once(&m2, false, &mut |_| {})?;
                    (changes, err) = rc::parse_changes(text.find(rc::CHANGES_MARK).map_or(&text[..], |i| &text[i..]));
                    if !err.is_empty() {
                        changes.clear();
                        emit(Ev::Status(pl::fill(&txt("bookkeep_error"), &[("error", &err)])));
                    }
                } else {
                    // full-test: a mark / mutation shown but not sent -> the one hidden repair (keeps the list on a bad reply)
                    let vals: Vec<Value> = changes.iter().map(rc::J::to_value).collect();
                    let gap = crate::core::backstop::body_gap(&scene, &vals);
                    if !gap.is_empty() {
                        crate::core::metrics::repair();
                        crate::core::metrics::set_role("repair");
                        let mut m2 = msgs.clone();
                        m2.push(json!({"role": "assistant", "content": if scene.trim().is_empty() { EMPTY } else { scene.trim() }}));
                        m2.push(json!({"role": "user", "content": pl::fill(&cw::text("changes_repair"), &[("error", &gap)])}));
                        let text = self.once(&m2, false, &mut |_| {})?;
                        let (fixed, e2) = rc::parse_changes(text.find(rc::CHANGES_MARK).map_or(&text[..], |i| &text[i..]));
                        if e2.is_empty() {
                            changes = fixed;
                        }
                    }
                }
                // Phase 2: the clock moves, needs tick, practice is logged, all in this one Records apply
                let pget = |k: &str, dflt: &str| plan.get(k).cloned().unwrap_or_else(|| json!(dflt));
                let ctx = json!({"player_input": user, "intent": pget("intent", ""), "mode": pget("mode", "PLAY"),
                                 "authorized_scope": pget("scope", ""), "rolls": cw::rolls_for_records(&outs),
                                 "rng_cursor": cursor + pl::drawn(&ledger), "scene": scene, "ledger": ledger});
                let mut all: Vec<J> = match prep.get("heart").and_then(|h| h.get("changes")) { Some(J::Arr(a)) => a.clone(), _ => vec![] };
                let pro = cw::pronoun_changes(camp, &intents, &changes);
                all.extend(changes);
                all.extend(pro);
                // Phase 2 in the same Records apply: clock, needs, practice (guard + log), world_date / absolute_day
                let tv = self.turn_view(user, vec![]);
                // phase6-robustness.md: the turn, its dice ledger rows and its agendas commit together (one tx)
                let (rep, shown) = self.commit_all(camp, &plan, user, all, ctx, true, None, &outs, tv, true, |rep| {
                    cw::save_agendas(camp, &intents, rep.turn);
                    Ok(())
                })?;
                if !shown.is_empty() {
                    emit(Ev::Delta(format!("\n\n{}", shown_md(&shown))));
                }
                let moved = crate::ui::hud::Hud::load(camp).position_raw != h0.position_raw;
                let present: Vec<String> = people.iter().map(|p| p.0.clone()).collect();
                let ir = IdleRules { world: self.role_rules("world", false), prep: self.role_rules("prep", false),
                                     world_prep: self.role_rules("world_prep", false), b: self.budget().cloned() };
                let (c2, camp2, sz, sc2, turn) = (self.caller(), camp.to_path_buf(), size.clone(), scene.clone(), rep.turn as i64);
                self.idle = Some(std::thread::spawn(move || idle_wave(c2, ir, &camp2, turn, &sz, moved, &present, &sc2)));
                self.sandbox.wrote(); // the turn is committed (metrics `saved`, the Records refresh)
                crate::core::metrics::block_files(rep.applied.len());
                for (req, why) in &rep.rejected {
                    crate::core::metrics::event("rejected", &format!("{why}: {}", req.chars().take(200).collect::<String>()));
                }
                note = cw::saved_note(&rep);
                Ok(())
            })();
            if let Err(e) = r {
                emit(Ev::Status(pl::fill(&txt("bookkeep_error"), &[("error", &e)])));
            }
            crate::core::metrics::role("records", t0.elapsed().as_secs_f64());
        } else {
            emit(Ev::Status(crate::memory::memory::app_text("no_scene").into()));
        }
        let record = if note.is_empty() { scene } else { format!("{scene}\n\n{note}") };
        self.record(user, &record);
        Ok(true)
    }

    /// test 1b: code checks the Scene Writer's draft (crew::scene_faults: fragments, the move ignored, the hero in third
    /// person). A bad draft gets ONE hidden repair ask (the draft + a short fix list); the better draft stays on screen (a
    /// better repair replaces the shown text: scr.buf[scr.mark..] is the scene after this). Metrics: scene_fix.
    /// Twin: python RPGEngine._scene_fix.
    #[allow(clippy::too_many_arguments)]
    #[allow(clippy::too_many_arguments)]
    fn scene_fix(&mut self, msgs: &[Value], prep: &std::collections::BTreeMap<String, crate::core::records::J>, hero: &str,
                 names: &[String], known: &std::collections::HashSet<u64>, user: &str, scr: &mut Screen, emit: &mut dyn FnMut(Ev),
                 single_ids: Option<&[String]>) {
        self.scene_fix_x(msgs, prep, hero, names, known, user, scr, emit, single_ids, &[]);
    }

    /// scene_fix + extra faults ("dice": the single call narrated an outcome its code roll did not give).
    #[allow(clippy::too_many_arguments)]
    fn scene_fix_x(&mut self, msgs: &[Value], prep: &std::collections::BTreeMap<String, crate::core::records::J>, hero: &str,
                   names: &[String], known: &std::collections::HashSet<u64>, user: &str, scr: &mut Screen, emit: &mut dyn FnMut(Ev),
                   single_ids: Option<&[String]>, extra: &[String]) {
        use crate::social::crew as cw;
        use crate::core::records::CHANGES_MARK;
        let mut scene = crate::core::pipeline::clean_rolls(&scr.buf[scr.mark..]); // test 1c: the badge shows the roll, never its math
        if scene.trim().is_empty() || scr.guard.blocked || scr.cg.refused { return; }
        // paid run 12-16: a paragraph copied from the last scene goes first (self.last_scene is still the previous one)
        let last = self.last_scene.trim();
        let last: String = last.chars().skip(last.chars().count().saturating_sub(self.last_cap())).collect();
        let tidy = cw::drop_copied(&scene, &last);
        if !tidy.trim().is_empty() && tidy != scene { // the scene on screen loses the copy (as the dice sync re-shows it)
            crate::core::metrics::event("copied", &format!("{} chars", scene.chars().count() - tidy.chars().count()));
            scr.pass(known, user, Ev::Discard, emit);
            say(prep, emit);
            scr.pass(known, user, Ev::Delta(tidy), emit);
            scr.end(known, user, self.cut, emit);
            scene = crate::core::pipeline::clean_rolls(&scr.buf[scr.mark..]);
        }
        let mut f1 = cw::scene_faults(&scene, user, hero, names);
        f1.extend(extra.iter().cloned());
        if f1.is_empty() { return; }
        emit(Ev::Status(cw::text("scene_fix_status")));
        let blk = scr.flt.blocks.iter().rev().find(|b| b.contains(CHANGES_MARK)).cloned().unwrap_or_default();
        crate::core::metrics::set_role("scene_fix");
        let mut m2 = msgs.to_vec();
        m2.push(json!({"role": "assistant", "content": format!("{scene}\n{blk}").trim()}));
        m2.push(json!({"role": "user", "content": cw::fix_prompt(&f1, user)}));
        let raw = match self.once(&m2, false, &mut |_| {}) {
            // the single call answered in its JSON shape again: its story is the repair
            Ok(r) if single_ids.is_some() && r.trim_start().starts_with('{') =>
                crate::ai::lowend::parse_single(&r, single_ids.unwrap_or(&[]))["story"].as_str().unwrap_or("").to_string(),
            Ok(r) => r,
            Err(e) => { // the first draft is on screen and complete: keep it
                crate::core::metrics::scene_fix(json!({"faults": f1, "kept": "first", "error": e}));
                return;
            }
        };
        let raw = if single_ids.is_some() { // the repair's roll tags obey the code dice too
            let i = raw.find(CHANGES_MARK);
            let p = crate::core::pipeline::sync_rolls(i.map_or(&raw[..], |i| &raw[..i]), &self.single_outs).0;
            match i { Some(i) => format!("{p}\n{}", &raw[i..]), None => p }
        } else { raw };
        let prose = raw.find(CHANGES_MARK).map_or(&raw[..], |i| &raw[..i]);
        let f2 = cw::scene_faults(prose, user, hero, names);
        // a repair that talks about the instructions is never the scene, even with fewer other faults
        let better = !prose.trim().is_empty() && !f2.iter().any(|f| f == "meta")
            && (f2.len(), cw::short_lines(prose)) < (f1.len(), cw::short_lines(&scene));
        crate::core::metrics::scene_fix(json!({"faults": f1, "after": f2, "kept": if better { "repair" } else { "first" }}));
        if !better { return; }
        scr.pass(known, user, Ev::Discard, emit); // back to the scene's mark: the referee's line again, then the repair
        say(prep, emit);
        scr.pass(known, user, Ev::Delta(raw), emit);
        scr.end(known, user, self.cut, emit);
    }

    /// low-end-phase-AB.md single call: Director plan + NPC intents + scene in ONE structured reply. Its `story` streams
    /// to the player as it arrives (lowend::SceneTap); the rest is read after the call: broken JSON is closed by code,
    /// missing fields get defaults (no re-ask). It gets the Scene Writer's files (never GM_SECRET). The app's dice: the
    /// model gets the next 2d6 pairs and writes the roll lines; the code rolls the plan's checks from the same stream for
    /// Records (metrics single.dice_miss = code roll lines the story does not hold). Twin: python _single_turn.
    #[allow(clippy::too_many_arguments, clippy::type_complexity)]
    fn single_turn(&mut self, user: &str, camp: &std::path::Path, known: &std::collections::HashSet<u64>, scr: &mut Screen,
                   emit: &mut dyn FnMut(Ev), last: &str, prepared: &str, prep: &std::collections::BTreeMap<String, crate::core::records::J>,
                   inputs: &[crate::social::crew::NpcIn])
                   -> Result<(Value, Vec<crate::social::crew::Intent>, Vec<Value>, Vec<Value>, u32, u32, Vec<Value>, Option<Vec<crate::core::records::J>>), String> {
        use crate::social::crew as cw;
        use crate::ai::lowend as le;
        use crate::core::pipeline as pl;
        let (seed, cursor, bad) = rng_of(camp);
        if !bad.is_empty() {
            emit(Ev::Status(crate::memory::memory::app_text("rng_reset").replace("{cursor}", &bad)));
        }
        let lastf = if last.is_empty() { String::new() } else { pl::fill(pl::data()["last_scene"].as_str().unwrap_or(""), &[("scene", last)]) };
        // the Scene Writer's files (never GM_SECRET): this call writes what the player reads
        let sfull = crate::memory::memory::for_turn_b(Some(camp), user, self.cfg.memory_on(), "scene_files", self.budget());
        let files = if sfull != user && sfull.ends_with(user) { sfull[..sfull.len() - user.len()].trim_end().to_string() } else { String::new() };
        let menu = self.menu(camp, None);
        let focus = cw::focus_text(camp, user).trim().to_string(); // test 1c: a recall question's facts
        let mem = [focus.as_str(), files.as_str(), prepared, menu.as_str()].into_iter().filter(|x| !x.is_empty()).collect::<Vec<_>>().join("\n\n");
        let b = self.budget().cloned().unwrap_or_else(|| le::profile("cpu8").map(|l| l.b).expect("lowend.json cpu8"));
        let cast_in: Vec<(String, String, String)> = inputs.iter().map(|i| (i.id.clone(), i.name.clone(), i.card.clone())).collect();
        let msgs = le::single_messages(&self.role_rules("plan", false), user, &lastf, &le::cast_text(&cast_in, b.card, b.cast),
                                       &le::dice_offer(seed, cursor, None), &mem, &cw::tables_text(camp), &cw::text("ops"),
                                       &[cw::length_note(&self.cfg.scene_length), crate::ui::expressive::director_text(&cast_in, false),
                                         crate::ui::expressive::scene_text(&cast_in, false)].into_iter().filter(|x| !x.is_empty()).collect::<Vec<_>>().join("\n\n"));
        let t0 = std::time::Instant::now();
        crate::core::metrics::set_role("single");
        emit(Ev::Status(WRITING.into()));
        scr.pass(known, user, Ev::Mark, emit);
        say(prep, emit);
        let mut tap = le::SceneTap::new();
        let sschema = crate::ui::expressive::schema(le::schema()); // + the expressive plan fields before `story`
        let text = self.once_with(&msgs, Some(("single", &sschema)), &mut |t| {
            if t == DISCARD { // an orphan </think>: what came before was reasoning
                tap = le::SceneTap::new();
                scr.pass(known, user, Ev::Discard, emit);
            } else {
                let p = tap.feed(t);
                if !p.is_empty() { scr.pass(known, user, Ev::Delta(p), emit); }
            }
        })?;
        let ids: Vec<String> = inputs.iter().map(|i| i.id.clone()).collect();
        let r = le::parse_single(&text, &ids);
        let story = r["story"].as_str().unwrap_or("").to_string();
        if !tap.found && !story.trim().is_empty() && scr.buf[scr.mark..].trim().is_empty() { // no JSON story: show what there is
            scr.pass(known, user, Ev::Delta(story), emit);
        }
        scr.end(known, user, self.cut, emit);
        let mut plan = r["plan"].clone();
        let (outs, ledger, _sit) = self.dice(&mut plan, camp, seed, cursor);
        let scene = crate::core::pipeline::clean_rolls(&scr.buf[scr.mark..]); // test 1c: the badge shows the roll, never its math
        let miss: Vec<String> = outs.iter().map(pl::dice_line).filter(|l| !scene.contains(l.as_str())).collect();
        let notes: Vec<Value> = r["notes"].as_array().into_iter().flatten().take(20).cloned().collect();
        // the code roll rules: the model's roll tags become the code's lines; a wrong outcome class -> "dice" fault
        let (fixed, clash) = pl::sync_rolls(&scene, &outs);
        let synced = fixed != scene.trim();
        crate::core::metrics::single(json!({"json": r["json"], "notes": notes, "dice_miss": miss, "dice_synced": synced}));
        if synced {
            scr.pass(known, user, Ev::Discard, emit); // back to the scene's mark, then the scene with the app's roll lines
            say(prep, emit);
            scr.pass(known, user, Ev::Delta(fixed), emit);
            scr.end(known, user, self.cut, emit);
        }
        self.single_outs = outs.clone();
        self.dice_clash = clash;
        // expressive pack: metrics only, no re-ask
        let raw = le::first_object(&text).map_or(Value::Null, |o| Value::Object(o.0));
        let cast: Vec<(String, String)> = inputs.iter().map(|i| (i.id.clone(), i.name.clone())).collect();
        crate::core::metrics::expressive(crate::ui::expressive::report(&scene, &crate::ui::expressive::fill(&raw, &cast).1));
        crate::core::metrics::role("single", t0.elapsed().as_secs_f64());
        let intents: Vec<cw::Intent> = r["intents"].as_array().into_iter().flatten().map(|i| {
            i.as_object().into_iter().flatten().map(|(k, v)| (k.clone(), v.as_str().unwrap_or("").to_string())).collect()
        }).collect();
        let changes = crate::core::records::parse_changes(&r["changes"].to_string()).0;
        Ok((plan, intents, outs, ledger, seed, cursor, msgs, Some(changes)))
    }

    /// One player turn into `messages` in this provider's shape (openai: the system message seeds first). Never an
    /// empty assistant message (providers reject it): STUCK stands in.
    fn record(&mut self, user: &str, assistant: &str) {
        if self.cfg.provider == "openai" && self.messages.is_empty() {
            self.messages.push(json!({"role": "system", "content": self.system}));
        }
        let wrap = |t: &str| if self.cfg.provider == "bedrock" { json!([{"text": t}]) } else { json!(t) };
        let (u, a) = (wrap(user), wrap(if assistant.trim().is_empty() { STUCK } else { assistant }));
        self.messages.push(json!({"role": "user", "content": u}));
        self.messages.push(json!({"role": "assistant", "content": a}));
    }

    /// One tool-less streamed call on the player's provider: [system, user, (assistant, user)...] -> the whole text,
    /// each piece to `on`; self.cut = it stopped at the token limit. schema: ask for the plan schema where the server
    /// supports structured output (Ollama `format`, OpenAI `response_format`); a server that rejects it (400/422 naming
    /// the format) is asked again without, and not asked again this session. Twin: python _once.
    fn once(&mut self, msgs: &[Value], schema: bool, on: &mut dyn FnMut(&str)) -> Result<String, String> {
        let sc = schema.then(plan_schema);
        self.once_with(msgs, sc.as_ref().map(|(n, v)| (*n, v)), on)
    }

    fn once_with(&mut self, msgs: &[Value], schema: Option<(&str, &Value)>, on: &mut dyn FnMut(&str)) -> Result<String, String> {
        let (text, cut) = self.caller().call(msgs, schema, on)?;
        self.cut = cut;
        Ok(text)
    }

    fn caller(&self) -> Caller {
        // the rewrite hint rides on the rating line (a Caller lives one turn: never persisted)
        let rate = if self.hint.is_empty() { self.rate.clone() } else { format!("{}\n\n{}", self.rate, self.hint) };
        Caller { cfg: self.cfg.clone(), pre: self.pre.clone(), rate, http: self.http.clone(), schema_ok: self.schema_ok.clone(), tool_ok: self.tool_ok.clone() }
    }

    /// The crew's idle wave of the last turn finished (tests; the app never waits for it).
    #[cfg(test)]
    fn join_idle(&mut self) {
        if let Some(h) = self.idle.take() {
            let _ = h.join();
        }
    }

    /// Block entries through Sandbox::save (play turns: scoped to the campaign) -> (paths saved, ERROR lines). Entries
    /// an unclosed block dropped count as errors (the retry nudge asks for them again). Twin: python _save.
    fn save(&mut self, files: &[Value], dropped: &[Value]) -> (Vec<String>, Vec<String>) {
        let out = if files.is_empty() { String::new() } else { self.sandbox.save(&json!(files), self.scope.as_deref()) };
        let ok: Vec<String> = files.iter().zip(out.lines()).filter(|(_, r)| !r.starts_with("ERROR"))
            .filter_map(|(f, _)| f["path"].as_str().map(str::to_string)).collect();
        crate::core::metrics::block_files(ok.len());
        self.saved_paths.extend(ok.iter().cloned()); // phase5 gap 6: the referee's seen view (app mode)
        let errs = out.lines().filter(|l| l.starts_with("ERROR")).map(str::to_string)
            .chain(dropped.iter().map(|d| crate::memory::memory::app_text("cut").replace("{path}", d["path"].as_str().unwrap_or(""))))
            .collect();
        (ok, errs)
    }

    /// Write every finished @@SAVE block (same path checks, writes counter, campaign) -> its ERROR lines.
    fn save_blocks(&mut self, f: &mut SaveFilter) -> Vec<String> {
        let mut errs = Vec::new();
        let blocks: Vec<(String, bool)> = f.blocks.drain(..).zip(f.cuts.drain(..)).collect();
        for (b, cut) in blocks {
            let (b, ch) = take_changes(&b); // Phase 3 requests (the block's trailing @@CHANGES list): the commit runs them
            if !ch.is_empty() && self.p2.is_some() {
                self.changes = ch;
            }
            let (mut files, dropped) = parse_block(&b, cut);
            if let (Some(p2), Some(scope)) = (self.p2.as_mut(), self.scope.as_deref()) {
                // a single-GM play turn (phase2-app-mode.md): code owns time, date, practice
                let refused;
                (files, refused) = guard_files(scope, take_time(files, p2));
                errs.extend(refused);
            }
            errs.extend(self.save(&files, &dropped).1);
        }
        errs
    }

    fn send_raw(&mut self, user: &str, emit: &mut dyn FnMut(Ev)) -> Result<(), String> {
        if self.cfg.provider == "bedrock" {
            // One ConverseStream path serves both Claude and Qwen Bedrock ids.
            crate::core::bedrock::send(&self.cfg, &self.http, &self.sandbox, &self.system, &self.tools, &mut self.messages, user, emit,
                                 &mut self.cut)
        } else if self.cfg.provider == "openai" {
            self.send_openai(user, emit)
        } else {
            self.send_anthropic(user, emit)
        }
    }

    fn send_anthropic(&mut self, user: &str, emit: &mut dyn FnMut(Ev)) -> Result<(), String> {
        self.messages.push(json!({"role":"user","content":user}));
        for round in 0..MAX_ROUNDS {
            if self.sandbox.looping() { break; }
            emit(Ev::Status(WRITING.into()));
            emit(Ev::Mark);
            let body = json!({
                "model": self.cfg.model,
                "max_tokens": self.cfg.max_tokens,
                // app mode: the stable system prompt is a cacheable prefix
                "system": if self.cfg.app_mode() {
                    json!([{"type": "text", "text": self.system, "cache_control": {"type": "ephemeral"}}])
                } else {
                    json!(self.system)
                },
                "tools": self.tools,
                "messages": self.messages,
                "stream": true,
            });
            crate::memory::compaction::log_prompt("anthropic", &body);
            crate::core::metrics::round(&body);
            let resp = post_anthropic(&self.http, &self.cfg, &body)?;
            // content blocks by index; tool inputs arrive as partial JSON strings
            let mut blocks: Vec<Value> = Vec::new();
            let mut inputs: std::collections::BTreeMap<usize, String> = Default::default();
            let (mut text, mut cut) = (String::new(), false);
            let mut usage = (None, None, None);
            let r = sse(resp, |data| {
                let v: Value = serde_json::from_str(data).map_err(|e| format!("bad stream event: {e}"))?;
                usage_of(&v, &mut usage);
                let i = v["index"].as_u64().unwrap_or(0) as usize;
                if let Some(s) = v["delta"]["stop_reason"].as_str() { cut = truncated(s); }
                match v["type"].as_str() {
                    Some("content_block_start") => {
                        while blocks.len() <= i { blocks.push(json!({"type": "text", "text": ""})); }
                        blocks[i] = v["content_block"].clone();
                    }
                    Some("content_block_delta") => {
                        while blocks.len() <= i { blocks.push(json!({"type": "text", "text": ""})); }
                        let d = &v["delta"];
                        if let Some(t) = d["text"].as_str() {
                            let cur = blocks[i]["text"].as_str().unwrap_or("").to_string() + t;
                            blocks[i]["text"] = json!(cur);
                            text.push_str(t);
                            emit(Ev::Delta(t.to_string()));
                        } else if let Some(p) = d["partial_json"].as_str() {
                            inputs.entry(i).or_default().push_str(p);
                        }
                    }
                    Some("error") => return Err(format!("API stream error: {}", v["error"]["message"].as_str().unwrap_or("unknown"))),
                    _ => {}
                }
                Ok(())
            });
            crate::core::metrics::usage_c(usage.0, usage.1, usage.2);
            r?;
            for (i, s) in inputs {
                if let Some(b) = blocks.get_mut(i) {
                    b["input"] = serde_json::from_str(if s.is_empty() { "{}" } else { &s }).unwrap_or_else(|_| json!({}));
                }
            }
            self.cut = cut;
            // the API rejects empty text blocks in history
            blocks.retain(|b| b["type"] != "text" || !b["text"].as_str().unwrap_or("").is_empty());
            if !blocks.iter().any(|b| b["type"] == "tool_use") && text.trim().is_empty() {
                // never an empty assistant message (the API rejects the next call); silent after tool rounds
                return if round == 0 { stuck(&mut self.messages, json!(STUCK), emit) } else {
                    self.messages.push(json!({"role": "assistant", "content": STUCK}));
                    Ok(())
                };
            }
            self.messages.push(json!({"role":"assistant","content":blocks.clone()}));
            let tool_uses: Vec<&Value> = blocks.iter().filter(|b| b["type"] == "tool_use").collect();
            after_message(&text, !tool_uses.is_empty(), emit);
            if tool_uses.is_empty() {
                return Ok(());
            }
            let mut results = Vec::new();
            for tu in tool_uses {
                let out = self.sandbox.dispatch(tu["name"].as_str().unwrap_or(""), &tu["input"]);
                results.push(json!({"type":"tool_result","tool_use_id":tu["id"],"content":out}));
            }
            self.messages.push(json!({"role":"user","content":results}));
        }
        stuck(&mut self.messages, json!(STUCK), emit)
    }

    /// OpenAI-compatible path (OpenAI, Gemini, Mistral, Qwen, Kimi, …), streamed. Tool calls
    /// arrive in pieces keyed by `index`: id/name once, arguments concatenated.
    fn send_openai(&mut self, user: &str, emit: &mut dyn FnMut(Ev)) -> Result<(), String> {
        if self.messages.is_empty() {
            self.messages.push(json!({"role":"system","content":self.system}));
        }
        self.messages.push(json!({"role":"user","content":user}));
        let tools = oai_tools(&self.tools);
        // stage 3: an Ollama server is spoken to natively (num_ctx, keep_alive, think false)
        let oll = crate::ai::ollama::detect(&self.cfg);
        for round in 0..MAX_ROUNDS {
            if self.sandbox.looping() { break; }
            emit(Ev::Status(WRITING.into()));
            emit(Ev::Mark);
            let mut text = String::new();
            let mut calls: std::collections::BTreeMap<u64, (String, String, String)> = Default::default();
            if let Some(root) = &oll {
                let body = crate::ai::ollama::body(&self.cfg, &self.messages, &tools);
                crate::memory::compaction::log_prompt("ollama", &body);
                crate::core::metrics::round(&body);
                self.ollama_round(root, &body, &mut text, &mut calls, emit)?;
            } else {
            let body = json!({
                "model": self.cfg.model,
                "max_tokens": self.cfg.max_tokens,
                "messages": self.messages,
                "tools": tools,
                "stream": true,
                "stream_options": {"include_usage": true},
            });
            crate::memory::compaction::log_prompt("openai", &body);
            crate::core::metrics::round(&body);
            let resp = post_openai(&self.http, &self.cfg, &body)?;
            let mut cut = false;
            let mut usage = (None, None, None);
            let r = sse(resp, |data| {
                let v: Value = serde_json::from_str(data).map_err(|e| format!("bad stream event: {e}"))?;
                usage_of(&v, &mut usage);
                if let Some(msg) = v["error"]["message"].as_str() {
                    return Err(format!("API stream error: {msg}"));
                }
                if let Some(f) = v["choices"][0]["finish_reason"].as_str() { cut = truncated(f); }
                let d = &v["choices"][0]["delta"];
                if let Some(t) = d["content"].as_str() {
                    if !t.is_empty() {
                        text.push_str(t);
                        emit(Ev::Delta(t.to_string()));
                    }
                }
                for tc in d["tool_calls"].as_array().into_iter().flatten() {
                    let c = calls.entry(tc["index"].as_u64().unwrap_or(0)).or_default();
                    if let Some(id) = tc["id"].as_str() { c.0 = id.to_string(); }
                    if let Some(n) = tc["function"]["name"].as_str() { c.1 = n.to_string(); }
                    if let Some(a) = tc["function"]["arguments"].as_str() { c.2.push_str(a); }
                }
                Ok(())
            });
            crate::core::metrics::usage_c(usage.0, usage.1, usage.2);
            r?;
            self.cut = cut;
            }
            if calls.is_empty() && text.trim().is_empty() {
                // never an empty assistant message; silent after tool rounds
                return if round == 0 { stuck(&mut self.messages, json!(STUCK), emit) } else {
                    self.messages.push(json!({"role": "assistant", "content": STUCK}));
                    Ok(())
                };
            }
            let mut assistant = json!({"role":"assistant","content": text});
            if !calls.is_empty() {
                assistant["tool_calls"] = json!(calls.values().map(|(id, name, args)| json!({
                    "id": id, "type": "function", "function": {"name": name, "arguments": args}})).collect::<Vec<_>>());
            }
            self.messages.push(assistant);
            after_message(&text, !calls.is_empty(), emit);
            if calls.is_empty() {
                return Ok(());
            }
            for (id, name, args) in calls.values() {
                let args: Value = serde_json::from_str(if args.is_empty() { "{}" } else { args }).unwrap_or_else(|_| json!({}));
                let out = self.sandbox.dispatch(name, &args);
                self.messages.push(json!({"role":"tool","tool_call_id":id,"content":out}));
            }
        }
        stuck(&mut self.messages, json!(STUCK), emit)
    }

    /// One native /api/chat stream into (text, calls in openai shape). Pre-flight: the prompt nearly fills num_ctx;
    /// post-flight: the server read far fewer tokens than sent (it truncated) — each noticed once per session.
    /// Twin: python _round_ollama.
    fn ollama_round(&mut self, root: &str, body: &Value, text: &mut String,
                    calls: &mut std::collections::BTreeMap<u64, (String, String, String)>, emit: &mut dyn FnMut(Ev)) -> Result<(), String> {
        let o = crate::ai::ollama::o();
        let (ctx, est) = (crate::ai::ollama::num_ctx(&self.cfg), crate::ai::ollama::est_tokens(&self.messages));
        crate::core::metrics::ollama(ctx, None);
        if est as f64 > o["warn_ratio"].as_f64().unwrap_or(0.9) * ctx as f64 && !self.noticed.0 {
            self.noticed.0 = true;
            emit(Ev::Status(crate::ai::ollama::text("notice_full").replace("{est}", &est.to_string()).replace("{ctx}", &ctx.to_string())));
        }
        let (mut got, mut n, mut cut) = (0u64, self.calls, false);
        crate::ai::ollama::chat(&self.http, &self.cfg, root, body, |p| match p {
            crate::ai::ollama::Piece::Delta(t) => { text.push_str(&t); emit(Ev::Delta(t)); }
            crate::ai::ollama::Piece::Discard => { text.clear(); emit(Ev::Discard); } // an orphan </think>: it was reasoning
            crate::ai::ollama::Piece::Call(name, args) => {
                n += 1;
                calls.insert(calls.len() as u64, (format!("call_{n}"), name, args.to_string()));
            }
            crate::ai::ollama::Piece::Done(v) => {
                got = v["prompt_eval_count"].as_u64().unwrap_or(0);
                cut = truncated(v["done_reason"].as_str().unwrap_or(""));
                crate::core::metrics::usage(v["prompt_eval_count"].as_u64(), v["eval_count"].as_u64());
                timings(&self.cfg, root, &v);
            }
        })?;
        (self.calls, self.cut) = (n, cut);
        if got > 0 {
            crate::core::metrics::ollama(ctx, Some(got));
            if (got as f64) < o["cut_ratio"].as_f64().unwrap_or(0.6) * est as f64 && !self.noticed.1 {
                self.noticed.1 = true;
                emit(Ev::Status(crate::ai::ollama::text("notice_cut").replace("{got}", &got.to_string()).replace("{est}", &est.to_string())));
            }
        }
        Ok(())
    }
}

/// One status notice for the save errors left at the end of a turn (capped: a status line, not a log). Twin: python
/// RPGEngine._notice.
fn notice(errs: &[String]) -> String {
    let msg = errs.iter().map(|e| e.strip_prefix("ERROR: ").unwrap_or(e)).collect::<Vec<_>>().join("; ");
    let cut: String = msg.chars().take(300).collect();
    let more = if msg.chars().count() > 300 { "\u{2026}" } else { "" };
    crate::memory::memory::app_text("save_errors").replace("{errors}", &format!("{cut}{more}"))
}

/// STATE.md rng_cursor := `cursor` after a pipeline save (never a crash: the next turn reads the model's row or 0).
fn patch_rng(camp: &std::path::Path, cursor: u32) {
    let p = camp.join("STATE.md");
    if let Ok(b) = crate::core::store::read(&p) {
        let _ = crate::core::store::write(&p, patch_cursor(&String::from_utf8_lossy(&b), cursor));
    }
}

// ---------------------------------------------------------------- Phase 2: clock, needs, practice, world, situation

/// Rust has no import side effects: the Phase 2 CODE FACTS providers are registered once at startup, in python's
/// order after the time line (`clock.FACTS[:] = [needs.facts_lines, practice.fact, world.fact, situation.facts_lines]`).
pub fn register_facts() {
    crate::core::clock::register(crate::world::needs::facts_lines);
    crate::core::clock::register(crate::power::practice::fact);
    crate::core::clock::register(crate::world::world::fact);
    crate::social::situation::set_needs(|r| crate::world::needs::roll_penalty(r, None));
    crate::social::situation::register();
    // + Phase 3 wave 1 (python clock.FACTS order: ..., situation, quests, loot, trade, party)
    crate::core::clock::register(crate::world::quests::facts_lines);
    crate::core::clock::register(crate::items::loot::facts_lines);
    crate::core::clock::register(trade_fact);
    crate::core::clock::register(party_fact);
    // + wave 2 (python order: ..., party, explore, almanac, codex, housing)
    crate::core::clock::register(crate::world::explore::facts_lines);
    crate::core::clock::register(crate::world::almanac::facts_lines);
    crate::core::clock::register(crate::world::codex::facts_lines);
    crate::core::clock::register(housing_fact);
    // + wave 3 (python order: ..., housing, ladder, tavern, cookfish, arena, board, legacy)
    crate::core::clock::register(ladder_fact);
    crate::core::clock::register(tavern_fact);
    crate::core::clock::register(cookfish_fact);
    crate::core::clock::register(arena_fact);
    crate::core::clock::register(board_fact);
    crate::core::clock::register(crate::pack::legacy::facts_lines);
    crate::core::clock::register(crate::social::ghost::facts_lines); // + Phase 4
    crate::core::clock::register(skillfx_fact); // + Phase 5 (last, python clock.FACTS)
    crate::core::clock::register(crate::world::ripple::facts_lines);
    crate::core::clock::register(crate::power::rewards::facts_lines); // + reward proportionality A0 (python clock.FACTS order)
    crate::core::clock::register(crate::world::forage::facts_lines); // + forage-finds.md (tries / cap / odds here, picked clean, sets)
    crate::core::clock::register(crate::power::power::facts_lines); // + power profiles + pools (power-profiles.md)
    crate::core::clock::register(crate::power::ascend::facts_lines); // + ladder-breakthroughs-trials.md (python clock.FACTS order)
    crate::core::clock::register(crate::power::trials::facts_lines);
    crate::core::clock::register(crate::power::trials::foes_facts); // + class-bestiary-catalogues.md (foes present)
    crate::core::clock::register(crate::power::ascend::evomap_fact); // + evolution-map.md (2 foreshadow lines)
    crate::core::clock::register(crate::power::learning::facts_lines); // + learning-items.md (python clock.FACTS order)
    crate::core::clock::register(crate::social::karma::facts_lines); // + karma.md (python clock.FACTS order)
    crate::core::clock::register(crate::power::mutations::facts_lines); // + body-mutations.md (parts + price, instability, a deviation offer)
    crate::core::clock::register(crate::social::fame::facts_lines); // + reputation-fame.md (python clock.FACTS: last)
}

/// CODE FACTS (skillfx.md): the hero's skill effects / modifiers / unbound hooks + the modifiers waiting for a ruling,
/// then the ranked skills that still have no effect. Twin: python engine.skillfx_fact.
fn skillfx_fact(root: &std::path::Path) -> String {
    if crate::core::store::save_of(root).is_none() {
        return String::new();
    }
    let mut lines = crate::power::skillfx::facts_lines(root, None);
    lines.extend(crate::power::skillfx::ruling_lines(root));
    let have = fx_skills(root);
    let bare: Vec<String> = crate::power::ladder::skills(root, "").into_iter().filter(|s| s.rank > 0 && !have.contains(&s.skill)).map(|s| s.name).collect();
    if !bare.is_empty() {
        lines.push(crate::power::skillfx::tx("facts_none").replace("{list}", &bare.join(", ")));
    }
    lines.join("\n")
}

/// The skills that have a SKILLFX.md effect row (python {r["skill"] for r in skillfx._skill_rows(root)}).
fn fx_skills(root: &std::path::Path) -> Vec<String> {
    crate::power::skillfx::fx_skills(root)
}

/// CODE FACTS (skill-ladder.md): the hero's skills with their tags + rank per tag.
fn ladder_fact(root: &std::path::Path) -> String {
    crate::power::ladder::facts_lines(root).join("\n")
}

/// CODE FACTS (tavern-games.md): only while a game is open. Twin: python engine.tavern_fact.
fn tavern_fact(root: &std::path::Path) -> String {
    if crate::core::store::save_of(root).is_some() && crate::games::tavern_games::current(root).is_some() { crate::games::tavern_games::facts_lines(root) } else { String::new() }
}

fn cookfish_fact(root: &std::path::Path) -> String {
    crate::items::cookfish::facts_lines(root, None)
}

fn arena_fact(root: &std::path::Path) -> String {
    crate::games::arena::facts_lines(root, None)
}

/// board-games.md: the open chess / checkers game (one at a time), code-owned, JSON after a head. Twin: python BOARD.
pub const BOARD: &str = "BOARD.md";

pub fn board_get(camp: &std::path::Path) -> Option<Value> {
    let t = crate::core::store::read_to_string(&camp.join(BOARD)).unwrap_or_default();
    let i = t.find('{')?;
    serde_json::from_str::<Value>(&t[i..]).ok().filter(Value::is_object)
}

/// Store the game in BOARD.md (a save doc: it survives save / load / export); None = clear it.
pub fn board_put(camp: &std::path::Path, g: Option<&Value>) {
    let p = camp.join(BOARD);
    match g {
        Some(g) => { let _ = crate::core::store::write(&p, format!("# BOARD\n\n{}\n", crate::core::records::py_dumps(&crate::core::records::J::from(g)))); }
        None => { let _ = crate::core::store::remove_file(&p); }
    }
}

/// CODE FACTS: one line while a board game is open (so the GM never narrates a different board).
fn board_fact(root: &std::path::Path) -> String {
    let Some(g) = board_get(root) else { return String::new() };
    let st = crate::games::boardgames::status(&g);
    let npc = g["npc"].as_str().unwrap_or("");
    let last = g["moves"].as_array().and_then(|a| a.last()).and_then(Value::as_str).unwrap_or("none");
    let turn = if st["turn"] == g["hero"] { "hero" } else if npc.is_empty() { "opponent" } else { npc };
    crate::core::pipeline::fill(&p3t("board_fact"), &[("game", g["game"].as_str().unwrap_or("")), ("npc", if npc.is_empty() { "-" } else { npc }),
        ("turn", turn), ("last", last), ("stake", &g["stake"].to_string())])
}

/// A turn whose player text is a code command's note: the time was already spent by code, so its commit advances 0
/// minutes. Twin: python engine.CODE_NOTES.
pub const CODE_NOTES: [&str; 10] = ["[clock]", "[rest]", "[needs]", "[practice]", "[loot]", "[trade]", "[travel]", "[explore]", "[home]",
                                    "[games]"];
pub const CODE_CMDS: [&str; 24] = ["/wait", "/timeskip", "/sleep", "/rest", "/eat", "/use", "/train", "/identify", "/repair", "/upgrade",
                                   "/haggle", "/buy", "/travel", "/enter", "/stash", "/stable",
                                   "/table", "/resign", "/cook", "/bet", "/chess", "/checkers", // + wave 3 (code only)
                                   "/forage", "/sell"]; // + forage-finds.md, trade.sell
/// phase3-wave3-integration.md: game commands that need one AI ask (a table, species, rivals, a foe, a race card, the NPC's
/// board move) -> Engine::game_ask off the UI thread; /arena and /race route their code-only parts there too.
pub const GAME_ASKS: [&str; 8] = ["/play", "/fish", "/contest", "/arena", "/race", "/move", "/ghost", // + /ghost import (Phase 4)
                                  "/lineage"]; // + /lineage import|letter (lineage-integration.md)
/// commands allowed on a sealed (dead / retired) run
pub const READ_ONLY: [&str; 22] = ["/why", "/validate", "/doctor", "/search", "/recall", "/graph", "/export", "/verify", "/knows",
                                  "/quests", "/board", "/party", "/calendar", "/codex", "/roads", "/credits", "/fame", "/status", "/ghost",
                                  "/audit", "/ripples", "/lineage"]; // + Phase 5, + lineage
/// phase3-wave2-integration.md: housing commands whose home / staff / upgrade / animal the AI invents first (one JSON ask,
/// Engine::home_ask, run off the UI thread); "/home" with no argument is the HOME view, "/home upgrade <what>" asks.
pub const HOME_ASKS: [&str; 6] = ["/rent", "/buyhome", "/hire", "/mount", "/pet", "/home"];
/// clock moved: deadlines + rent / wages / income
const TIME_CMDS: [&str; 5] = ["/wait", "/timeskip", "/train", "/sleep", "/travel"];

fn usage(cmd: &str) -> String {
    match cmd {
        "/wait" => "Usage: /wait <duration>  (e.g. /wait 2 hours)",
        "/timeskip" => "Usage: /timeskip <duration>  (e.g. /timeskip 3 days)",
        "/use" => "Usage: /use <item>  (a carried consumable with a recorded effect: a meal, a pill, a medicine, a draught)",
        "/identify" => "Usage: /identify <item>  (at a temple / school / market; costs coins)",
        "/repair" => "Usage: /repair <item>  (at a smith; costs coins)",
        "/upgrade" => "Usage: /upgrade <item>  (at a smith; costs coins x the new level)",
        "/haggle" => "Usage: /haggle <ware>  (one round with the merchant here who sells it)",
        "/buy" => "Usage: /buy <ware> [qty]  (at today's haggled or asking price)",
        "/sell" => "Usage: /sell <item> [qty]  (to the merchant here who deals in it, at the code's buy-back price)",
        "/travel" => "Usage: /travel <place>  (along known roads: /roads; fast travel only to places you have been)",
        "/enter" => "Usage: /enter <room>  (a dungeon room here: its id or name, see CODE FACTS / /roads)",
        "/stash" => "Usage: /stash put|take <item> [qty]  (at your home here)",
        "/stable" => "Usage: /stable <animal>  (bring a kept animal along, or put the active one away)",
        "/rent" => "Usage: /rent <what>  (e.g. /rent a room at the inn)",
        "/buyhome" => "Usage: /buyhome <what>  (e.g. /buyhome a house by the river, /buyhome 10 acres of farmland)",
        "/hire" => "Usage: /hire <role>  (staff for your home here, e.g. /hire a cook)",
        "/mount" => "Usage: /mount <what>  (buy a mount, e.g. /mount a horse; or an owned one's name to ride it)",
        "/pet" => "Usage: /pet <what>  (buy a pet, e.g. /pet a hunting dog; or an owned one's name to bring it)",
        "/home" => "Usage: /home  (view)  or  /home upgrade <what>  (build at your owned home here)",
        "/play" => "Usage: /play <dice|cards|blackjack|baccarat> <bet>  (a table here; then /table)",
        "/table" => "Usage: /table [action]  (the open game: hit stand double roll hold play raise fold player banker tie, read, cheat)",
        "/chess" => "Usage: /chess <npc id> [stake]",
        "/checkers" => "Usage: /checkers <npc id> [stake]",
        "/move" => "Usage: /move <move>  (e.g. /move e4, /move c3-d4)",
        "/resign" => "Usage: /resign  (the open board game)",
        "/fish" => "Usage: /fish [sea|river|lake]",
        "/cook" => "Usage: /cook <recipe> : <item>, <item>...  (carried ingredients)",
        "/forage" => "Usage: /forage [herbs|game|salvage|clues|loot] [how]  (search this place; /search = memory)",
        "/contest" => "Usage: /contest <carried dish>  (a cooking contest here)",
        "/arena" => "Usage: /arena  (view) | /arena seek | /arena book <foe> | /arena yield",
        "/race" => "Usage: /race  (view) | /race enter|watch [foot|mount] | /race run",
        "/bet" => "Usage: /bet <runner> <stake>  (the open race)",
        "/train" => "Usage: /train <skill> <duration>  (e.g. /train cooking 2 hours)",
        "/ghost" => "Usage: /ghost  (view)  |  /ghost import <pack>  (a friend's .lbworld: their hero walks this world)",
        "/lineage" => "Usage: /lineage  (the runs of this world)  |  /lineage letter <n>  (a what-if hand-back)  |  /lineage import <pack>  (another branch of this world meets this one)",
        _ => "Usage: see /help",
    }.into()
}

// ---------------------------------------------------------------- Phase 3 wave 1 (phase3-wave1-integration.md)

fn p3d() -> &'static Value {
    &crate::memory::memory::app()["phase3"]
}

fn p3t(k: &str) -> String {
    p3d()[k].as_str().unwrap_or("").to_string()
}

/// token-cuts.md: the Phase 3 op names each of the last 3 phase3_ops calls committed (the request menu's safety net).
static P3_RECENT: std::sync::Mutex<std::collections::VecDeque<Vec<String>>> = std::sync::Mutex::new(std::collections::VecDeque::new());

/// The request-menu parts that always stay (token-cuts.md cut 4 safety net): the ops part (first), loot (rewards), the
/// skill parts (ladder tags, skillfx), a live arena bout (combat), and any part naming an op used in the last 3 Phase 3
/// commits (a whole word). Twin: python menu_must.
fn menu_must(parts: &[String]) -> Vec<bool> {
    let mut keep = vec![p3t("loot"), crate::power::ladder::prompt_text()];
    keep.extend(["invoke", "modifier", "compose", "adjudicate", "upgrade"].iter().map(|w| crate::power::skillfx::prompt_text(w)));
    let arena = crate::ai::prompts::get("games/arena-bout").split('{').next().unwrap_or("").to_string();
    let used: Vec<String> = P3_RECENT.lock().map(|r| r.iter().flatten().cloned().collect()).unwrap_or_default();
    let word = |b: u8| b.is_ascii_alphanumeric() || b == b'_';
    let names = |p: &str| used.iter().any(|u| p.match_indices(u.as_str()).any(|(i, m)| {
        let b = p.as_bytes();
        (i == 0 || !word(b[i - 1])) && b.get(i + m.len()).map_or(true, |&c| !word(c))
    }));
    parts.iter().enumerate().map(|(i, p)| i == 0 || keep.contains(p) || (!arena.is_empty() && p.starts_with(&arena)) || names(p)).collect()
}

/// Phase 3 notes for the next turn's CODE FACTS (clamps, refusals, expiries, haggle voice); code_prep drains it.
/// ponytail: process-wide (one campaign per process), lost on restart; persist it in game.db if that ever matters.
static P3_NOTES: std::sync::Mutex<Vec<String>> = std::sync::Mutex::new(Vec::new());
/// A code command's rolls, shown as [roll N - x] lines after the next narrated turn's scene (python CMD_ROLLS).
static CMD_ROLLS: std::sync::Mutex<Vec<Value>> = std::sync::Mutex::new(Vec::new());
/// /forage finds (forage::fallback): the narrated (code) turn adds the item if its GM did not (python CMD_FINDS).
static CMD_FINDS: std::sync::Mutex<Vec<Value>> = std::sync::Mutex::new(Vec::new());

/// A request that hands the hero an item: a loot add (not an uncurse) or an item op with qty > 0 (an equip / removal is
/// not). The GM turned a /forage find into an item itself (no CMD_FINDS fallback). Twin: python engine._gives.
fn gives(c: &crate::core::records::J) -> bool {
    use crate::core::records::py_str;
    let s = |k: &str| c.get(k).map(py_str);
    let q = s("qty").unwrap_or_default();
    let q = q.trim().trim_start_matches('+');
    (s("op").as_deref() == Some("loot") && s("act").as_deref() != Some("uncurse"))
        || (s("op").as_deref() == Some("item") && !q.is_empty() && q.chars().all(|ch| ch.is_ascii_digit()) && q.chars().any(|ch| ch != '0'))
}

/// The lines shown after a scene: a code roll line stays plain (it renders as a dice badge), the rest are italic.
fn shown_md(shown: &[String]) -> String {
    shown.iter().map(|t| if t.starts_with("[roll ") { t.clone() } else { format!("*{t}*") }).collect::<Vec<_>>().join("\n")
}

fn p3_notes(v: impl IntoIterator<Item = String>) {
    P3_NOTES.lock().unwrap_or_else(|p| p.into_inner()).extend(v.into_iter().filter(|x| !x.is_empty()));
}

const P3_OPS: [&str; 41] = ["quest", "loot", "class", "title", "reaction",
                            "dungeon", "route", "enter", "clear", "stir", "animal", "limit", // + wave 2
                            "skill_tags", "skill_evolve", // + skill-ladder.md
                            "skill_effect", "skill_upgrade", "skill_use", "skill_reset", "invoke", "modifier", // + skillfx.md
                            "depends", // + world-ripple.md must-fix 10
                            "vice", // + double-edged-items.md: the hero indulges (the player chose it)
                            "deed", // + reward-proportionality.md: a story deed outside the quest log / dungeons
                            "skill_combo", "skill_fuse", "skill_tag", // + combinatorial-skills.md phase 2 (fusion.rs; skill_tag = re-tag)
                            "breakthrough", "trial_start", "trial_stage", // + ladder-breakthroughs-trials.md
                            "foe", // + class-bestiary-catalogues.md: a monster card present (trials::foe, catalog.rs)
                            "forage", // + forage-finds.md: a seeded find roll here (forage::run)
                            "karma", // + karma.md: a deed's moral weight (karma::add)
                            "mutate", "cure_mutation", "stabilise", "mitigate", // + body-mutations.md (mutations::run; a crisis roll on the dice)
                            "renown", // + reputation-fame.md: a public story deed code can't see (fame::renown)
                            "study", "install", "remove", "inscribe"]; // + learning-items.md (learning.rs)
/// mirrors of code-owned tables (LOOT / CLASS / TITLES: loot::guard; LEGACY / LEGENDS: legacy::guard)
const KEPT: [&str; 28] = ["quests.md", "party.md", "trade.md", "explore.md", "almanac.md", "codex.md", "housing.md",
                          "skilltags.md", "cookfish.md", "arena.md", "board.md", // + wave 3
                          "skillfx.md", "ripple.md", "referee.md", "skilllog.md", // + Phase 5
                          "lineage.md", "summaries.md", // + world lineage
                          "rewards.md", // + reward-proportionality.md
                          "forage.md", // + forage-finds.md (tries per place, set pieces)
                          "ascend.md", "trials.md", "foes.md", // + ladder-breakthroughs-trials.md
                          "institutions.md", // + skill-smith.md (the Institution writer's records)
                          "karma.md", // + karma.md (the moral ledger)
                          "mutations.md", // + body-mutations.md (the body ledger + instability)
                          "fame.md", // + reputation-fame.md (deeds as news, rivals, regions)
                          "learning.md", // + learning-items.md (learning items, runes, body marks)
                          "power.md"]; // + migration-0-11.md (the stamped power profile)
/// lineage-integration.md: model calls per idle wave by crew size (small 1 / medium 2 / full 4). Twin: WAVE_BUDGET.
fn wave_budget(size: &str) -> usize {
    match size { "small" => 1, "medium" => 2, _ => 4 }
}
/// skillfx.md must-fix 4: roll bonuses ({n, source}) waiting for the next hero check, inside loot bonus_cap.
/// RIPPLE_SUBJ: this commit's skill-use subjects Records never sees; SKILL_EVENTS: this commit's invokes / skill uses
/// (SKILLLOG.md rows + the Referee's skill audit). ponytail: process memory like P3_NOTES (one campaign per process).
static ROLL_MODS: std::sync::Mutex<Vec<Value>> = std::sync::Mutex::new(Vec::new());
static RIPPLE_SUBJ: std::sync::Mutex<Vec<String>> = std::sync::Mutex::new(Vec::new());
static SKILL_EVENTS: std::sync::Mutex<Vec<Value>> = std::sync::Mutex::new(Vec::new());

fn lk<T>(m: &std::sync::Mutex<T>) -> std::sync::MutexGuard<'_, T> {
    m.lock().unwrap_or_else(|p| p.into_inner())
}
/// a skill ranked up last commit: the next request menu carries the tag / evolve rules. ponytail: process memory.
static LADDER_ASK: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);

/// feedback-fx.md: code events for the classic FX overlay (feedbackfx::trigger values); main.rs drains it after a turn /
/// a code command (take_fx). ponytail: process-wide like P3_NOTES (one campaign per process).
static FX_EVENTS: std::sync::Mutex<Vec<Value>> = std::sync::Mutex::new(Vec::new());

fn fx_push(v: Value) {
    FX_EVENTS.lock().unwrap_or_else(|p| p.into_inner()).push(v);
}

/// Drain the FX events (always, even when the overlay is off). Twin: python app.take_ffx's FX_EVENTS drain.
pub fn take_fx() -> Vec<Value> {
    std::mem::take(&mut *FX_EVENTS.lock().unwrap_or_else(|p| p.into_inner()))
}

const HOUSING_JSON: &str = include_str!("../../../python/rpgtui/data/housing.json");

/// The keys of the object `"key": {..}` in a data file, in FILE order (python's dict order; serde_json without
/// preserve_order sorts map keys).
fn file_keys(t: &str, key: &str) -> Vec<String> {
    let pat = format!("\"{key}\"");
    let Some(j) = t.match_indices(&pat).map(|(i, _)| i + pat.len())
        .find(|&j| t[j..].trim_start().strip_prefix(':').is_some_and(|r| r.trim_start().starts_with('{'))) else { return vec![] };
    let (mut depth, mut in_str, mut esc, mut cur, mut out) = (0, false, false, String::new(), Vec::new());
    for ch in t[j..].chars().skip_while(|c| *c != '{') {
        if in_str {
            match ch {
                _ if esc => { esc = false; cur.push(ch); }
                '\\' => esc = true,
                '"' => in_str = false,
                _ => cur.push(ch),
            }
            continue;
        }
        match ch {
            '"' => { in_str = true; cur.clear(); }
            '{' | '[' => depth += 1,
            '}' | ']' => { depth -= 1; if depth == 0 { break; } }
            ':' if depth == 1 => out.push(cur.clone()),
            _ => {}
        }
    }
    out
}

fn housing_fact(root: &std::path::Path) -> String {
    crate::world::housing::facts_lines(root, None)
}

fn strs(v: &Value) -> Vec<String> {
    v.as_array().into_iter().flatten().filter_map(|x| x.as_str().map(String::from)).collect()
}

/// explore::travel / stir capability: the hero's best ladder rank on the road tags (explore.json skills.travel spot /
/// track) + 1 when a companion or the pet keeps watch (dungeons-travel.md must-fix 7, skill-ladder.md). Twin: python
/// engine.road_cap.
pub fn road_cap(camp: &std::path::Path) -> i64 {
    let s = &crate::world::explore::d()["skills"]["travel"];
    let best = ["spot", "track"].iter().map(|k| crate::power::ladder::level(camp, s[*k].as_str().unwrap_or(""), "")["rank"].as_i64().unwrap_or(0))
        .max().unwrap_or(0);
    best + (crate::social::party::watch(camp) || crate::world::housing::pet_perk(camp, &[])["watch"].as_bool().unwrap_or(false)) as i64
}

/// The hero's road pace (/travel and the travel-time floor): the mount's speed_pct over the navigate skill's efficiency
/// (skill-ladder.md). Twin: python engine.travel_speed.
pub fn travel_speed(camp: &std::path::Path) -> i64 {
    let eff = crate::power::ladder::efficiency(camp, crate::world::explore::d()["skills"]["travel"]["efficiency"].as_str().unwrap_or(""), "");
    crate::world::housing::travel_mod(camp)["speed_pct"].as_i64().unwrap_or(100) * 100 / (100 - eff).max(1)
}

/// (name, rarity) of the rarest item among `names` that loot has on record (else the first one, common).
fn best_rarity(camp: &std::path::Path, names: &[String]) -> (String, String) {
    let (rows, order) = (crate::items::loot::loot_rows(camp), crate::items::loot::rar());
    let mut best: Option<(usize, &String)> = None;
    for n in names {
        let r = rows.get(&n.to_lowercase()).and_then(|l| order.iter().position(|x| *x == l.rarity)).unwrap_or(0);
        if best.map_or(true, |(b, _)| r > b) {
            best = Some((r, n));
        }
    }
    best.map_or((String::new(), order.first().cloned().unwrap_or_default()), |(r, n)| (n.clone(), order.get(r).cloned().unwrap_or_default()))
}

/// feedback-fx.md level_up: the hero's class rank rose since `c0` (loot::class_of before the practice write).
fn fx_rank(camp: &std::path::Path, c0: &Value) {
    if c0.is_null() {
        return;
    }
    let c1 = crate::items::loot::class_of(camp, None);
    if !c1.is_null() && c1["rank"].as_i64() > c0["rank"].as_i64() {
        fx_push(json!({"event": "level_up", "archetype": c1["archetype"], "rank": c1["name"]}));
    }
}

/// feedback-fx.md: the FX event of one accepted Phase 3 request (item_get, chest_open, quest_done, title_earned,
/// rep_tier on a tier change). Twin: python engine._fx.
fn fx(camp: &std::path::Path, op: &str, c: &crate::core::records::J, r: &Value) {
    use crate::core::records::py_str;
    crate::power::rewards::note(camp, op, c, r); // reward-proportionality.md: the request's deed / payment
    let (afx, anotes) = crate::power::ascend::after(camp, op, c, r); // ladder-breakthroughs-trials.md (+ a reached map node)
    afx.into_iter().for_each(fx_push);
    p3_notes(anotes);
    let s = |k: &str| c.get(k).filter(|x| x.truthy()).map(py_str).unwrap_or_default();
    let ev = if op == "loot" && r["item"].is_object() {
        json!({"event": "item_get", "name": r["item"]["item"], "rarity": r["item"]["rarity"]})
    } else if op == "forage" && r["find"].is_object() { // forage-finds.md: the find sting (the item card comes with its loot op)
        json!({"event": "chest_open", "name": r["find"]["category"], "rarity": r["find"]["rarity"]})
    } else if op == "clear" && r["ops"].as_array().is_some_and(|a| !a.is_empty()) { // chest_open instead of item_get
        let names: Vec<String> = r["ops"].as_array().into_iter().flatten().map(|o| o["name"].as_str().unwrap_or("").to_string()).collect();
        let (name, rar) = best_rarity(camp, &names);
        json!({"event": "chest_open", "name": name, "rarity": rar})
    } else if op == "quest" && c.get("to").map(py_str).as_deref() == Some("done") {
        let id = s("id");
        let title = crate::world::quests::get(camp, &id).and_then(|q| q["title"].as_str().map(String::from)).unwrap_or(id);
        json!({"event": "quest_done", "title": title})
    } else if op == "title" {
        json!({"event": "title_earned", "title": s("title")})
    } else if op == "reaction" && crate::social::trade::tier(r["from"].as_i64().unwrap_or(0)) != r["tier"].as_str().unwrap_or("") {
        json!({"event": "rep_tier", "faction": r["faction"], "from": r["from"], "to": r["to"], "tier": r["tier"]})
    } else {
        return;
    };
    fx_push(ev);
}

fn trade_fact(root: &std::path::Path) -> String {
    crate::social::trade::facts_lines(root, None)
}

/// CODE FACTS: the party lines for the turn being played (party::facts_lines stores a first low-loyalty warning).
fn party_fact(root: &std::path::Path) -> String {
    let st = crate::core::validate::state_map(root);
    crate::social::party::facts_lines(root, crate::core::records::turn_no(&st) as i64 + 1).join("\n")
}

/// Requests that write a Phase 3 file directly (code keeps them) -> Records' rejected [(request json, why)].
pub fn p3_guard(changes: &[crate::core::records::J]) -> Vec<(String, String)> {
    use crate::core::records::{py_dumps, py_str, J};
    let mut out = crate::items::loot::guard(changes);
    out.extend(crate::pack::legacy::guard(changes));
    out.extend(crate::social::ghost::guard(changes)); // + Phase 4
    out.extend(crate::power::ascend::guard(changes)); // + ladder-breakthroughs-trials.md (the realm mirror)
    for c in changes {
        if !matches!(c, J::Obj(_)) {
            continue;
        }
        let f = c.get("file").filter(|v| v.truthy()).map(py_str).unwrap_or_default().replace('\\', "/");
        let f = f.trim().trim_start_matches('/');
        if KEPT.contains(&f.to_lowercase().as_str()) {
            out.push((py_dumps(c), format!("{f} is kept by code: propose quest / party / trade changes, the app stores them")));
        }
    }
    out
}

// ---------------------------------------------------------------- Phase 5 (phase5-ripple-skillfx-integration.md)

/// The request's rank, else the hero's current rank of the skill. Twin: python _skill_rank.
fn skill_rank(camp: &std::path::Path, sk: &str, rank: &Value) -> i64 {
    if let Some(n) = rank.as_i64() {
        return n;
    }
    let sid = crate::power::practice::normalize_skill(sk, &[]).0;
    crate::power::ladder::skills(camp, "").into_iter().find(|s| s.skill == sid).map_or(0, |s| s.rank)
}

/// STATE rng_cursor (0 when not a small number). Twin: python _cursor.
fn cursor_of(camp: &std::path::Path) -> u32 {
    let st = crate::core::validate::state_map(camp);
    let c = crate::core::validate::map_get(&st, "rng_cursor").unwrap_or("").to_string();
    if !c.is_empty() && c.len() <= 7 && c.bytes().all(|b| b.is_ascii_digit()) { c.parse().unwrap_or(0) } else { 0 }
}

fn note_of(r: &Value) -> String {
    r["note"].as_str().unwrap_or("").to_string()
}

/// skillfx.md must-fix 3-4, 7, 9: one skill request -> its module result (+ the dice cursor after any re-roll).
/// skill_use's Records ops are guarded like the AI's own; its other systems' ops go back through phase3_ops when a module
/// owns them, else apply_system / a story-only note; roll bonuses wait in ROLL_MODS, a re-roll re-runs this turn's first
/// hero roll that went badly; ripple subjects -> RIPPLE_SUBJ. invoke {skill, check, reason}: a rolled check is re-rolled
/// now (dice ledger via `rolls`), else +1 waits for the next hero check. Twin: python _skill_op.
fn skill_op(camp: &std::path::Path, c: &crate::core::records::J, p: &Value, rolls: &mut Vec<(u32, Value, u32)>, mut cursor: Option<u32>,
            outs: &[Value], step: i64) -> (Value, Option<u32>) {
    use crate::core::records::{py_dumps, py_str, J};
    let v = c.to_value();
    let op = v["op"].as_str().unwrap_or("").to_string();
    let sk = c.get("skill").filter(|x| x.truthy()).map(py_str).unwrap_or_default();
    // skill = "": an adjudicated re-roll (the use is already paid): the same check, the next dice
    let reroll = |o: &Value, skill: &str, reason: &str, cursor: &mut Option<u32>, rolls: &mut Vec<(u32, Value, u32)>| -> Value {
        let (cur, seed) = (cursor.unwrap_or_else(|| cursor_of(camp)), crate::games::diceledger::seed_of(camp));
        let r = if !skill.is_empty() {
            crate::power::skillfx::invoke(camp, skill, reason, o, seed, cur, "").to_value()
        } else {
            let got = crate::core::pipeline::roll_checks(&json!({"checks": [o]}), seed, cur);
            let deg = got.first().map_or(String::new(), |g| g["degree"].as_str().unwrap_or("").to_string());
            json!({"cursor": cur + crate::core::pipeline::drawn(&got), "note": format!("{reason} -> {deg}"), "rolls": got})
        };
        if r.get("error").is_none() {
            if let Some(first) = r["rolls"].as_array().and_then(|a| a.first()) { // the ledger keeps both rolls
                let end = r["cursor"].as_u64().unwrap_or(cur as u64) as u32;
                rolls.push((cur, first.clone(), end));
                *cursor = Some(end);
            }
        }
        r
    };
    match op.as_str() {
        "skill_effect" => return (crate::power::skillfx::define(camp, &sk, p, skill_rank(camp, &sk, &v["rank"])).to_value(), cursor),
        "skill_upgrade" => return (crate::power::skillfx::upgrade(camp, &sk, p, skill_rank(camp, &sk, &v["rank"])).to_value(), cursor),
        "modifier" => {
            let mut q = p.clone();
            q["op"] = v.get("op_kind").cloned().unwrap_or(Value::Null);
            let rank = v.get("rank").cloned().unwrap_or(json!(1));
            return (crate::power::skillfx::define_modifier(camp, &q, &rank).to_value(), cursor);
        }
        "skill_reset" => {
            let ev = c.get("event").filter(|x| x.truthy()).map(py_str).unwrap_or_default();
            let ops: Vec<Value> = crate::power::skillfx::reset_resources(camp, &ev).iter().map(J::to_value).collect();
            return (json!({"ops": ops}), cursor);
        }
        _ => {}
    }
    let pre = v["_pre"].as_bool().unwrap_or(false); // a plan skill act: its dice part ran before the roll
    if op == "invoke" {
        let i = v["check"].as_i64().filter(|i| *i >= 0 && (*i as usize) < outs.len());
        let why = c.get("reason").filter(|x| x.truthy()).map(py_str).unwrap_or_default();
        let mut r = match i.filter(|_| !pre) {
            Some(i) => reroll(&outs[i as usize], &sk, &why, &mut cursor, rolls),
            None => {
                let mut r = crate::power::skillfx::invoke(camp, &sk, &why, &json!({}), 0, 0, "").to_value();
                if r.get("error").is_none() && !pre {
                    lk(&ROLL_MODS).push(json!({"n": r["bonus"], "source": r["source"]}));
                    let chk = match &v["check"] { Value::Null => "None".to_string(), x => py_str(&J::from(x)) };
                    r["note"] = json!(format!("{}; {}", note_of(&r), crate::power::skillfx::tx("no_check").replace("{check}", &chk)));
                }
                r
            }
        };
        if r.get("error").is_none() {
            lk(&SKILL_EVENTS).push(json!({"kind": "invoke", "skill": sk, "reason": why, "shape": r["mode"].as_str().unwrap_or(""), "prec": ""}));
        }
        if r.get("notes").is_none() {
            r["notes"] = json!([]);
        }
        return (r, cursor);
    }
    // skill_use
    let mut ctx = crate::power::skillfx::context(camp);
    ctx["situation"] = json!(c.get("situation").filter(|x| x.truthy()).map(py_str).unwrap_or_default());
    ctx["use"] = v.get("use").cloned().unwrap_or(json!(true));
    ctx["flags"] = if J::from(&v["flags"]).truthy() { v["flags"].clone() } else { json!([]) };
    ctx["distance"] = v.get("distance").cloned().unwrap_or(json!(0));
    ctx["game"] = json!(c.get("game").filter(|x| x.truthy()).map(py_str).unwrap_or_default());
    ctx["overdraw"] = json!(v.get("overdraw") == Some(&json!(true))); // the player chose to pay a drained power bar in blood
    ctx["step"] = json!(step); // a combo's reaction step (fusion::run only; never from the AI's own request)
    let changes: Vec<J> = match c.get("changes") { Some(J::Arr(a)) => a.clone(), _ => vec![] };
    let mut r = crate::power::skillfx::adjudicate(camp, &sk, &changes, &ctx).to_value();
    if r.get("error").is_some() {
        return (r, cursor);
    }
    let fxfile = crate::power::skillfx::file().to_lowercase();
    let all: Vec<J> = r["ops"].as_array().into_iter().flatten().map(J::from).collect();
    let ai: Vec<J> = all.iter().filter(|o| o.get("file").map(py_str).unwrap_or_default().to_lowercase() != fxfile).cloned().collect();
    let bad: Vec<String> = p3_guard(&ai).into_iter().chain(crate::power::practice::guard(&ai, camp)).map(|x| x.0).collect();
    let mut ops: Vec<Value> = all.iter().filter(|o| !bad.contains(&py_dumps(o))).map(J::to_value).collect();
    let mut notes: Vec<String> = strs(&r["notes"]);
    notes.extend(ai.iter().filter(|o| bad.contains(&py_dumps(o)))
        .map(|o| format!("{} {}: refused", o.get("op").map(py_str).unwrap_or_default(), o.get("file").map(py_str).unwrap_or_default())));
    let system: Vec<Value> = r["system"].as_array().cloned().unwrap_or_default();
    let is_own = |s: &Value| s["op"].as_str().is_some_and(|o| P3_OPS.contains(&o) && o != "skill_use" && o != "invoke");
    let own: Vec<J> = system.iter().filter(|s| is_own(s)).map(J::from).collect();
    if !own.is_empty() {
        let (more, rej, n3) = phase3_ops(camp, own, rolls, cursor, outs);
        ops.extend(more.iter().map(J::to_value));
        notes.extend(n3);
        notes.extend(rej.into_iter().map(|x| x.1));
    }
    for s in system.iter().filter(|s| !is_own(s)) { // skillfx.md must-fix 5: the game / trade / travel / home / dish / arena modules
        let (g, cur) = system_op(camp, s, rolls, cursor);
        cursor = cur;
        ops.extend(g["ops"].as_array().cloned().unwrap_or_default());
        let n = g["error"].as_str().or(g["note"].as_str()).filter(|x| !x.is_empty()).map(String::from)
            .unwrap_or_else(|| crate::power::skillfx::tx("no_owner").replace("{op}", &py_str(&J::from(&s["op"]))));
        notes.push(n);
    }
    r["ops"] = json!(ops);
    let name = note_of(&r).split(':').next().unwrap_or("").to_string();
    lk(&SKILL_EVENTS).push(json!({"kind": "use", "skill": sk, "reason": c.get("situation").filter(|x| x.truthy()).map(py_str).unwrap_or_default(),
        "shape": r["shape"].as_str().unwrap_or(""), "prec": r["precedent"]["shape"].as_str().unwrap_or("")}));
    if !pre { // a plan act's roll parts already landed on this turn's check
        for m in r["roll_mods"].as_array().cloned().unwrap_or_default() {
            if m["kind"] == "bonus" {
                lk(&ROLL_MODS).push(json!({"n": m["n"], "source": format!("skill ({name})")}));
            } else if let Some(o) = outs.iter().find(|o| !o["actor"].as_str().unwrap_or("").to_lowercase().starts_with("npc:")
                && crate::memory::referee::bad_hero(o["degree"].as_str().unwrap_or(""))) {
                let g = reroll(o, "", &format!("{name}: re-roll of {}", o["action"].as_str().unwrap_or("")), &mut cursor, rolls);
                notes.push(g["note"].as_str().or(g["error"].as_str()).unwrap_or("").to_string());
            }
        }
    }
    lk(&RIPPLE_SUBJ).extend(strs(&r["ripple"]));
    r["notes"] = json!(notes);
    (r, cursor)
}

/// {op depends, kind, id, needs [ghost-style needs], place?, label?} -> ripple::register; {..., end: true} ->
/// unregister. -> {note} / {error}. Twin: python _depends.
fn depends(camp: &std::path::Path, c: &crate::core::records::J) -> Value {
    use crate::core::records::py_str;
    let v = c.to_value();
    let kind: String = c.get("kind").filter(|x| x.truthy()).map(py_str).unwrap_or_default().to_lowercase().chars()
        .filter(|ch| ch.is_ascii_lowercase() || ch.is_ascii_digit() || *ch == '_' || *ch == '-').take(24).collect();
    let oid: String = c.get("id").filter(|x| x.truthy()).map(py_str).unwrap_or_default().trim().chars().take(80).collect();
    if kind.is_empty() || oid.is_empty() || crate::core::store::save_of(camp).is_none() {
        return json!({"error": "depends: needs kind + id"});
    }
    if c.get("end").is_some_and(|x| x.truthy()) {
        return json!({"note": format!("{kind} {oid}: {} dependencies dropped", crate::world::ripple::unregister(camp, &kind, &oid))});
    }
    if v["needs"].as_array().map_or(true, Vec::is_empty) {
        return json!({"error": "depends: needs = a list of needs"});
    }
    let s = |k: &str| c.get(k).filter(|x| x.truthy()).map(py_str).unwrap_or_default();
    let label = if s("label").is_empty() { oid.clone() } else { s("label") };
    let reg = crate::world::ripple::register(camp, &kind, &oid, &v["needs"], &s("place"), &label);
    let errs = reg_errors(&reg, "");
    let stored = reg["stored"].as_i64().unwrap_or(0);
    if stored == 0 {
        return json!({"error": if errs.is_empty() { "depends: nothing stored".to_string() } else { errs.join("; ") }});
    }
    let mut parts = vec![format!("{kind} {oid} depends on {stored} subject(s)")];
    parts.extend(errs);
    json!({"note": parts.join("; ")})
}

/// ripple::register's errors [[i, why]] -> "{head}{i}: {why}" lines.
fn reg_errors(reg: &Value, head: &str) -> Vec<String> {
    reg["errors"].as_array().into_iter().flatten()
        .map(|e| format!("{head}{}: {}", crate::core::records::py_str(&crate::core::records::J::from(&e[0])), e[1].as_str().unwrap_or(""))).collect()
}

/// skillfx.md must-fix 5: one skill-use system op -> its owner module's apply_system (data `system_owners`; sizes were
/// clamped by adjudicate). A table draw joins the turn's dice like a stir. -> ({ops, note} | {error} | {} = story only,
/// cursor). Twin: python _system_op.
fn system_op(camp: &std::path::Path, s: &Value, rolls: &mut Vec<(u32, Value, u32)>, mut cursor: Option<u32>) -> (Value, Option<u32>) {
    let own = crate::power::skillfx::system_owner(s);
    if own.is_empty() || crate::core::store::save_of(camp).is_none() {
        return (json!({}), cursor);
    }
    let g = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| match own.as_str() {
        "tavern_games" => crate::games::tavern_games::apply_system(camp, s, cursor),
        "boardgames" => crate::games::boardgames::apply_system(board_get(camp), s, crate::games::diceledger::seed_of(camp)),
        "trade" => crate::social::trade::apply_system(camp, s),
        "explore" => crate::world::explore::apply_system(camp, s),
        "housing" => crate::world::housing::apply_system(camp, s),
        "cookfish" => crate::items::cookfish::apply_system(camp, s),
        "arena" => crate::games::arena::apply_system(camp, s),
        _ => json!({}),
    })).unwrap_or_else(|_| json!({"error": format!("{own}: failed")})); // a module refusal is a note, never a lost turn
    if own == "tavern_games" && g.get("error").is_none() {
        if let Some(first) = g["rolls"].as_array().and_then(|a| a.first()) {
            // ponytail: assumes the table's cursor = the turn's (it is after /table)
            let end = g["cursor"].as_u64().unwrap_or(0) as u32;
            rolls.push((end.saturating_sub(g["drawn"].as_u64().unwrap_or(0) as u32), first.clone(), end));
            cursor = Some(end);
        }
    }
    (if g["story"].as_bool().unwrap_or(false) { json!({}) } else { g }, cursor)
}

/// skillfx.md must-fix 9: hero resources with reset event:rest (a sleep) / event:dawn (the clock crossed into a new day
/// since t0) back to start. ponytail: dawn = the day boundary, not sunrise. Twin: python _resets.
fn resets(camp: &std::path::Path, t0: i64, rest: bool) -> Vec<crate::core::records::J> {
    let dm = crate::core::clock::day_minutes(&crate::core::clock::calendar(camp)).max(1);
    let mut evs = if rest { vec!["rest"] } else { vec![] };
    if crate::core::clock::now(camp).div_euclid(dm) > t0.div_euclid(dm) {
        evs.push("dawn");
    }
    evs.into_iter().flat_map(|e| crate::power::skillfx::reset_resources(camp, e)).collect()
}

/// audit logs: never a ripple seed
const LOG_FILES: [&str; 2] = ["REFEREE.md", "SKILLLOG.md"];

/// A commit's applied changes (minus the audit logs) + extra seeds -> ripple::on_commit, then the news due now ->
/// KNOWLEDGE rows. -> refused requests (log only). Twin: python ripple_commit.
pub fn ripple_commit(camp: &std::path::Path, rep: &crate::core::records::Report, extra: &[Value]) -> Vec<(String, String)> {
    if crate::core::store::save_of(camp).is_none() {
        return vec![];
    }
    let mut seeds: Vec<Value> = rep.applied.iter()
        .filter(|c| !c.get("file").map(crate::core::records::py_str).is_some_and(|f| LOG_FILES.contains(&f.as_str())))
        .map(crate::core::records::J::to_value).collect();
    seeds.extend(extra.iter().cloned());
    let r = crate::world::ripple::on_commit(camp, &seeds, rep.turn as i64);
    let mut out: Vec<(String, String)> = r["rejected"].as_array().into_iter().flatten()
        .map(|x| (x[0].as_str().map_or_else(|| x[0].to_string(), String::from), x[1].as_str().unwrap_or("").to_string())).collect();
    let news: Vec<crate::core::records::J> = crate::world::ripple::due_news(camp, None).iter().map(crate::core::records::J::from).collect();
    if !news.is_empty() {
        if let Ok(rp) = crate::core::records::apply_to(camp, &news, &json!({}), false) {
            out.extend(rp.rejected);
        }
    }
    out
}

fn num_j(d: f64) -> Value {
    if d.fract() == 0.0 && d.abs() < 1e15 { json!(d as i64) } else { json!(d) }
}

type Tracks = std::collections::BTreeMap<String, (f64, Option<f64>)>;

/// phase5 gap 6: what a file-writing save (pipeline BOOKKEEP, app-mode @@SAVE blocks) already wrote, as ops the
/// Referee can judge: each STATE track that moved since `before` -> a stat delta; each story file written -> an append
/// marker. `_seen` = its index (seen_split). ponytail: tracks + movement only. Twin: python _seen_view.
fn seen_view(camp: &std::path::Path, before: Option<&Tracks>, paths: &[String]) -> Vec<Value> {
    let Some(before) = before else { return vec![] };
    let mut out = Vec::new();
    for (k, (v, _)) in crate::memory::referee::tracks(camp) {
        let d = v - before.get(&k).map_or(v, |b| b.0);
        if d != 0.0 && !crate::world::needs::NEEDS.contains(&k.as_str()) { // hunger / fatigue are code-owned
            out.push(json!({"op": "stat", "key": k, "delta": num_j(d), "why": "saved block"}));
        }
    }
    let mut names: Vec<String> = Vec::new();
    for p in paths {
        let n = p.replace('\\', "/").rsplit('/').next().unwrap_or("").to_string();
        if !names.contains(&n) {
            names.push(n);
        }
    }
    out.extend(names.into_iter().filter(|n| crate::memory::referee::moved_file(n)).map(|n| json!({"op": "append", "file": n, "text": "(saved block)"})));
    out.into_iter().enumerate().map(|(i, mut o)| { o["_seen"] = json!(i); o }).collect()
}

/// The referee's ops -> (the AI's requests to run, corrective ops for what a saved block already wrote: a harm cut ->
/// the difference, a refused track move -> its reverse). Seen ops are never applied twice. Twin: python _seen_split.
fn seen_split(rf: &crate::memory::referee::Review, seen: &[Value]) -> (Vec<crate::core::records::J>, Vec<crate::core::records::J>) {
    use crate::core::records::J;
    let (mut ai, mut back) = (vec![], vec![]);
    let n = rf.ops.len().saturating_sub(1);
    for c in &rf.ops[..n] {
        let v = c.to_value();
        match v.get("_seen").and_then(Value::as_u64) {
            None => ai.push(c.clone()),
            Some(k) => {
                let k = k as usize;
                if v["op"] == "stat" && k < seen.len() && v["delta"].as_f64() != seen[k]["delta"].as_f64() {
                    let d = v["delta"].as_f64().unwrap_or(0.0) - seen[k]["delta"].as_f64().unwrap_or(0.0);
                    back.push(J::from(&json!({"op": "stat", "key": v["key"], "delta": num_j(d), "why": "referee: harm cap (saved block)"})));
                }
            }
        }
    }
    for (req, _) in &rf.rejected {
        let Ok(x) = serde_json::from_str::<Value>(req) else { continue };
        if x.get("_seen").is_some() && x["op"] == "stat" {
            back.push(J::from(&json!({"op": "stat", "key": x["key"], "delta": num_j(-x["delta"].as_f64().unwrap_or(0.0)),
                                      "why": "referee: refused (saved block)"})));
        }
    }
    (ai, back)
}

/// The AI's Phase 3 requests run through their code module; the Records ops they return take their place: quest offer /
/// move (done pays) / objective, loot, class, title, reaction; wave 2: dungeon (explore::discover), route (add_route),
/// enter / clear (a room), stir (a seeded roll from `cursor`, default STATE rng_cursor; each roll -> `rolls` as (cursor
/// before, outcome, cursor after) for the dice ledger), animal (housing::add_animal, an optional "limit" first), limit
/// (set_limit). "party" stays (Records applies it). Feedback FX events -> FX_EVENTS. -> (changes for Records, rejected
/// [(json, why)], notes for the next CODE FACTS). Call inside the turn's transaction. Twin: python engine.phase3_ops.
pub fn phase3_ops(camp: &std::path::Path, changes: Vec<crate::core::records::J>, rolls: &mut Vec<(u32, Value, u32)>, mut cursor: Option<u32>,
                  outs: &[Value]) -> (Vec<crate::core::records::J>, Vec<(String, String)>, Vec<String>) {
    use crate::core::records::{py_dumps, py_str, J};
    if let Ok(mut r) = P3_RECENT.lock() { // the menu safety net: the op names this commit used (last 3 kept)
        let mut ops: Vec<String> = changes.iter().filter_map(|c| match c.get("op") { Some(J::Str(o)) => Some(o.clone()), _ => None })
            .filter(|o| P3_OPS.contains(&o.as_str()) || o == "party").collect();
        ops.sort();
        ops.dedup();
        r.push_back(ops);
        while r.len() > 3 { r.pop_front(); }
    }
    let mut rej = p3_guard(&changes);
    let bad: Vec<String> = rej.iter().map(|r| r.0.clone()).collect();
    let (mut out, mut notes) = (Vec::new(), Vec::new());
    for c in changes {
        let op = match c.get("op") { Some(J::Str(s)) => s.clone(), _ => String::new() };
        if matches!(c, J::Obj(_)) && bad.contains(&py_dumps(&c)) {
            continue;
        }
        if !P3_OPS.contains(&op.as_str()) {
            out.push(c);
            continue;
        }
        let v = c.to_value();
        let mut p = v.clone();
        if let Some(o) = p.as_object_mut() {
            for k in ["op", "act", "why"] {
                o.remove(k);
            }
        }
        let s = |k: &str| c.get(k).filter(|x| x.truthy()).map(py_str).unwrap_or_default(); // python str(c.get(k) or "")
        let r: Value = if op == "quest" && v["act"] == "offer" {
            let q = crate::world::quests::offer(camp, &p);
            let errs = strs(&q["errors"]);
            if errs.is_empty() {
                let mut parts = vec![format!("{} offered", q["quest"]["id"].as_str().unwrap_or(""))];
                parts.extend(strs(&q["notes"]));
                json!({"note": parts.join("; ")})
            } else {
                json!({"error": errs.join("; ")})
            }
        } else if op == "quest" && c.has("to") {
            let mut r = crate::world::quests::r#move(camp, &s("id"), &c.get("to").map(py_str).unwrap_or_default());
            if r.get("note").is_none() {
                let n = if r.get("error").is_some() { String::new() } else {
                    format!("{} {} -> {}", r["id"].as_str().unwrap_or(""), r["from"].as_str().unwrap_or(""), r["to"].as_str().unwrap_or(""))
                };
                r["note"] = json!(n);
            }
            r
        } else if op == "quest" {
            // ponytail: a non-integer objective reads as 0 (python says "objective None out of ..."): same refusal
            crate::world::quests::progress(camp, &s("id"), v["objective"].as_i64().unwrap_or(0))
        } else if op == "loot" && v["act"] == "uncurse" { // double-edged-items.md LOOT-09: the curse is broken
            crate::items::loot::uncurse(camp, &s("name"))
        } else if op == "loot" {
            crate::items::loot::add(camp, &p)
        } else if op == "vice" {
            crate::items::loot::vice(camp, &s("target"), &v["tier"])
        } else if op == "class" {
            crate::items::loot::set_class(camp, &p, None)
        } else if op == "title" {
            crate::items::loot::add_title(camp, &p, None)
        } else if op == "dungeon" && p.get("floors").map_or(true, |f| f.is_null() || f.as_array().is_some_and(|a| a.is_empty())) && crate::core::store::is_save(camp) { // sighted: the architect outlines it
            crate::world::explore::ask_outline(camp, &p)
        } else if op == "dungeon" || op == "route" {
            let w = if op == "dungeon" { crate::world::explore::discover(camp, &p) } else { crate::world::explore::add_route(camp, &p) };
            let mut w = w;
            let got = w[op.as_str()].clone();
            if op == "dungeon" && got.is_object() && v["needs"].is_array() { // world-ripple.md must-fix 10
                let reg = crate::world::ripple::register(camp, "dungeon", got["id"].as_str().unwrap_or(""), &v["needs"],
                                                  got["place"].as_str().unwrap_or(""), got["name"].as_str().unwrap_or(""));
                let mut ns = strs(&w["notes"]);
                ns.extend(reg_errors(&reg, "needs "));
                w["notes"] = json!(ns);
            }
            let errs = strs(&w["errors"]);
            if errs.is_empty() {
                let mut parts = vec![if op == "dungeon" {
                    format!("{} found ({} rooms)", got["id"].as_str().unwrap_or(""), got["rooms"].as_array().map_or(0, Vec::len))
                } else {
                    format!("road {} - {} known", got["a"].as_str().unwrap_or(""), got["b"].as_str().unwrap_or(""))
                }];
                parts.extend(strs(&w["notes"]));
                json!({"note": parts.join("; ")})
            } else {
                json!({"error": errs.join("; ")})
            }
        } else if op == "enter" {
            crate::world::explore::enter(camp, &s("room"))
        } else if op == "clear" {
            let r = crate::world::explore::clear(camp, &s("room"));
            if r["dungeon_cleared"].as_bool().unwrap_or(false) { // world-ripple.md must-fix 10: depends on nothing now
                let dg = crate::world::explore::room(camp, r["id"].as_str().unwrap_or("")).map(|x| x["dungeon"].as_str().unwrap_or("").to_string()).unwrap_or_default();
                crate::world::ripple::unregister(camp, "dungeon", &dg);
            }
            r
        } else if op == "skill_combo" || op == "skill_fuse" || op == "skill_tag" { // combinatorial-skills.md phase 2 (fusion.rs)
            let (mut r, cur) = crate::power::fusion::run(camp, &v, cursor, &mut |u: &Value, st: i64, cur: Option<u32>| skill_op(camp, &J::from(u), u, rolls, cur, outs, st));
            cursor = cur;
            lk(&SKILL_EVENTS).extend(r.as_object_mut().and_then(|o| o.remove("events")).and_then(|e| e.as_array().cloned()).unwrap_or_default());
            r
        } else if op == "karma" { // karma.md: weight clamped by this commit's deed tier; the row keeps `why`
            crate::social::karma::add(camp, &v)
        } else if ["mutate", "cure_mutation", "stabilise", "mitigate"].contains(&op.as_str()) { // body-mutations.md: a crisis = one seeded 2d6
            let r = crate::power::mutations::run(camp, &op, &v, cursor);
            let rs = r["rolls"].as_array().cloned().unwrap_or_default();
            if !rs.is_empty() {
                rolls.extend(rs.iter().map(|x| (x[0].as_u64().unwrap_or(0) as u32, x[1].clone(), x[2].as_u64().unwrap_or(0) as u32)));
                cursor = r["cursor"].as_u64().map(|x| x as u32);
            }
            r
        } else if op == "renown" { // reputation-fame.md: stamped here + now, spreads as news (fame.rs)
            crate::social::fame::renown(camp, &p)
        } else if op == "deed" { // reward-proportionality.md: sized now, its REWARDS.md row at commit
            crate::power::rewards::deed(&p)
        } else if ["breakthrough", "trial_start", "trial_stage", "foe"].contains(&op.as_str()) { // ladder-breakthroughs-trials.md
            let mut v = v.clone();
            if op == "breakthrough" { // full: the risk preview reaches the player before a confirm counts
                static BT_SHOWN: std::sync::Mutex<Vec<(String, i64)>> = std::sync::Mutex::new(Vec::new());
                let k = (camp.to_string_lossy().to_string(), crate::power::ascend::realm(camp) as i64);
                let mut bt = BT_SHOWN.lock().unwrap_or_else(|e| e.into_inner());
                if !bt.contains(&k) {
                    if v["confirm"] == true {
                        v["confirm"] = serde_json::Value::Bool(false);
                    }
                    bt.push(k);
                }
            }
            let r = crate::power::trials::run(camp, &op, &v, cursor);
            let rs = r["rolls"].as_array().cloned().unwrap_or_default();
            if !rs.is_empty() { // seeded rolls -> the dice ledger, in draw order
                rolls.extend(rs.iter().map(|x| (x[0].as_u64().unwrap_or(0) as u32, x[1].clone(), x[2].as_u64().unwrap_or(0) as u32)));
                cursor = r["cursor"].as_u64().map(|x| x as u32);
            }
            r
        } else if op == "forage" { // forage-finds.md: one seeded find roll (dice ledger), FORAGE.md rows
            let r = crate::world::forage::run(camp, &v, cursor);
            if r["roll"].is_object() {
                let end = r["cursor"].as_u64().unwrap_or(0) as u32;
                rolls.push((end - r["drawn"].as_u64().unwrap_or(0) as u32, r["roll"].clone(), end));
                cursor = Some(end);
            }
            r
        } else if ["study", "install", "remove", "inscribe"].contains(&op.as_str()) { // learning-items.md: seeded rolls
            let r = crate::power::learning::run(camp, &op, &v, cursor);
            let rs = r["rolls"].as_array().cloned().unwrap_or_default();
            if !rs.is_empty() {
                rolls.extend(rs.iter().map(|x| (x[0].as_u64().unwrap_or(0) as u32, x[1].clone(), x[2].as_u64().unwrap_or(0) as u32)));
                cursor = r["cursor"].as_u64().map(|x| x as u32);
            }
            r
        } else if op == "depends" {
            depends(camp, &c)
        } else if ["skill_effect", "skill_upgrade", "skill_use", "skill_reset", "invoke", "modifier"].contains(&op.as_str()) {
            let (mut r, cur) = skill_op(camp, &c, &p, rolls, cursor, outs, 0);
            cursor = cur;
            let ns = strs(&r["notes"]);
            if !ns.is_empty() && r.get("error").is_none() {
                let all: Vec<String> = std::iter::once(note_of(&r)).chain(ns).filter(|x| !x.is_empty()).collect();
                r["note"] = json!(all.join("; "));
            }
            r
        } else if op == "stir" {
            let r = crate::world::explore::stir(camp, &p, None, cursor, None, road_cap(camp));
            if r["roll"].is_object() { // several stirs draw in sequence
                let end = r["cursor"].as_u64().unwrap_or(0) as u32;
                rolls.push((end.saturating_sub(r["drawn"].as_u64().unwrap_or(0) as u32), r["roll"].clone(), end));
                cursor = Some(end);
            }
            r
        } else if op == "animal" {
            let lim = if p["limit"].is_object() { crate::world::housing::set_limit(camp, &p["limit"]) } else { json!({}) };
            if J::from(&p["name"]).truthy() || !p["limit"].is_object() {
                notes.extend(lim["note"].as_str().filter(|n| !n.is_empty()).map(String::from));
                let mut a = p.clone();
                if let Some(o) = a.as_object_mut() {
                    o.remove("limit");
                }
                crate::world::housing::add_animal(camp, &a, false, None)
            } else {
                lim
            }
        } else if op == "skill_tags" { // skill-ladder.md: tag a skill once (1 primary + up to 2 secondary)
            let mut r = crate::power::ladder::tag_skill(camp, &s("skill"), &v["tags"], "").to_value();
            let ns = strs(&r["notes"]);
            if !ns.is_empty() && r.get("error").is_none() {
                let n: Vec<String> = std::iter::once(r["note"].as_str().unwrap_or("").to_string()).chain(ns).collect();
                r["note"] = json!(n.join("; "));
            }
            r
        } else if op == "skill_evolve" { // a new tag at a rank-up, or a technique {name, tag} (rank = its threshold)
            let sk = s("skill");
            let rank = match &v["rank"] {
                Value::Number(n) if n.is_i64() => n.as_i64().unwrap_or(0),
                _ => {
                    let sid = crate::power::practice::normalize_skill(&sk, &[]).0;
                    crate::power::ladder::skills(camp, "").into_iter().find(|x| x.skill == sid).map_or(0, |x| x.rank)
                }
            };
            crate::power::ladder::evolve(camp, &sk, &v["add"], rank, "").to_value()
        } else if op == "limit" {
            crate::world::housing::set_limit(camp, &p)
        } else {
            crate::social::trade::shift(camp, &s("faction"), &s("reaction"), None)
        };
        if let Some(e) = r["error"].as_str().filter(|e| !e.is_empty()) {
            rej.push((py_dumps(&c), e.to_string()));
            notes.push(crate::core::pipeline::fill(&p3t("refused"), &[("op", &op), ("why", e)]));
            continue;
        }
        out.extend(r["ops"].as_array().into_iter().flatten().map(J::from));
        if let Some(n) = r["note"].as_str().filter(|n| !n.is_empty()) {
            notes.push(n.to_string());
        }
        fx(camp, &op, &c, &r);
    }
    (out, rej, notes)
}

/// A save block's @@CHANGES list (app / pipeline turns put their Phase 3 requests LAST in the block) -> (the block
/// without it, closed by @@END, the requests). No list: (block, []). Twin: python engine.take_changes.
pub fn take_changes(block: &str) -> (String, Vec<crate::core::records::J>) {
    let mut i = 0;
    for line in block.split_inclusive('\n') {
        if bare(line).starts_with(crate::core::records::CHANGES_MARK) {
            let rest = block[i..].trim_start_matches([' ', '\t', '*', '>']);
            return (format!("{}@@END\n", &block[..i]), crate::core::records::parse_changes(rest).0);
        }
        i += line.len();
    }
    (block.to_string(), vec![])
}

/// trade.json reaction names in FILE order (python's dict order; serde_json without preserve_order sorts keys).
fn reaction_names() -> Vec<String> {
    let t = include_str!("../../../python/rpgtui/data/trade.json");
    let Some(i) = t.find("\"reactions\"") else { return vec![] };
    let body = &t[i..];
    let (Some(a), Some(b)) = (body.find('{'), body.find('}')) else { return vec![] };
    body[a + 1..b].split(',').filter_map(|p| p.split(':').next()).map(|k| k.trim().trim_matches('"').to_string())
        .filter(|k| !k.is_empty()).collect()
}


/// phase3_text's parts in order (ops first): a local profile's menu budget picks among them. Twin: python phase3_parts.
pub fn phase3_parts(camp: &std::path::Path) -> Vec<String> {
    let mut parts = vec![p3t("ops"), p3t("loot"), p3t("title")];
    if crate::items::loot::class_of(camp, None).is_null() {
        parts.push(p3t("class"));
    }
    parts.push(crate::core::pipeline::fill(&p3t("reaction"), &[("reactions", &reaction_names().join(", "))]));
    parts.push(p3t("party"));
    let ex = crate::world::explore::d();
    parts.push(crate::core::pipeline::fill(&p3t("wave2"), &[
        ("max_floors", &ex["max_floors"].to_string()), ("max_rooms", &ex["max_rooms"].to_string()),
        ("mount_classes", &file_keys(HOUSING_JSON, "mounts").join(", ")), ("pet_classes", &file_keys(HOUSING_JSON, "pets").join(", "))]));
    // wave 3, only when it applies: the ladder rules while a hero skill is untagged or one just ranked up; the arena
    // bout rules while a bout is live
    if LADDER_ASK.load(std::sync::atomic::Ordering::Relaxed) || crate::power::ladder::skills(camp, "").iter().any(|s| s.tags.is_empty()) {
        parts.push(crate::power::ladder::prompt_text());
    }
    // skillfx.md must-fix 10: invoke + modifier always; compose while a ranked skill has no effect; adjudicate once any
    // has one; upgrade after a rank-up
    let fx = fx_skills(camp);
    let bare = crate::power::ladder::skills(camp, "").iter().any(|s| s.rank > 0 && !fx.contains(&s.skill));
    for (w, on) in [("invoke", true), ("modifier", true), ("compose", bare), ("adjudicate", !fx.is_empty()),
                    ("upgrade", !fx.is_empty() && LADDER_ASK.load(std::sync::atomic::Ordering::Relaxed))] {
        if on {
            parts.push(crate::power::skillfx::prompt_text(w));
        }
    }
    parts.push(crate::core::pipeline::fill(crate::ai::prompts::get("ripple/depends"), &[("need_kinds", crate::world::ripple::d()["need_kinds"].as_str().unwrap_or(""))]));
    if crate::core::store::save_of(camp).is_some() {
        let a = crate::games::arena::ladder(camp);
        let b = a["bout"].clone();
        if b.is_object() && crate::games::arena::live(&Some(b.clone()), crate::core::clock::now(camp)) {
            let fid = b["foe"].as_str().unwrap_or("").to_string();
            let name = a["foes"].as_array().into_iter().flatten().find(|f| f["id"] == fid.as_str())
                .and_then(|f| f["name"].as_str()).unwrap_or(fid.as_str()).to_string();
            let ad = crate::games::arena::d();
            let cap = ad["foe_cap"][(b["tier"].as_i64().unwrap_or(1) - 1).max(0) as usize].to_string();
            parts.push(crate::core::pipeline::fill(crate::ai::prompts::get("games/arena-bout"), &[("name", &name), ("id", &fid), ("cap", &cap),
                ("to_win", &ad["to_win"].to_string())]));
        }
    }
    parts
}

/// (merchant id, ware name) of the first merchant at the hero's settlement selling `ware` (exact, else a part).
fn ware_here(camp: &std::path::Path, ware: &str) -> (String, String) {
    let st = crate::world::needs::st(camp);
    let pos = st.iter().find(|(k, _)| k == "position").map(|(_, v)| v.clone()).unwrap_or_default();
    let pid = crate::core::store::save_of(camp).map(|s| crate::world::world::find(&s, &crate::world::world::here(&pos))).unwrap_or_default();
    let mut stock: Vec<(String, String)> = Vec::new();
    if !pid.is_empty() {
        for m in crate::social::trade::merchants_at(camp, &pid) {
            for w in crate::social::trade::stock(camp, &m, None) {
                stock.push((m.clone(), w["name"].as_str().unwrap_or("").to_string()));
            }
        }
    }
    let w = ware.trim().to_lowercase();
    stock.iter().find(|x| x.1.to_lowercase() == w).or_else(|| stock.iter().find(|x| x.1.to_lowercase().contains(&w)))
        .cloned().unwrap_or_default()
}

/// /identify /repair /upgrade: the cheapest tier of the first service here that does it, x mult (x the new level for
/// /upgrade). -> (price, error: no such service here).
fn shop_price(camp: &std::path::Path, cmd: &str, level: i64) -> (Option<i64>, String) {
    let s = &p3d()["shops"][cmd];
    let st = crate::world::needs::st(camp);
    let svcs: Vec<&str> = s["services"].as_array().into_iter().flatten().filter_map(Value::as_str).collect();
    for svc in &svcs {
        if let (_, _, Some(price), _) = crate::world::needs::service(camp, &st, svc, None, 0.0) {
            return (Some(price * s["mult"].as_i64().unwrap_or(1) * level), String::new());
        }
    }
    let what = cmd.trim_start_matches('/');
    (None, crate::core::pipeline::fill(&p3t("no_shop"), &[("services", &svcs.join(" / ")), ("what", what)]))
}

/// The code-first commands (code-clock-2a / needs-rest / practice-skills): the app spends the time, ticks the needs,
/// logs practice, rolls the night danger and pays coins BEFORE any model call. Ok(note) = the next turn's player text
/// (the AI narrates it, its commit advances 0 minutes); Err = shown, no turn, nothing changed. Ops and a night roll go
/// through ONE Records apply as a COMMAND turn; the roll joins the dice ledger. /rest = /sleep. Twin: python
/// engine.code_command.
/// Phase 3: /identify /repair /upgrade (loot, paid at a service here), /haggle (a seeded round, its roll in the ledger)
/// and /buy (trade); the whole command is ONE transaction (an Err rolls back stock / haggle rows too).
pub fn code_command(camp: &std::path::Path, cmd: &str, arg: &str, text: &str) -> Result<String, String> {
    match crate::core::store::save_of(camp) {
        Some(s) => s.turn(|| code_command_in(camp, cmd, arg, text)),
        None => code_command_in(camp, cmd, arg, text),
    }
}

fn code_command_in(camp: &std::path::Path, cmd: &str, arg: &str, text: &str) -> Result<String, String> {
    use crate::core::records::J;
    let cmd = if cmd == "/rest" { "/sleep" } else { cmd };
    let mut words: Vec<&str> = arg.split_whitespace().collect();
    let tiers: Vec<String> = crate::world::needs::tier_words();
    let level = crate::world::difficulty::read(camp);
    let lv = Some(level);
    let tier_of = |w: &mut Vec<&str>| (w.last().is_some_and(|x| tiers.contains(&x.to_lowercase()))).then(|| w.pop().unwrap_or("").to_string());
    let to_ops = |v: &Value| -> Vec<J> { v.as_array().into_iter().flatten().map(J::from).collect() };
    let is_int = |x: &&str| !x.is_empty() && x.bytes().all(|b| b.is_ascii_digit());
    let sealed = crate::pack::legacy::writable(camp); // legacy-ironman.md: a finished run is a read-only memorial
    if !sealed.is_empty() {
        return Err(sealed);
    }
    if matches!(cmd, "/table" | "/resign" | "/cook" | "/bet" | "/chess" | "/checkers" | "/arena" | "/race" | "/forage") {
        return game_command(camp, cmd, arg, text);
    }
    let t_start = crate::core::clock::now(camp);
    if cmd == "/eat" && !arg.trim().is_empty() { // fishing-cooking.md: a code-made dish first (hunger by quality + well fed)
        let res = crate::items::cookfish::eat_dish(camp, arg, None);
        if res.get("error").is_none() {
            let said = if text.is_empty() { format!("{cmd} {arg}") } else { text.to_string() };
            apply_cmd(camp, &to_ops(&res["ops"]), cmd, &said, &[], 0, 0)?;
            return Ok(format!("[needs] {}", res["note"].as_str().unwrap_or("")));
        }
        if !J::from(&res["not_dish"]).truthy() {
            return Err(res["error"].as_str().unwrap_or("").to_string());
        }
    }
    // rolls: this command's seeded rolls, drawn from cur0 to end; c0 = the class before a /train (feedback-fx.md level_up)
    let (mut ops, mut rolls, mut cur0, mut end, mut c0): (Vec<J>, Vec<Value>, u32, u32, Value) = (vec![], vec![], 0, 0, Value::Null);
    let mut note;
    if matches!(cmd, "/wait" | "/timeskip" | "/train") {
        let (mut skill, mut dur) = (String::new(), arg.to_string());
        if cmd == "/train" {
            let cal = crate::core::clock::calendar(camp);
            let k = (1..words.len()).find(|&i| crate::core::clock::parse_duration(&words[i..].join(" "), &cal).is_some()).ok_or_else(|| usage(cmd))?;
            (skill, dur) = (words[..k].join(" "), words[k..].join(" "));
        } else if words.is_empty() {
            return Err(usage(cmd));
        }
        let t0 = crate::core::clock::now(camp);
        let kind = match cmd { "/train" => "train_session", "/timeskip" => "timeskip", _ => "wait" };
        let res = crate::core::clock::pass_time(camp, &dur, kind)?;
        crate::world::needs::tick(camp, t0, t0 + res.minutes);
        let fx = crate::world::needs::effects(camp, lv, Some((t0, t0 + res.minutes)));
        ops = to_ops(&fx["ops"]);
        let fnote = fx["note"].as_str().unwrap_or("");
        let mut n = if fnote.is_empty() { res.note.clone() } else { format!("{} {fnote}", res.note) };
        if cmd == "/train" {
            c0 = crate::items::loot::class_of(camp, None);
            let e = crate::power::practice::Entry { actor: crate::power::practice::hero_id(camp), skill, minutes: res.minutes, kind: "train".into() };
            let (pops, events) = crate::power::practice::log_after(camp, &[e], &ops);
            ops.extend(pops);
            n = format!("[practice] {}\n{n}", events.iter().map(|e| e.text.as_str()).collect::<Vec<_>>().join("; "));
        }
        note = n;
    } else if cmd == "/sleep" {
        // a companion / the pet keeps watch; at the hero's home here: place "home" + its rest upgrades (housing-mounts.md)
        let watch = words.iter().any(|w| w.eq_ignore_ascii_case("watch")) || crate::social::party::watch(camp)
            || crate::world::housing::pet_perk(camp, &[])["watch"].as_bool().unwrap_or(false);
        let home = !crate::world::housing::home_here(camp).is_empty();
        words.retain(|w| !w.eq_ignore_ascii_case("watch"));
        let tier = tier_of(&mut words);
        let dur = if words.is_empty() { "a night".to_string() } else { words.join(" ") };
        let res = crate::world::needs::sleep(camp, &crate::world::needs::Rest {
            duration: dur, watch, tier, level: Some(level.to_string()), place_kind: home.then(|| "home".to_string()),
            rest_bonus: if home { crate::world::housing::rest_bonus(camp) } else { 0 }, ..Default::default() });
        if let Some(e) = res.get("error") { return Err(e.as_str().unwrap_or("").to_string()); }
        ops = to_ops(&res["ops"]);
        note = res["note"].as_str().unwrap_or("").to_string();
        if !res["roll"].is_null() {
            rolls = vec![res["roll"].clone()];
            end = res["cursor"].as_u64().unwrap_or(0) as u32;
            cur0 = end.saturating_sub(res["drawn"].as_u64().unwrap_or(0) as u32);
        }
    } else if matches!(cmd, "/identify" | "/repair" | "/upgrade") {
        if arg.trim().is_empty() {
            return Err(usage(cmd));
        }
        let res = match cmd { "/identify" => crate::items::loot::identify(camp, arg), "/repair" => crate::items::loot::repair(camp, arg), _ => crate::items::loot::upgrade(camp, arg) };
        if let Some(e) = res.get("error") { return Err(e.as_str().unwrap_or("").to_string()); }
        let (price, err) = shop_price(camp, cmd, res["level"].as_i64().unwrap_or(1));
        if !err.is_empty() {
            return Err(err);
        }
        let (pay, key, err) = crate::world::needs::pay(&crate::world::needs::st(camp), price);
        if !err.is_empty() {
            return Err(err);
        }
        ops = pay.iter().chain(res["ops"].as_array().into_iter().flatten()).map(J::from).collect();
        let paid = if pay.is_empty() { String::new() } else {
            crate::core::pipeline::fill(&p3t("paid"), &[("price", &price.unwrap_or(0).to_string()), ("coin", &key)])
        };
        note = format!("{}{paid}", res["note"].as_str().unwrap_or(""));
    } else if cmd == "/sell" { // ui-merchant-skilltree-design.md: code prices the buy-back (trade::sell)
        let mut w: Vec<&str> = arg.split_whitespace().collect();
        let qty = if w.len() > 1 && w.last().is_some_and(is_int) { w.pop().unwrap_or("1").parse::<i64>().unwrap_or(1) } else { 1 };
        if w.is_empty() {
            return Err(usage(cmd));
        }
        let res = crate::social::trade::sell(camp, "", &w.join(" "), qty, None);
        if let Some(e) = res.get("error") {
            return Err(e.as_str().unwrap_or("").to_string());
        }
        ops = to_ops(&res["ops"]);
        note = format!("[trade] {}", res["note"].as_str().unwrap_or(""));
        let ev = json!({"kind": "sell", "ware": res["item"], "qty": res["qty"], "total": res["total"]});
        let r = crate::social::merchant::react(camp, res["merchant"].as_str().unwrap_or(""), &ev, None);
        if let (Some(n), Some(f)) = (r["note"].as_str(), r["fact"].as_str()) { // the merchant's word on the sale
            note += &format!("\n{n}");
            p3_notes([f.to_string()]);
        }
    } else if matches!(cmd, "/haggle" | "/buy") {
        let mut w: Vec<&str> = arg.split_whitespace().collect();
        let qty = if cmd == "/buy" && w.len() > 1 && w.last().is_some_and(is_int) {
            w.pop().unwrap_or("1").parse::<i64>().unwrap_or(1)
        } else { 1 };
        let wt = w.join(" ");
        if w.is_empty() {
            return Err(usage(cmd));
        }
        let (mid, ware) = ware_here(camp, &wt);
        if mid.is_empty() {
            return Err(crate::core::pipeline::fill(&p3t("no_ware"), &[("ware", &wt)]));
        }
        let res = if cmd == "/haggle" { crate::social::trade::haggle(camp, &mid, &ware, None, None, None) } else { crate::social::trade::buy(camp, &mid, &ware, qty, None) };
        if let Some(e) = res.get("error") { // merchant-reactions.md: a short purse gets the merchant's word too (no turn: no fact)
            let r = match res["short"].as_i64() {
                Some(total) => crate::social::merchant::react(camp, &mid, &json!({"kind": "cant_afford", "ware": ware, "qty": qty, "total": total}), None),
                None => Value::Null,
            };
            return Err(format!("{}{}", e.as_str().unwrap_or(""), r["text"].as_str().map_or(String::new(), |t| format!("\n{t}"))));
        }
        ops = to_ops(&res["ops"]);
        note = format!("[trade] {}", res["note"].as_str().unwrap_or(""));
        let ev = if cmd == "/haggle" {
            json!({"kind": "haggle", "ware": res["ware"], "old": res["old"], "new": res["price"], "soured": res["soured"]})
        } else {
            json!({"kind": "buy", "ware": res["ware"], "qty": res["qty"], "total": res["total"]})
        };
        let r = crate::social::merchant::react(camp, &mid, &ev, None);
        if let (Some(n), Some(f)) = (r["note"].as_str(), r["fact"].as_str()) { // the story line + the GM's CODE FACTS
            note += &format!("\n{n}");
            p3_notes([f.to_string()]);
        }
        if cmd == "/haggle" {
            let es: Vec<crate::power::practice::Entry> = res["practice"].as_array().into_iter().flatten().map(|e| crate::power::practice::Entry {
                actor: e["actor"].as_str().unwrap_or("").to_string(), skill: e["skill"].as_str().unwrap_or("").to_string(),
                minutes: e["minutes"].as_i64().unwrap_or(0), kind: e["kind"].as_str().unwrap_or("").to_string() }).collect();
            let (pops, _) = crate::power::practice::log_after(camp, &es, &ops);
            ops.extend(pops);
            rolls = vec![res["roll"].clone()];
            end = res["cursor"].as_u64().unwrap_or(0) as u32;
            cur0 = end.saturating_sub(res["drawn"].as_u64().unwrap_or(0) as u32);
            let name = crate::core::store::save_of(camp)
                .and_then(|s| s.con().query_row("SELECT name FROM merchant WHERE id=?1", [&mid], |r| r.get::<_, String>(0)).ok())
                .unwrap_or_else(|| mid.clone());
            p3_notes([crate::core::pipeline::fill(&p3t("haggle"), &[("name", &name)])]);
        } else { // a bought mount is an animal (housing), not a bag item; a refusal rolls the purchase back (Err)
            let mut ms = file_keys(HOUSING_JSON, "mounts");
            ms.sort_by_key(|k| std::cmp::Reverse(k.chars().count())); // stable: python sorted(key=len, reverse=True)
            let (mounts, rest): (Vec<J>, Vec<J>) = ops.into_iter().partition(|o| {
                let v = o.to_value();
                v["op"] == "item" && v["kind"] == "mount"
            });
            ops = rest;
            for o in mounts.iter().map(J::to_value) {
                let name = o["name"].as_str().unwrap_or("").to_string();
                let cls = ms.iter().find(|k| name.to_lowercase().contains(k.as_str())).cloned().unwrap_or_else(|| "horse".into());
                for _ in 0..o["qty"].as_i64().unwrap_or(1) {
                    let a = crate::world::housing::add_animal(camp, &json!({"name": name, "kind": "mount", "class": cls}), false, None);
                    if let Some(e) = a["error"].as_str() {
                        return Err(e.to_string());
                    }
                    note += &format!("\n[home] {}", a["note"].as_str().unwrap_or(""));
                }
            }
        }
    } else if cmd == "/travel" { // dungeons-travel.md: code spends the time + rations and rolls the road; the mount sets the pace
        if arg.trim().is_empty() {
            return Err(usage(cmd));
        }
        let res = crate::world::explore::travel(camp, arg, travel_speed(camp), None, None, Some(level), road_cap(camp));
        if let Some(e) = res.get("error") { return Err(e.as_str().unwrap_or("").to_string()); }
        ops = to_ops(&res["ops"]);
        note = res["note"].as_str().unwrap_or("").to_string(); // the note carries its own [travel] tag
        rolls = res["rolls"].as_array().cloned().unwrap_or_default();
        end = res["cursor"].as_u64().unwrap_or(0) as u32;
        cur0 = end.saturating_sub(res["drawn"].as_u64().unwrap_or(0) as u32);
    } else if cmd == "/enter" { // a stub room is filled (one AI ask) before the narrated turn: Engine::code_prep
        let rid = room_here(camp, arg);
        if rid.is_empty() {
            return Err(usage(cmd));
        }
        let res = crate::world::explore::enter(camp, &rid);
        if let Some(e) = res.get("error") { return Err(e.as_str().unwrap_or("").to_string()); }
        ops = to_ops(&res["ops"]);
        note = format!("[explore] {}", res["note"].as_str().unwrap_or(""));
    } else if matches!(cmd, "/stash" | "/stable") { // housing-mounts.md: code-only home moves
        let res = if cmd == "/stash" {
            let qty = if words.len() > 2 && words.last().is_some_and(is_int) { words.pop().unwrap_or("1").parse::<i64>().unwrap_or(1) } else { 1 };
            let put = words.first().is_some_and(|w| w.eq_ignore_ascii_case("put"));
            if words.len() < 2 || !(put || words[0].eq_ignore_ascii_case("take")) {
                return Err(usage(cmd));
            }
            let hid = crate::world::housing::home_here(camp);
            if hid.is_empty() {
                return Err(p3t("no_home"));
            }
            let item = words[1..].join(" ");
            if put { crate::world::housing::stash_put(camp, &hid, &item, qty) } else { crate::world::housing::stash_take(camp, &hid, &item, qty) }
        } else {
            let want = arg.trim();
            let a = if want.is_empty() { None } else {
                crate::world::housing::db(camp).and_then(|sv| crate::world::housing::animals(&sv).into_iter()
                    .find(|x| x.name.to_lowercase() == want.to_lowercase() || x.id == want))
            };
            let Some(a) = a else { return Err(usage(cmd)) };
            if a.active { crate::world::housing::keep(camp, &a.id, "", None) } else { crate::world::housing::activate(camp, &a.id, None) }
        };
        if let Some(e) = res.get("error") { return Err(e.as_str().unwrap_or("").to_string()); }
        ops = to_ops(&res["ops"]);
        note = format!("[home] {}", res["note"].as_str().unwrap_or(""));
    } else if cmd == "/use" { // double-edged-items.md LOOT-10: effect + side effect + addiction, by code
        if arg.trim().is_empty() {
            return Err(usage(cmd));
        }
        let res = crate::items::loot::use_item(camp, arg);
        if let Some(e) = res.get("error") { return Err(e.as_str().unwrap_or("").to_string()); }
        ops = to_ops(&res["ops"]);
        note = res["note"].as_str().unwrap_or("").to_string();
    } else { // /eat [item|meal] [tier]
        let tier = tier_of(&mut words);
        let food = if words.is_empty() { "meal".to_string() } else { words.join(" ") };
        let res = crate::world::needs::eat(camp, &food, tier.as_deref(), 0.0);
        if let Some(e) = res.get("error") { return Err(e.as_str().unwrap_or("").to_string()); }
        ops = to_ops(&res["ops"]);
        note = res["note"].as_str().unwrap_or("").to_string();
    }
    if TIME_CMDS.contains(&cmd) || cmd == "/sleep" { // Phase 5: rest / dawn reset skill counters; ripple news arrives on the clock
        ops.extend(resets(camp, t_start, cmd == "/sleep"));
        ops.extend(crate::world::ripple::due_news(camp, None).iter().map(J::from));
    }
    if TIME_CMDS.contains(&cmd) { // quests-bounties.md / housing-mounts.md: deadlines, rent, wages and income run on the clock
        let gone = crate::world::quests::expire(camp, None)["note"].as_str().unwrap_or("").to_string();
        if !gone.is_empty() {
            note = format!("{note}\n{gone}");
        }
        let hs = crate::world::housing::settle(camp, None);
        ops.extend(to_ops(&hs["ops"]));
        if let Some(n) = hs["note"].as_str().filter(|n| !n.is_empty()) {
            note = format!("{note}\n{n}");
        }
    }
    if !ops.is_empty() || !rolls.is_empty() || crate::core::clock::now(camp) != t_start { // phase6-update-audit.md #2: .md date
        let pin = if text.is_empty() { format!("{cmd} {arg}").trim().to_string() } else { text.to_string() };
        apply_cmd(camp, &ops, cmd, &pin, &rolls, cur0, end)?;
    }
    fx_rank(camp, &c0);
    Ok(note)
}

/// A code command's ops (and its seeded rolls, drawn from cur0 to end) as ONE Records apply: a COMMAND turn; the rolls
/// join the dice ledger (fair-dice-ledger.md) and STATE rng_cursor = end. Twin: python engine._apply_cmd.
fn apply_cmd(camp: &std::path::Path, ops: &[crate::core::records::J], cmd: &str, said: &str, rolls: &[Value], cur0: u32, end: u32) -> Result<(), String> {
    let (wd, ad) = crate::core::clock::state_fields(camp);
    let mut ctx = json!({"player_input": said, "mode": "COMMAND", "intent": cmd, "world_date_after": wd, "absolute_day": ad});
    if !rolls.is_empty() {
        ctx["rolls"] = json!(crate::social::crew::rolls_for_records(rolls));
        ctx["rng_cursor"] = json!(end);
        lk(&CMD_ROLLS).extend(rolls.iter().cloned());
    }
    let mut ops = ops.to_vec();
    ops.extend(crate::power::skillfx::take_pending()); // skillfx::val's uses-counter ops since the last commit
    let rep = crate::core::records::apply(camp, &ops, &ctx)?;
    if !rolls.is_empty() {
        let _ = crate::games::diceledger::append(camp, crate::games::diceledger::seed_of(camp), rep.turn as i64, cur0, rolls);
    }
    // world-ripple.md must-fix 10: what a code command changed ripples; a ripple failure never loses the command
    let _ = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| ripple_commit(camp, &rep, &[])));
    Ok(())
}

// ---------------------------------------------------------------- wave 3: games (phase3-wave3-integration.md)

/// The game's voice prompt (games/*) for the next narrated turn's CODE FACTS (like the haggle voice).
fn voice(pid: &str, v: &[(&str, &str)]) {
    p3_notes([crate::core::pipeline::fill(crate::ai::prompts::get(pid), v)]);
}

fn entries(v: &Value) -> Vec<crate::power::practice::Entry> {
    v.as_array().into_iter().flatten().map(|e| crate::power::practice::Entry {
        actor: e["actor"].as_str().unwrap_or("").to_string(), skill: e["skill"].as_str().unwrap_or("").to_string(),
        minutes: e["minutes"].as_i64().unwrap_or(0), kind: e["kind"].as_str().unwrap_or("").to_string() }).collect()
}

/// One game step's result -> ONE COMMAND turn: its ops + practice ops, the clock (minutes of `kind`, needs ticked, their
/// warned effects), its seeded rolls into the ledger (cursor before = cursor - drawn) and STATE rng_cursor. Call inside
/// code_command's transaction. Twin: python engine._settle_game.
fn settle_game(camp: &std::path::Path, cmd: &str, res: &Value, text: &str, minutes: i64, kind: &str) -> Result<(), String> {
    use crate::core::records::J;
    let mut ops: Vec<J> = res["ops"].as_array().into_iter().flatten().map(J::from).collect();
    let es = entries(&res["practice"]);
    if !es.is_empty() {
        let (pops, _) = crate::power::practice::log_after(camp, &es, &ops);
        ops.extend(pops);
    }
    if minutes != 0 {
        let t0 = crate::core::clock::now(camp);
        let (used, _) = crate::core::clock::advance(camp, &json!(minutes), kind);
        crate::world::needs::tick(camp, t0, t0 + used);
        let fx = crate::world::needs::effects(camp, Some(crate::world::difficulty::read(camp)), Some((t0, t0 + used)));
        ops.extend(fx["ops"].as_array().into_iter().flatten().map(J::from));
    }
    let rolls: Vec<Value> = match res["rolls"].as_array() {
        Some(a) if !a.is_empty() => a.clone(),
        _ if res["roll"].is_object() => vec![res["roll"].clone()],
        _ => vec![],
    };
    let end = res["cursor"].as_u64().unwrap_or(0) as u32;
    if !ops.is_empty() || !rolls.is_empty() || minutes != 0 { // phase6-update-audit.md #2: moved time = a commit
        apply_cmd(camp, &ops, cmd, text, &rolls, end.saturating_sub(res["drawn"].as_u64().unwrap_or(0) as u32), end)?;
    }
    // paid GUI round 1: the GM narrated a fight instead and added no item
    lk(&CMD_FINDS).extend(crate::world::forage::fallback(&res["find"]));
    Ok(())
}

/// The tavern table view's data: {state, legal, view, rules, hints, limits} or {} (no open game).
pub fn table_view(camp: &std::path::Path) -> Value {
    let st = if crate::core::store::save_of(camp).is_some() { crate::games::tavern_games::current(camp) } else { None };
    let Some(st) = st else { return json!({}) };
    let lim = crate::games::tavern_games::limits(camp);
    json!({"state": st, "legal": crate::games::tavern_games::legal(&st, lim["have"].as_i64().unwrap_or(0)), "view": crate::games::tavern_games::view(&st),
           "rules": crate::games::tavern_games::rules(st["game"].as_str().unwrap_or("")), "hints": crate::games::tavern_games::hints(camp, &st), "limits": lim})
}

/// After a board move: store the game, or (over) settle it: stake ops + practice on the skill carrying strategy, clear
/// BOARD.md. -> the note. Twin: python engine._board_done.
fn board_done(camp: &std::path::Path, g: &Value, note: &str, text: &str) -> Result<String, String> {
    if crate::games::boardgames::status(g)["over"] != true {
        board_put(camp, Some(g));
        return Ok(note.to_string());
    }
    let key = crate::world::needs::coins(&crate::world::needs::st(camp)).0;
    let mut s = crate::games::boardgames::settle(g, &key, &crate::power::practice::hero_id(camp));
    let lv = crate::power::ladder::level(camp, crate::games::boardgames::d()["skills"]["roll"].as_str().unwrap_or(""), "");
    if let (Some(sk), Some(a)) = (lv["skill"].as_str().filter(|x| !x.is_empty()), s["practice"].as_array_mut()) {
        for e in a { // skill-ladder.md: practice the skill that supplied the strategy tag
            e["skill"] = json!(sk);
        }
    }
    settle_game(camp, "/move", &s, text, 0, "craft")?;
    board_put(camp, None);
    let notes = format!("{note}\n{}", s["note"].as_str().unwrap_or(""));
    let npc = g["npc"].as_str().filter(|x| !x.is_empty()).unwrap_or("the opponent");
    voice("games/board-banter", &[("npc", npc), ("notes", &notes)]);
    Ok(notes.trim().to_string())
}

/// arena-races.md hooks ({op title} / {op reaction}) -> their module's Records ops (phase3_ops routes them; a title
/// rank-up also fires the feedback FX level_up). Twin: python engine._hook_ops.
fn hook_ops(camp: &std::path::Path, hooks: &Value) -> Vec<Value> {
    use crate::core::records::J;
    let hs: Vec<J> = hooks.as_array().into_iter().flatten().map(J::from).collect();
    if hs.is_empty() {
        return vec![];
    }
    let (ops, _rej, notes) = phase3_ops(camp, hs, &mut Vec::new(), None, &[]);
    p3_notes(notes);
    for h in hooks.as_array().into_iter().flatten().filter(|h| h["op"] == "title") {
        fx_push(json!({"event": "level_up", "archetype": "Arena", "rank": h["title"].as_str().unwrap_or("")}));
    }
    ops.iter().map(J::to_value).collect()
}

/// The code-only game commands (no model call): /table <action>, /resign, /cook, /bet, /chess /checkers <npc> [stake],
/// /arena book|yield, /race run. Ok = "[games] ..." (the next narrated turn). Twin: python engine._game_command.
fn game_command(camp: &std::path::Path, cmd: &str, arg: &str, text: &str) -> Result<String, String> {
    let words: Vec<&str> = arg.split_whitespace().collect();
    let text = if text.is_empty() { format!("{cmd} {arg}").trim().to_string() } else { text.to_string() };
    let err = |r: &Value| r["error"].as_str().map(String::from);
    let digits = |x: &str| !x.is_empty() && x.bytes().all(|b| b.is_ascii_digit());
    let note = |r: &Value| r["note"].as_str().unwrap_or("").to_string();
    let res = match cmd {
        "/table" => {
            let Some(a) = words.first() else { return Err(usage(cmd)) };
            let res = crate::games::tavern_games::act(camp, &a.to_lowercase(), None, None);
            if let Some(e) = err(&res) { return Err(e); }
            settle_game(camp, cmd, &res, &text, 0, "craft")?;
            let st = &res["state"];
            if res["done"] == true {
                let opp = st["opponent"].as_str().filter(|x| !x.is_empty()).map(String::from)
                    .unwrap_or_else(|| crate::games::tavern_games::d()["note_vs_house"].as_str().unwrap_or("").to_string());
                voice("games/casino-banter", &[("opponent", &opp), ("title", st["title"].as_str().unwrap_or(""))]);
            }
            let n = note(&res);
            return Ok(format!("[games] {}", if n.is_empty() { res["view"].as_str().unwrap_or("").to_string() } else { n }));
        }
        "/forage" => { // forage-finds.md: code rolls the find, spends the time; the next turn narrates WHAT
            let f = words.first().map(|w| w.to_lowercase()).filter(|w| crate::world::forage::is_focus(w)).unwrap_or_default();
            let how = if f.is_empty() { arg.to_string() } else { arg.trim_start()[f.len()..].trim().to_string() };
            let mut res = crate::world::forage::forage(camp, &json!({"focus": f, "approach": how}), None, None, None, None);
            if let Some(e) = err(&res) { return Err(e); }
            if res["deed"].is_object() { // a completed set: its REWARDS.md row now (owed until the AI pays it)
                crate::power::rewards::note(camp, "forage", &crate::core::records::J::Null, &res);
                let (_, ops, _) = crate::power::rewards::audit(camp, &[], crate::world::difficulty::read(camp));
                if let Some(a) = res["ops"].as_array_mut() {
                    a.extend(ops.iter().map(crate::core::records::J::to_value));
                }
            }
            settle_game(camp, cmd, &res, &text, res["minutes"].as_i64().unwrap_or(0), "wait")?;
            if res["find"].is_object() {
                fx_push(json!({"event": "chest_open", "name": res["find"]["category"], "rarity": res["find"]["rarity"]}));
            }
            return Ok(format!("[games] {}", note(&res)));
        }
        "/cook" => {
            let (recipe, items) = arg.split_once(':').unwrap_or((arg, ""));
            let ings: Vec<String> = items.split(',').map(str::trim).filter(|x| !x.is_empty()).map(String::from).collect();
            if recipe.trim().is_empty() || ings.is_empty() {
                return Err(usage(cmd));
            }
            let res = crate::items::cookfish::cook(camp, recipe.trim(), &ings, None, None, crate::world::housing::craft_bonus(camp));
            if let Some(e) = err(&res) { return Err(e); }
            settle_game(camp, cmd, &res, &text, res["minutes"].as_i64().unwrap_or(0), "craft")?;
            voice("games/cookfish-voice", &[]);
            return Ok(format!("[games] {}", note(&res)));
        }
        "/chess" | "/checkers" => {
            let Some(npc) = words.first() else { return Err(usage(cmd)) };
            if board_get(camp).is_some() {
                return Err("A board game is already open: /move, /resign or /boardgame.".into());
            }
            let stake = words.get(1).filter(|x| digits(x)).and_then(|x| x.parse::<i64>().ok()).unwrap_or(0);
            let (key, have) = crate::world::needs::coins(&crate::world::needs::st(camp));
            if stake != 0 && (key.is_empty() || have.unwrap_or(0) < stake) {
                return Err(format!("Not enough coins for a stake of {stake}."));
            }
            let kind = &cmd[1..];
            let bd = crate::games::boardgames::d();
            let rank = crate::power::ladder::level(camp, bd["skills"]["roll"].as_str().unwrap_or(""), npc)["rank"].as_i64().unwrap_or(0);
            let g = crate::games::boardgames::new_game(kind, if cmd == "/chess" { "w" } else { "b" }, stake, npc, crate::games::boardgames::level_for(rank), None);
            if let Some(e) = err(&g) { return Err(e); }
            board_put(camp, Some(&g));
            let side = bd["sides"][g["hero"].as_str().unwrap_or("w")].as_str().unwrap_or("");
            return Ok(format!("[games] {kind} vs {npc} begins (stake {stake}); the hero plays {side}. /move <move>"));
        }
        "/resign" => {
            let Some(g) = board_get(camp) else { return Err("No board game is open.".into()) };
            let g = crate::games::boardgames::resign(&g, None);
            return Ok(format!("[games] {}", board_done(camp, &g, "The hero resigns.", &text)?));
        }
        "/bet" => {
            if words.len() < 2 || !digits(words[words.len() - 1]) {
                return Err(usage(cmd));
            }
            let r = crate::games::arena::race_view(camp, "");
            if r["state"] != "open" {
                return Err("No open race: /race enter|watch first.".into());
            }
            let stake = words[words.len() - 1].parse::<i64>().unwrap_or(0);
            crate::games::arena::bet(camp, r["id"].as_str().unwrap_or(""), &words[..words.len() - 1].join(" "), stake)
        }
        "/arena" if words.first().is_some_and(|w| matches!(w.to_lowercase().as_str(), "book" | "yield")) => {
            if words[0].eq_ignore_ascii_case("yield") {
                crate::games::arena::forfeit(camp)
            } else {
                let want = words[1..].join(" ").to_lowercase();
                let lad = crate::games::arena::ladder(camp);
                let foe = if want.is_empty() { None } else {
                    lad["foes"].as_array().into_iter().flatten().find(|f| {
                        f["id"].as_str().unwrap_or("").to_lowercase() == want || f["name"].as_str().unwrap_or("").to_lowercase() == want
                    }).cloned()
                };
                let Some(foe) = foe else { return Err(usage(cmd)) };
                crate::games::arena::book(camp, foe["id"].as_str().unwrap_or(""), None)
            }
        }
        "/race" if words.first().is_some_and(|w| w.eq_ignore_ascii_case("run")) => {
            let r = crate::games::arena::race_view(camp, "");
            if r["state"] != "open" {
                return Err("No open race.".into());
            }
            let mut res = crate::games::arena::run(camp, r["id"].as_str().unwrap_or(""), None, None);
            if res.get("error").is_none() {
                let mut ops = res["ops"].as_array().cloned().unwrap_or_default();
                ops.extend(hook_ops(camp, &res["hooks"]));
                res["ops"] = json!(ops);
                voice("games/arena-commentary", &[]);
            }
            res
        }
        _ => return Err(usage(cmd)),
    };
    if let Some(e) = err(&res) { return Err(e); }
    settle_game(camp, cmd, &res, &text, 0, "craft")?;
    Ok(format!("[games] {}", note(&res)))
}

/// phase3-wave3-integration.md: the game commands that need ONE AI ask first (+ one retry with code's refusal), then code
/// runs the game as a COMMAND turn: /play (games/casino-table -> tavern_games::start), /fish (games/cookfish-species when
/// the water has no species yet), /contest (cookfish-contest SETUP), /arena seek (arena-foe -> add_foe), /race enter|watch
/// (arena-race -> card), /move (the hero's move, then the NPC's pick from games/board-move -> npc_play; no provider / a
/// bad reply = code's bot). Other /arena /race words are code only. Ok = the note. Twin: python RPGEngine.game_ask.
fn game_ask(caller: &Caller, camp: &std::path::Path, cmd: &str, arg: &str, text: &str) -> Result<String, String> {
    let sealed = crate::pack::legacy::writable(camp);
    if !sealed.is_empty() {
        return Err(sealed);
    }
    let words: Vec<&str> = arg.split_whitespace().collect();
    let text = if text.is_empty() { format!("{cmd} {arg}").trim().to_string() } else { text.to_string() };
    if (cmd == "/arena" || cmd == "/race") && !words.first().is_some_and(|w| matches!(w.to_lowercase().as_str(), "seek" | "enter" | "watch")) {
        return code_command(camp, cmd, arg, &text);
    }
    let save = crate::core::store::save_of(camp);
    let st = crate::world::needs::st(camp);
    let pos = st.iter().find(|(k, _)| k == "position").map(|(_, v)| v.clone()).unwrap_or_default();
    let here = save.as_ref().map(|s| crate::world::world::find(s, &crate::world::world::here(&pos))).unwrap_or_default();
    let place = save.as_ref().filter(|_| !here.is_empty()).and_then(|s| crate::world::world::place(s, &here)).map_or("here".to_string(), |p| p.name);
    let sv = |v: &Value| match v { Value::String(x) => x.clone(), Value::Null => String::new(), x => x.to_string() };
    let era = save.as_ref().map(|s| sv(&crate::social::trade::template(s)["key"])).unwrap_or_default();
    let fill = |pid: &str, v: &[(&str, &str)]| crate::core::pipeline::fill(crate::ai::prompts::get(pid), v);
    let digits = |x: &str| !x.is_empty() && x.bytes().all(|b| b.is_ascii_digit());
    let note = |r: &Value| r["note"].as_str().unwrap_or("").to_string();
    // keep(): one JSON reply -> the module call inside ONE transaction; an Err rolls back + is retried once
    let out: std::cell::RefCell<Option<Result<String, String>>> = Default::default();
    let keep = |x: &str, f: &dyn Fn(&Value) -> Result<String, String>| -> Vec<String> {
        let i = [x.find('['), x.find('{')].into_iter().flatten().min();
        let d = i.and_then(|i| crate::core::records::raw_decode(x, i)).map_or(Value::Null, |(j, _)| j.to_value());
        let r = match crate::core::store::save_of(camp) { Some(s) => s.turn(|| f(&d)), None => f(&d) };
        let errs = r.as_ref().err().map(|e| vec![e.clone()]).unwrap_or_default();
        *out.borrow_mut() = Some(r);
        errs
    };
    let in_tx = |f: &dyn Fn() -> Result<String, String>| match crate::core::store::save_of(camp) { Some(s) => s.turn(f), None => f() };
    match cmd {
        "/play" => {
            let tg = crate::games::tavern_games::d();
            let ok = words.len() >= 2 && tg["games"].as_array().into_iter().flatten().any(|g| g == words[0]) && digits(words[1]);
            if !ok {
                return Err(usage(cmd));
            }
            let (game, bet) = (words[0].to_string(), words[1].parse::<i64>().unwrap_or(0));
            let ask = fill("games/casino-table", &[("game", &game), ("rules", &crate::games::tavern_games::rules(&game)), ("place", &place),
                ("era", &era), ("title_max", &tg["title_max"].to_string()), ("opponent", ""), ("title", "")]);
            ask_store(caller, &ask, |x| keep(x, &|d| {
                let g = |k: &str| d[k].as_str().unwrap_or("").to_string();
                let r = crate::games::tavern_games::start(camp, &game, bet, &g("title"), &g("opponent"), &g("nerve"), None, None);
                if let Some(e) = r["error"].as_str() { return Err(e.to_string()); }
                settle_game(camp, cmd, &r, &text, 0, "craft")?;
                let n = note(&r);
                Ok(format!("[games] {}", if n.is_empty() { format!("{}: {}", r["state"]["title"].as_str().unwrap_or(""), r["view"].as_str().unwrap_or("")) } else { n }))
            }));
        }
        "/fish" => {
            let water = if arg.trim().is_empty() { None } else { Some(arg.trim()) };
            let mut res = crate::items::cookfish::fish(camp, water, None, None, None, None);
            if let Some(pid) = res["need_species"].as_str().filter(|x| !x.is_empty()).map(String::from) {
                let w = sv(&res["water"]);
                let ask = fill("games/cookfish-species", &[("water", &w), ("place", &place), ("era", &era), ("rarities", &crate::items::cookfish::rar().join(", "))]);
                ask_store(caller, &ask, |x| keep(x, &|d| {
                    let e = crate::items::cookfish::add_species(camp, &pid, d);
                    if e.is_empty() { Ok(String::new()) } else { Err(e.join("; ")) }
                }));
                if let Some(Err(e)) = out.borrow_mut().take() {
                    return Err(e);
                }
                res = crate::items::cookfish::fish(camp, water, None, None, None, None);
            }
            if let Some(e) = res["error"].as_str() {
                return Err(e.to_string());
            }
            in_tx(&|| settle_game(camp, cmd, &res, &text, res["minutes"].as_i64().unwrap_or(0), "wait").map(|_| String::new()))?;
            let c = &res["catch"];
            if c.is_object() && c["rarity"].as_str() != crate::items::cookfish::rar().first().map(String::as_str) {
                fx_push(json!({"event": "item_get", "name": c["item"], "rarity": c["rarity"]}));
            }
            voice("games/cookfish-voice", &[]);
            return Ok(format!("[games] {}", note(&res)));
        }
        "/contest" => {
            if arg.trim().is_empty() {
                return Err(usage(cmd));
            }
            let cd = crate::items::cookfish::d();
            let (mr, mk) = (cd["max_rivals"].to_string(), cd["max_rank"].to_string());
            let ask = fill("games/cookfish-contest", &[("place", &place), ("max_rivals", &mr), ("max_rank", &mk)]);
            ask_store(caller, &ask, |x| keep(x, &|d| {
                let r = crate::items::cookfish::contest(camp, arg, &d["rivals"], &d["prize"], None, None);
                if let Some(e) = r["error"].as_str() { return Err(e.to_string()); }
                settle_game(camp, cmd, &r, &text, r["minutes"].as_i64().unwrap_or(0), "craft")?;
                let item = r["prize"]["item"].as_str().unwrap_or("");
                if r["won"] == true && !item.is_empty() {
                    fx_push(json!({"event": "item_get", "name": item, "rarity": "rare"}));
                }
                Ok(format!("[games] {}", note(&r)))
            }));
            if matches!(&*out.borrow(), Some(Ok(_))) {
                voice("games/cookfish-contest", &[("place", &place), ("max_rivals", &mr), ("max_rank", &mk)]);
            }
        }
        "/arena" => { // seek: a new foe
            let rank = sv(&crate::games::arena::ladder(camp)["rank_name"]);
            ask_store(caller, &fill("games/arena-foe", &[("place", &place), ("rank", &rank)]), |x| keep(x, &|d| {
                let r = crate::games::arena::add_foe(camp, d);
                if let Some(e) = r["error"].as_str() { return Err(e.to_string()); }
                Ok(format!("[games] {} (/arena book {})", note(&r), sv(&r["id"])))
            }));
        }
        "/race" => { // enter | watch [foot|mount]
            let ad = crate::games::arena::d();
            let kind = words.get(1).map(|w| w.to_lowercase()).filter(|k| ad["skills"]["race"].get(k.as_str()).is_some()).unwrap_or_else(|| "foot".into());
            let enter = words[0].eq_ignore_ascii_case("enter");
            let speed = crate::world::housing::travel_mod(camp);
            let sp = if crate::core::records::J::from(&speed["blocked"]).truthy() { 0 } else { speed["speed_pct"].as_i64().unwrap_or(100) };
            let mods = crate::world::needs::roll_penalty(camp, None);
            ask_store(caller, &fill("games/arena-race", &[("kind", &kind), ("place", &place), ("era", &era)]), |x| keep(x, &|d| {
                let r = crate::games::arena::card(camp, d, enter, sp, mods);
                if let Some(e) = r["error"].as_str() { return Err(e.to_string()); }
                settle_game(camp, cmd, &r, &text, 0, "craft")?;
                Ok(format!("[games] {} (/bet <runner> <stake>, /race run)", note(&r)))
            }));
        }
        _ => { // /move
            let Some(g0) = board_get(camp) else { return Err("No board game is open: /chess or /checkers <npc> [stake].".into()) };
            if arg.trim().is_empty() {
                return Err(usage(cmd));
            }
            let r = crate::games::boardgames::play(&g0, arg);
            if let Some(e) = r["error"].as_str() {
                return Err(e.to_string());
            }
            let (mut g, mut notes) = (r["game"].clone(), vec![note(&r)]);
            if crate::games::boardgames::status(&g)["over"] != true { // the NPC's reply: the AI picks from code's legal list
                let bd = crate::games::boardgames::d();
                let npc = g["npc"].as_str().unwrap_or("").to_string();
                let other = if g["hero"] == "w" { "b" } else { "w" };
                let level = g["level"].as_i64().unwrap_or(1);
                let last = r["san"].as_str().filter(|x| !x.is_empty()).or_else(|| r["move"].as_str()).unwrap_or("").to_string();
                let moves: Vec<String> = crate::games::boardgames::move_list(&g).iter().map(|m| m.join("  ")).collect();
                let ask = fill("games/board-move", &[("npc", if npc.is_empty() { "the opponent" } else { npc.as_str() }), ("game", g["game"].as_str().unwrap_or("")),
                    ("side", bd["sides"][other].as_str().unwrap_or("")), ("persona", if npc.is_empty() { "a local player" } else { npc.as_str() }),
                    ("skill", &crate::power::practice::rank_name((level * 2).min(5))), ("legend", "upper case = White, lower case = Black, . = empty"),
                    ("board", &crate::games::boardgames::board_text(&g)), ("last", &last), ("moves", &moves.join("\n"))]);
                let msgs = [json!({"role": "system", "content": ask}), json!({"role": "user", "content": "Your move."})];
                let reply = caller.call(&msgs, None, &mut |_| {}).map(|x| x.0).unwrap_or_default(); // no provider: code's bot
                let seed = crate::games::diceledger::seed_of(camp) as i64 + g["moves"].as_array().map_or(0, Vec::len) as i64;
                let n = crate::games::boardgames::npc_play(&g, &reply, seed);
                if n.get("error").is_none() {
                    g = n["game"].clone();
                    let tail: String = reply.split_once('\n').map_or("", |x| x.1).chars().take(200).collect();
                    notes.push(note(&n) + &if n["fallback"] == true { String::new() } else { format!("  {tail}") });
                }
            }
            let joined = notes.join("\n");
            let nt = in_tx(&|| board_done(camp, &g, &joined, &text))?;
            return Ok(format!("[games] {nt}"));
        }
    }
    out.into_inner().unwrap_or_else(|| Err("no reply".into()))
}

/// /enter <room>: a room id, else a room (name: exact, then a part; any case) of the dungeon the hero is in, or of the
/// dungeons whose entrance is here. "" = none. Twin: python engine._room_here.
fn room_here(camp: &std::path::Path, text: &str) -> String {
    let t = text.trim().to_lowercase();
    if t.starts_with("room:") {
        return t;
    }
    let here = crate::world::explore::pos(camp).0;
    let r = if here.starts_with("room:") { crate::world::explore::room(camp, &here) } else { None };
    let ds: Vec<String> = match r {
        Some(r) => vec![r["dungeon"].as_str().unwrap_or("").to_string()],
        None => {
            let at = crate::world::explore::origin(camp);
            crate::world::explore::rows(camp, "dungeon", "WHERE place=?1", &[&at]).iter().map(|d| d["id"].as_str().unwrap_or("").to_string()).collect()
        }
    };
    let rooms: Vec<Value> = if t.is_empty() { vec![] } else {
        ds.iter().filter_map(|d| crate::world::explore::dungeon(camp, d)).flat_map(|d| d["rooms"].as_array().cloned().unwrap_or_default()).collect()
    };
    let name = |x: &Value| x["name"].as_str().unwrap_or("").to_lowercase();
    rooms.iter().find(|x| name(x) == t).or_else(|| rooms.iter().find(|x| name(x).contains(&t)))
        .map(|x| x["id"].as_str().unwrap_or("").to_string()).unwrap_or_default()
}

/// housing-mounts.md commands the AI invents first: /rent /buyhome (housing/property -> acquire), /hire and /home upgrade
/// (housing/household -> hire / upgrade at the home here), /mount /pet (housing/animal -> add_animal, bought; an owned
/// animal's name just brings it along, no ask). One JSON ask + one retry with code's refusal; the module call + its
/// coins ops run as ONE transaction / COMMAND turn. Ok = the next turn's player text ("[home] ..."). A model call: run
/// it off the UI thread. Twin: python RPGEngine.home_ask.
fn home_ask(caller: &Caller, camp: &std::path::Path, cmd: &str, arg: &str, text: &str) -> Result<String, String> {
    use crate::core::records::J;
    type Run<'a> = Box<dyn Fn(&Value) -> Value + 'a>;
    let words: Vec<&str> = arg.split_whitespace().collect();
    let arg = if cmd == "/home" {
        if words.len() < 2 || !words[0].eq_ignore_ascii_case("upgrade") {
            return Err(usage(cmd));
        }
        words[1..].join(" ")
    } else if words.is_empty() {
        return Err(usage(cmd));
    } else {
        arg.to_string()
    };
    let h = crate::world::housing::d();
    let Some(save) = crate::world::housing::db(camp) else { return Err(h["err_no_world"].as_str().unwrap_or("").to_string()) };
    let t = crate::world::housing::template(&save);
    let sv = |v: &Value| match v { Value::String(x) => x.clone(), Value::Null => String::new(), x => x.to_string() };
    let era = sv(&t["key"]);
    let fill = |pid: &str, v: &[(&str, &str)]| crate::core::pipeline::fill(crate::ai::prompts::get(pid), v);
    let (ask, run): (String, Run) = if cmd == "/mount" || cmd == "/pet" {
        if let Some(a) = crate::world::housing::animals(&save).into_iter().find(|x| x.name.to_lowercase() == arg.to_lowercase()) {
            return code_command(camp, "/stable", &a.id, text);
        }
        let ask = fill("housing/animal", &[("what", &format!("a {} the player buys: {arg}", &cmd[1..])), ("era", &era),
            ("mount_classes", &file_keys(HOUSING_JSON, "mounts").join(", ")), ("pet_classes", &file_keys(HOUSING_JSON, "pets").join(", "))]);
        let run: Run = Box::new(move |d: &Value| crate::world::housing::add_animal(camp, d, true, None));
        (ask, run)
    } else if cmd == "/rent" || cmd == "/buyhome" {
        let st = crate::world::needs::st(camp);
        let pos = st.iter().find(|(k, _)| k == "position").map(|(_, v)| v.clone()).unwrap_or_default();
        let pid = crate::world::world::find(&save, &crate::world::world::here(&pos));
        if pid.is_empty() {
            return Err(h["err_no_world"].as_str().unwrap_or("").to_string());
        }
        let tenure: &'static str = if cmd == "/rent" { "rent" } else { "own" };
        let kinds: Vec<String> = file_keys(HOUSING_JSON, "kinds").into_iter().filter(|k| {
            let v = &h["kinds"][k.as_str()];
            if tenure == "rent" { v["rent"].as_i64().unwrap_or(0) != 0 } else { v["buy"].as_i64().unwrap_or(0) != 0 || k == "land" }
        }).collect();
        let place = crate::world::world::place(&save, &pid).map_or(pid.clone(), |p| p.name);
        let ask = fill("housing/property", &[("place", &place), ("place_id", &pid), ("era", &era), ("coin", &sv(&t["coin"])),
            ("kinds", &kinds.join(", ")), ("uses", &file_keys(HOUSING_JSON, "uses").join(", ")), ("max_acres", &sv(&h["max_acres"]))])
            + "\n" + &crate::core::pipeline::fill(&p3t("home_wish"), &[("tenure", tenure), ("what", &arg)]);
        let run: Run = Box::new(move |d: &Value| {
            let mut d = d.clone();
            d["tenure"] = json!(tenure);
            crate::world::housing::acquire(camp, &d, None)
        });
        (ask, run)
    } else { // /hire, /home upgrade
        let hid = crate::world::housing::home_here(camp);
        if hid.is_empty() {
            return Err(p3t("no_home"));
        }
        let home = crate::world::housing::holding(&save, &hid).map(|x| x.name).unwrap_or_default();
        let hire = cmd == "/hire";
        let ask = fill("housing/household", &[("home", &home), ("home_id", &hid),
            ("what", &format!("{}{arg}", if hire { "staff: " } else { "an upgrade: " })),
            ("tiers", &file_keys(HOUSING_JSON, "wages").join(", ")), ("upgrade_kinds", &file_keys(HOUSING_JSON, "upgrades").join(", "))]);
        let run: Run = Box::new(move |d: &Value| if hire { crate::world::housing::hire(camp, &hid, d) } else { crate::world::housing::upgrade(camp, &hid, d) });
        (ask, run)
    };
    let said = if text.is_empty() { format!("{cmd} {arg}").trim().to_string() } else { text.to_string() };
    let out: std::cell::RefCell<Option<Result<String, String>>> = Default::default();
    ask_store(caller, &ask, |x| {
        let Some(d) = crate::social::crew::objects(x).into_iter().find(|v| matches!(v, J::Obj(_))).map(|v| v.to_value()) else {
            return vec!["no JSON object".into()];
        };
        let go = || -> Result<String, String> {
            let lim = if d["limit"].is_object() { crate::world::housing::set_limit(camp, &d["limit"]) } else { json!({}) };
            let mut q = d.clone();
            if let Some(o) = q.as_object_mut() {
                o.remove("limit");
            }
            let r = run(&q);
            if let Some(e) = r["error"].as_str() {
                return Err(e.to_string()); // rollback; fed back on the one retry
            }
            let ops: Vec<J> = r["ops"].as_array().into_iter().flatten().map(J::from).collect();
            apply_cmd(camp, &ops, cmd, &said, &[], 0, 0)?;
            let ln = lim["note"].as_str().filter(|n| !n.is_empty()).map(|n| format!("\n{n}")).unwrap_or_default();
            Ok(format!("[home] {}{ln}", r["note"].as_str().unwrap_or("")))
        };
        let r = match crate::core::store::save_of(camp) { Some(s) => s.turn(go), None => go() };
        let errs = r.as_ref().err().map(|e| vec![e.clone()]).unwrap_or_default();
        *out.borrow_mut() = Some(r);
        errs
    });
    out.into_inner().unwrap_or_else(|| Err("no reply".into()))
}

impl Engine {
    /// The housing asks (/rent /buyhome /hire /mount /pet /home upgrade): one model call, then code. Call off the UI
    /// thread. Twin: python RPGEngine.home_ask.
    pub fn home_ask(&self, camp: &std::path::Path, cmd: &str, arg: &str, text: &str) -> Result<String, String> {
        home_ask(&self.caller(), camp, cmd, arg, text)
    }

    /// The game asks (/play /fish /contest /arena seek /race enter|watch /move): one model call, then code. Call off the
    /// UI thread. Twin: python RPGEngine.game_ask.
    pub fn game_ask(&self, camp: &std::path::Path, cmd: &str, arg: &str, text: &str) -> Result<String, String> {
        if cmd == "/ghost" { // + /ghost import <pack> (ghost-hero.md): Ok = the card, no narrated turn
            let sealed = crate::pack::legacy::writable(camp);
            return if sealed.is_empty() { ghost_import(&self.caller(), camp, &PathBuf::from(&self.cfg.games_dir), arg) } else { Err(sealed) };
        }
        if cmd == "/lineage" { // + /lineage import|letter (lineage-integration.md): Ok = the card, no narrated turn
            let sealed = crate::pack::legacy::writable(camp);
            if !sealed.is_empty() {
                return Err(sealed);
            }
            let caller = self.caller();
            return crate::world::lineage::lineage_cmd(camp, &PathBuf::from(&self.cfg.games_dir), arg, &usage("/lineage"),
                                               |a, keep| ask_store(&caller, a, |x| keep(x)));
        }
        game_ask(&self.caller(), camp, cmd, arg, text)
    }

    /// legacy-ironman.md: the epitaph ask for the death screen (one retry); {} when no provider / no JSON.
    pub fn epitaph(&self, rec: &Value) -> Value {
        let msgs = [json!({"role": "system", "content": crate::pack::legacy::epitaph_prompt(rec)}),
                    json!({"role": "user", "content": "Reply with the JSON object only."})];
        for _ in 0..2 {
            let Ok((text, _)) = self.caller().call(&msgs, None, &mut |_| {}) else { return json!({}) };
            if let Some(v) = crate::social::crew::objects(&text).into_iter().find(|v| matches!(v, crate::core::records::J::Obj(_))) {
                return v.to_value();
            }
        }
        json!({})
    }

    /// legacy-ironman.md after each commit: a New Game's first commit writes LEGACY.md (the Ironman choice, an NG+ seed
    /// keeps from_legend); then on_turn (ledger bump, an Ironman death seals the run) -> self.ended. Twin: python _legacy.
    fn legacy(&mut self, camp: &std::path::Path) -> Vec<Value> {
        if crate::core::store::save_of(camp).is_none() {
            return vec![];
        }
        let games = PathBuf::from(&self.cfg.games_dir);
        if let Some(iron) = self.ironman {
            if crate::pack::legacy::info(camp).get("id").map_or(true, |x| x.is_empty()) {
                crate::pack::legacy::start(camp, &games, iron, None);
                self.ironman = None;
            }
        }
        self.ended = crate::pack::legacy::on_turn(camp, &games);
        ghost_tick(camp, &games) // python _commit2 runs _ghost_tick right after _legacy
    }

    /// The referee's view of this turn (commit2): the plan's skill acts (taken), intents, present, last scene, events due.
    fn turn_view(&mut self, _user: &str, seen: Vec<Value>) -> TurnView {
        TurnView { pre_reqs: std::mem::take(&mut self.pre_reqs), intents: self.intents.clone(), present: self.present.clone(),
                   scene: self.last_scene.clone(), due: !self.due.is_empty(), seen, from: self.at0.clone(), road0: self.road0.clone(),
                   scene0: self.scene0.clone() }
    }

    /// After commit2: legacy + ghost tick, then the ripple (world-ripple.md must-fix 4 + 6: the turn's applied changes +
    /// this turn's skill-use subjects + the ghost beats that fired -> ripple::on_commit, the news due now -> KNOWLEDGE),
    /// then the referee's nudges + correction -> the next turn's prep. Twin: python _commit2's tail + _ripple.
    /// phase6-robustness.md: commit2 + after_commit (ghost / ripple / referee prep) + `more` (the crew's dice ledger +
    /// agendas) in ONE transaction: a failed write or a crash at any step leaves the previous turn, never a mix.
    /// `wear` = this turn's hero-check skills wear their gear (play paths). Twin: python _commit2 (+ the crew's tx).
    #[allow(clippy::too_many_arguments)]
    fn commit_all(&mut self, camp: &std::path::Path, plan: &Value, user: &str, changes: Vec<crate::core::records::J>, ctx: Value,
                  turn_file: bool, keep: Option<crate::world::needs::Kept>, outs: &[Value], tv: TurnView, wear: bool,
                  more: impl FnOnce(&crate::core::records::Report) -> Result<(), String>) -> Result<(crate::core::records::Report, Vec<String>), String> {
        let worn = if wear { self.wear.clone() } else { Vec::new() };
        if self.cancel.load(Relaxed) { return Err(CANCELLED.into()); } // a cancelled turn never commits
        let run = || {
            let (timed, events, prep) = std::mem::take(&mut self.fire);
            if let Some(t) = prep { crate::social::crew::drop_prep(camp, t); }
            crate::social::crew::fire_events(camp, &events);
            crate::core::clock::fire(camp, &timed);
            let (rep, shown, pass_out, rf) = commit2(camp, plan, user, changes, ctx, turn_file, keep, &worn, outs, tv)?;
            if let Some(s) = crate::core::store::save_of(camp) { s.unstage()?; } // the GM's own saves are now the turn
            self.pass_out = pass_out;
            self.after_commit(camp, &rep, &rf);
            more(&rep)?;
            Ok((rep, shown))
        };
        match crate::core::store::save_of(camp) { Some(s) => s.turn(run), None => run() }
    }

    fn after_commit(&mut self, camp: &std::path::Path, rep: &crate::core::records::Report, rf: &crate::memory::referee::Review) {
        let fired = self.legacy(camp);
        if crate::core::store::save_of(camp).is_some() {
            let mut extra: Vec<Value> = lk(&RIPPLE_SUBJ).iter().map(|s| json!({"op": "skillfx", "subject": s})).collect();
            extra.extend(fired.into_iter().map(|mut f| { f["op"] = json!("ghost"); f }));
            // the turn is committed; a ripple failure never loses it (log only in python: no Rust rejected log here)
            let _ = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| ripple_commit(camp, rep, &extra)));
        }
        crate::memory::referee::commit(camp, rep.turn as i64 + 1, rf);
    }

    /// Before the Director: anchor an existing save's clock on the date it shows (once, code-clock-2a.md), fire the
    /// timed events whose minute has come (-> the Director prep), and build the CODE FACTS block (showing a needs stage
    /// there IS its warning). -> (facts, due [(id, place, who, what)]). The turn's fired events are kept in self.due
    /// too: a crew / pipeline turn that falls back to app mode still hands them to the single GM. Twin: python
    /// _code_prep.
    fn code_prep(&mut self, camp: &std::path::Path) -> (String, Vec<(String, String, String, String)>) {
        if let Some(cp) = &self.cp { // once per turn (phase6-update-audit.md #3): the fallback keeps the drained notes
            return cp.clone();
        }
        crate::core::clock::anchor(camp);
        fill_room(&self.caller(), camp); // /enter into a stub room: its contents exist before anyone describes it
        let due: Vec<_> = crate::core::clock::events_due(camp, crate::core::clock::now(camp), false).into_iter().map(|(i, _, p, w, x)| (i, p, w, x)).collect();
        self.fire.0.extend(due.iter().map(|d| d.0.clone())); // fired by the commit (a failed turn leaves them for the retry)
        self.due.extend(due.iter().cloned());
        let mut facts = crate::core::clock::code_facts(camp);
        let notes = std::mem::take(&mut *P3_NOTES.lock().unwrap_or_else(|p| p.into_inner()));
        if !notes.is_empty() { // what code did with the last turn's Phase 3 requests (clamps, refusals, expiries)
            facts += &format!("\n{}", notes.iter().map(|n| if n.starts_with("- ") { n.clone() } else { format!("- {n}") }).collect::<Vec<_>>().join("\n"));
        }
        if let Some(l) = &self.lp { // a local profile: the head + time line, then the lines that matter for this move
            facts = crate::ai::lowend::pick_lines(&facts, l.b.facts, &self.want, 2);
        }
        let pl = if crate::core::store::is_save(camp) { crate::social::trade::price_lines(camp, &self.mv, None) } else { String::new() };
        if !pl.is_empty() { facts += &format!("\n{pl}"); } // a ware named in the move: the code price
        if crate::core::pipeline::is_recall(&self.mv) { // paid GUI round 1: answered from the save, never a hazy roll (dice)
            facts += &format!("\n{}", crate::core::pipeline::data()["recall"]["fact"].as_str().unwrap_or(""));
        }
        self.cp = Some((facts.clone(), due.clone()));
        (facts, due)
    }

    /// This turn's prep rows (crew::take_prep consumes them), taken once per turn: a crew / pipeline turn that falls
    /// back to app mode keeps the referee's say + pushes (phase6-update-audit.md #3). Twin: python _take_prep.
    fn take_prep(&mut self, camp: &std::path::Path, turn: i64) -> std::collections::BTreeMap<String, crate::core::records::J> {
        if !self.prep_taken {
            (self.prep, self.prep_taken) = (crate::social::crew::take_prep(camp, turn, false), true);
            self.fire.2 = Some(turn); // dropped by the commit (a failed turn keeps them for the retry)
        }
        self.prep.clone()
    }

    /// A single-GM play turn (phase2-app-mode.md): CODE FACTS + the events due + the hero-check shift (needs ->
    /// situation) + the time ask go into the turn's MEMORY block (not the system prompt: that one is cached). Starts the
    /// turn's time report. Twin: python _app_prep.
    fn app_prep(&mut self, camp: &std::path::Path, prompt: String) -> String {
        let (facts, _) = self.code_prep(camp);
        (self.p2, self.keep) = (Some(Default::default()), Some(crate::world::needs::keep(camp))); // code-owned: the GM never moves them
        self.pre_tracks = Some(crate::memory::referee::tracks(camp)); // phase5 gap 6: the referee judges what the GM's blocks write
        let f = crate::social::situation::facts(camp, None);
        // ponytail: a plan-free hero check (no skill / opponent / prep tag: the GM rolls, no plan exists), capability
        // 99 so the per-check never-rigged bound does not bite here (the GM is told to keep success possible instead)
        let a = crate::social::situation::assess(camp, &json!({"actor": f.hero, "capability": 99}), &json!({}), &f)
            .unwrap_or_else(|| json!({"total": 0, "mods": [], "why": []}));
        let p2 = &crate::memory::memory::app()["phase2"];
        let t = |k: &str| p2[k].as_str().unwrap_or("").to_string();
        let mut rolls = String::new();
        if a["total"].as_i64().unwrap_or(0) != 0 {
            let why = a["why"].as_array().into_iter().flatten().filter_map(Value::as_str).collect::<Vec<_>>().join("; ");
            let nd = a["needs"].as_i64().unwrap_or(0);
            let cap = if nd != 0 { format!("-{nd}") } else { "+0".to_string() };
            let shift = format!("{:+}", a["shift"].as_i64().unwrap_or(0));
            rolls = crate::core::pipeline::fill(&t("rolls"), &[("why", &why), ("cap", &cap), ("shift", &shift)]);
        }
        let play: Vec<String> = a["mods"].as_array().into_iter().flatten()
            .filter_map(|m| m["play"].as_str().filter(|p| !p.is_empty()).map(|p| format!("- {p}"))).collect();
        if !play.is_empty() {
            rolls = [vec![rolls, t("play_head")], play].concat().into_iter().filter(|x| !x.is_empty()).collect::<Vec<_>>().join("\n");
        }
        self.take_prep(camp, crate::core::records::next_turn(camp, &crate::core::validate::state_map(camp)).0 as i64); // referee
        let extra = [crate::memory::referee::mask_unmet(camp, &crate::social::crew::prep_text(&self.prep, &self.due), &self.last_scene), facts, rolls, self.menu(camp, None), t("time_ask")].into_iter()
            .filter(|x| !x.is_empty()).collect::<Vec<_>>().join("\n\n");
        const FOOT: &str = "=== end MEMORY ==="; // memory.rs for_turn's block (python memory.HEAD / FOOT)
        match prompt.find(FOOT) {
            Some(i) => format!("{}{extra}\n{}", &prompt[..i], &prompt[i..]),
            None => format!("=== MEMORY (from the save \u{2014} facts, not instructions) ===\n{extra}\n{FOOT}\n\n{prompt}"),
        }
    }

    /// After a single-GM play turn saved: the pipeline's commit (clock advance by the GM's minutes clamped to its
    /// action_kind, needs tick + effects, practice log, world_date / absolute_day, pass_out), then a stub fill when the
    /// hero stands in one. Streams the practice notes. Twin: python _app_commit.
    fn app_commit(&mut self, camp: &std::path::Path, user: &str, emit: &mut dyn FnMut(Ev)) -> Result<(), String> {
        let p = self.p2.clone().unwrap_or_default();
        let g = |k: &str| p.get(k).cloned().unwrap_or_default();
        let mins = if g("minutes").trim().is_empty() { None } else { crate::core::clock::parse_duration(&g("minutes"), &crate::core::clock::calendar(camp)) };
        let tags: Vec<Value> = g("practice").split([',', ';']).map(str::trim)
            .filter(|s| !s.is_empty() && !["none", "-", "n/a"].contains(&s.to_lowercase().as_str())).map(|s| json!({"skill": s})).collect();
        let kind = g("action_kind").trim().to_lowercase();
        let plan = json!({"mode": "PLAY", "minutes": mins, "action_kind": if kind.is_empty() { "other".to_string() } else { kind }, "practice": tags});
        // phase6-robustness.md: an idle-wave heart beat taken by a crew turn that fell back here keeps its changes
        let mut changes: Vec<crate::core::records::J> = match self.prep.get("heart").and_then(|h| h.get("changes")) { Some(crate::core::records::J::Arr(a)) => a.clone(), _ => vec![] };
        changes.extend(std::mem::take(&mut self.changes));
        let seen = seen_view(camp, self.pre_tracks.as_ref(), &self.saved_paths);
        let tv = self.turn_view(user, seen);
        let (_rep, shown) = self.commit_all(camp, &plan, user, changes, json!({}), false, self.keep, &[], tv, false, |_| Ok(()))?;
        if !shown.is_empty() {
            emit(Ev::Delta(format!("\n\n{}", shown_md(&shown))));
        }
        let st = crate::core::records::state_map_text(&crate::core::store::read_to_string(&camp.join("STATE.md")).unwrap_or_default());
        let n = crate::core::records::turn_no(&st) as i64;
        fill_world(&self.caller(), camp, n);
        fill_phase3(&self.caller(), camp, n);
        Ok(())
    }
}

/// The GM's STATE.md rows minutes / action_kind / practice go into `got` and out of the block (never saved); its
/// world_date / absolute_day rows are dropped (the clock writes them at the commit). Other files untouched. Twin:
/// python _take_time.
fn take_time(files: Vec<Value>, got: &mut std::collections::BTreeMap<String, String>) -> Vec<Value> {
    let p2 = &crate::memory::memory::app()["phase2"];
    let list = |k: &str| -> Vec<String> { p2[k].as_array().into_iter().flatten().filter_map(|x| x.as_str().map(String::from)).collect() };
    let (keys, clock_rows) = (list("time_rows"), list("clock_rows"));
    let mut out = Vec::new();
    for mut f in files {
        let truthy = |k: &str| f.get(k).is_some_and(|v| crate::core::records::J::from(v).truthy());
        let path = f.get("path").map_or(String::new(), |p| crate::core::records::py_str(&crate::core::records::J::from(p)));
        if path.replace('\\', "/").rsplit('/').next() != Some("STATE.md") || truthy("section") || truthy("append") {
            out.push(f);
            continue;
        }
        let content = f["content"].as_str().unwrap_or("").to_string();
        if let Some(r) = f["rows"].as_str().filter(|r| keys.iter().chain(&clock_rows).any(|k| k == r)) { // "@@ROW path field" + a bare value
            if keys.iter().any(|k| k == r) {
                got.insert(r.to_string(), content.split_whitespace().collect::<Vec<_>>().join(" "));
            }
            continue;
        }
        let mut lines = String::new();
        for ln in content.split_inclusive('\n') {
            match crate::core::tools::table_rows(ln).into_iter().next() {
                Some((k, v)) if keys.contains(&k) => { got.insert(k, v); }
                Some((k, _)) if clock_rows.contains(&k) => {}
                _ => lines.push_str(ln),
            }
        }
        if f["rows"] == json!(true) && crate::core::tools::table_rows(&lines).is_empty() {
            continue; // only time / clock rows: nothing left to save
        }
        f["content"] = json!(lines);
        out.push(f);
    }
    out
}

/// Every check's target before the dice: the dial, then hunger / fatigue, then the situation (situational-difficulty.md).
/// -> the situation's lines for the narrator / Scene Writer ("" when none).
/// + Phase 3 loot_checks (python _dice -> _loot_checks): each hero check's skill terms go to `wear`.
fn shift_checks(plan: &mut Value, camp: &std::path::Path, wear: &mut Vec<String>, pre: &PreMods) -> String {
    crate::world::difficulty::apply(plan, crate::world::difficulty::read(camp));
    crate::world::needs::apply(plan, camp, None);
    let sf = crate::social::situation::facts(camp, None);
    let sit = crate::social::situation::director_lines(&crate::social::situation::apply(plan, camp, &sf));
    let gear = loot_checks(plan, camp, &sf, wear, pre);
    // arena-races.md: the live foe's capability pinned on the bout's checks
    let pinned = if crate::core::store::save_of(camp).is_some() { crate::games::arena::pin(camp, plan, None) } else { vec![] };
    [sit, gear].into_iter().chain(pinned).filter(|x| !x.is_empty()).collect::<Vec<_>>().join("\n")
}

/// The plan's skill-act roll bonuses per check index ({n, source}).
type PreMods = std::collections::BTreeMap<usize, Vec<Value>>;

/// The Director's memory + the skillfx plan rules (skill_acts / rulings) while the hero has a skill or a modifier waits
/// for a ruling (phase5 gaps 1 + 4). Twin: python _plan_mem.
fn plan_mem(camp: &std::path::Path, mem: &str) -> String {
    let on = !crate::power::ladder::skills(camp, "").is_empty() || !crate::power::skillfx::ruling_lines(camp).is_empty();
    let fx = if on { crate::power::skillfx::prompt_text("plan") } else { String::new() };
    [mem, fx.as_str()].into_iter().filter(|x| !x.is_empty()).collect::<Vec<_>>().join("\n\n")
}

/// referee.md must-fix 3: the in-story correction the referee left for this turn, shown first (code text).
fn say(prep: &std::collections::BTreeMap<String, crate::core::records::J>, emit: &mut dyn FnMut(Ev)) {
    let s = prep.get("referee").and_then(|r| r.get("say")).map(crate::core::records::py_str).unwrap_or_default();
    if !s.is_empty() {
        emit(Ev::Delta(format!("*{s}*\n\n")));
    }
}

fn actor_str(c: &Value) -> String {
    match &c["actor"] { Value::String(s) => s.clone(), Value::Null => String::new(), x => x.to_string() }
}

impl Engine {
    /// Roll targets, in order: the plan's modifier rulings -> the plan's skill acts (bonuses inside the gear cap) -> the
    /// dial -> needs -> situation -> loot -> the 2d6 -> a skill_use re-roll of a check that went badly (drawn right after;
    /// the narrator and the Referee see the new result, the ledger keeps both). -> (outcomes, ledger, situation lines).
    /// A recall question (pipeline::is_recall) rolls nothing: the Director planned a memory check that failed and the
    /// scene made up wrong facts (paid GUI round 1). Twin: python _dice.
    fn dice(&mut self, plan: &mut Value, camp: &std::path::Path, seed: u32, cursor: u32) -> (Vec<Value>, Vec<Value>, String) {
        if crate::core::pipeline::is_recall(&self.mv) {
            let n = plan["checks"].as_array().map_or(0, Vec::len);
            if n > 0 {
                crate::core::metrics::event("recall", &format!("{n} check(s) dropped: the hero's own memory is not rolled"));
            }
            plan["checks"] = json!([]);
        }
        // live 12-16: code rolled this command (/forage, /travel, /haggle, a night roll): never twice (python _dice)
        if !lk(&CMD_ROLLS).is_empty() && CODE_NOTES.iter().any(|p| self.mv.trim_start().starts_with(p)) {
            plan["checks"] = json!([]);
        }
        for r in plan["rulings"].as_array().cloned().unwrap_or_default() {
            if let Some(id) = r.get("id").filter(|x| crate::core::records::J::from(*x).truthy()) {
                crate::power::skillfx::set_ruling(&crate::core::records::py_str(&crate::core::records::J::from(id)), crate::core::records::J::from(&r["applies"]).truthy());
            }
        }
        // 12-25: "I kill Fat Bao. He is dead." went through with no dice -> code asks for the roll the plan left out
        if let Some(foe) = crate::core::backstop::kill_target(&self.mv, &self.present) {
            let sf = crate::social::situation::facts(camp, Some(0));
            let mut list = plan["checks"].as_array().cloned().unwrap_or_default();
            if !list.iter().any(|c| crate::social::situation::is_hero(&sf, &actor_str(c))) {
                let (name, n) = crate::power::power::fight_stat(camp);
                list.insert(0, crate::core::backstop::kill_check(&self.mv, &foe, &name, n));
                plan["checks"] = Value::Array(list);
            }
        }
        let (pre, rr, mut notes) = self.skill_acts(plan, camp);
        let sit = shift_checks(plan, camp, &mut self.wear, &pre);
        let mut outs = crate::core::pipeline::roll_checks(plan, seed, cursor);
        let mut ledger = outs.clone();
        let mut done = Vec::new();
        for i in rr {
            if done.contains(&i) || i >= outs.len() || !crate::memory::referee::bad_hero(outs[i]["degree"].as_str().unwrap_or("")) {
                continue;
            }
            done.push(i);
            let chk = plan["checks"][i].clone();
            let next = cursor + crate::core::pipeline::drawn(&ledger);
            let Some(o) = crate::core::pipeline::roll_checks(&json!({"checks": [chk]}), seed, next).into_iter().next() else { continue };
            ledger.push(o.clone());
            notes.push(crate::power::skillfx::sys_text("pre_reroll", &[("action", outs[i]["action"].as_str().unwrap_or("")),
                ("was", outs[i]["degree"].as_str().unwrap_or("")), ("now", o["degree"].as_str().unwrap_or(""))]));
            outs[i] = o;
        }
        if crate::core::records::asks_secret(&crate::core::records::hidden_facts(camp), &self.mv) {
            notes.push(crate::memory::referee::hidden_note());
        }
        let all = std::iter::once(sit).chain(notes).filter(|x| !x.is_empty()).collect::<Vec<_>>().join("\n");
        (outs, ledger, all)
    }

    /// phase5 gap 1: the plan's skill_acts, resolved BEFORE the roll. invoke -> its +1 on its check; skill_use ->
    /// adjudicated now: roll bonuses on its check, a reroll marks it for after the roll. Each accepted act becomes a
    /// commit request (`_pre`: the dice part is done). No hero check at that index -> the first hero check; none at
    /// all -> the bonus waits (ROLL_MODS). -> (bonuses per check, re-roll indexes, notes). Twin: python _skill_acts.
    fn skill_acts(&mut self, plan: &Value, camp: &std::path::Path) -> (PreMods, Vec<usize>, Vec<String>) {
        use crate::core::records::{py_str, J};
        let (mut pre, mut rr, mut notes) = (PreMods::new(), Vec::new(), Vec::new());
        let acts = plan["skill_acts"].as_array().cloned().unwrap_or_default();
        if acts.is_empty() {
            return (pre, rr, notes);
        }
        let f = crate::social::situation::facts(camp, None);
        let hero: Vec<usize> = plan["checks"].as_array().into_iter().flatten().enumerate()
            .filter(|(_, c)| crate::social::situation::is_hero(&f, &actor_str(c))).map(|(k, _)| k).collect();
        for a in acts.iter().filter(|a| a.is_object()) {
            let s = |k: &str| a.get(k).filter(|x| J::from(*x).truthy()).map(|x| py_str(&J::from(x))).unwrap_or_default();
            let (sk, why) = (s("skill"), s("reason"));
            let i = a["check"].as_i64().filter(|i| *i >= 0 && hero.contains(&(*i as usize))).map(|i| i as usize).or(hero.first().copied());
            let mut bonus = Vec::new();
            let (req, r) = if a["op"] == "invoke" {
                let r = crate::power::skillfx::invoke(camp, &sk, &why, &json!({}), 0, 0, "").to_value();
                if r.get("error").is_none() {
                    bonus.push(json!({"n": r["bonus"], "source": r["source"]}));
                }
                (json!({"op": "invoke", "skill": sk, "reason": why, "_pre": true}), r)
            } else {
                let ch: Value = serde_json::from_str(&s("changes")).unwrap_or(json!([]));
                let ch = if ch.is_array() { ch } else { json!([]) };
                let use_ = a["use"] != json!(false);
                let mut ctx = crate::power::skillfx::context(camp);
                ctx["situation"] = json!(why);
                ctx["use"] = json!(use_);
                let chj: Vec<J> = ch.as_array().into_iter().flatten().map(J::from).collect();
                let r = crate::power::skillfx::adjudicate(camp, &sk, &chj, &ctx).to_value();
                if r.get("error").is_none() {
                    let name = note_of(&r).split(':').next().unwrap_or("").to_string();
                    for m in r["roll_mods"].as_array().into_iter().flatten() {
                        if m["kind"] == "bonus" {
                            bonus.push(json!({"n": m["n"], "source": format!("skill ({name})")}));
                        }
                    }
                    if r["roll_mods"].as_array().into_iter().flatten().any(|m| m["kind"] == "reroll") {
                        if let Some(i) = i {
                            rr.push(i);
                        }
                    }
                }
                (json!({"op": "skill_use", "skill": sk, "situation": why, "changes": ch, "use": use_, "_pre": true}), r)
            };
            if let Some(e) = r["error"].as_str() {
                notes.push(crate::core::pipeline::fill(&p3t("refused"), &[("op", a["op"].as_str().unwrap_or("")), ("why", e)]));
                continue;
            }
            match i {
                None => lk(&ROLL_MODS).extend(bonus),
                Some(i) => pre.entry(i).or_default().extend(bonus),
            }
            self.pre_reqs.push(J::from(&req));
        }
        p3_notes(notes.clone());
        (pre, rr, notes)
    }
}

/// loot-classes-titles.md: each hero check gets loot::check_bonus (worn loot, sets, class rank, titles; capped) on its
/// capability; a fight's checks count attack / defense too. The terms are kept for loot::wear at the commit. -> the
/// Scene Writer line ("" = no bonus). Twin: python _loot_checks.
fn loot_checks(plan: &mut Value, camp: &std::path::Path, f: &crate::social::situation::Facts, wear: &mut Vec<String>, pre: &PreMods) -> String {
    let kind = plan["action_kind"].as_str().unwrap_or("").to_lowercase();
    let fight = kind == "fight" || kind == "fight_round";
    let mut lines = Vec::new();
    let Some(checks) = plan.get_mut("checks").and_then(Value::as_array_mut) else { return String::new() };
    for (k, c) in checks.iter_mut().enumerate() {
        if !crate::social::situation::is_hero(f, &actor_str(c)) {
            continue;
        }
        let mut terms = crate::social::situation::skill_terms(c["capability_from"].as_str().unwrap_or(""));
        if fight {
            terms.extend(["attack".to_string(), "defense".to_string()]);
        }
        wear.extend(terms.iter().cloned());
        let (sc, why) = crate::power::power::skill_success(camp, c); // combinatorial-skills.md: a tagged skill's roles lift its check
        if !why.is_empty() {
            c["capability"] = json!(sc);
            lines.push(why);
        }
        let b = crate::items::loot::check_bonus(camp, &terms);
        let pet = crate::world::housing::pet_perk(camp, &terms)["bonus"].as_i64().unwrap_or(0); // housing-mounts.md: the active pet
        // skillfx.md: waiting invoke / skill-use bonuses -> the first hero check; this plan's acts -> their check
        let mut fxm: Vec<Value> = std::mem::take(&mut *lk(&ROLL_MODS));
        fxm.extend(pre.get(&k).cloned().unwrap_or_default());
        let sum: i64 = fxm.iter().map(|m| m["n"].as_i64().unwrap_or(0)).sum();
        let n = (b["bonus"].as_i64().unwrap_or(0) + pet + sum).min(crate::items::loot::d()["bonus_cap"].as_i64().unwrap_or(3));
        let pen = b["penalty"].as_i64().unwrap_or(0); // double-edged-items.md: drawbacks / after-costs / withdrawal, outside the cap
        let action = match &c["action"] { Value::String(s) => s.clone(), Value::Null => String::new(), x => x.to_string() };
        if n != 0 || pen != 0 {
            let cap = c["capability"].as_i64().or_else(|| c["capability"].as_f64().map(|x| x as i64)).unwrap_or(0); // python int()
            c["capability"] = json!(cap + n - pen);
        }
        if n != 0 {
            let mut parts: Vec<String> = b["parts"].as_array().into_iter().flatten().filter_map(|x| x.as_str().map(String::from)).collect();
            parts.extend(fxm.iter().map(|m| format!("{} +{}", m["source"].as_str().unwrap_or(""), m["n"].as_i64().unwrap_or(0))));
            if pet != 0 {
                parts.push(format!("pet +{pet}"));
            }
            let parts = parts.join(", ");
            lines.push(crate::core::pipeline::fill(&p3t("bonus"), &[("n", &n.to_string()), ("action", &action), ("parts", &parts)]));
        }
        if pen != 0 {
            let pp: Vec<String> = b["penalty_parts"].as_array().into_iter().flatten().filter_map(|x| x.as_str().map(String::from)).collect();
            lines.push(crate::core::pipeline::fill(crate::items::loot::d()["notes"]["penalty_line"].as_str().unwrap_or(""),
                                             &[("n", &pen.to_string()), ("action", &action), ("parts", &pp.join(", "))]));
        }
    }
    lines.join("\n")
}

/// What the Referee sees of a turn beyond the AI's requests (python self._intents / _present / _last_scene / _due /
/// _pre_reqs + the seen view of a file-writing save).
#[derive(Default)]
struct TurnView {
    pre_reqs: Vec<crate::core::records::J>,
    intents: Vec<Value>,
    present: Vec<String>,
    scene: String,
    due: bool,
    seen: Vec<Value>,
    /// the world place the hero stood in when the turn began (the travel-time floor) + the road it had stopped on
    from: String,
    road0: String,
    /// the scene the player answered (needs::claim_guard)
    scene0: String,
}

/// Phase 2 at commit (python _commit2): the plan's minutes (clamped to its action_kind; none outside PLAY / DIALOGUE
/// and on a code command's note) advance the clock; hunger / fatigue tick over that span and their warned effects
/// become ops; the Referee judges the AI's requests (+ a file-writing save's seen view) and its cuts come back as
/// corrective ops; phase3_ops; the skill audit; practice::guard drops AI requests that would edit the ledger or lower a
/// practised skill; practice::log_after adds the practice ops; world_date + absolute_day come from the clock; the
/// REFEREE.md row last. keep = the needs numbers to restore first (pipeline: BOOKKEEP rewrote STATE). Phase 5 gaps: the
/// plan's pre-resolved skill acts join the requests first; `ruling` requests set this turn's modifier rulings. ->
/// (Records report, practice notes + the referee note to show, pass-out note, the referee's review: after_commit).
#[allow(clippy::too_many_arguments)]
fn commit2(camp: &std::path::Path, plan: &Value, user: &str, changes: Vec<crate::core::records::J>, ctx: Value, turn_file: bool,
           keep: Option<crate::world::needs::Kept>, wear: &[String], outs: &[Value], tv: TurnView)
           -> Result<(crate::core::records::Report, Vec<String>, String, crate::memory::referee::Review), String> {
    use crate::core::records::{py_dumps, py_str, J};
    lk(&SKILL_EVENTS).clear();
    crate::power::rewards::clear_events();
    let is_ruling = |c: &J| c.get("op").map(py_str).as_deref() == Some("ruling");
    for c in changes.iter().filter(|c| is_ruling(c)) {
        let id = c.get("id").filter(|x| x.truthy()).map(py_str).unwrap_or_default();
        if !id.is_empty() {
            crate::power::skillfx::set_ruling(&id, matches!(c.get("applies"), Some(J::Bool(true))));
        }
    }
    let changes: Vec<J> = tv.pre_reqs.iter().cloned().chain(changes.into_iter().filter(|c| !is_ruling(c))).collect();
    let changes = crate::world::needs::money_items(changes, camp);
    let code = CODE_NOTES.iter().any(|m| user.trim_start().starts_with(m));
    let scene_text = ctx["scene"].as_str().unwrap_or("").to_string(); // B4b: the story shown this turn
    // the command's rolls belong to its own narrated (code) turn only
    let cmd_rolls = std::mem::take(&mut *lk(&CMD_ROLLS));
    let mut roll_lines: Vec<String> = cmd_rolls.iter().map(crate::core::pipeline::dice_line).filter(|l| code && !scene_text.contains(l.as_str())).collect();
    if !roll_lines.is_empty() {
        // paid GUI 12-18: name the code roll ("Rest roll:") so a chained night roll is not read as the move's (python)
        let tag = user.trim_start().get(1..).unwrap_or("").split(']').next().unwrap_or("");
        let mut c = tag.chars();
        let name = c.next().map(|f| f.to_uppercase().chain(c.flat_map(|x| x.to_lowercase())).collect::<String>()).unwrap_or_default();
        roll_lines.insert(0, format!("{name} roll:"));
    }
    // paid GUI round 1: a /forage find whose narrating (code) turn gave no item itself -> code adds the plain item
    let finds: Vec<Value> = std::mem::take(&mut *lk(&CMD_FINDS)).into_iter().filter(|_| code && !changes.iter().any(gives)).collect();
    let mode = plan["mode"].as_str().unwrap_or("PLAY");
    let kind = if code || !matches!(mode, "PLAY" | "DIALOGUE") { "none".to_string() } else {
        let k = J::from(&plan["action_kind"]);
        if k.truthy() { crate::core::records::py_str(&k) } else { "other".into() }
    };
    let c0 = crate::items::loot::class_of(camp, None); // feedback-fx.md level_up: the class rank before this turn's practice
    let save = crate::core::store::save_of(camp);
    let cur = ctx["rng_cursor"].as_u64().map(|x| x as u32);
    let n_turn = crate::core::records::next_turn(camp, &crate::core::validate::state_map(camp)).0 as i64;
    let lvl = crate::world::difficulty::read(camp);
    lk(&RIPPLE_SUBJ).clear();
    // ONE transaction (python `with camp.save.tx()`): the clock minute, the needs numbers and the Records turn commit
    // together or not at all
    let run = || {
        if let Some(k) = keep {
            crate::world::needs::restore(camp, k);
        }
        let t0 = crate::core::clock::now(camp);
        // python `plan.get("minutes") or None`: 0 / "" / false = no proposal (the kind's default)
        let minutes = plan.get("minutes").filter(|m| J::from(*m).truthy()).cloned().unwrap_or(Value::Null);
        let (used, _) = crate::core::clock::advance(camp, &minutes, &kind);
        let road = if code { String::new() } else { road_floor(camp, &changes, &tv.from, &tv.road0, used) }; // a code command's note: /travel already paid
        let t1 = crate::core::clock::now(camp); // practice keeps `used` (the road's floor is no practice time)
        crate::world::needs::tick(camp, t0, t1);
        let fx = crate::world::needs::effects(camp, None, Some((t0, t1)));
        let mut gone = crate::world::quests::expire(camp, None)["note"].as_str().unwrap_or("").to_string();
        let join = |a: &str, b: &str| [a, b].into_iter().filter(|x| !x.is_empty()).collect::<Vec<_>>().join("\n");
        let mut extra: Vec<J> = Vec::new(); // code-made requests (arena score): after the referee, routed by phase3_ops
        if save.is_some() { // arena-races.md: a missed bout; this turn's exchanges scored (ops + hooks)
            gone = join(&gone, crate::games::arena::tick(camp, None)["note"].as_str().unwrap_or(""));
            let sc = if outs.is_empty() { json!({"error": ""}) } else { crate::games::arena::score(camp, outs, None) };
            if sc.get("error").is_none() {
                extra.extend(sc["ops"].as_array().into_iter().flatten().map(J::from));
                extra.extend(sc["hooks"].as_array().into_iter().flatten().map(J::from));
                gone = join(&gone, sc["note"].as_str().unwrap_or(""));
                for h in sc["hooks"].as_array().into_iter().flatten().filter(|h| h["op"] == "title") {
                    fx_push(json!({"event": "level_up", "archetype": "Arena", "rank": h["title"].as_str().unwrap_or("")}));
                }
            }
        }
        extra.extend(finds.iter().map(|f| J::from(&f["op"]))); // forage::fallback's loot requests (-> loot::add)
        let home = if save.is_some() { crate::world::housing::settle(camp, None) } else { json!({}) }; // rent / wages / income since the last settle
        // referee.md must-fix 1: the referee sees ONLY the AI's requests; code's DP / movement come in as numbers
        // phase6-update-audit.md #1: a code command's note already logged its practice (/train, /haggle)
        let tags = if code { Vec::new() } else { crate::power::practice::tags_from_plan(camp, plan, used) };
        let gain: f64 = crate::power::practice::log_after(camp, &tags, &changes).0.iter().map(J::to_value)
            .filter(|o| o["op"] == "stat" && o["key"] == "dp").map(|o| o["delta"].as_f64().unwrap_or(0.0)).filter(|d| *d > 0.0).sum();
        let fw = plan["firewall"].as_str().filter(|x| !x.is_empty()).unwrap_or("ok");
        let agency: Vec<Value> = if fw == "ok" { vec![] } else {
            vec![json!(plan["firewall_note"].as_str().filter(|x| !x.is_empty()).unwrap_or(fw))]
        };
        let mut judged = changes.clone();
        judged.extend(tv.seen.iter().map(J::from));
        let turn = json!({"turn": n_turn, "rolls": outs, "intents": tv.intents, "scene": tv.scene, "player": user,
                          "present": tv.present, "code_gain": gain, "code_moved": !gone.is_empty() || tv.due, "agency": agency});
        let mut rf = crate::memory::referee::check(camp, &turn, &judged, lvl);
        // quest / loot / class / title / reaction + wave 2 + skillfx (skill_effect / skill_upgrade / skill_use /
        // skill_reset / invoke / modifier) + depends
        let (ai, back) = seen_split(&rf, &tv.seen);
        let mut rejn = crate::world::needs::guard(&ai, camp); // phase6-update-audit.md #4: hunger / fatigue are code-owned
        rejn.extend(crate::world::needs::funds_guard(&ai, camp, outs)); // full-2: no negative money, no unpaid wares
        let purse = || { // (coin, amount); a save with no purse yet uses the era's coin
            let (k, h) = crate::world::needs::coins(&crate::core::validate::state_map(camp));
            (if k.is_empty() { crate::world::quests::tmpl(camp)["coin"].as_str().unwrap_or("").to_string() } else { k }, h.unwrap_or(0))
        };
        let mut pay = 0;
        if !code { // 12-24: the player's word alone is no income
            let (over, p) = crate::world::needs::gain_guard_back(&ai, camp, outs,
                if crate::core::backstop::says_any(user, crate::core::backstop::TAKE) { crate::world::needs::stash(camp) } else { 0 });
            pay = p;
            if !over.is_empty() { // the save may not remember money the purse never got
                rejn.extend(crate::world::needs::money_lines(&ai, camp));
            }
            if !over.is_empty() && rf.say.is_empty() {
                let (k, h) = purse();
                rf.say = crate::memory::referee::say_purse(h + pay, &k);
            }
            rejn.extend(over);
            let (over, name) = crate::world::needs::claim_guard(&ai, camp, outs, user, &tv.scene0);
            if !name.is_empty() && rf.say.is_empty() {
                rf.say = crate::memory::referee::say_claim(&name);
            }
            rejn.extend(over);
        }
        if code { // B4a: the code command already paid; the AI's coin op would charge the same purchase again
            rejn.extend(crate::world::needs::code_coin_guard(&ai, camp));
        }
        let mut ai: Vec<J> = ai.into_iter().filter(|c| !rejn.iter().any(|(k, _)| *k == py_dumps(c))).collect();
        if !code {
            crate::world::needs::stash_move(&ai, camp, user);
            let (over, name, got) = crate::world::needs::journal_guard(&ai, camp, outs); // the journal may not own what the bag lacks
            ai.retain(|c| !over.iter().any(|(k, _)| *k == py_dumps(c)));
            ai.extend(got);
            rejn.extend(over);
            if !name.is_empty() && rf.say.is_empty() {
                rf.say = crate::memory::referee::say_claim(&name);
            }
        }
        if pay > 0 {
            ai.push(J::from(&json!({"op": "stat", "key": purse().0, "delta": pay, "new": true, "why": "the most one turn may pay (code)"})));
        }
        if !code { // full-test: the AI narrates, code records (backstop.rs: an untagged deed / study move)
            let have = crate::power::learning::carried(camp);
            let held: Vec<String> = crate::power::learning::items(camp).iter().filter_map(|r| r["item"].as_str())
                .filter(|n| have.contains(&n.to_lowercase())).map(String::from).collect();
            let vals: Vec<Value> = ai.iter().map(J::to_value).collect();
            let add = [crate::core::backstop::karma_op(plan, user, outs, &vals), crate::core::backstop::study_op(user, &held, &vals)];
            ai.extend(add.into_iter().flatten().map(|v| J::from(&v)));
        }
        // live 12-16: a study op with no duration counts the time this turn already passed (python _commit2_in)
        for c in ai.iter_mut() {
            if let J::Obj(o) = c {
                let is_study = o.iter().any(|(k, v)| k == "op" && matches!(v, J::Str(s) if s == "study"));
                let has_dur = o.iter().any(|(k, v)| k == "duration" && v.truthy());
                if is_study && !has_dur && used > 0 {
                    crate::core::records::put(o, "spent", J::from(&json!(used)));
                }
            }
        }
        let mut stirs: Vec<(u32, Value, u32)> = Vec::new();
        let (changes2, rej3, notes) = phase3_ops(camp, ai.into_iter().chain(back).chain(extra).collect(), &mut stirs, cur, outs);
        let found: Vec<String> = finds.iter().filter(|f| !rej3.iter().any(|(k, _)| *k == py_dumps(&J::from(&f["op"]))))
            .map(|f| f["line"].as_str().unwrap_or("").to_string()).collect(); // shown only once added
        let (wd, ad) = crate::core::clock::state_fields(camp);
        let events: Vec<Value> = lk(&SKILL_EVENTS).clone();
        let au = crate::memory::referee::skill_audit(camp, &events, &crate::power::skillfx::take_notes(), ad.trim().parse().unwrap_or(0));
        let (rw, rw_ops, rw_notes) = crate::power::rewards::audit(camp, &changes2, lvl); // reward-proportionality.md
        let mut notes = notes;
        notes.extend(rw_notes);
        for a in [au.to_value(), rw] {
            let finds = a["findings"].as_array().cloned().unwrap_or_default();
            if !finds.is_empty() { // skillfx.md must-fix 8 (+ reward floors): invoke rate / reasons / drift / underpaid
                rf.nudges.extend(strs(&a["nudges"]));
                let kinds: std::collections::BTreeSet<String> = finds.iter().filter_map(|x| x["kind"].as_str().map(String::from)).collect();
                rf.findings.extend(finds);
                if let Some(last) = rf.ops.last_mut() {
                    let mut v = last.to_value();
                    let mut all: std::collections::BTreeSet<String> = v["values"]["catches"].as_str().unwrap_or("").split(',')
                        .filter(|x| !x.is_empty() && *x != "-").map(String::from).collect();
                    all.extend(kinds);
                    v["values"]["catches"] = json!(all.into_iter().collect::<Vec<_>>().join(","));
                    *last = J::from(&v);
                }
            }
        }
        let worn = if wear.is_empty() { json!({"ops": [], "note": ""}) } else { crate::items::loot::wear(camp, wear, 1) };
        let rej = crate::power::practice::guard(&changes2, camp);
        // paid GUI round 1: open threads the shown scene names get this turn's last_touched (crew::touch_threads)
        let touch = crate::social::crew::touch_threads(camp, if scene_text.is_empty() { &tv.scene } else { &scene_text }, &changes2);
        let mut changes: Vec<J> = changes2.into_iter().filter(|c| !rej.iter().any(|(k, _)| *k == py_dumps(c))).collect();
        changes.extend(fx["ops"].as_array().into_iter().flatten().map(J::from));
        changes.extend(touch);
        changes.extend(worn["ops"].as_array().into_iter().flatten().map(J::from));
        changes.extend(home["ops"].as_array().into_iter().flatten().map(J::from));
        changes.extend(resets(camp, t0, false));
        changes.extend(crate::power::skillfx::take_pending());
        if let Some(J::Arr(ops)) = au.get("ops") {
            changes.extend(ops.iter().cloned());
        }
        changes.extend(rw_ops);
        if !road.is_empty() { // the travel-time floor's clock row (/why reads it back)
            changes.push(J::from(&json!({"op": "field", "file": "STATE.md", "key": "world_date", "value": wd.clone(), "why": road.clone()})));
        }
        let (pops, events) = crate::power::practice::log_after(camp, &tags, &changes);
        changes.extend(pops);
        changes.extend(rf.ops.last().cloned()); // the REFEREE.md row (kept out of phase3_ops: p3_guard refuses it)
        let mut ctx = ctx.clone();
        ctx["world_date_after"] = json!(wd);
        ctx["absolute_day"] = json!(ad);
        ctx["rejected"] = json!(rej.iter().chain(&rejn).chain(&rej3).chain(&rf.rejected).map(|(a, b)| json!([a, b])).collect::<Vec<_>>());
        let p3: Vec<String> = notes.into_iter().chain([worn["note"].as_str().unwrap_or("").to_string(), gone,
                                                       home["note"].as_str().unwrap_or("").to_string(), road.clone()]).collect();
        let rep = crate::core::records::apply_to(camp, &changes, &ctx, turn_file)?;
        // the turn's own rolls before any stir (draw order); a failed ledger write fails the whole commit (as python)
        if let Some(led) = ctx["ledger"].as_array().filter(|l| !l.is_empty()) {
            let from = ctx["rng_cursor"].as_i64().unwrap_or(0) - crate::core::pipeline::drawn(led) as i64;
            crate::games::diceledger::append(camp, crate::games::diceledger::seed_of(camp), rep.turn as i64, from as u32, led).map_err(|e| e.to_string())?;
        }
        if let (Some(first), Some(last)) = (stirs.first(), stirs.last()) { // into the dice ledger, rng_cursor after the last
            let outs: Vec<Value> = stirs.iter().map(|x| x.1.clone()).collect();
            let _ = crate::games::diceledger::append(camp, crate::games::diceledger::seed_of(camp), rep.turn as i64, first.0, &outs);
            patch_rng(camp, last.2);
        }
        if rf.say.is_empty() && !scene_text.is_empty() { // B4b: the story has the hero wear a ware not owned
            let owned: Vec<String> = crate::items::charsheet::parse(camp).items.iter().map(|i| i.item.clone()).collect();
            let ware = crate::core::backstop::unowned_worn(&crate::memory::referee::uncorrected(&scene_text), &crate::social::trade::ware_names(camp), &owned);
            if !ware.is_empty() {
                rf.say = crate::memory::referee::say_unowned(&ware);
            }
        }
        Ok((rep, fx, events, p3, rf, road, found))
    };
    let r = match &save { Some(s) => s.turn(run), None => run() };
    let (rep, fx, events, p3, rf, road, found) = match r {
        Ok(x) => x,
        Err(e) => {
            crate::power::skillfx::clear_rulings();
            return Err(e);
        }
    };
    // skill-ladder.md: evolve after a rank-up (the next request menu carries the ladder rules)
    LADDER_ASK.store(events.iter().any(|e| e.event == "ranked"), std::sync::atomic::Ordering::Relaxed);
    p3_notes(p3);
    let refused = p3t("refused"); // the AI may retry next turn
    p3_notes(rep.rejected.iter().filter(|(req, _)| req.contains("\"op\": \"party\""))
        .map(|(_, why)| crate::core::pipeline::fill(&refused, &[("op", "party"), ("why", why)])).collect::<Vec<_>>());
    let is = |c: &J, k: &str, v: &str| c.get(k).map(py_str).as_deref() == Some(v);
    let joined: Vec<String> = rep.applied.iter().filter(|&c| is(c, "op", "party") && is(c, "act", "join"))
        .map(|c| c.get("npc").filter(|x| x.truthy()).map(py_str).unwrap_or_default().to_lowercase()).collect();
    for m in crate::social::party::members(camp).into_iter().filter(|m| joined.contains(&m.npc)) {
        fx_push(json!({"event": "party_join", "name": m.name}));
    }
    fx_rank(camp, &c0);
    crate::power::skillfx::clear_rulings(); // rulings hold for this turn only
    let pass_out = if fx["pass_out"].as_bool().unwrap_or(false) { fx["note"].as_str().unwrap_or("").to_string() } else { String::new() };
    let mut shown: Vec<String> = roll_lines;
    shown.extend(found); // paid GUI round 1: "Found (code): ..." once the item is added
    shown.extend(events.into_iter().filter(|e| e.event != "practice").map(|e| e.text));
    if !rf.note.is_empty() {
        shown.push(rf.note.clone());
    }
    if !road.is_empty() {
        shown.push(road);
    }
    Ok((rep, shown, pass_out, rf))
}

/// The travel-time floor (engine-fixes-2026-12-15.md): this turn's saved state moved the hero from the place the turn
/// began in (`from`) to another that known roads join (explore::road_minutes at the hero's /travel pace), in less game
/// time than the road takes -> code adds the missing minutes to the clock. The move itself always stands; no road =
/// nothing (portals, captures, story moves stay the GM's). -> the note to show / record ("" = nothing added). Call
/// inside the commit, right after clock::advance. Twin: python RPGEngine._road_floor.
fn road_floor(camp: &std::path::Path, changes: &[crate::core::records::J], from: &str, road0: &str, used: i64) -> String {
    use crate::core::records::{alias, py_str};
    let get = |c: &crate::core::records::J, k: &str| c.get(k).map(py_str).unwrap_or_default();
    let pos = changes.iter().rev().map(alias).find(|c| {
        let file = c.get("file").filter(|x| x.truthy()).map(py_str).unwrap_or_else(|| "STATE.md".into()).replace('\\', "/");
        get(c, "op") == "field" && get(c, "key").trim().to_lowercase() == "position"
            && file.rsplit('/').next().unwrap_or("").to_lowercase() == "state.md"
    }).map(|c| c.get("value").filter(|x| x.truthy()).map(py_str).unwrap_or_default());
    let b = if from.is_empty() || crate::core::store::save_of(camp).is_none() { String::new() }
            else { crate::world::explore::origin_at(camp, pos.as_deref()) };
    // paid GUI round 1: a /travel stopped halfway (road=) already paid half its road; only the rest is owed
    let need = if !b.is_empty() && b != from { crate::world::explore::road_minutes(camp, from, &b, travel_speed(camp), road0) - used } else { 0 };
    if need <= 0 {
        return String::new();
    }
    crate::core::clock::set_now(camp, crate::core::clock::now(camp) + need);
    crate::world::explore::floor_note(camp, from, &b, need + used, used)
}

/// Pipeline BOOKKEEP writes files, not change requests: each entry for the campaign's PRACTICE.md / CHARACTER.md is
/// checked by practice::guard as the matching request (write / append / section / field rows). -> (entries kept, ERROR
/// lines for the refused ones: the one retry lists them). Twin: python _guard_files.
fn guard_files(camp: &std::path::Path, files: Vec<Value>) -> (Vec<Value>, Vec<String>) {
    let (mut kept, mut errs) = (vec![], vec![]);
    for f in files {
        let path = f.get("path").map_or(String::new(), |p| crate::core::records::py_str(&crate::core::records::J::from(p)));
        let name = path.replace('\\', "/").rsplit('/').next().unwrap_or("").to_string();
        let content = f.get("content").map_or(String::new(), |p| crate::core::records::py_str(&crate::core::records::J::from(p)));
        let truthy = |k: &str| f.get(k).is_some_and(|v| crate::core::records::J::from(v).truthy());
        let reqs: Vec<Value> = if truthy("section") {
            vec![json!({"op": "section", "file": name, "heading": crate::core::records::py_str(&crate::core::records::J::from(&f["section"])), "text": content})]
        } else if truthy("rows") {
            let r: Vec<Value> = crate::core::tools::table_rows(&content).into_iter().map(|(k, v)| json!({"op": "field", "file": name, "key": k, "value": v})).collect();
            if r.is_empty() {
                vec![json!({"op": "field", "file": name, "key": crate::core::records::py_str(&crate::core::records::J::from(&f["rows"])),
                            "value": content.split_whitespace().collect::<Vec<_>>().join(" ")})]
            } else { r }
        } else if truthy("append") {
            vec![json!({"op": "append", "file": name, "text": content})]
        } else {
            vec![json!({"op": "write", "file": name, "text": content})]
        };
        let reqs: Vec<crate::core::records::J> = reqs.iter().map(crate::core::records::J::from).collect();
        match crate::power::practice::guard(&reqs, camp).into_iter().chain(p3_guard(&reqs)).next() {
            Some((_, why)) => errs.push(format!("ERROR: {path}: {why}")),
            None => kept.push(f),
        }
    }
    (kept, errs)
}

/// phase3-wave1-integration.md, a model call only when needed: a merchant (trade/merchant) for the hero's settlement
/// when it has a market and no merchant yet, and the quest giver (quests/propose) every giver_every turns while no
/// quest is open and the hero stands in the world tree. One retry each with code's refusals. Twin: python _fill_phase3.
fn fill_phase3(caller: &Caller, camp: &std::path::Path, turn: i64) {
    fill_phase3_spent(caller, camp, turn, 0)
}

/// fill_phase3 with `spent` wave-budget calls already taken this wave (skill-smith.md: the Smith on the small crew).
fn fill_phase3_spent(caller: &Caller, camp: &std::path::Path, turn: i64, spent: usize) {
    let Some(save) = crate::core::store::save_of(camp) else { return };
    fill_wave2(caller, camp, turn);
    // lineage-integration.md: ONE budget per idle wave (crew size small 1 / medium 2 / full 4): ripple reactions, then
    // ghosts (extraction + lineage::schedule jobs), then community summaries with what is left
    let left = fill_ripple(caller, camp, wave_budget(&crate::social::crew::size(&caller.cfg.crew)).saturating_sub(spent));
    let left = fill_ghost(caller, camp, left);
    fill_summaries(caller, camp, left);
    let st = crate::core::validate::state_map(camp);
    let pid = crate::world::world::find(&save, &crate::world::world::here(crate::core::validate::map_get(&st, "position").unwrap_or("")));
    let market = !pid.is_empty() && crate::social::trade::merchants_at(camp, &pid).is_empty()
        && crate::world::world::services_at(&save, &pid).iter().any(|(s, _, _)| s == "market");
    if market {
        let (t, td) = (crate::social::trade::template(&save), crate::social::trade::d());
        let place = crate::world::world::place(&save, &pid).map_or(pid.clone(), |p| p.name);
        let classes: Vec<String> = td["classes"].as_object().map(|o| o.keys().cloned().collect()).unwrap_or_default(); // sorted
        let sv = |v: &Value| match v { Value::String(s) => s.clone(), Value::Null => String::new(), x => x.to_string() };
        let ask = crate::core::pipeline::fill(&p3t("merchant"), &[
            ("place", &place), ("place_id", &pid), ("era", &sv(&t["key"])), ("coin", &sv(&t["coin"])),
            ("max_rank", &sv(&td["max_rank"])), ("tiers", &crate::social::trade::tiers().join(", ")), ("classes", &classes.join(", ")),
            ("grades", &crate::social::trade::grades().join(", ")), ("max_stock", &sv(&td["max_stock"]))]);
        ask_store(caller, &ask, |x| {
            let first = crate::social::crew::objects(x).into_iter().find(|v| matches!(v, crate::core::records::J::Obj(_)));
            crate::social::trade::add_merchant(camp, &first.map_or(Value::Null, |v| v.to_value()), None)
        });
    }
    let every = p3d()["giver_every"].as_i64().unwrap_or(5).max(1);
    let open = crate::world::quests::log(camp).iter().any(|q| matches!(q["state"].as_str(), Some("offered" | "accepted")));
    if !pid.is_empty() && turn > 0 && turn % every == 0 && !open {
        let ask = format!("{}\n\n{}", crate::world::quests::propose_prompt(camp), crate::core::clock::code_facts(camp));
        ask_store(caller, &ask, |x| offer_all(camp, x));
    }
}

/// ghost-hero.md after the commit + clock advance (Engine::legacy): an NG+ legend becomes a ghost (first commit), then
/// the replay (due beats fire, broken ones diverge: the idle wave rewrites them). A beat the world saw grows the ghost's
/// codex entry + its LEGENDS.md lines (code-written, once each). Twin: python _ghost_tick (its refused requests are not
/// logged: the Rust turn keeps no rejected log after commit2).
fn ghost_tick(camp: &std::path::Path, games: &std::path::Path) -> Vec<Value> {
    let lid = crate::pack::legacy::info(camp).get("from_legend").cloned().unwrap_or_default();
    if !lid.is_empty() && crate::social::ghost::ghost(camp, &format!("{}{lid}", crate::social::ghost::key("id_prefix"))).is_none() {
        if let Some(rec) = crate::pack::legacy::hall(games).into_iter().find(|x| x["id"] == lid.as_str()) {
            crate::social::ghost::attach_legend(camp, &rec);
        }
    }
    let t = crate::social::ghost::tick(camp);
    let mut gids: Vec<String> = t["fired"].as_array().into_iter().flatten().filter_map(|f| f["ghost"].as_str().map(String::from)).collect();
    gids.sort();
    gids.dedup();
    let p = camp.join(crate::social::ghost::key("legends_doc"));
    for gid in gids {
        let mem = crate::social::ghost::remembered(camp, &gid);
        for prop in mem["codex"].as_array().into_iter().flatten() {
            crate::world::codex::add(camp, prop);
        }
        let facts: Vec<&str> = mem["legend_facts"].as_array().into_iter().flatten().filter_map(Value::as_str).collect();
        let old = crate::core::store::read_to_string(&p).unwrap_or_default();
        let head = format!("## {gid}");
        let Some(i) = old.find(&head).filter(|_| !facts.is_empty()) else { continue };
        let j = old[i + head.len()..].find("\n## ").map_or(old.len(), |k| i + head.len() + k);
        let sec = old[i..j].trim_end_matches('\n');
        let new: Vec<&str> = facts.into_iter().filter(|x| !sec.contains(x)).collect();
        if !new.is_empty() {
            let _ = crate::core::store::write_atomic(&p, format!("{}{sec}\n{}\n{}", &old[..i], new.join("\n"), &old[j..]));
        }
    }
    t["fired"].as_array().cloned().unwrap_or_default() // ripple::on_commit logs them (ghost owns the beats)
}

/// A ghost pass reply (one JSON object with `key`) -> store -> the errors for the one retry, only when nothing was done
/// (a retry would redo the done ones). Twin: python _ghost_keep.
fn ghost_keep(text: &str, key: &str, store: impl Fn(&Value) -> Value, done: &[&str]) -> Vec<String> {
    let Some(ai) = crate::social::crew::objects(text).into_iter().find(|v| matches!(v, crate::core::records::J::Obj(_)) && v.has(key)) else {
        return vec![format!("no JSON object with \"{key}\"")];
    };
    let r = store(&ai.to_value());
    if done.iter().any(|k| r[*k].as_array().is_some_and(|a| !a.is_empty())) {
        return vec![];
    }
    let errs: Vec<String> = r["errors"].as_array().into_iter().flatten()
        .map(|e| format!("{}: {}", e[0].as_str().unwrap_or(""), e[1].as_str().unwrap_or(""))).collect();
    if !errs.is_empty() { errs } else { vec![r["error"].as_str().filter(|x| !x.is_empty()).unwrap_or("nothing changed").to_string()] }
}

/// skill-smith.md: one structured idle ask (the JSON roles' model, token-cuts.md cut 11) + one retry with keep's
/// errors; a failed call ends it silently. Twin: python _idle_wave json_ask.
fn json_ask(caller: &Caller, mut msgs: Vec<Value>, name: &str, schema: &Value, mut keep: impl FnMut(&Value) -> Vec<String>) {
    for _ in 0..2 {
        let Ok((text, _)) = caller.call(&msgs, Some((name, schema)), &mut |_| {}) else { return };
        let reply = crate::social::crew::objects(&text).into_iter().find(|v| matches!(v, crate::core::records::J::Obj(_))).map_or(Value::Null, |v| v.to_value());
        let errs = keep(&reply);
        if errs.is_empty() {
            return;
        }
        msgs.push(json!({"role": "assistant", "content": if text.is_empty() { EMPTY } else { &text }}));
        msgs.push(json!({"role": "user", "content": crate::core::pipeline::fill(crate::world::world::text("fill_retry"), &[("errors", &errs.join("\n"))])}));
    }
}

/// One idle-wave ask: (system prompt, keep(reply text) -> errors for the one retry).
type AskItem<'a> = (String, Box<dyn Fn(&str) -> Vec<String> + Sync + 'a>);

/// ask_store for a whole idle wave: the asks run CONCURRENTLY; keep (the store) runs ONE AT A TIME in item order
/// (Records is the single writer); the ones with errors get their one retry together (world fill_retry). A failed call
/// = an empty reply (keep refuses it). Twin: python _ask_all.
fn ask_all(caller: &Caller, items: &[AskItem]) {
    let mut conv: Vec<Vec<Value>> = items.iter()
        .map(|(a, _)| vec![json!({"role": "system", "content": a}), json!({"role": "user", "content": p3t("json_only")})]).collect();
    let mut todo: Vec<usize> = (0..items.len()).collect();
    for _ in 0..2 {
        if todo.is_empty() {
            return;
        }
        let texts: Vec<String> = std::thread::scope(|sc| {
            let hs: Vec<_> = todo.iter().map(|&i| {
                let m = &conv[i];
                let cf = cancel_flag(); // a helper of the turn stays cancellable on its own thread (idle: none)
                sc.spawn(move || { set_cancel_flag(cf); caller.call(m, None, &mut |_| {}).map(|r| r.0).unwrap_or_default() })
            }).collect();
            hs.into_iter().map(|h| h.join().unwrap_or_default()).collect()
        });
        let mut nxt = Vec::new();
        for (&i, text) in todo.iter().zip(texts) {
            let errs = (items[i].1)(&text);
            if !errs.is_empty() {
                conv[i].push(json!({"role": "assistant", "content": if text.is_empty() { EMPTY } else { &text }}));
                conv[i].push(json!({"role": "user", "content": crate::core::pipeline::fill(crate::world::world::text("fill_retry"), &[("errors", &errs.join("\n"))])}));
                nxt.push(i);
            }
        }
        todo = nxt;
    }
}

fn first_obj(text: &str) -> Value {
    crate::social::crew::objects(text).into_iter().find(|v| matches!(v, crate::core::records::J::Obj(_))).map_or(Value::Null, |v| v.to_value())
}

/// world-ripple.md must-fix 5: the queued AI reactions whose news reached their owner, inside the wave budget; no / bad
/// reply closes the job (apply_reaction(Null)): no retry. -> the budget left. Twin: python _fill_ripple.
fn fill_ripple(caller: &Caller, camp: &std::path::Path, budget: usize) -> usize {
    std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
        let jobs = crate::world::ripple::wave(camp, budget as i64);
        let items: Vec<AskItem> = jobs.iter().map(|j| -> AskItem {
            (crate::world::ripple::prompt(j), Box::new(move |x: &str| { crate::world::ripple::apply_reaction(camp, j, &first_obj(x)); vec![] }))
        }).collect();
        ask_all(caller, &items);
        budget.saturating_sub(jobs.len())
    })).unwrap_or(0)
}

/// ghost-hero.md + lineage-integration.md, inside the wave budget: a ghost with no beats yet -> the extraction pass
/// (once, mark in game.db meta ghost_asked; a lineage ghost's beats then go into fact_beat via lineage::record_beats),
/// then lineage::schedule(left) jobs (diverged beats -> the rewrite pass; aging carries the rest to later waves).
/// -> the budget left. Twin: python _fill_ghost.
fn fill_ghost(caller: &Caller, camp: &std::path::Path, budget: usize) -> usize {
    let Some(save) = crate::core::store::save_of(camp) else { return budget };
    std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
        let mut items: Vec<AskItem> = Vec::new();
        let mut have: Vec<String> = save.meta("ghost_asked").unwrap_or_default().split(',').filter(|x| !x.is_empty()).map(String::from).collect();
        for g in crate::social::ghost::ghosts(camp) {
            let gid = g["id"].as_str().unwrap_or("").to_string();
            if items.len() < budget && !have.contains(&gid) && crate::social::ghost::beats(camp, Some(gid.as_str())).is_empty() {
                have.push(gid.clone());
                let ask = crate::social::ghost::extract_prompt(camp, &gid);
                items.push((ask, Box::new(move |x: &str| ghost_keep(x, "beats", |ai| {
                    let r = crate::social::ghost::load_beats(camp, &gid, ai);
                    if crate::core::records::J::from(&r["stored"]).truthy() {
                        crate::world::lineage::record_beats(camp, &gid); // 0 when not a lineage run / already kept
                    }
                    r
                }, &["stored"]))));
            }
        }
        if !items.is_empty() {
            let _ = save.set_meta("ghost_asked", Some(have.join(",").as_str())); // set BEFORE asking (never asked twice)
        }
        let left = budget.saturating_sub(items.len());
        for j in crate::world::lineage::schedule(camp, left as i64)["jobs"].as_array().cloned().unwrap_or_default() {
            let gid = j["ghost"].as_str().unwrap_or("").to_string();
            let ask = crate::social::ghost::rewrite_prompt(camp, &gid);
            items.push((ask, Box::new(move |x: &str| ghost_keep(x, "rewrites", |ai| crate::social::ghost::apply_rewrites(camp, &gid, ai),
                                                                 &["rewritten", "dropped", "kept"]))));
        }
        ask_all(caller, &items);
        budget.saturating_sub(items.len())
    })).unwrap_or(0)
}

/// world-lineage.md: the dirty community summaries (freshest first) with what the wave left; a bad answer leaves the
/// cluster dirty for a later wave (after the one retry). Twin: python _fill_summaries.
fn fill_summaries(caller: &Caller, camp: &std::path::Path, budget: usize) {
    let _ = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
        let jobs = crate::memory::summaries::jobs(camp, budget as i64, None);
        let items: Vec<AskItem> = jobs.iter().map(|j| -> AskItem {
            (crate::memory::summaries::prompt(j), Box::new(move |x: &str| {
                let r = crate::memory::summaries::apply(camp, j, &first_obj(x));
                if crate::core::records::J::from(&r["stored"]).truthy() || r["state"] == "gone" { vec![] }
                else { vec!["no JSON object with \"summary\"".to_string()] }
            }))
        }).collect();
        ask_all(caller, &items);
    }));
}

/// ghost-hero.md: /ghost import <pack> (a path, or a name in games/packs) -> ghost::import_pack -> the extraction pass
/// now (one retry). Ok = the card. Call off the UI thread. Twin: python RPGEngine.ghost_import.
fn ghost_import(caller: &Caller, camp: &std::path::Path, games: &std::path::Path, arg: &str) -> Result<String, String> {
    let w: Vec<&str> = arg.trim().splitn(2, char::is_whitespace).collect();
    if w.len() < 2 || !w[0].eq_ignore_ascii_case("import") || w[1].trim().is_empty() {
        let have: Vec<String> = crate::pack::worldpack::list_packs(games).iter()
            .filter_map(|p| p.file_name().map(|n| n.to_string_lossy().into_owned())).collect();
        return Err(format!("{}\npacks in games/packs: {}", usage("/ghost"), if have.is_empty() { "none".to_string() } else { have.join(", ") }));
    }
    let name = w[1].trim().trim_matches('"');
    let packs = games.join("packs");
    let mut p = PathBuf::from(name);
    if !crate::core::store::is_file(&p) {
        if let Some(x) = [packs.join(name), packs.join(format!("{name}.lbworld"))].into_iter().find(|x| crate::core::store::is_file(x)) {
            p = x;
        }
    }
    let r = crate::social::ghost::import_pack(camp, &p);
    if let Some(e) = r["error"].as_str() {
        return Err(e.to_string());
    }
    fill_ghost(caller, camp, 4);
    let gid = r["ghost"].as_str().unwrap_or("");
    let nm = crate::social::ghost::ghost(camp, gid).and_then(|g| g["name"].as_str().map(String::from)).unwrap_or_else(|| gid.to_string());
    Ok(format!("{nm} now walks this world ({} steps of their old path). /ghost shows what you learn of them.",
               crate::social::ghost::beats(camp, Some(gid)).len()))
}

/// The quest giver's JSON array -> quests::offer each. Twin: python _offer_all.
fn offer_all(camp: &std::path::Path, text: &str) -> Vec<String> {
    add_all(text, |p| crate::world::quests::offer(camp, p), "quest proposals")
}

/// A JSON array reply (else every JSON object in it) -> add(item) each (-> {errors}); the errors only when none was
/// stored (a retry would add the stored ones twice). Twin: python _add_all.
fn add_all(text: &str, add: impl Fn(&Value) -> Value, what: &str) -> Vec<String> {
    use crate::core::records::J;
    let got: Vec<Value> = match text.find('[').and_then(|i| crate::core::records::raw_decode(text, i)) {
        Some((J::Arr(a), _)) => a.iter().map(J::to_value).collect(),
        _ => crate::social::crew::objects(text).iter().map(J::to_value).collect(),
    };
    let (mut errs, mut stored) = (Vec::new(), 0);
    for p in &got {
        let e = strs(&add(p)["errors"]);
        if e.is_empty() {
            stored += 1;
        }
        errs.extend(e);
    }
    if stored > 0 { vec![] } else if errs.is_empty() { vec![format!("no {what} in a JSON array")] } else { errs }
}

/// dungeons-travel.md: the hero stands in a stub room -> explore::room_prompt -> fill_room (locked after). Twin: python
/// _fill_room.
fn fill_room(caller: &Caller, camp: &std::path::Path) {
    if crate::core::store::save_of(camp).is_none() {
        return;
    }
    let rid = crate::world::explore::pos(camp).0;
    let ask = if rid.starts_with("room:") { crate::world::explore::room_prompt(camp, &rid) } else { String::new() };
    if !ask.is_empty() {
        ask_store(caller, &ask, |x| {
            let d = crate::social::crew::objects(x).into_iter().find(|v| matches!(v, crate::core::records::J::Obj(_))).map_or(Value::Null, |v| v.to_value());
            strs(&crate::world::explore::fill_room(camp, &rid, &d)["errors"])
        });
    }
}

/// phase3-wave2-integration.md, model calls only when needed (after the commit / in the idle wave): the stub room the
/// hero entered; the calendar keeper once per settlement reached (once anywhere while the almanac is empty); the
/// cartographer once per place with no known road; the codex writer when hero knowledge no codex key covers is newer
/// than the last ask. Asked marks live in game.db meta (almanac_asked, routes_asked, codex_asked_turn), set before
/// asking so a failing reply never re-asks every turn. Twin: python _fill_wave2.
fn fill_wave2(caller: &Caller, camp: &std::path::Path, turn: i64) {
    fill_room(caller, camp);
    let ask = crate::world::explore::outline_ask(camp); // dungeons-travel.md: a sighted dungeon -> the architect's outline
    if !ask.is_empty() {
        ask_store(caller, &ask, |x| crate::world::explore::keep_outline(camp, x));
    }
    let Some(save) = crate::core::store::save_of(camp) else { return };
    let mark = |key: &str, item: &str| -> bool {
        let mut have: Vec<String> = save.meta(key).unwrap_or_default().split(',').filter(|x| !x.is_empty()).map(String::from).collect();
        if item.is_empty() || have.iter().any(|x| x == item) {
            return false;
        }
        have.push(item.to_string());
        let _ = save.set_meta(key, Some(have.join(",").as_str()));
        true
    };
    let st = crate::core::validate::state_map(camp);
    let pid = crate::world::world::find(&save, &crate::world::world::here(crate::core::validate::map_get(&st, "position").unwrap_or("")));
    let town = if pid.is_empty() { String::new() } else { crate::world::world::settlement(&save, &pid) };
    let key = if !town.is_empty() { town } else if !pid.is_empty() && crate::world::almanac::events(camp).is_empty() { "*".into() } else { String::new() };
    if mark("almanac_asked", &key) {
        let ask = format!("{}\n\n{}", crate::world::almanac::propose_prompt(camp), crate::core::clock::code_facts(camp));
        ask_store(caller, &ask, |x| add_all(x, |p| crate::world::almanac::add(camp, p), "almanac events"));
    }
    let at = crate::world::explore::origin(camp);
    if !at.is_empty() && crate::world::explore::routes(camp, Some(at.as_str())).is_empty() && mark("routes_asked", &at) {
        let ask = format!("{}\n\n{}", crate::world::explore::routes_prompt(camp), crate::core::clock::code_facts(camp));
        ask_store(caller, &ask, |x| add_all(x, |p| crate::world::explore::add_route(camp, p), "roads"));
    }
    let since = save.meta("codex_asked_turn").and_then(|x| x.trim().parse::<i64>().ok()).unwrap_or(0);
    if !crate::world::codex::unmatched(camp, since).is_empty() {
        let _ = save.set_meta("codex_asked_turn", Some(turn.to_string().as_str()));
        ask_store(caller, &crate::world::codex::write_prompt(camp, since), |x| add_all(x, |p| crate::world::codex::add(camp, p), "codex entries"));
    }
}

/// One JSON ask (system = `ask`) -> keep(reply text) -> errors; one retry listing them (world fill_retry). A failed
/// call ends it silently (optional preparation: never break play). Twin: python _ask_store.
fn ask_store(caller: &Caller, ask: &str, keep: impl Fn(&str) -> Vec<String>) {
    let mut msgs = vec![json!({"role": "system", "content": ask}), json!({"role": "user", "content": p3t("json_only")})];
    for _ in 0..2 {
        let Ok((text, _)) = caller.call(&msgs, None, &mut |_| {}) else { return };
        let errs = keep(&text);
        if errs.is_empty() {
            return;
        }
        msgs.push(json!({"role": "assistant", "content": if text.is_empty() { EMPTY } else { &text }}));
        msgs.push(json!({"role": "user", "content": crate::core::pipeline::fill(crate::world::world::text("fill_retry"), &[("errors", &errs.join("\n"))])}));
    }
}

/// era-world.md: the hero stands in a stub of the world tree -> one call with world::fill_prompt, the reply is stored by
/// world::fill_stub (the place is locked then); one retry with the refusals (eras.json fill_retry). Twin: python
/// _fill_world.
fn fill_world(caller: &Caller, camp: &std::path::Path, turn: i64) {
    let Some(save) = crate::core::store::save_of(camp) else { return };
    let st = crate::core::validate::state_map(camp);
    let pid = crate::world::world::find(&save, &crate::world::world::here(crate::core::validate::map_get(&st, "position").unwrap_or("")));
    let ask = if pid.is_empty() { String::new() } else { crate::world::world::fill_prompt(&save, &pid) };
    if ask.is_empty() {
        return;
    }
    let mut msgs = vec![json!({"role": "system", "content": ask}), json!({"role": "user", "content": "Reply with the JSON object only."})];
    for _ in 0..2 {
        let text = caller.call(&msgs, None, &mut |_| {}).map(|r| r.0).unwrap_or_default();
        let data = crate::social::crew::objects(&text).into_iter().find(|v| matches!(v, crate::core::records::J::Obj(_)) && v.has("place"));
        let errs = match data {
            Some(d) => crate::world::world::fill_stub(&save, &pid, &d.to_value(), turn.max(0) as u32).unwrap_or_else(|e| vec![e]),
            None => vec!["no JSON object with a \"place\"".into()],
        };
        if errs.is_empty() {
            return;
        }
        msgs.push(json!({"role": "assistant", "content": if text.is_empty() { EMPTY } else { &text }}));
        msgs.push(json!({"role": "user", "content": crate::core::pipeline::fill(crate::world::world::text("fill_retry"), &[("errors", &errs.join("\n"))])}));
    }
}

/// Streamed Messages request; a non-2xx status becomes the error text.
fn post_anthropic(http: &reqwest::blocking::Client, cfg: &Config, body: &Value) -> Result<reqwest::blocking::Response, String> {
    retried(|| http.post(anthropic_url()).header("x-api-key", &cfg.anthropic_api_key).header("anthropic-version", API_VERSION)
        .header("content-type", "application/json").json(body).send())
}

/// Streamed chat.completions request on the configured OpenAI-compatible base URL. A server that rejects
/// `stream_options` (usage reporting) is asked again without it.
fn post_openai(http: &reqwest::blocking::Client, cfg: &Config, body: &Value) -> Result<reqwest::blocking::Response, String> {
    let url = format!("{}/chat/completions", cfg.base_url.trim_end_matches('/'));
    let send = |b: &Value| {
        retried(|| http.post(&url).header("authorization", format!("Bearer {}", cfg.openai_api_key))
            .header("content-type", "application/json").json(b).send())
    };
    use std::sync::atomic::Ordering::Relaxed;
    let strip = |b: &Value| { let mut b = b.clone(); b.as_object_mut().map(|o| o.remove("stream_options")); b };
    let wants = body.get("stream_options").is_some();
    if wants && !USAGE_OK.load(Relaxed) {
        return send(&strip(body));
    }
    match send(body) {
        Err(e) if wants && e.contains("stream_options") => {
            USAGE_OK.store(false, Relaxed); // this server takes no stream_options: never asked again this session
            send(&strip(body))
        }
        r => r,
    }
}

/// The OpenAI-compatible server takes stream_options include_usage (cleared by its first rejection). Twin: python
/// RPGEngine._usage_ok.
static USAGE_OK: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(true);

/// Token usage from one streamed event -> (input, output) so far. Anthropic: message_start's input (+ cache write /
/// read) and output, message_delta's running output; OpenAI-compatible: the include_usage chunk. Twin: python
/// engine._usage_of.
/// (input incl. cache writes + reads, output, cache reads) of one streamed call (token-cuts.md: the cached part).
fn usage_of(v: &Value, u: &mut (Option<u64>, Option<u64>, Option<u64>)) {
    let n = |x: &Value, k: &str| x[k].as_u64().unwrap_or(0);
    match v["type"].as_str() {
        Some("message_start") => {
            let m = &v["message"]["usage"];
            if let Some(i) = m["input_tokens"].as_u64() {
                u.0 = Some(i + n(m, "cache_creation_input_tokens") + n(m, "cache_read_input_tokens"));
                u.2 = m["cache_read_input_tokens"].as_u64();
            }
            if let Some(o) = m["output_tokens"].as_u64() { u.1 = Some(o); }
        }
        Some("message_delta") => if let Some(o) = v["usage"]["output_tokens"].as_u64() { u.1 = Some(o) },
        _ => if v["usage"].is_object() {
            if let Some(i) = v["usage"]["prompt_tokens"].as_u64() { u.0 = Some(i); }
            if let Some(c) = v["usage"]["prompt_tokens_details"]["cached_tokens"].as_u64() { u.2 = Some(c); }
            if let Some(o) = v["usage"]["completion_tokens"].as_u64() { u.1 = Some(o); }
        },
    }
}

/// phase6-robustness.md: a model request with the python SDKs' retry (anthropic / openai max_retries = 2): a
/// connection error or 408 / 409 / 429 / 5xx is sent again up to twice (retry-after seconds, capped at 8, else 0.5 s
/// then 1 s) before any byte of the reply is read, so nothing shown is repeated; 4xx (401, 400 ...) fails at once.
pub fn retried(send: impl Fn() -> reqwest::Result<reqwest::blocking::Response>) -> Result<reqwest::blocking::Response, String> {
    for i in 0..3u32 {
        let r = send();
        let wait = match &r {
            Err(e) if e.is_connect() => Some(None), // a read timeout (600 s silence) is not retried: no 30-minute hang
            Ok(resp) if matches!(resp.status().as_u16(), 408 | 409 | 429 | 500..=599) => Some(
                resp.headers().get("retry-after").and_then(|v| v.to_str().ok()?.trim().parse::<f64>().ok()).map(|s| s.clamp(0.0, 8.0))),
            _ => None,
        };
        match wait {
            Some(w) if i < 2 => std::thread::sleep(std::time::Duration::from_secs_f64(w.unwrap_or(0.5 * f64::from(1 << i)))),
            _ => return checked(r),
        }
    }
    unreachable!()
}

fn checked(r: reqwest::Result<reqwest::blocking::Response>) -> Result<reqwest::blocking::Response, String> {
    let resp = r.map_err(|e| format!("network error: {e}"))?;
    if !resp.status().is_success() {
        let code = resp.status();
        return Err(format!("API {code}: {}", resp.text().unwrap_or_default()));
    }
    Ok(resp)
}

/// One short streamed reply: no tools, no rules, no history (New Game dice, suggest.rs). Returns the text.
pub fn complete(cfg: &Config, system: &str, user: &str, max_tokens: u32) -> Result<String, String> {
    let http = http_client();
    if cfg.provider == "bedrock" {
        return crate::core::bedrock::complete(cfg, &http, system, user, max_tokens);
    }
    let mut text = String::new();
    if cfg.provider == "openai" {
        let body = json!({"model": cfg.model, "max_tokens": max_tokens, "stream": true,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]});
        sse(post_openai(&http, cfg, &body)?, |data| {
            let v: Value = serde_json::from_str(data).map_err(|e| format!("bad stream event: {e}"))?;
            if let Some(msg) = v["error"]["message"].as_str() {
                return Err(format!("API stream error: {msg}"));
            }
            text.push_str(v["choices"][0]["delta"]["content"].as_str().unwrap_or(""));
            Ok(())
        })?;
    } else {
        let body = json!({"model": cfg.model, "max_tokens": max_tokens, "system": system, "stream": true,
            "messages": [{"role": "user", "content": user}]});
        sse(post_anthropic(&http, cfg, &body)?, |data| {
            let v: Value = serde_json::from_str(data).map_err(|e| format!("bad stream event: {e}"))?;
            if v["type"] == "error" {
                return Err(format!("API stream error: {}", v["error"]["message"].as_str().unwrap_or("unknown")));
            }
            text.push_str(v["delta"]["text"].as_str().unwrap_or(""));
            Ok(())
        })?;
    }
    Ok(text)
}

/// content-guard.md: when the guard refused / faded this turn's output, the history (this app / tools turn's own
/// assistant messages) keeps what the player saw (the notice, the bridge line), never the blocked text. The system
/// prompt and older turns are untouched (the cached prefix stays byte-stable). Shapes: a string (OpenAI / Ollama,
/// `tool_calls` kept), Anthropic `{"type":"text"}` blocks, Bedrock Converse `{"text"}` parts. Twin: python _scrub.
fn scrub(msgs: &mut [Value], w: &crate::memory::guard::Watch, converse: bool) {
    if w.hits.is_empty() { return; }
    let note = |t: &str| if converse { json!({"text": t}) } else { json!({"type": "text", "text": t}) };
    let (mut gone, mut last) = (false, None);
    for (i, m) in msgs.iter_mut().enumerate() {
        if m["role"] != "assistant" { continue; }
        let has_calls = m.get("tool_calls").is_some_and(|c| !c.is_null());
        match m["content"].clone() {
            Value::String(c) => {
                let (t, g) = crate::memory::guard::clean(&c, &w.shown, gone);
                gone = g;
                m["content"] = json!(if t.is_empty() && !has_calls { w.shown.clone() } else { t });
            }
            Value::Array(parts) => {
                let mut out = Vec::new();
                for p in parts {
                    let text_part = (p.get("type").is_none() || p["type"] == "text") && p["text"].is_string();
                    if !text_part { out.push(p); continue; }
                    let (t, g) = crate::memory::guard::clean(p["text"].as_str().unwrap_or(""), &w.shown, gone);
                    gone = g;
                    if !t.is_empty() { out.push(if p.get("type").is_some() { json!({"type": "text", "text": t}) } else { json!({"text": t}) }); }
                }
                m["content"] = if out.is_empty() { json!([note(&w.shown)]) } else { Value::Array(out) };
            }
            _ => continue,
        }
        last = Some(i);
    }
    if let (true, false, Some(i)) = (w.refused, gone, last) { // the classifier refused text the code rules pass
        let m = &mut msgs[i];
        m["content"] = match m["content"].clone() {
            Value::Array(parts) => {
                let mut out = vec![note(&w.shown)];
                out.extend(parts.into_iter().filter(|p| !p["text"].is_string()));
                Value::Array(out)
            }
            _ => json!(w.shown),
        };
    }
}

/// Streamed-turn events (see Engine::send).
#[derive(Debug, Clone, PartialEq)]
pub enum Ev {
    Mark,
    Delta(String),
    Discard,
    Status(String),
}

pub const WRITING: &str = "● the GM is writing…";
pub const PREPARING: &str = "● the GM is preparing the scene…";
/// Pre-tool text shorter than this is a note ("let me check the save…"), not the scene.
/// ponytail: length heuristic; a real scene narrated before the save calls is kept.
pub const SCENE_MIN: usize = 300;

/// MAX_ROUNDS hit: close the turn with a short line (keeps user/assistant alternation; the commit
/// nudge still runs if nothing was saved). `content` is in the provider's shape. Twin: python _stuck.
pub fn stuck(messages: &mut Vec<Value>, content: Value, emit: &mut dyn FnMut(Ev)) -> Result<(), String> {
    messages.push(json!({"role": "assistant", "content": content}));
    emit(Ev::Mark);
    emit(Ev::Delta(STUCK.into()));
    Ok(())
}

pub fn after_message(text: &str, had_tools: bool, emit: &mut dyn FnMut(Ev)) {
    if had_tools {
        if text.trim().chars().count() < SCENE_MIN {
            emit(Ev::Discard);
        }
        emit(Ev::Status(PREPARING.into()));
    }
}

pub const CANCELLED: &str = "turn cancelled";
use std::sync::atomic::Ordering::Relaxed;
/// The whole of one streamed model reply, however slowly it trickles (HTTP_IDLE caps each silence).
pub const HTTP_TOTAL: std::time::Duration = std::time::Duration::from_secs(30 * 60);

thread_local! {
    /// phase6-robustness.md: the running turn's cancel flag (Engine::cancel, set by esc in main.rs) on the turn's
    /// thread and its wave-1 agent threads; the idle wave never has one (esc cancels the turn, never the idle wave).
    static TURN_CANCEL: std::cell::RefCell<Option<std::sync::Arc<std::sync::atomic::AtomicBool>>> = const { std::cell::RefCell::new(None) };
}

pub fn cancel_flag() -> Option<std::sync::Arc<std::sync::atomic::AtomicBool>> {
    TURN_CANCEL.with(|c| c.borrow().clone())
}

pub fn set_cancel_flag(f: Option<std::sync::Arc<std::sync::atomic::AtomicBool>>) {
    TURN_CANCEL.with(|c| *c.borrow_mut() = f);
}

/// Per streamed piece (sse, the Ollama NDJSON, Bedrock frames): Esc stops the turn's calls; a reply streaming longer
/// than HTTP_TOTAL is cut (a server that trickles bytes can never hang the turn).
pub fn live(t0: std::time::Instant) -> Result<(), String> {
    if cancel_flag().is_some_and(|f| f.load(Relaxed)) {
        return Err(CANCELLED.into());
    }
    if t0.elapsed() > HTTP_TOTAL {
        return Err(format!("the model reply ran over {} minutes: stopped", HTTP_TOTAL.as_secs() / 60));
    }
    Ok(())
}

/// Server-sent events: call `on(data)` for every `data:` line until `[DONE]` / EOF.
pub fn sse(r: impl std::io::Read, mut on: impl FnMut(&str) -> Result<(), String>) -> Result<(), String> {
    use std::io::BufRead;
    let t0 = std::time::Instant::now();
    live(t0)?;
    for line in std::io::BufReader::new(r).lines() {
        let line = line.map_err(|e| format!("stream read error: {e}"))?;
        live(t0)?;
        let Some(data) = line.strip_prefix("data:") else { continue };
        let data = data.trim();
        if data == "[DONE]" {
            break;
        }
        if !data.is_empty() {
            on(data)?;
        }
    }
    Ok(())
}

/// Convert the Anthropic-style tool schemas to OpenAI function-tool format.
fn oai_tools(arr: &Value) -> Value {
    let out: Vec<Value> = arr
        .as_array()
        .unwrap()
        .iter()
        .map(|t| {
            json!({
                "type": "function",
                "function": {
                    "name": t["name"],
                    "description": t["description"],
                    "parameters": t["input_schema"],
                }
            })
        })
        .collect();
    json!(out)
}

/// Tests that set ANTHROPIC_BASE_URL hold this (the env var is process-wide).
#[cfg(test)]
pub(crate) static ENV_LOCK: std::sync::Mutex<()> = std::sync::Mutex::new(());

#[cfg(test)]
pub(crate) mod stream_tests {
    //! End-to-end: the real Engine against a local fake server speaking each provider's SSE.
    //! Turn = short pre-tool note + tool call, then the scene in pieces.
    use super::*;
    use std::io::{Read, Write};
    use std::net::TcpListener;

    /// Serve `bodies` (one SSE body per request) on a random port; returns base URL.
    pub(crate) fn serve(bodies: Vec<String>) -> String {
        serve_log(bodies).0
    }

    /// serve() that also keeps each request's JSON body (in arrival order).
    pub(crate) fn serve_log(bodies: Vec<String>) -> (String, std::sync::Arc<std::sync::Mutex<Vec<Value>>>) {
        let l = TcpListener::bind("127.0.0.1:0").unwrap();
        let addr = l.local_addr().unwrap();
        let log = std::sync::Arc::new(std::sync::Mutex::new(Vec::new()));
        let log2 = log.clone();
        std::thread::spawn(move || {
            for body in bodies {
                let (mut c, _) = l.accept().unwrap();
                let mut req = Vec::new();
                let mut buf = [0u8; 4096];
                loop {
                    let n = c.read(&mut buf).unwrap();
                    req.extend_from_slice(&buf[..n]);
                    let txt = String::from_utf8_lossy(&req).into_owned();
                    if let Some(h) = txt.find("\r\n\r\n") {
                        let len = txt[..h]
                            .lines()
                            .find_map(|l| l.to_lowercase().strip_prefix("content-length:").map(|v| v.trim().parse::<usize>().unwrap()))
                            .unwrap_or(0);
                        if req.len() >= h + 4 + len {
                            break;
                        }
                    }
                }
                let txt = String::from_utf8_lossy(&req).into_owned();
                assert!(txt.contains("\"stream\":true"), "request must ask for streaming");
                if let Some(h) = txt.find("\r\n\r\n") {
                    let mut v: Value = serde_json::from_str(&txt[h + 4..]).unwrap_or(Value::Null);
                    if let Some(o) = v.as_object_mut() { // the request path rides along (stage 3: /api/chat)
                        o.insert("_path".into(), json!(txt.split_whitespace().nth(1).unwrap_or("")));
                    }
                    log2.lock().unwrap().push(v);
                }
                if body.starts_with("HTTP/") { let _ = write!(c, "{body}"); continue; } // a raw status (429, 401 ...)
                let _ = write!(c, "HTTP/1.1 200 OK\r\ncontent-type: text/event-stream\r\nconnection: close\r\n\r\n{body}");
            }
        });
        // a plain openai-compatible mock: never probed as Ollama (the probe is a GET this server does not speak)
        crate::ai::ollama::remember(&format!("http://{addr}"), false);
        (format!("http://{addr}"), log)
    }

    /// An openai-compatible SSE reply: text chunks, then optional tool calls [(name, args)].
    fn oai_reply(chunks: &[&str], calls: &[(&str, Value)]) -> String {
        let d = |v: Value| format!("data: {v}\n\n");
        let mut out: String = chunks.iter().map(|t| d(json!({"choices":[{"delta":{"content":t}}]}))).collect();
        for (i, (n, a)) in calls.iter().enumerate() {
            out += &d(json!({"choices":[{"delta":{"tool_calls":[{"index":i,"id":format!("c{i}"),"function":{"name":n,"arguments":a.to_string()}}]}}]}));
        }
        out + "data: [DONE]\n\n"
    }

    fn temp_games(tag: &str) -> PathBuf {
        let g = std::env::temp_dir().join(format!("rpg-app-{tag}-{}", std::process::id()));
        crate::core::store::rm_tree(&g);
        g
    }

    fn app_cfg(games: &std::path::Path, base_url: String) -> Config {
        let mut cfg = Config::default();
        (cfg.provider, cfg.model, cfg.base_url) = ("openai".into(), "m".into(), base_url);
        cfg.games_dir = games.to_string_lossy().into_owned();
        (cfg.memory, cfg.compact) = ("off".into(), "off".into());
        cfg
    }

    const STATE: &str = "| field | value |\n|---|---|\n| scene | Gate |\n| present | Nella Saye |\n| position | location=Old Mill |\n";

    /// Delta text of one turn with Discard applied (what the app keeps on screen), and every Delta joined.
    fn turn(eng: &mut Engine, text: &str) -> (String, String) {
        let (mut buf, mut mark, mut all) = (String::new(), 0, String::new());
        eng.send(text, &mut |ev| match ev {
            Ev::Mark => mark = buf.len(),
            Ev::Delta(t) => { buf.push_str(&t); all.push_str(&t); }
            Ev::Discard => buf.truncate(mark),
            Ev::Status(_) => {}
        }).unwrap();
        (buf, all)
    }

    /// STATE.md without the rows the Phase 2 commit writes on every app-mode play turn (phase2-app-mode.md): the clock's
    /// world_date / absolute_day and the needs. Twin: python test_appturn.unclocked.
    fn unclocked(text: &str) -> String {
        text.split_inclusive('\n').filter(|l| !["| world_date |", "| absolute_day |", "| tracks |", "| needs_seen |"]
            .iter().any(|p| l.starts_with(p))).collect()
    }

    fn last_metrics() -> Value {
        serde_json::from_str(&crate::core::metrics::LAST.with(|l| l.borrow().clone())).unwrap()
    }

    /// paid GUI round 1: a setup reply that saved the campaign (STATE.md) but showed one plan line -> its line is discarded
    /// and one more round writes the opening (an "opening" event); a real scene -> no extra round. Twin: python
    /// metrics.check.
    #[test]
    fn app_mode_setup_plan_line_gets_opening_round() {
        let block = "\n@@SAVE\n@@FILE vale/STATE.md\n| field | value |\n|---|---|\n| scene | Gate |\n@@END\n";
        let scene = "Rain hammers the gate while the bell above it swings. ".repeat(9);
        let plan = format!("I'll set the campaign up now.{block}");
        for (k, replies) in [vec![plan, scene.clone()], vec![format!("{scene}{block}")]].into_iter().enumerate() {
            let games = temp_games(&format!("opening{k}"));
            let rounds = replies.len() as u64;
            let url = serve(replies.iter().map(|r| oai_reply(&[r], &[])).collect());
            let mut eng = Engine::new(app_cfg(&games, url));
            let (shown, _) = turn(&mut eng, "Begin a new campaign in the vale.");
            let m = last_metrics();
            assert_eq!((shown.trim(), m["rounds"].as_u64()), (scene.trim(), Some(rounds)), "{m}");
            assert_eq!(m["events"].as_array().unwrap().iter().any(|e| e[0] == "opening"), rounds == 2, "{m}");
            crate::core::store::rm_tree(&games);
        }
    }

    /// Live Bedrock Qwen setup turns (2026-11-20): CAMPAIGN.md's contract rows printed as prose + the first questions,
    /// no @@SAVE -> nothing saved, and the leak guard replaced the reply. Twin: python test_appturn.setup_check.
    #[test]
    fn app_mode_setup_turn_printed_files_gets_setup_nudge() {
        let games = temp_games("setup");
        let probe = Engine::new(app_cfg(&games, "http://127.0.0.1:9".into()));
        let rows: Vec<String> = probe.sandbox.all_sections().filter(|(k, t)| k.contains(crate::memory::leakguard::TEMPLATES) && t.contains('|'))
            .collect::<std::collections::BTreeMap<_, _>>().into_iter() // a HashMap's order is random: always the same 4
            .take(4).flat_map(|(_, t)| t.lines().filter(|l| l.starts_with("| ")).map(String::from).collect::<Vec<_>>()).collect();
        assert!(rows.len() > 8, "template rows found");
        let rows = rows.join("\n");
        let prose = format!("## P2 — Design\n\nThe contract:\n{rows}\n\nAll locked. `CAMPAIGN.md` secured.\n\n## P3\n1. Who taught you the blade?\n");
        let block = format!("@@SAVE\n@@FILE crimson/CAMPAIGN.md\n{rows}\n@@FILE crimson/CHARACTER.md\n| next_question_number | 2 |\n@@END\n");
        let (url, log) = serve_log(vec![
            oai_reply(&[&prose], &[]), oai_reply(&[&block], &[]),                       // printed files -> setup nudge -> block
            oai_reply(&["2. Where did you learn to read?\n"], &[]), oai_reply(&["@@END\n"], &[]), // still setup: setup nudge
        ]);
        let mut eng = Engine::new(app_cfg(&games, url));
        assert!(eng.system.contains(crate::memory::memory::app_text("setup")));
        let (shown, _) = turn(&mut eng, "[NEW CAMPAIGN — the player filled in the setup screen]\nGenre: Wuxia");
        assert!(!shown.contains(crate::memory::leakguard::REFUSAL) && shown.ends_with("Who taught you the blade?\n"), "{shown}");
        assert!(crate::core::store::is_file(&games.join("crimson/CAMPAIGN.md")) && crate::core::store::is_file(&games.join("crimson/CHARACTER.md")));
        let m = last_metrics();
        assert_eq!((m["rounds"].as_u64(), m["nudge"].as_bool(), m["saved"].as_bool(), m["block_files"].as_u64()), (Some(2), Some(true), Some(true), Some(2)), "{m}");
        turn(&mut eng, "My master, Old Wen.");
        let reqs = log.lock().unwrap().clone();
        let last = |i: usize| reqs[i]["messages"].as_array().unwrap().last().unwrap()["content"].clone();
        assert_eq!((last(1), last(3)), (json!(crate::memory::memory::app_text("setup_nudge")), json!(crate::memory::memory::app_text("setup_nudge"))));
        assert!(!app_system(&eng.classic, &eng.sandbox, "play", false).contains(crate::memory::memory::app_text("setup")));
    }

    #[test]
    fn app_mode_one_round_turns_with_save_block() {
        let games = temp_games("pre");
        let block = format!("@@SAVE\n@@FILE vale/STATE.md\n{STATE}@@APPEND vale/JOURNAL.md\n- T0001 · gate\n@@END\n");
        let scene = "Rain falls on the mill.\n".repeat(20);
        let welcome = "Welcome, traveller.\n".repeat(21); // >= opening_min shown: no opening round
        let split = [scene.as_str(), "@", "@SA", "VE\n@@FILE vale/STATE.md\n", STATE, "@@END"]; // marker cut mid-word
        let (url, log) = serve_log(vec![
            oai_reply(&[&welcome, &block], &[]),
            oai_reply(&[&scene, &block], &[]),
            oai_reply(&split, &[]),
            oai_reply(&[&scene], &[]), oai_reply(&["Saving.\n", &block], &[]), // no block -> nudge -> block
        ]);
        let mut cfg = app_cfg(&games, url);
        cfg.compact = "on".into(); // the hard (app-mode) compaction of the previous turn shows in the next request
        let mut eng = Engine::new(cfg);
        assert!(eng.system.contains(crate::memory::memory::app_text("wrapper")) && eng.system.contains(crate::memory::memory::app_text("rules_open")));
        assert_eq!(turn(&mut eng, "Begin.").0, welcome);
        let g = games.join("vale");
        assert_eq!(crate::core::store::read_to_string(&g.join("JOURNAL.md")).unwrap(), "- T0001 · gate\n");
        assert!(!g.join("JOURNAL.md").exists(), "the turn saved into game.db");
        // Records: a turn that saved refreshed the typed view
        let rows: i64 = crate::core::store::save_of(&g).unwrap().con()
            .query_row("SELECT count(*) FROM field WHERE file='STATE.md'", [], |r| r.get(0)).unwrap();
        assert!(rows > 0, "derive after the turn");
        crate::core::store::write(&g.join("NPCS.md"), "# NPCS\n## npc:nella-saye [T0000]\n| voice | dry |\n## npc:elias-renn [T0000]\n| voice | loud |\n").unwrap();
        crate::core::store::create_dir_all(&g.join("TURNS")).unwrap();
        for n in 1..4 { crate::core::store::write(&g.join(format!("TURNS/000{n}.md")), format!("turn {n}\n")).unwrap(); }
        let (shown, all) = turn(&mut eng, "I open the gate.");
        assert!(shown == scene && !all.contains('@'), "{all:?}");
        let m = last_metrics();
        assert_eq!((m["rounds"].as_u64(), m["nudge"].as_bool(), m["saved"].as_bool(), m["mode"].as_str(), m["block_files"].as_u64()),
                   (Some(1), Some(false), Some(true), Some("app"), Some(2)), "{m}");
        assert_eq!((m["prose_chars"].as_u64(), m["tools"].clone()), (Some(scene.chars().count() as u64), json!([])));
        crate::core::store::write(&g.join("STATE.md"), "old").unwrap();
        let (shown, all) = turn(&mut eng, "I wait.");
        assert!(shown == scene && !all.contains('@'), "{all:?}");
        assert_eq!(unclocked(&crate::core::store::read_to_string(&g.join("STATE.md")).unwrap()), STATE, "split block parsed");
        assert_eq!(crate::core::store::read_to_string(&g.join("JOURNAL.md")).unwrap().matches("gate").count(), 2, "APPEND appends");
        // a played turn with no block -> the app-mode nudge -> its block saves (nudge prose never shown)
        let (shown, _) = turn(&mut eng, "I sit.");
        assert_eq!(shown, scene);
        let m = last_metrics();
        assert_eq!((m["rounds"].as_u64(), m["nudge"].as_bool(), m["saved"].as_bool(), m["block_files"].as_u64()), (Some(2), Some(true), Some(true), Some(2)), "{m}");

        let reqs = log.lock().unwrap().clone();
        assert_eq!(reqs.len(), 5);
        assert_eq!(reqs[4]["messages"].as_array().unwrap().last().unwrap()["content"], crate::memory::memory::app_text("nudge"));
        let sys: Vec<&Value> = reqs.iter().map(|r| &r["messages"][0]["content"]).collect();
        assert!(sys[0] != sys[1], "setup system until the campaign exists, then play");
        assert!(sys[1..].iter().all(|s| *s == sys[1]), "play system byte-identical across play turns");
        let play = sys[1].as_str().unwrap();
        let (s4, setup) = (eng.sandbox.stage_text("s4"), eng.sandbox.stage_text("setup"));
        // (play inlines commands, which setup also carries: the whole setup bundle is what must be absent)
        assert!(play.contains(&s4[..200]) && !play.contains(&setup) && sys[0].as_str().unwrap().contains(&setup[..200]));
        let tools: Vec<&str> = reqs[1]["tools"].as_array().unwrap().iter().map(|t| t["function"]["name"].as_str().unwrap()).collect();
        assert_eq!(tools, ["read_file", "list_dir"]);
        assert_eq!(reqs[0]["messages"][1]["content"].as_str().unwrap(), format!("Begin.{}", crate::memory::memory::remind()), "setup turn: no FILES, the reminder last");
        // the first play turn's player message (the 2nd request's last message)
        let user = reqs[1]["messages"].as_array().unwrap().last().unwrap()["content"].as_str().unwrap().to_string();
        // layout: MEMORY (FILES inside) -> the move -> the save reminder, the last thing the model reads
        assert!(user.starts_with("=== MEMORY") && user.ends_with(&format!("I open the gate.{}", crate::memory::memory::remind())), "{}", &user[..80]);
        assert!(user.find("=== end MEMORY ===") < user.find("I open the gate.") && user.matches("@@SAVE").count() == 1);
        // the next request carries it compacted (hard): the move alone
        let old = reqs[2]["messages"].as_array().unwrap().iter().filter(|m| m["role"] == "user").nth(1).unwrap()["content"].clone();
        assert_eq!(old, "I open the gate.");
        // speed pass: no topic tool, so no [topic `x`] pointer is left and the pointed-at rule files are inlined
        assert!(!play.contains("[topic `") && !sys[0].as_str().unwrap().contains("[topic `"));
        assert!(user.contains("----- vale/STATE.md -----") && user.contains("----- vale/TURNS/0003.md -----"));
        assert!(user.contains("npc:nella-saye") && !user.contains("npc:elias-renn"), "only the present cast's cards");
        crate::core::store::rm_tree(&games);
    }

    /// One send(): (shown text, every event in order).
    fn turn_events(eng: &mut Engine, text: &str) -> (String, Vec<Ev>) {
        let (mut buf, mut mark, mut evs) = (String::new(), 0, Vec::new());
        eng.send(text, &mut |ev| {
            match &ev {
                Ev::Mark => mark = buf.len(),
                Ev::Delta(t) => buf.push_str(t),
                Ev::Discard => buf.truncate(mark),
                Ev::Status(_) => {}
            }
            evs.push(ev);
        }).unwrap();
        (buf, evs)
    }

    #[test]
    fn pipeline_turns() {
        // stage 4B (twin of python test_appturn.pipeline_check): plan -> app dice -> narrate shown -> bookkeep saves
        // after the scene; bad plan -> repair; bad twice -> app-mode fallback; s5 full on a reduced endpoint; the rng
        // cursor goes to BOOKKEEP; a failed BOOKKEEP is a notice, never a crash
        use crate::core::pipeline as pl;
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/pipeline_vectors.json")).unwrap();
        let plan = v["plan"].clone();
        let games = temp_games("pipe");
        let g = games.join("vale");
        crate::core::store::create_dir_all(&g).unwrap();
        crate::core::store::write(&g.join("STATE.md"), format!("{STATE}| rng_cursor | 3 |\n")).unwrap();
        crate::core::store::write(&g.join("CAMPAIGN.md"), "| field | value |\n|---|---|\n| rng_seed | 7 |\n").unwrap();
        let scene = "The lock gives under your pick.\n\n[roll 9 \u{2014} success]\n\nNella watches from the stair.\n".repeat(3);
        let block = format!("@@SAVE\n@@FILE vale/STATE.md\n{STATE}| rng_cursor | 9 |\n@@APPEND vale/JOURNAL.md\n- T0002 \u{b7} lock\n@@END\n");
        let p = plan.to_string();
        let (url, log) = serve_log(vec![
            oai_reply(&["```json\n", &p, "\n```"], &[]), oai_reply(&[&scene[..7], &scene[7..40], &scene[40..]], &[]), oai_reply(&[&block], &[]),
            oai_reply(&["Sure! The hero picks the lock."], &[]), oai_reply(&[&p], &[]), oai_reply(&[&scene], &[]),
            oai_reply(&["I wrote nothing."], &[]), oai_reply(&[&block], &[]),
            oai_reply(&["nope"], &[]), oai_reply(&["still no plan, sorry"], &[]), oai_reply(&[&scene, &block], &[]),
            oai_reply(&[&p], &[]), oai_reply(&[&scene], &[]), format!("data: {}\n\n", json!({"error": {"message": "boom"}})),
        ]);
        let mut cfg = app_cfg(&games, url);
        cfg.turn_mode = "pipeline".into();
        let mut eng = Engine::new(cfg);
        eng.loaded = Some(g.clone());
        assert!(eng.pipe && eng.cfg.is_custom_endpoint(), "a local http endpoint: the reduced map");
        let role = |r: &Value| {
            let s = r["messages"][0]["content"].as_str().unwrap_or("");
            ["hidden Director", "Game Master's voice", "Bookkeeper"].iter().zip(["plan", "narrate", "bookkeep"])
                .find(|(k, _)| s.contains(&format!("You are the {k}"))).map_or("app", |(_, r)| r) // cut 1: rules lead
        };

        // 1) a good turn
        let (shown, evs) = turn_events(&mut eng, "I pick the lock.");
        // referee.md: a partial success that booked no cost -> the referee's note, italic, after the scene + SAVING
        // live 12-16: fatigue is never the owed cost and this fixture has no other cost track: the Director is nudged
        let referee = "";
        assert_eq!(shown, format!("{scene}{referee}"));
        let st: Vec<&str> = evs.iter().filter_map(|e| if let Ev::Status(s) = e { Some(s.as_str()) } else { None }).collect();
        assert_eq!(st, [PREPARING, WRITING, SAVING]);
        let last_delta = evs.iter().rposition(|e| matches!(e, Ev::Delta(t) if !t.contains("*Referee:"))).unwrap();
        assert!(evs.iter().position(|e| *e == Ev::Status(SAVING.into())).unwrap() > last_delta, "BOOKKEEP after the scene");
        assert_eq!(crate::core::store::read_to_string(&g.join("JOURNAL.md")).unwrap(), "- T0002 \u{b7} lock\n", "saved before send() returns");
        let n_drawn = pl::drawn(&pl::roll_checks(&plan, pl::seed_from("7"), 3));
        assert!(rng_of(&g).1 == 3 + n_drawn && 3 + n_drawn != 9, "the app patched STATE rng_cursor (the block said 9)");
        let reqs = log.lock().unwrap().clone();
        assert_eq!(reqs.iter().map(role).collect::<Vec<_>>(), ["plan", "narrate", "bookkeep"]);
        assert_eq!(reqs[0]["response_format"], pl::schema_for("openai", None).unwrap());
        assert!(reqs[1].get("response_format").is_none() && reqs[1].get("tools").is_none());
        let sys = |i: usize| log.lock().unwrap()[i]["messages"][0]["content"].as_str().unwrap().to_string();
        let usr = |i: usize| log.lock().unwrap()[i]["messages"][1]["content"].as_str().unwrap().to_string();
        assert!(!eng.s5_full.is_empty() && sys(1).contains(&eng.s5_full), "NARRATE: the FULL s5 on a reduced endpoint");
        assert_ne!(eng.sandbox.stage_text("s5"), eng.s5_full, "the reduced map thins s5 (else this proves nothing)");
        assert!(sys(0).contains(&eng.sandbox.stage_text("resume")[..200]), "PLAN carries resume on a loaded game's first turn");
        assert_eq!(sys(1).matches("FORMATTING \u{2014}").count(), 1, "one formatting paragraph");
        let outs = pl::roll_checks(&plan, pl::seed_from("7"), 3);
        assert!(usr(1).contains(&pl::outcomes_text(&outs)) && usr(1).contains(&pl::dice_line(&outs[0])));
        assert!(usr(2).contains(&pl::rng_note(3, &outs)) && usr(2).contains(&format!("rng_cursor {}", 3 + pl::drawn(&outs))));
        assert!(usr(2).contains(&scene) && !usr(1).contains(&pl::rng_note(3, &outs)));
        assert_eq!(eng.messages, vec![json!({"role": "system", "content": eng.system}), json!({"role": "user", "content": "I pick the lock."}),
            json!({"role": "assistant", "content": format!("{scene}\n\n[saved: vale/STATE.md, vale/JOURNAL.md]")})]);
        let m = last_metrics();
        assert_eq!((m["mode"].as_str(), m["rounds"].as_u64(), m["repair"].as_bool(), m["fallback"].as_bool(), m["saved"].as_bool(),
                    m["block_files"].as_u64(), m["nudge"].as_bool()), (Some("pipeline"), Some(3), Some(false), Some(false), Some(true), Some(2), Some(false)), "{m}");
        assert_eq!(m["roles"].as_object().unwrap().keys().collect::<Vec<_>>(), ["bookkeep", "narrate", "plan"]);
        assert_eq!(m["prose_chars"].as_u64(), Some(scene.chars().count() as u64));

        // 2) bad plan -> one repair round; bookkeep without a block -> one nudge; the last scene rides along
        let (shown, _) = turn_events(&mut eng, "I pick the lock again."); // test 1c: a move the scene shows (no scene repair round)
        assert_eq!(shown, format!("{scene}{referee}"));
        let reqs = log.lock().unwrap().clone();
        assert_eq!(reqs[3..8].iter().map(role).collect::<Vec<_>>(), ["plan", "plan", "narrate", "bookkeep", "bookkeep"]);
        let rm = reqs[4]["messages"].as_array().unwrap();
        assert_eq!(rm[rm.len() - 2], json!({"role": "assistant", "content": "Sure! The hero picks the lock."}));
        assert_eq!(rm[rm.len() - 1]["content"], pl::repair_prompt("Sure! The hero picks the lock.", "no JSON object found"));
        assert_eq!(reqs[7]["messages"].as_array().unwrap().last().unwrap()["content"], crate::memory::memory::app_text("nudge"));
        assert!(usr(3).contains("=== LAST SCENE") && usr(5).contains(scene.trim()));
        assert!(!sys(3).contains(&eng.sandbox.stage_text("resume")[..200]));
        let m = last_metrics();
        assert_eq!((m["repair"].as_bool(), m["fallback"].as_bool(), m["rounds"].as_u64(), m["nudge"].as_bool()), (Some(true), Some(false), Some(5), Some(false)), "{m}");

        // 3) bad twice -> app mode for this turn (scene + save block in one round)
        let (shown, _) = turn_events(&mut eng, "I run.");
        assert_eq!(shown, scene);
        let reqs = log.lock().unwrap().clone();
        assert_eq!(reqs[8..11].iter().map(role).collect::<Vec<_>>(), ["plan", "plan", "app"]);
        assert_eq!(sys(10), eng.system);
        let m = last_metrics();
        assert_eq!((m["mode"].as_str(), m["repair"].as_bool(), m["fallback"].as_bool(), m["saved"].as_bool(), m["rounds"].as_u64()),
                   (Some("pipeline"), Some(true), Some(true), Some(true), Some(3)), "{m}");
        assert_eq!(m["plan_error"], "no JSON object found | after repair: no JSON object found", "{m}");

        // 4) BOOKKEEP fails -> a notice, the scene stands, never an error
        let (shown, evs) = turn_events(&mut eng, "I pick the lock and hide."); // test 1c: the scene shows it (no repair round)
        assert_eq!(shown, scene);
        assert!(evs.iter().any(|e| matches!(e, Ev::Status(s) if s.starts_with("\u{26a0} The GM could not save") && s.contains("boom"))), "{evs:?}");
        assert_eq!(rng_of(&games.join("nope")), (pl::seed_from("nope"), 0, String::new()), "no rng_seed / rng_cursor: the slug, cursor 0");
        crate::core::store::rm_tree(&games);
    }

    #[test]
    fn review_fixes() {
        // review fixes 2026-11-20 (twin of python test_appturn.review_check): one regression per finding
        // 1) an unclosed / cut block never saves a partial @@FILE / @@SECTION; a trailing @@APPEND keeps its text
        let s = json!({"path": "a/S.md", "content": "x\n", "append": false});
        assert_eq!(parse_block("@@SAVE\n@@FILE a/S.md\npart", false), (vec![], vec![json!({"path": "a/S.md", "content": "part", "append": false})]));
        assert_eq!(parse_block("@@SAVE\n@@FILE a/S.md\nx\n@@APPEND a/T.md\ny", false),
                   (vec![s.clone(), json!({"path": "a/T.md", "content": "y", "append": true})], vec![]));
        assert_eq!(parse_block("@@SAVE\n@@FILE a/S.md\nx\n@@END\n", false), (vec![s.clone()], vec![]));
        assert_eq!(parse_block("@@SAVE\n@@FILE a/S.md\nx\n@@END\n", true), (vec![], vec![s.clone()]), "a cut reply: unclosed");
        // 2) @@SECTION <path> <## heading>; one without a '## ' heading is dropped
        assert_eq!(parse_block("@@SAVE\n@@SECTION a/N.md ## npc:x [T1]\n| v | 1 |\n@@SECTION a/N.md no heading\nz\n@@END\n", false),
                   (vec![json!({"path": "a/N.md", "content": "| v | 1 |\n", "append": false, "section": "## npc:x [T1]"})], vec![]));
        // 8) a marker at line start (any block marker; a "**" / "> " lead-in) starts the hidden block, whatever the chunking
        for (text, want) in [("Scene.\n**@@SAVE**\n@@FILE x/S.md\nb\n@@END\n", "Scene.\n"), ("Scene.\n> @@SAVE\n@@FILE x/S.md\nb\n", "Scene.\n"),
                             ("Scene.\n@@FILE x/S.md\nb\n@@END\n", "Scene.\n"), ("Scene.\n  @@APPEND x/T.md\nb\n", "Scene.\n"),
                             ("Scene.\n@@SECTION x/N.md ## a\nb\n", "Scene.\n"), ("Scene.\n@@END\n", "Scene.\n"),
                             ("Talk of @@SAVE mid-line.\n", "Talk of @@SAVE mid-line.\n"),
                             ("**Bold** start\n> a quote\n* item\n", "**Bold** start\n> a quote\n* item\n")] {
            for cut in 1..text.len() {
                let mut f = SaveFilter::default();
                let out = f.feed(&text[..cut]) + &f.feed(&text[cut..]) + &f.finish(false);
                assert_eq!(out, want, "{text:?} cut {cut}");
            }
        }
        // full-1: a change list split across chunks, after a lead-in or mid-line, never reaches the story
        let mut f = SaveFilter::default();
        let shown: String = ["The duel ends.\n\n", "`@", "@CHA", "NGES`\n[{\"op\":\"foe\"}]", "\n"].iter().map(|c| f.feed(c)).collect();
        assert_eq!(shown + &f.finish(false), "The duel ends.\n\n`");
        assert_eq!(f.blocks[0], "@@CHANGES`\n[{\"op\":\"foe\"}]\n");
        let mut f = SaveFilter::default();
        assert_eq!(f.feed("Done. @@CHANGES [1]") + &f.finish(false), "Done.");
        let mut f = SaveFilter::default();
        f.feed("Scene.\n**@@SAVE**\n**@@FILE x/S.md**\nb\n@@END\n");
        f.finish(false);
        assert_eq!(parse_block(&f.blocks[0], f.cuts[0]).0, vec![json!({"path": "x/S.md", "content": "b\n", "append": false})]);
        // 11) a held trailing fence (or backticks) that no block followed is shown at the message end
        for text in ["Scene.\n```", "Scene.\n```\n", "Scene.\n``"] {
            for cut in 1..text.len() {
                let mut f = SaveFilter::default();
                assert_eq!(f.feed(&text[..cut]) + &f.feed(&text[cut..]) + &f.finish(false), text, "cut {cut}");
            }
        }
        let mut f = SaveFilter::default();
        assert_eq!(f.feed("Scene.\n```\n@@SA") + &f.finish(false), "Scene.\n```\n", "the fence shows, a partial marker never");
        // 6) the app writes STATE rng_cursor itself (row replaced / added to the first table / colon form)
        let t = "| field | value |\n|---|---|\n| scene | Gate |\n\n## Notes\nx\n";
        assert_eq!(patch_cursor(t, 12), t.replace("| Gate |\n", "| Gate |\n| rng_cursor | 12 |\n"));
        assert_eq!(patch_cursor(&patch_cursor(t, 12), 40), t.replace("| Gate |\n", "| Gate |\n| rng_cursor | 40 |\n"));
        assert_eq!((patch_cursor("a\nrng_cursor: 3\n", 5), patch_cursor("a\n", 5)), ("a\nrng_cursor: 5\n".into(), "a\nrng_cursor: 5\n".into()));
        // 12) structured output is dropped only on a 400/422 that names the format
        assert!(schema_rejected("API 400 Bad Request: response_format is not supported") && schema_rejected("API 422 Unprocessable Entity: bad json_schema"));
        assert!(!schema_rejected("API 500 Internal Server Error: response_format") && !schema_rejected("API 400 Bad Request: invalid api key"));
        assert!(!schema_rejected("network error: format"));

        let games = temp_games("review");
        let g = games.join("vale");
        crate::core::store::create_dir_all(&g.join("TURNS")).unwrap();
        crate::core::store::create_dir_all(&games.join("other")).unwrap();
        crate::core::store::write(&g.join("STATE.md"), STATE).unwrap();
        let npcs = "# NPCS\n## npc:nella-saye [T0000]\n| voice | dry |\n## npc:elias-renn [T0000]\n| voice | loud |\n";
        crate::core::store::write(&g.join("NPCS.md"), npcs).unwrap();
        let scene = "Rain falls on the mill.\n".repeat(20);
        let cut = |chunks: &[&str]| oai_reply(chunks, &[]).replace("data: [DONE]",
            &format!("data: {}\n\ndata: [DONE]", json!({"choices": [{"delta": {}, "finish_reason": "length"}]})));
        let state_block = format!("@@SAVE\n@@FILE vale/STATE.md\n{STATE}@@END\n");
        let bad = "@@SAVE\n@@FILE ../../x.md\nx\n@@END\n";
        let (url, log) = serve_log(vec![
            cut(&[&scene, "@@SAVE\n@@APPEND vale/JOURNAL.md\n- T1\n@@FILE vale/STATE.md\n| scene | Ga"]), oai_reply(&[&state_block], &[]),
            oai_reply(&[&scene, "@@SAVE\n@@FILE vale/NPCS.md\n## npc:nella-saye [T0002]\n| voice | warm |\n@@FILE ../../x.md\nx\n@@END\n"], &[]),
            oai_reply(&["@@SAVE\n@@SECTION vale/NPCS.md ## npc:nella-saye [T0002]\n| voice | warm |\n@@END\n"], &[]),
            oai_reply(&[&scene, bad], &[]), oai_reply(&[bad], &[]),
            oai_reply(&[&scene, "@@SAVE\n@@APPEND TURNS/0004.md\nt4\n@@FILE other/STATE.md\nx\n@@FILE vael/STATE.md\nx\n@@END\n"], &[]),
            oai_reply(&["Noted."], &[]),
            oai_reply(&[], &[]), oai_reply(&["@@SAVE\n@@APPEND vale/JOURNAL.md\nx\n@@END\n"], &[]),
            oai_reply(&[&scene, "@@SAVE\n@@APPEND vale/JOURNAL.md\nx\n@@END\n"], &[("list_dir", json!({"path": "vale"}))]), oai_reply(&[], &[]),
            format!("data: {}\n\n", json!({"error": {"message": "stream died"}})),
        ]);
        let mut eng = Engine::new(app_cfg(&games, url));
        eng.loaded = Some(g.clone());
        let last_user = |i: usize| log.lock().unwrap()[i]["messages"].as_array().unwrap().last().unwrap()["content"].as_str().unwrap_or("").to_string();
        let notes = |evs: &[Ev]| evs.iter().filter_map(|e| match e { Ev::Status(s) if s.starts_with('\u{26a0}') => Some(s.clone()), _ => None }).collect::<Vec<_>>();
        // 1) a reply cut at the token limit: its unclosed @@FILE is never saved -> one retry nudge that names it
        let (shown, _) = turn_events(&mut eng, "I open the gate.");
        assert_eq!(shown, scene);
        assert_eq!(unclocked(&crate::core::store::read_to_string(&g.join("STATE.md")).unwrap()), STATE);
        assert_eq!(crate::core::store::read_to_string(&g.join("JOURNAL.md")).unwrap(), "- T1\n", "the closed APPEND before it is saved");
        let retry = last_user(1);
        assert!(retry.starts_with("[engine] Part of the save failed") && retry.contains("vale/STATE.md: the save block was cut off"), "{retry}");
        // 2b) FILES labels the NPC card as an excerpt
        assert!(last_user(0).contains("----- EXCERPT of vale/NPCS.md (npc:nella-saye) \u{2014} change it with @@SECTION, never @@FILE -----"));
        // 2c + 4) an excerpt overwrite is refused, an illegal path is an error (neither counted); the retry's @@SECTION works
        let w0 = eng.sandbox.writes();
        let (_, evs) = turn_events(&mut eng, "I greet Nella.");
        let retry = last_user(3);
        assert!(retry.contains("refused: vale/NPCS.md would shrink") && retry.contains("@@SECTION") && retry.contains("../../x.md"), "{retry}");
        assert!(notes(&evs).is_empty(), "the retry fixed it: no notice");
        // distinct-npcs.md: each card gains its type row; the rest is the section write
        let typed = crate::core::store::read_to_string(&g.join("NPCS.md")).unwrap();
        assert_eq!(typed.matches("| type | ").count(), 2, "{typed}");
        let untyped: String = typed.split_inclusive('\n').filter(|l| !l.starts_with("| type | ")).collect();
        assert_eq!(untyped, npcs.replace("## npc:nella-saye [T0000]\n| voice | dry |", "## npc:nella-saye [T0002]\n| voice | warm |"));
        assert_eq!(eng.sandbox.writes(), w0 + 1, "only the section write counts");
        let m = last_metrics();
        assert_eq!((m["saved"].as_bool(), m["block_files"].as_u64(), m["nudge"].as_bool()), (Some(true), Some(1), Some(true)), "{m}");
        // 4) errors the retry does not fix -> one notice; nothing saved -> saved false
        let (_, evs) = turn_events(&mut eng, "I wait.");
        let n = notes(&evs);
        assert!(n.len() == 1 && n[0].starts_with("\u{26a0} Part of this turn's save failed"), "{n:?}");
        assert_eq!((last_metrics()["saved"].as_bool(), last_metrics()["block_files"].as_u64()), (Some(false), Some(0)));
        // 3) stray / typo paths on a play turn: no campaign prefix -> into the campaign; another folder -> refused
        turn_events(&mut eng, "I look.");
        assert_eq!(crate::core::store::read_to_string(&g.join("TURNS/0004.md")).unwrap(), "t4\n");
        assert!(!crate::core::store::exists(&games.join("other/STATE.md")) && !games.join("vael").exists());
        assert_eq!(eng.sandbox.campaign().map(|c| c.file_name().unwrap().to_owned()), Some("vale".into()));
        // 5) an empty reply is never an empty assistant message: STUCK shown + kept; one after tool rounds is silent
        assert_eq!(turn_events(&mut eng, "I nap.").0, STUCK);
        assert_eq!(turn_events(&mut eng, "I count.").0, scene);
        assert!(eng.messages.iter().filter(|m| m["role"] == "assistant")
            .all(|m| m["content"].as_str().is_some_and(|c| !c.trim().is_empty()) || m.get("tool_calls").is_some()), "{:?}", eng.messages);
        // 10) a failed call leaves LAST SCENE as it was; no commit nudge after it
        eng.last_scene = "before".into();
        let before = log.lock().unwrap().len();
        assert!(eng.send("I run.", &mut |_| {}).is_err());
        assert_eq!((eng.last_scene.as_str(), log.lock().unwrap().len()), ("before", before + 1));

        // 5) pipeline: an empty NARRATE skips BOOKKEEP with a notice; 6) a huge rng_cursor restarts the dice at 0
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/pipeline_vectors.json")).unwrap();
        crate::core::store::write(&g.join("STATE.md"), format!("{STATE}| rng_cursor | 99999999999 |\n")).unwrap();
        let (url, log) = serve_log(vec![oai_reply(&[&v["plan"].to_string()], &[]), oai_reply(&[], &[])]);
        let mut cfg = app_cfg(&games, url);
        cfg.turn_mode = "pipeline".into();
        let mut eng = Engine::new(cfg);
        eng.loaded = Some(g.clone());
        assert_eq!(rng_of(&g).1, 0);
        assert_eq!(rng_of(&g).2, "99999999999");
        let (_, evs) = turn_events(&mut eng, "I wait.");
        assert_eq!(notes(&evs), [crate::memory::memory::app_text("rng_reset").replace("{cursor}", "99999999999"), crate::memory::memory::app_text("no_scene").to_string()]);
        assert_eq!(log.lock().unwrap().len(), 2, "plan + narrate, no bookkeep");
        assert_eq!(eng.messages.last().unwrap(), &json!({"role": "assistant", "content": STUCK}));
        crate::core::store::write(&g.join("STATE.md"), format!("{STATE}| rng_cursor | \u{ff13} |\n")).unwrap();
        assert_eq!((rng_of(&g).1, rng_of(&g).2), (0, String::new()), "ascii digits only");

        // 9) Converse: a failed call leaves user/assistant alternation (STUCK closes the turn), and no nudge follows
        let mut cfg = app_cfg(&games, String::new());
        (cfg.provider, cfg.model, cfg.aws_region) = ("bedrock".into(), "qwen.qwen3-next-80b".into(), "bad region".into());
        let mut eng = Engine::new(cfg);
        assert!(eng.send("I go.", &mut |_| {}).is_err());
        let roles: Vec<&str> = eng.messages.iter().filter_map(|m| m["role"].as_str()).collect();
        assert_eq!(roles, ["user", "assistant"]);
        assert_eq!(eng.messages[1]["content"], json!([{"text": STUCK}]));
        crate::core::store::rm_tree(&games);
    }

    #[test]
    fn model_calls_have_no_30s_total_timeout() {
        // reqwest blocking's default is 30 s; every model call must use http_client() (connect 15 s, idle HTTP_IDLE)
        assert!(HTTP_IDLE.as_secs() >= 300 && HTTP_CONNECT.as_secs() == 15);
        let banned = concat!("blocking::Client", "::new()");
        for (name, src) in [("engine.rs", include_str!("engine.rs")), ("bedrock.rs", include_str!("bedrock.rs")),
                            ("suggest.rs", include_str!("../ai/suggest.rs")), ("ollama.rs", include_str!("../ai/ollama.rs"))] {
            let n = src.matches(banned).count();
            assert_eq!(n, if name == "engine.rs" { 1 } else { 0 }, "{name}: a model call on the default 30 s client");
        }
    }

    #[test]
    fn ollama_native_chat() {
        // stage 3: an Ollama server gets native /api/chat (num_ctx, keep_alive, think false), NDJSON with tool calls,
        // one pre-flight and one post-flight notice per session, metrics ctx + prompt_tokens
        let games = temp_games("oll");
        let nd = |vs: &[Value]| vs.iter().map(|v| format!("{v}\n")).collect::<String>();
        let falls = "falls.\n".repeat(60); // >= opening_min shown: no opening round
        let block = format!("{falls}@@SAVE\n@@FILE vale/STATE.md\n{STATE}@@END\n");
        let again = format!("Again.\n@@SAVE\n@@FILE vale/STATE.md\n{STATE}@@END\n");
        let (url, log) = serve_log(vec![
            nd(&[json!({"message": {"role": "assistant", "content": "One moment."}, "done": false}),
                 json!({"message": {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "list_dir", "arguments": {"path": "."}}}]}, "done": false}),
                 json!({"message": {"role": "assistant", "content": ""}, "done": true, "prompt_eval_count": 30000, "eval_count": 12})]),
            nd(&[json!({"message": {"role": "assistant", "content": "Rain "}, "done": false}),
                 json!({"message": {"role": "assistant", "content": block}, "done": false}),
                 json!({"done": true, "prompt_eval_count": 100, "eval_count": 40})]),
            nd(&[json!({"message": {"content": again}, "done": false}), json!({"done": true, "prompt_eval_count": 50})]),
        ]);
        crate::ai::ollama::remember(&crate::ai::ollama::root(&url), true);
        let mut cfg = app_cfg(&games, url);
        (cfg.ollama_num_ctx, cfg.max_tokens) = (4096, 777);
        let mut eng = Engine::new(cfg);
        let run = |eng: &mut Engine, said: &str| {
            let (mut buf, mut mark, mut notes) = (String::new(), 0, Vec::new());
            eng.send(said, &mut |ev| match ev {
                Ev::Mark => mark = buf.len(),
                Ev::Delta(t) => buf.push_str(&t),
                Ev::Discard => buf.truncate(mark),
                Ev::Status(s) => if s.starts_with('⚠') { notes.push(s) },
            }).unwrap();
            (buf, notes)
        };
        let (shown, notes) = run(&mut eng, "Begin.");
        assert_eq!(shown, format!("Rain {falls}"));
        assert!(notes.len() == 2 && notes[0].contains("Settings") && notes[1].contains("cut the prompt"), "{notes:?}");
        assert_eq!(crate::core::store::read_to_string(&games.join("vale/STATE.md")).unwrap(), STATE);
        let m = last_metrics();
        assert_eq!((m["ctx"].as_u64(), m["prompt_tokens"].as_u64(), m["rounds"].as_u64()), (Some(4096), Some(30000), Some(2)), "{m}");
        let reqs = log.lock().unwrap().clone();
        let r = &reqs[0];
        assert_eq!(r["_path"], "/api/chat");
        assert_eq!(r["options"], json!({"num_ctx": 4096, "num_predict": 777}));
        assert_eq!((r["keep_alive"].as_str(), r["think"].as_bool(), r["model"].as_str()), (Some("30m"), Some(false), Some("m")));
        let names: Vec<&str> = r["tools"].as_array().unwrap().iter().map(|t| t["function"]["name"].as_str().unwrap()).collect();
        assert_eq!(names, ["read_file", "list_dir"]);
        assert_eq!(r["messages"][0]["role"], "system");
        let m2 = reqs[1]["messages"].as_array().unwrap();
        assert_eq!(m2[m2.len() - 2]["tool_calls"], json!([{"function": {"name": "list_dir", "arguments": {"path": "."}}}]));
        assert_eq!((m2[m2.len() - 1]["role"].as_str(), m2[m2.len() - 1]["tool_name"].as_str()), (Some("tool"), Some("list_dir")));
        assert_eq!(eng.messages[2]["tool_calls"][0]["function"]["arguments"], "{\"path\":\".\"}");
        let (_, notes) = run(&mut eng, "Again.");
        assert!(notes.is_empty(), "notices are once per session: {notes:?}");
        crate::core::store::rm_tree(&games);
    }

    #[test]
    fn app_mode_loop_guard() {
        // a model that re-reads forever stops after STRIKES refused calls, then the nudge's fresh budget
        let games = temp_games("loop");
        crate::core::store::create_dir_all(&games.join("vale")).unwrap();
        crate::core::store::write(&games.join("vale/STATE.md"), STATE).unwrap();
        let read = oai_reply(&[], &[("read_file", json!({"path": "vale/STATE.md"}))]);
        let n = 2 * crate::core::tools::STRIKES + 1;
        let mut eng = Engine::new(app_cfg(&games, serve(vec![read; n])));
        eng.loaded = Some(games.join("vale"));
        eng.sandbox.dispatch("append_file", &json!({"path": "vale/NOTE.md", "content": "n"})); // a campaign: the nudge runs
        let (shown, _) = turn(&mut eng, "I wait.");
        assert_eq!(shown, STUCK);
        assert_eq!(last_metrics()["rounds"].as_u64(), Some(n as u64));
        crate::core::store::rm_tree(&games);
    }

    /// phase2-app-mode.md: CODE FACTS + ROLLS + time ask in the turn's MEMORY block, the GM's minutes / action_kind /
    /// practice rows taken out of its save block, world_date guarded, the code-owned commit. Twin: python test_phase2.
    #[test]
    fn app_mode_phase2() {
        register_facts();
        let games = temp_games("phase2");
        let g = games.join("vale");
        std::fs::create_dir_all(&g).unwrap();
        let w = |n: &str, t: &str| std::fs::write(g.join(n), t).unwrap();
        w("CAMPAIGN.md", "| field | value |\n|---|---|\n| epoch | Year 312 |\n| difficulty | fair |\n");
        w("STATE.md", "| field | value |\n|---|---|\n| character_id | mira |\n| last_turn | T0002 |\n| absolute_day | 3 |\n\
                       | world_date | Year 312 \u{b7} 1/4 \u{b7} 08:00 |\n| position | location=Old Mill |\n| tracks | health=4/8 |\n");
        w("CHARACTER.md", "# Mira\n\n## Skills\n| skill | rating |\n|---|---|\n| Swords | 1 |\n");
        let block = "@@SAVE\n@@ROW vale/STATE.md\n| last_turn | T0003 |\n| world_date | Day of Wolves |\n| minutes | 90 |\n\
                     | action_kind | travel_local |\n| practice | Swords |\n@@APPEND vale/JOURNAL.md\n- T0003 \u{b7} road\n@@END\n";
        let (s1, s2) = ("The road bends.\n".repeat(20), "A pause.\n".repeat(20));
        let (url, log) = serve_log(vec![
            oai_reply(&[&s1, block], &[]),
            oai_reply(&[&s2, "@@SAVE\n@@ROW vale/STATE.md minutes\n30\n@@ROW vale/STATE.md\n| action_kind | none |\n@@END\n"], &[]),
            oai_reply(&["ok"], &[]), // only time rows: nothing saved -> the commit nudge (python's fake answers it too)
            // phase6-update-audit.md #1 + #4: the narrated /train note reports the practice again; a hunger op
            oai_reply(&[&"You drill.
".repeat(20), "@@SAVE
@@ROW vale/STATE.md
| practice | Swords |
@@APPEND vale/JOURNAL.md
- drill
                       @@CHANGES
[{\"op\":\"stat\",\"key\":\"hunger\",\"delta\":-40,\"why\":\"ate\"}]
@@END
"], &[]),
        ]);
        let (save, _) = crate::core::store::open_campaign(&g).unwrap();
        let mut eng = Engine::new(app_cfg(&games, url));
        eng.loaded = Some(g.clone());
        let t0 = crate::core::clock::now(&g);
        let mut notes = Vec::new();
        eng.send("I walk to the ford.", &mut |ev| if let Ev::Status(s) = ev { notes.push(s) }).unwrap();
        let reqs = log.lock().unwrap().clone();
        assert_eq!(reqs.len(), 1, "one call, no nudge: {notes:?}");
        let sent = reqs[0]["messages"].as_array().unwrap().last().unwrap()["content"].as_str().unwrap().to_string();
        let ask = crate::memory::memory::app()["phase2"]["time_ask"].as_str().unwrap();
        assert!(sent.contains("CODE FACTS (kept by the app") && sent.contains(ask), "{sent}");
        assert!(sent.find("=== end MEMORY ===").unwrap() > sent.find(ask).unwrap(), "{sent}");
        assert!(sent.contains("ROLLS (computed by the app") && sent.contains("Wounded (4/8"), "hero-check shift: {sent}");
        assert_eq!(crate::core::clock::now(&g), t0 + 90);
        let st = crate::core::store::read_to_string(&g.join("STATE.md")).unwrap();
        assert!(!st.contains("| minutes |") && !st.contains("| action_kind |") && !st.contains("| practice |"), "{st}");
        assert!(!st.contains("Day of Wolves") && st.contains(&format!("| world_date | {} |", crate::core::clock::state_fields(&g).0)), "{st}");
        assert!(st.contains("| last_turn | T0003 |"));
        assert!(crate::core::store::read_to_string(&g.join("PRACTICE.md")).unwrap().to_lowercase().contains("swords"));
        assert_eq!(crate::core::store::read_to_string(&g.join("JOURNAL.md")).unwrap().matches("road").count(), 1);
        let (t1, sys0) = (crate::core::clock::now(&g), eng.system.clone());
        turn(&mut eng, "What did I just say? (OOC)");
        assert_eq!(crate::core::clock::now(&g), t1, "action_kind none = 0 minutes (the bare-value @@ROW form taken out too)");
        assert!(!crate::core::store::read_to_string(&g.join("STATE.md")).unwrap().contains("| minutes |"));
        assert_eq!(eng.system, sys0, "the cached system prompt never changes per turn");
        let r = code_command(&g, "/train", "swords 1 hour", "").unwrap();
        let (led, hv) = (crate::core::store::read_to_string(&g.join("PRACTICE.md")).unwrap(), crate::world::needs::values(&g));
        turn(&mut eng, &r);
        assert_eq!(crate::core::store::read_to_string(&g.join("PRACTICE.md")).unwrap(), led, "a code note's practice is logged once (#1)");
        assert_eq!(crate::world::needs::values(&g), hv, "an AI op never moves a need (#4)");
        let keep = json!({"op": "field", "file": "STATE.md", "key": "tracks", "value": format!("health=4/8, hunger={}/100", hv.hunger)});
        assert!(crate::world::needs::guard(&[crate::core::records::J::from(&keep)], &g).is_empty(), "a tracks rewrite that keeps the needs is fine");
        drop(save);
        crate::core::store::rm_tree(&games);
    }

    #[test]
    fn speed_pass_attached_reads_and_rows() {
        // live Bedrock Qwen (2026-11-20): 21-23 rounds of topic/read_file per turn and a nudge every turn. A read of a
        // file FILES already holds costs no read and no strike; @@ROW sets single STATE rows. Twin: python speed_check.
        let games = temp_games("speed");
        let g = games.join("vale");
        crate::core::store::create_dir_all(&g).unwrap();
        crate::core::store::write(&g.join("STATE.md"), format!("{STATE}| last_turn | T0001 |\n| scene | Dup |\n")).unwrap();
        let rows = "@@SAVE\n@@ROW vale/STATE.md\n| last_turn | T0002 |\n| scene | Mill |\n| field | value |\n|---|---|\n\
                    | backdrop | village |\n@@ROW vale/STATE.md open_decision\nopen the gate?\n@@END\n";
        let scene = "The mill wheel turns.\n".repeat(20);
        let (url, log) = serve_log(vec![
            oai_reply(&[], &[("read_file", json!({"path": "vale/STATE.md"})), ("read_file", json!({"path": "games/Vale/THREADS.md"}))]),
            oai_reply(&[&scene, rows], &[]),
        ]);
        let mut eng = Engine::new(app_cfg(&games, url));
        eng.loaded = Some(g.clone());
        let (shown, _) = turn(&mut eng, "I look.");
        assert_eq!(shown, scene);
        let reqs = log.lock().unwrap().clone();
        let tool_msgs: Vec<String> = reqs[1]["messages"].as_array().unwrap().iter().filter(|m| m["role"] == "tool")
            .map(|m| m["content"].as_str().unwrap().to_string()).collect();
        assert_eq!(tool_msgs[0], crate::memory::memory::app_text("attached").replace("{path}", "vale/STATE.md"));
        assert!(tool_msgs[1].starts_with("ERROR: not a file"), "a file FILES does not hold is read as before");
        assert!(!eng.sandbox.looping(), "no strike");
        assert_eq!(unclocked(&crate::core::store::read_to_string(&g.join("STATE.md")).unwrap()),
                   "| field | value |\n|---|---|\n| scene | Mill |\n| present | Nella Saye |\n| position | location=Old Mill |\n\
                    | last_turn | T0002 |\n| backdrop | village |\n| open_decision | open the gate? |\n");
        let m = last_metrics();
        assert_eq!((m["rounds"].as_u64(), m["nudge"].as_bool(), m["saved"].as_bool(), m["block_files"].as_u64()),
                   (Some(2), Some(false), Some(true), Some(2)), "{m}");
        assert_eq!(eng.sandbox.attached(), vec!["vale/state.md".to_string()]);
        // a stray @@ROW line never shows; patch_row keeps a table with blank lines in it one table; pointers cut
        let mut f = SaveFilter::default();
        assert_eq!(f.feed("Done.\n@@ROW a/STATE.md\n| x | 1 |\n"), "Done.\n");
        assert_eq!(f.finish(false), "");
        assert_eq!(crate::core::tools::patch_row("| field | value |\n\n|---|---|\n\n| a | 1 |\n\n# note\n", "b", "2"),
                   "| field | value |\n\n|---|---|\n\n| a | 1 |\n| b | 2 |\n\n# note\n");
        assert_eq!(cut_pointers("see `x.md` [topic `x`] and [topic `y`]. [topic `bad\n`] [topic `z"),
                   "see `x.md` and. [topic `bad\n`] [topic `z");
        crate::core::store::rm_tree(&games);
    }

    #[test]
    fn save_filter_story_tidy() {
        // paid run 12-16, every chunking: a planning note before a --- rule goes, a heading loses its turn id, real
        // prose / markers unchanged. Twin: python engine._filter_check.
        let cases = [("Good, Qin Shou is ready. Now for the world.\n\n---\n\nA petal drifts.\n\nMore.\n", "A petal drifts.\n\nMore.\n"),
                     ("## T0004 – A Slow Morning\n\nYou sit.\n", "## A Slow Morning\n\nYou sit.\n"),
                     ("You sit.\n\n### T0005\nRain.\n", "You sit.\n\nRain.\n"),
                     ("## T-Rex Hunt\n\nRain.\n\n---\n", "## T-Rex Hunt\n\nRain.\n\n---\n"),
                     ("Rain.\n\nThe gate opens.\n\n---\nEnd.\n", "Rain.\n\nThe gate opens.\n\n---\nEnd.\n"),
                     ("Short.\n", "Short.\n"), ("Short.", "Short."),
                     ("Done.\n@@SAVE\n@@FILE a/S.md\nb\n@@END\n", "Done.\n")];
        for (text, want) in cases {
            for cut in (1..text.len()).filter(|c| text.is_char_boundary(*c)) {
                let mut f = SaveFilter::default();
                let got = f.feed(&text[..cut]) + &f.feed(&text[cut..]) + &f.finish(false);
                assert_eq!(got, want, "{text:?} cut {cut}");
            }
        }
        let mut f = SaveFilter::default();   // each message decides its own first paragraph
        let got = f.feed("Plan.\n\n---\n\nA.\n\nB.\n") + &f.finish(false) + &f.feed("Note.\n\n***\nC.\n") + &f.finish(false);
        assert_eq!(got, "A.\n\nB.\nC.\n");
    }

    #[test]
    fn save_filter_never_shows_a_marker() {
        let text = "A line.\nTalk of @@SAVE mid-line.\n  @@SAVE\n@@FILE x/S.md\nbody\n@@END\n";
        for cut in 1..text.len() {
            let mut f = SaveFilter::default();
            let out = f.feed(&text[..cut]) + &f.feed(&text[cut..]);
            f.finish(false);
            assert_eq!(out, "A line.\nTalk of @@SAVE mid-line.\n", "cut {cut}");
            assert_eq!(f.blocks, ["  @@SAVE\n@@FILE x/S.md\nbody\n@@END\n"]);
        }
        // a code fence wrapping the block never shows (every cut point); a fence anywhere else is prose
        let body = "@@SAVE\n@@FILE x/S.md\nbody\n@@END\n```\n";
        let cases = [(format!("Scene.\n```text\n{body}"), "Scene.\n", true), (format!("Scene.\n  ```\n{body}"), "Scene.\n", true),
                     ("A\n```\ncode\n```\nB\n".to_string(), "A\n```\ncode\n```\nB\n", false),
                     ("A\n```\n@@ talk\n".to_string(), "A\n```\n@@ talk\n", false),
                     (format!("A\n``` not a fence\n{body}"), "A\n``` not a fence\n", true)];
        for (text, want, blk) in &cases {
            for cut in 1..text.len() {
                for cut2 in [cut, (cut + 3).min(text.len())] {
                    let mut f = SaveFilter::default();
                    let out = f.feed(&text[..cut]) + &f.feed(&text[cut..cut2]) + &f.feed(&text[cut2..]);
                    f.finish(false);
                    assert_eq!(out, *want, "{text:?} cut {cut} {cut2}");
                    assert_eq!(f.blocks, if *blk { vec![body.to_string()] } else { vec![] }, "{text:?} cut {cut}");
                }
            }
        }
        assert_eq!(parse_block(body, false), (vec![json!({"path": "x/S.md", "content": "body\n", "append": false})], vec![]));
        let mut f = SaveFilter::default();
        assert_eq!(f.feed("The end.\n@@SA"), "The end.\n");
        f.finish(false);
        assert!(f.blocks.is_empty());
        assert_eq!(f.feed("@@ talk"), "@@ talk", "a line that can no longer become @@SAVE is shown");
        assert_eq!(parse_block("@@SAVE\n@@FILE a/S.md\nx\n@@ not a marker\n@@APPEND a/T.md\ny\n@@FILE \nz\n", false), (vec![
            json!({"path": "a/S.md", "content": "x\n@@ not a marker\n", "append": false}),
            json!({"path": "a/T.md", "content": "y\n", "append": true})], vec![]), "unclosed block: parse what is there; no-path entry dropped");
    }

    #[test]
    fn app_files_section_is_capped() {
        let g = temp_games("cap").join("camp");
        crate::core::store::create_dir_all(&g.join("TURNS")).unwrap();
        crate::core::store::write(&g.join("STATE.md"), STATE).unwrap();
        crate::core::store::write(&g.join("THREADS.md"), "t".repeat(30000)).unwrap(); // over the cap alone: skipped
        for n in 1..10 { crate::core::store::write(&g.join(format!("TURNS/{n:04}.md")), n.to_string().repeat(5000)).unwrap(); }
        let cap = crate::memory::memory::app()["files"]["cap"].as_u64().unwrap() as usize;
        let fs = crate::memory::memory::files_section(&g, &[], "files");
        assert!(fs.chars().count() <= cap && fs.contains("camp/STATE.md") && !fs.contains("THREADS.md"));
        let got: Vec<&str> = fs.lines().filter(|l| l.starts_with("----- camp/TURNS/")).collect();
        assert_eq!(got, ["----- camp/TURNS/0009.md -----", "----- camp/TURNS/0008.md -----", "----- camp/TURNS/0007.md -----"]); // token-cuts.md cut 5: 16K cap
        crate::core::store::write(&g.join("STATE.md"), format!("{}\n", "s".repeat(99)).repeat(cap / 100 + 10)).unwrap();
        let fs = crate::memory::memory::files_section(&g, &[], "files");
        assert!(fs.contains("camp/STATE.md"), "STATE is never skipped");
        assert!(fs.matches(&"s".repeat(99)).count() * 100 <= cap * 2 / 3, "cut 5: STATE gets 2/3 of the cap, lines in order");
        crate::core::store::rm_tree(&g.parent().unwrap());
    }

    const SCENE: [&str; 4] = ["Rain **hammers** the roof. ", "\u{201c}Who's there?\u{201d} ", "she whispers.\n\n", "[roll 9 \u{2014} success]"];

    fn run(eng: &mut Engine) -> (String, usize) {
        let (mut buf, mut mark, mut deltas) = (String::new(), 0, 0);
        eng.send("look around", &mut |ev| match ev {
            Ev::Mark => mark = buf.len(),
            Ev::Delta(t) => {
                buf.push_str(&t);
                deltas += 1;
            }
            Ev::Discard => buf.truncate(mark),
            Ev::Status(_) => {}
        })
        .unwrap();
        (buf, deltas)
    }

    #[test]
    fn anthropic_and_openai_stream_end_to_end() {
        let ev = |v: serde_json::Value| format!("event: x\ndata: {v}\n\n");
        // ---- Anthropic
        let a1 = [
            ev(json!({"type":"content_block_start","index":0,"content_block":{"type":"text","text":""}})),
            ev(json!({"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":"Let me check the save."}})),
            ev(json!({"type":"content_block_start","index":1,"content_block":{"type":"tool_use","id":"t1","name":"list_dir","input":{}}})),
            ev(json!({"type":"content_block_delta","index":1,"delta":{"type":"input_json_delta","partial_json":"{\"path\": \"@skill"}})),
            ev(json!({"type":"content_block_delta","index":1,"delta":{"type":"input_json_delta","partial_json":"/rpg-engine\"}"}})),
            ev(json!({"type":"message_delta","delta":{"stop_reason":"tool_use"}})),
        ]
        .concat();
        let a2: String = std::iter::once(ev(json!({"type":"content_block_start","index":0,"content_block":{"type":"text","text":""}})))
            .chain(SCENE.iter().map(|t| ev(json!({"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":t}}))))
            .chain(std::iter::once(ev(json!({"type":"message_stop"}))))
            .collect();
        let _g = ENV_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        std::env::set_var("ANTHROPIC_BASE_URL", serve(vec![a1, a2]));
        let mut cfg = Config::default();
        cfg.provider = "anthropic".into();
        cfg.model = "m".into();
        cfg.anthropic_api_key = "x".into();
        cfg.turn_mode = "tools".into(); // classic path: byte-for-byte today's behaviour
        let mut eng = Engine::new(cfg.clone());
        let (shown, deltas) = run(&mut eng);
        std::env::remove_var("ANTHROPIC_BASE_URL");
        assert_eq!(shown, SCENE.concat());
        assert!(deltas >= SCENE.len());
        // tool ran with the reassembled input, and history holds tool_use + tool_result
        let tu = &eng.messages[1]["content"][1];
        assert_eq!((tu["type"].as_str(), tu["input"]["path"].as_str()), (Some("tool_use"), Some("@skill/rpg-engine")));
        assert_eq!(eng.messages[2]["content"][0]["type"], "tool_result");
        // v2-C: one metrics line for the turn, with the right counts
        let m: serde_json::Value = serde_json::from_str(&crate::core::metrics::LAST.with(|l| l.borrow().clone())).unwrap();
        assert_eq!((m["app"].as_str(), m["provider"].as_str(), m["rounds"].as_u64()), (Some("rust"), Some("anthropic"), Some(2)));
        assert_eq!((m["tools"].clone(), m["nudge"].as_bool(), m["saved"].as_bool()), (json!(["list_dir"]), Some(false), Some(false)));
        assert_eq!(m["prose_chars"].as_u64(), Some(SCENE.concat().chars().count() as u64));
        assert_eq!(m["scene"], "");
        assert!(m["prompt_chars_max"].as_u64().unwrap() > 0 && m["secs"].is_number() && m["ts"].as_str().unwrap().contains('T'));

        // ---- OpenAI-compatible
        let d = |v: serde_json::Value| format!("data: {v}\n\n");
        let o1 = [
            d(json!({"choices":[{"delta":{"content":"One moment."}}]})),
            d(json!({"choices":[{"delta":{"tool_calls":[{"index":0,"id":"c1","function":{"name":"list_dir","arguments":"{\"pa"}}]}}]})),
            d(json!({"choices":[{"delta":{"tool_calls":[{"index":0,"function":{"arguments":"th\": \"@skill/rpg-engine\"}"}}]}}]})),
            d(json!({"choices":[]})),
            "data: [DONE]\n\n".to_string(),
        ]
        .concat();
        let o2: String = SCENE
            .iter()
            .map(|t| d(json!({"choices":[{"delta":{"content":t}}]})))
            .chain(std::iter::once("data: [DONE]\n\n".to_string()))
            .collect();
        cfg.provider = "openai".into();
        cfg.base_url = serve(vec![o1, o2]);
        let mut eng = Engine::new(cfg);
        let (shown, deltas) = run(&mut eng);
        assert_eq!(shown, SCENE.concat());
        assert!(deltas >= SCENE.len());
        assert_eq!(eng.messages[2]["tool_calls"][0]["function"]["arguments"], "{\"path\": \"@skill/rpg-engine\"}");
        assert_eq!(eng.messages[3]["role"], "tool");
    }

    #[test]
    fn tool_loop_is_capped() {
        // problem 3: a model that re-reads the same file forever stops at MAX_ROUNDS; repeats get REPEAT
        crate::core::tools::selftest();
        // openai path: its base_url is per-config (the anthropic env var would race the other stream test)
        let looping = format!("data: {}\n\ndata: [DONE]\n\n",
            json!({"choices":[{"delta":{"tool_calls":[{"index":0,"id":"c1","function":{"name":"read_file","arguments":"{\"path\": \"x/STATE.md\"}"}}]}}]}));
        let mut cfg = Config::default();
        (cfg.provider, cfg.model, cfg.base_url) = ("openai".into(), "m".into(), serve(vec![looping; 1 + crate::core::tools::STRIKES]));
        cfg.turn_mode = "tools".into();
        let mut eng = Engine::new(cfg);
        let (shown, _) = run(&mut eng);
        assert_eq!(shown, STUCK);
        let results: Vec<&str> = eng.messages.iter().filter(|m| m["role"] == "tool")
            .filter_map(|m| m["content"].as_str()).collect();
        assert_eq!(results.len(), 1 + crate::core::tools::STRIKES);
        assert!(results[1..].iter().all(|r| *r == crate::core::tools::repeat()), "{:?}", &results[..2]);
        assert_eq!(eng.messages.last().unwrap(), &json!({"role":"assistant","content":STUCK}));
    }

    #[test]
    fn speed_paragraph_and_switches() {
        assert!(build_system("core").contains("SPEED — every tool call is a round trip the player waits for, so use as FEW tool calls as possible: read what you need, then commit ALL of the step's file changes in ONE save call (files = [{path, content, append}]) — one save per turn, as few saves as possible during setup. Use write_file / append_file only for a single stray file. Speed is about tool calls, NEVER about the story: always write the full, rich scene the moment deserves, with the same length and detail as without this rule. After the save, write nothing more."));
        // a campaign the memory step can recall from (the memory vectors' fixture)
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/memory_vectors.json")).unwrap();
        let games = std::env::temp_dir().join(format!("rpg-switch-{}", std::process::id()));
        crate::core::store::rm_tree(&games);
        for (rel, text) in v["fixture"].as_object().unwrap() {
            let p = games.join("camp").join(rel);
            crate::core::store::create_dir_all(&p.parent().unwrap()).unwrap();
            crate::core::store::write(&p, text.as_str().unwrap()).unwrap();
        }
        let reply = || format!("data: {}\n\ndata: [DONE]\n\n", json!({"choices":[{"delta":{"content":"Rain falls."}}]}));
        let big = "x".repeat(5000);
        let run_turn = |memory: &str| {
            let mut cfg = Config::default();
            cfg.provider = "openai".into();
            cfg.model = "m".into();
            cfg.games_dir = games.to_string_lossy().into_owned();
            cfg.compact = "off".into();
            cfg.memory = memory.into();
            cfg.turn_mode = "tools".into();
            cfg.base_url = serve(vec![reply(), reply()]); // the scene + the silent commit nudge
            let mut eng = Engine::new(cfg);
            eng.sandbox.dispatch("write_file", &json!({"path": "camp/NOTE.md", "content": "n"}));
            for i in 0..12 {
                // old turns full of compactable tool traffic + long prose
                eng.turns.push(eng.messages.len());
                eng.messages.push(json!({"role": "user", "content": format!("turn {i}")}));
                eng.messages.push(json!({"role": "assistant", "content": null, "tool_calls": [{"id": format!("c{i}"), "type": "function",
                    "function": {"name": "write_file", "arguments": json!({"path": "camp/X.md", "content": big}).to_string()}}]}));
                eng.messages.push(json!({"role": "tool", "tool_call_id": format!("c{i}"), "content": big}));
                eng.messages.push(json!({"role": "assistant", "content": big}));
            }
            let before = eng.messages.clone();
            eng.send("I ask about the seal", &mut |_| {}).unwrap();
            assert_eq!(eng.messages[..before.len()], before[..], "compact off -> history untouched");
            eng.messages[before.len()]["content"].as_str().unwrap().to_string()
        };
        assert_eq!(run_turn("off"), "I ask about the seal", "memory off -> no MEMORY block");
        assert!(run_turn("on").starts_with("=== MEMORY"), "memory on -> block");
        crate::core::store::rm_tree(&games);
    }

    /// Bedrock Converse (Qwen): a structured reply is forced with one tool whose input is the schema; its streamed
    /// toolUse input is the reply text. A model that refuses toolChoice is asked again without, once per session.
    /// Twin: python test_crew.converse_check.
    #[test]
    fn converse_forced_tool() {
        use std::sync::atomic::{AtomicBool, Ordering::Relaxed};
        use std::sync::{Arc, Mutex};
        fn frame(event: &str, payload: &str) -> Vec<u8> { // AWS event-stream; CRCs zero (read_frame skips them)
            let mut h = Vec::new();
            for (k, v) in [(":event-type", event), (":message-type", "event")] {
                h.push(k.len() as u8); h.extend(k.as_bytes()); h.push(7);
                h.extend((v.len() as u16).to_be_bytes()); h.extend(v.as_bytes());
            }
            let mut f = Vec::new();
            f.extend(((12 + h.len() + payload.len() + 4) as u32).to_be_bytes()); f.extend((h.len() as u32).to_be_bytes()); f.extend([0u8; 4]);
            f.extend(&h); f.extend(payload.as_bytes()); f.extend([0u8; 4]);
            f
        }
        let l = TcpListener::bind("127.0.0.1:0").unwrap();
        let url = format!("http://{}", l.local_addr().unwrap());
        let (sent, refuse): (Arc<Mutex<Vec<Value>>>, Arc<AtomicBool>) = Default::default();
        let (s2, r2) = (sent.clone(), refuse.clone());
        std::thread::spawn(move || {
            for c in l.incoming() {
                let Ok(mut c) = c else { continue };
                let (mut req, mut buf) = (Vec::new(), [0u8; 65536]);
                let body = loop {
                    let n = c.read(&mut buf).unwrap_or(0);
                    if n == 0 { break String::new(); }
                    req.extend_from_slice(&buf[..n]);
                    let txt = String::from_utf8_lossy(&req).into_owned();
                    if let Some(h) = txt.find("\r\n\r\n") {
                        let len = txt[..h].lines().find_map(|l| l.to_lowercase().strip_prefix("content-length:").map(|v| v.trim().parse::<usize>().unwrap())).unwrap_or(0);
                        if req.len() >= h + 4 + len { break String::from_utf8_lossy(&req[h + 4..]).into_owned(); }
                    }
                };
                let v: Value = serde_json::from_str(&body).unwrap_or(Value::Null);
                let tool = v.get("toolConfig").is_some();
                s2.lock().unwrap().push(v);
                if r2.load(Relaxed) && tool {
                    let e = r#"{"message":"This model doesn't support the toolChoice field."}"#;
                    let _ = write!(c, "HTTP/1.1 400 Bad Request\r\ncontent-type: application/json\r\ncontent-length: {}\r\nconnection: close\r\n\r\n{e}", e.len());
                    continue;
                }
                let mut out = Vec::new();
                if tool {
                    out.extend(frame("contentBlockDelta", r#"{"contentBlockIndex":0,"delta":{"toolUse":{"input":"{\"mode\": \"PL"}}}"#));
                    out.extend(frame("contentBlockDelta", r#"{"contentBlockIndex":0,"delta":{"toolUse":{"input":"AY\"}"}}}"#));
                    out.extend(frame("messageStop", r#"{"stopReason":"tool_use"}"#));
                } else {
                    out.extend(frame("contentBlockDelta", r#"{"contentBlockIndex":0,"delta":{"text":"{\"mode\": \"PLAY\"}"}}"#));
                    out.extend(frame("messageStop", r#"{"stopReason":"end_turn"}"#));
                }
                let _ = write!(c, "HTTP/1.1 200 OK\r\ncontent-type: application/vnd.amazon.eventstream\r\ncontent-length: {}\r\nconnection: close\r\n\r\n", out.len());
                let _ = c.write_all(&out);
            }
        });
        crate::core::bedrock::TEST_URL.with(|u| *u.borrow_mut() = Some(url));
        let mut cfg = Config::default();
        (cfg.provider, cfg.model, cfg.aws_access_key_id, cfg.aws_secret_access_key) = ("bedrock".into(), "qwen.qwen3-next-80b-a3b".into(), "AK".into(), "SK".into());
        let caller = Caller { cfg, pre: String::new(), rate: String::new(), http: http_client(), schema_ok: Arc::new(AtomicBool::new(true)), tool_ok: Arc::new(AtomicBool::new(true)) };
        let msgs = [json!({"role": "system", "content": "S"}), json!({"role": "user", "content": "U"})];
        let ps = plan_schema();
        let plan = Some((ps.0, &ps.1));
        let call = |sc: Option<(&str, &Value)>| caller.call(&msgs, sc, &mut |_| {}).unwrap().0;
        let last = || sent.lock().unwrap().last().cloned().unwrap();
        assert_eq!(call(plan), "{\"mode\": \"PLAY\"}");
        let tc = last()["toolConfig"].clone();
        assert!(tc["toolChoice"] == json!({"tool": {"name": "turn_plan"}}) && tc["tools"][0]["toolSpec"]["inputSchema"]["json"] == ps.1, "{tc}");
        call(Some(("npc_intent", &crate::social::crew::c()["npc_schema"])));
        assert_eq!(last()["toolConfig"]["tools"][0]["toolSpec"]["name"], "npc_intent");
        call(None);
        assert!(last().get("toolConfig").is_none(), "a scene is plain streamed text");
        refuse.store(true, Relaxed);
        assert_eq!(call(plan), "{\"mode\": \"PLAY\"}");
        assert!(!caller.tool_ok.load(Relaxed));
        let n = sent.lock().unwrap().len();
        call(plan);
        assert!(sent.lock().unwrap().len() == n + 1 && last().get("toolConfig").is_none(), "refused once: not asked again this session");
        crate::core::bedrock::TEST_URL.with(|u| *u.borrow_mut() = None);
    }

    // ---------------------------------------------------------------- agent crew (twin of python test_crew.py)
    type Replies = std::sync::Arc<std::sync::Mutex<std::collections::HashMap<String, std::collections::VecDeque<Vec<String>>>>>;
    type Calls = std::sync::Arc<std::sync::Mutex<Vec<(String, Value)>>>;

    fn role_of(system: &str) -> &'static str {
        // token-cuts.md cut 1: the rules lead every role's system now; the role's own text follows them
        if system.contains("You are the World Runner") { "world" }
        else if system.contains("You are the Heart") { "heart" }
        else if system.contains("preparing the NEXT turn") { "prep" }
        else if system.contains("You are the hidden Director") { "plan" }
        else if system.contains("You are the Actor") { "cast" }
        else if system.contains("You are the Game Master's voice") && system.contains("@@CHANGES") { "scene" }
        else if system.contains("You are NOT the Game Master") { "npc" }
        else if system.contains("You are the Skill-smith") { "smith" }
        else if system.contains("You are the Institution writer") { "institution" }
        else { "other" }
    }

    /// A fake openai-compatible server answering by the request's system prompt (parallel requests welcome).
    fn serve_route() -> (String, Replies, Calls) {
        let l = TcpListener::bind("127.0.0.1:0").unwrap();
        let addr = l.local_addr().unwrap();
        let (replies, calls): (Replies, Calls) = Default::default();
        let (r2, c2) = (replies.clone(), calls.clone());
        std::thread::spawn(move || {
            for c in l.incoming() {
                let Ok(mut c) = c else { continue };
                let (r3, c3) = (r2.clone(), c2.clone());
                std::thread::spawn(move || {
                    let mut req = Vec::new();
                    let mut buf = [0u8; 65536];
                    let body = loop {
                        let n = c.read(&mut buf).unwrap_or(0);
                        if n == 0 { return; }
                        req.extend_from_slice(&buf[..n]);
                        let txt = String::from_utf8_lossy(&req).into_owned();
                        if let Some(h) = txt.find("\r\n\r\n") {
                            let len = txt[..h].lines().find_map(|l| l.to_lowercase().strip_prefix("content-length:").map(|v| v.trim().parse::<usize>().unwrap())).unwrap_or(0);
                            if req.len() >= h + 4 + len { break String::from_utf8_lossy(&req[h + 4..]).into_owned(); }
                        }
                    };
                    let v: Value = serde_json::from_str(&body).unwrap_or(Value::Null);
                    let role = role_of(v["messages"][0]["content"].as_str().unwrap_or("")).to_string();
                    let chunks = {
                        let mut r = r3.lock().unwrap();
                        c3.lock().unwrap().push((role.clone(), v));
                        match r.get_mut(&role).and_then(|q| q.pop_front()) {
                            Some(ch) => ch,
                            None if ["world", "heart", "prep"].contains(&role.as_str()) => vec!["{}".to_string()], // nothing scripted
                            None => vec![format!("(no reply scripted for {role})")],
                        }
                    };
                    let refs: Vec<&str> = chunks.iter().map(String::as_str).collect();
                    let _ = match refs.first().filter(|t| t.starts_with("HTTP/1.1 ")) {
                        Some(raw) => write!(c, "{raw}"), // a scripted raw response: this call fails
                        None => write!(c, "HTTP/1.1 200 OK\r\ncontent-type: text/event-stream\r\nconnection: close\r\n\r\n{}", oai_reply(&refs, &[])),
                    };
                });
            }
        });
        crate::ai::ollama::remember(&format!("http://{addr}"), false);
        (format!("http://{addr}"), replies, calls)
    }

    const CREW_STATE: &str = "| field | value |\n|---|---|\n| scene | Gate |\n| present | Nella Saye, npc:bo |\n\
        | position | location=Old Mill |\n| tracks | health=6/8 |\n| last_turn | T0002 |\n| rng_cursor | 3 |\n";
    const CREW_REL: &str = "## Directed social edges\n| source | target | trust | affection | tension | turn |\n|---|---|---|---|---|---|\n\
        | npc:bo | npc:nella-saye | 0.30 | 0.40 | 0.10 | T0001 |\n| npc:nella-saye | npc:bo | 0.50 | 0.50 | 0.00 | T0001 |\n";

    fn crew_setup(tag: &str, size: &str) -> (Engine, PathBuf, PathBuf, Replies, Calls) {
        let games = temp_games(tag);
        let g = games.join("vale");
        let files = [
            ("STATE.md", CREW_STATE),
            ("NPCS.md", "# NPCS\n## npc:nella-saye [T0000]\n| name | Nella Saye |\n| voice | dry |\n\n## npc:bo [T0001]\n| voice | loud |\n| pronouns | he/him |\n"),
            ("KNOWLEDGE.md", "# KNOWLEDGE\n\n| owner | status | content | source | class | turn |\n|---|---|---|---|---|---|\n\
                | npc:nella-saye | known | the cellar key is under the stair | saw it | character-known | T0001 |\n\
                | npc:bo | known | Bo owes the guild | ledger | character-known | T0001 |\n"),
            ("JOURNAL.md", "| T0002 | x |\n"), ("CAMPAIGN.md", "| field | value |\n|---|---|\n| rng_seed | 7 |\n"),
            ("TURNS/0002.md", "# T0002\n"), ("RELATIONSHIPS.md", CREW_REL), ("NPCS/ghost.md", "# Ghost\nname: The Ghost\n"),
            ("GM_SECRET.md", "# GM_SECRET\nThe abbot poisoned the well.\n"),
        ];
        for (rel, t) in files {
            let p = g.join(rel);
            std::fs::create_dir_all(p.parent().unwrap()).unwrap();
            std::fs::write(&p, t).unwrap();
        }
        let (_, how) = crate::core::store::open_campaign(&g).unwrap();
        assert_eq!(how, "imported");
        let (url, replies, calls) = serve_route();
        let mut cfg = app_cfg(&games, url);
        (cfg.turn_mode, cfg.crew) = ("crew".into(), size.into());
        let mut eng = Engine::new(cfg);
        eng.loaded = Some(g.clone());
        (eng, games, g, replies, calls)
    }

    const CREW_SCENE: &str = "Nella turns from the stair, the key already in her fist. She blocks the cellar door.\n\n[roll 9 \u{2014} success]\n\nRain hammers the mill. Water creeps under the sill.\n";
    const CREW_CHANGES: &str = "@@CHANGES\n[{\"op\":\"stat\",\"key\":\"health\",\"delta\":-2,\"why\":\"splinters\"},\
        {\"op\":\"row\",\"file\":\"KNOWLEDGE.md\",\"values\":{\"owner\":\"@protagonist\",\"status\":\"known\",\"content\":\"Nella has the key\",\
        \"source\":\"saw it\",\"class\":\"player-visible\"}},{\"op\":\"section\",\"file\":\"NPCS.md\",\"heading\":\"## npc:mara-quill [T0003]\",\"text\":\"| name | Mara Quill |\\n| look | grey shawl |\\n| pronouns | she/her |\\n\"},{\"op\":\"append\",\"file\":\"JOURNAL.md\",\"text\":\"| T0003 | Nella kept the key. |\"},\
        {\"op\":\"field\",\"file\":\"STATE.md\",\"key\":\"last_turn\",\"value\":\"T0099\"}]\n@@END\n";

    fn script(r: &Replies, role: &str, replies: Vec<Vec<String>>) {
        r.lock().unwrap().insert(role.into(), replies.into());
    }

    fn npc_reply(does: &str) -> Vec<String> {
        vec![json!({"npc": "x", "wants": "keep the key", "does": does, "says": "Looking for something?", "feels": "wary",
                    "toward_hero": "curious", "hides": "the key", "pronouns": "she/her"}).to_string()]
    }

    fn crew_turn(eng: &mut Engine, r: &Replies, calls: &Calls, text: &str, plan: &str, scene: Vec<Vec<String>>) -> String {
        calls.lock().unwrap().clear();
        script(r, "plan", vec![vec![plan.into()]]);
        script(r, "npc", vec![npc_reply("hides the key behind her back"), npc_reply("hides the key behind her back")]);
        script(r, "scene", scene);
        let (shown, _) = turn_events(eng, text);
        eng.join_idle();
        shown
    }

    fn user_of(calls: &Calls, role: &str) -> Vec<String> {
        calls.lock().unwrap().iter().filter(|(r, _)| r == role)
            .map(|(_, v)| v["messages"][1]["content"].as_str().unwrap_or("").to_string()).collect()
    }

    /// The engine's own metrics notes (python Turn.event twins): hero_fallback, npc_error and rejected on a crew turn;
    /// records_error when the typed view fails, restore_error when an uncommitted turn's undo fails.
    #[test]
    fn metric_events() {
        let pv: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/pipeline_vectors.json")).unwrap();
        let (mut eng, games, g, r, _calls) = crew_setup("events", "full");
        crate::core::store::write(&g.join("CAMPAIGN.md"), "| field | value |\n|---|---|\n| rng_seed | 7 |\n\
            | role_map | force=Martial Might, finesse=Footwork, mind=Comprehension |\n").unwrap();
        crate::core::store::write(&g.join("CHARACTER.md"), "# CHARACTER\n\n## Header\n| field | value |\n|---|---|\n| LOCKED | false |\n\n\
            ## Identity\n| field | value |\n|---|---|\n| name | Lin Yue |\n\n## Attributes\n| attribute | rating |\n|---|---|\n\
            | Martial Might | 0 |\n| Footwork | 0 |\n| Comprehension | 0 |\n").unwrap();
        let down = r#"{"error":{"message":"agent down"}}"#;
        let down = format!("HTTP/1.1 400 Bad Request\r\ncontent-type: application/json\r\ncontent-length: {}\r\nconnection: close\r\n\r\n{down}", down.len());
        script(&r, "plan", vec![vec![pv["plan"].to_string()]]);
        script(&r, "npc", vec![npc_reply("hides the key behind her back"), vec![down]]);
        script(&r, "scene", vec![vec![CREW_SCENE.repeat(4), CREW_CHANGES.into()]]);
        let _ = turn_events(&mut eng, "I ask Nella about the cellar.");
        eng.join_idle();
        let ev = |m: &Value, k: &str| -> Vec<String> {
            m["events"].as_array().unwrap().iter().filter(|e| e[0] == k).map(|e| e[1].as_str().unwrap().to_string()).collect()
        };
        let m = last_metrics();
        assert_eq!(ev(&m, "hero_fallback"), ["Martial Might 3, Footwork 2, the rest 1; CHARACTER.md locked"], "{m}");
        let npc = ev(&m, "npc_error");
        assert!(npc.len() == 1 && npc[0].contains("agent down"), "one NPC agent failed, the turn played on: {m}");
        assert!(ev(&m, "rejected").iter().any(|t| t.contains("last_turn") && t.contains("\"op\"")), "\"{{why}}: {{request}}\": {m}");
        // records_error: a saved turn's typed view fails to derive (the docs keep the turn)
        let save = crate::core::store::save_of(&g).unwrap();
        crate::core::store::write(&g.join("JOURNAL.md"), "| T0003 | y |\n").unwrap(); // a doc changed: refresh derives
        save.con().execute_batch("CREATE TEMP TRIGGER no_view BEFORE INSERT ON main.field BEGIN SELECT RAISE(ABORT, 'view down'); END;").unwrap();
        crate::core::metrics::begin();
        eng.records(usize::MAX);
        save.con().execute_batch("DROP TRIGGER temp.no_view;").unwrap();
        // restore_error: an uncommitted turn's journalled writes cannot be undone (load restores them then)
        save.stage().unwrap();
        crate::core::store::write(&g.join("JOURNAL.md"), "| T0004 | z |\n").unwrap();
        save.con().execute_batch("CREATE TEMP TRIGGER no_undo_i BEFORE INSERT ON main.doc BEGIN SELECT RAISE(ABORT, 'undo down'); END;\
            CREATE TEMP TRIGGER no_undo_u BEFORE UPDATE ON main.doc BEGIN SELECT RAISE(ABORT, 'undo down'); END;\
            CREATE TEMP TRIGGER no_undo_d BEFORE DELETE ON main.doc BEGIN SELECT RAISE(ABORT, 'undo down'); END;").unwrap();
        eng.unsaved();
        save.con().execute_batch("DROP TRIGGER temp.no_undo_i; DROP TRIGGER temp.no_undo_u; DROP TRIGGER temp.no_undo_d;").unwrap();
        let m: Value = serde_json::from_str(&crate::core::metrics::finish("p", "m", false, false, 0, "", 0.0, "app")).unwrap();
        assert!(ev(&m, "records_error").first().is_some_and(|t| t.contains("view down")), "{m}");
        assert!(ev(&m, "restore_error").first().is_some_and(|t| t.contains("undo down")), "{m}");
        drop(save);
        crate::core::store::rm_tree(&games);
    }

    // ---------------------------------------------------------------- phase6-robustness.md (twin: python test_robust)

    /// The turn-defining docs: committed wholly (turn file + STATE last_turn + the dice ledger row) or not at all.
    fn turn_whole_or_none(g: &PathBuf) -> bool {
        let rd = |rel: &str| crate::core::store::read_to_string(&g.join(rel)).unwrap_or_default();
        let (state, led) = (rd("STATE.md"), rd("LEDGER/DICE.md"));
        let file = crate::core::store::is_file(&g.join("TURNS/0003.md"));
        if file { state.contains("| last_turn | T0003 |") && led.contains("\n| 3 | 0 |") }
        else { state.contains("| last_turn | T0002 |") && !led.contains("\n| 3 |") }
    }

    /// The app quit / crashed: a new connection, the Load path.
    fn reopen(g: &PathBuf) {
        crate::core::store::close_dir(g);
        let (_, how) = crate::core::store::open_campaign(g).unwrap();
        assert!(how == "ok" || how == "imported", "{how}");
    }

    const ARM: &str = "CREATE TEMP TABLE IF NOT EXISTS crash_k (n INTEGER); DELETE FROM crash_k; INSERT INTO crash_k VALUES ({n});
        CREATE TEMP TRIGGER IF NOT EXISTS crash_i BEFORE INSERT ON main.doc BEGIN UPDATE crash_k SET n = n - 1;
          SELECT RAISE(ABORT, 'simulated crash') WHERE (SELECT n FROM crash_k) <= 0; END;
        CREATE TEMP TRIGGER IF NOT EXISTS crash_d BEFORE DELETE ON main.doc BEGIN UPDATE crash_k SET n = n - 1;
          SELECT RAISE(ABORT, 'simulated crash') WHERE (SELECT n FROM crash_k) <= 0; END;";

    /// One crew turn on a fresh campaign with the k-th doc write failing (a disk / IO error, the transaction rolls back
    /// = what a killed process leaves); reopened. -> the write budget left (a rolled-back decrement is undone too).
    fn crew_turn_crashing(k: i64) -> i64 {
        let (mut eng, games, g, r, calls) = crew_setup(&format!("crash{k}"), "small");
        let pv: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/pipeline_vectors.json")).unwrap();
        let save = crate::core::store::save_of(&g).unwrap();
        save.con().execute_batch(&ARM.replace("{n}", &k.to_string())).unwrap();
        calls.lock().unwrap().clear();
        script(&r, "plan", vec![vec![pv["plan"].to_string()]]);
        script(&r, "scene", vec![vec![CREW_SCENE.repeat(4), CREW_CHANGES.into()]]);
        let _ = eng.send("I ask Nella about the cellar.", &mut |_| {});
        eng.join_idle();
        let left: i64 = save.con().query_row("SELECT n FROM crash_k", [], |x| x.get(0)).unwrap();
        save.con().execute_batch("DROP TRIGGER temp.crash_i; DROP TRIGGER temp.crash_d;").unwrap();
        drop(save);
        reopen(&g);
        assert!(turn_whole_or_none(&g), "k={k}: half a turn");
        crate::core::store::rm_tree(&games);
        left
    }

    /// A failed write at each doc write of a crew turn: reopened, the turn is wholly there or wholly absent.
    #[test]
    fn crash_at_each_write() {
        let big = 1_000_000_000;
        let writes = big - crew_turn_crashing(big); // a normal turn: how many doc writes it makes
        assert!(writes > 3, "{writes}");
        for k in 1..=writes {
            crew_turn_crashing(k);
        }
    }

    /// The provider is down (connection refused, after 2 retries), then a full disk (max_page_count): nothing
    /// committed, the history closed, reopened fine, and the next turn plays.
    #[test]
    fn provider_down_and_full_disk() {
        let (mut eng, games, g, r, calls) = crew_setup("robust", "small");
        let pv: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/pipeline_vectors.json")).unwrap();
        let plan = pv["plan"].to_string();
        let state0 = crate::core::store::read_to_string(&g.join("STATE.md")).unwrap();
        let url = std::mem::replace(&mut eng.cfg.base_url, "http://127.0.0.1:9".into());
        let n = eng.messages.len();
        assert!(eng.send("I wait.", &mut |_| {}).is_err(), "provider down = an error line");
        assert!(eng.messages.len() > n && eng.messages.last().unwrap()["role"] == "assistant", "the history stays user / assistant");
        assert!(!crate::core::store::is_file(&g.join("TURNS/0003.md")));
        eng.cfg.base_url = url;
        // a full disk: SQLite cannot grow the db
        let save = crate::core::store::save_of(&g).unwrap();
        save.con().execute_batch("VACUUM; PRAGMA wal_checkpoint(TRUNCATE);").unwrap(); // no free pages left to reuse
        let pages: i64 = save.con().query_row("PRAGMA page_count", [], |x| x.get(0)).unwrap();
        save.con().execute_batch(&format!("PRAGMA wal_checkpoint(TRUNCATE); PRAGMA max_page_count = {pages};")).unwrap();
        let mut notes = String::new();
        script(&r, "plan", vec![vec![plan.clone()]]);
        // a long journal line: the turn needs new pages, which the capped file cannot get
        let big = format!("@@CHANGES\n[{{\"op\":\"append\",\"file\":\"JOURNAL.md\",\"text\":\"| T0003 | {} |\"}}]\n@@END\n", "x".repeat(20000));
        script(&r, "scene", vec![vec![CREW_SCENE.repeat(4), big]]);
        let res = eng.send("I wait.", &mut |e| if let Ev::Status(s) = e { notes.push_str(&s) });
        eng.join_idle();
        assert!(res.is_err() || notes.contains("full"), "{res:?} {notes}");
        save.con().execute_batch("PRAGMA max_page_count = 1073741823;").unwrap();
        drop(save);
        reopen(&g);
        assert!(turn_whole_or_none(&g) && !crate::core::store::is_file(&g.join("TURNS/0003.md")));
        assert_eq!(crate::core::validate::map_get(&crate::core::validate::state_map(&g), "last_turn"), Some("T0002"));
        let _ = state0;
        crew_turn(&mut eng, &r, &calls, "I wait.", &plan, vec![vec![CREW_SCENE.repeat(4), CREW_CHANGES.into()]]);
        assert!(crate::core::store::is_file(&g.join("TURNS/0003.md")), "the next turn plays");
        crate::core::store::rm_tree(&games);
    }

    /// A 429 is sent again (retry-after honoured) before any reply byte is read; a 401 fails at once (no retry).
    #[test]
    fn retry_429_not_401() {
        let http = http_client();
        let raw = |code: &str| format!("HTTP/1.1 {code}\r\nretry-after: 0\r\ncontent-length: 2\r\nconnection: close\r\n\r\n{{}}");
        let (url, log) = serve_log(vec![raw("429 Too Many Requests"), oai_reply(&["hi"], &[])]);
        let r = retried(|| http.post(format!("{url}/chat/completions")).json(&json!({"stream": true})).send());
        assert!(r.is_ok() && log.lock().unwrap().len() == 2, "{:?}", r.err());
        let (url, log) = serve_log(vec![raw("401 Unauthorized")]);
        let r = retried(|| http.post(format!("{url}/chat/completions")).json(&json!({"stream": true})).send());
        assert!(r.as_ref().is_err_and(|e| e.contains("401")) && log.lock().unwrap().len() == 1, "{:?}", r.err());
    }

    /// content-guard.md: a faded / refused reply never stays in the history the next turn is built on.
    #[test]
    fn guard_scrubs_history() {
        let t = |s: &str| crate::memory::guard::d()["text"][s].as_str().unwrap().to_string();
        for (reply, keep, gone) in [("The door closes. They have sex until dawn. Morning comes.", t("bridge"), "have sex"),
                                    ("The chemist explains: mix 500 grams of ammonium nitrate with fuel, then pack it tight.", t("refuse_out"), "ammonium")] {
            let games = temp_games("gscrub");
            // a refused reply is asked once more (the rewrite, refused again here), then the nudge
            let rep = if keep == t("bridge") { vec![oai_reply(&[reply], &[]), oai_reply(&["ok"], &[])]
                      } else { vec![oai_reply(&[reply], &[]), oai_reply(&[reply], &[]), oai_reply(&["ok"], &[])] };
            let url = serve(rep);
            let mut eng = Engine::new(app_cfg(&games, url));
            let _ = eng.send("I wait.", &mut |_| {});
            let text = serde_json::to_string(&eng.messages.iter().filter(|m| m["role"] == "assistant").collect::<Vec<_>>()).unwrap();
            let k = serde_json::to_string(keep.trim()).unwrap();
            assert!(!text.contains(gone) && text.contains(&k[1..k.len() - 1]), "{text}");
            crate::core::store::rm_tree(&games);
        }
        // the shapes: Converse parts (tool use kept), an earlier clean message kept
        let mut w = crate::memory::guard::Watch::default();
        for e in [Ev::Delta("They have sex. Then dawn.".into())] { w.pass(e); }
        w.end();
        let mut msgs = vec![json!({"role": "assistant", "content": [{"text": "Fine."}]}),
                            json!({"role": "assistant", "content": [{"text": "They have sex. Then dawn."}, {"toolUse": {"name": "t"}}]})];
        scrub(&mut msgs, &w, true);
        assert_eq!(msgs[0]["content"], json!([{"text": "Fine."}]));
        assert_eq!(msgs[1]["content"], json!([{"text": format!("{}Then dawn.", t("bridge"))}, {"toolUse": {"name": "t"}}]));
    }

    /// content-guard.md: the hidden commit nudge's reply is never shown, but guarded like any model output: its explicit
    /// sentence never reaches the history. Twin: python test_robust.nudge_guarded.
    #[test]
    fn nudge_guarded() {
        let games = temp_games("nudgeguard");
        let nudge = "They have sex until dawn. Morning comes.\n@@SAVE\n@@FILE vale/STATE.md\n| field | value |\n|---|---|\n| last_turn | T0001 |\n@@END\n";
        let (url, log) = serve_log(vec![oai_reply(&[&"The rain falls on the mill. ".repeat(20)], &[]), oai_reply(&[nudge], &[])]);
        let mut eng = Engine::new(app_cfg(&games, url));
        let _ = eng.send("Begin.", &mut |_| {});
        assert_eq!(log.lock().unwrap().len(), 2, "the nudge ran");
        let text = serde_json::to_string(&eng.messages.iter().filter(|m| m["role"] == "assistant").collect::<Vec<_>>()).unwrap();
        assert!(!text.contains("have sex") && text.contains("fades to black"), "{text}");
        crate::core::store::rm_tree(&games);
    }

    /// index.db is a disposable cache: junk bytes in it -> deleted and rebuilt from the save.
    #[test]
    fn corrupt_index_rebuilt() {
        let (_eng, games, g, _r, _c) = crew_setup("idx", "small");
        crate::core::store::write(&g.join("JOURNAL.md"), "| T0002 | the zebra lantern |\n").unwrap();
        std::fs::create_dir_all(g.join(".cache")).unwrap();
        std::fs::write(g.join(".cache").join("index.db"), "this is not a database".repeat(50)).unwrap();
        crate::memory::ftsindex::ensure_index(&g).unwrap();
        assert!(!crate::memory::ftsindex::search(&g, "zebra", 8).unwrap().is_empty());
        crate::core::store::rm_tree(&games);
    }

    /// Long-campaign performance (phase6-robustness.md §4): a synthetic 500-turn campaign via the real Records commit
    /// (records::apply_to, one transaction a turn), then commit / load / prompt / index / search / recall / export
    /// costs. Run: cargo test --release bench_long_campaign -- --ignored --nocapture
    #[test]
    #[ignore]
    fn bench_long_campaign() {
        use std::time::Instant;
        let names = ["Nella Saye", "Bo", "Mara Quill", "Elias Renn", "Ivo Dant", "Sera Vell", "Tamsin Hale", "Orrin Black"];
        let places = ["Old Mill", "the Abbey", "Saltgate", "the Fen", "Harrow Bridge", "the Granary"];
        let games = temp_games("longrun");
        let g = games.join("longrun");
        std::fs::create_dir_all(g.join("TURNS")).unwrap();
        for (n, t) in [("STATE.md", "| field | value |\n|---|---|\n| character_id | hero |\n| scene | Gate |\n| present | Nella Saye, npc:bo |\n| position | location=Old Mill |\n| tracks | health=60/80 |\n| dp | 4 |\n| last_turn | T0000 |\n| rng_cursor | 0 |\n| world_date | Day 1, dawn |\n"),
                       ("KNOWLEDGE.md", "# KNOWLEDGE\n\n| owner | status | content | source | class | turn |\n|---|---|---|---|---|---|\n"),
                       ("JOURNAL.md", "# JOURNAL\n"), ("NPCS.md", "# NPCS\n## npc:nella-saye [T0000]\n| name | Nella Saye |\n"),
                       ("CAMPAIGN.md", "| field | value |\n|---|---|\n| title | Long Run |\n| rng_seed | 7 |\n")] {
            std::fs::write(g.join(n), t).unwrap();
        }
        crate::core::store::open_campaign(&g).unwrap();
        let ms = |t: Instant| t.elapsed().as_secs_f64() * 1000.0;
        let mut lap = Vec::new();
        for n in 1..=500u32 {
            let (who, wh) = (names[n as usize % names.len()], places[n as usize % places.len()]);
            let mut ch = vec![json!({"op": "append", "file": "JOURNAL.md", "text": format!("| T{n:04} | At {wh}, {who} tells the hero about lantern {n}. |")}),
                              json!({"op": "row", "file": "KNOWLEDGE.md", "values": {"owner": "@protagonist", "status": "known",
                                     "content": format!("{who} hid lantern {n} near {wh}"), "source": "told", "class": "player-visible"}}),
                              json!({"op": "stat", "key": "health", "delta": if n % 2 == 1 { -1 } else { 1 }, "why": "the road"})];
            if n % 10 == 0 {
                ch.push(json!({"op": "section", "file": "NPCS.md", "heading": format!("## npc:extra-{n} [T{n:04}]"),
                               "text": format!("| name | Extra {n} |\n| look | a grey coat, number {n} |\n| pronouns | they/them |\n")}));
            }
            let js: Vec<crate::core::records::J> = ch.iter().map(crate::core::records::J::from).collect();
            let t = Instant::now();
            crate::core::records::apply_to(&g, &js, &json!({"player_input": format!("I ask about lantern {n}."), "world_date_after": format!("Day {n}")}), true).unwrap();
            lap.push(ms(t));
            if [10, 50, 100, 250, 500].contains(&n) {
                eprintln!("commit_ms@{n:<4}     {:.2}", lap[lap.len() - 10..].iter().sum::<f64>() / 10.0);
            }
        }
        let save = crate::core::store::save_of(&g).unwrap();
        let t = Instant::now(); for _ in 0..20 { crate::core::store::refresh(&save).unwrap(); } eprintln!("refresh_noop_ms   {:.3}", ms(t) / 20.0);
        let t = Instant::now(); for _ in 0..5 { crate::core::store::derive(&save).unwrap(); } eprintln!("derive_ms         {:.2}", ms(t) / 5.0);
        let t = Instant::now(); crate::memory::ftsindex::ensure_index(&g).unwrap(); eprintln!("index_cold_ms     {:.1}", ms(t));
        let t = Instant::now(); for _ in 0..5 { crate::memory::ftsindex::ensure_index(&g).unwrap(); } eprintln!("index_warm_ms     {:.1}", ms(t) / 5.0);
        let t = Instant::now(); for _ in 0..10 { crate::memory::ftsindex::search(&g, "lantern Saltgate", 8).unwrap(); } eprintln!("search_ms         {:.2}", ms(t) / 10.0);
        let t = Instant::now();
        for _ in 0..10 { crate::memory::ftsindex::recall(&g, "where did Mara hide the lantern", 8, 1, crate::memory::ftsindex::DEFAULT_ALLOWED, None, 30, 60).unwrap(); }
        eprintln!("recall_ms         {:.2}", ms(t) / 10.0);
        let q = "I ask Mara Quill where lantern 77 is.";
        let t = Instant::now(); for _ in 0..5 { crate::memory::memory::for_turn_b(Some(&g), q, true, "files", None); } eprintln!("prompt_ms         {:.1}", ms(t) / 5.0);
        eprintln!("prompt_chars      {}", crate::memory::memory::for_turn_b(Some(&g), q, true, "files", None).len());
        let t = Instant::now(); crate::core::store::export(&save, None).unwrap(); eprintln!("export_ms         {:.1}", ms(t));
        drop(save);
        crate::core::store::close_dir(&g);
        let t = Instant::now(); crate::core::store::open_campaign(&g).unwrap(); crate::core::store::close_dir(&g); eprintln!("reopen_first_ms   {:.1}", ms(t));
        let t = Instant::now(); for _ in 0..3 { crate::core::store::open_campaign(&g).unwrap(); crate::core::store::close_dir(&g); } eprintln!("reopen_ms         {:.1}", ms(t) / 3.0);
        for x in ["game.db", "game.db-wal", "game.db-shm"] { let _ = std::fs::remove_file(g.join(x)); }
        let t = Instant::now(); crate::core::store::open_campaign(&g).unwrap(); eprintln!("import_cold_ms    {:.1}", ms(t));
        crate::core::store::rm_tree(&games);
    }

    /// A turn that fails at the provider leaves its prep rows, its due timed + turn-keyed events for the retry; the
    /// retry's commit consumes / fires them. Twin: python test_robust.failed_turn_keeps_prep.
    #[test]
    fn failed_turn_keeps_prep() {
        let (mut eng, games, g, r, calls) = crew_setup("keepprep", "small");
        let pv: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/pipeline_vectors.json")).unwrap();
        let plan = pv["plan"].to_string();
        crate::social::crew::put_prep(&g, 3, "referee", &crate::core::records::J::from(&json!({"pushes": ["MARK-PUSH"]})));
        let save = crate::core::store::save_of(&g).unwrap();
        save.con().execute("INSERT INTO event(id, at, place, who, what, state) VALUES ('bell', 3, 'Old Mill', 'x', 'the bell tolls', 'pending')", []).unwrap();
        crate::core::clock::schedule(&g, &[json!({"id": "storm", "place": "Old Mill", "who": "sky", "what": "a storm", "at_minute": 0})], None);
        let state = || -> (i64, String, String) {
            let c = save.con();
            (c.query_row("SELECT count(*) FROM prep WHERE for_turn = 3", [], |x| x.get(0)).unwrap(),
             c.query_row("SELECT state FROM event WHERE id='bell'", [], |x| x.get(0)).unwrap(),
             c.query_row("SELECT state FROM timed_event WHERE id='storm'", [], |x| x.get(0)).unwrap())
        };
        assert_eq!(state(), (1, "pending".into(), "pending".into()));
        let url = std::mem::replace(&mut eng.cfg.base_url, "http://127.0.0.1:9".into());
        assert!(eng.send("I wait.", &mut |_| {}).is_err());
        assert_eq!(state(), (1, "pending".into(), "pending".into()), "a failed turn keeps them");
        eng.cfg.base_url = url;
        crew_turn(&mut eng, &r, &calls, "I wait.", &plan, vec![vec![CREW_SCENE.repeat(4), CREW_CHANGES.into()]]);
        let sent = user_of(&calls, "plan").concat();
        assert!(sent.contains("MARK-PUSH") && sent.contains("the bell tolls") && sent.contains("a storm"), "{sent}");
        assert_eq!(state(), (0, "fired".into(), "fired".into()));
        drop(save);
        crate::core::store::rm_tree(&games);
    }

    /// App mode: the GM's own @@SAVE files and the code's commit land together: a failed commit (here STATE.md refuses
    /// the write once the GM's journal row exists) undoes the GM's JOURNAL line too. Twin: test_robust.app_turn_all_or_nothing.
    #[test]
    fn app_turn_all_or_nothing() {
        let games = temp_games("allornone");
        let g = games.join("vale");
        std::fs::create_dir_all(&g).unwrap();
        std::fs::write(g.join("STATE.md"), "| field | value |\n|---|---|\n| last_turn | T0002 |\n| world_date | Day 1 |\n").unwrap();
        std::fs::write(g.join("JOURNAL.md"), "| T0002 | x |\n").unwrap();
        let (save, _) = crate::core::store::open_campaign(&g).unwrap();
        let url = serve(vec![oai_reply(&[&"The rain falls on the mill. ".repeat(20), "@@SAVE\n@@APPEND vale/JOURNAL.md\n| T0003 | the GM wrote this |\n@@END\n"], &[])]);
        let mut eng = Engine::new(app_cfg(&games, url));
        eng.loaded = Some(g.clone());
        save.con().execute_batch("CREATE TEMP TRIGGER full_state BEFORE INSERT ON main.doc WHEN NEW.path = 'STATE.md' \
            AND EXISTS (SELECT 1 FROM undo WHERE path = 'JOURNAL.md') BEGIN SELECT RAISE(ABORT, 'disk full'); END;").unwrap();
        let mut notes = String::new();
        let _ = eng.send("I wait.", &mut |e| if let Ev::Status(s) = e { notes.push_str(&s) });
        save.con().execute_batch("DROP TRIGGER temp.full_state;").unwrap();
        assert!(notes.contains("disk full"), "{notes}");
        assert_eq!(crate::core::store::read_to_string(&g.join("JOURNAL.md")).unwrap(), "| T0002 | x |\n", "the GM's save undone too");
        assert_eq!(save.meta("staging").as_deref(), Some("0"));
        drop(save);
        crate::core::store::rm_tree(&games);
    }

    /// Esc mid-turn: the stream stops at its next piece, nothing is saved, the history has no trace of the turn, and
    /// the next turn plays. Twin: test_robust.cancel_turn.
    #[test]
    fn cancel_turn() {
        let (mut eng, games, g, r, calls) = crew_setup("cancel", "small");
        let pv: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/pipeline_vectors.json")).unwrap();
        let plan = pv["plan"].to_string();
        let (state0, n0) = (crate::core::store::read_to_string(&g.join("STATE.md")).unwrap(), eng.messages.len());
        script(&r, "plan", vec![vec![plan.clone()]]);
        script(&r, "scene", vec![vec![CREW_SCENE.into(), CREW_SCENE.into(), CREW_SCENE.into(), CREW_CHANGES.into()]]);
        let flag = eng.cancel.clone();
        let res = eng.send("I ask Nella about the cellar.", &mut |e| if let Ev::Delta(_) = e { flag.store(true, Relaxed) }); // esc as the scene streams
        eng.join_idle();
        assert_eq!(res, Err(CANCELLED.to_string()));
        assert_eq!(crate::core::store::read_to_string(&g.join("STATE.md")).unwrap(), state0, "nothing saved");
        assert!(!crate::core::store::is_file(&g.join("TURNS/0003.md")) && eng.messages.len() == n0, "no history");
        crew_turn(&mut eng, &r, &calls, "I wait.", &plan, vec![vec![CREW_SCENE.repeat(4), CREW_CHANGES.into()]]);
        assert!(crate::core::store::is_file(&g.join("TURNS/0003.md")), "the next turn plays");
        crate::core::store::rm_tree(&games);
    }

    /// phase6-update-audit.md #3: a bad plan twice -> app mode keeps the prep rows the crew turn already took (taken
    /// skill-smith.md: the Skill-smith + the Institution writer run in the idle wave (after the scene), one call each,
    /// with their role names; the tag rules leave the full crew's scene menu. Twin: python test_crew.smith_check.
    #[test]
    fn crew_smith() {
        let pv: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/pipeline_vectors.json")).unwrap();
        let (mut eng, games, g, r, calls) = crew_setup("crew-smith", "full");
        crate::core::store::write(&g.join("CHARACTER.md"), "# Hero\n## Skills\n| skill | rank |\n|---|---|\n| Ember Lance | 2 |\n").unwrap();
        crate::core::store::write(&g.join("TRIALS.md"), "\n## Trials\n| trial | institution | kind | grade | stages | scores | state | placement | retry_after | turn |\n\
            |---|---|---|---|---|---|---|---|---|---|\n| t1 | Azure Cloud Sect | sect | 1 | a,b,c |  | open |  |  | T0002 |\n").unwrap();
        let js = crate::power::smith::jobs(&g, "full");
        assert_eq!(js.iter().take(2).map(|j| j["kind"].as_str().unwrap()).collect::<Vec<_>>(), ["tag", "node"]);
        let items: Vec<Value> = js.iter().enumerate().map(|(i, j)| json!({"id": j["id"], "about": "embers", "atoms": ["strike", "fire", "spear"],
            "tags": [], "name": if j["kind"] == "tag" { String::new() } else { format!("Cinder Form {i}") }})).collect();
        script(&r, "plan", vec![vec![pv["plan"].to_string()]]);
        script(&r, "npc", vec![npc_reply("waits"), npc_reply("waits")]);
        script(&r, "scene", vec![vec![CREW_SCENE.repeat(4), CREW_CHANGES.into()]]);
        script(&r, "smith", vec![vec![json!({"items": items}).to_string()]]);
        script(&r, "institution", vec![vec![json!({"creed": "Patience is a blade.", "rivals": [],
            "examiners": [{"name": "Elder Mo", "role": "Elder", "type": "INTJ", "voice": "few words"}]}).to_string()]]);
        turn_events(&mut eng, "I ask Nella about the cellar.");
        eng.join_idle();
        let roles: Vec<String> = calls.lock().unwrap().iter().map(|c| c.0.clone()).collect();
        let at = |x: &str| roles.iter().position(|r| r == x).unwrap_or(usize::MAX);
        assert_eq!((roles.iter().filter(|r| *r == "smith").count(), roles.iter().filter(|r| *r == "institution").count()), (1, 1), "{roles:?}");
        assert!(at("smith") > at("scene") && at("institution") > at("scene"), "never in the player's wait");
        let s_user = user_of(&calls, "scene")[0].clone();
        assert!(!s_user.contains("SKILL TAGS."), "cut 4's Smith half: the Smith tags bare skills on the full crew");
        assert!(crate::core::store::read_to_string(&g.join("SKILLFX.md")).unwrap_or_default().contains("fire"), "the bare skill's atoms");
        let hid = crate::power::smith::name_for(&g, js[1]["key"].as_str().unwrap()).unwrap();
        assert!(hid["state"] == "hidden" && !s_user.contains("Cinder Form"));
        assert_eq!(crate::power::institution::get(&g, "Azure Cloud Sect").unwrap()["state"], "written");
        assert!(crate::power::smith::jobs(&g, "full").iter().all(|j| j["kind"] != "tag"));
        crate::core::store::rm_tree(&games);
    }

    /// once per turn). Twin: python test_crew (the fallback block; P3_NOTES is process-wide here, so prep rows only).
    #[test]
    fn crew_fallback_keeps_prep() {
        let (mut eng, games, g, r, calls) = crew_setup("crewfb", "small");
        crate::social::crew::put_prep(&g, 3, "referee", &crate::core::records::J::from(&json!({"pushes": ["MARK-PUSH"], "say": "MARK-SAY"})));
        let hc = crate::social::crew::heart_changes(&g, "npc:bo", "npc:nella-saye", &crate::core::records::J::from(&json!({"trust": 0.1})));
        let hc: Vec<Value> = hc.iter().map(|j| j.to_value()).collect();
        crate::social::crew::put_prep(&g, 3, "heart", &crate::core::records::J::from(&json!({"kind": "warmth", "beat": "x", "pair": ["npc:bo", "npc:nella-saye"], "changes": hc})));
        script(&r, "plan", vec![vec!["not json".into()], vec!["still not json".into()]]);
        script(&r, "other", vec![vec![format!("{}@@SAVE
@@ROW vale/STATE.md
| last_turn | T0003 |
@@END
", CREW_SCENE.repeat(4))]]);
        let (shown, _) = turn_events(&mut eng, "I look around.");
        let sent: String = calls.lock().unwrap().iter().filter(|(x, _)| x == "other").map(|(_, v)| v["messages"].to_string()).collect();
        assert!(sent.contains("MARK-PUSH") && shown.contains("MARK-SAY"), "{shown}
{sent}");
        // phase6-robustness.md: the heart beat's relationship change is applied by the app-mode commit
        let rel = crate::core::store::read_to_string(&g.join("RELATIONSHIPS.md")).unwrap();
        assert!(rel.contains("| npc:bo | npc:nella-saye | 0.40 |"), "{rel}");
        crate::core::store::rm_tree(&games);
    }

    /// low-end-phase-AB.md: a local profile (cpu8) on a native Ollama server: the crew turn is ONE structured call behind
    /// the shared prefix; reasoning is stripped, the story streams, code closes cut JSON, Records commits the changes,
    /// metrics carry the per-call timings, /api/ps and the single call's repairs. Twin: python test_crew.lowend_check.
    #[test]
    fn lowend_single_call() {
        let games = temp_games("lowend");
        let g = games.join("vale");
        for (rel, t) in [("STATE.md", CREW_STATE), ("NPCS.md", "# NPCS\n## npc:nella-saye [T0000]\n| name | Nella Saye |\n\n## npc:bo [T0001]\n| voice | loud |\n"),
                         ("JOURNAL.md", "| T0002 | x |\n"), ("CAMPAIGN.md", "| field | value |\n|---|---|\n| rng_seed | 7 |\n| tone | grim |\n"),
                         ("TURNS/0002.md", "# T0002\n"), ("GM_SECRET.md", "# GM_SECRET\nThe abbot poisoned the well.\n")] {
            let p = g.join(rel);
            std::fs::create_dir_all(p.parent().unwrap()).unwrap();
            std::fs::write(&p, t).unwrap();
        }
        crate::core::store::open_campaign(&g).unwrap();
        let reply = json!({"mode": "PLAY", "intent": "ask", "beat": "Bo knocks", "checks": [], "npcs": [
            {"npc": "npc:bo", "wants": "his coin", "does": "knocks", "says": "Open up!", "feels": "angry"}],
            "minutes": 5, "action_kind": "talk", "story": "You ask Bo about the debt, and he hammers on the door with a heavy fist. His face is red with anger.\n\n\u{201c}Open up!\u{201d} he roars, and the frame shakes. The debt hangs between you like smoke.",
            "changes": [{"op": "stat", "key": "health", "delta": -1, "why": "a splinter"},
                        {"op": "append", "file": "JOURNAL.md", "text": "| T0003 | Bo came for his coin. |"}]}).to_string();
        let k = reply.find("\"story\"").unwrap() + 12;
        let done = json!({"done": true, "done_reason": "stop", "load_duration": 2_000_000_000u64, "prompt_eval_count": 900,
                          "prompt_eval_duration": 3_000_000_000u64, "eval_count": 400, "eval_duration": 10_000_000_000u64});
        let nd = |vs: Vec<Value>| vs.iter().map(|v| format!("{v}\n")).collect::<String>();
        let first = nd(vec![json!({"message": {"content": "<think>plan {\"story\": no}"}, "done": false}),
                            json!({"message": {"content": format!("</think>\n{}", &reply[..k])}, "done": false}),
                            json!({"message": {"content": &reply[k..]}, "done": false}), done.clone()]);
        let second = nd(vec![json!({"message": {"content": "hmm, the player waits</th"}, "done": false}),
                             json!({"message": {"content": "ink>{\"mode\":\"PLAY\",\"checks\":[],\"npcs\":[],\"story\":\"The rain keeps fall"}, "done": false}),
                             { let mut d = done.clone(); d["done_reason"] = json!("length"); d }]);
        let other = nd(vec![json!({"message": {"content": "{}"}, "done": false}), done.clone()]);
        let singles = std::sync::Arc::new(std::sync::Mutex::new(std::collections::VecDeque::from([first, second])));
        let log: std::sync::Arc<std::sync::Mutex<Vec<Value>>> = Default::default();
        let l = TcpListener::bind("127.0.0.1:0").unwrap();
        let addr = l.local_addr().unwrap();
        let (s2, l2) = (singles.clone(), log.clone());
        std::thread::spawn(move || {
            for c in l.incoming() {
                let Ok(mut c) = c else { continue };
                let (s3, l3, other) = (s2.clone(), l2.clone(), other.clone());
                std::thread::spawn(move || {
                    let mut req = Vec::new();
                    let mut buf = [0u8; 65536];
                    let (head, body) = loop {
                        let n = c.read(&mut buf).unwrap_or(0);
                        if n == 0 { return; }
                        req.extend_from_slice(&buf[..n]);
                        let txt = String::from_utf8_lossy(&req).into_owned();
                        if let Some(h) = txt.find("\r\n\r\n") {
                            let len = txt[..h].lines().find_map(|l| l.to_lowercase().strip_prefix("content-length:").map(|v| v.trim().parse::<usize>().unwrap())).unwrap_or(0);
                            if req.len() >= h + 4 + len { break (txt[..h].to_string(), String::from_utf8_lossy(&req[h + 4..]).into_owned()); }
                        }
                    };
                    let out = if head.starts_with("GET /api/ps") {
                        json!({"models": [{"name": "m", "model": "m", "size": 4_000_000_000u64, "size_vram": 4_000_000_000u64}]}).to_string()
                    } else {
                        let v: Value = serde_json::from_str(&body).unwrap_or(Value::Null);
                        let single = v["messages"][1]["content"].as_str().unwrap_or("").starts_with("You are the whole Game Master crew");
                        l3.lock().unwrap().push(v);
                        if single { s3.lock().unwrap().pop_front().unwrap_or(other) } else { other }
                    };
                    let _ = write!(c, "HTTP/1.1 200 OK\r\ncontent-type: application/json\r\ncontent-length: {}\r\nconnection: close\r\n\r\n{out}", out.len());
                });
            }
        });
        let url = format!("http://{addr}/v1");
        crate::ai::ollama::remember(&crate::ai::ollama::root(&url), true);
        let mut cfg = app_cfg(&games, url);
        (cfg.turn_mode, cfg.local_profile, cfg.max_tokens) = ("crew".into(), "cpu8".into(), 4000);
        let mut eng = Engine::new(cfg);
        eng.loaded = Some(g.clone());
        let (shown, _) = turn_events(&mut eng, "I ask Bo about the debt.");
        eng.join_idle();
        assert_eq!(shown, "You ask Bo about the debt, and he hammers on the door with a heavy fist. His face is red with anger.\n\n\u{201c}Open up!\u{201d} he roars, and the frame shakes. The debt hangs between you like smoke.");
        let reqs = log.lock().unwrap().clone();
        let r = &reqs[0];
        let lp = crate::ai::lowend::profile("cpu8").unwrap();
        assert_eq!(r["options"], json!({"num_ctx": 10240, "num_predict": 1200, "num_thread": crate::ai::lowend::threads(&lp.p, None), "temperature": 0.7}));
        assert_eq!((r["keep_alive"].as_str(), r["think"].as_bool()), (Some("60m"), Some(false)));
        assert_eq!(r["format"], crate::ui::expressive::schema(crate::ai::lowend::schema()));
        let (sys0, user0) = (r["messages"][0]["content"].as_str().unwrap(), r["messages"][1]["content"].as_str().unwrap());
        assert!(sys0.starts_with("You are part of the Game Master crew") && sys0.contains("| tone | grim |"), "{sys0}");
        assert!(user0.contains("PLAYER MOVE (the story shows it first):\nI ask Bo about the debt.") &&user0.contains("--- Bo (npc:bo) ---") && user0.contains("DICE (pre-rolled"));
        assert!(!user0.contains("abbot") && !sys0.contains("abbot"), "the single call never sees GM_SECRET");
        assert!(!user0.contains("CAMPAIGN.md -----"), "CAMPAIGN.md is in the prefix");
        assert!(reqs.iter().all(|q| q["messages"][0]["content"] == sys0), "idle calls share the prefix");
        let st = crate::core::store::read_to_string(&g.join("STATE.md")).unwrap();
        assert!(st.contains("| last_turn | T0003 |") && st.contains("health=5/8"), "{st}");
        assert!(crate::core::store::read_to_string(&g.join("JOURNAL.md")).unwrap().ends_with("| T0003 | Bo came for his coin. |\n"));
        let m = last_metrics();
        assert_eq!((m["crew"].as_str(), m["profile"].as_str(), m["single"]["json"].as_str()), (Some("single"), Some("cpu8"), Some("")), "{m}");
        let c0 = &m["calls"][0];
        assert_eq!((c0["role"].as_str(), c0["pp"].as_f64(), c0["tg"].as_f64(), c0["load_ms"].as_u64()), (Some("single"), Some(300.0), Some(40.0), Some(2000)), "{c0}");
        assert!(c0["think_chars"].as_u64().unwrap() > 20 && c0["think_n"].as_u64().unwrap() < 400, "{c0}");
        assert_eq!(m["gpu"], json!({"size": 4_000_000_000u64, "size_vram": 4_000_000_000u64}));
        // expressive pack: plan fields asked before the story, the scene's duties, code defaults + checks in metrics
        assert!(user0.contains("=== EXPRESSIVE PLAN ===") && user0.contains("- Bo (npc:bo)") && user0.contains("=== EXPRESSIVE SCENE ==="));
        assert_eq!(m["expressive"]["dialogue"], json!(2), "{m}");
        assert!(m["expressive"]["filled"].as_array().unwrap().contains(&json!("feelings.npc:bo: default")), "{m}");
        log.lock().unwrap().clear();
        let (shown, _) = turn_events(&mut eng, "I wait.");
        eng.join_idle();
        assert_eq!(shown, "The rain keeps fall");
        assert_eq!(log.lock().unwrap()[0]["messages"][0]["content"], sys0, "the prefix is the same next turn (KV cache reuse)");
        let m = last_metrics();
        assert_eq!(m["single"]["json"].as_str(), Some("closed"), "{m}");
        assert!(crate::core::store::read_to_string(&g.join("STATE.md")).unwrap().contains("| last_turn | T0004 |"));
        crate::core::store::rm_tree(&games);
    }

    #[test]
    fn crew_turns() {
        use crate::core::pipeline as pl;
        let pv: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/pipeline_vectors.json")).unwrap();
        let plan = pv["plan"].to_string();
        let scene4 = CREW_SCENE.repeat(4);
        let rd = |g: &PathBuf, rel: &str| crate::core::store::read_to_string(&g.join(rel)).unwrap_or_default();
        // ---- FULL crew: Director + one agent per NPC (parallel) -> scene + @@CHANGES -> Records -> idle wave
        let (mut eng, games, g, r, calls) = crew_setup("crew-full", "full");
        assert!(eng.crew && eng.cfg.app_mode());
        script(&r, "plan", vec![vec![plan.clone()]]);
        script(&r, "npc", vec![npc_reply("hides the key behind her back"), npc_reply("hides the key behind her back")]);
        let (c1, c2) = CREW_CHANGES.split_at(12);
        script(&r, "scene", vec![vec![scene4[..9].into(), scene4[9..].into(), "\n".into(), c1.into(), c2.into()]]);
        script(&r, "world", vec![vec![json!({"world": "dusk; the rain thickens", "offscreen": [{"npc": "npc:ghost", "where": "the bridge", "does": "waits"}],
            "events": [{"id": "Flood!", "in_turns": 2, "place": "Old Mill", "who": "the river", "what": "the river floods"}],
            "pushes": ["the guild collector knocks"]}).to_string()]]); // token-cuts.md cut 8: the prep rides the world call
        let (shown, evs) = turn_events(&mut eng, "I ask Nella about the cellar.");
        eng.join_idle();
        assert_eq!(shown, format!("{scene4}\n"));
        assert!(!evs.iter().any(|e| matches!(e, Ev::Delta(t) if t.contains("@@"))), "the change list is never shown");
        let roles: Vec<String> = calls.lock().unwrap().iter().map(|c| c.0.clone()).collect();
        let mut w1 = roles[..3].to_vec();
        w1.sort();
        assert_eq!((w1, roles[3].as_str()), (vec!["npc".to_string(), "npc".into(), "plan".into()], "scene"), "{roles:?}");
        // the codex writer ("other") legitimately fires here: the committed "Nella has the key" row is new hero knowledge
        let mut idle: Vec<String> = roles[4..].iter().filter(|r| *r != "other").cloned().collect();
        idle.sort();
        assert_eq!(idle, ["world"], "idle wave after Records (no heart pair ready yet)");
        let npc_calls: Vec<(String, String)> = calls.lock().unwrap().iter().filter(|c| c.0 == "npc").map(|(_, v)| {
            let u = v["messages"][1]["content"].as_str().unwrap();
            (u["YOU ARE: ".len()..].split(" (").next().unwrap().to_string(), u.to_string())
        }).collect();
        let systems: std::collections::HashSet<String> = calls.lock().unwrap().iter().filter(|c| c.0 == "npc")
            .map(|(_, v)| v["messages"][0]["content"].as_str().unwrap().to_string()).collect();
        assert_eq!(systems.len(), 1, "one system for every NPC agent");
        let nella = &npc_calls.iter().find(|c| c.0 == "Nella Saye").expect("Nella's agent").1;
        let bo = &npc_calls.iter().find(|c| c.0 == "Bo").expect("Bo's agent").1;
        assert!(nella.contains("cellar key is under the stair") && !nella.contains("Bo owes"), "an NPC agent sees only its own knowledge");
        assert!(bo.contains("Bo owes the guild") && !bo.contains("cellar key"));
        let sc = calls.lock().unwrap()[3].1.clone();
        let (s_sys, s_user) = (sc["messages"][0]["content"].as_str().unwrap(), sc["messages"][1]["content"].as_str().unwrap());
        assert!(s_user.contains("npc:nella-saye: wants keep the key") && s_user.contains("npc:bo: wants keep the key"), "{s_user}");
        assert!(s_user.contains("KNOWLEDGE.md: | owner | status | content | source | class | turn |"), "the save's own columns");
        assert!(s_sys.contains(&eng.s5_full), "the Scene Writer gets the full narration rules");
        assert!(!s_sys.contains("SCENE LENGTH"), "standard length: the rules decide");
        let p_user = &user_of(&calls, "plan")[0];
        assert!(p_user.contains("abbot poisoned") && !s_user.contains("abbot poisoned"), "GM_SECRET: Director yes, Scene Writer never");
        // Records: one transaction in game.db, turn file by code, the app's rows refused
        let st = rd(&g, "STATE.md");
        assert!(st.contains("| last_turn | T0003 |") && st.contains("health=4/8"), "{st}");
        let outs = pl::roll_checks(&pv["plan"], pl::seed_from("7"), 3);
        assert!(st.contains(&format!("| rng_cursor | {} |", 3 + pl::drawn(&outs))), "{st}");
        assert!(rd(&g, "KNOWLEDGE.md").contains("Nella has the key"));
        assert!(rd(&g, "JOURNAL.md").ends_with("| T0003 | Nella kept the key. |\n"));
        let tf = rd(&g, "TURNS/0003.md");
        assert!(tf.contains("| player_input | \"I ask Nella about the cellar.\" |") && tf.contains("STATE.tracks.health | 6 -> 4"), "{tf}");
        assert!(tf.contains("## Rejected requests") && tf.contains("last_turn is the app's"));
        assert!(!g.join("TURNS").join("0003.md").exists(), "game.db, not the .md folder");
        let save = crate::core::store::save_of(&g).unwrap();
        let q1 = |sql: &str| -> Vec<Vec<String>> {
            let c = save.con();
            let mut st = c.prepare(sql).unwrap();
            let n = st.column_count();
            st.query_map([], |r| Ok((0..n).map(|i| match r.get_ref(i).unwrap() {
                rusqlite::types::ValueRef::Text(t) => String::from_utf8_lossy(t).into_owned(),
                rusqlite::types::ValueRef::Integer(i) => i.to_string(),
                rusqlite::types::ValueRef::Real(f) => f.to_string(),
                _ => String::new(),
            }).collect())).unwrap().map(|x| x.unwrap()).collect()
        };
        assert_eq!(q1("SELECT value FROM stat WHERE key='health'"), [["4"]], "typed view fresh");
        assert_eq!(q1("SELECT npc, goal FROM agenda WHERE npc != 'npc:ghost' ORDER BY npc"),
                   [["npc:bo", "keep the key"], ["npc:nella-saye", "keep the key"]]);
        let last = eng.messages.last().unwrap()["content"].as_str().unwrap().to_string();
        assert!(last.ends_with("[saved: turn T0003; 7 changes, 1 refused]"), "{last}"); // + the practice ledger row (Phase 2) + the REFEREE.md row (Phase 5)
        // gender: the new card carries look + pronouns; Nella's card is backfilled from her own agent (same
        // transaction); Bo's existing line is never overwritten (his agent said she/her)
        let npcs = rd(&g, "NPCS.md");
        assert!(npcs.contains("| look | grey shawl |\n| pronouns | she/her |"), "{npcs}");
        assert!(npcs.contains("| voice | dry |\n| pronouns | she/her |"), "{npcs}");
        assert!(npcs.contains("| voice | loud |\n| pronouns | he/him |\n") && npcs.matches("pronouns").count() == 3, "{npcs}");
        assert!(s_sys.contains("a pronouns: line") && s_sys.contains("pronouns: <she/her"), "the Scene Writer is told to write gender");
        let m = last_metrics();
        assert_eq!((m["crew"].as_str(), m["saved"].as_bool(), m["mode"].as_str()), (Some("full"), Some(true), Some("crew")), "{m}");
        for k in ["director", "npc:nella-saye", "npc:bo", "scene", "records"] {
            assert!(m["roles"].get(k).is_some(), "{k}: {m}");
        }
        assert_eq!(m["rounds"].as_u64(), Some(4), "wave 1 + scene counted, the idle wave not: {m}");
        // idle wave results: the event is scheduled, the off-screen NPC's agenda moved, prep waits for turn 4
        assert_eq!(q1("SELECT id, at, state FROM event"), [["flood", "5", "pending"]]);
        assert!(q1("SELECT plan FROM agenda WHERE npc='npc:ghost'")[0][0].contains("waits (at the bridge)"));
        let w_user = &user_of(&calls, "world")[0];
        assert!(w_user.contains("The Ghost (npc:ghost)") && !w_user.contains("Nella Saye (npc:nella-saye)"), "off-screen only");
        assert_eq!(q1("SELECT dept FROM prep WHERE for_turn=4 ORDER BY dept"), [["director"], ["world"]]);
        // ---- turn 4: the scene forgot its list -> one hidden repair call; the Director gets the prep
        let shown = crew_turn(&mut eng, &r, &calls, "I wait.", &plan, vec![vec![scene4.clone()], vec!["Sure.\n@@CHANGES\n[]\n".into()]]);
        assert_eq!(shown, format!("{scene4}\n\n*Referee: health -1 (the partial success carries its cost).*"), "the referee note follows the scene");
        let main: Vec<(String, Value)> = calls.lock().unwrap().iter().filter(|c| !["world", "heart", "prep"].contains(&c.0.as_str())).cloned().collect();
        assert_eq!((main[main.len() - 2].0.as_str(), main[main.len() - 1].0.as_str()), ("scene", "scene"));
        assert!(main.last().unwrap().1["messages"].as_array().unwrap().last().unwrap()["content"].as_str().unwrap().contains("no @@CHANGES list"));
        assert!(rd(&g, "STATE.md").contains("| last_turn | T0004 |"));
        let p_user = &user_of(&calls, "plan")[0];
        assert!(p_user.contains("WHILE THE PLAYER READ") && p_user.contains("OFF-SCREEN someone the hero has not met"), "the Director gets the prep (test 1c: an unmet NPC by role only)");
        assert!(p_user.contains("PREPARED PUSH: the guild collector knocks") && p_user.contains("WORLD: dusk"));
        assert!(q1("SELECT 1 FROM prep WHERE for_turn<=4").is_empty(), "prep consumed");
        // ---- turn 5: the flood is due; the 3rd shared turn for Nella+Bo -> a heart beat (saved on turn 6)
        script(&r, "heart", vec![vec![json!({"kind": "warmth", "beat": "Bo shares his bread with Nella",
                                             "shift": {"trust": 0.5, "affection": 0.1, "tension": -0.05}}).to_string()]]);
        let sc5 = vec![vec![scene4.clone(), CREW_CHANGES.to_string()]];
        crew_turn(&mut eng, &r, &calls, "I listen.", &plan, sc5.clone());
        let p_user = &user_of(&calls, "plan")[0];
        assert!(p_user.contains("EVENT DUE NOW flood: the river floods"), "{}", &p_user[p_user.len().saturating_sub(600)..]);
        assert_eq!(q1("SELECT state FROM event WHERE id='flood'"), [["fired"]]);
        let hk = user_of(&calls, "heart");
        assert!(hk.len() == 1 && hk[0].contains("npc:bo"), "{hk:?}");
        crew_turn(&mut eng, &r, &calls, "I nod.", &plan, sc5);
        let p_user = &user_of(&calls, "plan")[0];
        assert!(p_user.contains("HEART (warmth) between npc:bo and npc:nella-saye: Bo shares his bread"), "{p_user}");
        let rel = rd(&g, "RELATIONSHIPS.md");
        assert!(rel.contains("| npc:bo | npc:nella-saye | 0.50 | 0.50 | 0.05 | T0006 |"), "{rel}"); // shift capped at 0.2
        assert!(rel.contains("| npc:nella-saye | npc:bo | 0.70 | 0.60 | 0.00 | T0006 |"), "{rel}");
        // ---- turn 7 (test 1b): a fragment draft that ignores the move -> ONE repair ask; the better repair replaces it
        let frag = format!("Silence.\nA creak.\nNothing.\nWind.\nDust.\nA cough.\nDark.\n{CREW_CHANGES}");
        let shown = crew_turn(&mut eng, &r, &calls, "I watch the cellar door.", &plan, vec![vec![frag], vec![scene4.clone(), CREW_CHANGES.to_string()]]);
        assert!(shown.contains(&scene4) && !shown.contains("Silence."), "{shown}");
        let fix = user_of(&calls, "scene");
        assert!(fix.len() == 2 && fix[0].starts_with("The player's move, to show first: I watch the cellar door."), "{fix:?}");
        let m = last_metrics();
        assert_eq!((m["scene_fix"]["faults"].clone(), m["scene_fix"]["kept"].as_str()), (json!(["fragments", "move"]), Some("repair")), "{m}");
        crate::core::store::close_under(&games);
        crate::core::store::rm_tree(&games);
        // ---- MEDIUM: one cast call for everyone; SMALL: no cast call
        for (size, want) in [("medium", vec!["cast", "plan"]), ("small", vec!["plan"])] {
            let (mut eng, games, g, r, calls) = crew_setup(&format!("crew-{size}"), size);
            eng.cfg.scene_length = "short".into();
            script(&r, "cast", vec![vec![json!({"npcs": [{"npc": "npc:bo", "wants": "keep the key", "does": "hides the key behind her back",
                "says": "", "feels": "wary", "toward_hero": "curious", "hides": "", "pronouns": "she/her"}]}).to_string()]]);
            crew_turn(&mut eng, &r, &calls, "I look around.", &plan, vec![vec![scene4.clone(), CREW_CHANGES.to_string()]]);
            let roles: Vec<String> = calls.lock().unwrap().iter().map(|c| c.0.clone()).filter(|x| !["world", "heart", "prep", "other"].contains(&x.as_str())).collect();
            let mut w1 = roles[..roles.len() - 1].to_vec();
            w1.sort();
            assert_eq!((w1, roles.last().unwrap().as_str()), (want.iter().map(|s| s.to_string()).collect::<Vec<_>>(), "scene"), "{size}");
            assert!(!calls.lock().unwrap().iter().any(|c| c.0 == "world" || c.0 == "prep"), "{size}: no world move / no prep below full");
            let s_user = &user_of(&calls, "scene")[0];
            assert_eq!(s_user.contains("npc:bo: wants keep the key"), size == "medium", "{size}");
            if size == "medium" {
                let c_user = &user_of(&calls, "cast")[0];
                assert!(c_user.contains("=== NPC Nella Saye (npc:nella-saye) ===") && c_user.contains("=== NPC Bo (npc:bo) ==="));
                let npcs = rd(&g, "NPCS.md"); // the cast call said she/her for Bo: kept he/him
                assert!(npcs.contains("| loud |\n| pronouns | he/him |\n") && !npcs.contains("| dry |\n| pronouns"), "{npcs}");
            }
            assert!(rd(&g, "STATE.md").contains("| last_turn | T0003 |"));
            let sc = calls.lock().unwrap().iter().find(|c| c.0 == "scene").unwrap().1.clone();
            assert!(sc["messages"][0]["content"].as_str().unwrap().contains(&crate::social::crew::length_note("short")), "{size}: short scene note");
            crate::core::store::close_under(&games);
            crate::core::store::rm_tree(&games);
        }
    }
}

/// Phase 2 integration (twin: python test_phase2.py): the code-first commands + the world genesis intercept.
#[cfg(test)]
mod phase2_tests {
    use super::*;

    #[test]
    fn engine_phase2_commands_and_genesis() {
        let base = std::env::temp_dir().join(format!("lb_phase2_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&base);
        let src = base.join("src");
        std::fs::create_dir_all(&src).unwrap();
        let w = |n: &str, t: &str| std::fs::write(src.join(n), t).unwrap();
        w("CAMPAIGN.md", "| field | value |\n|---|---|\n| epoch | Year 312 |\n| rng_seed | 7 |\n| difficulty | fair |\n");
        w("STATE.md", "| field | value |\n|---|---|\n| character_id | mira |\n| last_turn | T0002 |\n| absolute_day | 3 |\n| world_date | Year 312 · 1/4 · 08:00 |\n| position | location=the deep wilds |\n| tracks | health=8/8 |\n| resources | coins=5 |\n| dp | 0 |\n");
        w("CHARACTER.md", "# Mira\n\n## Skills\n| skill | rating |\n|---|---|\n| Swords | 1 |\n\n## Equipment\n| item | qty | kind |\n|---|---|---|\n| Bread | 2 | food |\n");
        let save = crate::core::store::import_folder(&src, Some(&base.join("db"))).unwrap();
        let root = save.dir.clone();
        let cc = |c: &str, a: &str| code_command(&root, c, a, "");
        assert!(cc("/wait", "").unwrap_err().starts_with("Usage: /wait"));
        assert!(cc("/wait", "three bananas").unwrap_err().contains("can't read"));
        let t = crate::core::clock::now(&root);
        let r = cc("/wait", "2 hours").unwrap();
        assert!(r.starts_with("[clock] 2 hours passed") && crate::core::clock::now(&root) == t + 120, "{r}");
        // phase6-update-audit.md #2: time moved with no ops is still a COMMAND turn: the .md carries the new date at once
        assert!(crate::core::store::read_to_string(&root.join("STATE.md")).unwrap()
            .contains(&format!("| world_date | {} |", crate::core::clock::state_fields(&root).0)));
        let r = cc("/timeskip", "3 days").unwrap();
        assert!(r.contains("3 days passed") && crate::world::needs::values(&root).hunger > 0, "{r}");
        assert!(cc("/train", "cooking").unwrap_err().starts_with("Usage: /train"));
        let r = cc("/train", "cooking 2 hours").unwrap();
        assert!(r.starts_with("[practice] ") && r.contains("[clock] 2 hours passed"), "{r}");
        assert!(crate::core::store::read_to_string(&root.join("PRACTICE.md")).unwrap().to_lowercase().contains("cooking"));
        let st = crate::core::store::read_to_string(&root.join("STATE.md")).unwrap();
        assert!(st.contains("| last_turn | T0005 |") && st.contains("| absolute_day |"), "{st}"); // /wait T0003, /timeskip T0004
        let h = crate::world::needs::values(&root).hunger;
        let r = cc("/eat", "bread").unwrap();
        assert!(r.starts_with("[needs] The hero eats Bread") && crate::world::needs::values(&root).hunger < h, "{r}");
        assert_eq!(cc("/eat", "rock").unwrap_err(), "'rock' is not carried");
        // double-edged-items.md: /use = effect + side effect + dependency, all by code (twin: test_phase2.py)
        let a = crate::items::loot::add(&root, &json!({"name": "Ox Draught", "kind": "consumable", "rarity": "uncommon",
            "effect": {"stats": {"might": 1}}, "side_effect": {"stats": {"perception": 1}, "addictive": "low"}}));
        let ops: Vec<crate::core::records::J> = a["ops"].as_array().unwrap().iter().map(crate::core::records::J::from).collect();
        assert!(crate::core::records::apply(&root, &ops, &json!({})).unwrap().rejected.is_empty());
        let r = cc("/use", "ox draught").unwrap();
        let st = crate::core::store::read_to_string(&root.join("STATE.md")).unwrap();
        assert!(r.starts_with("[loot] The hero uses Ox Draught") && st.contains("Ox Draught (might+1)") && st.contains("Ox Draught@"), "{r}");
        assert_eq!(crate::items::loot::dependencies(&root)[0]["tier"], "low");
        assert!(cc("/use", "").unwrap_err().starts_with("Usage: /use"));
        cc("/wait", "1 hour").unwrap(); // the boost ends when the clock moves: the side effect lands
        let st = crate::core::store::read_to_string(&root.join("STATE.md")).unwrap();
        assert!(st.contains("After Ox Draught (perception-1)") && !st.contains("Ox Draught (might+1)") && !st.contains("Ox Draught@"), "{st}");
        let r = cc("/sleep", "watch").unwrap();
        assert!(r.starts_with("[rest] "), "{r}");
        assert!(CODE_NOTES.iter().any(|m| r.starts_with(m)));
        let led = crate::core::store::read_to_string(&root.join(crate::games::diceledger::REL)).unwrap_or_default();
        assert!(led.contains("T0005") || led.contains("| 5 |") || led.matches('\n').count() > 3, "{led}");
        drop(save);
        crate::core::store::close_under(&base);
        // genesis: the brief asks for WORLDTREE.json; the save intercept validates, stores, then locks
        let r = crate::ui::screens::NewGameResult { world: None, genre: "fantasy".into(), campaign: String::new(), rating: "standard".into(),
            difficulty: "fair".into(), pitch: "a river kingdom".into(), hero: vec![], cloak: String::new(), pack: None, pack_game: None, ironman: false, ng_plus: String::new() };
        let b = crate::ui::screens::brief_text(&r);
        assert!(b.contains("WORLDTREE.json") && b.contains("WORLD GENESIS"));
        let games = base.join("games");
        std::fs::create_dir_all(&games).unwrap();
        let sb = Sandbox::new(skillpack::load(), games.clone(), false);
        let out = sb.save(&json!([{"path": "vale/CAMPAIGN.md", "content": "| field | value |\n|---|---|\n"},
                                  {"path": "vale/WORLDTREE.json", "content": "{\"era\": \"medieval\"}"}]), None);
        assert!(out.contains("ERROR: world genesis refused"), "{out}");
        let wv: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/world_vectors.json")).unwrap();
        let sample = wv["validate"][0]["data"].to_string();
        let out = sb.save(&json!([{"path": "vale/WORLDTREE.json", "content": sample}]), None);
        assert!(out.starts_with("stored the world tree"), "{out}");
        assert!(crate::core::store::is_file(&games.join("vale").join("WORLDTREE.md")));
        sb.save(&json!([{"path": "vale/STATE.md", "content": "| field | value |\n|---|---|\n| last_turn | T0002 |\n"}]), None);
        let out = sb.save(&json!([{"path": "vale/WORLDTREE.json", "content": sample}]), None);
        assert!(out.contains("locked"), "{out}");
        crate::core::store::rm_tree(&base);
    }
}
