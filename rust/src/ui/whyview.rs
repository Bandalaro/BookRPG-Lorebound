//! whyview.rs — WHY view, "why did the GM say that?" (docs/features/recall-why-view.md, roadmap Phase 1b).
//! Twin of python rpgtui/ui/whyview.py: for one turn, the recalled MEMORY facts the GM was given (source turn, class,
//! holder) and, per NPC agent in the scene, that NPC's own KNOWLEDGE rows. No model call.
//! `record` is the per-turn store helper (once per crew turn, after the cast's npc_inputs, before Records): one JSON
//! row in game.db `why` (created here on first use; not in the store dumps). An NPC's gm-secret / actor-known rows are
//! stored but never shown (counted as "private").
use crate::social::crew::NpcIn;
use crate::memory::graph::KNOWN_CLASS;
use crate::memory::memory::{build_query, Scene, MEM_MAX};
use crate::core::records::cells;
use crate::ui::theme::Theme;
use crate::core::validate::{FACT, HOLDER, KLASS};
use crossterm::event::{KeyCode, KeyEvent};
use ratatui::prelude::*;
use ratatui::widgets::{Block, BorderType, Borders, Clear, Paragraph, Wrap};
use serde_json::{json, Value};
use std::path::{Path, PathBuf};

const FACT_MAX: usize = 200; // memory.rs FACT_MAX
const TABLE: &str = "CREATE TABLE IF NOT EXISTS why (turn INTEGER PRIMARY KEY, record TEXT NOT NULL)";

// ---------------------------------------------------------------- data (pure; parity with whyview.py)

fn num(s: &str) -> i64 {
    s.chars().skip_while(|c| !c.is_ascii_digit()).take_while(|c| c.is_ascii_digit()).collect::<String>().parse().unwrap_or(0)
}

fn text(s: &str) -> String {
    let t = s.split_whitespace().collect::<Vec<_>>().join(" ");
    if t.chars().count() > FACT_MAX { format!("{}…", t.chars().take(FACT_MAX).collect::<String>()) } else { t }
}

/// recall's `known` -> the facts memory::facts put in the MEMORY block (same order, dedupe and caps).
fn recalled(known: &[crate::memory::ftsindex::Known]) -> Vec<Value> {
    let mut seen = std::collections::HashSet::new();
    known.iter().map(|k| (k, text(&k.fact))).filter(|(_, t)| !t.is_empty() && seen.insert(t.clone())).take(MEM_MAX)
        .map(|(k, t)| json!({"turn": k.turn.unwrap_or(0), "class": k.class.clone().unwrap_or_default(), "holder": k.holder, "fact": t}))
        .collect()
}

/// crew::npc_inputs `knows` (its KNOWLEDGE table heads + that NPC's rows) -> [{turn, class, fact}].
pub fn knows_rows(knows: &str) -> Vec<Value> {
    let mut out = Vec::new();
    let mut head: Vec<String> = Vec::new();
    for ln in knows.split('\n') {
        if !ln.trim().starts_with('|') {
            continue;
        }
        let c = cells(ln);
        let low: Vec<String> = c.iter().map(|x| x.to_lowercase()).collect();
        if low.iter().any(|x| HOLDER.contains(&x.as_str())) {
            head = low;
            continue;
        }
        if head.is_empty() {
            continue;
        }
        let n = head.len().min(c.len());
        // python dict(zip(head, cells)): the last column of a name wins
        let get = |nm: &str| (0..n).rev().find(|&i| head[i] == nm).map(|i| c[i].as_str()).unwrap_or("");
        let pick = |names: &[&str]| names.iter().map(|nm| get(nm)).find(|v| !v.is_empty()).unwrap_or("").to_string();
        let mut fact = pick(FACT);
        if fact.is_empty() {
            fact = (0..n).filter(|&i| !c[i].is_empty() && !HOLDER.contains(&head[i].as_str())).map(|i| c[i].as_str()).collect::<Vec<_>>().join(" · ");
        }
        let cls = pick(KLASS).to_lowercase();
        let cls = if KNOWN_CLASS.contains(&cls.as_str()) { cls } else { "gm-secret".into() };
        out.push(json!({"turn": num(get("turn")), "class": cls, "fact": text(&fact)}));
    }
    out
}

/// The stored recall set of one turn. scenes = memory::scenes (the MEMORY block's past-scene snippets).
pub fn build(turn: i64, player: &str, recall: bool, known: &[crate::memory::ftsindex::Known], npcs: &[NpcIn], scenes: &[Scene]) -> Value {
    json!({"turn": turn, "player": player.trim(), "recall": recall, "facts": recalled(known),
           "scenes": scenes.iter().map(|x| json!({"turn": x.turn, "text": x.text})).collect::<Vec<_>>(),
           "npcs": npcs.iter().map(|n| json!({"id": n.id, "name": n.name, "knows": knows_rows(&n.knows)})).collect::<Vec<_>>()})
}

/// python json.dumps(sort_keys=True, ensure_ascii=False, separators=(",", ":")) (serde_json's map is sorted)
pub fn dumps(rec: &Value) -> String {
    rec.to_string()
}

fn tn(n: i64) -> String {
    if n > 0 { format!("T{n:04}") } else { "T----".into() }
}

fn s<'a>(v: &'a Value, k: &str) -> &'a str {
    v[k].as_str().unwrap_or("")
}

/// (kind, text) rows of the view. kind: h heading, n NPC name, t text, m muted, "" blank.
pub fn lines(rec: Option<&Value>) -> Vec<(String, String)> {
    let mut out: Vec<(String, String)> = Vec::new();
    let mut put = |k: &str, t: String| out.push((k.into(), t));
    let Some(rec) = rec else {
        put("m", "No recall was recorded for this turn. Crew turns record it from now on.".into());
        return out;
    };
    let empty = vec![];
    let facts = rec["facts"].as_array().unwrap_or(&empty);
    let npcs = rec["npcs"].as_array().unwrap_or(&empty);
    put("h", format!("TURN {}", tn(rec["turn"].as_i64().unwrap_or(0))));
    put("m", format!("You: {}", s(rec, "player")));
    put("", String::new());
    put("h", format!("WHAT THE GM WAS GIVEN · {} fact{}", facts.len(), if facts.len() != 1 { "s" } else { "" }));
    if !rec["recall"].as_bool().unwrap_or(false) {
        put("m", "Memory recall was off for this turn (Settings).".into());
    } else if facts.is_empty() && rec["scenes"].as_array().map_or(true, |a| a.is_empty()) {
        put("m", "Nothing matched in the save: the GM worked from the scene and the save files.".into());
    }
    for f in facts {
        let who = if s(f, "holder").is_empty() { String::new() } else { format!(" · {}", crate::social::situation::name_of(s(f, "holder"))) };
        let cls = if s(f, "class").is_empty() { "unclassed" } else { s(f, "class") };
        put("t", format!("{} · {cls}{who} · {}", tn(f["turn"].as_i64().unwrap_or(0)), s(f, "fact")));
    }
    for x in rec["scenes"].as_array().unwrap_or(&empty) { // records before the scene snippets have none
        put("t", format!("{} · scene · {}", tn(x["turn"].as_i64().unwrap_or(0)), s(x, "text")));
    }
    put("", String::new());
    put("h", format!("WHAT EACH NPC KNEW · {} in the scene", npcs.len()));
    if npcs.is_empty() {
        put("m", "No NPC agent ran this turn (nobody with a card in the scene, or a small crew).".into());
    }
    for n in npcs {
        put("n", if s(n, "name").is_empty() { crate::social::situation::name_of(s(n, "id")) } else { s(n, "name").to_string() }); // names only
        let knows = n["knows"].as_array().unwrap_or(&empty);
        let shown: Vec<&Value> = knows.iter().filter(|k| crate::memory::ftsindex::DEFAULT_ALLOWED.contains(&s(k, "class"))).collect();
        for k in &shown {
            put("t", format!("  {} · {} · {}", tn(k["turn"].as_i64().unwrap_or(0)), s(k, "class"), s(k, "fact")));
        }
        if knows.len() > shown.len() {
            put("m", format!("  + {} private (what only they know stays hidden)", knows.len() - shown.len()));
        }
        if knows.is_empty() {
            put("m", "  (nothing recorded)".into());
        }
    }
    out
}

// ---------------------------------------------------------------- store (game.db `why`)

/// Per-turn store helper. Never fails the turn: an error only costs this turn's WHY page (None).
pub fn record(root: &Path, turn: i64, player: &str, npcs: &[NpcIn], recall: bool) -> Option<Value> {
    let (mut known, mut sc) = (Vec::new(), Vec::new());
    if recall && crate::core::store::is_file(&root.join("STATE.md")) {
        let h = crate::ui::hud::Hud::load(root);
        let q = build_query(player, &h.present, &h.position);
        if !q.is_empty() && crate::memory::ftsindex::ensure_index(root).is_ok() { // the Director's MEMORY: FILES "files"
            let files = crate::memory::memory::files_section(root, &h.present, "files");
            (known, sc) = crate::memory::memory::gather(root, player, &h.present, &h.position, MEM_MAX, &[], &files);
        }
    }
    let rec = build(turn, player, recall, &known, npcs, &sc);
    if let Some(sv) = crate::core::store::save_of(root) {
        sv.tx(|c| {
            c.execute_batch(TABLE).map_err(|e| e.to_string())?;
            c.execute("INSERT OR REPLACE INTO why(turn, record) VALUES (?1, ?2)", rusqlite::params![turn, dumps(&rec)])
                .map(|_| ()).map_err(|e| e.to_string())
        }).ok()?;
    }
    Some(rec)
}

/// Recorded turns, oldest first.
pub fn turns(root: &Path) -> Vec<i64> {
    let Some(sv) = crate::core::store::save_of(root) else { return vec![] };
    let c = sv.con();
    if c.execute_batch(TABLE).is_err() {
        return vec![];
    }
    let Ok(mut st) = c.prepare("SELECT turn FROM why ORDER BY turn") else { return vec![] };
    st.query_map([], |r| r.get(0)).map(|it| it.flatten().collect()).unwrap_or_default()
}

pub fn load(root: &Path, turn: i64) -> Option<Value> {
    let sv = crate::core::store::save_of(root)?;
    let c = sv.con();
    c.execute_batch(TABLE).ok()?;
    let txt: String = c.query_row("SELECT record FROM why WHERE turn=?1", [turn], |r| r.get(0)).ok()?;
    serde_json::from_str(&txt).ok()
}

// ---------------------------------------------------------------- the view

#[derive(Debug, PartialEq)]
pub enum Out { None, Close, Act(String) }

/// phase3-wave3-integration.md: the wave-3 windows (python views.PanelScreen builders). Table: the step notes; Board:
/// (hint, what was said); Fame: (selected, details open); Death: (code's facts, the legend: None = being written).
pub enum Panel {
    Table(Vec<String>),
    Board(String, String),
    Arena,
    Fame(PathBuf, usize, bool),
    Death(Value, Option<Value>),
    /// /ghost: what the hero knows of each ghost (ghost-hero.md; python PanelScreen("GHOSTS", ghost.view))
    Ghost,
    /// /lineage: the runs of this world + the what-if letters (lineage-integration.md; python PanelScreen("LINEAGE"))
    Lineage,
}

pub struct View {
    pub dir: PathBuf,
    turns: Vec<i64>,
    i: usize,
    hero: String,
    rec: Option<Value>,
    scroll: u16,
    /// the JOURNAL (/quests /board /party; phase3-wave1-integration.md): Some(tab index into TABS); same window
    journal: Option<usize>,
    /// a wave-3 window instead (table / board / arena + race / Hall of Fame / the end of a run)
    pub panel: Option<Panel>,
}

// ---------------------------------------------------------------- wave 3 windows (python views.py builders)

type Rows = Vec<(String, String)>;

fn r(k: &str, t: impl Into<String>) -> (String, String) {
    (k.to_string(), t.into())
}

fn vs(v: &Value) -> String {
    match v { Value::String(s) => s.clone(), Value::Null => String::new(), x => x.to_string() }
}

/// The tavern table: title + opponent, rules, cards / dice, bet / stake, coins, the ladder hints, legal actions as
/// number keys, the step notes. Twin: python views.table_text.
pub fn table_lines(tv: &Value, notes: &[String]) -> Rows {
    let mut rows = vec![];
    if tv.get("state").is_none() {
        rows.push(r("m", "No game at the table."));
        rows.extend(notes.iter().map(|n| r("t", n.clone())));
        return rows;
    }
    let (st, lim) = (&tv["state"], &tv["limits"]);
    let opp = st["opponent"].as_str().filter(|x| !x.is_empty()).unwrap_or("the house");
    rows.push(r("h", format!("{}  ·  vs {opp}", vs(&st["title"]))));
    rows.push(r("m", vs(&tv["rules"])));
    rows.push(r("", ""));
    rows.push(r("n", vs(&tv["view"])));
    rows.push(r("t", format!("bet {} · stake {} · you hold {} {} · table limit {}", vs(&st["bet"]), vs(&st["stake"]),
        lim["have"].as_i64().unwrap_or(0), vs(&lim["coin"]), vs(&lim["limit"]))));
    rows.extend(tv["hints"].as_array().into_iter().flatten().map(|h| r("m", format!("  {}", vs(h)))));
    rows.push(r("", ""));
    rows.push(r("h", "ACTIONS"));
    rows.extend(tv["legal"].as_array().into_iter().flatten().enumerate().map(|(i, a)| r("t", format!("  {}  {}", i + 1, vs(a)))));
    rows.push(r("t", "  r  read the table · c  cheat (risky)"));
    rows.push(r("", ""));
    rows.extend(notes[notes.len().saturating_sub(6)..].iter().map(|n| r("t", n.clone())));
    rows
}

fn glyph(game: &str, ch: char) -> String {
    let g = match ch {
        'K' => "♔", 'Q' => "♕", 'R' => "♖", 'N' => "♘", 'P' => "♙", 'k' => "♚", 'q' => "♛", 'r' => "♜", 'n' => "♞", 'p' => "♟",
        'w' => "●", 'W' => "◉",
        'b' if game == "checkers" => "○", 'B' if game == "checkers" => "◎",
        'B' => "♗", 'b' => "♝",
        '.' => " ",
        c => return c.to_string(),
    };
    g.to_string()
}

/// The chess / checkers board from boardgames::grid: 8x8, flipped when the hero plays Black; the last move's squares in
/// ( ), a checked king in < >; file / rank labels. Twin: python views.board_view (no square colours here).
pub fn board_lines(g: Option<&Value>, hint: &str, say: &str) -> Rows {
    let Some(g) = g else { return vec![r("t", "No board game is open: /chess or /checkers <npc> [stake].")] };
    let (gr, st) = (crate::games::boardgames::grid(g), crate::games::boardgames::status(g));
    let game = g["game"].as_str().unwrap_or("");
    let mut ranks: Vec<usize> = (0..8).collect(); // index 0 = rank 8
    let mut files: Vec<usize> = (0..8).collect();
    if gr["flip"] == true {
        ranks.reverse();
        files.reverse();
    }
    let last: Vec<String> = gr["last"].as_array().into_iter().flatten().map(vs).collect();
    let check = vs(&gr["check"]);
    let mut rows = vec![];
    for i in ranks {
        let row: Vec<char> = gr["rows"][i].as_str().unwrap_or("").chars().collect();
        let rank = 8 - i;
        let mut line = format!(" {rank} ");
        for &f in &files {
            let sq = format!("{}{rank}", (b'a' + f as u8) as char);
            let ch = row.get(f).copied().unwrap_or('.');
            let dark = (f + rank) % 2 == 1;
            let gl = if ch == '.' && dark { "·".to_string() } else { glyph(game, ch) };
            line += &if sq == check { format!("<{gl}>") } else if last.contains(&sq) { format!("({gl})") } else { format!(" {gl} ") };
        }
        rows.push(r("t", line));
    }
    rows.push(r("m", format!("   {}", files.iter().map(|f| format!(" {} ", (b'a' + *f as u8) as char)).collect::<String>())));
    rows.push(r("", ""));
    let npc = g["npc"].as_str().filter(|x| !x.is_empty()).unwrap_or("opponent");
    let who = if st["turn"] == g["hero"] { "you" } else { npc };
    rows.push(r("n", format!("{game} vs {npc} · stake {} · to move: {who}{}{}", vs(&g["stake"]),
        if st["check"] == true { " · CHECK" } else { "" },
        if st["over"] == true { format!(" · over: {}", vs(&st["reason"])) } else { String::new() })));
    let moves: Vec<String> = g["moves"].as_array().into_iter().flatten().map(vs).collect();
    if !moves.is_empty() {
        rows.push(r("m", format!("moves: {}", moves[moves.len().saturating_sub(12)..].join(" "))));
    }
    if !hint.is_empty() {
        rows.push(r("h", hint));
    }
    if !say.is_empty() {
        rows.extend(say.split('\n').map(|l| r("t", l)));
    }
    rows
}

/// /arena: the ladder (rank, record, next rank), the booked bout, the known foes; then the open / last race.
pub fn arena_lines(root: &Path) -> Rows {
    let a = crate::games::arena::ladder(root);
    if let Some(e) = a["error"].as_str() {
        return vec![r("m", e)];
    }
    let next = a["next_at"].as_i64().unwrap_or(0);
    let mut rows = vec![r("h", format!("ARENA · {} (rank {}) · {} won · {} lost{}", vs(&a["rank_name"]), vs(&a["rank"]), vs(&a["wins"]),
        vs(&a["losses"]), if next != 0 { format!(" · next rank at {next} wins") } else { String::new() }))];
    let b = &a["bout"];
    rows.push(r("t", if b.is_object() {
        format!("booked: {} vs {} (tier {}) · fee {} · purse {} · score {}-{}", vs(&b["id"]), vs(&b["foe"]), vs(&b["tier"]), vs(&b["fee"]),
                vs(&b["purse"]), vs(&b["hero_pts"]), vs(&b["foe_pts"]))
    } else { "no bout booked (/arena book <foe>)".into() }));
    rows.push(r("", ""));
    rows.push(r("h", "FOES"));
    let foes = a["foes"].as_array().cloned().unwrap_or_default();
    rows.extend(foes.iter().map(|f| r("t", format!("  ◆ {} ({}) · tier {} · {} · {}-{}", vs(&f["name"]), vs(&f["id"]), vs(&f["tier"]),
        vs(&f["style"]), vs(&f["wins"]), vs(&f["losses"])))));
    if foes.is_empty() {
        rows.push(r("m", "  none yet (/arena seek)"));
    }
    rows.push(r("", ""));
    rows.extend(race_rows(root));
    rows
}

/// /race: the open (else the latest) race: field with ratings + fair odds, places once run, the hero's bets.
pub fn race_rows(root: &Path) -> Rows {
    let rc = crate::games::arena::race_view(root, "");
    if rc.as_object().map_or(true, |o| o.is_empty()) {
        return vec![r("m", "No race (/race enter|watch [foot|mount]).")];
    }
    let w = vs(&rc["winner"]);
    let mut rows = vec![r("h", format!("RACE · {} ({}, tier {}) · {}{}", vs(&rc["name"]), vs(&rc["kind"]), vs(&rc["tier"]), vs(&rc["state"]),
        if w.is_empty() { String::new() } else { format!(" · winner {w}") }))];
    for x in rc["field"].as_array().into_iter().flatten() {
        let place = x["place"].as_i64().unwrap_or(0);
        rows.push(r(if x["hero"].as_i64().unwrap_or(0) != 0 || x["hero"] == true { "n" } else { "t" },
            format!("  {:<22} rating {}  odds {:.2}{}", vs(&x["name"]), vs(&x["rating"]), x["odds"].as_f64().unwrap_or(0.0) / 100.0,
                if place != 0 { format!("  total {}  place {place}", vs(&x["total"])) } else { String::new() })));
    }
    for b in rc["bets"].as_array().into_iter().flatten() {
        let paid = b["paid"].as_i64().unwrap_or(0);
        rows.push(r("m", format!("  bet {} on {} at {:.2}{}", vs(&b["stake"]), vs(&b["runner"]), b["odds"].as_f64().unwrap_or(0.0) / 100.0,
            if paid != 0 { format!(" -> paid {paid}") } else { String::new() })));
    }
    rows
}

/// The Hall of Fame: one plaque per legend (name, fate, days, world, epitaph); ⏎ = details. Twin: python hall_text.
pub fn hall_lines(games: &Path, sel: usize, detail: bool) -> Rows {
    let hs = crate::pack::legacy::hall(games);
    if hs.is_empty() {
        return vec![r("m", "No legends yet. A hero who dies (Ironman) or retires (/retire) is enshrined here.")];
    }
    let mut rows = vec![];
    for (i, h) in hs.iter().enumerate() {
        let list = |k: &str| h[k].as_array().into_iter().flatten().map(vs).collect::<Vec<_>>().join("; ");
        let days = h["days"].as_i64().filter(|d| *d != 0).map_or("?".to_string(), |d| d.to_string());
        rows.push(r(if i == sel { "h" } else { "n" }, format!("{} {} {} · {} · {days} days · {}", if i == sel { "▸" } else { " " },
            if h["fate"] == "dead" { "☠" } else { "❧" }, vs(&h["hero"]), vs(&h["fate"]), vs(&h["world"]))));
        rows.push(r("m", format!("     {}", vs(&h["epitaph"]))));
        if detail && i == sel {
            rows.push(r("t", format!("     {}", vs(&h["legend"]))));
            rows.push(r("t", format!("     deeds: {}", list("deeds"))));
            rows.push(r("t", format!("     notable: {}", list("notable"))));
            rows.push(r("t", format!("     remembered: {}", vs(&h["remembered"]))));
            rows.push(r("m", format!("     New Game+: {}", if vs(&h["pack"]).is_empty() { "no world pack" } else { "New Game -> From a world pack -> this legend" })));
        }
    }
    rows
}

/// The end of a run: 'Here ends the tale of <hero>' + code's facts; the legend once enshrined (None = writing).
pub fn death_lines(rec: &Value, leg: Option<&Value>) -> Rows {
    let days = rec["days"].as_i64().map_or("?".to_string(), |d| d.to_string());
    let mut rows = vec![r("", ""), r("h", format!("  Here ends the tale of {}", vs(&rec["hero"]))), r("", ""),
        r("t", format!("  {} · {days} days · {} turns · {}", vs(&rec["fate"]), vs(&rec["turns"]), vs(&rec["ended"])))];
    if !vs(&rec["cause_code"]).is_empty() {
        rows.push(r("t", format!("  {}", vs(&rec["cause_code"]))));
    }
    rows.extend(rec["deeds"].as_array().into_iter().flatten().map(|d| r("m", format!("  ◆ {}", vs(d)))));
    match leg {
        None => rows.push(r("m", "  The chronicler writes their legend…")),
        Some(l) if l.as_object().is_some_and(|o| !o.is_empty()) => {
            rows.push(r("", ""));
            rows.push(r("n", format!("  “{}”", vs(&l["epitaph"]))));
            rows.push(r("t", format!("  {}", vs(&l["legend"]))));
            rows.push(r("t", format!("  {}", vs(&l["remembered"]))));
            rows.push(r("h", format!("  Enshrined in the Hall of Fame.{}", if vs(&l["pack"]).is_empty() { "" }
                else { "  New Game+ can begin in this world (New Game -> From a world pack)." })));
        }
        Some(_) => {}
    }
    rows
}

// ---------------------------------------------------------------- journal: quests / board / party

pub const TABS: [&str; 10] = ["quests", "board", "party", "calendar", "codex", "home", "roads", // + wave 2
                             "ripples", "standing", "learning"]; // + Phase 5 (world-ripple.md), + Phase 6 (phase6-ui-audit.md), + educational-genre.md

/// The wave-2 journal tabs: CALENDAR (today, soon, every almanac event), CODEX (codex::entries ONLY: the sections the
/// hero has unlocked, never the locked gm-secret text), HOME (housing CODE FACTS lines + each stash) and ROADS (known
/// roads from here, the road the hero stopped on, fast-travel places, dungeons here). Twin: python views._wave2_lines.
fn wave2_lines(root: &Path, tab: &str) -> Vec<(String, String)> {
    let row = |k: &str, t: String| (k.to_string(), t);
    let sv = |v: &Value| match v { Value::String(s) => s.clone(), Value::Null => String::new(), x => x.to_string() };
    let num = |v: &Value| v.as_i64().unwrap_or(0);
    let mut out = Vec::new();
    match tab {
        "learning" => { // educational-genre.md: the LEARNING.md skills report, as the GM wrote it
            let text = String::from_utf8_lossy(&crate::core::store::read(&root.join("LEARNING.md")).unwrap_or_default()).into_owned();
            for l in text.lines().filter(|l| !l.starts_with("# ")).map(str::trim) {
                let k = if l.starts_with('#') { "h" } else if l.starts_with('>') { "m" } else { "t" };
                out.push(row(k, l.trim_start_matches(['#', '>', ' ']).to_string()));
            }
            if out.is_empty() { out.push(row("m", "No learning log: an educational campaign in classroom mode keeps one (LEARNING.md).".into())); }
        }
        "standing" => { // phase6-ui-audit.md: the situation shift on a check now + faction standing + prices here
            let f = crate::social::situation::facts(root, None);
            let why = crate::social::situation::assess(root, &serde_json::json!({"actor": f.hero, "capability": 99}), &serde_json::json!({}), &f)
                .map(|a| crate::social::situation::why_text(&a)).unwrap_or_default();
            out.push(row("h", "YOUR CHECKS NOW".into()));
            let sit = crate::social::situation::facts_lines(root);
            let lines: Vec<&str> = std::iter::once(why.as_str()).chain(sit.split('\n')).filter(|l| !l.is_empty()).collect();
            if lines.is_empty() { out.push(row("m", "   No shift: checks roll at the world's baseline.".into())); }
            out.extend(lines.into_iter().map(|l| row("t", l.to_string())));
            out.push(row("", String::new()));
            out.push(row("h", "STANDING · MARKET HERE".into()));
            let tr = crate::social::trade::facts_lines(root, None);
            let lines: Vec<&str> = tr.split('\n').filter(|l| !l.is_empty()).collect();
            if lines.is_empty() { out.push(row("m", "   No faction has an opinion of the hero yet, and no merchant trades here.".into())); }
            out.extend(lines.into_iter().map(|l| row("t", l.to_string())));
            let kl = crate::social::karma::view_lines(root);   // karma.md: the felt band, its effects, the last deeds
            if let Some((h, rest)) = kl.split_first() {
                out.push(row("", String::new()));
                out.push(row("h", h.clone()));
                out.extend(rest.iter().map(|l| row("t", l.clone())));
            }
            let ml = crate::power::mutations::view_lines(root);   // body-mutations.md: the parts, their price, the instability meter
            if let Some((h, rest)) = ml.split_first() {
                out.push(row("", String::new()));
                out.push(row("h", h.clone()));
                out.extend(rest.iter().map(|l| row("t", l.clone())));
            }
            let fl = crate::social::fame::view_lines(root);   // reputation-fame.md: fame / infamy by region
            if !fl.is_empty() {
                out.push(row("", String::new()));
                out.extend(fl);
            }
        }
        "ripples" => { // world-ripple.md must-fix 7: only what the hero has heard of, newest last
            let js = crate::world::ripple::journal(root);
            out.push(row("h", format!("RIPPLES · {}", js.len())));
            for j in &js {
                out.push(row("n", format!("◆ {} · {}", sv(&j["cause"]), sv(&j["act"]))));
                for c in j["chain"].as_array().into_iter().flatten() {
                    out.push(row("t", format!("   → {}", sv(c))));
                }
            }
            if js.is_empty() {
                out.push(row("m", "   Nothing the hero did has come back to them yet.".into()));
            }
        }
        "calendar" => {
            let cal = crate::core::clock::calendar(root);
            out.push(row("h", format!("TODAY · {}", crate::core::clock::render(crate::core::clock::now(root), &cal))));
            for e in crate::world::almanac::today(root, None, None) {
                let span = if num(&e["days"]) > 1 { format!(" · day {}/{}", sv(&e["day_n"]), sv(&e["days"])) } else { String::new() };
                let about = sv(&e["about"]);
                out.push(row("n", format!("◆ {}  [{}{span}]", sv(&e["title"]), sv(&e["kind"]))));
                out.push(row("m", format!("   {}", if about.is_empty() { "-".to_string() } else { about })));
            }
            out.push(row("", String::new()));
            out.push(row("h", "SOON".into()));
            let soon = crate::world::almanac::upcoming(root, None, None);
            for e in &soon {
                let k = num(&e["in"]);
                out.push(row("n", format!("◆ {}  [{} · {} · in {k} day{}]", sv(&e["title"]), sv(&e["kind"]), sv(&e["date"]), if k > 1 { "s" } else { "" })));
            }
            if soon.is_empty() {
                out.push(row("m", "   nothing in the next days".into()));
            }
            let evs = crate::world::almanac::events(root);
            out.push(row("", String::new()));
            out.push(row("h", format!("ALMANAC · {}", evs.len())));
            for e in &evs {
                let (d, m) = (sv(&e["day"]), sv(&e["month"]));
                let when = match e["recur"].as_str().unwrap_or("") {
                    "weekly" => format!("weekday {d}"),
                    "monthly" => format!("day {d} of each month"),
                    "yearly" => format!("month {m} day {d}"),
                    r => r.to_string(),
                };
                let days = if num(&e["days"]) > 1 { format!(", {} days", sv(&e["days"])) } else { String::new() };
                out.push(row("t", format!("   {} — {}, {when}{days}", sv(&e["title"]), sv(&e["kind"]))));
            }
            if evs.is_empty() {
                out.push(row("m", "   No festivals, markets or holy days known yet.".into()));
            }
        }
        "codex" => {
            let es = crate::world::codex::entries(root);
            for (kind, head) in [("beast", "BESTIARY"), ("lore", "LORE")] {
                let group: Vec<&Value> = es.iter().filter(|e| e["kind"] == kind).collect();
                // full: every foe the hero has faced (FOES.md) is in the bestiary, codex text or not
                let met: Vec<Value> = if kind != "beast" { vec![] } else {
                    let seen: Vec<String> = group.iter().map(|e| sv(&e["title"]).to_lowercase()).collect();
                    crate::power::trials::foe_rows(root).into_iter().filter(|f| {
                        let n = if sv(&f["name"]).is_empty() { sv(&f["family"]) } else { sv(&f["name"]) };
                        !seen.contains(&n.to_lowercase())
                    }).collect()
                };
                out.push(row("h", format!("{head} · {}", group.len() + met.len())));
                for f in &met {
                    let n = if sv(&f["name"]).is_empty() { sv(&f["family"]) } else { sv(&f["name"]) };
                    out.push(row("n", format!("◆ {n}")));
                    let det: Vec<String> = [sv(&f["family"]), sv(&f["tier"]), sv(&f["state"])].into_iter().filter(|x| !x.is_empty()).collect();
                    out.push(row("m", format!("   {}", det.join(", "))));
                }
                for e in &group {
                    out.push(row("n", format!("◆ {}", sv(&e["title"]))));
                    for s in e["sections"].as_array().into_iter().flatten() {
                        let st = s["status"].as_str().unwrap_or("");
                        out.push(row(if st == "known" { "t" } else { "m" }, format!("   {}{}", sv(&s["text"]), if st == "rumour" { "  (rumour)" } else { "" })));
                    }
                    if num(&e["locked"]) != 0 {
                        out.push(row("m", format!("   {} more to learn", sv(&e["locked"]))));
                    }
                }
                if group.is_empty() && met.is_empty() {
                    out.push(row("m", "   nothing learned yet".into()));
                }
                out.push(row("", String::new()));
            }
        }
        "home" => {
            out.push(row("h", "HOME".into()));
            let lines = crate::world::housing::facts_lines(root, None);
            out.extend(lines.split('\n').filter(|l| !l.is_empty()).map(|l| row("t", l.to_string())));
            if out.len() == 1 {
                out.push(row("m", "The hero owns or rents nothing, and keeps no animals (/rent, /buyhome, /mount, /pet).".into()));
            }
            for h in crate::world::housing::db(root).map(|s| crate::world::housing::holdings(&s)).unwrap_or_default() {
                let items: Vec<String> = crate::world::housing::stash(root, &h.id).iter().map(|i| format!("{} ×{}", sv(&i["item"]), sv(&i["qty"]))).collect();
                out.push(row("m", format!("   stash of {}: {}", h.name, if items.is_empty() { "empty".to_string() } else { items.join(", ") })));
            }
        }
        _ => { // roads
            let (cal, here) = (crate::core::clock::calendar(root), crate::world::explore::origin(root));
            let hn = crate::world::explore::name(root, &here).to_uppercase();
            out.push(row("h", format!("ROADS FROM {}", if hn.is_empty() { "-".to_string() } else { hn })));
            let words = &crate::world::explore::d()["danger_words"];
            let rs = if here.is_empty() { vec![] } else { crate::world::explore::routes(root, Some(here.as_str())) };
            for r in &rs {
                out.push(row("n", format!("◆ {}  [{} on foot · {}{}]", crate::world::explore::name(root, &sv(&r["to"])),
                    crate::core::clock::span_text(num(&r["minutes"]), &cal), sv(&words[num(&r["danger"]) as usize]),
                    if num(&r["walked"]) != 0 { " · walked" } else { "" })));
                if !sv(&r["name"]).is_empty() {
                    out.push(row("m", format!("   {}", sv(&r["name"]))));
                }
            }
            if out.len() == 1 {
                out.push(row("m", "   No known roads from here.".into()));
            }
            let road = crate::world::explore::pos(root).1;
            if !road.is_empty() {
                out.push(row("m", format!("   stopped on the road to {} (/travel there goes on at half the time)", crate::world::explore::name(root, &road))));
            }
            let known: Vec<String> = crate::world::explore::known(root).iter().map(|x| crate::world::explore::name(root, x)).collect();
            out.push(row("", String::new()));
            out.push(row("h", "FAST TRAVEL".into()));
            out.push(row("t", format!("   {}", if known.is_empty() { "-".to_string() } else { known.join(", ") })));
            // never a room's foes / traps: only the dungeon / room headline lines
            let heads: Vec<String> = ["fact_dungeon", "fact_room"].iter()
                .map(|k| crate::world::explore::d()[*k].as_str().unwrap_or("").split('{').next().unwrap_or("").to_string()).collect();
            let facts: Vec<(String, String)> = crate::world::explore::facts_lines(root).split('\n')
                .filter(|l| heads.iter().any(|h| l.starts_with(h.as_str()))).map(|l| row("t", l.to_string())).collect();
            if !facts.is_empty() {
                out.push(row("", String::new()));
                out.push(row("h", "DUNGEONS".into()));
                out.extend(facts);
            }
        }
    }
    out
}

/// [kind, text] rows of one journal tab: the quest log (open / done / failed, objective ticks, due time), the bounty
/// board here (postings beyond the hero's reach muted) or the party. Read-only, zero model calls. Twin: python
/// views.journal_lines.
pub fn journal_lines(dir: &Path, tab: &str) -> Vec<(String, String)> {
    if TABS[3..].contains(&tab) {
        return wave2_lines(dir, tab);
    }
    // python str(): None / True / False spelled the python way
    let pv = |v: &Value| match v { Value::String(s) => s.clone(), Value::Null => "None".to_string(),
                                   Value::Bool(b) => (if *b { "True" } else { "False" }).to_string(), x => x.to_string() };
    let coin = pv(&crate::world::quests::tmpl(dir)["coin"]);
    let (cal, now) = (crate::core::clock::calendar(dir), crate::core::clock::now(dir));
    let members = crate::social::party::members(dir);
    let row = |k: &str, t: String| (k.to_string(), t);
    let quest = |q: &Value, out: &mut Vec<(String, String)>| {
        let open = matches!(q["state"].as_str(), Some("offered" | "accepted"));
        let due = match q["deadline"].as_i64() {
            Some(dl) if open => format!(" · due {} (in {})", crate::core::clock::render(dl, &cal), crate::core::clock::span_text(dl - now, &cal)),
            _ => String::new(),
        };
        let or_dash = |k: &str| { let x = q[k].as_str().unwrap_or(""); if x.is_empty() { "-".to_string() } else { x.to_string() } };
        out.push(row("n", format!("◆ {}  [{} · rank {} · {} {coin}]", pv(&q["title"]), pv(&q["state"]), pv(&q["rank"]), pv(&q["reward"]))));
        out.push(row("m", format!("   {} · giver {} @ {}{due}", pv(&q["kind"]), or_dash("giver"), or_dash("place"))));
        for o in q["objectives"].as_array().into_iter().flatten() {
            out.push(row("t", format!("   {} {}", if o[1] == true { "☑" } else { "☐" }, pv(&o[0]))));
        }
        let items: Vec<String> = q["items"].as_array().into_iter().flatten().map(pv).collect();
        if !items.is_empty() {
            out.push(row("m", format!("   items: {}", items.join(", "))));
        }
        let personal: Vec<String> = members.iter().filter(|m| Some(m.quest.as_str()) == q["id"].as_str()).map(|m| m.name.clone()).collect();
        if !personal.is_empty() {
            out.push(row("m", format!("   personal quest of {}", personal.join(", "))));
        }
    };
    let mut out = Vec::new();
    match tab {
        "quests" => {
            let log = crate::world::quests::log(dir);
            let heads: [(&str, &[&str]); 3] = [("OPEN", &["offered", "accepted"]), ("DONE", &["done"]), ("FAILED / EXPIRED", &["failed", "expired"])];
            for (head, states) in heads {
                let qs: Vec<&Value> = log.iter().filter(|q| states.contains(&q["state"].as_str().unwrap_or(""))).collect();
                out.push(row("h", format!("{head} · {}", qs.len())));
                for q in &qs {
                    quest(q, &mut out);
                }
                if qs.is_empty() {
                    out.push(row("m", "   none".into()));
                }
                out.push(row("", String::new()));
            }
        }
        "board" => {
            let b = crate::world::quests::board(dir, None);
            if b["settlement"].as_str().unwrap_or("").is_empty() {
                return vec![row("m", "No board here: the hero is not in a settlement.".into())];
            }
            out.push(row("h", format!("{} · {} · your rank {} {}", pv(&b["label"]), pv(&b["name"]), pv(&b["rank"]), pv(&b["rank_name"]))));
            let posts = b["postings"].as_array().cloned().unwrap_or_default();
            for q in &posts {
                let n = out.len();
                quest(q, &mut out);
                if q["open"] != true {
                    for r in out[n..].iter_mut() {
                        r.0 = "m".into();
                    }
                    out[n].1 += "  (beyond your rank)";
                }
            }
            if posts.is_empty() {
                out.push(row("m", "No postings.".into()));
            }
        }
        _ => {
            out.push(row("h", format!("PARTY · {}/{}", members.len(), crate::social::party::n("cap"))));
            let or_none = |v: &[String]| if v.is_empty() { "none".to_string() } else { v.join(", ") };
            for m in &members {
                let place = crate::social::party::d()["text"]["where"][m.status.as_str()].as_str().unwrap_or("").to_string();
                let watch = crate::social::party::t(if crate::social::party::can_watch(m) { "watch_yes" } else { "watch_no" });
                out.push(row("n", format!("◆ {}  [{place} · loyalty {}/{} {}]", m.name, m.loyalty, crate::social::party::l("max"), crate::social::party::band(m.loyalty))));
                out.push(row("m", format!("   {watch}")));
                out.push(row("t", format!("   skills: {} · gear: {}", or_none(&m.skills), or_none(&m.gear))));
                if !m.quest.is_empty() {
                    let title = crate::world::quests::get(dir, &m.quest).map_or(m.quest.clone(), |q| pv(&q["title"]));
                    out.push(row("m", format!("   personal quest: {title}")));
                }
            }
            if members.is_empty() {
                out.push(row("m", "No companions travel with the hero.".into()));
            }
        }
    }
    out
}

impl View {
    /// Opens on `turn` (default: the newest recorded turn).
    pub fn open(dir: PathBuf, turn: Option<i64>, hero: &str) -> View {
        let turns = turns(&dir);
        let i = turn.and_then(|t| turns.iter().position(|&x| x == t)).unwrap_or(turns.len().saturating_sub(1));
        let mut v = View { dir, turns, i, hero: hero.to_string(), rec: None, scroll: 0, journal: None, panel: None };
        v.reload();
        v
    }

    /// The JOURNAL on `tab` (quests / board / party; unknown = quests); `hero` = the banner line (charview::who).
    pub fn journal(dir: PathBuf, tab: &str, hero: &str) -> View {
        let i = TABS.iter().position(|t| *t == tab).unwrap_or(0);
        View { dir, turns: vec![], i: 0, hero: hero.to_string(), rec: None, scroll: 0, journal: Some(i), panel: None }
    }

    /// A wave-3 window on `dir` (python views.PanelScreen).
    pub fn panel(dir: PathBuf, p: Panel) -> View {
        View { dir, turns: vec![], i: 0, hero: String::new(), rec: None, scroll: 0, journal: None, panel: Some(p) }
    }

    pub fn is_death(&self) -> bool {
        matches!(self.panel, Some(Panel::Death(..)))
    }

    fn panel_rows(&self) -> (String, Rows, &'static str) {
        match self.panel.as_ref() {
            Some(Panel::Table(notes)) => ("TAVERN TABLE".into(), table_lines(&crate::core::engine::table_view(&self.dir), notes),
                                          " 1-9 act · r read · c cheat · esc leave "),
            Some(Panel::Board(hint, say)) => ("BOARD".into(), board_lines(crate::core::engine::board_get(&self.dir).as_ref(), hint, say),
                                              " /move <move> play · /resign give up · esc back "),
            Some(Panel::Arena) => ("ARENA · RACE".into(), arena_lines(&self.dir), " ↑↓ scroll · esc back "),
            Some(Panel::Fame(g, sel, d)) => ("HALL OF FAME".into(), hall_lines(g, *sel, *d), " ↑↓ pick · ⏎ details · esc back "),
            Some(Panel::Death(rec, leg)) => ("THE END".into(), death_lines(rec, leg.as_ref()), " esc to the title "),
            Some(Panel::Ghost) => ("GHOSTS".into(), crate::social::ghost::view(&self.dir).lines().map(|l| r("t", l)).collect(), " ↑↓ scroll · esc back "),
            Some(Panel::Lineage) => ("LINEAGE".into(), crate::world::lineage::panel_text(&self.dir).lines().map(|l| r("t", l)).collect(), " ↑↓ scroll · esc back "),
            None => (String::new(), vec![], ""),
        }
    }

    fn reload(&mut self) {
        self.rec = self.turns.get(self.i).and_then(|&t| load(&self.dir, t));
        self.scroll = 0;
    }

    pub fn key(&mut self, k: KeyEvent) -> Out {
        if let Some(p) = self.panel.as_mut() {
            match (p, k.code) {
                (_, KeyCode::Esc) => return Out::Close,
                (Panel::Table(_), KeyCode::Char(c)) if c.is_ascii_digit() && c != '0' => {
                    let legal = crate::core::engine::table_view(&self.dir)["legal"].clone();
                    if let Some(a) = legal.get(c as usize - '1' as usize).and_then(Value::as_str) {
                        return Out::Act(a.to_string());
                    }
                }
                (Panel::Table(_), KeyCode::Char('r')) => return Out::Act("read".into()),
                (Panel::Table(_), KeyCode::Char('c')) => return Out::Act("cheat".into()),
                (Panel::Fame(g, sel, _), KeyCode::Up | KeyCode::Down) => {
                    let n = crate::pack::legacy::hall(g.as_path()).len();
                    if n > 0 {
                        *sel = if k.code == KeyCode::Down { (*sel + 1) % n } else { (*sel + n - 1) % n };
                    }
                }
                (Panel::Fame(_, _, d), KeyCode::Enter) => *d = !*d,
                (_, KeyCode::Up) => self.scroll = self.scroll.saturating_sub(1),
                (_, KeyCode::Down) => self.scroll = self.scroll.saturating_add(1),
                (_, KeyCode::PageUp) => self.scroll = self.scroll.saturating_sub(10),
                (_, KeyCode::PageDown) => self.scroll = self.scroll.saturating_add(10),
                _ => {}
            }
            return Out::None;
        }
        if let Some(j) = self.journal { // ←→ cycle the tabs, esc back
            match k.code {
                KeyCode::Esc => return Out::Close,
                KeyCode::Left => (self.journal, self.scroll) = (Some((j + TABS.len() - 1) % TABS.len()), 0),
                KeyCode::Right => (self.journal, self.scroll) = (Some((j + 1) % TABS.len()), 0),
                KeyCode::Up => self.scroll = self.scroll.saturating_sub(1),
                KeyCode::Down => self.scroll = self.scroll.saturating_add(1),
                KeyCode::PageUp => self.scroll = self.scroll.saturating_sub(10),
                KeyCode::PageDown => self.scroll = self.scroll.saturating_add(10),
                _ => {}
            }
            return Out::None;
        }
        match k.code {
            KeyCode::Esc | KeyCode::Char('w') => return Out::Close,
            KeyCode::Left if self.i > 0 => { self.i -= 1; self.reload() }
            KeyCode::Right if self.i + 1 < self.turns.len() => { self.i += 1; self.reload() }
            KeyCode::Up => self.scroll = self.scroll.saturating_sub(1),
            KeyCode::Down => self.scroll = self.scroll.saturating_add(1),
            KeyCode::PageUp => self.scroll = self.scroll.saturating_sub(10),
            KeyCode::PageDown => self.scroll = self.scroll.saturating_add(10),
            _ => {}
        }
        Out::None
    }

    pub fn draw(&mut self, f: &mut Frame, area: Rect, t: &Theme) {
        let tab = self.journal.map(|j| TABS[j]);
        let (ptitle, prows, phint) = self.panel_rows();
        let title = if self.panel.is_some() { ptitle } else { tab.map_or("WHY DID THE GM SAY THAT?".to_string(), str::to_uppercase) };
        let mut head = vec![Span::styled(" ◆ ", t.label()), Span::styled(title, Style::default().fg(t.text).add_modifier(Modifier::BOLD))];
        head.push(if self.hero.is_empty() { Span::raw(" ") } else { Span::styled(format!(" ▸ {} ", self.hero), t.muted()) });
        let pos = match tab { // the journal's tab strip: "▸ QUESTS  board  party"
            Some(tb) => format!(" {} ", TABS.iter().map(|x| if *x == tb { format!("▸ {}", x.to_uppercase()) } else { x.to_string() }).collect::<Vec<_>>().join("  ")),
            None if self.turns.is_empty() => String::new(),
            None => format!(" {}/{} ", self.i + 1, self.turns.len()),
        };
        let hint = if self.panel.is_some() { phint } else if tab.is_some() { " ←→ tab · ↑↓ scroll · esc back " } else { " ←→ turn · ↑↓ scroll · esc back " };
        let block = Block::default().borders(Borders::ALL).border_type(BorderType::QuadrantOutside).border_style(Style::default().fg(t.accent))
            .style(Style::default().bg(t.panel).fg(t.text)).padding(ratatui::widgets::Padding::horizontal(1)).title(Line::from(head))
            .title(Line::from(Span::styled(pos, t.label())).right_aligned())
            .title_bottom(Line::from(Span::styled(hint, t.muted())).right_aligned());
        let inner = block.inner(area);
        f.render_widget(Clear, area);
        f.render_widget(block, area);
        t.bevel(f.buffer_mut(), area, true);
        let rows = if self.panel.is_some() { prows } else { match tab { Some(tb) => journal_lines(&self.dir, tb), None => lines(self.rec.as_ref()) } };
        self.scroll = self.scroll.min(rows.len().saturating_sub(1) as u16);
        let text: Vec<Line> = rows.into_iter().map(|(k, s)| {
            let st = match k.as_str() {
                "h" => Style::default().fg(t.accent).add_modifier(Modifier::BOLD),
                "n" => Style::default().fg(t.text).add_modifier(Modifier::BOLD),
                "m" => t.muted(),
                _ => Style::default().fg(t.text),
            };
            Line::from(Span::styled(s, st))
        }).collect();
        f.render_widget(Paragraph::new(text).wrap(Wrap { trim: false }).scroll((self.scroll, 0)), inner);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn seed(name: &str) -> PathBuf {
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/memory_vectors.json")).unwrap();
        let d = std::env::temp_dir().join(format!("rpg-why-{}-{name}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        for (rel, body) in v["fixture"].as_object().unwrap() {
            let p = d.join(rel);
            std::fs::create_dir_all(p.parent().unwrap()).unwrap();
            std::fs::write(&p, body.as_str().unwrap()).unwrap();
        }
        d
    }

    fn case(d: &Path, c: &Value) -> Option<Value> {
        let inputs: Vec<NpcIn> = c["npcs"].as_array().unwrap().iter()
            .map(|p| crate::social::crew::npc_inputs(d, p[0].as_str().unwrap(), p[1].as_str().unwrap())).collect();
        record(d, c["turn"].as_i64().unwrap(), c["player"].as_str().unwrap(), &inputs, c["recall"].as_bool().unwrap())
    }

    fn pairs(v: &Value) -> Vec<(String, String)> {
        v.as_array().unwrap().iter().map(|p| (p[0].as_str().unwrap().to_string(), p[1].as_str().unwrap().to_string())).collect()
    }

    #[test]
    fn whyview_vectors() {
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/whyview_vectors.json")).unwrap();
        let d = seed("vec");
        let cases = v["cases"].as_array().unwrap();
        assert!(!cases.is_empty());
        for c in cases {
            let rec = case(&d, c).unwrap();
            assert_eq!(dumps(&rec), c["record"].as_str().unwrap(), "record {:?}", c["player"]);
            let ls = lines(Some(&rec));
            assert_eq!(ls, pairs(&c["lines"]), "lines {:?}", c["player"]);
            assert!(!format!("{ls:?}").to_lowercase().contains("assassin"), "gm-secret shown");
        }
        assert_eq!(lines(None), pairs(&v["empty"]));
        let sc = lines(Some(&build(9, "x", true, &[], &[], &[Scene { turn: 30, text: "The carriage rolled past.".into() }])));
        assert!(sc.contains(&("t".into(), "T0030 · scene · The carriage rolled past.".into())) && sc[4].0 == "t", "{sc:?}");
        // store round trip: game.db `why`
        crate::core::store::open_campaign(&d).unwrap();
        let c0 = &cases[0];
        let t0 = c0["turn"].as_i64().unwrap();
        case(&d, c0).unwrap();
        let mut c1 = c0.clone();
        c1["turn"] = json!(t0 + 1);
        case(&d, &c1).unwrap();
        assert_eq!(turns(&d), vec![t0, t0 + 1]);
        assert_eq!(dumps(&load(&d, t0).unwrap()), c0["record"].as_str().unwrap());
        assert!(load(&d, 1).is_none());
        let mut view = View::open(d.clone(), None, "Ana");
        assert_eq!(view.i, 1);
        let k = |c| KeyEvent::new(c, crossterm::event::KeyModifiers::NONE);
        view.key(k(KeyCode::Left));
        assert_eq!((view.i, view.key(k(KeyCode::Esc))), (0, Out::Close));
        let mut term = ratatui::Terminal::new(ratatui::backend::TestBackend::new(90, 30)).unwrap();
        term.draw(|f| { let a = f.area(); view.draw(f, a, &Theme::new(crate::ui::theme::DEFAULT_ACCENT)) }).unwrap();
        crate::core::store::close_dir(&d);
        let _ = std::fs::remove_dir_all(&d);
    }

    #[test]
    fn journal_learning_tab() {
        // educational-genre.md: the LEARNING.md tab (twin: python test_phase3)
        let d = std::env::temp_dir().join(format!("lb-learning-{}", std::process::id()));
        std::fs::create_dir_all(&d).unwrap();
        assert_eq!(journal_lines(&d, "learning")[0].0, "m");
        std::fs::write(d.join("LEARNING.md"), "# LEARNING\n## Chapter 1\n- Creativity: 2 -> 3\n> Debrief: why the rope?\n").unwrap();
        let got: Vec<(String, String)> = journal_lines(&d, "learning");
        let want: Vec<(String, String)> = [("h", "Chapter 1"), ("t", "- Creativity: 2 -> 3"), ("m", "Debrief: why the rope?")]
            .iter().map(|(a, b)| (a.to_string(), b.to_string())).collect();
        assert_eq!(got, want);
        let _ = std::fs::remove_dir_all(&d);
    }
}
