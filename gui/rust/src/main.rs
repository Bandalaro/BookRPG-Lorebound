//! Lorebound native desktop GUI (wxDragon / wxWidgets 3.3.4). Layout = gui/ui/main.xrc, colours = gui/ui/skin.json,
//! docking = wxAUI. The engine (rust/src, unchanged, via the lorebound-core crate) runs on a worker thread and talks to
//! the UI through one channel polled by a 40 ms timer (the TUI's pattern).
//! Phase 3: the hero views (tuiview.rs: the TUI's own inventory, skill tree + grimoire, look + wardrobe, journal + why
//! screens, hosted and painted cell by cell), Settings and Import picture (dialogs.rs), the move bar routed as the TUI
//! routes it (commands.rs: slash commands, views, code commands, else a GM turn), the end-test steps (script.rs),
//! the app line queue (equip / buy lines go before the next move, as the TUI's equip queue), the title extended to
//! cover the pane. gui/ui is embedded (include_str! / include_bytes!): the XRC + icons load from wx's memory FS.
//! Twin: gui/python/lorebound_gui/app.py. Keep the two in step: same panes, captions, sizes, props, story runs, status.
//!
//! lorebound-gui [--fake] [--games DIR] [--open SLUG] [--move TEXT] [--world ID] [--ng "k=v;..."] [--still]
//!               [--no-launcher] [--launcher-shot ask|download]
//!               [--view inventory|skills|grimoire|look|wardrobe|journal|why|settings|import]
//!               [--script FILE --out DIR [--turn-timeout S]]   (script.rs; tests/live/gui_run.py --gui rs)
//! The launcher popup (update check) shows first unless --no-launcher, --fake, --still or --script; --launcher-shot
//! freezes it.
#![windows_subsystem = "windows"]

mod chat;
mod dialogs;
mod fake;
mod launcher;
mod newgame;
mod story;
mod title;
mod cells;
mod commands;
mod script;
mod tuihost;
mod tuiview;

use lorebound_core::ai::suggest;
use lorebound_core::art::lpc_words;
use lorebound_core::art::pixel_scene::Px;
use lorebound_core::core::config::Config;
use lorebound_core::core::engine::{self, Engine, Ev};
use lorebound_core::core::{saves, store};
use lorebound_core::games::diceledger;
use lorebound_core::items::charsheet::{self, Sheet, SLOTS};
use lorebound_core::pack::export;
use lorebound_core::ui::hud::{self, Hud};
use lorebound_core::ui::screens::{brief_text, NewGameResult};
use lorebound_core::ui::{feedbackfx, screens, stage, theme::Theme};
use lorebound_core::art::loaderart;
use lorebound_core::world::needs;
use serde_json::Value;
use std::cell::{Cell, RefCell};
use std::collections::{HashMap, VecDeque};
use std::ffi::CString;
use std::path::{Path, PathBuf};
use std::rc::Rc;
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering::SeqCst};
use std::time::Instant;
use std::sync::mpsc::{channel, Receiver, SendError, Sender};
use std::sync::{Arc, Mutex};
use wxdragon::event::WindowEventData;
use wxdragon::keycode::*;
use wxdragon::prelude::*;
use wxdragon::xrc::{WindowXrcMethods, XmlResource};

const OPENING: &str = "Resume the campaign saved in games/{}/ — load it (resume P8) and continue from its last committed turn.";
const WRITING: &str = "● the GM is writing…";

pub type Rows = Vec<Vec<Option<(u8, u8, u8)>>>;

// ------------------------------------------------------------------ gui/ui, embedded (the exe needs no gui/ui on disk)
const MAIN_XRC: &[u8] = include_bytes!("../../ui/main.xrc");
const SKIN_JSON: &str = include_str!("../../ui/skin.json");
pub const FONT5X7: &str = include_str!("../../ui/font5x7.json");
const FAKE_GM: &str = include_str!("../../ui/fake_gm.json");
pub const LAUNCHER_PNG: &[u8] = include_bytes!("../../ui/launcher.png");
const ICONS: [(&str, &[u8]); 6] = [("bag", include_bytes!("../../ui/icons/bag.png")), ("book", include_bytes!("../../ui/icons/book.png")),
    ("map", include_bytes!("../../ui/icons/map.png")), ("quill", include_bytes!("../../ui/icons/quill.png")),
    ("scroll", include_bytes!("../../ui/icons/scroll.png")), ("sword", include_bytes!("../../ui/icons/sword.png"))];
/// centre panes shown alone; "play" = the rest
const CENTRE: [&str; 3] = ["title", "newgame", "tui"];

// ------------------------------------------------------------------ skin.cpp (the wx calls wxDragon does not wrap)
extern "C" {
    fn lb_aui_colour(frame: *mut std::ffi::c_void, name: *const std::ffi::c_char, rgb: u32) -> i32;
    fn lb_aui_metric(frame: *mut std::ffi::c_void, name: *const std::ffi::c_char, v: i32) -> i32;
    fn lb_pg_colour(grid: *mut std::ffi::c_void, name: *const std::ffi::c_char, rgb: u32) -> i32;
    fn lb_memfs_add(name: *const std::ffi::c_char, data: *const std::ffi::c_void, len: usize) -> i32;
    pub(crate) fn lb_aui_caption(frame: *mut std::ffi::c_void, name: *const std::ffi::c_char, caption: *const std::ffi::c_char) -> i32;
    fn lb_wants_chars(win: *mut std::ffi::c_void) -> i32;
    fn lb_show_na(frame: *mut std::ffi::c_void) -> i32;
    pub(crate) fn lb_frame_icons(frame: *mut std::ffi::c_void) -> i32;
    fn lb_fit_screen(frame: *mut std::ffi::c_void) -> i32;
}
pub(crate) fn raw(w: &impl WxWidget) -> *mut std::ffi::c_void { w.handle_ptr() as *mut std::ffi::c_void }
pub(crate) fn cs(s: &str) -> CString { CString::new(s).unwrap() }

pub struct Skin(Value);
impl Skin {
    /// A palette name or a "#rrggbb".
    fn rgb(&self, v: &str) -> u32 {
        let h = self.0["palette"][v].as_str().unwrap_or(v).trim_start_matches('#');
        u32::from_str_radix(h, 16).unwrap_or(0xff00ff)
    }
    fn colour(&self, v: &str) -> Colour {
        let c = self.rgb(v);
        Colour::new((c >> 16) as u8, (c >> 8) as u8, c as u8, 255)
    }
    fn get(&self, group: &str, k: &str) -> String { self.0[group][k].as_str().unwrap_or("").to_string() }
}

fn turn_label(last_turn: &str) -> String {
    let d: String = last_turn.chars().filter(|c| c.is_ascii_digit()).collect();
    d.parse::<u64>().map(|n| format!("T{n:04}")).unwrap_or_default()
}

/// A repo path next to the exe (assets/lpc): walk up from the exe (target-gnu/release -> gui/rust -> repo).
fn find_up(rel: &str) -> Option<PathBuf> {
    let exe = std::env::current_exe().ok()?;
    exe.ancestors().map(|a| a.join(rel)).find(|p| p.exists())
}

// ------------------------------------------------------------------ worker-side reads (no wx here)
/// The scene strip's inputs (the TUI's pick_stage): the Stage of the hero's real place (else the backdrop the HUD names,
/// else the world's), its cast [hero, *present], time of day, weather.
pub struct SceneV { stage: stage::Stage, cast: Vec<String>, tod: Option<&'static str>, wx: Option<&'static str> }

pub struct View { hud: Hud, sheet: Sheet, frames: Vec<Rows>, role: String, scene: Option<SceneV> }

/// Character art is LPC only (owner rule): a kit figure (no LPC figure) becomes the world's LPC stand-in hero.
fn lpc_only(f: Arc<stage::Fig>, world: &str) -> Arc<stage::Fig> {
    if f.lpc.is_some() { return f; }
    lpc_words::world_hero(Some(world), "walk").map_or(f, |l| Arc::new(stage::Fig { px: l.stand.clone(), lpc: Some(l) }))
}

/// The hero's LPC figure as it acts (its scene row); a kit figure is swapped for the world's LPC hero, walking.
/// Twin: python hero_frames.
fn hero_frames(world: &str, r: &stage::Resolved) -> Vec<Rows> {
    match r.hero.as_ref().and_then(|f| f.lpc.clone()).or_else(|| lpc_words::world_hero(Some(world), "walk")) {
        Some(l) => (*lpc_words::action(&l)).clone(),
        None => vec![],
    }
}

fn scene_view(dir: &Path, h: &Hud, r: &stage::Resolved) -> Option<SceneV> {
    let world = hud::world_for(dir);
    let bid = if r.place.is_some() { None } else { stage::backdrop_for(h) };
    let mut s = match &r.place { Some(p) => Some(stage::Stage::place(Some(world), p)), None => stage::Stage::new(Some(world), bid) }?;
    s.set_cast(r.figs.iter().cloned().map(|f| lpc_only(f, world)).collect(), r.hero.clone().map(|f| lpc_only(f, world)));
    Some(SceneV { stage: s, cast: std::iter::once(h.hero.clone()).chain(h.present.iter().cloned()).collect(),
                  tod: stage::time_of_day(&h.world_date), wx: stage::weather(h) })
}

/// The hero's role for the Hero grid: CHARACTER.md role / class / archetype / profession (Hud.info falls back to
/// life_state, a status, which the HUD line may show but a "Role" row must not). Twin: python role.
fn role(dir: &Path) -> String {
    let ch = lorebound_core::md_fields(&dir.join("CHARACTER.md"));
    ["role", "class", "archetype", "profession"].iter().find_map(|k| {
        ch.iter().find(|(a, _)| a.eq_ignore_ascii_case(k)).map(|(_, v)| hud::strip_tags(v).trim().to_string()).filter(|v| !v.is_empty())
    }).unwrap_or_default()
}

/// The last scene for the story pane (export SKIP drops the bookkeeping sections). Twin: python recap.
fn recap(dir: &Path) -> String {
    export::last_scene(dir, 4000).trim().to_string()
}

fn read_view(dir: &Path) -> View {
    let hud = Hud::load(dir);
    let r = stage::resolve(dir, &hud, Some(hud::world_for(dir)), &stage::FigCache::default());
    View { frames: hero_frames(hud::world_for(dir), &r), scene: scene_view(dir, &hud, &r), sheet: charsheet::parse(dir), role: role(dir), hud }
}

/// The hero pane's property grid: (category, [(label, value)]). Same rows as python props().
fn props(h: &Hud, sheet: &Sheet, role: &str) -> Vec<(&'static str, Vec<(String, String)>)> {
    let tracks = h.tracks.iter().map(|t| (t.name.clone(), match (t.value, t.max) {
        (Some(v), Some(m)) => format!("{}/{}", hud::fmt_num(v), hud::fmt_num(m)),
        (Some(v), None) => hud::fmt_num(v),
        _ => t.raw.clone(),
    })).collect();
    vec![
        ("Hero", vec![("Name".into(), h.hero.clone()), ("Role".into(), role.to_string()), ("Turn".into(), turn_label(&h.last_turn)),
                      ("Place".into(), h.position.clone()), ("Date".into(), h.world_date.clone()), ("Scene".into(), h.scene.clone())]),
        ("Tracks", tracks),
        ("Resources", sheet.resources.iter().map(|r| (r.name.clone(), r.amount.clone())).collect()),
        ("Equipped", SLOTS.iter().filter_map(|s| sheet.equipped.get(*s).filter(|v| !v.is_empty()).map(|v| (s.to_string(), v.clone()))).collect()),
        ("Inventory", sheet.items.iter().map(|it| (it.item.clone(), format!("x{}", it.qty))).collect()),
    ]
}

/// fair-dice-ledger.md, New Game (the TUI's commit_dice): the dice commitment once CAMPAIGN.md is LOCKED, and
/// power::stamp. An unlocked campaign waits (the first logged roll starts it). Twin: python commit_dice.
fn commit_dice(c: &Path) {
    let text = store::read_to_string(&c.join("CAMPAIGN.md")).unwrap_or_default();
    let locked = lorebound_core::fields_of(&text).into_iter().find(|(k, _)| k.to_lowercase() == "locked")
        .is_some_and(|(_, v)| v.trim_matches(|ch: char| "*` ".contains(ch)).to_lowercase().starts_with("true"));
    if locked {
        let _ = diceledger::start(c, diceledger::seed_of(c));
        lorebound_core::power::power::stamp(c);
    }
}

/// Every frame cut to the union box of opaque pixels (+1 px), rows padded to the box. Twin: python crop_frames.
pub fn crop_frames(frames: &[Rows]) -> (Vec<Rows>, usize, usize) {
    let (mut x0, mut x1, mut y0, mut y1) = (usize::MAX, 0, usize::MAX, 0);
    for f in frames {
        for (y, row) in f.iter().enumerate() {
            for (x, p) in row.iter().enumerate() {
                if p.is_some() { x0 = x0.min(x); x1 = x1.max(x); y0 = y0.min(y); y1 = y1.max(y); }
            }
        }
    }
    if x0 == usize::MAX { return (vec![], 0, 0); }
    let (x0, x1, y0, y1) = (x0.saturating_sub(1), x1 + 2, y0.saturating_sub(1), y1 + 2);
    let out = frames.iter().map(|f| (y0..y1).map(|y| {
        (x0..x1).map(|x| f.get(y).and_then(|r| r.get(x)).copied().flatten()).collect()
    }).collect()).collect();
    (out, x1 - x0, y1 - y0)
}

pub enum Msg { Opened(PathBuf, String, View), Begin, Ev(Ev), Error(String), View(View), Campaign(PathBuf), Rolled(&'static str, Result<String, String>),
               Cmd(commands::Cmd), Done,
               /// a turn's own message with its token (esc drops a cancelled turn's: python's (kind, payload, tok))
               T(u64, Box<Msg>) }

/// The workers' channel to the window, counted: a script's "queue empty" (python q.empty(); mpsc has no is_empty).
#[derive(Clone)]
pub struct Tx(Sender<Msg>, Arc<AtomicUsize>);
impl Tx {
    pub fn send(&self, m: Msg) -> Result<(), SendError<Msg>> { self.1.fetch_add(1, SeqCst); self.0.send(m) }
    pub fn queued(&self) -> usize { self.1.load(SeqCst) }
}

/// GM turns run: a script tells a GM turn from a code command by it (python script.py counts RPGEngine.send).
static SENDS: AtomicUsize = AtomicUsize::new(0);

// ------------------------------------------------------------------ the window
pub struct Ui {
    skin: Skin,
    frame: Frame,
    aui: AuiManager,
    saves_list: ListCtrl,
    /// the story pane: a chat window (chat.rs: the player's bubbles right, the GM's left)
    story: Rc<chat::Chat>,
    art: Panel,
    hero: Panel,
    name: StaticText,
    info: StaticText,
    vitals: Panel,
    input: TextCtrl,
    grid: PropertyGrid,
    title_art: Panel,
    scene_art: Panel,
    pub ng: newgame::Ng,
    pub tui: Panel,
    /// the status bar's first field (wx gives no getter here): a script's "not opened · <status>"
    status0: RefCell<String>,
    /// paint_rows: (key, frame, zoom) -> bitmap; panel -> (zoom, x off, y off) of its last paint
    cache: RefCell<HashMap<(String, usize, usize), Bitmap>>,
    geo: RefCell<HashMap<usize, (i64, i64, i64)>>,
    /// feedback-fx.md: the TUI's #ffx box over the story's top centre (a child of the story); a click skips it
    ffx_pane: Panel,
}

pub struct State {
    pub cfg: RefCell<Config>,
    pub fake: Option<Arc<fake::FakeGm>>,
    engine: Arc<Mutex<Option<Engine>>>,
    pub tx: Tx,
    pub busy: Cell<bool>,
    pub still: bool,
    pub game_dir: RefCell<Option<PathBuf>>,
    saves: RefCell<Vec<String>>,
    gm_buf: RefCell<String>,
    gm_mark: Cell<usize>,
    gm_start: Cell<i64>,
    /// This move's earlier GM messages (ds-gui-1218: a needs collapse chained /sleep + a forced-sleep turn on the
    /// forge move; script mode logs the step's whole story). None = the move has not begun a turn yet. Twin: python.
    gm_prev: RefCell<Option<Vec<String>>>,
    pub frames: RefCell<(Vec<Rows>, usize, usize)>,
    pub tick: Cell<u64>,
    pending_move: RefCell<Option<String>>,
    pub ng: RefCell<newgame::NgState>,
    ng_begin: Cell<bool>,
    title_world: RefCell<String>,
    title_img: RefCell<Vec<Vec<Px>>>,
    title_t: Cell<u64>,
    title_sel: Cell<usize>,
    title_z: Cell<usize>,
    scene: RefCell<Option<SceneV>>,
    scene_seq: Cell<u64>,
    pub tui: RefCell<tuiview::Tv>,
    /// --tick: with --still, the hosted TUI screens' animation clock
    pub tick_arg: i64,
    /// the VITALS block: the last HUD read, its image, the running gauge effects (tuiview::vitals)
    vit_h: RefCell<Option<Hud>>,
    vit_img: RefCell<Option<Bitmap>>,
    juice: RefCell<Vec<tuiview::Fx>>,
    /// equip / buy lines for the GM, sent before the next move
    app_lines: RefCell<Vec<String>>,
    pending_view: RefCell<Option<String>>,
    games_arg: Option<String>,
    /// a turn's token (esc drops a cancelled turn's messages); the engine's cancel flag (kept where the engine is built:
    /// a running turn holds the engine's lock); the move a failed / cancelled turn puts back in the bar
    tok: Cell<u64>,
    cancel: Arc<Mutex<Option<Arc<AtomicBool>>>>,
    typed: RefCell<Option<String>>,
    turn_text: RefCell<Option<String>>,
    /// feedback FX: queued (effect, +N more); playing (effect, more, start, seed, last drawn tick); its bitmap
    ffx: RefCell<VecDeque<(feedbackfx::Fx, usize)>>,
    pub ffx_cur: RefCell<Option<(feedbackfx::Fx, usize, Instant, i64, i32)>>,
    ffx_bmp: RefCell<Option<Bitmap>>,
}

fn arg(args: &[String], k: &str) -> Option<String> {
    args.iter().position(|a| a == k).and_then(|i| args.get(i + 1)).cloned()
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    if args.iter().any(|a| a == "--hwcheck") {
        // the installer's "Your PC" page (installer/RPGDungeon.iss RunHwCheck), same contract as rpg-tui --hwcheck
        return lorebound_core::core::hw::hwcheck(args.iter().any(|a| a == "--json"));
    }
    if std::env::var_os("RPGTUI_ART").is_none() {
        if let Some(p) = find_up("assets/lpc/index.json") {
            std::env::set_var("RPGTUI_ART", p.parent().unwrap()); // the repo's LPC art (rust art_dir() looks next to the exe)
        }
    }
    engine::register_facts();
    let _ = wxdragon::main(move |_| {
        let shot = arg(&args, "--launcher-shot");
        if shot.is_some() || !["--no-launcher", "--fake", "--still", "--script"].iter().any(|f| args.iter().any(|a| a == f)) {
            launcher::show(shot, move || build(args));
        } else {
            build(args);
        }
    });
}

fn build(args: Vec<String>) {
    let skin = Skin(serde_json::from_str(SKIN_JSON).expect("skin.json"));
    let _ = set_appearance(Appearance::Dark); // wx 3.3: dark menus, title bar, scrollbars, common controls

    let mut cfg = Config::load();
    if let Some(g) = arg(&args, "--games") { cfg.games_dir = g; }
    let fake = args.iter().any(|a| a == "--fake").then(|| {
        let f = fake::FakeGm::start(serde_json::from_str(FAKE_GM).expect("fake_gm.json"));
        fake::configure(&mut cfg, &f.url);
        f
    });

    let xrc = XmlResource::get();
    xrc.init_all_handlers();
    let icons = ICONS.iter().map(|(n, b)| (format!("icons/{n}.png"), *b));
    for (name, data) in std::iter::once(("main.xrc".to_string(), MAIN_XRC)).chain(icons) { // embedded -> memory: (icons resolve beside it)
        unsafe { lb_memfs_add(cs(&name).as_ptr(), data.as_ptr() as *const _, data.len()) };
    }
    xrc.load_from_file("memory:main.xrc").expect("main.xrc");
    let frame = xrc.load_frame(None, "main_frame").expect("main_frame");
    unsafe { lb_frame_icons(raw(&frame)) }; // title bar + taskbar: the exe's icon (ui/app.rc)
    frame.set_background_color(skin.colour(&skin.get("controls", "frame_bg")));
    let shelf = xrc.load_panel(Some(&frame), "shelf_pane").expect("shelf_pane");
    let story_pane = xrc.load_panel(Some(&frame), "story_pane").expect("story_pane");
    let hero = xrc.load_panel(Some(&frame), "hero_pane").expect("hero_pane");
    let mv = xrc.load_panel(Some(&frame), "move_bar").expect("move_bar");
    let scene_pane = xrc.load_panel(Some(&frame), "scene_pane").expect("scene_pane");
    let title_pane = xrc.load_panel(Some(&frame), "title_pane").expect("title_pane");
    let ng_pane = xrc.load_panel(Some(&frame), "newgame_pane").expect("newgame_pane");
    let tui = Panel::builder(&frame).build();
    unsafe { lb_wants_chars(raw(&tui)) };
    let scene_art: Panel = scene_pane.find_child_by_xrc_name("scene_art").expect("scene_art");
    let title_art: Panel = title_pane.find_child_by_xrc_name("title_art").expect("title_art");
    let saves_list: ListCtrl = shelf.find_child_by_xrc_name("save_list").expect("save_list");
    let story_host: Panel = story_pane.find_child_by_xrc_name("story_host").expect("story_host");
    let story = chat::Chat::new(&story_host, &skin);
    fill(&story_host, &story.win);
    let art: Panel = hero.find_child_by_xrc_name("hero_art").expect("hero_art");
    let name: StaticText = hero.find_child_by_xrc_name("hero_name").expect("hero_name");
    let info: StaticText = hero.find_child_by_xrc_name("hero_info").expect("hero_info");
    let vitals: Panel = hero.find_child_by_xrc_name("hero_vitals").expect("hero_vitals");
    let holder: Panel = hero.find_child_by_xrc_name("hero_props").expect("hero_props");
    let grid = PropertyGrid::builder(&holder).with_style(PropertyGridStyle::Default | PropertyGridStyle::HideMargin).build();
    fill(&holder, &grid);
    let input: TextCtrl = mv.find_child_by_xrc_name("move_input").expect("move_input");
    let act: Button = mv.find_child_by_xrc_name("act_button").expect("act_button");
    let open_button: Button = shelf.find_child_by_xrc_name("open_button").expect("open_button");
    let move_label: StaticText = mv.find_child_by_xrc_name("move_label").expect("move_label");

    let aui = AuiManager::builder(&frame).build();
    let pane = |name: &str, cap: &str| AuiPaneInfo::new().with_name(name).with_caption(cap).close_button(false);
    aui.add_pane_with_info(&story_pane, pane("story", "Story").center_pane().caption_visible(true).pane_border(true));
    // layers: the scene strip (0) sits over the story only; shelf / hero (1) beside both; the move bar (2) spans all
    aui.add_pane_with_info(&scene_pane, pane("scene", "Scene").top().layer(0).best_size(800, 300).min_size(200, 90));
    aui.add_pane_with_info(&shelf, pane("shelf", "Saves").left().layer(1).best_size(300, 400).min_size(220, 100));
    aui.add_pane_with_info(&hero, pane("hero", "Hero").right().layer(1).best_size(330, 400).min_size(260, 100));
    aui.add_pane_with_info(&mv, pane("move", "Your Move").bottom().layer(2).best_size(600, 52).min_size(200, 52));
    aui.add_pane_with_info(&title_pane, pane("title", "Title").center_pane().caption_visible(false).hide());
    aui.add_pane_with_info(&ng_pane, pane("newgame", "New Game - the character forge").center_pane().caption_visible(true).pane_border(true).hide());
    aui.add_pane_with_info(&tui, pane("tui", "Inventory").center_pane().caption_visible(true).pane_border(true).hide());

    // ---- skin (skin.json; python: MainWindow.skin) ----
    for (k, v) in skin.0["aui_colours"].as_object().unwrap() {
        unsafe { lb_aui_colour(raw(&frame), cs(k).as_ptr(), skin.rgb(v.as_str().unwrap())) };
    }
    for (k, v) in skin.0["aui_metrics"].as_object().unwrap() {
        unsafe { lb_aui_metric(raw(&frame), cs(k).as_ptr(), v.as_i64().unwrap() as i32) };
    }
    for (k, v) in skin.0["propgrid"].as_object().unwrap() {
        unsafe { lb_pg_colour(raw(&grid), cs(k).as_ptr(), skin.rgb(v.as_str().unwrap())) };
    }
    let c = |k: &str| skin.colour(&skin.get("controls", k));
    for p in [&shelf, &hero, &mv, &story_pane, &scene_pane] { p.set_background_color(c("pane_bg")); }
    for (p, n) in [(&title_pane, "title_pane"), (&ng_pane, "newgame_pane")] {
        skin_xrc_with(&skin, p, n);
    }
    saves_list.set_background_color(c("list_bg"));
    saves_list.set_foreground_color(c("list_fg"));
    input.set_background_color(c("input_bg"));
    input.set_foreground_color(c("input_fg"));
    move_label.set_foreground_color(c("label_fg"));
    name.set_foreground_color(c("label_fg"));
    info.set_foreground_color(c("info_fg"));
    aui.update();

    let worlds = title::worlds();
    let title_world = arg(&args, "--world").filter(|w| worlds.contains(w)).unwrap_or_else(|| worlds[suggest::rand_below(worlds.len())].clone());
    let (tx, rx) = channel::<Msg>();
    let st = Rc::new(State {
        cfg: RefCell::new(cfg), fake, engine: Arc::new(Mutex::new(None)), tx: Tx(tx, Arc::default()), busy: Cell::new(false), still: args.iter().any(|a| a == "--still"),
        game_dir: RefCell::new(None), saves: RefCell::new(vec![]), gm_buf: RefCell::default(), gm_mark: Cell::new(0), gm_start: Cell::new(-1), gm_prev: RefCell::default(),
        frames: RefCell::new((vec![], 0, 0)), tick: Cell::new(0), pending_move: RefCell::new(arg(&args, "--move")),
        ng: RefCell::default(), ng_begin: Cell::new(false), title_world: RefCell::new(title_world), title_img: RefCell::default(),
        title_t: Cell::new(0), title_sel: Cell::new(0), title_z: Cell::new(1), scene: RefCell::new(None), scene_seq: Cell::new(0),
        tui: RefCell::default(), tick_arg: arg(&args, "--tick").and_then(|t| t.parse().ok()).unwrap_or(0),
        vit_h: RefCell::new(None), vit_img: RefCell::new(None), juice: RefCell::default(), app_lines: RefCell::default(), pending_view: RefCell::new(arg(&args, "--view")), games_arg: arg(&args, "--games"),
        tok: Cell::new(0), cancel: Arc::default(), typed: RefCell::default(), turn_text: RefCell::default(),
        ffx: RefCell::default(), ffx_cur: RefCell::default(), ffx_bmp: RefCell::default(),
    });
    let ffx_pane = Panel::builder(&story.win).with_size(Size::new(((feedbackfx::SW + 2) as usize * cells::CW) as i32, ((feedbackfx::SH / 2 + 4) as usize * cells::CH) as i32)).build();
    let ui = Rc::new(Ui { skin, frame: frame.clone(), aui: aui.clone(), saves_list: saves_list.clone(), story, art: art.clone(),
                          hero: hero.clone(), name, info, vitals: vitals.clone(), input: input.clone(), grid, title_art: title_art.clone(),
                          scene_art: scene_art.clone(), ng: newgame::Ng::new(&ng_pane), tui: tui.clone(), status0: RefCell::default(), cache: RefCell::default(), geo: RefCell::default(), ffx_pane: ffx_pane.clone() });
    ffx_pane.set_background_style(BackgroundStyle::Paint);
    ffx_pane.hide();
    { let (ui, st) = (ui.clone(), st.clone()); ffx_pane.on_paint(move |_| {
        let dc = AutoBufferedPaintDC::new(&ui.ffx_pane);
        if let Some(b) = st.ffx_bmp.borrow().as_ref() { dc.draw_bitmap(b, 0, 0, false); }
    }); }
    { let st = st.clone(); ffx_pane.on_mouse_left_down(move |_| skip_ffx(&st)); }
    { // any key skips the playing feedback FX and goes on (rpgtui Prompt.on_key); esc cancels a running turn
        let (ui, st) = (ui.clone(), st.clone());
        frame.on_char_hook(move |e| {
            skip_ffx(&st);
            let esc = matches!(&e, WindowEventData::Keyboard(k) if k.get_key_code() == Some(WXK_ESCAPE));
            if !(esc && cancel_turn(&ui, &st)) { e.skip(true); }
        });
    }
    newgame::bind(&ui, &st);
    tui.set_background_style(BackgroundStyle::Paint);
    vitals.set_background_style(BackgroundStyle::Paint);
    { let (ui, st) = (ui.clone(), st.clone()); vitals.on_paint(move |_| paint_vitals(&ui, &st)); }
    { let (ui, st) = (ui.clone(), st.clone()); vitals.on_size(move |e| { draw_vitals(&ui, &st); e.skip(true); }); }
    { let (ui, st) = (ui.clone(), st.clone()); tui.on_paint(move |_| tuiview::paint(&ui, &st)); }
    { let (ui, st) = (ui.clone(), st.clone()); tui.on_size(move |e| { tuiview::resize(&ui, &st); e.skip(true); }); }
    { let (ui, st) = (ui.clone(), st.clone()); tui.on_key_down(move |e| tuiview::on_key(&ui, &st, &e)); }

    // ---- events ----
    let id = |n: &str| XmlResource::get_xrc_id(n);
    {
        let (ui, st) = (ui.clone(), st.clone());
        let ids = (id("menu_open"), id("menu_refresh"), id("menu_quit"), id("view_shelf"), id("view_hero"), id("act"), id("menu_about"),
                   id("title_new"), id("menu_title"), id("view_fullscreen"));
        let ids2 = (id("menu_settings"), id("view_inventory"), id("view_skills"), id("view_look"), id("menu_import"), id("view_journal"), id("view_why"));
        frame.on_menu(move |e| {
            let i = e.get_id();
            if i == ids.0 { open_selected(&ui, &st) }
            else if i == ids.1 { refresh_shelf(&ui, &st) }
            else if i == ids.2 { ui.frame.close(false); }
            else if i == ids.3 { toggle(&ui, "shelf", ids.3) }
            else if i == ids.4 { toggle(&ui, "hero", ids.4) }
            else if i == ids.5 { submit(&ui, &st) }
            else if i == ids.6 {
                MessageDialog::builder(&ui.frame, "Lorebound desktop GUI (Rust, wxDragon)\nTwin of the Python GUI: same XRC layout, same engine.", "About Lorebound")
                    .with_style(MessageDialogStyle::OK | MessageDialogStyle::IconInformation).build().show_modal();
            }
            else if i == ids.7 { show_new(&ui, &st) }
            else if i == ids.8 { show_title(&ui, &st) }
            else if i == ids.9 { fullscreen(&ui, !ui.frame.is_full_screen(), true) }
            else if i == ids2.0 { settings(&ui, &st) }
            else if i == ids2.1 { open_tui(&ui, &st, "inventory") }
            else if i == ids2.2 { open_tui(&ui, &st, "skills") }
            else if i == ids2.3 { open_tui(&ui, &st, "look") }
            else if i == ids2.4 { import_here(&ui, &st) }
            else if i == ids2.5 { open_tui(&ui, &st, "journal") }
            else if i == ids2.6 { open_tui(&ui, &st, "why") }
        });
    }
    { let (ui, st) = (ui.clone(), st.clone()); open_button.on_click(move |_| open_selected(&ui, &st)); }
    { let (ui, st) = (ui.clone(), st.clone()); act.on_click(move |_| submit(&ui, &st)); }
    { let (ui, st) = (ui.clone(), st.clone()); input.on_enter_pressed(move |_| submit(&ui, &st)); }
    { let (ui, st) = (ui.clone(), st.clone()); saves_list.on_item_activated(move |_| open_selected(&ui, &st)); }
    art.set_background_style(BackgroundStyle::Paint);
    {
        let (ui, st) = (ui.clone(), st.clone());
        art.on_paint(move |_| {
            let fr = st.frames.borrow();
            let k = (st.tick.get() / 3) as usize % fr.0.len().max(1);
            paint_rows(&ui, &ui.art, &fr.0, fr.1, fr.2, "hero", k, "well", 0);
        });
    }
    { let a = art.clone(); art.on_size(move |e| { a.refresh(false, None); e.skip(true); }); }
    title_art.set_background_style(BackgroundStyle::Paint);
    {
        let (ui, st) = (ui.clone(), st.clone());
        title_art.on_paint(move |_| {
            let img = st.title_img.borrow();
            let (r, g, b) = title::letterbox(&img);
            let z = st.title_z.get();
            let key = format!("title-{}-{}-{}-{z}-{}", st.title_world.borrow(), st.title_t.get(), st.title_sel.get(), img.first().map_or(0, |r| r.len()));
            let frames = if img.is_empty() { vec![] } else { vec![img.clone()] };
            paint_rows(&ui, &ui.title_art, &frames, img.first().map_or(0, |r| r.len()), img.len(), &key, 0, &format!("#{r:02x}{g:02x}{b:02x}"), z);
        });
    }
    { let (ui, st) = (ui.clone(), st.clone()); title_art.on_size(move |e| { draw_title(&ui, &st); e.skip(true); }); } // a new size = a new zoom + cover
    {
        let (ui, st) = (ui.clone(), st.clone());
        title_art.on_key_down(move |e| if let WindowEventData::Keyboard(k) = &e { title_key(&ui, &st, k.get_key_code().unwrap_or(0), &e) });
    }
    {
        let (ui, st) = (ui.clone(), st.clone());
        title_art.on_mouse_motion(move |e| if let WindowEventData::MouseMotion(m) = &e { if let Some(p) = m.get_position() { title_mouse(&ui, &st, p.x, p.y, false) } });
    }
    {
        let (ui, st) = (ui.clone(), st.clone());
        title_art.on_mouse_left_down(move |e| if let WindowEventData::MouseButton(m) = &e { if let Some(p) = m.get_position() { title_mouse(&ui, &st, p.x, p.y, true) } });
    }
    scene_art.set_background_style(BackgroundStyle::Paint);
    { let (ui, st) = (ui.clone(), st.clone()); scene_art.on_paint(move |_| paint_scene(&ui, &st)); }
    { let a = scene_art.clone(); scene_art.on_size(move |e| { a.refresh(false, None); e.skip(true); }); }
    let poll = Timer::new(&frame);
    { let (ui, st) = (ui.clone(), st.clone()); poll.on_tick(move |_| on_poll(&ui, &st, &rx)); }
    poll.start(40, false);
    {
        let aui = aui.clone();
        // Stopped at close, as the launcher stops its own: a tick still queued when the frame is gone is dispatched to
        // the dead frame while the loop winds down (every close ended in 0xC0000005).
        let poll = RefCell::new(Some(poll));
        frame.on_close(move |e| {
            drop(poll.take());
            script::stop(); // a test run lets go of the window while wx is up
            aui.uninit();
            for err in store::export_all() { eprintln!("Lorebound: could not refresh the .md folder of {err}"); }
            store::close_all();
            e.skip(true);
        });
    }

    { let c = st.cfg.borrow(); status(&ui, &[Some("Ready"), None, Some(&format!("model: {}{}", if c.model.is_empty() { "?" } else { &c.model },
                                                       if st.fake.is_some() { " (offline fake)" } else { "" }))]); }
    refresh_shelf(&ui, &st);
    // the end tests: shown first, without the focus (a SetFocus before the window is shown makes it the foreground
    // window), then the steps play (python: script.Runner before the first view)
    let scripted = args.iter().any(|a| a == "--script");
    if scripted { script::start(&ui, &st, &args); }
    let (open, ng) = (arg(&args, "--open"), args.iter().position(|a| a == "--ng").map(|_| arg(&args, "--ng").unwrap_or_default()));
    if open.is_some() { set_view(&ui, "play") } else if ng.is_some() { show_new(&ui, &st) } else { show_title(&ui, &st) }
    if !scripted { frame.show(true); unsafe { lb_fit_screen(raw(&frame)) }; } // fits the work area, then centred // a script run placed its window (script::start: off-screen)
    if prefs()["fullscreen"].as_bool() == Some(true) { fullscreen(&ui, true, false); }
    if let Some(slug) = open {
        open_slug(&ui, &st, &slug);
    } else if let Some(spec) = ng.filter(|s| !s.is_empty()) {
        let spec: Vec<(String, String)> = spec.split(';').filter_map(|kv| kv.split_once('=')).map(|(k, v)| (k.to_string(), v.to_string())).collect();
        st.ng_begin.set(spec.iter().any(|(k, v)| k == "begin" && v == "1"));
        let rolls = newgame::apply(&ui, &st, &spec);
        for &k in &rolls { newgame::roll(&ui, &st, k); }
        if st.ng_begin.get() && rolls.is_empty() { newgame::begin(&ui, &st); }
    }
}

fn fill(holder: &Panel, w: &impl WxWidget) {
    let s = BoxSizer::builder(Orientation::Vertical).build();
    s.add(w, 1, SizerFlag::Expand, 0);
    holder.set_sizer(s, true);
}

pub fn status(ui: &Ui, fields: &[Option<&str>]) {
    for (i, t) in fields.iter().enumerate() {
        let Some(t) = t else { continue };
        ui.frame.set_status_text(t, i as i32);
        if i == 0 { *ui.status0.borrow_mut() = t.to_string(); }
    }
}

/// ~/.rpgtui/gui.json: the GUIs' own settings ({"fullscreen": bool}); config.json stays the TUI's. Twin: python PREFS.
fn prefs_path() -> PathBuf {
    lorebound_core::core::config::user_home().unwrap_or_else(|| PathBuf::from(".")).join(".rpgtui").join("gui.json")
}
fn prefs() -> Value {
    std::fs::read_to_string(prefs_path()).ok().and_then(|s| serde_json::from_str::<Value>(&s).ok()).filter(Value::is_object)
        .unwrap_or_else(|| serde_json::json!({}))
}

/// F11 / Alt+Enter (view_fullscreen): every pixel view re-zooms on its size event (integer, nearest).
fn fullscreen(ui: &Ui, on: bool, save: bool) {
    ui.frame.show_full_screen(on);
    if let Some(mb) = ui.frame.get_menu_bar() { mb.check_item(XmlResource::get_xrc_id("view_fullscreen"), on); }
    if save {
        let mut p = prefs();
        p["fullscreen"] = Value::Bool(on);
        let path = prefs_path();
        let _ = std::fs::create_dir_all(path.parent().unwrap()).and_then(|_| std::fs::write(&path, p.to_string()));
    }
}

fn toggle(ui: &Ui, pane: &str, item: i32) {
    let show = !ui.aui.is_pane_shown(pane);
    ui.aui.set_pane_shown(pane, show);
    ui.aui.update();
    if let Some(mb) = ui.frame.get_menu_bar() { mb.check_item(item, show); }
}

// ------------------------------------------------------------------ views: title | new game | play
fn set_view(ui: &Ui, name: &str) {
    for p in CENTRE.into_iter().chain(["scene", "story", "shelf", "hero", "move"]) {
        ui.aui.set_pane_shown(p, if name == "play" { !CENTRE.contains(&p) } else { p == name });
    }
    ui.aui.update();
    if let Some(mb) = ui.frame.get_menu_bar() {
        for item in ["view_shelf", "view_hero"] { mb.check_item(XmlResource::get_xrc_id(item), name == "play"); }
    }
}

pub fn show_title(ui: &Rc<Ui>, st: &Rc<State>) {
    st.title_t.set(0);
    draw_title(ui, st);
    set_view(ui, "title");
    ui.frame.set_title("Lorebound");
    crate::script::focus(&ui.title_art);
}

fn show_new(ui: &Rc<Ui>, st: &Rc<State>) {
    if st.busy.get() { return; }
    let w = st.title_world.borrow().clone();
    newgame::open(ui, st, &w);
    set_view(ui, "newgame");
}

pub fn show_play(ui: &Rc<Ui>, _st: &Rc<State>) { set_view(ui, "play"); }

fn settings(ui: &Rc<Ui>, st: &Rc<State>) { dialogs::settings(ui, st); }

/// Settings saved: the next engine (open / new game) runs on it; a running one keeps its own (the TUI restarts it
/// between turns only).
pub fn settings_saved(ui: &Ui, st: &State, mut cfg: Config) {
    if let Some(g) = &st.games_arg { cfg.games_dir = g.clone(); }
    status(ui, &[Some("Settings saved"), None, Some(&format!("model: {}", if cfg.model.is_empty() { "?" } else { &cfg.model }))]);
    *st.cfg.borrow_mut() = cfg;
    refresh_shelf(ui, st);
}

// ------------------------------------------------------------------ hero views (tuiview.rs)
/// rpgtui app view_ok: a view needs the campaign's character sheet; never mid-turn.
fn view_ok(ui: &Ui, st: &State) -> bool {
    if st.game_dir.borrow().as_ref().is_some_and(|g| store::is_file(&g.join("CHARACTER.md"))) { return true; }
    status(ui, &[Some("No character sheet yet \u{2014} the views open once the GM has saved the campaign.")]);
    false
}

/// kind: inventory | skills | grimoire | look | wardrobe | journal | why: the TUI screen in the centre pane.
pub fn open_tui(ui: &Rc<Ui>, st: &Rc<State>, kind: &str) {
    if view_ok(ui, st) && tuiview::open(ui, st, kind) {
        set_view(ui, "tui");
        crate::script::focus(&ui.tui);
    }
}

/// The import dialog for (tag, target); true = something was saved / removed (the views reload).
pub fn import_picture(ui: &Rc<Ui>, st: &Rc<State>, tag: &str, target: &str) -> bool {
    if !st.game_dir.borrow().as_ref().is_some_and(|g| store::is_file(&g.join("STATE.md"))) {
        status(ui, &[Some("No campaign folder yet \u{2014} import art once the GM has saved the campaign.")]);
        return false;
    }
    let ok = dialogs::import(ui, st, tag, target);
    if ok { reload_view(st); }
    ok
}

/// Hero > Import Picture (rpgtui app action_import_art): the place's background, else the scene.
fn import_here(ui: &Rc<Ui>, st: &Rc<State>) {
    let g = st.game_dir.borrow().clone().filter(|g| store::is_file(&g.join("STATE.md")));
    let (keys, scene) = g.map_or((vec![], String::new()), |g| { let h = Hud::load(&g); (lorebound_core::art::assetui::place_keys(&h), lorebound_core::art::assetui::scene_key(&h)) });
    let (tag, target) = match keys.last() { Some(k) => ("background", k.clone()), None if !scene.is_empty() => ("scene", scene), None => ("background", String::new()) };
    import_picture(ui, st, tag, &target);
}

pub fn queue_line(st: &State, line: String) {
    st.app_lines.borrow_mut().push(line);
    reload_view(st);
}

/// The hero pane, the band and the sheet again (an equip / a look / new art changes what they show).
pub fn reload_view(st: &State) {
    if let Some(g) = st.game_dir.borrow().clone() {
        let tx = st.tx.clone();
        std::thread::spawn(move || { let _ = tx.send(Msg::View(read_view(&g))); });
    }
}

/// --view: a view or dialog once the save is open (screenshots).
fn open_view(ui: &Rc<Ui>, st: &Rc<State>, v: &str) {
    match v {
        _ if tuiview::caption(v).is_some() => open_tui(ui, st, v),
        "settings" | "import" => { // from a one-shot timer, after this poll (python wx.CallAfter)
            let t = Timer::new(&ui.frame);
            let (u, s, v) = (ui.clone(), st.clone(), v.to_string());
            t.on_tick(move |_| if v == "settings" { settings(&u, &s) } else { import_here(&u, &s) });
            t.start(10, true);
            std::mem::forget(t);
        }
        _ => {}
    }
}

fn switch_world(ui: &Ui, st: &State, k: i64) {
    let ws = title::worlds();
    let i = ws.iter().position(|w| *w == *st.title_world.borrow()).unwrap_or(0) as i64;
    *st.title_world.borrow_mut() = ws[(i + k).rem_euclid(ws.len() as i64) as usize].clone();
    draw_title(ui, st);
}

fn draw_title(ui: &Ui, st: &State) {
    let c = ui.title_art.get_client_size();
    let (img, z) = title::scene(&st.title_world.borrow(), st.title_t.get(), st.title_sel.get(), c.width.max(0) as usize, c.height.max(0) as usize);
    *st.title_img.borrow_mut() = img;
    st.title_z.set(z);
    ui.title_art.refresh(false, None);
}

fn title_act(ui: &Rc<Ui>, st: &Rc<State>, act: &str) {
    match act {
        "new" => show_new(ui, st),
        "load" => set_view(ui, "play"),
        "settings" => settings(ui, st),
        "quit" => { ui.frame.close(false); }
        "prev" => switch_world(ui, st, -1),
        "next" => switch_world(ui, st, 1),
        _ => {}
    }
}

/// The TUI title's keys: up / down pick a chapter, enter opens it, left / right switch world.
fn title_key(ui: &Rc<Ui>, st: &Rc<State>, k: i32, e: &WindowEventData) {
    let n = title::MENU.len();
    match k {
        WXK_UP | WXK_DOWN => { st.title_sel.set((st.title_sel.get() + if k == WXK_DOWN { 1 } else { n - 1 }) % n); draw_title(ui, st); }
        WXK_LEFT | WXK_RIGHT => switch_world(ui, st, if k == WXK_RIGHT { 1 } else { -1 }),
        WXK_RETURN | WXK_NUMPAD_ENTER | WXK_SPACE => title_act(ui, st, title::MENU[st.title_sel.get()].0),
        _ => e.skip(true),
    }
}

/// Hover lights a menu item; a click opens it (or switches world on the < > arrows).
fn title_mouse(ui: &Rc<Ui>, st: &Rc<State>, x: i32, y: i32, click: bool) {
    let Some(&(z, ox, oy)) = ui.geo.borrow().get(&(raw(&ui.title_art) as usize)) else { return };
    let (w, h) = { let img = st.title_img.borrow(); (img.first().map_or(0, |r| r.len()) as i64, img.len() as i64) };
    if z == 0 || h == 0 { return; }
    let (ax, ay) = ((x as i64 - ox).div_euclid(z), (y as i64 - oy).div_euclid(z));
    let hit = title::layout(w, h, &st.title_world.borrow()).into_iter()
        .find(|&(_, x0, y0, x1, y1)| x0 <= ax && ax < x1 && y0 <= ay && ay < y1).map(|b| b.0);
    if let Some(i) = hit.and_then(|a| title::MENU.iter().position(|m| m.0 == a)) {
        if i != st.title_sel.get() { st.title_sel.set(i); draw_title(ui, st); }
    }
    ui.title_art.set_cursor(Cursor::from_stock(if hit.is_some() { StockCursor::Hand } else { StockCursor::Arrow }).as_ref());
    if let (true, Some(a)) = (click, hit) { title_act(ui, st, a); }
}

/// --ng: Begin once the scripted rolls are back.
pub fn ng_rolled(ui: &Rc<Ui>, st: &Rc<State>) {
    if st.ng_begin.get() && st.ng.borrow().busy.is_empty() {
        st.ng_begin.set(false);
        newgame::begin(ui, st);
    }
}

// ------------------------------------------------------------------ shelf
fn refresh_shelf(ui: &Ui, st: &State) {
    let found = saves::scan(&st.cfg.borrow().games_dir);
    let lc = &ui.saves_list;
    lc.delete_all_items();
    for (i, s) in found.iter().enumerate() {
        lc.insert_item(i as i64, &s.title, None);
        lc.set_item_text_by_column(i as i64, 1, &s.hero);
        lc.set_item_text_by_column(i as i64, 2, &format!("T{:04}", s.turns)); // python: turn_label(last_turn or "T0000")
    }
    if !found.is_empty() {
        lc.set_item_state(0, ListItemState::Selected, ListItemState::Selected);
    }
    *st.saves.borrow_mut() = found.into_iter().map(|s| s.slug).collect();
}

fn open_selected(ui: &Rc<Ui>, st: &Rc<State>) {
    let i = ui.saves_list.get_first_selected_item();
    let slug = st.saves.borrow().get(i.max(0) as usize).cloned();
    if let (true, Some(slug)) = (i >= 0, slug) { open_slug(ui, st, &slug); }
}

fn open_slug(ui: &Ui, st: &State, slug: &str) {
    if st.busy.get() { return; }
    st.busy.set(true);
    *st.turn_text.borrow_mut() = None;
    ui.input.enable(false);
    status(ui, &[Some(&format!("Opening {slug}…"))]);
    let tok = next_tok(st);
    let (cfg, tx, eng, fake, slug, cancel) = (st.cfg.borrow().clone(), st.tx.clone(), st.engine.clone(), st.fake.clone(), slug.to_string(), st.cancel.clone());
    std::thread::spawn(move || {
        let dir = PathBuf::from(&cfg.games_dir).join(&slug);
        if let Err(e) = store::open_campaign(&dir) {
            let _ = tx.send(Msg::Error(e.to_string()));
            let _ = tx.send(Msg::Done);
            return;
        }
        let _ = tx.send(Msg::Opened(dir.clone(), recap(&dir), read_view(&dir)));
        let mut e = match new_engine(cfg) {
            Ok(e) => e,
            Err(m) => { let _ = tx.send(Msg::Error(m)); let _ = tx.send(Msg::Done); return; }
        };
        e.loaded = Some(dir.clone());
        *cancel.lock().unwrap() = Some(e.cancel.clone());
        *eng.lock().unwrap() = Some(e);
        turn_worker(&eng, fake.as_deref(), &tx, Some(dir), &OPENING.replace("{}", &slug), false, tok);
    });
}

// ------------------------------------------------------------------ turns
/// The move bar: the "\u{203a} move" line, then the TUI's routing (commands.rs: commands / views / code, else a turn), which
/// ends in one Done. try_lock: the UI never waits on a worker. Twin: python submit.
fn submit(ui: &Rc<Ui>, st: &Rc<State>) {
    let text = ui.input.get_value().trim().to_string();
    if text.is_empty() || st.busy.get() || st.engine.try_lock().is_ok_and(|g| g.is_none()) { return; }
    ui.input.set_value("");
    ui.input.enable(false);
    st.busy.set(true);
    *st.typed.borrow_mut() = Some(text.clone()); // phase6-robustness.md: a failed turn puts this move back in the bar
    ui.story.add("you", vec![(text.clone(), "you", false, false, false)]);
    *st.gm_prev.borrow_mut() = None;
    commands::route(ui, st, &text);
}

/// The GM turn's current message (the text since its last mark, else the whole turn). Twin: python gm_msg.
fn gm_msg(st: &State) -> String {
    let b = st.gm_buf.borrow();
    let cur = b.get(st.gm_mark.get()..).unwrap_or("").trim();
    (if cur.is_empty() { b.trim() } else { cur }).to_string()
}

/// A GM turn for `text` on a worker (the TUI's run_turn): busy, the bar off until its Done. Twin: python run_turn.
fn run_turn(ui: &Ui, st: &State, text: String) {
    st.busy.set(true);
    *st.turn_text.borrow_mut() = Some(text.clone());
    ui.input.enable(false);
    let tok = next_tok(st);
    let (tx, eng, fake, dir) = (st.tx.clone(), st.engine.clone(), st.fake.clone(), st.game_dir.borrow().clone());
    std::thread::spawn(move || turn_worker(&eng, fake.as_deref(), &tx, dir, &text, false, tok));
}

/// A new turn token: the old turn's later messages are dropped (on_poll).
fn next_tok(st: &State) -> u64 { st.tok.set(st.tok.get() + 1); st.tok.get() }

/// Engine::new on a worker (it unseals the rule packs); a panic in it becomes an error line + Done, never a dead
/// worker with the bar stuck (python _open_worker / _new_worker: except -> "error" + "done").
fn new_engine(cfg: Config) -> Result<Engine, String> {
    std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| Engine::new(cfg))).map_err(|p| {
        p.downcast_ref::<String>().cloned().or_else(|| p.downcast_ref::<&str>().map(|s| s.to_string())).unwrap_or_else(|| "the engine did not start".into())
    })
}

/// One turn. `dir` None = a new game: it plays in the campaign this session wrote (never "the newest save").
fn turn_worker(eng: &Mutex<Option<Engine>>, fake: Option<&fake::FakeGm>, tx: &Tx, dir: Option<PathBuf>, text: &str, new: bool, tok: u64) {
    if let Some(f) = fake { if new { f.arm_new(text) } else { f.arm(text) } }
    let t = |m: Msg| Msg::T(tok, Box::new(m));
    let _ = tx.send(t(Msg::Begin));
    let mut guard = eng.lock().unwrap_or_else(|p| p.into_inner());
    let r = guard.as_mut().map(|e| { SENDS.fetch_add(1, SeqCst); e.send(text, &mut |ev| { let _ = tx.send(t(Msg::Ev(ev))); }) });
    if let Some(Err(e)) = r { let _ = tx.send(t(Msg::Error(e))); }
    let game = dir.clone().or_else(|| guard.as_ref().and_then(|e| e.campaign().or(e.loaded.clone())));
    drop(guard);
    if let Some(game) = game.filter(|g| store::is_file(&g.join("STATE.md"))) {
        if dir.is_none() {
            commit_dice(&game);
            let _ = tx.send(Msg::Campaign(game.clone()));
        }
        let _ = tx.send(Msg::View(read_view(&game)));
    }
    let _ = tx.send(t(Msg::Done));
}

/// New Game -> Begin (title.rs new_done -> App): a fresh engine, the brief as the opening message; the play view follows
/// the campaign the GM creates. Twin: python start_new.
pub fn start_new(ui: &Rc<Ui>, st: &Rc<State>, r: NewGameResult) {
    set_view(ui, "play");
    ui.story.clear();
    *st.game_dir.borrow_mut() = None;
    st.busy.set(true);
    *st.turn_text.borrow_mut() = None;
    *st.frames.borrow_mut() = (vec![], 0, 0);
    ui.grid.clear();
    let hero = r.hero.first().map(|h| h.1.clone()).filter(|n| !n.is_empty()).unwrap_or_else(|| "New hero".into());
    ui.name.set_label(&hero);
    ui.info.set_label(&r.genre);
    ui.hero.layout();
    ui.input.enable(false);
    status(ui, &[Some(&format!("New campaign \u{b7} {}", r.genre)), Some(" ")]);
    let mut cfg = st.cfg.borrow().clone();
    if st.fake.is_some() { cfg.turn_mode = "app".into(); } // the fake opening reply creates the campaign with an app-mode @@SAVE block
    let (tx, eng, fake, brief, iron, tok, cancel) = (st.tx.clone(), st.engine.clone(), st.fake.clone(), brief_text(&r), r.ironman, next_tok(st), st.cancel.clone());
    // the engine is built here like open_slug's, never on the UI thread (python _new_worker: it froze the window at Begin)
    std::thread::spawn(move || {
        *eng.lock().unwrap_or_else(|p| p.into_inner()) = None; // the old game's engine must not answer while the new one loads
        *engine::NEW_IRONMAN.lock().unwrap_or_else(|p| p.into_inner()) = Some(iron);
        match new_engine(cfg) {
            Ok(e) => { *cancel.lock().unwrap() = Some(e.cancel.clone()); *eng.lock().unwrap_or_else(|p| p.into_inner()) = Some(e) }
            Err(m) => { let _ = tx.send(Msg::Error(m)); let _ = tx.send(Msg::Done); return; }
        }
        turn_worker(&eng, fake.as_deref(), &tx, None, &brief, true, tok);
    });
}

fn on_poll(ui: &Rc<Ui>, st: &Rc<State>, rx: &Receiver<Msg>) {
    let mut dirty = false;
    while let Ok(m) = rx.try_recv() {
        st.tx.1.fetch_sub(1, SeqCst);
        let m = match m {
            Msg::T(t, _) if t != st.tok.get() => continue, // a cancelled turn's own messages (esc): dropped
            Msg::T(_, m) => *m,
            m => m,
        };
        match m {
            Msg::Opened(dir, recap, view) => {
                *st.game_dir.borrow_mut() = Some(dir);
                ui.story.clear();
                if !recap.is_empty() { ui.story.add("gm", story::render(&recap)); }
                show_view(ui, st, view);
            }
            Msg::Begin => {
                let msg = gm_msg(st);
                let mut prev = st.gm_prev.borrow_mut();
                *prev = Some(prev.take().map_or(vec![], |mut v| { v.push(msg); v }));
                drop(prev);
                st.gm_buf.borrow_mut().clear();
                st.gm_mark.set(0);
                st.gm_start.set(ui.story.add("gm", vec![]) as i64); // the bubble it streams into
                status(ui, &[Some(WRITING)]);
            }
            Msg::Ev(Ev::Delta(t)) => { st.gm_buf.borrow_mut().push_str(&t); dirty = true; }
            Msg::Ev(Ev::Mark) => st.gm_mark.set(st.gm_buf.borrow().len()),
            Msg::Ev(Ev::Discard) => { let m = st.gm_mark.get(); st.gm_buf.borrow_mut().truncate(m); dirty = true; }
            Msg::Ev(Ev::Status(s)) => status(ui, &[Some(&s)]),
            Msg::Error(e) => { st.gm_buf.borrow_mut().push_str(&format!("\n\n**\u{26a0} {e}**")); dirty = true; restore_move(ui, st); }
            Msg::View(v) => show_view(ui, st, v),
            Msg::Campaign(dir) => { *st.game_dir.borrow_mut() = Some(dir); refresh_shelf(ui, st); }
            Msg::Rolled(k, got) => newgame::rolled(ui, st, k, got),
            Msg::Cmd(c) => commands::on_msg(ui, st, c), // a move-bar command's worker (commands.rs)
            Msg::Done => {
                if dirty { render_gm(ui, st); dirty = false; }
                turn_done(ui, st);
            }
            Msg::T(..) => {}
        }
    }
    if dirty { render_gm(ui, st); }
    if !st.juice.borrow().is_empty() { draw_vitals(ui, st); }
    if ui.aui.is_pane_shown("tui") { tuiview::tick(ui, st); } // the hosted TUI screen (--still holds --tick)
    tick_ffx(ui, st, Instant::now()); // never held by --still: an effect ends and uncovers the story
    if st.still { return; } // --still: every animation holds its first frame (side-by-side shots)
    let t = st.tick.get() + 1;
    st.tick.set(t);
    if !st.frames.borrow().0.is_empty() && t % 3 == 0 { ui.art.refresh(false, None); } // ~8 fps walk
    if t % 3 == 0 && ui.aui.is_pane_shown("scene") {
        if let Some(v) = st.scene.borrow_mut().as_mut() { v.stage.tick(); ui.scene_art.refresh(false, None); }
    }
    // the title breathes + shimmers: 2 title ticks every 4 polls (the python twin's pace)
    if t % 4 == 0 && ui.aui.is_pane_shown("title") {
        st.title_t.set(st.title_t.get() + 2);
        draw_title(ui, st);
    }
    if t % 3 == 0 && ui.aui.is_pane_shown("newgame") { ui.ng.art.refresh(false, None); }
}

/// rpgtui app._turn_done, on a move's Done (and on esc): the feedback FX, then an Ironman death ends the game (THE END),
/// a pass-out runs the forced sleep turn, else the bar comes back (then --view / --move). try_lock: a cancelled turn
/// still holds the engine (it saves nothing). Twin: python turn_done.
fn turn_done(ui: &Rc<Ui>, st: &Rc<State>) {
    let k = st.gm_start.get();
    if k >= 0 && ui.story.empty(k as usize) { ui.story.remove(k as usize); } // a turn that wrote nothing: no empty bubble
    st.gm_start.set(-1);
    st.busy.set(false);
    status(ui, &[Some("Ready")]);
    take_ffx(st); // feedback-fx.md: what code did this turn (item get, rank up, quest done, ...)
    let (ended, po) = st.engine.try_lock().ok()
        .and_then(|mut g| g.as_mut().map(|e| (std::mem::take(&mut e.ended), std::mem::take(&mut e.pass_out))))
        .unwrap_or_default();
    if ended["ended"] == "dead" { // legacy-ironman.md: an Ironman death is final
        if let Some(g) = commands::current(st) { commands::death(ui, st, g); return; }
    }
    if let Some(c) = ended["cause"].as_str().filter(|c| !c.is_empty()) {
        status(ui, &[Some(&format!("\u{26a0} {c} \u{2014} /retire yes lays them to rest in the Hall of Fame, or play on."))]);
    }
    if !po.is_empty() { // needs-rest.md: exhausted (warned): a forced sleep
        run_turn(ui, st, sleep_turn(commands::current(st).as_deref(), &po));
        return;
    }
    ui.input.enable(true);
    crate::script::focus(&ui.input);
    let pv = st.pending_view.borrow_mut().take();
    if let Some(v) = pv { open_view(ui, st, &v); }
    if let Some(m) = st.pending_move.borrow_mut().take() {
        ui.input.set_value(&m);
        submit(ui, st);
    }
}

/// needs-rest.md: the forced sleep turn's text: the engine's note, then code's /sleep note (pass_out_minutes spent
/// first). Twin: python sleep_turn.
fn sleep_turn(game: Option<&Path>, note: &str) -> String {
    match game.map(|g| engine::code_command(g, "/sleep", &format!("{} minutes", needs::pass_out_minutes()), "")) {
        Some(Ok(n)) => format!("{note}\n{n}"),
        _ => note.to_string(),
    }
}

/// phase6-robustness.md: a failed or cancelled turn of the player's own move puts it back in the empty bar (not sent
/// again: enter retries it, or edit it). Twin: python restore_move.
fn restore_move(ui: &Ui, st: &State) {
    let t = st.turn_text.borrow().clone();
    if let Some(t) = t.filter(|t| Some(t) == st.typed.borrow().as_ref()) {
        if ui.input.get_value().is_empty() { ui.input.set_value(&t); }
    }
}

/// esc while a turn runs: the engine stops at its next streamed piece (nothing saved), the turn's later messages are
/// dropped (tok), the move goes back in the bar. Not before the turn began, nor under a hosted view (its own esc).
/// true = cancelled. Twin: python cancel_turn.
pub fn cancel_turn(ui: &Rc<Ui>, st: &Rc<State>) -> bool {
    let c = st.cancel.lock().unwrap().clone();
    let Some(c) = c.filter(|c| !c.load(SeqCst)) else { return false };
    if st.gm_start.get() < 0 || ui.aui.is_pane_shown("tui") { return false; }
    c.store(true, SeqCst);
    next_tok(st);
    st.gm_buf.borrow_mut().push_str(&format!("\n\n{}", lorebound_core::memory::memory::app_text("cancelled")));
    render_gm(ui, st);
    restore_move(ui, st);
    turn_done(ui, st);
    true
}

// ------------------------------------------------------------------ feedback FX (feedback-fx.md; rpgtui app #ffx)
const FFX_MAX: usize = 3; // per turn
const FFX_FPS: u128 = 12; // ticks a second
const FFX_HOLD: i32 = 8; // ticks the last frame holds

/// The engine's feedback events, at most FFX_MAX a turn, the rest one "+N more" on the last caption; drained even while
/// FX are off in Settings (nothing piles up). Twin: python take_ffx.
fn take_ffx(st: &State) {
    let evs = engine::take_fx();
    if !st.cfg.borrow().feedback_fx_on() { return; }
    let got: Vec<feedbackfx::Fx> = evs.iter().filter_map(feedbackfx::trigger).collect();
    let n = got.len();
    for (i, e) in got.into_iter().take(FFX_MAX).enumerate() {
        st.ffx.borrow_mut().push_back((e, if i + 1 == FFX_MAX && n > FFX_MAX { n - FFX_MAX } else { 0 }));
    }
}

pub fn skip_ffx(st: &State) { *st.ffx_cur.borrow_mut() = None; }

fn hex_rgb(h: &str) -> (u8, u8, u8) {
    let v = |a: usize| h.get(a..a + 2).and_then(|x| u8::from_str_radix(x, 16).ok()).unwrap_or(0);
    (v(1), v(3), v(5))
}

fn theme_rgb(c: ratatui::style::Color) -> (u8, u8, u8) {
    match c { ratatui::style::Color::Rgb(r, g, b) => (r, g, b), _ => (0, 0, 0) }
}

/// The TUI's #ffx box as cells (34 x 12: a round accent border on the panel colour, 8 art rows, the head bold in its own
/// colour, the line + "+N more" in the text colour, both centred on SW). Twin: python ffx_rows.
pub fn ffx_rows(e: &feedbackfx::Fx, more: usize, th: &Theme) -> Vec<Vec<Option<cells::Cell>>> {
    let (bg, ac, tx, sw) = (theme_rgb(th.panel), theme_rgb(th.accent), theme_rgb(th.text), feedbackfx::SW as usize);
    let cell = |ch: &str, fg, bold| Some(cells::Cell { ch: ch.into(), fg, bg, bold, dim: false, n: 1 });
    let row = |l: &str, mid: Vec<Option<cells::Cell>>, r: &str| [vec![cell(l, ac, false)], mid, vec![cell(r, ac, false)]].concat();
    let text = |s: &str, fg, bold| {
        let pad = sw.saturating_sub(s.chars().count()); // python str.center on an even width: the odd space goes right
        let line: String = format!("{}{s}{}", " ".repeat(pad / 2), " ".repeat(pad - pad / 2)).chars().take(sw).collect();
        row("\u{2502}", line.chars().map(|ch| cell(&ch.to_string(), fg, bold)).collect(), "\u{2502}")
    };
    let more = if more > 0 { format!("  +{more} more") } else { String::new() };
    let mut out = vec![row("\u{256d}", vec![cell("\u{2500}", ac, false); sw], "\u{256e}")];
    for _ in 0..feedbackfx::SH / 2 { out.push(text("", tx, false)); }
    out.push(text(e.head, hex_rgb(e.color), true));
    out.push(text(&format!("{}{more}", e.line), tx, false));
    out.push(row("\u{2570}", vec![cell("\u{2500}", ac, false); sw], "\u{256f}"));
    out
}

/// One effect at a time over the story's top centre, LEN ticks at 12 fps, the last frame held FFX_HOLD ticks, then the
/// next; the 128x64 HD art at 2x over the box's art rows. Twin: python tick_ffx.
fn tick_ffx(ui: &Ui, st: &State, now: Instant) {
    let p = &ui.ffx_pane;
    if st.ffx_cur.borrow().is_none() {
        let next = st.ffx.borrow_mut().pop_front();
        let Some((e, more)) = next else {
            if p.is_shown() { p.hide(); }
            return;
        };
        let seed = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |d| d.subsec_nanos() as i64) & ((1 << 30) - 1);
        *st.ffx_cur.borrow_mut() = Some((e, more, now, seed, -1));
    }
    {
        let mut cur = st.ffx_cur.borrow_mut();
        let (e, more, t0, seed, k) = cur.as_mut().unwrap();
        let t = (now.saturating_duration_since(*t0).as_millis() * FFX_FPS / 1000) as i32;
        if t >= feedbackfx::LEN + FFX_HOLD {
            *cur = None;
            p.hide();
            return;
        }
        let tick = t.min(feedbackfx::LEN - 1);
        if tick != *k {
            *k = tick;
            let world = st.game_dir.borrow().as_deref().map(|g| hud::world_for(g).to_string());
            let th = Theme::new(world.as_deref().map_or(lorebound_core::ui::theme::DEFAULT_ACCENT, screens::world_accent));
            let (data, w, h) = cells::render(&ffx_rows(e, *more, &th));
            let bg = theme_rgb(th.panel);
            let art = loaderart::shrink(&feedbackfx::frame(e.kind, tick, &e.rarity, *seed, true), 1, feedbackfx::rgb, bg);
            let mut px: Vec<u8> = data.chunks(3).flat_map(|q| [q[0], q[1], q[2], 255]).collect();
            for (y, row) in art.iter().enumerate() {
                for (x, c) in row.iter().enumerate() {
                    let (r, g, b) = c.unwrap_or(bg);
                    for (dy, dx) in [(0, 0), (0, 1), (1, 0), (1, 1)] {
                        let (xx, yy) = (cells::CW + 2 * x + dx, cells::CH + 2 * y + dy);
                        if xx < w && yy < h { let i = (yy * w + xx) * 4; px[i..i + 3].copy_from_slice(&[r, g, b]); }
                    }
                }
            }
            *st.ffx_bmp.borrow_mut() = Bitmap::from_rgba(&px, w as u32, h as u32);
            p.refresh(false, None);
        }
    }
    let (sw, pw) = (ui.story.win.get_client_size().width, p.get_size().width);
    let at = Point::new(((sw - pw) / 2).max(0), 0);
    if p.get_position() != at { // the story's scroll drags its children: back, and repaint what it smeared
        p.move_window(at.x, at.y);
        ui.story.win.refresh(false, None);
    }
    // no raise: the story's only child, and MSW BringWindowToTop on a child activates the frame (bug 19: the window
    // took the foreground on every feedback FX). Twin: app.py
    if !p.is_shown() { p.show(true); }
}

fn render_gm(ui: &Ui, st: &State) {
    let k = st.gm_start.get();
    if k >= 0 { ui.story.set(k as usize, story::render(&st.gm_buf.borrow())); }
}

// ------------------------------------------------------------------ hero pane + scene strip
fn show_view(ui: &Ui, st: &State, v: View) {
    let View { hud: h, sheet, frames, role, scene } = v;
    tuiview::juice_fire(st.vit_h.borrow().as_ref(), &h, &mut st.juice.borrow_mut(), std::time::Instant::now());
    *st.vit_h.borrow_mut() = Some(h.clone());
    draw_vitals(ui, st);
    *st.scene.borrow_mut() = scene;
    st.scene_seq.set(st.scene_seq.get() + 1);
    ui.scene_art.refresh(false, None);
    ui.name.set_label(&h.hero);
    ui.info.set_label(if role.is_empty() { &h.info } else { &role }); // the card shows the role, not the status
    ui.hero.layout();
    *st.frames.borrow_mut() = crop_frames(&frames);
    let g = &ui.grid;
    g.clear();
    let mut n = 0;
    for (cat, rows) in props(&h, &sheet, &role) {
        g.append(Property::category(cat, format!("cat{n}")));
        for (label, value) in rows {
            n += 1;
            let key = format!("p{n}");
            g.append(Property::string(label, key.clone(), value));
            g.set_property_read_only(&key, true);
        }
        n += 1;
    }
    status(ui, &[None, Some(&format!("{}  {}", h.title, turn_label(&h.last_turn)))]);
    // the Saves row of the game being played follows its turns (the shelf is scanned at start / a new campaign only)
    let name = st.game_dir.borrow().as_ref().and_then(|g| g.file_name()).map(|n| n.to_string_lossy().into_owned());
    if let Some(k) = name.and_then(|n| st.saves.borrow().iter().position(|s| *s == n)) {
        ui.saves_list.set_item_text_by_column(k as i64, 2, &turn_label(&h.last_turn));
    }
    ui.frame.set_title(&format!("Lorebound - {}", h.title));
    ui.art.refresh(false, None);
}

/// The TUI sidebar's VITALS block (hud::vitals_text: gauges, DP, resources, in hand) as cells, zoom 1.
fn draw_vitals(ui: &Ui, st: &State) {
    let (Some(h), Some(g)) = (st.vit_h.borrow().clone(), st.game_dir.borrow().clone()) else { return };
    let cols = ui.vitals.get_client_size().width.max(0) as usize / cells::CW;
    if cols < 12 { return; }
    let c = tuiview::vitals(&h, cols, &mut st.juice.borrow_mut(), std::time::Instant::now(), hud::world_for(&g));
    let (data, w, hh) = cells::render(&c);
    let px: Vec<u8> = data.chunks(3).flat_map(|p| [p[0], p[1], p[2], 255]).collect();
    *st.vit_img.borrow_mut() = Bitmap::from_rgba(&px, w as u32, hh as u32);
    if ui.vitals.get_min_size().height != hh as i32 {
        ui.vitals.set_min_size(Size::new(-1, hh as i32));
        ui.hero.layout();
    }
    ui.vitals.refresh(false, None);
}

fn paint_vitals(ui: &Ui, st: &State) {
    let dc = AutoBufferedPaintDC::new(&ui.vitals);
    dc.set_background(ui.skin.colour(&ui.skin.get("controls", "pane_bg")));
    dc.clear();
    if let Some(b) = st.vit_img.borrow().as_ref() { dc.draw_bitmap(b, 0, 0, false); }
}

/// The theatre band at an integer zoom: z = strip height / 90 screen px per band px (~100 px tall band).
fn paint_scene(ui: &Ui, st: &State) {
    let c = ui.scene_art.get_client_size();
    let (w, h) = (c.width.max(0) as usize, c.height.max(0) as usize);
    let z = (h / 90).max(1);
    let (bw, rows) = (w / z, h / z / 2);
    let sc = st.scene.borrow();
    match sc.as_ref() {
        Some(v) if bw >= 16 && rows >= 4 => {
            let g: Rows = v.stage.grid(bw as i32, rows as i32, &v.cast, v.tod, v.wx, 1).0.into_iter().map(|r| r.into_iter().map(Some).collect()).collect();
            let key = format!("scene{}-{}-{w}x{h}", st.scene_seq.get(), v.stage.f);
            paint_rows(ui, &ui.scene_art, &[g], bw, rows * 2, &key, 0, "ink", 0);
        }
        _ => paint_rows(ui, &ui.scene_art, &[], 0, 0, "scene", 0, "ink", 0),
    }
}

/// Frame k of `frames` centred in `panel` at the largest INTEGER zoom that fits (1..6), or at `zoom` (the title: art
/// made to cover the pane, its overflow cut), nearest only; None and the margin are `bg` (a palette name or
/// "#rrggbb"). Hero pane, forge hero, title, scene strip, views and dialogs all draw through here.
#[allow(clippy::too_many_arguments)]
pub fn paint_rows(ui: &Ui, panel: &impl WxWidget, frames: &[Rows], fw: usize, fh: usize, key: &str, k: usize, bg: &str, zoom: usize) {
    let dc = AutoBufferedPaintDC::new(panel);
    let c = ui.skin.rgb(bg);
    dc.set_background(ui.skin.colour(bg));
    dc.clear();
    if frames.is_empty() || fw == 0 || fh == 0 { return; }
    let cs = panel.get_client_size();
    let (w, h) = (cs.width.max(0) as usize, cs.height.max(0) as usize);
    let z = if zoom > 0 { zoom } else { (w / fw).min(h / fh).clamp(1, 6) };
    let (ox, oy) = ((w as i64 - (fw * z) as i64).div_euclid(2), (h as i64 - (fh * z) as i64).div_euclid(2));
    ui.geo.borrow_mut().insert(raw(panel) as usize, (z as i64, ox, oy));
    let k = k % frames.len();
    let mut cache = ui.cache.borrow_mut();
    let ck = (key.to_string(), k, z);
    if cache.len() > 64 && !cache.contains_key(&ck) { cache.clear(); }
    let bmp = cache.entry(ck).or_insert_with(|| {
        let bg = ((c >> 16) as u8, (c >> 8) as u8, c as u8);
        let mut px = Vec::with_capacity(fw * z * fh * z * 4);
        for y in 0..fh {
            let row = frames[k].get(y);
            let line: Vec<u8> = (0..fw).flat_map(|x| {
                let (r, g, b) = row.and_then(|r| r.get(x)).copied().flatten().unwrap_or(bg);
                std::iter::repeat([r, g, b, 255]).take(z).flatten()
            }).collect();
            for _ in 0..z { px.extend_from_slice(&line); }
        }
        Bitmap::from_rgba(&px, (fw * z) as u32, (fh * z) as u32).expect("bitmap")
    });
    dc.draw_bitmap(bmp, ox as i32, oy as i32, false);
}

/// skin.json "xrc": the named widgets under `root` (a view pane or a dialog) by role; a name not there is skipped.
pub fn skin_xrc(ui: &Ui, root: &impl WxWidget, root_name: &str) { skin_xrc_with(&ui.skin, root, root_name) }

fn skin_xrc_with(skin: &Skin, root: &impl WxWidget, root_name: &str) {
    use wxdragon::xrc::WindowXrcMethods;
    let c = |k: &str| skin.colour(&skin.get("controls", k));
    let names = |k: &str| -> Vec<String> { skin.0["xrc"][k].as_array().map_or(vec![], |a| a.iter().filter_map(|v| v.as_str().map(String::from)).collect()) };
    let roles = [("panel", Some("pane_bg"), None), ("listbox", Some("list_bg"), Some("list_fg")), ("listctrl", Some("list_bg"), Some("list_fg")),
                 ("input", Some("input_bg"), Some("input_fg")), ("label", None, Some("label_fg")), ("info", None, Some("info_fg"))];
    for (group, bg, fg) in roles {
        for n in names(group) {
            // any widget type: only the window colours are set
            let w: Option<Panel> = if n == root_name { None } else { root.find_child_by_xrc_name(&n) };
            if n == root_name {
                if let Some(b) = bg { root.set_background_color(c(b)); }
                if let Some(f) = fg { root.set_foreground_color(c(f)); }
            } else if let Some(w) = w {
                if let Some(b) = bg { w.set_background_color(c(b)); }
                if let Some(f) = fg { w.set_foreground_color(c(f)); }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn ffx_box_cells() { // python app.demo: the FX box cells
        let e = feedbackfx::Fx { kind: "title", rarity: "rare".into(), head: "TITLE EARNED", line: "Ember-Walker".into(), color: "#f0c040" };
        let rows = ffx_rows(&e, 2, &Theme::new(lorebound_core::ui::theme::DEFAULT_ACCENT));
        let txt: Vec<String> = rows.iter().map(|r| r.iter().map(|c| c.as_ref().unwrap().ch.clone()).collect()).collect();
        assert!(rows.len() == 12 && rows.iter().all(|r| r.len() == 34));
        assert_eq!(txt[0], format!("\u{256d}{}\u{256e}", "\u{2500}".repeat(32)));
        assert_eq!(txt[9], format!("\u{2502}{:^32}\u{2502}", "TITLE EARNED"));
        assert_eq!(txt[10], format!("\u{2502}{:^32}\u{2502}", "Ember-Walker  +2 more"));
        let c = rows[9][11].as_ref().unwrap();
        assert!(c.fg == (0xf0, 0xc0, 0x40) && c.bold && !rows[10][11].as_ref().unwrap().bold);
    }
}
