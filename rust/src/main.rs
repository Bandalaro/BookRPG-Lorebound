//! RPG-TUI (Rust) — fast, tiny, zero-install BYOK terminal RPG player.
//! Frontend: ratatui. Backend: engine.rs tool loop. `--selftest` runs sandbox checks.
#![windows_subsystem = "console"]
mod core;
mod memory;
mod power;
mod world;
mod social;
mod items;
mod games;
mod ui;
mod art;
mod ai;
mod pack;
use crate::core::{bedrock, config, engine, hw, migrate, saves, store, tokens, tools, validate};
use crate::memory::{ftsindex, guard, knows, referee};
use crate::power::{ladder, skillfx};
use crate::world::{needs, ripple};
use crate::social::{ghost};
use crate::games::{boardgames, diceledger};
use crate::ui::{charview, feedbackfx, fx, hud, loader, pointer, richtext, sceneview, screens, stage, theme, title, whyview};
use crate::art::{assetlib, assetui, loaderart, lookui, lpc, lpc_look, lpc_words, pixel_scene, pixelate, pixelup, sixel};
use crate::pack::{export, legacy, worldpack};
// TEMP: lineage agent in progress

use config::Config;
use crossterm::{
    event::{Event, KeyCode, KeyEvent, KeyEventKind, KeyModifiers, MouseEvent},
    execute,
    terminal::{disable_raw_mode, enable_raw_mode, EnterAlternateScreen, LeaveAlternateScreen},
};
use engine::{Engine, Ev};
use ratatui::prelude::*;
use ratatui::widgets::{Block, Borders, Clear, Paragraph, Wrap};
use screens::{Outcome, Settings};
use theme::Theme;
use std::io::stdout;
use std::sync::mpsc;
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::{Duration, Instant};

/// A playing pixel effect: advances frames by wall-clock from `start`.
struct FxPlay {
    clip: fx::Clip,
    start: Instant,
}
impl FxPlay {
    fn frame(&self) -> usize {
        (self.start.elapsed().as_secs_f32() * self.clip.fps as f32) as usize
    }
    fn done(&self) -> bool { // a loop ~2 s, else the clip once (python _tick)
        self.frame() >= if self.clip.looped { (self.clip.fps as usize * 2).max(16) } else { self.clip.frame_count() }
    }
}

/// What a click on the play screen lands on (rects collected by draw(), newest on top).
#[derive(Clone)]
enum Hit {
    /// quick-command chip: the command goes into YOUR MOVE
    Chip(&'static str),
    /// key-bar item: its pointer::BarItem action
    Key(&'static str),
    /// a figure on the band (None = the hero): `look at <name>` goes into YOUR MOVE, not sent
    Figure(Option<String>),
    /// the backdrop inside the curtains: `look around`
    Place,
    /// the 📌 chip: the import-art dialog (player-assets.md)
    Pin,
}

/// worker -> UI: streamed events, then the turn result
enum Msg {
    Ev(Ev),
    Done(Result<(), String>),
    /// an OOC report finished off the UI thread (/export with diaries): one GM-side transcript entry
    Ooc(String),
    /// a housing ask finished (Engine::home_ask, phase3-wave2-integration.md): (command, note for the next turn | error)
    /// — also the wave-3 game asks (Engine::game_ask)
    Home(String, Result<String, String>),
    /// legacy-ironman.md: the enshrined legend for the death screen ({} = none)
    Legend(serde_json::Value),
}

/// feedback-fx.md overlay: effects a turn, ticks a second, ticks the last frame holds. Twin: python app.FFX_*.
const FFX_MAX: usize = 3;
const FFX_FPS: u128 = 12;
const FFX_HOLD: i32 = 8;

fn ffx_tick(t0: Instant) -> i32 {
    (t0.elapsed().as_millis() * FFX_FPS / 1000) as i32
}

struct App {
    cfg: Config,
    theme: Theme,
    banner: String,
    opening: String,
    settings: Option<Settings>,
    /// lpc-art.md Credits (F1 or /credits)
    credits: Option<screens::Credits>,
    input: String,
    /// phase6-robustness.md: the player's last typed move and the last turn's text (a failed turn puts it back)
    typed: String,
    turn_text: String,
    transcript: Vec<(bool, String)>, // (is_you, text)
    status: String,
    /// a player notice (status text starting with ⚠) shown instead of the status until the next move
    notice: String,
    /// full-screen INVENTORY / SKILL TREE (charview.rs); None = the play screen
    view: Option<charview::View>,
    /// full-screen WHY view (whyview.rs, key w / `/why [turn]`); RefCell: its draw scrolls
    why: Option<std::cell::RefCell<whyview::View>>,
    /// this session started from New Game (the dice commitment is written once its CAMPAIGN.md is LOCKED)
    new_game: bool,
    /// an inventory equip since the view opened: the hero figure re-dresses when it closes
    equip_dirty: bool,
    /// app equip change lines waiting to go in front of the next player message (charview::combine)
    app_lines: Vec<String>,
    /// the 📌 import-art dialog (assetui.rs), over the play screen or a view
    art: Option<assetui::ArtDlg>,
    /// lpc-look.md: /look (the LOOK setting) or the wardrobe try-on (/buy alone, t in the bag), full screen
    look: Option<lookui::Screen>,
    /// a New Game forge hero import, written to the campaign library when its folder first appears
    pending_art: Option<assetui::Pending>,
    /// clear the terminal once (an HD dialog preview closed)
    repaint: bool,
    thinking: bool,
    /// phase6-robustness.md: cancelled turns still unwinding on their thread (their events + Done are dropped)
    orphans: usize,
    cancel: Option<Arc<std::sync::atomic::AtomicBool>>,
    /// quit asked while the turn was being saved: leave to the title once it ends
    quit_after: bool,
    scroll_back: usize,
    engine: Option<Arc<Mutex<Engine>>>,
    rx: Option<mpsc::Receiver<Msg>>,
    tx: Option<mpsc::Sender<Msg>>,
    /// transcript index of the GM entry being streamed, and where its current message began
    gm: Option<usize>,
    gm_mark: usize,
    /// queued `{{fx:…}}` clips, played one after another (front = playing)
    fx_queue: std::collections::VecDeque<FxPlay>,
    /// feedback-fx.md: queued classic FX (effect, "+N more"), the playing one (effect, more, start, seed), its box (a
    /// click skips it) and its own Sixel image while HD is on
    ffx: std::collections::VecDeque<(feedbackfx::Fx, usize)>,
    ffx_cur: Option<(feedbackfx::Fx, usize, Instant, i64)>,
    ffx_rect: std::cell::Cell<Rect>,
    hd_ffx: std::cell::RefCell<sixel::Layer>,
    /// corner loader left of YOUR MOVE (quill / book / tree / dice); RefCell: draw() advances its clock
    loader: std::cell::RefCell<loader::Loader>,
    /// campaign folder (known on Load; found after the first turn on New)
    campaign: Option<std::path::PathBuf>,
    hud: Option<hud::Hud>,
    juice: hud::Juice,
    portrait: Option<hud::Portrait>,
    /// theatre band (stage 4): rebuilt when (world, backdrop) changes
    world: Option<String>,
    stage: Option<stage::Stage>,
    /// (world, §4.z place inputs, §4.x backdrop id): the backdrop's identity
    stage_key: (Option<String>, Option<stage::PlaceIn>, Option<&'static str>),
    /// lpc-look.md: the place's imported picture (scene view `p`: a framed painting) + whether it is shown
    picture: Option<(assetlib::Entry, pixelate::Asset)>,
    sv_paint: bool,
    /// §4.z kit figures, one compose per distinct input for the session
    figs: std::sync::Arc<stage::FigCache>,
    /// §4.z place + cast from index.db, resolved off the UI thread (the index sync takes seconds on
    /// a big save); until it lands the band shows the §4.x fallback. Only the newest seq is applied.
    scene: stage::Resolved,
    scene_sig: Option<(String, Vec<String>)>,
    scene_seq: u64,
    scene_done: u64,
    scene_ch: (std::sync::mpsc::Sender<(u64, stage::Resolved)>, std::sync::mpsc::Receiver<(u64, stage::Resolved)>),
    /// bumped whenever the cast's figures are set (the HD cell snapshot depends on them)
    cast_rev: u64,
    /// F2 override of the auto 12 / 9 / hidden rows
    stage_force: Option<bool>,
    /// lpc-ui.md §5: m shows the scene view (the place + the cast at 1x) instead of band + STORY
    scene_on: bool,
    /// (time of day, weather) from the last STATE read
    stage_look: (Option<&'static str>, Option<&'static str>),
    /// band rows at the last draw (F2 flips the visible state)
    stage_rows: std::cell::Cell<u16>,
    /// §5 HD band
    hd: std::cell::RefCell<sixel::Layer>,
    /// lpc-ui.md §4: the corner loader's own Sixel image (96x48 art over the 24x6 slot)
    hd_loader: std::cell::RefCell<sixel::Layer>,
    stage_clock: Instant,
    /// render-performance.md: last key / streamed GM text; the band holds still HOLD_MS after it (python app.input_t)
    input_t: Instant,
    /// mouse (mouse-support.md): the hand, this frame's click targets, how far STORY can scroll back
    ptr: pointer::Pointer,
    hits: std::cell::RefCell<Vec<(Rect, Hit)>>,
    scroll_max: std::cell::Cell<usize>,
    /// legacy-ironman.md load_check: why this Ironman save must not be played ("" = fine; no engine then)
    refused: String,
}

impl App {
    /// `opening` = first message to the GM (creator brief / resume / "Begin."), `world` tints the UI
    /// and picks the HERO portrait.
    fn new(cfg: Config, opening: String, world: Option<&str>, banner: String, campaign: Option<std::path::PathBuf>) -> Self {
        let ready = cfg.is_ready();
        let new_game = campaign.is_none();
        let palette = world.map(|w| pixel_scene::Scene::from_json(title::scene_json(w)).map(|s| s.palette).unwrap_or_default()).unwrap_or_default();
        let mut app = App {
            hud: campaign.as_deref().map(hud::Hud::load), // baseline read: no effects on load
            campaign,
            juice: hud::Juice::default(),
            portrait: world.and_then(hud::Portrait::new),
            world: world.map(String::from),
            stage: None,
            stage_key: (None, None, None),
            picture: None,
            sv_paint: false,
            figs: Default::default(),
            scene: Default::default(),
            scene_sig: None,
            scene_seq: 0,
            scene_done: 0,
            scene_ch: std::sync::mpsc::channel(),
            cast_rev: 0,
            stage_force: None,
            scene_on: false,
            stage_look: (None, None),
            stage_rows: Default::default(),
            hd: std::cell::RefCell::new(sixel::Layer::new()),
            hd_loader: std::cell::RefCell::new(sixel::Layer::new()),
            stage_clock: Instant::now(),
            input_t: Instant::now(),
            ptr: Default::default(),
            hits: Default::default(),
            scroll_max: Default::default(),
            settings: if ready { None } else { Some(Settings::new(&cfg)) },
            credits: None,
            cfg,
            theme: Theme::for_palette(&palette),
            banner,
            opening,
            input: String::new(),
            typed: String::new(),
            turn_text: String::new(),
            transcript: Vec::new(),
            status: String::new(),
            notice: String::new(),
            view: None,
            why: None,
            new_game,
            equip_dirty: false,
            app_lines: Vec::new(),
            art: None,
            look: None,
            pending_art: None,
            repaint: false,
            thinking: false,
            orphans: 0,
            cancel: None,
            quit_after: false,
            scroll_back: 0,
            engine: None,
            rx: None,
            tx: None,
            gm: None,
            gm_mark: 0,
            fx_queue: Default::default(),
            ffx: Default::default(),
            ffx_cur: None,
            ffx_rect: Default::default(),
            hd_ffx: std::cell::RefCell::new(sixel::Layer::new()),
            loader: std::cell::RefCell::new(loader::Loader::new(Instant::now())),
            refused: String::new(),
        };
        if let Some(d) = app.campaign.clone() {
            app.refused = legacy::load_check(&d, std::path::Path::new(&app.cfg.games_dir));
            // lpc-everywhere.md bug 6: the last scene at once; the resume turn streams under it later
            let recap = export::last_scene(&d, 4000);
            if !recap.is_empty() { app.transcript.push((false, recap)); }
        }
        app.sync_stage();
        if !app.refused.is_empty() {
            app.notice = format!("⚠ {}", app.refused);
        } else if ready {
            app.start_engine();
        }
        app
    }

    fn start_engine(&mut self) {
        let (tx, rx) = mpsc::channel();
        let mut eng = Engine::new(self.cfg.clone());
        // app-driven turns: the opened campaign (Load Game, or the one this session played) gets its save pre-loaded
        eng.loaded = self.campaign.clone();
        self.cancel = Some(eng.cancel.clone());
        self.engine = Some(Arc::new(Mutex::new(eng)));
        self.tx = Some(tx);
        self.rx = Some(rx);
        let opening = std::mem::replace(&mut self.opening, "Begin.".into());
        self.run_turn(opening);
    }

    /// esc while a turn runs (phase6-robustness.md): the engine stops at its next streamed piece and saves nothing
    /// (send undoes the turn's writes); the screen moves on now, the move goes back into YOUR MOVE.
    fn cancel_turn(&mut self) {
        if let Some(c) = &self.cancel { c.store(true, std::sync::atomic::Ordering::Relaxed); }
        self.orphans += 1;
        self.thinking = false;
        let now = Instant::now();
        self.loader.get_mut().stop(now);
        self.status.clear();
        if let Some(gi) = self.gm.take() {
            let entry = &mut self.transcript[gi].1;
            if !entry.is_empty() { entry.push_str("\n\n"); }
            entry.push_str(crate::memory::memory::app_text("cancelled"));
        }
        if self.input.is_empty() && self.turn_text == self.typed { self.input = self.typed.clone(); }
    }

    fn run_turn(&mut self, text: String) {
        if self.thinking {
            return;
        }
        self.thinking = true;
        self.turn_text = text.clone();
        self.loader.get_mut().start(Instant::now());
        self.status = engine::WRITING.into();
        self.notice.clear();
        self.scroll_back = 0;
        self.transcript.push((false, String::new()));
        self.gm = Some(self.transcript.len() - 1);
        self.gm_mark = 0;
        let eng = self.engine.as_ref().unwrap().clone();
        let tx = self.tx.as_ref().unwrap().clone();
        thread::spawn(move || {
            let tx2 = tx.clone();
            let r = eng.lock().unwrap().send(&text, &mut |ev| { let _ = tx2.send(Msg::Ev(ev)); });
            let _ = tx.send(Msg::Done(r));
        });
    }

    /// The Credits screen: BookRPG + the LPC artists of the characters on the band (lpc-art.md).
    fn open_credits(&mut self) {
        self.credits = Some(screens::Credits::new(&self.stage.as_ref().map_or(vec![], |s| s.lpc_specs())));
    }

    fn submit(&mut self) {
        let text = self.input.trim().to_string();
        if text.is_empty() {
            return;
        }
        self.input.clear();
        if self.thinking || self.engine.is_none() {
            return;
        }
        self.typed = text.clone();
        // phase6-ui-audit.md: app commands match on the command word, extra words ignored (as python app.py)
        let word = text.split_whitespace().next().unwrap_or("").to_lowercase();
        // CODE-01: dev/OOC commands handled by the APP, never routed to the model.
        if word == "/pack" {
            self.transcript.push((true, text.clone()));
            let report = self.run_pack(); // test 1c: code only, never a GM turn
            self.transcript.push((false, report));
            self.scroll_back = 0;
            return;
        }
        if word == "/credits" {
            self.input.clear();
            self.open_credits();
            return;
        }
        if text == "/why" || text.starts_with("/why ") {
            // `/why [turn]`: empty = the newest recorded turn, T42 / 42 = that turn, anything else = usage
            let arg = text[4..].trim();
            let num = arg.trim_start_matches(['T', 't']);
            if arg.is_empty() {
                self.ghost_why(); // ghost-hero.md: the hero's acts that turned a ghost off its old path
                self.p5_why(None); // Phase 5: ripple chains + skill precedents
                self.open_why(None);
            } else if !num.is_empty() && num.bytes().all(|b| b.is_ascii_digit()) {
                self.ghost_why();
                self.p5_why(num.parse().ok());
                self.open_why(num.parse().ok());
            } else {
                self.transcript.push((true, text.clone()));
                self.transcript.push((false, "Usage: /why [turn]  (e.g. /why 42)".into()));
                self.scroll_back = 0;
            }
            return;
        }
        if word == "/audit" {
            // referee.md must-fix 4: the referee's catches + the 30 s gate + the hooks backlog. Twin: python app /audit
            self.transcript.push((true, text.clone()));
            let out = match self.current_campaign().filter(|g| store::is_file(&g.join("STATE.md"))) {
                Some(game) => {
                    let mut lines = referee::audit_lines(&game);
                    if lines.is_empty() {
                        lines.push("No referee catches yet.".into());
                    }
                    lines.push(String::new());
                    let slug = game.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default();
                    lines.extend(referee::speed_lines(None, &slug));
                    let miss = skillfx::missing_hooks(&game);
                    if !miss.is_empty() {
                        lines.push(String::new());
                        lines.push(format!("Missing hooks (dev backlog): {}", miss.join(", ")));
                    }
                    format!("**/audit**\n\n```\n{}\n```", lines.join("\n"))
                }
                None => "*(No active campaign under `games/`.)*".into(),
            };
            self.transcript.push((false, out));
            self.scroll_back = 0;
            return;
        }
        if word == "/calibrate" {
            // low-end-phase-CDE.md §C: benchmark the local model. The thread holds the engine lock, so a turn sent
            // meanwhile waits (no two jobs on one Ollama model) and then plays the new profile.
            self.transcript.push((true, text.clone()));
            let (mut cfg, eng) = (self.cfg.clone(), self.engine.clone());
            match self.tx.clone() {
                Some(tx) => {
                    thread::spawn(move || {
                        let mut guard = eng.as_ref().map(|e| e.lock().unwrap_or_else(|p| p.into_inner()));
                        let msg = hw::run(&mut cfg);
                        if let Some(e) = guard.as_mut() { e.set_profile(&cfg.local_profile, &cfg.local_profile_auto); }
                        let _ = tx.send(Msg::Ooc(format!("**/calibrate**

```
{msg}
```")));
                    });
                    self.transcript.push((false, "*(calibrating the local model through Ollama, about 20 s...)*".into()));
                }
                None => {
                    let msg = hw::run(&mut cfg);
                    self.transcript.push((false, format!("**/calibrate**

```
{msg}
```")));
                }
            }
            self.scroll_back = 0;
            return;
        }
        if word == "/export" {
            self.transcript.push((true, text.clone()));
            let report = self.start_export();
            self.transcript.push((false, report));
            self.scroll_back = 0;
            return;
        }
        if matches!(word.as_str(), "/validate" | "/doctor" | "/verify" | "/knows") {
            self.transcript.push((true, text.clone()));
            let report = self.run_ooc(if word == "/knows" { &text } else { &word });
            self.transcript.push((false, report));
            self.scroll_back = 0;
            return;
        }
        let cmd = text.split_whitespace().next().unwrap_or("").to_string();
        if matches!(cmd.as_str(), "/quests" | "/board" | "/party" | "/calendar" | "/codex" | "/roads" | "/ripples" | "/standing" | "/learning")
            || (cmd == "/home" && text[cmd.len()..].trim().is_empty()) {
            // Phase 3: the JOURNAL (quest log / bounty board / party; wave 2: calendar / codex / home / roads), no model
            // call. Twin: python app.py
            match self.current_campaign().filter(|g| store::is_file(&g.join("STATE.md"))) {
                Some(game) => {
                    let hero = charview::who(&game, &self.hud.as_ref().map_or(String::new(), |h| h.hero.clone()));
                    self.why = Some(std::cell::RefCell::new(whyview::View::journal(game, &cmd[1..], &hero)));
                }
                None => {
                    self.transcript.push((true, text.clone()));
                    self.transcript.push((false, "*(No active campaign under `games/`.)*".into()));
                }
            }
            self.scroll_back = 0;
            return;
        }
        if cmd == "/look" || cmd == "/shop" || (cmd == "/buy" && text[cmd.len()..].trim().is_empty()) {
            // lpc-look.md: the look setting / the merchant's try-on (no model call). Twin: python app._look_screen
            self.look_screen(&cmd, &text);
            self.scroll_back = 0;
            return;
        }
        if self.wave3(&cmd, &text) {
            return;
        }
        if engine::CODE_CMDS.contains(&cmd.as_str()) {
            // Phase 2: code first (time, needs, practice, coins), then a turn narrates the note. Twin: python _code_cmd
            self.transcript.push((true, text.clone()));
            let arg = text[cmd.len()..].trim().to_string();
            match self.current_campaign().filter(|g| store::is_file(&g.join("STATE.md"))) {
                None => self.transcript.push((false, "*(No active campaign under `games/`.)*".into())),
                Some(game) => match engine::code_command(&game, &cmd, &arg, &text) {
                    Ok(note) => {
                        self.take_ffx(); // /train may have ranked the class up
                        self.run_turn(note);
                        return;
                    }
                    Err(e) => self.transcript.push((false, format!("**{cmd}**\n\n```\n{e}\n```"))),
                },
            }
            self.scroll_back = 0;
            return;
        }
        if engine::HOME_ASKS.contains(&cmd.as_str()) || engine::GAME_ASKS.contains(&cmd.as_str()) {
            // phase3-wave2-integration.md: the AI invents the home / staff / animal, code prices it (a model call: a
            // worker thread; the prompt stays blocked until it ends). Twin: python app._home_ask / _home_done
            self.transcript.push((true, text.clone()));
            let arg = text[cmd.len()..].trim().to_string();
            match self.current_campaign().filter(|g| store::is_file(&g.join("STATE.md"))) {
                None => self.transcript.push((false, "*(No active campaign under `games/`.)*".into())),
                Some(game) => {
                    self.thinking = true;
                    self.status = engine::PREPARING.into();
                    let (eng, tx, t) = (self.engine.as_ref().unwrap().clone(), self.tx.as_ref().unwrap().clone(), text.clone());
                    let c = cmd.clone();
                    thread::spawn(move || {
                        let r = if engine::GAME_ASKS.contains(&c.as_str()) { eng.lock().unwrap().game_ask(&game, &c, &arg, &t) }
                                else { eng.lock().unwrap().home_ask(&game, &c, &arg, &t) };
                        let _ = tx.send(Msg::Home(c, r));
                    });
                }
            }
            self.scroll_back = 0;
            return;
        }
        if text == "/status" || text.starts_with("/status ") {
            // the token meter (code) goes in front of the GM's own /status answer
            let lines = self.current_campaign().and_then(|d| d.file_name().map(|n| tokens::status_lines(&n.to_string_lossy()))).unwrap_or_default();
            self.transcript.push((true, text.clone()));
            if !lines.is_empty() { self.transcript.push((false, format!("```\n{}\n```", lines.join("\n")))); }
            let text = self.outgoing(text);
            self.run_turn(text);
            return;
        }
        if cmd == "/help" {
            // phase6-ui-audit.md: the app's own commands go in front of the GM's own /help answer. Twin: python hud.HELP
            self.transcript.push((true, text.clone()));
            self.transcript.push((false, format!("```\n{}\n```", HELP.join("\n"))));
            let text = self.outgoing(text);
            self.run_turn(text);
            return;
        }
        if matches!(cmd.as_str(), "/search" | "/recall" | "/graph") { // bare = usage, as python (never the model)
            self.transcript.push((true, text.clone()));
            let report = if cmd == "/graph" {
                self.run_graph(&text)
            } else if cmd == "/recall" {
                self.run_recall(&text)
            } else {
                self.run_search(&text)
            };
            self.transcript.push((false, report));
            self.scroll_back = 0;
            return;
        }
        self.transcript.push((true, text.clone()));
        let text = self.outgoing(text);
        self.run_turn(text);
    }

    /// phase3-wave3-integration.md: views (/table /boardgame /arena /race with no argument, /fame), /retire, and the
    /// read-only memorial of a sealed run. true = handled. Twin: python app._wave3.
    fn wave3(&mut self, cmd: &str, text: &str) -> bool {
        let games = std::path::PathBuf::from(&self.cfg.games_dir);
        if cmd == "/fame" {
            self.why = Some(std::cell::RefCell::new(whyview::View::panel(games.clone(), whyview::Panel::Fame(games, 0, false))));
            return true;
        }
        let Some(game) = self.current_campaign().filter(|g| store::is_file(&g.join("STATE.md"))) else { return false };
        let arg = text[cmd.len().min(text.len())..].trim().to_string();
        let sealed = legacy::writable(&game);
        if !sealed.is_empty() && !engine::READ_ONLY.contains(&cmd) {
            self.transcript.push((true, text.to_string()));
            self.transcript.push((false, format!("*({sealed} Views, /export, /recall, /search and /fame still work.)*")));
            self.scroll_back = 0;
            return true;
        }
        if matches!(cmd, "/table" | "/boardgame") && arg.is_empty() {
            self.game_view(game, if cmd == "/table" { "/play" } else { "/move" }, "");
            return true;
        }
        if matches!(cmd, "/arena" | "/race") && arg.is_empty() {
            self.why = Some(std::cell::RefCell::new(whyview::View::panel(game, whyview::Panel::Arena)));
            return true;
        }
        if cmd == "/ghost" && arg.is_empty() { // ghost-hero.md: what the hero knows of each ghost (works on a sealed run)
            self.why = Some(std::cell::RefCell::new(whyview::View::panel(game, whyview::Panel::Ghost)));
            return true;
        }
        if cmd == "/lineage" && arg.is_empty() { // lineage-integration.md: the runs of this world + the what-if letters
            self.why = Some(std::cell::RefCell::new(whyview::View::panel(game, whyview::Panel::Lineage)));
            return true;
        }
        if cmd == "/retire" {
            self.transcript.push((true, text.to_string()));
            self.scroll_back = 0;
            if !arg.eq_ignore_ascii_case("yes") {
                self.transcript.push((false, "**/retire** ends this run for good: the hero leaves the story and enters the Hall of Fame; \
                    the save becomes a read-only memorial. Type `/retire yes` to go on.".into()));
                return true;
            }
            let r = legacy::retire(&game, &games);
            match r["error"].as_str() {
                Some(e) => self.transcript.push((false, format!("**/retire**\n\n```\n{e}\n```"))),
                None => self.death(game),
            }
            return true;
        }
        false
    }

    /// The tavern table (cmd /play: number keys = legal actions, r read, c cheat; each step is code + a COMMAND turn; a
    /// finished game closes the view and the GM narrates the notes) or the board (cmd /move; moves are typed as /move).
    fn game_view(&mut self, game: std::path::PathBuf, cmd: &str, note: &str) {
        let say = note.strip_prefix("[games] ").unwrap_or(note).to_string();
        let p = if cmd == "/move" {
            let mut hint = String::new();
            if let Some(g) = engine::board_get(&game) {
                let tag = boardgames::d()["skills"]["info"].as_str().unwrap_or("");
                if ladder::info_tier(&game, tag, "") >= 2 && boardgames::status(&g)["turn"] == g["hero"] { // an Expert sees the best move
                    hint = format!("your read of the board: {}", boardgames::bot_move(&g, 7, Some(ladder::info_tier(&game, "strategy", "").min(2))));
                }
            }
            whyview::Panel::Board(hint, say)
        } else {
            whyview::Panel::Table(if say.is_empty() { vec![] } else { vec![say] })
        };
        self.why = Some(std::cell::RefCell::new(whyview::View::panel(game, p)));
    }

    /// A table key: one /table step (code + a COMMAND turn); a finished game closes the view and the GM narrates.
    fn table_act(&mut self, action: String) {
        let Some(game) = self.why.as_ref().map(|w| w.borrow().dir.clone()) else { return };
        let res = engine::code_command(&game, "/table", &action, "");
        let line = match &res { Ok(n) => n.strip_prefix("[games] ").unwrap_or(n).to_string(), Err(e) => e.clone() };
        let mut notes = vec![];
        if let Some(whyview::Panel::Table(ns)) = self.why.as_mut().and_then(|w| w.get_mut().panel.as_mut()) {
            ns.push(line);
            notes = ns.clone();
        }
        if res.is_ok() && engine::table_view(&game).get("state").is_none() { // the game is over
            self.why = None;
            self.repaint = true;
            self.take_ffx();
            self.run_turn(format!("[games] {}", notes.join("\n")));
        }
    }

    /// legacy-ironman.md death / retire screen: code's facts at once, the epitaph ask off the UI thread (one retry, {}
    /// on failure), then enshrine and show the legend. esc -> the title. Twin: python app._death / _epitaph.
    fn death(&mut self, game: std::path::PathBuf) {
        let rec = legacy::facts(&game);
        self.why = Some(std::cell::RefCell::new(whyview::View::panel(game.clone(), whyview::Panel::Death(rec.clone(), None))));
        let games = std::path::PathBuf::from(&self.cfg.games_dir);
        let (eng, tx) = (self.engine.clone(), self.tx.clone());
        let alias = self.cfg.player_alias.clone();
        let work = move || {
            let ai = eng.as_ref().map_or(serde_json::json!({}), |e| e.lock().unwrap().epitaph(&rec));
            let r = legacy::enshrine(&game, &games, &ai, &alias);
            if r["legend"].is_object() { r["legend"].clone() } else { serde_json::json!({}) }
        };
        match tx {
            Some(tx) => { thread::spawn(move || { let _ = tx.send(Msg::Legend(work())); }); }
            None => {
                let leg = work();
                if let Some(whyview::Panel::Death(_, l)) = self.why.as_mut().and_then(|w| w.get_mut().panel.as_mut()) {
                    *l = Some(leg);
                }
            }
        }
    }

    /// The player message as sent to the GM: queued app equip lines (combined into one) go first, then are
    /// cleared. The transcript keeps the player's own words only.
    fn outgoing(&mut self, text: String) -> String {
        match charview::combine(&std::mem::take(&mut self.app_lines)) {
            Some(line) => format!("{line}\n{text}"),
            None => text,
        }
    }

    /// Open the INVENTORY / SKILL TREE view on the campaign being played (re-read from disk).
    fn open_view(&mut self, kind: charview::Kind) {
        match self.campaign.clone().or_else(|| self.current_campaign()) {
            Some(dir) if !store::is_file(&dir.join("CHARACTER.md")) => self.notice = "⚠ No character sheet yet — the views open once the GM has saved the campaign.".into(),
            Some(dir) => self.view = Some(charview::View::open(kind, dir, self.world.as_deref().unwrap_or(""))),
            None => self.notice = "⚠ no campaign yet — play a turn first".into(),
        }
    }

    /// The WHY view on the campaign being played (`turn` None = the newest recorded turn).
    /// ghost-hero.md: "/why — ghosts" lines (the hero's acts that turned a ghost off its old path) before the WHY view.
    /// Twin: python app._ghost_why.
    fn ghost_why(&mut self) {
        let Some(game) = self.current_campaign().filter(|g| store::is_file(&g.join("STATE.md"))) else { return };
        let ch = ghost::changes(&game);
        if ch.is_empty() {
            return;
        }
        let gs = ghost::ghosts(&game);
        let name = |id: &str| gs.iter().find(|g| g["id"] == id).and_then(|g| g["name"].as_str()).unwrap_or(id).to_string();
        let lines: Vec<String> = ch.iter().map(|c| {
            let what = c["what"].as_str().unwrap_or("");
            format!("- your act at {} turned {} off their old path{}", c["cause"].as_str().unwrap_or(""), name(c["ghost"].as_str().unwrap_or("")),
                    if what.is_empty() { " (a hidden path)".to_string() } else { format!(": {what}") })
        }).collect();
        self.transcript.push((false, format!("**/why — ghosts**\n\n{}", lines.join("\n"))));
        self.scroll_back = 0;
    }

    /// /why [turn]: the ripples the hero knows of that started at that turn (none = the last 5) + the skill precedents
    /// stored that turn (none = the last 5) + the travel time code added that turn (none = the last turn). Twin: python
    /// app._p5_why.
    fn p5_why(&mut self, turn: Option<i64>) {
        let Some(game) = self.current_campaign().filter(|g| store::is_file(&g.join("STATE.md"))) else { return };
        let key = turn.map(|t| format!("T{t:04}"));
        let hit = |v: &serde_json::Value| key.as_deref().map_or(true, |k| v.as_str() == Some(k));
        let last5 = |v: Vec<String>| v[v.len().saturating_sub(5)..].to_vec();
        let rs = last5(ripple::journal(&game).iter().filter(|j| hit(&j["cause"])).map(|j| j["text"].as_str().unwrap_or("").to_string()).collect());
        let ps = last5(skillfx::precedent_rows(&game).iter().filter(|c| hit(&c["turn"])).map(|c| format!("{}: {} -> {}",
            c["skill"].as_str().unwrap_or(""), c["situation"].as_str().unwrap_or(""), c["shape"].as_str().unwrap_or(""))).collect());
        let mut out: Vec<String> = Vec::new();
        if !rs.is_empty() {
            out.extend(["**/why — ripples**".to_string(), String::new()]);
            out.extend(rs.iter().map(|x| format!("- {x}")));
        }
        if !ps.is_empty() {
            if !rs.is_empty() {
                out.push(String::new());
            }
            out.extend(["**/why — skill precedents**".to_string(), String::new()]);
            out.extend(ps.iter().map(|x| format!("- {x}")));
        }
        let ts = crate::world::explore::floor_lines(&game, turn); // the travel-time floor's clock rows (none = the last turn)
        if !ts.is_empty() {
            if !out.is_empty() {
                out.push(String::new());
            }
            out.extend(["**/why — travel time**".to_string(), String::new()]);
            out.extend(ts.iter().map(|x| format!("- {x}")));
        }
        if !out.is_empty() {
            self.transcript.push((false, out.join("\n")));
            self.scroll_back = 0;
        }
    }

    fn open_why(&mut self, turn: Option<i64>) {
        match self.campaign.clone().or_else(|| self.current_campaign()) {
            Some(dir) => {
                let hero = self.hud.as_ref().map_or(String::new(), |h| h.hero.clone());
                self.why = Some(std::cell::RefCell::new(whyview::View::open(dir, turn, &hero)));
            }
            None => self.notice = "⚠ no campaign yet — play a turn first".into(),
        }
    }

    /// /export: the story book (+ NPC diaries, + the dice ledger) written on a worker thread: diaries are one model
    /// call per major NPC (plain record diaries when no provider is set up). The report arrives as Msg::Ooc.
    fn start_export(&mut self) -> String {
        let Some(dir) = self.current_campaign() else { return "⚠ /export: no campaign found under the games/ folder yet.".into() };
        chapter(&dir, &self.cfg.player_alias); // world-lineage.md: the run's chapter (LINEAGE.md) is current in every export
        let name = dir.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default();
        let Some(tx) = self.tx.clone() else { return run_export(&dir, &name, None) };
        let cfg = self.cfg.is_ready().then(|| self.cfg.clone());
        let n2 = name.clone();
        thread::spawn(move || { let _ = tx.send(Msg::Ooc(run_export(&dir, &n2, cfg.as_ref()))); });
        format!("[export {name}]\nWriting the story book and the NPC diaries…")
    }

    /// What the view asked for: close, a notice, the 📌 dialog, or an equip change line to queue (refreshes the
    /// sidebar; the notice says what changed and that the GM hears it with the next move).
    fn view_out(&mut self, out: charview::Out) {
        match out {
            charview::Out::Close => {
                self.view = None;
                if std::mem::take(&mut self.equip_dirty) && self.hud.is_some() { self.refresh_hud(); } // what the hero wears is on the band
            }
            charview::Out::Notice(n) => self.notice = n,
            charview::Out::Pin => self.open_art(),
            charview::Out::TryOn(name) => self.look_screen("t", &name),
            charview::Out::Queue(line) => {
                self.notice = format!("{} · the GM hears it with your next move", charview::change_text(&line));
                self.app_lines.push(line);
                self.equip_dirty = true;
                if let Some(v) = &self.view { self.hud = Some(hud::Hud::load(&v.dir)); } // the sidebar's "in hand"
            }
            charview::Out::None => {}
        }
    }

    /// The 📌 dialog, pre-filled from where it opens: INVENTORY = the selected item, SKILL TREE = the focused node,
    /// the play screen = the current place (STATE position, else the resolved place id).
    fn open_art(&mut self) {
        let Some(dir) = self.view.as_ref().map(|v| v.dir.clone()).or_else(|| self.campaign.clone()).or_else(|| self.current_campaign()) else {
            self.notice = "⚠ no campaign yet — play a turn first (a New Game hero can be imported in the forge)".into();
            return;
        };
        let h = hud::Hud::load(&dir);
        let mut ctx = assetui::Ctx { tag: "background", npc: h.present.first().cloned().unwrap_or_default(), ..Default::default() };
        // background + the place's first comma part ("Castle Wolf"); no place -> scene + the scene title
        ctx.place = assetui::place_keys(&h).pop().unwrap_or_default();
        if ctx.place.is_empty() { (ctx.tag, ctx.place) = ("scene", assetui::scene_key(&h)); }
        if let Some(v) = &self.view {
            let (tag, target) = v.pin_ctx();
            ctx.tag = tag;
            if tag == "skill" { ctx.node = target } else { ctx.item = target }
        }
        self.art = Some(assetui::ArtDlg::new(dir, ctx));
    }

    /// /look, /buy alone (the merchants' wares here) and `t` in the bag (start = the selected item): lpc-look.md.
    fn look_screen(&mut self, cmd: &str, text: &str) {
        let say = |s: &mut Self, m: &str| if cmd == "t" {
            s.notice = "⚠ No LPC look for this hero (assets/lpc missing, or no campaign yet).".into();
        } else {
            s.transcript.push((true, text.to_string()));
            s.transcript.push((false, m.to_string()));
        };
        let dir = if cmd == "t" { self.view.as_ref().map(|v| v.dir.clone()) } else { self.current_campaign() };
        let Some(game) = dir.filter(|g| store::is_file(&g.join("STATE.md"))) else { return say(self, "*(No active campaign under `games/`.)*") };
        let Some((words, gear, rows, rating)) = lookui::hero_parts(&game) else { return say(self, "*(The LPC art is not installed: assets/lpc.)*") };
        if cmd == "/look" {
            self.look = Some(lookui::Screen::Look(lookui::LookScreen::new(Some(&game), words, gear, Some(rows), "hero", rating, "LOOK")));
            return;
        }
        if cmd != "t" {
            // ui-merchant-skilltree-design.md 2.1: the MERCHANT screen (/shop [who], /buy alone, a merchant's band figure)
            if crate::social::shop::merchants_here(&game).is_empty() {
                return say(self, "*(No merchant here. `/buy <ware> [qty]` buys from one; the shop opens where wares are sold.)*");
            }
            let arg = text.get(cmd.len()..).unwrap_or("").trim();
            let mid = if cmd == "/shop" && !arg.is_empty() { crate::social::shop::merchant_of(&game, arg) } else { None };
            let hero = lpc_look::dress(&words, &gear, Some(&rows), rating);
            self.look = Some(lookui::Screen::Shop(crate::art::shopui::ShopScreen::new(&game, hero, gear, Some(rows), rating, mid.as_deref(), None)));
            return;
        }
        let (items, title, start) = (lookui::bag_items(&game), "BAG", Some(text));
        if items.is_empty() && cmd != "t" {
            return say(self, "*(No merchant here. `/buy <ware> [qty]` buys from one; the wardrobe opens where wares are sold.)*");
        }
        let now = lpc_look::dress(&words, &gear, Some(&rows), rating);
        self.look = Some(lookui::Screen::Ward(lookui::WardrobeScreen::new(now, &items, title, start.filter(|s| !s.is_empty()), Some(&rows), rating, gear, None)));
    }

    /// The shop's /buy /haggle /sell: the typed code-command path (code first, then a turn narrates the note), but the
    /// note or the error goes back to the screen. Twin: python app._shop_cmd
    fn shop_cmd(&mut self, text: &str) -> String {
        let Some(game) = self.current_campaign().filter(|g| store::is_file(&g.join("STATE.md"))) else { return "No active campaign.".into() };
        let (cmd, arg) = text.split_once(' ').unwrap_or((text, ""));
        match engine::code_command(&game, cmd, arg.trim(), text) {
            Ok(note) => {
                self.take_ffx();
                if self.engine.is_some() { self.run_turn(note.clone()); }
                note
            }
            Err(e) => e,
        }
    }

    fn look_out(&mut self, out: lookui::Out) {
        match out {
            lookui::Out::None => return,
            lookui::Out::Close => {}
            lookui::Out::Error(e) => { self.notice = format!("⚠ {e}"); return; }
            lookui::Out::Cmd(text) => {
                let note = self.shop_cmd(&text);
                if let Some(lookui::Screen::Shop(s)) = self.look.as_mut() { s.done(&note); }
                return;
            }
            lookui::Out::Saved(_) => {
                self.notice = "Look saved — the band, portrait and scene view show it.".into();
                self.scene_sig = None; // re-resolve the cast with the new look
                self.sync_stage();
            }
        }
        self.look = None;
        self.repaint = true;
    }

    /// What the dialog asked for. A save / removal is used at once: the band, the figures and the open view reload.
    fn art_out(&mut self, out: assetui::DOut) {
        match out {
            assetui::DOut::None | assetui::DOut::Pending(_) => return,
            assetui::DOut::Close => {}
            assetui::DOut::Saved(m) => {
                self.notice = m;
                self.stage = None;
                self.sync_stage();
                if let Some(v) = self.view.as_mut() { v.load_art(); }
            }
        }
        self.art = None;
        *self.hd.get_mut() = sixel::Layer::new(); // an HD preview leaves no image behind
        self.repaint = true;
    }

    /// A New Game forge hero import goes into the campaign library once this session's folder exists.
    fn flush_pending_art(&mut self) {
        let (Some(dir), Some(p)) = (self.campaign.clone(), self.pending_art.as_ref()) else { return };
        if !store::is_file(&dir.join("STATE.md")) { return; } // the first save, not the folder's first file
        match p.write(&dir) {
            Ok(m) => { self.notice = m; self.pending_art = None; }
            Err(e) => self.notice = format!("⚠ hero art not saved: {e}"),
        }
    }

    /// One key press (typed, or the key a click stands for). true = leave to the title.
    fn key(&mut self, key: KeyEvent) -> bool {
        self.ffx_cur = None; // feedback-fx.md: any key skips the playing effect; the key still does its job
        self.input_t = Instant::now(); // render-performance.md: the band holds still while you type
        if key.modifiers.contains(KeyModifiers::CONTROL) && (key.code == KeyCode::Char('c') || key.code == KeyCode::Char('q')) {
            // the save of the shown turn (pipeline BOOKKEEP, a commit round) is never cut off: leave when it ends
            if self.thinking && self.status == engine::SAVING {
                self.quit_after = true;
                self.notice = crate::memory::memory::app_text("quit_wait").into();
                return false;
            }
            return true;
        }
        if let Some(st) = self.settings.as_mut() {
            match st.key(key) {
                Outcome::Done(cfg) => {
                    self.settings = None;
                    self.cfg = cfg;
                    self.hd = std::cell::RefCell::new(sixel::Layer::new()); // the pixels setting may have changed
                    self.hd_loader = std::cell::RefCell::new(sixel::Layer::new());
                    if !self.thinking && self.refused.is_empty() {
                        self.start_engine();
                    }
                }
                Outcome::Cancel => self.settings = None,
                Outcome::Continue => {}
            }
            return false;
        }
        if let Some(c) = self.credits.as_mut() {
            if c.key(key) { self.credits = None; }
            return false;
        }
        if let Some(d) = self.art.as_mut() {
            let out = d.key(key);
            self.art_out(out);
            return false;
        }
        if let Some(s) = self.look.as_mut() {
            let out = s.key(key);
            self.look_out(out);
            return false;
        }
        if key.modifiers.contains(KeyModifiers::CONTROL) && key.code == KeyCode::Char('s') {
            self.settings = Some(Settings::new(&self.cfg).with_rating(&crate::ai::ollamactl::rating_of(self.campaign.as_deref())));
            return false;
        }
        if key.modifiers.contains(KeyModifiers::CONTROL) && key.code == KeyCode::Char('o') {
            self.open_art();
            return false;
        }
        if let Some(v) = self.view.as_mut() {
            v.busy = self.thinking; // never an equip write under a running turn
            let out = v.key(key);
            self.view_out(out);
            return false;
        }
        if let Some(w) = self.why.as_mut() {
            match w.get_mut().key(key) {
                whyview::Out::Close => {
                    let death = w.get_mut().is_death();
                    self.why = None;
                    self.repaint = true;
                    if death {
                        return true; // the run is over: back to the title
                    }
                }
                whyview::Out::Act(a) => self.table_act(a),
                whyview::Out::None => {}
            }
            return false;
        }
        match key.code {
            // w: the WHY view (what the GM recalled + who knew what), when YOUR MOVE is empty
            KeyCode::Char('w') if self.input.is_empty() && key.modifiers.is_empty() => self.open_why(None),
            // i / k: the INVENTORY / SKILL TREE views, when YOUR MOVE is empty (a typed i / k is just text)
            KeyCode::Char('i') if self.input.is_empty() && key.modifiers.is_empty() => self.open_view(charview::Kind::Inventory),
            KeyCode::Char('k') if self.input.is_empty() && key.modifiers.is_empty() => self.open_view(charview::Kind::Skills),
            // j: the JOURNAL on its quests tab (phase6-ui-audit.md; twin: python action_journal)
            KeyCode::Char('j') if self.input.is_empty() && key.modifiers.is_empty() => {
                self.input = "/quests".into();
                self.submit();
            }
            // F2: show / hide the theatre band (sticks across resizes)
            // m: the scene view (lpc-ui.md §5), when YOUR MOVE is empty; m / esc again goes back
            KeyCode::Char('m') if self.input.is_empty() && key.modifiers.is_empty() => self.scene_on = !self.scene_on,
            KeyCode::Esc if self.scene_on => self.scene_on = false,
            // lpc-look.md: p in the scene view (YOUR MOVE empty): the place's imported picture, framed, and back
            KeyCode::Char('p') if self.scene_on && self.input.is_empty() && key.modifiers.is_empty() => self.sv_paint = !self.sv_paint,
            // esc while a turn runs: cancel it (nothing saved, the move comes back). Twin: python action_close_scene
            KeyCode::Esc if self.thinking => self.cancel_turn(),
            KeyCode::F(1) => self.open_credits(),
            KeyCode::F(2) => { self.stage_force = Some(self.stage_rows.get() == 0); self.scroll_back = 0; }
            KeyCode::Enter => self.submit(),
            KeyCode::Char(c) => self.input.push(c),
            KeyCode::Backspace => {
                self.input.pop();
            }
            KeyCode::PageUp => self.scroll(5),
            KeyCode::PageDown => self.scroll(-5),
            _ => {}
        }
        false
    }

    /// Scroll STORY back (+) / forward (-) by lines, never past its first line.
    fn scroll(&mut self, back: i32) {
        self.scroll_back = (self.scroll_back as i32 + back).clamp(0, self.scroll_max.get() as i32) as usize;
    }

    /// One mouse report. Settings open: it takes the mouse. Else the wheel scrolls STORY from anywhere and a
    /// click acts on what draw() put there; a key-bar click comes back as the key it stands for.
    fn mouse(&mut self, m: MouseEvent) -> Option<KeyEvent> {
        if let Some(st) = self.settings.as_mut() {
            return st.mouse(&m);
        }
        if let Some(d) = self.art.as_mut() {
            let out = d.mouse(&m);
            self.art_out(out);
            return None;
        }
        if let Some(lookui::Screen::Shop(s)) = self.look.as_mut() {
            let out = s.mouse(&m);
            self.look_out(out);
            return None;
        }
        if let Some(v) = self.view.as_mut() {
            v.busy = self.thinking;
            let out = v.mouse(&m);
            self.view_out(out);
            return None;
        }
        if self.why.is_some() {
            // the WHY view: the wheel scrolls it, everything else is keys
            return match pointer::act(&m)? {
                pointer::Act::Wheel(_, _, d) => Some(pointer::key(if d < 0 { KeyCode::Up } else { KeyCode::Down })),
                _ => None,
            };
        }
        match pointer::act(&m)? {
            pointer::Act::Wheel(_, _, d) => self.scroll(-3 * d),
            pointer::Act::Click(x, y) => {
                if self.ffx_cur.is_some() && pointer::inside(self.ffx_rect.get(), x, y) {
                    self.ffx_cur = None; // feedback-fx.md: a click on the overlay skips it
                    return None;
                }
                let hit = self.hits.borrow().iter().rev().find(|(r, _)| pointer::inside(*r, x, y)).map(|(_, h)| h.clone())?;
                self.input = match hit {
                    Hit::Key(a) => return Some(pointer::action_key(a)),
                    Hit::Chip("inventory") => { self.open_view(charview::Kind::Inventory); return None; }
                    Hit::Chip("skills") => { self.open_view(charview::Kind::Skills); return None; }
                    Hit::Pin => { self.open_art(); return None; }
                    Hit::Chip(c) => format!("{c} "),
                    Hit::Figure(Some(n)) => {
                        // a merchant's figure / name tag opens the shop (ui-merchant-skilltree-design.md 2.1)
                        if let Some(mid) = self.current_campaign().and_then(|g| crate::social::shop::merchant_of(&g, &n)) {
                            self.look_screen("/shop", &format!("/shop {mid}"));
                            return None;
                        }
                        format!("look at {n}")
                    }
                    Hit::Figure(None) => pointer::LOOK_SELF.into(),
                    Hit::Place => pointer::LOOK_AROUND.into(),
                };
            }
        }
        None
    }

    /// Apply every streamed event that has arrived (called each frame).
    fn poll_engine(&mut self) {
        let Some(rx) = &self.rx else { return };
        let msgs: Vec<Msg> = rx.try_iter().collect();
        for m in msgs {
            if let Msg::Ooc(s) = m {
                self.transcript.push((false, s));
                self.scroll_back = 0;
                continue;
            }
            if let Msg::Legend(v) = m {
                if let Some(whyview::Panel::Death(_, l)) = self.why.as_mut().and_then(|w| w.get_mut().panel.as_mut()) {
                    *l = Some(v);
                }
                continue;
            }
            if let Msg::Home(cmd, r) = m {
                self.thinking = false;
                self.status.clear();
                match r {
                    Ok(note) => {
                        if cmd == "/ghost" || cmd == "/lineage" { // a friend's hero imported / a branch met / a letter: a card, no turn
                            self.transcript.push((false, format!("**{cmd}**\n\n```\n{note}\n```")));
                            self.scroll_back = 0;
                            continue;
                        }
                        if matches!(cmd.as_str(), "/fish" | "/contest" | "/race") { // the result card
                            let card = note.strip_prefix("[games] ").unwrap_or(&note);
                            let card = card.strip_suffix(" (/bet <runner> <stake>, /race run)").unwrap_or(card);
                            self.transcript.push((false, format!("**{cmd}**\n\n```\n{card}\n```")));
                        }
                        self.take_ffx();
                        let game = self.current_campaign();
                        let open = game.as_ref().is_some_and(|g| match cmd.as_str() {
                            "/play" => engine::table_view(g).get("state").is_some(),
                            "/move" => engine::board_get(g).is_some(),
                            _ => false,
                        });
                        match game.filter(|_| open) {
                            Some(g) => self.game_view(g, &cmd, &note), // the game goes on: its view, no narrated turn yet
                            None => self.run_turn(note),
                        }
                    }
                    Err(e) => self.transcript.push((false, format!("**{cmd}**\n\n```\n{e}\n```"))),
                }
                self.scroll_back = 0;
                continue;
            }
            if self.orphans > 0 && matches!(m, Msg::Ev(_) | Msg::Done(_)) { // a cancelled turn unwinding: dropped
                if matches!(m, Msg::Done(_)) { self.orphans -= 1; }
                continue;
            }
            let Some(gi) = self.gm else { continue };
            match m {
                Msg::Ev(Ev::Mark) => self.gm_mark = self.transcript[gi].1.len(),
                Msg::Ev(Ev::Delta(t)) => { self.input_t = Instant::now(); self.transcript[gi].1.push_str(&t); self.loader.get_mut().feed(&self.transcript[gi].1, false, Instant::now()); }
                Msg::Ev(Ev::Discard) => { let k = self.gm_mark; self.transcript[gi].1.truncate(k); self.loader.get_mut().feed(&self.transcript[gi].1, false, Instant::now()); }
                // a notice (Ollama context, stage 3): kept in the status row until the next move, never story text
                Msg::Ev(Ev::Status(st)) if st.starts_with('⚠') => self.notice = st,
                Msg::Ev(Ev::Status(st)) => { self.loader.get_mut().status(&st, Instant::now()); self.status = st; }
                Msg::Done(res) => {
                    self.thinking = false;
                    let now = Instant::now(); // the last line is complete now; a tumbling die lands, then idle
                    self.loader.get_mut().feed(&self.transcript[gi].1, true, now);
                    self.loader.get_mut().stop(now);
                    self.status.clear();
                    self.gm = None;
                    let (clean, ids) = fx::parse_markers(&self.transcript[gi].1);
                    self.transcript[gi].1 = clean.trim().to_string();
                    if let Err(e) = res {
                        let entry = &mut self.transcript[gi].1;
                        if !entry.is_empty() { entry.push_str("\n\n"); }
                        entry.push_str(&format!("**⚠ {e}**"));
                        // the move goes back into the empty prompt (enter retries it); never sent again by itself
                        if self.input.is_empty() && self.turn_text == self.typed { self.input = self.typed.clone(); }
                    }
                    // queue every marker clip (+ a burst on a critical roll); they play in turn
                    let crit = self.transcript[gi].1.lines().any(|l| loader::roll_of(l).map_or(false, |r| r.mood == "crit")).then(|| hud::CRIT_FX.to_string()); // python: mood(line) == "crit"
                    for id in ids.into_iter().chain(crit) {
                        if let Some(clip) = fx::load_clip(&id) {
                            self.fx_queue.push_back(FxPlay { clip, start: Instant::now() });
                        }
                    }
                    self.take_ffx(); // feedback-fx.md: what code did this turn (item get, rank up, quest done, ...)
                    self.refresh_hud();
                    // legacy-ironman.md: an Ironman death is final (the death screen); a non-Ironman death -> the offer
                    let ended = self.engine.as_ref().map(|e| std::mem::take(&mut e.lock().unwrap().ended)).unwrap_or_default();
                    if ended["ended"] == "dead" {
                        if let Some(g) = self.current_campaign() {
                            self.death(g);
                            continue;
                        }
                    } else if let Some(c) = ended["cause"].as_str().filter(|c| !c.is_empty()) {
                        self.notice = format!("⚠ {c} — /retire yes lays them to rest in the Hall of Fame, or play on.");
                    }
                    // needs-rest.md: exhausted (warned) -> a forced sleep as the next turn. Twin: python app pass_out
                    let po = self.engine.as_ref().map(|e| std::mem::take(&mut e.lock().unwrap().pass_out)).unwrap_or_default();
                    if !po.is_empty() {
                        let res = self.current_campaign()
                            .map(|g| engine::code_command(&g, "/sleep", &format!("{} minutes", needs::pass_out_minutes()), ""));
                        let extra = match res { Some(Ok(n)) => format!("\n{n}"), _ => String::new() };
                        self.run_turn(format!("{po}{extra}"));
                    }
                }
                Msg::Ooc(_) | Msg::Home(..) | Msg::Legend(_) => {}
            }
            self.scroll_back = 0;
        }
    }

    /// CODE-01 OOC command runner: validate/doctor the current campaign dir, return a report
    /// string for the transcript. Read-only; never touches a save or the model.
    fn run_ooc(&self, cmd: &str) -> String {
        let dir = match self.current_campaign() {
            Some(d) => d,
            None => return "⚠ /validate: no campaign found under the games/ folder yet.".into(),
        };
        let name = dir.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default();
        if cmd == "/verify" {
            let (ok, _, msg) = diceledger::verify(&dir, Some(diceledger::seed_of(&dir)));
            return format!("[verify {name}]\n{}{msg}", if ok { "✓ " } else { "✗ " });
        }
        if let Some(arg) = cmd.strip_prefix("/knows") {
            return format!("[knows {name}]\n{}", knows::command(&dir, arg));
        }
        // player view: GM-secret rows (and their text) are not printed. Twin: python app.py _run_ooc
        let player = |s: String| s.lines().filter(|ln| !ln.to_lowercase().contains("gm-secret")).collect::<Vec<_>>().join("\n") + "\n";
        if cmd == "/doctor" {
            let p = validate::preflight(&dir);
            format!("[doctor {name}]\n{}", player(validate::preflight_text(&p)))
        } else {
            let r = validate::validate(&dir);
            format!("[validate {name}]\n{}", player(validate::validate_text(&r)))
        }
    }

    /// /pack: seal the current campaign's start-of-game world, in code only (test 1c: never a GM turn). Old
    /// campaigns (no snapshot) are rebuilt first and the facts play rewrote are left out (worldpack::settle).
    fn run_pack(&self) -> String {
        let Some(dir) = self.current_campaign() else {
            return "⚠ /pack: no campaign found under the games/ folder yet.".into();
        };
        let name = dir.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default();
        if !store::exists(&dir.join(worldpack::GENESIS)) { worldpack::rebuild(&dir); }
        let n = worldpack::settle(&dir);
        let old = if n > 0 { format!("This campaign predates world packs: its starting world was rebuilt from the facts stamped T0000; {n} facts play changed were left out.\n") } else { String::new() };
        // player-imported pictures may be someone else's work (player-assets.md "Safety / rights")
        let rights = if assetlib::entries(&dir).is_empty() { String::new() } else { format!("\n{}", worldpack::ASSET_RIGHTS) };
        let ch = chapter(&dir, &self.cfg.player_alias);
        match worldpack::pack(&dir) {
            Ok(p) => format!("[pack {name}]\nWorld pack written to {}\n{ch}{old}Share that file; others load it with New Game -> From a world pack, or bring your hero into their own world as a ghost: /ghost import <this file>. A pack from another branch of this world meets this one with /lineage import <pack>.{rights}", p.display()),
            Err(e) => format!("⚠ pack failed: {e}"),
        }
    }

    /// CODE-01 OOC search: FTS-index the current campaign and return ranked hits. Read-only;
    /// never touches a save or the model. `/search <query>` and `/recall <query>` are aliases.
    fn run_search(&self, text: &str) -> String {
        let dir = match self.current_campaign() {
            Some(d) => d,
            None => return "⚠ /search: no campaign found under the games/ folder yet.".into(),
        };
        let q = text.splitn(2, ' ').nth(1).unwrap_or("").trim();
        if q.is_empty() {
            return "⚠ usage: /search <query>".into();
        }
        if let Err(e) = ftsindex::ensure_index(&dir) {
            return format!("⚠ index error: {e}");
        }
        match ftsindex::search(&dir, q, 8) {
            Ok(hits) => ftsindex::format_search(q, &hits),
            Err(e) => format!("⚠ search error: {e}"),
        }
    }

    /// CODE-01 OOC fused recall: FTS keyword seed + deterministic graph expand (who-knows +
    /// relationships + co-mention), RRF-reranked. Read-only; gm-secret default-denied.
    fn run_recall(&self, text: &str) -> String {
        let dir = match self.current_campaign() {
            Some(d) => d,
            None => return "⚠ /recall: no campaign found under the games/ folder yet.".into(),
        };
        let q = text.splitn(2, ' ').nth(1).unwrap_or("").trim();
        if q.is_empty() {
            return "⚠ usage: /recall <query>".into();
        }
        if let Err(e) = ftsindex::ensure_index(&dir) {
            return format!("⚠ index error: {e}");
        }
        match ftsindex::recall(&dir, q, 8, 1, ftsindex::DEFAULT_ALLOWED, None, 30, 60) {
            Ok(rc) => {
                // lineage-integration.md: "World so far" above the turn snippets
                let world = crate::memory::summaries::world_lines(&dir, q, Some(&rc.seeds));
                let head = if world.is_empty() { String::new() } else { world.join("\n") + "\n\n" };
                head + &ftsindex::format_recall(&rc)
            }
            Err(e) => format!("⚠ recall error: {e}"),
        }
    }

    /// CODE-01 OOC graph: the direct neighborhood of one entity id (social edges, facts it
    /// knows, co-mentions). Read-only; never touches a save or the model.
    fn run_graph(&self, text: &str) -> String {
        let dir = match self.current_campaign() {
            Some(d) => d,
            None => return "⚠ /graph: no campaign found under the games/ folder yet.".into(),
        };
        let node = text.splitn(2, ' ').nth(1).unwrap_or("").trim();
        if node.is_empty() {
            return "⚠ usage: /graph <entity-id>  (e.g. /graph npc:nella-saye)".into();
        }
        if let Err(e) = ftsindex::ensure_index(&dir) {
            return format!("⚠ index error: {e}");
        }
        match ftsindex::neighbors(&dir, node, 40) {
            Ok(nb) => ftsindex::format_neighbors(&nb),
            Err(e) => format!("⚠ graph error: {e}"),
        }
    }

    /// The campaign being played: this session's, else the one Load opened, else the newest save (read through each
    /// game.db; opened like Load). Twin: python _current_campaign.
    fn current_campaign(&self) -> Option<std::path::PathBuf> {
        if let Some(c) = self.session_campaign().or_else(|| self.campaign.clone()) {
            return Some(c);
        }
        let found = saves::scan(&self.cfg.games_dir).into_iter().next()?;
        store::open_campaign(&found.path).ok().map(|_| found.path)
    }

    fn tick_fx(&mut self) {
        if self.fx_queue.front().map_or(false, |p| p.done()) {
            self.fx_queue.pop_front();
            if let Some(n) = self.fx_queue.front_mut() {
                n.start = Instant::now();
            }
        }
        // feedback-fx.md: one effect at a time after any {{fx}} clip: LEN ticks + FFX_HOLD, then the next
        if self.ffx_cur.as_ref().is_some_and(|c| ffx_tick(c.2) >= feedbackfx::LEN + FFX_HOLD) {
            self.ffx_cur = None;
        }
        if self.ffx_cur.is_none() && self.fx_queue.is_empty() {
            if let Some((e, more)) = self.ffx.pop_front() {
                let seed = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |d| d.subsec_nanos() as i64) & ((1 << 30) - 1);
                self.ffx_cur = Some((e, more, Instant::now(), seed));
            }
        }
    }

    /// Queue the engine's feedback events (engine::take_fx): at most FFX_MAX a turn, the rest as one "+N more" on the
    /// last caption. Drained even while FX are off in Settings (nothing piles up). Twin: python app.take_ffx.
    fn take_ffx(&mut self) {
        let evs = engine::take_fx();
        if !self.cfg.feedback_fx_on() {
            return;
        }
        let got: Vec<feedbackfx::Fx> = evs.iter().filter_map(feedbackfx::trigger).collect();
        let n = got.len();
        for (i, e) in got.into_iter().take(FFX_MAX).enumerate() {
            self.ffx.push_back((e, if i + 1 == FFX_MAX && n > FFX_MAX { n - FFX_MAX } else { 0 }));
        }
    }

    /// Re-read STATE/CAMPAIGN/CHARACTER after a committed turn; changes fire the juice.
    /// The first read of a campaign is the baseline (no effects).
    /// The campaign this session's GM wrote to (None until its first write). try_lock: never block the UI
    /// on a turn in flight; the next refresh picks it up.
    fn session_campaign(&self) -> Option<std::path::PathBuf> {
        self.engine.as_ref().and_then(|e| e.try_lock().ok().and_then(|g| g.campaign()))
    }

    fn refresh_hud(&mut self) {
        // follow the campaign THIS session writes to; never "the newest save on disk" (at the start of a new
        // game that is another campaign, and the HUD would show its hero until restart)
        if let Some(c) = self.session_campaign() {
            if self.new_game { commit_dice(&c); }
            self.campaign = Some(c);
        }
        self.flush_pending_art();
        let Some(dir) = &self.campaign else { return };
        let new = hud::Hud::load(dir);
        if let Some(old) = &self.hud {
            self.juice.fire(old, &new, Instant::now());
        }
        self.hud = Some(new);
        self.sync_stage();
    }

    /// Once per HUD refresh (§4.z): the place STATE `position` names in index.db -> its own backdrop,
    /// else STATE `backdrop` / keywords / world (§4.x); the present NPCs -> their kit figures.
    /// The Stage is rebuilt when (world, backdrop identity) changes.
    fn sync_stage(&mut self) {
        if let (Some(dir), Some(h)) = (&self.campaign, &self.hud) {
            let sig = (h.position_raw.clone(), h.present_seg.clone());
            if self.scene_sig.as_ref() != Some(&sig) {
                self.scene = Default::default();
                self.scene_sig = Some(sig);
            }
            self.scene_seq += 1;
            let (seq, dir, h, world, cache, tx) = (self.scene_seq, dir.clone(), h.clone(), self.world.clone(), self.figs.clone(), self.scene_ch.0.clone());
            std::thread::spawn(move || { let _ = tx.send((seq, stage::resolve(&dir, &h, world.as_deref(), &cache))); });
        }
        self.pick_stage();
    }

    /// Apply a finished resolve (the newest only). `wait` blocks until it has landed (tests, shots).
    fn poll_scene(&mut self, wait: bool) {
        loop {
            let got = if wait && self.scene_done != self.scene_seq { self.scene_ch.1.recv().ok() } else { self.scene_ch.1.try_recv().ok() };
            let Some((seq, res)) = got else { return };
            if seq == self.scene_seq {
                self.scene_done = seq;
                self.scene = res;
                self.pick_stage();
                return;
            }
        }
    }

    fn pick_stage(&mut self) {
        let bid = if self.scene.place.is_some() { None } else { self.hud.as_ref().and_then(stage::backdrop_for) };
        // lpc-look.md: the band keeps the LPC places; an imported background is a framed painting (scene view, p)
        self.picture = match (&self.campaign, &self.hud) {
            (Some(d), Some(h)) => stage::place_picture(d, h),
            _ => None,
        };
        let key = (self.world.clone(), self.scene.place.clone(), bid);
        if self.stage.is_none() || self.stage_key != key {
            self.stage = match &key.1 {
                Some(p) => Some(stage::Stage::place(self.world.as_deref(), p)),
                None => stage::Stage::new(self.world.as_deref(), bid),
            };
            self.stage_key = key;
        }
        if let Some(st) = self.stage.as_mut() { st.set_cast(self.scene.figs.clone(), self.scene.hero.clone()); }
        self.cast_rev += 1;
        self.stage_look = self.hud.as_ref().map_or((None, None), |h| (stage::time_of_day(&h.world_date), stage::weather(h)));
    }

    /// 16 fps stage clock, by wall time (the event loop polls at varying rates).
    fn tick_stage(&mut self) {
        self.poll_scene(false);
        let Some(st) = self.stage.as_mut() else { return };
        let mut n = 0;
        // render-performance.md: no band ticks for HOLD_MS after a key / streamed text (the clock still runs, so the
        // band resumes where it stopped and an unchanged band costs ratatui no bytes)
        let hold = self.input_t.elapsed() < Duration::from_millis(HOLD_MS);
        while self.stage_clock.elapsed() >= Duration::from_millis(stage::DT_MS as u64) && n < 8 {
            self.stage_clock += Duration::from_millis(stage::DT_MS as u64);
            if !hold { st.tick(); }
            n += 1;
        }
        if n == 8 { self.stage_clock = Instant::now(); }
    }
}

fn wrap_lines(text: &str, width: usize) -> Vec<String> {
    let width = width.max(8);
    let mut out = Vec::new();
    for para in text.split('\n') {
        if para.is_empty() {
            out.push(String::new());
            continue;
        }
        let mut line = String::new();
        for word in para.split_whitespace() {
            if line.is_empty() {
                line = word.to_string();
            } else if line.chars().count() + 1 + word.chars().count() <= width {
                line.push(' ');
                line.push_str(word);
            } else {
                out.push(std::mem::take(&mut line));
                line = word.to_string();
            }
        }
        out.push(line);
    }
    out
}

/// fair-dice-ledger.md, New Game: write the dice commitment once CAMPAIGN.md is LOCKED (its rng_seed is final then;
/// an earlier commitment could pin a seed the GM still changes). No-op once the ledger exists. Twin: python _commit_dice.
fn commit_dice(c: &std::path::Path) {
    let text = store::read_to_string(&c.join("CAMPAIGN.md")).unwrap_or_default();
    let locked = crate::memory::ftsindex::looks::fields_of(&text).into_iter().find(|(k, _)| k.to_lowercase() == "locked")
        .is_some_and(|(_, v)| v.trim_matches(|ch: char| "*` ".contains(ch)).to_lowercase().starts_with("true"));
    if locked {
        let _ = diceledger::start(c, diceledger::seed_of(c));
        crate::power::power::stamp(c); // power-system.md §1: the campaign's profile + role map stored at genesis
    } // else the first logged roll starts it
}

/// The /export report: the story book with the NPC diaries (`cfg` Some = the AI polishes each diary from that NPC's
/// own record; None = the plain record diaries) and the dice ledger. Runs on a worker thread. Twin: python _export.
/// world-lineage.md: this run's chapter into LINEAGE.md (alias = the player alias setting) -> a report line
/// (python app._chapter).
fn chapter(dir: &std::path::Path, alias: &str) -> String {
    let r = crate::world::lineage::append_chapter(dir, alias, "", None, "");
    if r.get("error").is_some() {
        return String::new();
    }
    format!("Lineage: chapter {} written ({} world changes).\n", r["run"].as_str().unwrap_or(""), r["changes"])
}

fn run_export(dir: &std::path::Path, name: &str, cfg: Option<&Config>) -> String {
    let rating = Some(validate::campaign_rating(dir)).filter(|v| !v.is_empty()).unwrap_or_else(|| "standard".into());
    let rating = rating.as_str();
    let rules = format!("Content rating: {rating}");
    let line = guard::rating_line(rating); // content-guard.md: the rating line on the diary calls too
    let line = &line;
    let ask = cfg.map(|c| move |m: &[serde_json::Value]| engine::complete(c, &guard::rated(m[0]["content"].as_str().unwrap_or(""), line),
        m[1]["content"].as_str().unwrap_or(""), knows::kn("diary_max_tokens") as u32));
    let ask_ref = ask.as_ref().map(|a| a as &(dyn Fn(&[serde_json::Value]) -> Result<String, String> + Sync));
    let (nav, sec) = knows::book_html(&knows::diaries(dir, ask_ref, &rules));
    match export::export_story(dir, (&nav, &sec)) {
        Ok(p) => format!("[export {name}]\nStory book written to {}", p.display()),
        Err(e) => format!("⚠ export failed: {e}"),
    }
}

/// YOUR MOVE quick-command chips
/// (`inventory` / `skills` open the full-screen views instead)
const QUICK: [&str; 8] = ["/status", "/recall", "inventory", "skills", "/export", "/ghost", "/lineage", "/audit"]; // + /ghost (Phase 4; python hud.CHIPS)
/// phase6-ui-audit.md: /help shows the app's own commands first, then the GM's answer. Twin: python hud.HELP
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

fn draw(f: &mut Frame, app: &App) {
    let t = &app.theme;
    app.hits.borrow_mut().clear();
    if hud::too_small(f, t) {
        return;
    }
    f.render_widget(Block::default().style(t.base()), f.area());
    let full = f.area();
    // lpc-look.md: /look and the wardrobe, full screen (over the bag when opened from it)
    if let Some(s) = &app.look {
        s.draw(f, full, t);
        if let Some(st) = &app.settings { st.draw(f, full, t); }
        app.ptr.draw(f.buffer_mut(), t);
        return;
    }
    // full-screen INVENTORY / SKILL TREE: nothing of the play screen under it (the HD band goes off, repaints on esc)
    if let Some(v) = &app.view {
        v.draw(f, full, t, app.ptr.hover(), &app.notice, Instant::now());
        draw_art(f, app, full);
        if let Some(st) = &app.settings { st.draw(f, full, t); }
        app.ptr.draw(f.buffer_mut(), t);
        return;
    }
    if let Some(w) = &app.why {
        w.borrow_mut().draw(f, full, t);
        if let Some(st) = &app.settings { st.draw(f, full, t); }
        app.ptr.draw(f.buffer_mut(), t);
        return;
    }
    // compact HUD row only when the sidebar does not fit
    let side = full.width >= 100 && app.hud.is_some();
    let compact = full.width < 100 && app.hud.is_some();
    let rows = Layout::vertical([Constraint::Length(1), Constraint::Min(3), Constraint::Length(loader::ROWS), Constraint::Length(1)]).split(full);
    // bottom dock: [corner loader][compact HUD / status / YOUR MOVE, bottom-aligned]
    let dock = Layout::horizontal([Constraint::Length(loader::COLS), Constraint::Min(0)]).split(rows[2]);
    let right = Layout::vertical([Constraint::Min(0), Constraint::Length(compact as u16), Constraint::Length(1), Constraint::Length(4)]).split(dock[1]);
    let mid = if side { Layout::horizontal([Constraint::Min(10), Constraint::Length(hud::SIDEBAR_W)]).split(rows[1]) } else { Layout::horizontal([Constraint::Min(0)]).split(rows[1]) };
    // STORY column = theatre band (R rows) + location strip (1) + STORY window
    let col = mid[0];
    let r = if app.stage.is_some() && !app.scene_on { stage::rows_for(full.height, app.stage_force) } else { 0 };
    app.stage_rows.set(r);
    let sc = Layout::vertical([Constraint::Length(r), Constraint::Length((r > 0) as u16), Constraint::Min(3)]).split(col);
    // chunks: banner, story, status, input, keys (as before)
    let chunks = [rows[0], sc[2], right[2], right[3], rows[3]];

    // banner: ◆ BOOKRPG ▸ TITLE  ……  world_date · position (accent-2, truncated, never wraps)
    let h = app.hud.as_ref();
    let title = h.map_or(String::new(), |h| h.title.clone());
    let mut banner = t.banner(&title, if h.is_some() { "" } else { &app.banner });
    if let Some(h) = h {
        let short = |s: &str| s.split(';').next().unwrap_or("").trim().trim_end_matches('.').to_string();
        let right = [short(&h.world_date), short(&h.position)].into_iter().filter(|s| !s.is_empty()).collect::<Vec<_>>().join(" · ");
        let left_w = banner.width();
        let room = (full.width as usize).saturating_sub(left_w + 3);
        if room >= 8 && !right.is_empty() {
            let r = hud::trunc(&right, room);
            banner.spans.push(Span::raw(" ".repeat(full.width as usize - left_w - r.chars().count() - 1)));
            banner.spans.push(Span::styled(r, Style::default().fg(hud::ACCENT2)));
        }
    }
    f.render_widget(Paragraph::new(banner).style(Style::default().bg(t.panel)), chunks[0]);
    if let Some(h) = h {
        if side {
            // the portrait: the NPC named last in the GM's latest text, else the hero (lpc-ui.md §3)
            let names: Vec<String> = h.present.iter().take(app.scene.figs.len()).cloned().collect();
            let last_gm = app.transcript.iter().rev().find(|(you, _)| !you).map_or("", |(_, s)| s.as_str());
            let i = hud::speaker(last_gm, &names);
            let pick = if i >= 0 { Some((&app.scene.figs[i as usize], names[i as usize].clone())) } else { None }
                .or_else(|| app.scene.hero.as_ref().map(|f| (f, h.hero.clone())));
            // lpc-everywhere.md: no figure yet -> the world's LPC hero, not the chibi world sprite
            let stand_in = if pick.is_none() { app.world.as_deref().and_then(|w| lpc_words::world_hero(Some(w), "walk")) } else { None }
                .map(|l| std::sync::Arc::new(stage::Fig { px: l.stand.clone(), lpc: Some(l) }));
            let pick = pick.or_else(|| stand_in.as_ref().map(|f| (f, h.hero.clone())));
            let bob = (app.stage_clock.elapsed().as_millis() * 12 / 1000) % 48 < 10;
            let sp = pick.map(|(fig, who)| (fig.lpc.as_ref().map_or(&fig.px, |l| if bob { &l.down } else { &l.stand }).as_slice(), who, fig.lpc.is_none()));
            hud::draw_sidebar(f, mid[1], t, h, &app.juice, app.portrait.as_ref(), sp);
        } else if compact {
            f.render_widget(Paragraph::new(hud::compact_line(t, h)), right[1]);
        }
    }

    if let (Some(st), true) = (&app.stage, r > 0) {
        let cast: Vec<String> = h.map_or(vec![], |h| std::iter::once(h.hero.clone()).chain(h.present.iter().cloned()).collect());
        {
            // click targets: the place inside the curtains, then the figures in front of it (the first one on top)
            let mut hits = app.hits.borrow_mut();
            let (bw, rows) = (sc[0].width as i32, r as i32);
            let cells = |x0: i32, x1: i32, y0: i32, y1: i32| Rect::new(sc[0].x + x0.max(0) as u16, sc[0].y + y0.max(0) as u16, (x1 - x0.max(0)).max(0) as u16, (y1 - y0.max(0)).max(0) as u16).intersection(sc[0]);
            let p = stage::place_slot(bw, rows);
            hits.push((cells(p.0, p.1, p.2, p.3), Hit::Place));
            for (i, s) in stage::figure_slots(bw, rows, &cast, st.kit_count()).into_iter().enumerate().rev() {
                hits.push((cells(s.x0, s.x1, s.y0, s.y1), Hit::Figure((i > 0).then_some(s.name))));
            }
        }
        // §5 HD: nothing drawn over the band (Settings, the dissolve), never on the terminal's last line
        let cell = app.hd.borrow().cell.filter(|_| app.settings.is_none() && app.credits.is_none() && app.art.is_none() && hud::wipe_progress(&app.juice).is_none() && sc[0].width >= 8 && sc[0].bottom() < full.bottom());
        match cell {
            Some(cell) => {
                let mut l = app.hd.borrow_mut();
                // the cells (half-block snapshot + name tags) change only with the text layer
                if l.begin(format!("{full:?}{:?}{cast:?}{:?}{:?}{}", sc[0], app.stage_key, app.stage_look, app.cast_rev)) {
                    st.render(f.buffer_mut(), sc[0], &cast, app.stage_look.0, app.stage_look.1);
                    l.freeze(f.buffer_mut(), sc[0], vec![]);
                } else {
                    l.thaw(f.buffer_mut(), sc[0]);
                }
                if l.due(st.f) {
                    let (mut g, xb, yb) = st.hd(sc[0], &cast, app.stage_look.0, app.stage_look.1, cell);
                    pointer::punch(&mut g, &xb, &yb, cell, &app.ptr.cells(sc[0])); // the pointer hand's cells stay on top
                    l.queue(sc[0], g, xb, yb);
                }
            }
            None => st.render(f.buffer_mut(), sc[0], &cast, app.stage_look.0, app.stage_look.1),
        }
        f.render_widget(Paragraph::new(stage::strip_line(app.world.as_deref().filter(|w| hud::WORLDS.contains(w)), h, app.stage_look.1, sc[1].width as usize, t.accent)), sc[1]);
    }

    // transcript
    let story = t.window("STORY", false);
    let story_inner = story.inner(chunks[1]);
    let width = story_inner.width as usize;
    let mut lines: Vec<Line> = Vec::new();
    for (is_you, text) in &app.transcript {
        if *is_you {
            let style = Style::default().fg(t.accent).add_modifier(Modifier::BOLD);
            for (i, wl) in wrap_lines(text, width.saturating_sub(2)).into_iter().enumerate() {
                lines.push(Line::styled(if i == 0 { format!("› {wl}") } else { format!("  {wl}") }, style));
            }
        } else if text.is_empty() {
            continue; // GM entry still waiting for its first words
        } else {
            lines.extend(richtext::render(&richtext::strip_fx(text), width.saturating_sub(1), t));
        }
        lines.push(Line::raw(""));
    }
    let total = lines.len();
    let h = chunks[1].height.saturating_sub(2) as usize;
    let bottom_start = total.saturating_sub(h);
    app.scroll_max.set(bottom_start);
    let start = bottom_start.saturating_sub(app.scroll_back);
    let view: Vec<Line> = lines.into_iter().skip(start).collect();
    f.render_widget(Paragraph::new(view).block(story).wrap(Wrap { trim: false }), chunks[1]);
    t.bevel(f.buffer_mut(), chunks[1], false);
    if app.scene_on { draw_scene(f, app, col); } // lpc-ui.md §5: over the whole STORY column

    // status (+ turn counter on the right)
    f.render_widget(Paragraph::new(format!("  {}", if app.notice.is_empty() { &app.status } else { &app.notice })).style(Style::default().fg(t.accent)), chunks[2]);
    if let Some(turn) = app.hud.as_ref().map(|h| h.turn()).filter(|s| !s.is_empty()) {
        f.render_widget(Paragraph::new(format!("{turn} ")).alignment(Alignment::Right).style(t.muted()), chunks[2]);
    }

    // input: border, input row, quick-command chips, border
    let prompt = t.window("YOUR MOVE", app.settings.is_none());
    let shown = if app.input.is_empty() && app.settings.is_none() {
        Line::from(vec![Span::styled("▸ ", Style::default().fg(t.accent)), Span::styled(" ", Style::default().bg(t.accent)), Span::styled(" What do you do?", Style::default().fg(t.frame))])
    } else {
        Line::from(vec![Span::styled("▸ ", Style::default().fg(t.accent)), Span::raw(app.input.clone()), Span::styled(" ", Style::default().bg(t.accent))])
    };
    let mut chips = vec![];
    let pin = prompt.inner(chunks[3]);
    let mut cx = pin.x;
    for c in QUICK {
        chips.push(Span::styled(format!(" {c} "), Style::default().fg(t.accent).bg(t.panel_hi)));
        chips.push(Span::raw(" "));
        let w = c.chars().count() as u16 + 2;
        app.hits.borrow_mut().push((Rect::new(cx, pin.y + 1, w, 1).intersection(pin), Hit::Chip(c)));
        cx += w + 1;
    }
    // 📌 import art (player-assets.md "Input UI"; also ctrl+o)
    let chip = Span::styled(assetui::PIN, Style::default().fg(t.accent).bg(t.panel_hi));
    app.hits.borrow_mut().push((Rect::new(cx, pin.y + 1, chip.width() as u16, 1).intersection(pin), Hit::Pin));
    chips.push(chip);
    f.render_widget(Paragraph::new(vec![shown, Line::from(chips)]).block(prompt), chunks[3]);
    t.bevel(f.buffer_mut(), chunks[3], app.settings.is_none());
    // key bar: the widest form that fits (pointer::play_bar, the same cells in the Python app); each item clicks
    let bar = pointer::play_bar(full.width);
    let pairs = pointer::pairs(bar);
    for (item, (x0, x1)) in bar.iter().zip(pointer::bar_spans(&pairs)) {
        app.hits.borrow_mut().push((Rect::new(chunks[4].x + x0, chunks[4].y, x1 - x0, 1).intersection(chunks[4]), Hit::Key(item.2)));
    }
    f.render_widget(Paragraph::new(t.keys(&pairs)).style(Style::default().bg(t.panel)), chunks[4]);

    let now = Instant::now();
    app.loader.borrow_mut().render(dock[0], f.buffer_mut(), t.panel, now);
    // lpc-ui.md §4 HD: the slot's 96x48 art as its own Sixel image; its cells stay frozen under it
    let lcell = app.hd_loader.borrow().cell.filter(|_| app.settings.is_none() && app.credits.is_none() && app.art.is_none() && dock[0].width == loader::COLS && dock[0].height == loader::ROWS);
    if let Some(cell) = lcell {
        let mut l = app.hd_loader.borrow_mut();
        if l.begin(format!("{full:?}{:?}", dock[0])) { l.freeze(f.buffer_mut(), dock[0], vec![]); } else { l.thaw(f.buffer_mut(), dock[0]); }
        let (xb, yb) = loader::hd_edges(cell);
        let mut g = app.loader.borrow_mut().hd_grid(t.panel, now);
        pointer::punch(&mut g, &xb, &yb, cell, &app.ptr.cells(dock[0])); // the pointer hand's cells stay on top
        l.queue(dock[0], g, xb, yb); // the Painter sends only what changed
    }
    // juice on the STORY pane: drop shake, then the pixel-dissolve wipe
    hud::shift(f.buffer_mut(), chunks[1], app.juice.shake_offset());
    if let Some(a) = hud::wipe_progress(&app.juice) {
        hud::wipe(f.buffer_mut(), col, a, t.panel); // band + strip + STORY dissolve together
    }

    // pixel-effect overlay (top-centre of the transcript pane): front of the clip queue
    if let Some(p) = app.fx_queue.front() {
        let area = chunks[1];
        // the engine's 64 px frame fits whole; never shrunk (fx::fit grows small effects, cuts on a small pane)
        let max_w = (area.width.saturating_sub(6)).min(64);
        let lines = p.clip.halfblock(p.frame(), max_w as u32, area.height.saturating_sub(2).min(32) as u32);
        let wdt = (lines.iter().map(|l| l.width()).max().unwrap_or(0) as u16 + 2).min(area.width);
        let hgt = (lines.len() as u16 + 2).min(area.height);
        let rect = Rect {
            x: area.x + area.width.saturating_sub(wdt) / 2,
            y: area.y + 1,
            width: wdt,
            height: hgt,
        };
        f.render_widget(Clear, rect);
        f.render_widget(
            Paragraph::new(lines).block(Block::default().borders(Borders::ALL).border_style(Style::default().fg(t.frame))),
            rect,
        );
    }
    draw_ffx(f, app, chunks[1]);
    draw_art(f, app, full);
    if let Some(st) = &app.settings {
        st.draw(f, f.area(), t);
    }
    if let Some(c) = &app.credits { c.draw(f, f.area(), t); }
    app.ptr.draw(f.buffer_mut(), t);
}

/// feedback-fx.md: the playing classic effect at the top-centre of STORY: a 34-wide round box (accent border, panel
/// bg) with the 32x8 half-block frame, the head (bold, its colour) and the line centred to 32; HD while Sixel is on:
/// the 128x64 frame 1:1 over the art cells (its own Layer). Twin: python app._tick_ffx.
fn draw_ffx(f: &mut Frame, app: &App, area: Rect) {
    app.ffx_rect.set(Rect::default());
    let Some((e, more, t0, seed)) = &app.ffx_cur else { return };
    let t = &app.theme;
    let rect = Rect { x: area.x + area.width.saturating_sub(34) / 2, y: area.y, width: 34.min(area.width), height: 12.min(area.height) };
    app.ffx_rect.set(rect);
    let tick = ffx_tick(*t0).min(feedbackfx::LEN - 1);
    let bgc = match t.panel { Color::Rgb(r, g, b) => (r, g, b), _ => (0, 0, 0) };
    let g = loaderart::shrink(&feedbackfx::frame(e.kind, tick, &e.rarity, *seed, false), 1, feedbackfx::rgb, bgc);
    let block = Block::default().borders(Borders::ALL).border_type(ratatui::widgets::BorderType::Rounded)
        .border_style(Style::default().fg(t.accent)).style(Style::default().bg(t.panel));
    let inner = block.inner(rect);
    f.render_widget(Clear, rect);
    f.render_widget(block, rect);
    let col = |p: Option<(u8, u8, u8)>| p.map_or(t.panel, |(r, g, b)| Color::Rgb(r, g, b));
    let (aw, ah) = ((feedbackfx::SW as u16).min(inner.width), (feedbackfx::SH as u16 / 2).min(inner.height));
    let buf = f.buffer_mut();
    for cy in 0..ah {
        for cx in 0..aw {
            let (top, bot) = (g[2 * cy as usize][cx as usize], g[2 * cy as usize + 1][cx as usize]);
            buf[(inner.x + cx, inner.y + cy)].set_char('▀').set_fg(col(top)).set_bg(col(bot));
        }
    }
    let center = |x: &str| {
        let w = feedbackfx::SW as usize;
        let pad = w.saturating_sub(x.chars().count());
        format!("{}{x}{}", " ".repeat(pad / 2), " ".repeat(pad - pad / 2)).chars().take(w).collect::<String>()
    };
    let hex = |h: &str| match (u8::from_str_radix(h.get(1..3).unwrap_or(""), 16), u8::from_str_radix(h.get(3..5).unwrap_or(""), 16), u8::from_str_radix(h.get(5..7).unwrap_or(""), 16)) {
        (Ok(r), Ok(g), Ok(b)) => Color::Rgb(r, g, b),
        _ => t.accent,
    };
    let more = if *more > 0 { format!("  +{more} more") } else { String::new() };
    let text = vec![Line::styled(center(e.head), Style::default().fg(hex(e.color)).add_modifier(Modifier::BOLD)),
                    Line::styled(center(&format!("{}{more}", e.line)), Style::default().fg(t.text))];
    if inner.height > ah {
        f.render_widget(Paragraph::new(text).style(Style::default().bg(t.panel)), Rect { y: inner.y + ah, height: inner.height - ah, ..inner });
    }
    let lcell = app.hd_ffx.borrow().cell.filter(|_| app.settings.is_none() && app.credits.is_none() && app.art.is_none() && aw == 32 && ah == 8);
    if let Some(cell) = lcell {
        let art = Rect { x: inner.x, y: inner.y, width: aw, height: ah };
        let mut l = app.hd_ffx.borrow_mut();
        if l.begin(format!("{art:?}")) { l.freeze(f.buffer_mut(), art, vec![]); } else { l.thaw(f.buffer_mut(), art); }
        let hd: Vec<Vec<pixel_scene::Px>> = loaderart::shrink(&feedbackfx::frame(e.kind, tick, &e.rarity, *seed, true), 1, feedbackfx::rgb, bgc)
            .into_iter().map(|row| row.into_iter().map(|p| Some(p.unwrap_or(bgc))).collect()).collect();
        let xb = sixel::edges(feedbackfx::HW as usize, 32 * cell.0 as usize, feedbackfx::HW as usize, None);
        let yb = sixel::edges(feedbackfx::HH as usize, 8 * cell.1 as usize, feedbackfx::HH as usize, None);
        l.queue(art, hd, xb, yb);
    }
}

/// lpc-ui.md §5 scene view over the STORY column (twin of python app._render_sceneview): the place + the cast at
/// 1x as half-blocks, name tags on row 0; a click on a figure = look at them, elsewhere = look around.
fn draw_scene(f: &mut Frame, app: &App, area: Rect) {
    const INK: Color = Color::Rgb(11, 13, 28);
    let buf = f.buffer_mut();
    for p in area.positions() { buf[p].reset(); buf[p].set_bg(INK); }
    let c = |p: (u8, u8, u8)| Color::Rgb(p.0, p.1, p.2);
    if let (Some((e, a)), true, true) = (&app.picture, app.sv_paint, area.width > 0 && area.height > 1) {
        // lpc-look.md: the framed painting of this place (1x, never scaled) + a caption line
        let art = assetui::pixels(a.alt.as_deref().unwrap_or(a));
        let g = sceneview::painting(&art, area.width as i64, 2 * (area.height as i64 - 1));
        for cy in 0..area.height - 1 {
            for cx in 0..area.width {
                let (top, bot) = (g[2 * cy as usize][cx as usize], g[2 * cy as usize + 1][cx as usize]);
                buf[(area.x + cx, area.y + cy)].set_char('▀').set_fg(c(top)).set_bg(c(bot));
            }
        }
        let cap = if e.caption.is_empty() { &e.target } else { &e.caption };
        let line = format!(" ◆ {cap}  ·  p: back to the scene ");
        Paragraph::new(line).alignment(Alignment::Center).style(Style::default().fg(app.theme.accent).bg(INK).add_modifier(Modifier::BOLD))
            .render(Rect { y: area.bottom() - 1, height: 1, ..area }, buf);
        return;
    }
    let figs = app.stage.as_ref().map_or(vec![], |s| s.cast_figs()); // lpc-everywhere.md: the world's LPC hero stands in
    let (Some(st), Some(h), false) = (&app.stage, &app.hud, figs.is_empty() || area.width == 0) else {
        let msg = "The scene appears once the GM has set it.  m / esc: back";
        Paragraph::new(msg).alignment(Alignment::Center).style(app.theme.muted().bg(INK)).render(Rect { y: area.y + 1, height: 1.min(area.height), ..area }, buf);
        return;
    };
    let names: Vec<String> = std::iter::once(h.hero.clone()).chain(h.present.iter().cloned()).take(figs.len()).collect();
    let frames: Vec<sceneview::Frames> = figs.iter().map(|f| sceneview::frames_of(f)).collect();
    let (src, floor) = st.backdrop();
    let tick = (app.stage_clock.elapsed().as_millis() * 12 / 1000) as i64;
    let (vw, vh) = (area.width as i64, 2 * area.height as i64);
    let (g, xs, z) = sceneview::compose_fit(src, floor as i64, &frames, vw, vh, tick, sceneview::MARGIN, None); // whole figures
    for cy in 0..area.height {
        for cx in 0..area.width {
            let (top, bot) = (g[2 * cy as usize][cx as usize], g[2 * cy as usize + 1][cx as usize]);
            buf[(area.x + cx, area.y + cy)].set_char('▀').set_fg(c(top)).set_bg(c(bot));
        }
    }
    let nm: Vec<&str> = names.iter().take(xs.len()).map(String::as_str).collect();
    let xs32: Vec<i32> = xs.iter().map(|&x| x as i32).collect();
    for ((a, tag), name) in stage::tag_row(&nm, &xs32, vw as i32).into_iter().zip(&nm) {
        for (k, ch) in tag.iter().enumerate() {
            let x = area.x as i32 + a + k as i32;
            if (area.x as i32..area.right() as i32).contains(&x) {
                buf[(x as u16, area.y)].set_char(*ch).set_fg(hud::name_colour(name)).set_bg(INK).set_style(Style::default().add_modifier(Modifier::BOLD));
            }
        }
    }
    if app.picture.is_some() { // lpc-look.md: this place has a painting
        let hint = " p: painting ";
        let w = hint.chars().count() as u16;
        if area.width >= w {
            buf.set_string(area.right() - w, area.bottom() - 1, hint, Style::default().fg(app.theme.accent).bg(INK).add_modifier(Modifier::BOLD));
        }
    }
    let mut hits = app.hits.borrow_mut();
    hits.push((area, Hit::Place));
    let half = ((sceneview::PITCH / 2 - 4) / z).max(1); // python scene_click: |x - centre| < 16 / z
    for (i, &x) in xs.iter().enumerate() {
        let x0 = (x - half + 1).max(0) as u16;
        hits.push((Rect::new(area.x + x0, area.y, (2 * half - 1) as u16, area.height).intersection(area), Hit::Figure((i > 0).then(|| names[i].clone()))));
    }
}

/// The 📌 dialog over the play screen / a view; its live preview goes out as Sixel when the HD painter is on.
fn draw_art(f: &mut Frame, app: &App, full: Rect) {
    let Some(d) = &app.art else { return };
    let t = &app.theme;
    d.draw(f, full, t);
    let Some(cell) = app.hd.borrow().cell.filter(|_| app.settings.is_none() && app.credits.is_none()) else { return };
    if let Some((r, g, xb, yb)) = d.hd(cell, t.panel_hi) {
        let mut l = app.hd.borrow_mut();
        if l.begin(format!("art{full:?}{r:?}{}", d.rev)) { l.freeze(f.buffer_mut(), r, vec![]); } else { l.thaw(f.buffer_mut(), r); }
        l.queue(r, g, xb, yb);
    }
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<String> = std::env::args().collect();
    // low-end-phase-CDE.md §C: the installer's hardware probe (key=value lines, or one JSON object); always exit 0
    if args.iter().any(|a| a == "--hwcheck") {
        hw::hwcheck(args.iter().any(|a| a == "--json"));
        return Ok(());
    }
    engine::register_facts(); // Phase 2 CODE FACTS providers (clock, needs, practice, situation, world)
    if args.iter().any(|a| a == "--selftest") {
        tools::selftest();
        fx::selftest();
        title::selftest();
        bedrock::selftest();
        return Ok(());
    }
    // CODE-01 dev/OOC CLI surface: `rpg-tui validate <dir>` / `rpg-tui doctor <dir>` [--json].
    // Read-only; never routed through the model. Exit 1 on errors/blocked (matches cli.mjs).
    if let Some(cmd) = args.get(1).map(String::as_str) {
        if cmd == "validate" || cmd == "doctor" {
            let dir = args.get(2).map(std::path::PathBuf::from);
            let as_json = args.iter().any(|a| a == "--json");
            let dir = match dir {
                Some(d) => d,
                None => {
                    eprintln!("{cmd}: missing <game_dir>");
                    std::process::exit(2);
                }
            };
            let code = if cmd == "validate" {
                let r = validate::validate(&dir);
                print!("{}", if as_json { validate::validate_json(&r) } else { validate::validate_text(&r) });
                if !as_json { println!(); }
                if r.errors.is_empty() { 0 } else { 1 }
            } else {
                let p = validate::preflight(&dir);
                print!("{}", if as_json { validate::preflight_json(&p) } else { validate::preflight_text(&p) });
                if !as_json { println!(); }
                if p.structural_ready { 0 } else { 1 }
            };
            std::process::exit(code);
        }
        // CODE-01 dev/OOC CLI: `rpg-tui search|recall|graph <dir> <query-or-node>`.
        // search = plain FTS; recall = fused FTS+graph; graph = one entity's neighborhood.
        if cmd == "search" || cmd == "recall" || cmd == "graph" {
            let dir = match args.get(2).map(std::path::PathBuf::from) {
                Some(d) => d,
                None => {
                    eprintln!("{cmd}: missing <game_dir>");
                    std::process::exit(2);
                }
            };
            let query = args.get(3).cloned().unwrap_or_default();
            if query.trim().is_empty() {
                eprintln!("{cmd}: missing <{}>", if cmd == "graph" { "entity-id" } else { "query" });
                std::process::exit(2);
            }
            if let Err(e) = ftsindex::ensure_index(&dir) {
                eprintln!("index error: {e}");
                std::process::exit(1);
            }
            let out = match cmd {
                "graph" => ftsindex::neighbors(&dir, query.trim(), 40).map(|nb| ftsindex::format_neighbors(&nb)),
                "recall" => ftsindex::recall(&dir, &query, 8, 1, ftsindex::DEFAULT_ALLOWED, None, 30, 60)
                    .map(|rc| ftsindex::format_recall(&rc)),
                _ => ftsindex::search(&dir, &query, 8).map(|hits| ftsindex::format_search(&query, &hits)),
            };
            match out {
                Ok(s) => {
                    println!("{s}");
                    std::process::exit(0);
                }
                Err(e) => {
                    eprintln!("{cmd} error: {e}");
                    std::process::exit(1);
                }
            }
        }
    }

    // §5 HD pixels: ask the terminal once, before the UI owns it. `--pixels [file]` prints what was found.
    sixel::probe();
    sixel::setup(&Config::load().pixels);
    pixelup::setup(&Config::load().pixel_detail);
    if let Some(i) = args.iter().position(|a| a == "--pixels") {
        let line = format!("pixels = {} · {} · probe {:?}", Config::load().pixels, sixel::describe(), sixel::probe());
        println!("{line}");
        if let Some(path) = args.get(i + 1) { std::fs::write(path, line)?; }
        return Ok(());
    }
    let cfg = Config::load();
    pointer::setup(&cfg.mouse, &cfg.mouse_sprite);
    hw::first_run(&cfg); // low-end-phase-CDE.md §C: first-run calibration of a local Ollama model, off the UI thread
    // a panic must not leave the terminal in raw mode / the alternate screen / reporting the mouse
    let hook = std::panic::take_hook();
    std::panic::set_hook(Box::new(move |info| {
        let _ = pointer::capture(false);
        let _ = disable_raw_mode();
        let _ = execute!(stdout(), LeaveAlternateScreen);
        hook(info);
    }));
    // display-fixes.md: crossterm drops every colour when NO_COLOR is set (some shells / agent tools export it): the
    // whole UI went black and white. A pixel-art game ignores it.
    crossterm::style::force_color_output(true);
    enable_raw_mode()?;
    execute!(stdout(), EnterAlternateScreen)?;
    let _ = pointer::capture(true); // a terminal without mouse reports still plays by keyboard
    let mut terminal = Terminal::new(CrosstermBackend::new(stdout()))?;
    let mut ptr = pointer::Pointer::default(); // the hand keeps its place from the title into the game

    // Title -> game loop (mirrors python/rpgtui/__main__.py): New/Load run the game
    // then return to the title; Quit exits cleanly.
    let mut export_errs: Vec<String> = Vec::new();
    let res = (|| -> Result<(), Box<dyn std::error::Error>> {
        loop {
            match title::run_title(&mut terminal, &mut ptr)? {
                title::Choice::New { brief, world, art, ironman } => {
                    let banner = format!("▸  new campaign · {}", brief.lines().nth(1).unwrap_or("").trim_start_matches("Genre: "));
                    // legacy-ironman.md: the Ironman choice reaches the new Engine (legacy::start at its first commit)
                    *engine::NEW_IRONMAN.lock().unwrap_or_else(|p| p.into_inner()) = Some(ironman);
                    let mut app = App::new(Config::load(), brief, world.as_deref(), banner, None);
                    app.pending_art = art; // into the library when the GM first saves (flush_pending_art)
                    app.ptr = ptr;
                    let r = run(&mut terminal, &mut app);
                    end_game(&mut export_errs);
                    r?;
                    ptr = app.ptr;
                }
                title::Choice::Load(slug) => {
                    let opening = format!("Resume the campaign saved in games/{slug}/ — load it (resume P8) and continue from its last committed turn.");
                    let cfg = Config::load();
                    let dir = std::path::PathBuf::from(&cfg.games_dir).join(&slug);
                    // the app plays from game.db: a skill save imports here, an outside edit re-imports (store.rs)
                    let opened = store::open_campaign(&dir).map(|(_, how)| how).unwrap_or_else(|e| { export_errs.push(format!("{slug}: {e}")); "" });
                    let world = hud::world_for(&dir); // not amber: the campaign's own world
                    let mig = migrate::load_notice(&dir); // once, after the 0.10 -> 0.11 hop (meta `migrated`)
                    let mut app = App::new(cfg, opening, Some(world), format!("▸  campaign · {slug}"), Some(dir));
                    if let Some(n) = open_notice(opened) { app.notice = n.into(); }
                    if let Some(m) = mig {
                        app.notice = if app.notice.is_empty() { m } else { format!("{} {m}", app.notice) };
                    }
                    app.ptr = ptr;
                    let r = run(&mut terminal, &mut app);
                    end_game(&mut export_errs);
                    r?;
                    ptr = app.ptr;
                }
                title::Choice::Quit => break,
            }
        }
        Ok(())
    })();

    let _ = pointer::capture(false); // never let this stop the terminal being restored
    disable_raw_mode()?;
    execute!(stdout(), LeaveAlternateScreen)?;
    for e in &export_errs {
        eprintln!("BookRPG: could not refresh the .md folder of {e} (game.db still holds everything)");
    }
    res
}

/// game.db is the save; the .md folder (skill / sharing) is refreshed whenever a game ends (python __main__).
fn end_game(errs: &mut Vec<String>) {
    errs.extend(store::export_all());
    store::close_all();
}

/// What Load says after open_campaign (python app.on_mount).
fn open_notice(how: &str) -> Option<&'static str> {
    match how {
        "imported" => Some("Opened a skill save: it now plays from game.db (your .md folder is unchanged; it is refreshed when you quit)."),
        "reimported" => Some("This save was changed outside the app since you last played: loaded the newer files (the previous game.db is in .backup/)."),
        "conflict" => Some("⚠ This save was changed outside the app AND has unexported play here: kept the app's version; the outside copies are in .backup/outside-*/."),
        _ => None,
    }
}

/// render-performance.md: animated surfaces are redrawn every DRAW_MS (8 fps; twin of python DRAW_EVERY = 2 at 16 fps)
pub const DRAW_MS: u64 = 125;
/// the band holds still this long after a key or streamed GM text (python app.HOLD_S)
const HOLD_MS: u64 = 500;

fn run<B: Backend>(
    terminal: &mut Terminal<B>,
    app: &mut App,
) -> Result<(), Box<dyn std::error::Error>> {
    loop {
        app.poll_engine();
        if app.quit_after && !app.thinking {
            return Ok(());
        }
        app.tick_fx();
        app.tick_stage();
        if let Some(st) = app.settings.as_mut() {
            st.tick();
        }
        if let Some(d) = app.art.as_mut() {
            d.tick();
        }
        if std::mem::take(&mut app.repaint) {
            terminal.clear()?;
        }
        sixel::sync(true); // display-fixes.md: cells + Sixel go out as one frame (no flicker)
        let drawn = terminal.draw(|f| draw(f, app)).map(|_| ());
        // §5 HD: the band goes out as Sixel after the cells; leaving HD repaints everything once
        let (bytes, left_hd) = app.hd.borrow_mut().flush();
        let (lbytes, left_lhd) = app.hd_loader.borrow_mut().flush();
        let (fbytes, left_fhd) = app.hd_ffx.borrow_mut().flush();
        let sent = if left_hd || left_lhd || left_fhd { Ok(()) } else {
            sixel::send(&bytes).and(sixel::send(&lbytes)).and(sixel::send(&fbytes))
        };
        sixel::sync(false);
        drawn?;
        sent?;
        if left_hd || left_lhd || left_fhd {
            terminal.clear()?;
            continue;
        }

        // render-performance.md: band / loader / portrait drawn at 8 fps (DRAW_MS; their clocks still run at 16 fps)
        let timeout = if !app.fx_queue.is_empty() || app.ffx_cur.is_some() || !app.ffx.is_empty() || app.juice.active() { 33 } else if app.view.is_some() || app.look.is_some() || app.loader.borrow().animating() || app.portrait.is_some() || app.stage_rows.get() > 0 { DRAW_MS } else { 100 };
        for ev in pointer::read_events(Duration::from_millis(timeout))? {
            app.ptr.event(&ev);
            let key = match ev {
                Event::Key(k) if k.kind == KeyEventKind::Press => Some(k),
                Event::Mouse(m) => app.mouse(m),
                // a file dropped on the terminal arrives as pasted text: the dialog's path field
                Event::Paste(s) => { if let Some(d) = app.art.as_mut() { d.paste_text(&s); } None }
                _ => None,
            };
            if key.is_some_and(|k| app.key(k)) {
                return Ok(());
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use ratatui::backend::TestBackend;

    /// render-performance.md: headless render benchmark of the play screen (band + corner loader + feedback FX +
    /// portrait) at 160x48, half-blocks and HD, through a real CrosstermBackend whose bytes are counted.
    /// `LB_BENCH_SAVE=<a COPY of a campaign> cargo test --release bench_render -- --ignored --nocapture`
    /// (LB_BENCH_SECS, default 3; LB_BENCH_LEGACY=1 = the old cadence: 62 ms, no hold after a key). Never Test_Games.
    #[test]
    #[ignore]
    fn bench_render() {
        use std::{cell::Cell, io::Write, rc::Rc};
        struct Count(Rc<Cell<usize>>);
        impl Write for Count {
            fn write(&mut self, b: &[u8]) -> std::io::Result<usize> { self.0.set(self.0.get() + b.len()); Ok(b.len()) }
            fn flush(&mut self) -> std::io::Result<()> { Ok(()) }
        }
        let dir = std::path::PathBuf::from(std::env::var("LB_BENCH_SAVE").expect("LB_BENCH_SAVE = a copy of a save"));
        assert!(!dir.to_string_lossy().contains("Test_Games"), "bench a COPY, never Test_Games");
        let secs: f64 = std::env::var("LB_BENCH_SECS").ok().and_then(|v| v.parse().ok()).unwrap_or(3.0);
        let legacy = std::env::var("LB_BENCH_LEGACY").is_ok();
        let ev = serde_json::json!({"event": "item_get", "name": "Jade Sword", "rarity": "epic"});
        for hd in [false, true] {
            let mut cfg = Config::default();
            cfg.anthropic_api_key.clear();
            let mut app = App::new(cfg, "Begin.".into(), Some(hud::world_for(&dir)), "▸  campaign".into(), Some(dir.clone()));
            app.settings = None;
            app.transcript.push((false, "Rain hammers the stone steps.".into()));
            app.poll_scene(true);
            let layer = || std::cell::RefCell::new(sixel::Layer::with(hd.then_some((10, 20)), 256));
            (app.hd, app.hd_loader, app.hd_ffx) = (layer(), layer(), layer());
            app.loader.get_mut().start(Instant::now());
            let n = Rc::new(Cell::new(0usize));
            let opts = ratatui::TerminalOptions { viewport: ratatui::Viewport::Fixed(Rect::new(0, 0, 160, 48)) };
            let mut term = Terminal::with_options(ratatui::backend::CrosstermBackend::new(Count(n.clone())), opts).unwrap();
            let (mut busy, mut frames, mut lat) = (vec![], 0usize, vec![]);
            let (t0, mut next_key, mut keyed) = (Instant::now(), Instant::now() + Duration::from_millis(500), None::<Instant>);
            while t0.elapsed().as_secs_f64() < secs {
                let s = Instant::now();
                if app.ffx_cur.is_none() && app.ffx.is_empty() { app.ffx.push_back((feedbackfx::trigger(&ev).unwrap(), 0)); }
                if legacy { app.input_t = Instant::now().checked_sub(Duration::from_secs(9)).unwrap(); }
                app.tick_fx();
                app.tick_stage();
                term.draw(|f| draw(f, &app)).unwrap();
                for l in [&app.hd, &app.hd_loader, &app.hd_ffx] { n.set(n.get() + l.borrow_mut().flush().0.len()); }
                busy.push(s.elapsed().as_secs_f64());
                frames += 1;
                if let Some(k) = keyed.take() { lat.push(k.elapsed().as_secs_f64()); }
                if Instant::now() >= next_key { // a key in YOUR MOVE: handled, then the next frame shows it
                    let k = Instant::now();
                    app.key(KeyEvent::new(KeyCode::Char('a'), KeyModifiers::NONE));
                    keyed = Some(k);
                    next_key = k + Duration::from_millis(400);
                    continue;
                }
                let ffx = app.ffx_cur.is_some() || !app.ffx.is_empty();
                let wait = if ffx { 33 } else if legacy { 62 } else { DRAW_MS };
                std::thread::sleep(Duration::from_millis(wait).saturating_sub(s.elapsed()));
            }
            let wall = t0.elapsed().as_secs_f64();
            let ms = |v: &mut Vec<f64>, q: f64| { v.sort_by(|a, b| a.partial_cmp(b).unwrap()); if v.is_empty() { 0.0 } else { 1000.0 * if q < 0.0 { v.iter().sum::<f64>() / v.len() as f64 } else { v[((v.len() as f64 * q) as usize).min(v.len() - 1)] } } };
            let cpu = 100.0 * busy.iter().sum::<f64>() / wall;
            println!("{{\"surface\": \"game\", \"mode\": \"{}\", \"legacy\": {legacy}, \"fps\": {:.1}, \"busy_pct\": {cpu:.1}, \"frame_ms\": {:.2}, \"frame_p95\": {:.2}, \"kb_s\": {:.1}, \"lat_ms\": {:.1}, \"lat_p95\": {:.1}}}",
                if hd { "hd" } else { "half" }, frames as f64 / wall, ms(&mut busy, -1.0), ms(&mut busy, 0.95), n.get() as f64 / wall / 1024.0, ms(&mut lat, -1.0), ms(&mut lat, 0.95));
        }
    }

    /// Load Game (twin of python app.on_mount): a skill folder imports on open and says so; outside edits re-import;
    /// a plain reopen says nothing; the game's end exports the folder and closes the db.
    #[test]
    fn load_opens_game_db_with_notice() {
        let games = std::env::temp_dir().join(format!("rpg-load-{}", std::process::id()));
        store::rm_tree(&games);
        let g = games.join("vale");
        std::fs::create_dir_all(&g).unwrap();
        std::fs::write(g.join("STATE.md"), "| field | value |\n|---|---|\n| last_turn | T0001 |\n").unwrap();
        let how = |g: &std::path::Path| store::open_campaign(g).unwrap().1;
        assert!(open_notice(how(&g)).unwrap().starts_with("Opened a skill save"));
        assert_eq!(open_notice(how(&g)), None);
        store::write(&g.join("JOURNAL.md"), "- T0002\n").unwrap();
        // end_game = export_all + close_all; per save here (tests run in parallel and share the registry)
        store::export(&store::save_of(&g).unwrap(), None).unwrap();
        store::close_dir(&g);
        assert!(!store::is_open(&g) && g.join("JOURNAL.md").is_file(), "exported on exit");
        std::fs::write(g.join("STATE.md"), "edited by the skill\n").unwrap();
        assert!(open_notice(how(&g)).unwrap().starts_with("This save was changed outside"));
        assert_eq!(store::read_to_string(&g.join("STATE.md")).unwrap(), "edited by the skill\n");
        store::write(&g.join("JOURNAL.md"), "- app\n").unwrap();
        std::fs::write(g.join("STATE.md"), "edited again\n").unwrap();
        store::close_dir(&g);
        assert!(open_notice(how(&g)).unwrap().starts_with("⚠"));
        store::rm_tree(&games);
    }

    #[test]
    fn game_screen_renders_with_settings_overlay() {
        // not-ready config -> settings overlay, no engine started (no network)
        let mut cfg = Config::default();
        cfg.anthropic_api_key.clear();
        let mut app = App::new(cfg, "Begin.".into(), Some("horror"), "▸  campaign · ember-road".into(), None);
        assert!(app.settings.is_some() && app.engine.is_none());
        app.transcript.push((true, "look around".into()));
        app.transcript.push((false, "## The Farmhouse\n\nThe radio **hums**. Somewhere upstairs, a door opens. \u{201c}Who's there?\u{201d} you whisper. CRACK! *Something* <u>falls</u>.\n\n[roll 2d6+1 = 9 \u{2014} partial success]".into()));
        for (w, h) in [(30u16, 10u16), (80, 24), (160, 50)] {
            let mut term = Terminal::new(TestBackend::new(w, h)).unwrap();
            term.draw(|f| draw(f, &app)).unwrap();
        }
        app.settings = None;
        let mut term = Terminal::new(TestBackend::new(100, 30)).unwrap();
        term.draw(|f| draw(f, &app)).unwrap();
        let text: String = term.backend().buffer().content().iter().map(|c| c.symbol()).collect();
        assert!(text.contains("STORY") && text.contains("YOUR MOVE") && text.contains("radio hums"));
        // formatted, not raw markdown: no markers, no formula, dice shows the result only
        assert!(!text.contains("**") && !text.contains("<u>") && !text.contains("##") && !text.contains("2d6"), "{text}");
        assert!(text.contains("PARTIAL SUCCESS") && text.contains("THE FARMHOUSE") == false && text.contains("The Farmhouse"));
        if let Ok(dir) = std::env::var("LB_SHOTS") {
            dump(term.backend().buffer(), &format!("{dir}/game.html"));
        }
    }

    /// coloured-HTML dump of a frame (LB_SHOTS screenshots)
    fn dump(buf: &ratatui::buffer::Buffer, path: &str) {
        let hex = |c: Color, d: &str| match c { Color::Rgb(r, g, b) => format!("#{r:02x}{g:02x}{b:02x}"), _ => d.to_string() };
        let mut s = String::from("<html><body style='margin:0;background:#120c08'><pre style='font:16px/1.0 Consolas,monospace;margin:0'>");
        for y in 0..buf.area.height {
            for x in 0..buf.area.width {
                let c = &buf[(x, y)];
                let m = c.modifier;
                let deco = format!("{}{}{}", if m.contains(Modifier::BOLD) { "font-weight:bold;" } else { "" }, if m.contains(Modifier::ITALIC) { "font-style:italic;" } else { "" }, if m.contains(Modifier::UNDERLINED) { "text-decoration:underline;" } else { "" });
                let ch = match c.symbol() { "<" => "&lt;", ">" => "&gt;", "&" => "&amp;", o => o };
                s += &format!("<span style='color:{};background:{};{deco}'>{ch}</span>", hex(c.fg, "#f3e9dc"), hex(c.bg, "#120c08"));
            }
            s.push('\n');
        }
        std::fs::write(path, s + "</pre></body></html>").unwrap();
    }

    fn screen(app: &App, w: u16, h: u16) -> (String, Terminal<TestBackend>) {
        let mut term = Terminal::new(TestBackend::new(w, h)).unwrap();
        term.draw(|f| draw(f, app)).unwrap();
        let text = term.backend().buffer().content().iter().map(|c| c.symbol()).collect();
        (text, term)
    }

    /// display-fixes.md: the play screen of a save COPY at the checked sizes, as text + HTML into LB_SHOTS.
    /// `LB_SHOTS=<dir> LB_BENCH_SAVE=<a COPY of a campaign> cargo test display_sweep_play -- --ignored`
    #[test]
    #[ignore]
    fn display_sweep_play() {
        let shots = std::env::var("LB_SHOTS").expect("LB_SHOTS");
        let dir = std::path::PathBuf::from(std::env::var("LB_BENCH_SAVE").expect("LB_BENCH_SAVE = a copy of a save"));
        assert!(!dir.to_string_lossy().contains("Test_Games"), "a COPY, never Test_Games");
        let mut cfg = Config::default();
        cfg.anthropic_api_key.clear();
        let mut app = App::new(cfg, "Begin.".into(), Some(hud::world_for(&dir)), "▸  campaign".into(), Some(dir.clone()));
        app.settings = None;
        app.transcript.push((false, "Rain hammers the stone steps. The elder does not look up from his tea.".into()));
        app.poll_scene(true);
        for (w, h) in [(80u16, 24u16), (100, 30), (120, 40), (160, 48), (200, 56), (200, 60)] {
            for _ in 0..3 { app.tick_stage(); }
            let mut shot = |app: &App, name: &str| {
                let (_, term) = screen(app, w, h);
                let buf = term.backend().buffer();
                let rows: Vec<String> = (0..h).map(|y| (0..w).map(|x| buf[(x, y)].symbol().to_string()).collect()).collect();
                std::fs::write(format!("{shots}/{name}-{w}x{h}.txt"), rows.join("
")).unwrap();
                dump(buf, &format!("{shots}/{name}-{w}x{h}.html"));
            };
            shot(&app, "10-play");
            for (c, name) in [('i', "11-inventory"), ('k', "12-skills"), ('j', "13-journal"), ('w', "14-why"), ('m', "15-sceneview")] {
                app.key(KeyEvent::new(KeyCode::Char(c), KeyModifiers::NONE));
                for _ in 0..3 { app.tick_stage(); }
                shot(&app, name);
                app.key(KeyEvent::new(KeyCode::Esc, KeyModifiers::NONE));
            }
        }
    }

    /// game-ui-v2 stage 1: HUD sidebar (>=100 cols), compact HUD (<100), too-small guard,
    /// juice frame. LB_FIXTURES=<dir of campaign copies> adds real saves; LB_SHOTS dumps HTML.
    #[test]
    fn hud_play_screen() {
        let root = std::env::temp_dir().join(format!("lb-hudgame-{}", std::process::id()));
        let g = root.join("jade-river");
        std::fs::create_dir_all(g.join("TURNS")).unwrap();
        std::fs::write(g.join("STATE.md"), "| field | value |\n|---|---|\n| character_id | lin-yue |\n| last_turn | T0042 |\n| world_date | 3rd moon, dusk [T0041] |\n| scene | Sect gate |\n| position | Outer sect gate, rain on the stone steps [T0042] |\n| present | npc:elder-qing@gate, npc:wen-shu, @protagonist@gate, lin-yue [T0040] |\n| tracks | health=4/5, stress=2/5, qi=3 |\n| dp | 1250 |\n| resources | spirit_stones=1706, pills=3 |\n| open_decision | Bow to the elder, or walk past him? [T0042] |\n| life_state | alive |\n").unwrap();
        std::fs::write(g.join("CAMPAIGN.md"), "# CAMPAIGN — The Jade River\n| field | value |\n|---|---|\n| genre | murim cultivation |\n| tracks | health=5, stress=5, qi=6 |\n").unwrap();
        std::fs::write(g.join("CHARACTER.md"), "| field | value |\n|---|---|\n| name | Lin Yue |\n| role | outer disciple |\n").unwrap();
        let mut dirs = vec![("jade".to_string(), g.clone())];
        if let Ok(fx) = std::env::var("LB_FIXTURES") {
            for e in std::fs::read_dir(fx).unwrap().flatten() {
                let n = e.file_name().to_string_lossy().chars().take(8).collect::<String>();
                dirs.push((n, e.path()));
            }
        }
        let shots = std::env::var("LB_SHOTS").ok();
        for (name, dir) in &dirs {
            let mut cfg = Config::default();
            cfg.anthropic_api_key.clear();
            let world = hud::world_for(dir);
            let mut app = App::new(cfg, "Begin.".into(), Some(world), "▸  campaign".into(), Some(dir.clone()));
            app.settings = None;
            app.transcript.push((true, "look around".into()));
            app.transcript.push((false, "Rain hammers the stone steps. The elder does not look up from his tea.\n\n[roll 2d6+1 = 9 \u{2014} partial success]".into()));
            let hero = app.hud.as_ref().unwrap().hero.clone();
            app.poll_scene(true); // §4.z: the real place + cast, resolved off-thread
            if name != "jade" && shots.is_some() {
                assert!(app.scene.figs.len() == app.hud.as_ref().unwrap().present.len().min(2), "{name}: one kit figure per shown NPC (hero + 2)");
                let (_, term) = screen(&app, 120, 34); // 9-row band
                if let Some(d) = &shots { dump(term.backend().buffer(), &format!("{d}/game_{name}_120x34.html")); }
            }
            for (w, h) in [(120u16, 40u16), (80, 24), (50, 15)] {
                let (text, term) = screen(&app, w, h);
                match w {
                    120 => assert!(text.contains("VITALS") && text.contains("SCENE") && text.contains(&hero) && text.contains(" inventory ") && text.contains(" skills "), "{name}: {text}"),
                    80 => assert!(!text.contains("VITALS") && text.contains("YOUR MOVE") && text.contains("/status"), "{name}"),
                    _ => assert!(text.contains("ENLARGE THE TERMINAL") && text.contains("need 60×20, have 50×15"), "{name}"),
                }
                if let Some(d) = &shots { dump(term.backend().buffer(), &format!("{d}/game_{name}_{w}x{h}.html")); }
            }
            if name == "jade" {
                let (text, _) = screen(&app, 120, 40);
                assert!(text.contains("Lin Yue") && text.contains("T0042") && text.contains("Elder Qing") && text.contains("DP 1,250") && text.contains("Spirit Stones"), "{text}");
                assert!(!text.contains("[T00"), "provenance tags must be stripped");
                assert!(!text.contains("●Protagonist") && !text.contains("●Lin Yue"), "hero listed as present");
                let (text, _) = screen(&app, 80, 24);
                assert!(text.contains("HP ▰▰▰▰▱ 4/5"), "{text}");
                // juice: health 4 -> 2, frame 300 ms into the 900 ms drain
                let old = app.hud.clone().unwrap();
                let mut new = old.clone();
                new.tracks[0].value = Some(2.0);
                let then = Instant::now().checked_sub(Duration::from_millis(300)).unwrap();
                app.juice.fire(&old, &new, then);
                app.hud = Some(new);
                assert!(app.juice.active());
                let (_, term) = screen(&app, 120, 40);
                let buf = term.backend().buffer();
                let ghost = buf.content().iter().any(|c| c.fg == Color::Rgb(0xf7, 0xf0, 0xe0));
                let red = buf.content().iter().any(|c| c.bg == Color::Rgb(0x5c, 0x1f, 0x1f));
                assert!(ghost && red, "ghost bar + red flash expected");
                if let Some(d) = &shots { dump(buf, &format!("{d}/game_juice_120x40.html")); }
            }
        }
        let _ = std::fs::remove_dir_all(root);
    }

    /// game-ui-v2 stage 4: theatre band + location strip + speaker chips + F2 + band dissolve.
    /// Synthetic STATE variants in a temp dir (never real saves); LB_SHOTS dumps HTML.
    #[test]
    fn theatre_play_screen() {
        let root = std::env::temp_dir().join(format!("lb-theatre-{}", std::process::id()));
        let shots = std::env::var("LB_SHOTS").ok();
        // (slug, genre, backdrop, position, scene, world_date, present)
        let variants = [
            ("tavern", "fantasy", "tavern", "The Gilded Stag, a smoky common room", "rain drums on the shutters", "3rd of Frostmonth, 22:10", "npc:nella-saye, npc:old-bram"),
            ("docks", "noir detective", "docks", "Pier 9, under the cranes", "a deal goes sour", "14 June 1947, dusk", "npc:hale, npc:doyle, npc:the-fixer"),
            ("watchtower", "tower climbing regression", "", "the old watchtower", "the bell has stopped", "day 4, morning", "npc:warden-ilse"),
            ("storm", "murim sect drama", "mountain_pass", "Cloudbreak Ridge", "a storm rolls over the pass", "7th moon, night", "npc:elder-qing, npc:wen-shu"),
            ("snow", "horror", "snowfield", "the frozen lake", "snow falls without a sound", "02:30 am", "npc:the-pale-child"),
            ("cave", "crime heist", "cave", "the old mine", "torches gutter", "midnight", "npc:knox, npc:vee"),
        ];
        let mut cfg = Config::default();
        cfg.anthropic_api_key.clear();
        for (slug, genre, backdrop, pos, scene, date, present) in variants {
            let g = root.join(slug);
            std::fs::create_dir_all(&g).unwrap();
            std::fs::write(g.join("STATE.md"), format!("| field | value |\n|---|---|\n| character_id | rian-voss |\n| last_turn | T0120 |\n| world_date | {date} [T0119] |\n| scene | {scene} |\n| position | {pos} [T0120] |\n| backdrop | {backdrop} |\n| present | {present} |\n| tracks | health=4/5, stress=2/5 |\n| dp | 310 |\n| open_decision | Talk, or walk away? |\n| life_state | alive |\n")).unwrap();
            std::fs::write(g.join("CAMPAIGN.md"), format!("| field | value |\n|---|---|\n| title | The {slug} test |\n| genre | {genre} |\n")).unwrap();
            std::fs::write(g.join("CHARACTER.md"), "| field | value |\n|---|---|\n| name | Rian Voss |\n| role | hunter |\n").unwrap();
            let world = hud::world_for(&g);
            let mut app = App::new(cfg.clone(), "Begin.".into(), Some(world), "▸  campaign".into(), Some(g.clone()));
            app.settings = None;
            app.transcript.push((true, "I ask who they are.".into()));
            app.transcript.push((false, "The room goes quiet. Somebody sets down a cup.\n\n**Hale:** “You were at the docks last night.”\n\nDOYLE — “Lots of people were.”\n\n[roll 2d6+1 = 9 — partial success]".into()));
            for _ in 0..5 { app.stage.as_mut().unwrap().tick(); }
            let want_bid = if backdrop.is_empty() { "watchtower" } else { backdrop };
            assert_eq!(app.stage.as_ref().unwrap().bid, Some(want_bid), "{slug}");
            let (text, term) = screen(&app, 128, 40);
            assert_eq!(app.stage_rows.get(), 14);
            assert!(text.contains("RIAN VOSS") && text.contains("◆ ") && text.contains("STORY") && text.contains("VITALS"), "{slug}: {text}");
            if let Some(d) = &shots { dump(term.backend().buffer(), &format!("{d}/theatre_{slug}_120x40.html")); }
            if slug == "tavern" {
                assert!(text.contains("ACTION FANTASY · The Gilded Stag") && text.contains("· rain"), "strip");
                app.poll_scene(true); // whole figures at every 2nd px on 14 rows: a 92-cell band fits all three
                let (text, _) = screen(&app, 128, 40);
                assert!(text.contains("NELLA SAYE") && text.contains("OLD BRAM"), "cast tags: stage::fit(92, 2) = 3");
                // lpc-ui.md §5: m swaps band + STORY for the scene view, esc goes back
                app.key(pointer::key(KeyCode::Char('m')));
                let (sv, _) = screen(&app, 128, 40);
                assert!(app.scene_on && !sv.contains("STORY") && sv.contains(" m  scene"), "scene view: {sv}");
                assert!(sv.contains("RIAN VOSS") || sv.contains("The scene appears"), "scene view cast / note: {sv}");
                app.key(pointer::key(KeyCode::Esc));
                assert!(!app.scene_on && screen(&app, 128, 40).0.contains("STORY"), "esc closes the scene view");
                // §5 HD: the tags stay cells, the band goes out as one Sixel at the band's cell, then only what changed
                *app.hd.borrow_mut() = sixel::Layer::with(Some((10, 20)), 256);
                app.portrait = None; // the HERO portrait runs on the wall clock: t1 vs t2 below would race it
                let (hd_text, t1) = screen(&app, 128, 40);
                assert!(hd_text.contains("NELLA SAYE"), "HD keeps the tag cells");
                let (bytes, left) = app.hd.borrow_mut().flush();
                assert!(!left && bytes.starts_with("\x1b7\x1b[2;1H\x1bP") && bytes.contains("\"1;1;920;280"), "full band image at the band's cell");
                let img = sixel::tests::decode(&bytes[bytes.find("\x1bP").unwrap()..bytes.rfind("\x1b\\").unwrap() + 2]);
                assert_eq!((img[0].len(), img.len()), (920, 280));
                let buf = t1.backend().buffer();
                for y in 0..14u16 {
                    for x in 0..92u16 {
                        let tag = buf[(x, y + 1)].bg == Color::Rgb(0x0b, 0x0d, 0x1c) && !matches!(buf[(x, y + 1)].symbol(), "▀" | "▄");
                        assert_eq!(img[y as usize * 20 + 10][x as usize * 10 + 5].is_none(), tag, "hole <=> tag cell at {x},{y}");
                    }
                }
                if let Ok(dir) = std::env::var("SIXEL_PROOF_DIR") {
                    let flat: Vec<u8> = img.iter().flatten().flat_map(|p| { let (r, g, b) = p.unwrap_or((255, 0, 255)); [r, g, b] }).collect();
                    image::save_buffer(format!("{dir}/rs_play_band_hd.png"), &flat, 920, 280, image::ColorType::Rgb8).unwrap();
                }
                app.stage.as_mut().unwrap().tick(); // f = 6: an HD frame is due, the rain moved
                let (_, t2) = screen(&app, 128, 40);
                assert_eq!(t1.backend().buffer(), t2.backend().buffer(), "cells frozen under the image");
                let (bytes, left) = app.hd.borrow_mut().flush();
                assert!(!left && bytes.contains("\x1bP"), "changed rows re-sent");
                app.stage.as_mut().unwrap().tick(); // f = 7: not due (8 fps)
                screen(&app, 128, 40);
                assert_eq!(app.hd.borrow_mut().flush(), (String::new(), false));
                app.settings = Some(Settings::new(&app.cfg)); // Settings over the band: HD off, repaint once
                screen(&app, 128, 40);
                assert_eq!(app.hd.borrow_mut().flush(), (String::new(), true));
                app.settings = None;
                *app.hd.borrow_mut() = sixel::Layer::with(None, 256);
                // speaker chip: the name in its cast colour, the dash form too
                let buf = term.backend().buffer();
                assert!(buf.content().iter().any(|c| c.fg == hud::name_colour("Hale") && c.symbol() == "█"), "chip");
                let (_, term) = screen(&app, 80, 34);
                assert_eq!(app.stage_rows.get(), 10);
                if let Some(d) = &shots { dump(term.backend().buffer(), &format!("{d}/theatre_tavern_80x34.html")); }
                let (text, term) = screen(&app, 128, 30);
                assert!(app.stage_rows.get() == 0 && !text.contains("ACTION FANTASY ·"), "hidden below 34 rows");
                if let Some(d) = &shots { dump(term.backend().buffer(), &format!("{d}/theatre_hidden_120x30.html")); }
                app.stage_force = Some(app.stage_rows.get() == 0); // F2
                let (text, term) = screen(&app, 128, 30);
                assert!(app.stage_rows.get() == 10 && text.contains("ACTION FANTASY ·"), "F2 shows the band");
                if let Some(d) = &shots { dump(term.backend().buffer(), &format!("{d}/theatre_f2_120x30.html")); }
                app.stage_force = None;
                // scene change -> band + strip + STORY dissolve together, new backdrop already drawn
                let old = app.hud.clone().unwrap();
                let mut new = old.clone();
                new.position = "the harbour wall".into();
                new.backdrop = "docks".into();
                app.juice.fire(&old, &new, Instant::now().checked_sub(Duration::from_millis(200)).unwrap());
                app.hud = Some(new);
                app.sync_stage();
                assert_eq!(app.stage.as_ref().unwrap().bid, Some("docks"));
                crate::ui::hud::FROZEN_MS.with(|c| c.set(Some(200))); // 200 ms into the dissolve on any machine
                let (_, term) = screen(&app, 128, 40);
                crate::ui::hud::FROZEN_MS.with(|c| c.set(None));
                let buf = term.backend().buffer();
                let panel = app.theme.panel;
                let covered = |y: u16| (0..92u16).filter(|&x| buf[(x, y)].bg == panel && buf[(x, y)].symbol() == " ").count();
                assert!(covered(3) > 10 && covered(14) > 10, "band and STORY both dissolving");
                if let Some(d) = &shots { dump(buf, &format!("{d}/theatre_dissolve_120x40.html")); }
            }
        }
        let _ = std::fs::remove_dir_all(root);
    }

    /// (x, y) of the first cell of `s` in a frame.
    fn find(buf: &ratatui::buffer::Buffer, s: &str) -> (u16, u16) {
        for y in 0..buf.area.height {
            let row: Vec<&str> = (0..buf.area.width).map(|x| buf[(x, y)].symbol()).collect();
            let n = s.chars().count();
            if let Some(x) = (0..row.len().saturating_sub(n - 1)).find(|&x| row[x..x + n].concat() == s) { return (x as u16, y); }
        }
        panic!("{s:?} is not on the screen");
    }

    /// lpc-everywhere.md shots: LB_GAME_SAVE=<campaign copy> + LB_SHOTS=<dir>: the play screen (band, portrait, the
    /// last scene in STORY on load) and the scene view at 160x48 as JSON cells (rust-lpc-game.json / -sceneview.json).
    #[test]
    fn lpc_game_shots() {
        let (Ok(save), Ok(d)) = (std::env::var("LB_GAME_SAVE"), std::env::var("LB_SHOTS")) else { return };
        let dir = std::path::PathBuf::from(save);
        let _ = store::open_campaign(&dir); // as Load does: the app plays from game.db
        let mut cfg = Config::default();
        cfg.anthropic_api_key.clear();
        let mut app = App::new(cfg, "Begin.".into(), Some(hud::world_for(&dir)), "▸  campaign".into(), Some(dir));
        app.settings = None;
        app.poll_scene(true);
        assert!(app.transcript.first().is_some_and(|(you, t)| !you && t.starts_with("*Last time — T")), "the last scene on load");
        let (_, term) = screen(&app, 160, 48);
        std::fs::write(format!("{d}/rust-lpc-game.json"), hud::cells_json(term.backend().buffer())).unwrap();
        app.scene_on = true;
        let (_, term) = screen(&app, 160, 48);
        std::fs::write(format!("{d}/rust-lpc-sceneview.json"), hud::cells_json(term.backend().buffer())).unwrap();
    }

    /// mouse-support: every click target of the play screen, the wheel, the key bar at 120 / 80 / 60 cols,
    /// the hand over the band (cells + the hole it leaves in the HD image). LB_SHOTS dumps HTML.
    #[test]
    fn mouse_play_screen() {
        use pointer::tests::{click, moved, wheel, IntoMouse};
        let root = std::env::temp_dir().join(format!("lb-mouse-{}", std::process::id()));
        let g = root.join("tavern");
        std::fs::create_dir_all(&g).unwrap();
        std::fs::write(g.join("STATE.md"), "| field | value |\n|---|---|\n| character_id | rian-voss |\n| last_turn | T0120 |\n| world_date | 3rd of Frostmonth, 22:10 [T0119] |\n| scene | rain drums on the shutters |\n| position | The Gilded Stag, a smoky common room [T0120] |\n| backdrop | tavern |\n| present | npc:nella-saye, npc:old-bram |\n| tracks | health=4/5, stress=2/5 |\n| dp | 310 |\n| life_state | alive |\n").unwrap();
        std::fs::write(g.join("CAMPAIGN.md"), "| field | value |\n|---|---|\n| title | The mouse test |\n| genre | fantasy |\n").unwrap();
        std::fs::write(g.join("CHARACTER.md"), "| field | value |\n|---|---|\n| name | Rian Voss |\n| role | hunter |\n").unwrap();
        let mut cfg = Config::default();
        cfg.anthropic_api_key.clear();
        let mut app = App::new(cfg, "Begin.".into(), Some(hud::world_for(&g)), "▸  campaign".into(), Some(g.clone()));
        app.settings = None;
        app.poll_scene(true);
        for i in 0..60 { app.transcript.push((false, format!("Line {i} of the story."))); }
        let (text, term) = screen(&app, 120, 40);
        assert!(text.contains(" ctrl+c  back to title") && text.contains(" pgup   pgdn  scroll"), "full key bar at 120 cols");
        let buf = term.backend().buffer().clone();

        // the band: figures first (the hero = myself), then the place inside the curtains, never the curtain
        let cast: Vec<String> = ["Rian Voss", "Nella Saye", "Old Bram"].map(String::from).to_vec();
        let slots = stage::figure_slots(120 - hud::SIDEBAR_W as i32, 14, &cast, app.stage.as_ref().unwrap().kit_count());
        assert_eq!(slots[0].name, "Rian Voss", "whole figures at every 2nd px: the hero first");
        let at = |s: &stage::Slot| click(((s.x0 + s.x1) / 2) as u16, 1 + ((s.y0 + s.y1) / 2) as u16);
        assert!(app.mouse(at(&slots[0])).is_none());
        assert_eq!(app.input, "look at myself");
        let wide = stage::figure_slots(128 - hud::SIDEBAR_W as i32, 14, &cast, app.stage.as_ref().unwrap().kit_count());
        assert!(wide.len() >= slots.len() && wide[0].name == "Rian Voss");
        app.mouse(click(70, 6)); // right of the hero
        assert_eq!(app.input, "look around");
        app.input.clear();
        app.mouse(click(1, 6)); // the curtain
        app.mouse(click(50, 20)); // the story
        app.mouse(moved(40, 6).into_mouse()); // moving / pressing is not a click
        assert!(app.input.is_empty());

        // chips: the command + a space goes into YOUR MOVE
        let (x, y) = find(&buf, "/recall");
        app.mouse(click(x + 3, y));
        assert_eq!(app.input, "/recall ");
        app.mouse(click(x - 2, y)); // the gap between two chips
        assert_eq!(app.input, "/recall ");

        // key bar: a click is the key. f2 hides / shows the band, pgup / pgdn + the wheel scroll, ctrl+c leaves
        let bar = |app: &mut App, label: &str, w: u16, h: u16| { let (_, t) = screen(app, w, h); let (x, y) = find(t.backend().buffer(), label); app.mouse(click(x + 1, y)).unwrap_or_else(|| panic!("{label} is not a key")) };
        let k = bar(&mut app, " f2 ", 120, 40);
        assert_eq!(k.code, KeyCode::F(2));
        assert!(!app.key(k));
        screen(&app, 120, 40);
        assert_eq!(app.stage_rows.get(), 0, "f2 hid the band");
        app.key(k);
        screen(&app, 120, 40);
        assert_eq!(app.stage_rows.get(), 14);
        let k = bar(&mut app, " pgup ", 120, 40);
        app.key(k);
        assert_eq!(app.scroll_back, 5);
        app.mouse(wheel(50, 20, false));
        assert_eq!(app.scroll_back, 8, "wheel up = 3 lines back");
        app.mouse(wheel(5, 3, true)); // over the band: still the story
        let k = bar(&mut app, " pgdn ", 120, 40);
        app.key(k);
        assert_eq!(app.scroll_back, 0);
        for _ in 0..200 { app.mouse(wheel(50, 20, false)); }
        assert!(app.scroll_back == app.scroll_max.get() && app.scroll_back > 20, "the wheel stops at the first line");
        app.scroll_back = 0;
        let k = bar(&mut app, " enter ", 120, 40);
        assert_eq!(k.code, KeyCode::Enter);
        let k = bar(&mut app, " ctrl+c ", 120, 40);
        assert!(app.key(k), "ctrl+c leaves to the title");

        // 80 cols: the short bar, whole (HANDOFF: "Rust key bar truncates at 80 cols"); 60 cols: without `enter`
        let (text, term) = screen(&app, 80, 34);
        let last: String = (0..80).map(|x| term.backend().buffer()[(x, 33)].symbol()).collect();
        assert_eq!(last.trim_end(), " enter  send   pg↑   pg↓  scroll   f2  stage   ^s  settings   ^c  title");
        assert!(text.contains("YOUR MOVE"));
        let k = bar(&mut app, " ^c ", 80, 34);
        assert!(k.modifiers.contains(KeyModifiers::CONTROL) && k.code == KeyCode::Char('c'));
        let (_, term) = screen(&app, 60, 24);
        let last: String = (0..60).map(|x| term.backend().buffer()[(x, 23)].symbol()).collect();
        assert_eq!(last.trim_end(), " pg↑   pg↓  scroll   f2  stage   ^s  settings   ^c  title");

        // Settings from the bar; it takes the mouse while open; `esc cancel` in its border closes it
        let k = bar(&mut app, " ctrl+s ", 120, 40);
        app.key(k);
        assert!(app.settings.is_some());
        let (_, term) = screen(&app, 120, 40);
        app.mouse(at(&slots[0]));
        assert!(app.input == "/recall " && app.settings.is_some(), "the band is behind the window");
        let (x, y) = find(term.backend().buffer(), "esc cancel");
        let k = app.mouse(click(x + 4, y)).expect("esc cancel is a key");
        app.key(k);
        assert!(app.settings.is_none());

        // the hand: drawn over the figure it points at, pressed frame while held, gone when a key is typed
        let (hx, hy) = (((slots[0].x0 + slots[0].x1) / 2) as u16, 6u16);
        app.ptr.event(&moved(hx, hy));
        let (_, term) = screen(&app, 120, 40);
        let b2 = term.backend().buffer();
        let changed = (0..120u16).flat_map(|x| (0..40u16).map(move |y| (x, y))).filter(|&p| b2[p] != buf[p] && pointer::inside(Rect::new(hx, hy, pointer::W, pointer::H / 2), p.0, p.1)).count();
        assert!(changed >= 20, "{changed} hand cells drawn");
        assert_eq!((b2[(hx + 1, hy)].symbol(), b2[(hx + 1, hy)].fg), ("▀", Color::Rgb(11, 13, 28)));
        assert_eq!(b2[(hx, hy + 2)].fg, app.theme.accent);
        if let Ok(d) = std::env::var("LB_SHOTS") { dump(b2, &format!("{d}/mouse_play_120x40.html")); }
        app.ptr.event(&Event::Mouse(crossterm::event::MouseEvent { kind: crossterm::event::MouseEventKind::Down(crossterm::event::MouseButton::Left), column: hx, row: hy, modifiers: KeyModifiers::NONE }));
        let (_, term) = screen(&app, 120, 40);
        assert_ne!(term.backend().buffer()[(hx, hy)], b2[(hx, hy)], "pressed frame");
        if let Ok(d) = std::env::var("LB_SHOTS") { dump(term.backend().buffer(), &format!("{d}/mouse_play_pressed_120x40.html")); }
        app.ptr.event(&Event::Mouse(click(hx, hy)));
        app.ptr.flash = None; // the 120 ms pressed frame would end between the two HD frames on a slow run (14 rows)

        // HD band: the hand's cells are holes in the image; moving it re-sends only the rows it touched
        *app.hd.borrow_mut() = sixel::Layer::with(Some((10, 20)), 256);
        while app.stage.as_ref().unwrap().f % sixel::EVERY != 0 { app.stage.as_mut().unwrap().tick(); } // a due frame, then hold it
        screen(&app, 120, 40);
        let (bytes, _) = app.hd.borrow_mut().flush();
        let img = sixel::tests::decode(&bytes[bytes.find("\x1bP").unwrap()..bytes.rfind("\x1b\\").unwrap() + 2]);
        let px = |x: u16, y: u16| img[(y as usize - 1) * 20 + 10][x as usize * 10 + 5];
        assert!(px(hx, hy).is_none() && px(hx + 1, hy + 1).is_none() && px(hx + 9, hy).is_some() && px(hx, hy + 5).is_some(), "holes under the hand only");
        // same stage frame (no tick), so only the hand changed: the re-send covers the hand's cell rows, not the band
        app.ptr.event(&moved(hx + 20, hy));
        screen(&app, 120, 40);
        let (moved_bytes, left) = app.hd.borrow_mut().flush();
        let sent_rows: usize = moved_bytes.split("\x1bP").skip(1).map(|s| sixel::tests::decode(&format!("\x1bP{}", &s[..s.find("\x1b\\").unwrap() + 2])).len()).sum::<usize>() / 20;
        assert!(!left && (1..=(pointer::H / 2) as usize).contains(&sent_rows), "{sent_rows} of 13 band rows re-sent after a hand move");
        app.ptr.event(&Event::Key(pointer::key(KeyCode::Char('a'))));
        assert!(app.ptr.cells(Rect::new(0, 0, 120, 40)).is_empty(), "typing hides the hand");
        *app.hd.borrow_mut() = sixel::Layer::with(None, 256);
        assert!(!app.ptr.visible());
        // LB_MOUSE_SAVE=<campaign copy> + LB_SHOTS: the hand over the first NPC of a real save's band
        if let (Ok(save), Ok(d)) = (std::env::var("LB_MOUSE_SAVE"), std::env::var("LB_SHOTS")) {
            let dir = std::path::PathBuf::from(save);
            let mut cfg = Config::default();
            cfg.anthropic_api_key.clear();
            let mut app = App::new(cfg, "Begin.".into(), Some(hud::world_for(&dir)), "▸  campaign".into(), Some(dir));
            app.settings = None;
            app.poll_scene(true);
            app.transcript.push((false, "The lamps come on one by one.

**Nella:** “You're late. Again.”".into()));
            let h = app.hud.clone().unwrap();
            let cast: Vec<String> = std::iter::once(h.hero.clone()).chain(h.present.iter().cloned()).collect();
            let s = stage::figure_slots(120 - hud::SIDEBAR_W as i32, 14, &cast, app.stage.as_ref().unwrap().kit_count());
            app.ptr.event(&moved(((s[1].x0 + s[1].x1) / 2) as u16, 6));
            let (_, term) = screen(&app, 120, 40);
            dump(term.backend().buffer(), &format!("{d}/mouse_play_save_120x40.html"));
        }
        let _ = std::fs::remove_dir_all(root);
    }

    fn wait_art(app: &mut App) {
        for _ in 0..500 {
            let d = app.art.as_mut().unwrap();
            d.tick();
            if !d.busy() { return; }
            std::thread::sleep(Duration::from_millis(10));
        }
        panic!("the picture never loaded");
    }

    /// player-assets Phase 2: the 📌 chip / ctrl+o, pre-fill per context, import -> library + band, the place-bound
    /// backdrop (that place only), hero / npc figures, captions in the MEMORY block, remove, the forge's pending hero
    /// written on the first save, the pack reminder; parity A6 (equip notice) + A7 (no sheet yet).
    #[test]
    fn player_assets_play_screen() {
        use pointer::tests::click;
        let g = charview::tests::camp("assets", charview::tests::CHAR_NEW);
        let state = |pos: &str| format!("| field | value |\n|---|---|\n| character_id | rian-voss |\n| last_turn | T0010 |\n| world_date | day 3, 12:00 |\n| scene | the feast |\n| position | {pos} [T0010] |\n| present | npc:nella-saye |\n| dp | 9 |\n| equipped | main-hand=ink-dipped calipers; off-hand=; body=; head=; accessory= |\n");
        std::fs::write(g.join("STATE.md"), state("Castle Wolf, the great hall")).unwrap();
        let mut cfg = Config::default();
        cfg.anthropic_api_key.clear();
        let mut app = App::new(cfg, "Begin.".into(), Some("action_fantasy"), "▸  campaign".into(), Some(g.clone()));
        app.settings = None;
        app.poll_scene(true);
        let plain_hero = app.scene.hero.clone().unwrap();
        // the chip opens the dialog pre-filled with the current place
        let (text, term) = screen(&app, 120, 40);
        assert!(text.contains("📌"), "{text}");
        let (x, y) = find(term.backend().buffer(), "📌");
        app.mouse(click(x, y));
        let d = app.art.as_ref().expect("the pin opens the dialog");
        assert_eq!((d.tag(), d.target.v().as_str()), ("background", "Castle Wolf"));
        // a path (dropped as text), a caption, ⏎ -> the library, the band uses it at once
        app.art.as_mut().unwrap().paste_text(&assetui::tests::fixture("scene.png"));
        wait_art(&mut app);
        let (text, _) = screen(&app, 120, 40);
        assert!(text.contains("IMPORT ART") && text.contains("PREVIEW 384×192"), "{text}");
        app.key(pointer::key(KeyCode::Tab));
        app.key(pointer::key(KeyCode::Tab));
        app.key(pointer::key(KeyCode::Tab));
        for c in "wolf banner".chars() { app.key(pointer::key(KeyCode::Char(c))); }
        app.key(pointer::key(KeyCode::Enter));
        assert!(app.art.is_none() && app.notice == "📌 art saved · background · Castle Wolf", "{}", app.notice);
        let e = assetlib::find(&g, "background", "Castle Wolf").unwrap();
        assert_eq!((e.caption.as_str(), e.source.as_str()), ("wolf banner", "file"));
        app.poll_scene(true);
        // lpc-look.md: the picture is the place's framed painting (scene view, p), never the band behind LPC figures
        assert_eq!(app.picture.as_ref().map(|p| p.0.id.as_str()), Some("background-castle-wolf"));
        app.key(pointer::key(KeyCode::Char('m')));
        assert!(screen(&app, 120, 40).0.contains(" p: painting "), "the scene view offers the painting");
        app.key(pointer::key(KeyCode::Char('p')));
        let (sv, term) = screen(&app, 120, 40);
        assert!(app.sv_paint && sv.contains("◆ wolf banner  ·  p: back to the scene"), "{sv}");
        let gold = Color::Rgb(sceneview::FRAME[1].0, sceneview::FRAME[1].1, sceneview::FRAME[1].2);
        assert!(term.backend().buffer().content().iter().any(|c| c.fg == gold || c.bg == gold), "the gold frame");
        app.key(pointer::key(KeyCode::Char('p')));
        app.key(pointer::key(KeyCode::Esc));
        // GM knowledge: the caption of the place's art is in the MEMORY block
        let h = hud::Hud::load(&g);
        assert_eq!(memory::memory::assets_section(&g, &h), format!("{}\n- background castle-wolf: 'wolf banner'", memory::memory::assets_head()));
        let msg = memory::memory::for_turn_with(Some(&g), "I look up.", false, "");
        assert!(msg.contains("=== MEMORY") && msg.contains("- background castle-wolf: 'wolf banner'") && msg.ends_with("I look up."), "{msg}");
        // that place only: elsewhere no painting + no caption; back in Castle Wolf -> its painting again
        std::fs::write(g.join("STATE.md"), state("The Gilded Stag, a smoky common room")).unwrap();
        app.refresh_hud();
        app.poll_scene(true);
        assert!(app.picture.is_none());
        assert_eq!(memory::memory::assets_section(&g, &hud::Hud::load(&g)), "");
        std::fs::write(g.join("STATE.md"), state("Castle Wolf, the gate")).unwrap();
        app.refresh_hud();
        app.poll_scene(true);
        assert!(app.picture.is_some());
        if lpc::available() {
        // lpc-look.md: an NPC picture = LPC colours on that NPC (LOOK rows, no pixels, no ASSETS row)
        std::fs::write(g.join("NPCS.md"), "# NPCS\n## npc:nella-saye  [T0000]\nidentity: Nella Saye, 30, a scribe\nlook: grey eyes\n").unwrap();
        let mut d = assetui::ArtDlg::new(g.clone(), assetui::Ctx { tag: "npc", npc: "Nella Saye".into(), ..Default::default() });
        d.paste_text(&assetui::tests::fixture("figure_white.png"));
        app.art = Some(d);
        wait_art(&mut app);
        assert!(app.art.as_ref().unwrap().preview.is_none() && !app.art.as_ref().unwrap().rows.is_empty(), "rows, not pixels");
        app.key(pointer::key(KeyCode::Enter));
        assert_eq!(app.notice, "📌 saved as the LPC look of npc:nella-saye — /look adjusts it");
        let rows = lpc_look::rows_of(&lpc_look::load(Some(&g)), "npc:nella-saye").cloned().unwrap();
        app.poll_scene(true);
        let sp = &app.scene.figs.first().and_then(|f| f.lpc.clone()).expect("Nella is LPC").spec;
        let keys: Vec<String> = sp["parts"].as_array().unwrap().iter().filter_map(|p| p["color"].as_str().or(p["variant"].as_str()).map(String::from)).collect();
        assert!(rows.iter().all(|(_, r)| keys.contains(&r.color)), "{rows:?} on the band: {keys:?}");
        assert!(assetlib::find(&g, "npc", "nella saye").is_none() && !memory::memory::assets_section(&g, &hud::Hud::load(&g)).contains("npc"));
        // /look: cycle the hair, save; LOOK.md has the row and the band's hero wears it
        app.look_screen("/look", "/look"); // (submit() needs an engine; the test app has none)
        let Some(lookui::Screen::Look(ls)) = app.look.as_mut() else { panic!("/look opens the LOOK screen: {:?} {:?}", app.transcript.last(), app.input) };
        ls.sel = 1; // hair
        app.key(pointer::key(KeyCode::Right));
        let Some(lookui::Screen::Look(ls)) = app.look.as_ref() else { unreachable!() };
        let hair = lpc_look::selection(&ls.spec(), "hair").cloned().unwrap();
        assert!(screen(&app, 120, 40).0.contains("LOOK — saved per campaign"));
        app.key(pointer::key(KeyCode::Char('s')));
        assert!(app.look.is_none() && app.notice.starts_with("Look saved"), "{}", app.notice);
        let rows = lpc_look::rows_of(&lpc_look::load(Some(&g)), "hero").cloned().unwrap();
        assert_eq!(lpc_look::get(&rows, "hair").map(|r| r.item.as_str()), hair["item"].as_str());
        app.poll_scene(true);
        let sp = &app.scene.hero.as_ref().and_then(|f| f.lpc.clone()).unwrap().spec;
        assert_eq!(lpc_look::selection(sp, "hair").map(|s| s["item"].clone()), Some(hair["item"].clone()), "the band's hero wears it");
        assert!(plain_hero.lpc.as_ref().map(|l| &l.spec) != Some(sp));
        }
        // ctrl+o in the views pre-fills the selected item / the focused node
        app.key(pointer::key(KeyCode::Char('i')));
        app.key(pointer::ctrl('o'));
        assert_eq!(app.art.as_ref().map(|d| (d.tag(), d.target.v())), Some(("item", "ink-dipped calipers".to_string())));
        let (text, _) = screen(&app, 120, 40);
        assert!(text.contains("IMPORT ART") && text.contains("INVENTORY"), "the dialog over the view");
        app.key(pointer::key(KeyCode::Esc));
        assert!(app.art.is_none() && app.view.is_some(), "esc closes the dialog, the view stays");
        app.key(pointer::key(KeyCode::Char('k')));
        app.key(pointer::ctrl('o'));
        assert_eq!(app.art.as_ref().map(|d| (d.tag(), d.target.v())), Some(("skill", "sk:lore".to_string())));
        app.key(pointer::key(KeyCode::Esc));
        app.key(pointer::key(KeyCode::Esc));
        assert!(app.view.is_none());
        // remove from the same dialog: the band falls back
        app.key(pointer::ctrl('o'));
        assert!(app.art.as_ref().unwrap().existing.is_some());
        app.key(pointer::ctrl('d'));
        assert!(app.art.is_none() && app.notice.starts_with("📌 art removed"), "{}", app.notice);
        app.poll_scene(true);
        assert!(app.picture.is_none());
        // A6: an equip says what changed and that the GM hears it with the next move
        app.key(pointer::key(KeyCode::Char('i')));
        { let v = app.view.as_mut().unwrap(); v.sel = v.order().iter().position(|&i| v.sheet.items[i].item == "iron buckler").unwrap(); }
        for k in [KeyCode::Enter, KeyCode::Enter] { app.key(pointer::key(k)); }
        assert_eq!(app.notice, "off-hand: empty -> iron buckler · the GM hears it with your next move");
        // lpc-look.md: t in the bag = the wardrobe on the bag's items (esc: back to the bag)
        app.key(pointer::key(KeyCode::Char('t')));
        if lpc::available() {
            let (text, _) = screen(&app, 120, 40);
            assert!(matches!(app.look, Some(lookui::Screen::Ward(_))) && text.contains("BAG — try on") && text.contains("NOW"), "{text}");
            app.key(pointer::key(KeyCode::Esc));
            assert!(app.look.is_none() && app.view.is_some());
        }
        // A1 through the app: a running turn refuses the equip
        app.thinking = true;
        app.key(pointer::key(KeyCode::Char('u')));
        assert!(app.notice.starts_with("⚠ The GM is writing"), "{}", app.notice);
        app.thinking = false;
        app.key(pointer::key(KeyCode::Esc));
        // the pack reminder
        let games = std::env::temp_dir().join(format!("lb-assets-games-{}", std::process::id()));
        let wolf = games.join("wolf");
        std::fs::create_dir_all(&wolf).unwrap();
        for f in ["STATE.md", "CHARACTER.md", "CAMPAIGN.md"] { std::fs::copy(g.join(f), wolf.join(f)).unwrap(); }
        assert!(worldpack::snapshot(&wolf), "a start-of-game snapshot: /pack packs at once");
        let mut cfg = Config::default();
        cfg.anthropic_api_key.clear();
        cfg.games_dir = games.to_string_lossy().into_owned();
        let packer = App::new(cfg.clone(), "Begin.".into(), None, "▸".into(), None);
        let report = packer.run_pack();
        assert!(!report.contains("copyrighted"), "no imported art, no reminder: {report}");
        assetlib::import_picture(&wolf, &assetui::tests::fixture_pic(), "background", "Wolf Hall", "", "file").unwrap();
        let report = packer.run_pack();
        assert!(report.contains("World pack written") && report.ends_with(worldpack::ASSET_RIGHTS), "{report}");
        let _ = std::fs::remove_dir_all(&games);

        // A7: a campaign with no CHARACTER.md yet -> a notice, no view
        let bare = std::env::temp_dir().join(format!("lb-assets-bare-{}", std::process::id()));
        std::fs::create_dir_all(&bare).unwrap();
        std::fs::write(bare.join("STATE.md"), state("a road")).unwrap();
        let mut app2 = App::new(cfg.clone(), "Begin.".into(), Some("action_fantasy"), "▸".into(), Some(bare.clone()));
        app2.settings = None;
        app2.key(pointer::key(KeyCode::Char('i')));
        assert!(app2.view.is_none() && app2.notice == "⚠ No character sheet yet — the views open once the GM has saved the campaign.", "{}", app2.notice);
        // the forge's pending hero look is written to LOOK.md when the campaign folder first appears
        let look = vec![("hair".to_string(), lpc_look::Row { item: "hair_braid".into(), color: "-".into() })];
        let forge = assetui::Pending { look: look.clone() };
        let mut app3 = App::new(cfg, "Begin.".into(), Some("action_fantasy"), "▸".into(), None);
        app3.settings = None;
        app3.pending_art = Some(forge.clone());
        app3.refresh_hud();
        assert!(app3.pending_art.is_some(), "no folder yet: kept");
        app3.campaign = Some(bare.clone());
        app3.refresh_hud();
        assert!(app3.pending_art.is_none() && lpc_look::rows_of(&lpc_look::load(Some(&bare)), "hero") == Some(&look));
        assert!(assetlib::find(&bare, "hero", "").is_none(), "a hero picture is LOOK rows, never pixels");
        assert_eq!(app3.notice, "📌 your hero's look is saved with the campaign — /look adjusts it");
        let _ = std::fs::remove_dir_all(bare);
        let _ = std::fs::remove_dir_all(g);
    }

    /// Phase 1 wiring: w opens the WHY view (esc / w close), /why usage, /verify and /knows reports.
    #[test]
    fn phase1_why_verify_knows() {
        let g = charview::tests::camp("phase1", charview::tests::CHAR_NEW);
        let mut cfg = Config::default();
        cfg.anthropic_api_key.clear();
        let mut app = App::new(cfg, "Begin.".into(), Some("action_fantasy"), "▸  campaign".into(), Some(g.clone()));
        app.settings = None;
        app.key(pointer::key(KeyCode::Char('w')));
        assert!(app.why.is_some(), "w on an empty YOUR MOVE opens the why view");
        let (text, _) = screen(&app, 100, 30);
        assert!(text.contains("WHY DID THE GM SAY THAT?") && !text.contains("YOUR MOVE"), "{text}");
        app.key(pointer::key(KeyCode::Esc));
        assert!(app.why.is_none());
        app.key(pointer::key(KeyCode::Char('w')));
        app.key(pointer::key(KeyCode::Char('w')));
        assert!(app.why.is_none(), "w closes it too");
        app.input = "go west".into();
        app.key(pointer::key(KeyCode::Char('w')));
        assert!(app.why.is_none() && app.input == "go westw", "a typed w is text");
        assert!(app.run_ooc("/verify").starts_with("[verify ") && app.run_ooc("/verify").contains("✓ no dice ledger yet"));
        assert!(app.run_ooc("/knows").contains("Usage: /knows <npc name>"));
        assert!(app.run_ooc("/knows nobody-here").contains("No one called \"nobody-here\""));
        crate::core::store::close_under(&g);
    }

    /// inventory-and-skill-tree: i / k / chips open the views, esc back, the sidebar's in-hand line, an equip
    /// queues one combined line in front of the next message (never in the story), errors are notices.
    #[test]
    fn inventory_and_skill_tree_views() {
        use pointer::tests::click;
        let g = charview::tests::camp("app", charview::tests::CHAR_NEW);
        let mut cfg = Config::default();
        cfg.anthropic_api_key.clear();
        let mut app = App::new(cfg, "Begin.".into(), Some("action_fantasy"), "▸  campaign".into(), Some(g.clone()));
        app.settings = None;
        let (text, term) = screen(&app, 120, 40);
        assert!(text.contains("◈ in hand ink-dipped calipers"), "{text}");   // the 36-col sidebar fits it whole
        // chips open the views
        let (x, y) = find(term.backend().buffer(), " skills ");
        app.mouse(click(x + 2, y));
        assert_eq!(app.view.as_ref().map(|v| v.kind), Some(charview::Kind::Skills));
        let (text, _) = screen(&app, 120, 40);
        assert!(text.contains("SKILL TREE") && !text.contains("YOUR MOVE"), "full screen");
        app.key(pointer::key(KeyCode::Esc));
        assert!(app.view.is_none());
        let (text, _) = screen(&app, 80, 30);
        assert!(text.contains("YOUR MOVE") && text.contains(" inventory "), "back on the play screen");
        // a typed i is text; on an empty YOUR MOVE it opens the inventory
        app.input = "look".into();
        app.key(pointer::key(KeyCode::Char('i')));
        assert!(app.view.is_none() && app.input == "looki");
        app.input.clear();
        app.key(pointer::key(KeyCode::Char('i')));
        assert_eq!(app.view.as_ref().map(|v| v.kind), Some(charview::Kind::Inventory));
        // equip the buckler (down, down, enter = off-hand, enter), then the greatsword in main-hand
        { let v = app.view.as_mut().unwrap(); v.sel = v.order().iter().position(|&i| v.sheet.items[i].item == "iron buckler").unwrap(); }
        for k in [KeyCode::Enter, KeyCode::Enter] { app.key(pointer::key(k)); }
        assert_eq!(app.app_lines.len(), 1);
        { let v = app.view.as_mut().unwrap(); v.sel = v.order().iter().position(|&i| v.sheet.items[i].item == "greatsword").unwrap(); }
        app.key(pointer::key(KeyCode::Enter));
        let v = app.view.as_ref().unwrap();
        assert_eq!(v.sheet.items[v.order()[v.sel]].item, "greatsword");
        app.key(pointer::key(KeyCode::Enter));
        assert_eq!(app.app_lines.len(), 2);
        // an error is a notice, shown in the view
        let rope = { let v = app.view.as_ref().unwrap(); v.order().iter().position(|&i| v.sheet.items[i].item == "rope").unwrap() };
        app.view.as_mut().unwrap().sel = rope;
        app.key(pointer::key(KeyCode::Char('u')));
        assert_eq!(app.notice, "⚠ already in pack: rope");
        let (text, _) = screen(&app, 120, 40);
        assert!(text.contains("⚠ already in pack: rope"), "{text}");
        // esc back: the queue survives, the sidebar shows the new hand
        app.key(pointer::key(KeyCode::Esc));
        assert!(app.view.is_none() && app.app_lines.len() == 2);
        let (text, _) = screen(&app, 120, 40);
        assert!(text.contains("◈ in hand greatsword"), "{text}");
        // the next message carries ONE combined line in front; the transcript only the player's words
        app.transcript.push((true, "I raise my guard.".into()));
        let sent = app.outgoing("I raise my guard.".into());
        assert_eq!(sent, "[app: equipment changed outside the story — off-hand: empty -> iron buckler; main-hand: ink-dipped calipers -> greatsword]\nI raise my guard.");
        assert!(app.app_lines.is_empty() && app.outgoing("again".into()) == "again", "cleared after sending");
        let (text, _) = screen(&app, 120, 40);
        assert!(!text.contains("[app:"), "never in the story");
        let _ = std::fs::remove_dir_all(g);
    }
}
