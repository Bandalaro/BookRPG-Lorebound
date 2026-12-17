//! The move bar as the TUI routes it: rust/src/main.rs App::submit and its helpers (wave3, game_view, table_act,
//! death, ghost_why, p5_why, open_why, look_screen / shop_cmd, run_ooc / run_pack / run_search / run_recall /
//! run_graph, start_export, the Msg::Home answer). The commands, checks and order of the Python GUI
//! (gui/python/lorebound_gui/commands.py), with the Rust engine's calls and texts. The TUI's outputs map onto the window:
//!   transcript.push(md)  -> gm(): a GM entry in the story pane (story.render; a ``` block as it is)
//!   run_turn(text)       -> crate::run_turn: the window's turn worker (busy, the bar off until its Done)
//!   self.why / self.look -> screen(): the TUI's own screen hosted in the centre pane (tuiview + tuihost)
//!   notice               -> status
//!   thread::spawn        -> a worker that posts Msg::Cmd -> on_msg() on the UI thread
//! Every move ends in ONE Msg::Done: a turn's own, or route's when nothing runs on (so the bar and a script see a
//! command end the way a turn ends).
use crate::tuihost::Scr;
use crate::tuiview::{self, OnClose};
use crate::{status, story, Msg, State, Ui};
use lorebound_core::art::{assetlib, lookui, lpc_look, shopui};
use lorebound_core::core::config::Config;
use lorebound_core::core::engine::{self, CODE_CMDS, GAME_ASKS, HOME_ASKS, PREPARING, READ_ONLY};
use lorebound_core::core::{hw, saves, store, tokens, validate};
use lorebound_core::games::{boardgames, diceledger};
use lorebound_core::memory::{ftsindex, guard, knows, referee, summaries};
use lorebound_core::pack::{export, legacy, worldpack};
use lorebound_core::power::{ladder, skillfx};
use lorebound_core::social::{ghost, shop};
use lorebound_core::ui::{charview, hud, screens, whyview};
use lorebound_core::world::{explore, lineage, ripple};
use serde_json::{json, Value};
use std::path::{Path, PathBuf};
use std::rc::Rc;

const NO_GAME: &str = "*(No active campaign under `games/`.)*";
const OOC: [&str; 9] = ["/validate", "/doctor", "/search", "/recall", "/graph", "/export", "/pack", "/verify", "/knows"];
const JOURNAL: [&str; 9] = ["/quests", "/board", "/party", "/calendar", "/codex", "/roads", "/ripples", "/standing", "/learning"];
/// rust/src/main.rs HELP (= python hud.HELP): the app's own commands, shown in front of the GM's /help answer.
const HELP: [&str; 17] = [
    "App commands (code, no story turn unless noted):",
    "  Journal  /quests /board /party /calendar /codex /home /roads /ripples /standing /learning  (←→ tabs)",
    "  Views    i inventory · k skills · j journal · m scene · w or /why [turn] · /fame · /ghost · /lineage",
    "           /arena · /race · /table · /boardgame",
    "  Time     /wait <duration> · /timeskip <duration> · /sleep · /rest · /eat <dish> · /use <item>",
    "           /train <skill> <duration> · /travel <place> · /enter <room>",
    "  Trade    /haggle <ware> · /buy <ware> [qty] · /identify · /repair · /upgrade <item>",
    "  Look     /look your LPC look (part + colour per slot) · /buy alone: try on the wares here · t in the bag: try on",
    "           m then p: the place's imported picture, framed",
    "  Home     /rent · /buyhome · /hire · /mount · /pet · /home upgrade <what>  (the AI invents it)",
    "           /stash put|take <item> [qty] · /stable <animal>",
    "  Games    /play <game> <bet> · /chess|/checkers <npc> [stake] · /move · /resign · /bet",
    "           /fish · /cook <recipe> : <items> · /contest <dish> · /arena seek|book|yield · /race enter|watch|run",
    "  Memory   /recall <query> · /search <query> · /graph <id> · /knows <npc> · /verify (dice ledger)",
    "  Run      /status · /export · /pack · /audit · /validate · /doctor · /calibrate · /retire",
    "  Keys     ctrl+s settings · ctrl+o import art · f1 or /credits · f2 stage · ctrl+c title",
    "           esc cancels the turn in progress (nothing saved; your move comes back)",
];

/// A worker's result for the UI thread (python on_msg kinds; the TUI's Msg::Ooc / Msg::Home / Msg::Legend).
pub enum Cmd {
    /// a GM entry (the /export report)
    Gm(String),
    /// a HOME_ASKS / GAME_ASKS answer: (cmd, the note or the error)
    Home(String, Result<String, String>),
    /// /calibrate: (report, local_profile, local_profile_auto)
    Calibrated(String, String, String),
    /// THE END's legend (enshrined)
    Legend(Value),
}

// ------------------------------------------------------------------ the routing (App::submit, after the "› move" line)
/// A move from the bar (submit drew the "› move" line and set busy): the TUI's checks in its order.
pub fn route(ui: &Rc<Ui>, st: &Rc<State>, text: &str) {
    if !route_(ui, st, text) { free(st); }
}

/// true = a turn or a worker runs on and posts the move's Done itself.
fn route_(ui: &Rc<Ui>, st: &Rc<State>, text: &str) -> bool {
    let word = text.split_whitespace().next().unwrap_or("");
    let cmd = word.to_lowercase();
    if cmd == "/credits" {
        credits(ui, st);
        return false;
    }
    let arg = text[word.len()..].trim();
    if cmd == "/why" { // `/why [turn]`: none = the newest recorded turn, T42 / 42 = that turn, anything else = usage
        let num = arg.trim_start_matches(['T', 't']);
        if !arg.is_empty() && !(!num.is_empty() && num.bytes().all(|b| b.is_ascii_digit())) {
            gm(ui, st, "**/why**\n\n```\nUsage: /why [turn]  (e.g. /why 42)\n```");
            return false;
        }
        let n = if arg.is_empty() { None } else { num.parse().ok() };
        ghost_why(ui, st); // ghost-hero.md: the hero's acts that turned a ghost off its old path
        p5_why(ui, st, n); // Phase 5: ripple chains + skill precedents + travel time
        why(ui, st, n);
        return false;
    }
    if cmd == "/audit" {
        audit(ui, st);
        return false;
    }
    if cmd == "/calibrate" { // low-end-phase-CDE.md §C: the bar stays off while the local model is measured
        gm(ui, st, "*(calibrating the local model through Ollama, about 20 s...)*");
        calibrate(st);
        return true;
    }
    if cmd == "/look" || cmd == "/shop" || (cmd == "/buy" && arg.is_empty()) { // the look setting / the MERCHANT screen
        look_screen(ui, st, &cmd, arg);
        return false;
    }
    if OOC.contains(&cmd.as_str()) { // read-only dev surface: never routed to the model (CODE-01)
        run_ooc(ui, st, &cmd, arg);
        return false;
    }
    if JOURNAL.contains(&cmd.as_str()) || (cmd == "/home" && arg.is_empty()) { // the journal views (no model call)
        journal(ui, st, &cmd[1..]);
        return false;
    }
    if wave3(ui, st, &cmd, arg) { // games, Hall of Fame, /retire, sealed runs
        return false;
    }
    if CODE_CMDS.contains(&cmd.as_str()) { // code first (time, needs, practice, coins), then a turn narrates the note
        return code_cmd(ui, st, &cmd, arg, text);
    }
    if HOME_ASKS.contains(&cmd.as_str()) || GAME_ASKS.contains(&cmd.as_str()) { // the AI invents it, code prices it
        let Some(game) = game(st) else { gm(ui, st, NO_GAME); return false };
        status(ui, &[Some(PREPARING)]);
        ask(st, game, cmd, arg.to_string(), text.to_string());
        return true;
    }
    if cmd == "/help" { // the app's own commands first, then the GM's own /help answer
        gm(ui, st, &format!("```\n{}\n```", HELP.join("\n")));
    }
    if cmd == "/status" { // the token meter first, then the GM's own /status answer
        if let Some(g) = current(st) { gm(ui, st, &format!("```\n{}\n```", tokens::status_lines(&slug(&g)).join("\n"))); }
    }
    // the GM hears the equip / buy lines first (not shown in the story)
    let lines = charview::combine(&std::mem::take(&mut *st.app_lines.borrow_mut()));
    crate::run_turn(ui, st, match lines { Some(l) => format!("{l}\n{text}"), None => text.to_string() });
    true
}

/// A worker's result, on the UI thread (on_poll Msg::Cmd). Twin: python on_msg.
pub fn on_msg(ui: &Rc<Ui>, st: &Rc<State>, c: Cmd) {
    match c {
        Cmd::Gm(md) => gm(ui, st, &md),
        Cmd::Home(cmd, r) => home_done(ui, st, &cmd, r),
        Cmd::Calibrated(msg, profile, auto) => { // hw::run set the profile: the window's config keeps it for the next engine
            { let mut c = st.cfg.borrow_mut(); (c.local_profile, c.local_profile_auto) = (profile, auto); }
            gm(ui, st, &format!("**/calibrate**\n\n```\n{msg}\n```"));
            free(st);
        }
        Cmd::Legend(leg) => { // into THE END panel (a closed view ignores it)
            if let Some(Scr::Why(v)) = st.tui.borrow_mut().host.as_mut().and_then(|h| h.stack.last_mut()) {
                if let Some(whyview::Panel::Death(_, l)) = v.panel.as_mut() { *l = Some(leg); }
            }
        }
    }
}

// ------------------------------------------------------------------ outputs
/// A GM entry in the story pane. Under a streaming turn (the /export report) it goes in front of the turn's entry,
/// which re-renders below it (the TUI mounts it after; either way nothing is lost). Twin: python gm.
pub fn gm(ui: &Ui, st: &State, md: &str) {
    let k = st.gm_start.get();
    if k < 0 { ui.story.add("gm", runs(md)); return; }
    ui.story.insert(k as usize, "gm", runs(md)); // its own bubble, above the streaming one
    st.gm_start.set(k + 1);
}

/// story::render, but a ``` block is shown as it is (a report, not prose: no marks, no dialogue colour, no fence
/// lines), as the TUI's richtext shows code. Twin: python runs.
pub fn runs(md: &str) -> Vec<story::Run> {
    let (mut out, mut part, mut code): (Vec<story::Run>, Vec<&str>, bool) = (vec![], vec![], false);
    for line in md.split('\n').chain(["```"]) {
        if !line.trim().starts_with("```") {
            part.push(line);
            continue;
        }
        if !part.is_empty() {
            if !out.is_empty() { out.push(("\n".into(), "text", false, false, false)); }
            let p = part.join("\n");
            if code { out.push((p, "text", false, false, false)) } else { out.extend(story::render(&p)) }
        }
        part.clear();
        code = !code;
    }
    out
}

/// The move is over with no turn: the bar comes back through the same Done a turn ends with.
fn free(st: &State) { let _ = st.tx.send(Msg::Done); }

/// push_screen: `scr` in the centre pane; `on_close` once it is dismissed. Twin: python screen.
fn screen(ui: &Ui, st: &State, scr: Scr, cap: &str, on_close: Option<OnClose>) {
    let game = current(st);
    let dir = game.clone().unwrap_or_else(|| PathBuf::from(&st.cfg.borrow().games_dir));
    tuiview::show(ui, st, scr, dir, game.as_deref().map(hud::world_for), cap, on_close);
    crate::set_view(ui, "tui");
    crate::script::focus(&ui.tui);
}

/// The TUI's current_campaign: this session's campaign if it wrote one, else the open save, else the newest save
/// (opened like Load). try_lock: never block the UI on a turn in flight (the TUI's session_campaign).
pub fn current(st: &State) -> Option<PathBuf> {
    if let Some(c) = st.engine.try_lock().ok().and_then(|g| g.as_ref().and_then(|e| e.campaign())) { return Some(c); }
    if let Some(g) = st.game_dir.borrow().clone() { return Some(g); }
    let found = saves::scan(&st.cfg.borrow().games_dir).into_iter().next()?;
    store::open_campaign(&found.path).ok().map(|_| found.path)
}

/// current() once the GM has saved it (STATE.md).
fn game(st: &State) -> Option<PathBuf> { current(st).filter(|g| store::is_file(&g.join("STATE.md"))) }

fn slug(g: &Path) -> String { g.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default() }

pub fn hero(st: &State) -> String { st.vit_h.borrow().as_ref().map_or(String::new(), |h| h.hero.clone()) }

// ------------------------------------------------------------------ views
/// The Credits screen: BookRPG + the LPC artists of the characters on the band (lpc-art.md).
fn credits(ui: &Ui, st: &State) {
    let specs = st.scene.borrow().as_ref().map_or(vec![], |v| v.stage.lpc_specs());
    screen(ui, st, Scr::Credits(screens::Credits::new(&specs)), "Credits", None);
}

/// j / the journal commands: the JOURNAL view on `tab`.
fn journal(ui: &Ui, st: &State, tab: &str) {
    let Some(game) = game(st) else { return gm(ui, st, NO_GAME) };
    let who = charview::who(&game, &hero(st));
    screen(ui, st, Scr::Why(whyview::View::journal(game, tab, &who)), "Journal", None);
}

/// WHY view (recall-why-view.md): what the GM was given + what each NPC knew, per crew turn.
fn why(ui: &Ui, st: &State, turn: Option<i64>) {
    let Some(game) = current(st) else {
        return status(ui, &[Some("No campaign yet \u{2014} the WHY view opens once the GM has saved the campaign.")]);
    };
    let h = hero(st);
    screen(ui, st, Scr::Why(whyview::View::open(game, turn, &h)), "Why", None);
}

/// "/why — ghosts": the hero's acts that turned a ghost off its old path (ghost-hero.md).
fn ghost_why(ui: &Ui, st: &State) {
    let Some(game) = game(st) else { return };
    let ch = ghost::changes(&game);
    if ch.is_empty() { return; }
    let gs = ghost::ghosts(&game);
    let name = |id: &str| gs.iter().find(|g| g["id"] == id).and_then(|g| g["name"].as_str()).unwrap_or(id).to_string();
    let lines: Vec<String> = ch.iter().map(|c| {
        let what = c["what"].as_str().unwrap_or("");
        format!("- your act at {} turned {} off their old path{}", c["cause"].as_str().unwrap_or(""), name(c["ghost"].as_str().unwrap_or("")),
                if what.is_empty() { " (a hidden path)".to_string() } else { format!(": {what}") })
    }).collect();
    gm(ui, st, &format!("**/why \u{2014} ghosts**\n\n{}", lines.join("\n")));
}

/// /why [turn]: the ripples the hero knows of that started at that turn (none = the last 5) + the skill precedents
/// stored that turn (none = the last 5) + the travel time code added that turn (none = the last turn).
fn p5_why(ui: &Ui, st: &State, turn: Option<i64>) {
    let Some(game) = game(st) else { return };
    let key = turn.map(|t| format!("T{t:04}"));
    let hit = |v: &Value| key.as_deref().is_none_or(|k| v.as_str() == Some(k));
    let last5 = |v: Vec<String>| v[v.len().saturating_sub(5)..].to_vec();
    let rs = last5(ripple::journal(&game).iter().filter(|j| hit(&j["cause"])).map(|j| j["text"].as_str().unwrap_or("").to_string()).collect());
    let ps = last5(skillfx::precedent_rows(&game).iter().filter(|c| hit(&c["turn"])).map(|c| format!("{}: {} -> {}",
        c["skill"].as_str().unwrap_or(""), c["situation"].as_str().unwrap_or(""), c["shape"].as_str().unwrap_or(""))).collect());
    let ts = explore::floor_lines(&game, turn); // the travel-time floor's clock rows (engine-fixes-2026-12-15.md)
    let mut out: Vec<String> = vec![];
    for (head, xs) in [("ripples", rs), ("skill precedents", ps), ("travel time", ts)] {
        if xs.is_empty() { continue; }
        if !out.is_empty() { out.push(String::new()); }
        out.extend([format!("**/why \u{2014} {head}**"), String::new()]);
        out.extend(xs.iter().map(|x| format!("- {x}")));
    }
    if !out.is_empty() { gm(ui, st, &out.join("\n")); }
}

/// /look: the LOOK screen; /shop [merchant] and a bare /buy: the MERCHANT screen.
fn look_screen(ui: &Ui, st: &State, cmd: &str, arg: &str) {
    let Some(game) = game(st) else { return gm(ui, st, NO_GAME) };
    let Some((words, gear, rows, rating)) = lookui::hero_parts(&game) else { return gm(ui, st, "*(The LPC art is not installed: assets/lpc.)*") };
    if cmd == "/look" {
        let s = lookui::LookScreen::new(Some(&game), words, gear, Some(rows), "hero", rating, "LOOK");
        return screen(ui, st, Scr::Look(lookui::Screen::Look(s)), "Look", None);
    }
    if shop::merchants_here(&game).is_empty() {
        return gm(ui, st, "*(No merchant here. `/buy <ware> [qty]` buys from one; the shop opens where wares are sold.)*");
    }
    let mid = if cmd == "/shop" && !arg.is_empty() { shop::merchant_of(&game, arg) } else { None };
    let dressed = lpc_look::dress(&words, &gear, Some(&rows), rating);
    let s = shopui::ShopScreen::new(&game, dressed, gear, Some(rows), rating, mid.as_deref(), None);
    screen(ui, st, Scr::Look(lookui::Screen::Shop(s)), "Merchant", None);
}

/// The shop's /buy /haggle /sell (the MERCHANT screen's keys): the typed code-command path, the note or the error back
/// to the screen, a turn narrates the note. One turn at a time (the TUI would start a second one). Twin: python shop_cmd.
pub fn shop_cmd(ui: &Ui, st: &State, text: &str) -> String {
    let Some(game) = game(st) else { return "No active campaign.".into() };
    if st.busy.get() { return "The GM is writing \u{2014} trade when the turn ends.".into(); }
    let (cmd, arg) = text.split_once(' ').unwrap_or((text, ""));
    match engine::code_command(&game, cmd, arg.trim(), text) {
        Ok(note) => { crate::run_turn(ui, st, note.clone()); note }
        Err(e) => e,
    }
}

// ------------------------------------------------------------------ code + read-only commands
/// /audit (referee.md must-fix 4): the referee's catches + the 30 s gate + the hooks backlog.
fn audit(ui: &Ui, st: &State) {
    let Some(game) = game(st) else { return gm(ui, st, NO_GAME) };
    let mut lines = referee::audit_lines(&game);
    if lines.is_empty() { lines.push("No referee catches yet.".into()); }
    lines.push(String::new());
    lines.extend(referee::speed_lines(None, &slug(&game)));
    let miss = skillfx::missing_hooks(&game);
    if !miss.is_empty() { lines.extend([String::new(), format!("Missing hooks (dev backlog): {}", miss.join(", "))]); }
    gm(ui, st, &format!("**/audit**\n\n```\n{}\n```", lines.join("\n")));
}

/// /calibrate (worker): hw::run measures the local model; the engine lock is held, so a turn sent meanwhile waits and
/// then plays the new profile (the TUI's /calibrate).
fn calibrate(st: &State) {
    let (mut cfg, eng, tx) = (st.cfg.borrow().clone(), st.engine.clone(), st.tx.clone());
    std::thread::spawn(move || {
        let mut guard = eng.lock().unwrap_or_else(|p| p.into_inner());
        let msg = hw::run(&mut cfg);
        if let Some(e) = guard.as_mut() { e.set_profile(&cfg.local_profile, &cfg.local_profile_auto); }
        drop(guard);
        let _ = tx.send(Msg::Cmd(Cmd::Calibrated(msg, cfg.local_profile, cfg.local_profile_auto)));
    });
}

/// The OOC commands: a report card, never a model call (/export's diaries run on a worker; the bar is free).
/// /validate and /doctor for the player: every reason stays; a quoted row that is (or defaults to) a GM secret loses its
/// text ("...: | npc:x | known | the secret" -> "...: (row hidden: GM secret)"); repeats fold into one "(xN)".
/// Twin: python player_view.
pub fn player_view(report: &str) -> String {
    let mut out: Vec<(String, usize)> = vec![];
    for ln in report.split('\n') {
        let ln = match ln.find(": |") {
            Some(k) if ln.to_lowercase().contains("gm-secret") => format!("{}: (row hidden: GM secret)", &ln[..k]),
            _ => ln.to_string(),
        };
        match out.last_mut() {
            Some(last) if last.0 == ln => last.1 += 1,
            _ => out.push((ln, 1)),
        }
    }
    out.into_iter().map(|(ln, n)| if n > 1 { format!("{ln}  (x{n})") } else { ln }).collect::<Vec<_>>().join("\n")
}

fn run_ooc(ui: &Ui, st: &State, cmd: &str, arg: &str) {
    let Some(game) = current(st) else { return gm(ui, st, NO_GAME) };
    let name = slug(&game);
    let index = || ftsindex::ensure_index(&game).map(|_| ()).map_err(|e| format!("\u{26a0} index error: {e}"));
    let report = match cmd {
        "/validate" => player_view(&validate::validate_text(&validate::validate(&game))),
        "/doctor" => player_view(&validate::preflight_text(&validate::preflight(&game))),
        "/verify" => {
            let (ok, _, msg) = diceledger::verify(&game, Some(diceledger::seed_of(&game)));
            format!("{}{msg}", if ok { "\u{2713} " } else { "\u{2717} " })
        }
        "/knows" => knows::command(&game, arg),
        "/export" => { // world-lineage.md: the run's chapter (LINEAGE.md) is current in every export
            chapter(&game, &st.cfg.borrow().player_alias);
            gm(ui, st, &format!("**/export \u{2014} {name}**\n\n*(writing the story book and the NPC diaries\u{2026})*"));
            let (tx, cfg, g) = (st.tx.clone(), st.cfg.borrow().clone(), game.clone());
            std::thread::spawn(move || {
                let r = export_report(&g, cfg.is_ready().then_some(&cfg));
                let _ = tx.send(Msg::Cmd(Cmd::Gm(format!("**/export \u{2014} {name}**\n\n```\n{r}\n```"))));
            });
            return;
        }
        "/pack" => pack_report(&game, &st.cfg.borrow().player_alias),
        "/graph" if arg.is_empty() => "Usage: /graph <entity-id>  (e.g. /graph npc:nella-saye)".into(),
        "/graph" => index().and_then(|_| ftsindex::neighbors(&game, arg, 40).map_err(|e| format!("\u{26a0} graph error: {e}")))
            .map_or_else(|e| e, |nb| ftsindex::format_neighbors(&nb)),
        "/recall" if arg.is_empty() => "Usage: /recall <query>".into(),
        "/recall" => index().and_then(|_| ftsindex::recall(&game, arg, 8, 1, lorebound_core::recall_allowed(), None, 30, 60)
            .map_err(|e| format!("\u{26a0} recall error: {e}"))).map_or_else(|e| e, |rc| {
                // lineage-integration.md: "World so far" above the turn snippets
                let world = summaries::world_lines(&game, arg, Some(&rc.seeds));
                let head = if world.is_empty() { String::new() } else { world.join("\n") + "\n" };
                head + &ftsindex::format_recall(&rc)
            }),
        _ if arg.is_empty() => "Usage: /search <query>".into(),
        _ => index().and_then(|_| ftsindex::search(&game, arg, 8).map_err(|e| format!("\u{26a0} search error: {e}")))
            .map_or_else(|e| e, |hits| ftsindex::format_search(arg, &hits)),
    };
    gm(ui, st, &format!("**{cmd} \u{2014} {name}**\n\n```\n{report}\n```"));
}

/// /pack: code only, never a GM turn. An old campaign (no snapshot) is rebuilt from its T0000 facts and the facts play
/// rewrote are left out (worldpack::settle). The TUI's run_pack.
fn pack_report(game: &Path, alias: &str) -> String {
    if !store::exists(&game.join(worldpack::GENESIS)) { worldpack::rebuild(game); }
    let n = worldpack::settle(game);
    let ch = chapter(game, alias);
    match worldpack::pack(game) {
        Ok(p) => {
            let old = if n > 0 { format!("This campaign predates world packs: its starting world was rebuilt from the facts stamped T0000; {n} facts play changed were left out.\n") } else { String::new() };
            // player-imported pictures may be someone else's work (player-assets.md "Safety / rights")
            let rights = if assetlib::entries(game).is_empty() { String::new() } else { format!("\n{}", worldpack::ASSET_RIGHTS) };
            format!("World pack written to {}\n{ch}{old}Share that file; others load it with New Game -> From a world pack, or bring your hero \
                     into their own world as a ghost: /ghost import <this file>. A pack from another branch of this world meets this one with \
                     /lineage import <pack>.{rights}", p.display())
        }
        Err(e) => format!("pack failed: {e}"),
    }
}

/// world-lineage.md: this run's chapter into LINEAGE.md (alias = the player alias setting) -> a report line (the
/// TUI's chapter; rust/src/main.rs is not in the library).
fn chapter(dir: &Path, alias: &str) -> String {
    let r = lineage::append_chapter(dir, alias, "", None, "");
    if r.get("error").is_some() { return String::new(); }
    format!("Lineage: chapter {} written ({} world changes).\n", r["run"].as_str().unwrap_or(""), r["changes"])
}

/// /export (worker): the story book + the NPC diaries; `cfg` Some = the AI polishes each diary from that NPC's own
/// record, None = the plain record diaries. The TUI's run_export.
fn export_report(dir: &Path, cfg: Option<&Config>) -> String {
    let rating = Some(validate::campaign_rating(dir)).filter(|v| !v.is_empty()).unwrap_or_else(|| "standard".into());
    let line = guard::rating_line(&rating); // content-guard.md: the rating line on the diary calls too
    let line = &line;
    let ask = cfg.map(|c| move |m: &[Value]| engine::complete(c, &guard::rated(m[0]["content"].as_str().unwrap_or(""), line),
        m[1]["content"].as_str().unwrap_or(""), knows::kn("diary_max_tokens") as u32));
    let ask_ref = ask.as_ref().map(|a| a as &(dyn Fn(&[Value]) -> Result<String, String> + Sync));
    let (nav, sec) = knows::book_html(&knows::diaries(dir, ask_ref, &format!("Content rating: {rating}")));
    match export::export_story(dir, (&nav, &sec)) {
        Ok(p) => format!("Story book written to {}", p.display()),
        Err(e) => format!("export failed: {e}"),
    }
}

/// CODE_CMDS: code first (time, needs, practice, coins), then a turn narrates the note; an error is a card, no turn.
fn code_cmd(ui: &Ui, st: &State, cmd: &str, arg: &str, text: &str) -> bool {
    let Some(game) = game(st) else { gm(ui, st, NO_GAME); return false };
    match engine::code_command(&game, cmd, arg, text) {
        Ok(note) => { crate::run_turn(ui, st, note); true }
        Err(e) => { gm(ui, st, &format!("**{cmd}**\n\n```\n{e}\n```")); false }
    }
}

/// HOME_ASKS / GAME_ASKS (worker): the engine's home_ask / game_ask (a model call; the engine lock is held) ->
/// home_done on the UI thread.
fn ask(st: &State, game: PathBuf, cmd: String, arg: String, text: String) {
    let (eng, tx) = (st.engine.clone(), st.tx.clone());
    std::thread::spawn(move || {
        let r = match eng.lock().unwrap_or_else(|p| p.into_inner()).as_ref() {
            Some(e) if GAME_ASKS.contains(&cmd.as_str()) => e.game_ask(&game, &cmd, &arg, &text),
            Some(e) => e.home_ask(&game, &cmd, &arg, &text),
            None => Err("no engine".into()),
        };
        let _ = tx.send(Msg::Cmd(Cmd::Home(cmd, r)));
    });
}

/// The ask's answer (the TUI's Msg::Home): an error card; /ghost /lineage a card, no turn; /fish /contest /race their
/// result card, then the turn; a /play /move game that goes on opens its view; else a turn narrates the note.
fn home_done(ui: &Rc<Ui>, st: &Rc<State>, cmd: &str, r: Result<String, String>) {
    status(ui, &[Some("")]);
    let note = match r {
        Ok(n) => n,
        Err(e) => { gm(ui, st, &format!("**{cmd}**\n\n```\n{e}\n```")); return free(st) }
    };
    if cmd == "/ghost" || cmd == "/lineage" { // a friend's hero imported / a branch met / a letter
        gm(ui, st, &format!("**{cmd}**\n\n```\n{note}\n```"));
        return free(st);
    }
    if matches!(cmd, "/fish" | "/contest" | "/race") {
        let card = note.strip_prefix("[games] ").unwrap_or(&note);
        let card = card.strip_suffix(" (/bet <runner> <stake>, /race run)").unwrap_or(card);
        gm(ui, st, &format!("**{cmd}**\n\n```\n{card}\n```"));
    }
    let open = current(st).is_some_and(|g| match cmd {
        "/play" => engine::table_view(&g).get("state").is_some(),
        "/move" => engine::board_get(&g).is_some(),
        _ => false,
    });
    if open { // the game goes on: its view, no narrated turn yet
        free(st);
        return game_view(ui, st, cmd, &note);
    }
    crate::run_turn(ui, st, note);
}

// ------------------------------------------------------------------ wave 3 (phase3-wave3-integration.md)
/// Views (/table /boardgame /arena /race with no argument, /fame, /ghost, /lineage), /retire, and the read-only memorial
/// of a sealed run. true = handled.
fn wave3(ui: &Rc<Ui>, st: &Rc<State>, cmd: &str, arg: &str) -> bool {
    let games = PathBuf::from(&st.cfg.borrow().games_dir);
    if cmd == "/fame" {
        screen(ui, st, Scr::Why(whyview::View::panel(games.clone(), whyview::Panel::Fame(games, 0, false))), "Hall of Fame", None);
        return true;
    }
    let Some(game) = game(st) else { return false };
    let sealed = legacy::writable(&game);
    if !sealed.is_empty() && !READ_ONLY.contains(&cmd) {
        gm(ui, st, &format!("*({sealed} Views, /export, /recall, /search and /fame still work.)*"));
        return true;
    }
    let panel = |p, cap| { screen(ui, st, Scr::Why(whyview::View::panel(game.clone(), p)), cap, None); true };
    match cmd {
        "/table" | "/boardgame" if arg.is_empty() => { game_view(ui, st, if cmd == "/table" { "/play" } else { "/move" }, ""); true }
        "/ghost" if arg.is_empty() => panel(whyview::Panel::Ghost, "Ghosts"), // ghost-hero.md: what the hero knows of each ghost
        "/lineage" if arg.is_empty() => panel(whyview::Panel::Lineage, "Lineage"), // the runs of this world + the what-if letters
        "/arena" if arg.is_empty() => panel(whyview::Panel::Arena, "Arena"),
        "/race" if arg.is_empty() => panel(whyview::Panel::Arena, "Race"),
        "/retire" if !arg.eq_ignore_ascii_case("yes") => {
            gm(ui, st, "**/retire** ends this run for good: the hero leaves the story and enters the Hall of Fame; \
                        the save becomes a read-only memorial. Type `/retire yes` to go on.");
            true
        }
        "/retire" => { // the Rust TUI has no confirm screen: `/retire yes` is the confirmation (python: BurnScreen)
            let r = legacy::retire(&game, &games);
            match r["error"].as_str() {
                Some(e) => gm(ui, st, &format!("**/retire**\n\n```\n{e}\n```")),
                None => death(ui, st, game.clone()),
            }
            true
        }
        _ => false,
    }
}

/// The tavern table (cmd /play: number keys = legal actions, r read, c cheat; each step is code; a finished game closes
/// the view and a turn narrates the notes: table_act) or the board (cmd /move; moves are typed as /move <move>).
fn game_view(ui: &Ui, st: &State, cmd: &str, note: &str) {
    let Some(game) = current(st) else { return };
    let say = note.strip_prefix("[games] ").unwrap_or(note).to_string();
    let (p, cap) = if cmd == "/move" {
        let mut hint = String::new();
        if let Some(g) = engine::board_get(&game) { // skill-ladder.md: an Expert sees the best move
            if ladder::info_tier(&game, &lorebound_core::board_info_tag(), "") >= 2 && boardgames::status(&g)["turn"] == g["hero"] {
                hint = format!("your read of the board: {}", boardgames::bot_move(&g, 7, Some(ladder::info_tier(&game, "strategy", "").min(2))));
            }
        }
        (whyview::Panel::Board(hint, say), "Board")
    } else {
        (whyview::Panel::Table(if say.is_empty() { vec![] } else { vec![say] }), "Tavern Table")
    };
    screen(ui, st, Scr::Why(whyview::View::panel(game, p)), cap, None);
}

/// A tavern-table key (whyview Out::Act): one /table step in code, its note on the table; a finished game closes the
/// view and a turn narrates the notes. The TUI's table_act.
pub fn table_act(ui: &Rc<Ui>, st: &Rc<State>, action: &str) {
    let game = match st.tui.borrow().host.as_ref().and_then(|h| h.stack.last()) { Some(Scr::Why(v)) => v.dir.clone(), _ => return };
    let res = engine::code_command(&game, "/table", action, "");
    let line = match &res { Ok(n) => n.strip_prefix("[games] ").unwrap_or(n).to_string(), Err(e) => e.clone() };
    let mut notes = vec![];
    if let Some(Scr::Why(v)) = st.tui.borrow_mut().host.as_mut().and_then(|h| h.stack.last_mut()) {
        if let Some(whyview::Panel::Table(ns)) = v.panel.as_mut() { ns.push(line); notes = ns.clone(); }
    }
    if res.is_ok() && engine::table_view(&game).get("state").is_none() { // the game is over
        tuiview::closed(ui, st);
        crate::run_turn(ui, st, format!("[games] {}", notes.join("\n")));
    }
}

/// legacy-ironman.md death / retire screen: code's facts at once, the epitaph ask off the UI thread (the engine's own
/// retry; {} on failure: nothing is lost), then enshrine and show the legend. esc -> the title.
pub fn death(ui: &Ui, st: &State, game: PathBuf) {
    let rec = legacy::facts(&game);
    let to_title: OnClose = Box::new(|ui, st| crate::show_title(ui, st));
    screen(ui, st, Scr::Why(whyview::View::panel(game.clone(), whyview::Panel::Death(rec.clone(), None))), "The End", Some(to_title));
    let (eng, tx) = (st.engine.clone(), st.tx.clone());
    let (games, alias) = (PathBuf::from(&st.cfg.borrow().games_dir), st.cfg.borrow().player_alias.clone());
    std::thread::spawn(move || {
        let ai = eng.lock().unwrap_or_else(|p| p.into_inner()).as_ref().map_or(json!({}), |e| e.epitaph(&rec));
        let r = legacy::enshrine(&game, &games, &ai, &alias);
        let _ = tx.send(Msg::Cmd(Cmd::Legend(if r["legend"].is_object() { r["legend"].clone() } else { json!({}) })));
    });
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn player_view_hides_secret_rows_only() { // python commands.demo
        let pv = player_view("35 error(s)\nFAIL  KNOWLEDGE.md: row class '(blank)' not one of a/gm-secret (default-deny \u{2192} gm-secret): | npc:x | known | the secret\nFAIL  KNOWLEDGE.md: row class '(blank)' not one of a/gm-secret (default-deny \u{2192} gm-secret): | npc:y | known | other\nWARN  CHARACTER.md: odd | kind");
        assert_eq!(pv, "35 error(s)\nFAIL  KNOWLEDGE.md: row class '(blank)' not one of a/gm-secret (default-deny \u{2192} gm-secret): (row hidden: GM secret)  (x2)\nWARN  CHARACTER.md: odd | kind");
    }
    #[test]
    fn report_block_kept_verbatim() { // python commands.demo: a ``` block is shown as it is
        let got = runs("**/x \u{2014} g**\n\n```\nsaid \"hi *there*\n```");
        let flat: String = got.iter().map(|r| r.0.as_str()).collect();
        assert_eq!(flat, "/x \u{2014} g\n\nsaid \"hi *there*");
        assert_eq!(got.last().unwrap().1, "text");
    }
}
