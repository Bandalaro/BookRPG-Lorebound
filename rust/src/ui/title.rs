//! Pixel-sprite title screen (ratatui) — twin of python/rpgtui/ui/title.py.
//!
//! Launch -> random genre scene. lpc-everywhere.md: the world's place (a shipped LPC place, else its own background)
//! + its LPC hero (python/rpgtui/data/lpc_heroes.json) fill the scene area at 1x (half-block: 1 art px = half a cell,
//! a camera crop, never shrunk); the hero acts each chapter out with LPC rows (idle / walk / spellcast / hurt). Menu New/Load/Settings/Quit. Confirming plays the hero's reaction,
//! then: New -> screens::NewGame (character creator) -> Choice::New{brief}; Load ->
//! screens::LoadGame (save cards) -> Choice::Load(slug); Settings -> screens::Settings;
//! Quit -> fourth-wall threat (crack latch) -> Choice::Quit. The UI accent follows the world.
//!
//! The 10 scenes + backgrounds are embedded (include_str!) so the single zero-install exe
//! stays self-contained; a dev-dir fallback allows live editing.
use crate::art::artbin::{art, Packed};
use crate::core::config::Config;
use crate::ui::hud::fnv1a32;
use crate::art::pixel_scene::{apply_fx, render_grid, AnimPlayer, Background, Px, Scene};
use crate::art::sixel;
use crate::ui::pixfont::{self, Rgb};
use crate::ui::pointer::{self, Pointer};
use crate::ui::screens::{brief_text, LoadGame, NewGame, Outcome, Settings};
use crate::ui::theme::Theme;
use crossterm::event::{Event, KeyCode, KeyEventKind, KeyModifiers, MouseEvent};
use ratatui::prelude::*;
use ratatui::buffer::Buffer;
use ratatui::widgets::{Block, Paragraph};
use std::io;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};


pub enum Choice {
    /// opening message for the GM + the chosen world (None = "your own world")
    /// `art` = a hero picture imported in the forge (📌), written to the campaign library on its first save
    New { brief: String, world: Option<String>, art: Option<crate::art::assetui::Pending>, ironman: bool },
    /// campaign folder name under games/
    Load(String),
    Quit,
}

/// The Lore Book chapters (menu key, label).
const MENU: [(&str, &str); 4] = [
    ("new", "I.   Begin a New Tale"),
    ("load", "II.  Continue the Story"),
    ("settings", "III. The Workshop"),
    ("quit", "IV.  Close the Book"),
];

/// menu key -> animation name (settings keeps looping as the resting state)
fn anim_for(key: &str) -> &'static str {
    match key {
        "new" => "new_game",
        "load" => "load_game",
        "quit" => "quit",
        _ => "settings",
    }
}

/// The 10 embedded genre scenes: (id, pxb/1 json + bin), baked from python/rpgtui/scenes into
/// the exe so it stays self-contained (both apps read the same packed files).
const EMBEDDED: [(&str, Packed); 10] = [
    ("action_fantasy", art!("scenes/action_fantasy")),
    ("romance", art!("scenes/romance")),
    ("wuxia", art!("scenes/wuxia")),
    ("regression", art!("scenes/regression")),
    ("horror", art!("scenes/horror")),
    ("cyber_world", art!("scenes/cyber_world")),
    ("crime", art!("scenes/crime")),
    ("detective", art!("scenes/detective")),
    ("mafia", art!("scenes/mafia")),
    ("mystery", art!("scenes/mystery")),
];

/// The 10 embedded 96x48 animated backgrounds (pixel-bg/1), one per genre id.
const EMBEDDED_BG: [(&str, Packed); 10] = [
    ("action_fantasy", art!("backgrounds/action_fantasy")),
    ("romance", art!("backgrounds/romance")),
    ("wuxia", art!("backgrounds/wuxia")),
    ("regression", art!("backgrounds/regression")),
    ("horror", art!("backgrounds/horror")),
    ("cyber_world", art!("backgrounds/cyber_world")),
    ("crime", art!("backgrounds/crime")),
    ("detective", art!("backgrounds/detective")),
    ("mafia", art!("backgrounds/mafia")),
    ("mystery", art!("backgrounds/mystery")),
];

/// Dev override dir for `sub` (scenes/ or backgrounds/): edit JSON without rebuilding.
/// Shipped next to the exe; in the dev tree, python/rpgtui/<sub>/.
pub(crate) fn asset_dir(sub: &str) -> Option<std::path::PathBuf> {
    // dev overrides (the env var, the repo's python/rpgtui/<sub>): debug builds only
    if cfg!(debug_assertions) {
        if let Ok(p) = std::env::var("RPGTUI_SCENES_DIR") {
            return Some(std::path::PathBuf::from(p).join(sub));
        }
    }
    let ed = crate::core::config::exe_dir();
    let mut cands = vec![ed.join(sub), ed.join("..").join(sub), std::path::PathBuf::from(sub)];
    if cfg!(debug_assertions) {
        cands.insert(2, ed.join("../../../python/rpgtui").join(sub));
    }
    for c in cands {
        if c.is_dir() {
            return Some(c);
        }
    }
    None
}

/// Load one scene by id: dev dir if present, else the embedded copy.
fn load_scene(id: &str) -> Scene {
    if let Some(dir) = asset_dir("scenes") {
        if let Ok((src, bin)) = crate::art::pixel_scene::read_packed(dir.join(format!("{id}.json"))) {
            if let Ok(s) = Scene::from_json((&src, &bin)) {
                return s;
            }
        }
    }
    let src = EMBEDDED.iter().find(|(k, _)| *k == id).map(|(_, v)| *v).unwrap_or(EMBEDDED[0].1);
    Scene::from_json(src).expect("embedded scene parses")
}

/// Load one background by id: dev dir if present, else the embedded copy.
pub(crate) fn load_background(id: &str) -> Background {
    if let Some(dir) = asset_dir("backgrounds") {
        if let Ok((src, bin)) = crate::art::pixel_scene::read_packed(dir.join(format!("{id}.json"))) {
            if let Ok(b) = Background::from_json((&src, &bin)) {
                return b;
            }
        }
    }
    let src = EMBEDDED_BG.iter().find(|(k, _)| *k == id).map(|(_, v)| *v).unwrap_or(EMBEDDED_BG[0].1);
    Background::from_json(src).expect("embedded background parses")
}

/// Pick a random scene id, seeding from the system clock (no rand crate).
fn random_id() -> &'static str {
    let nanos = SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.subsec_nanos()).unwrap_or(0);
    EMBEDDED[(nanos as usize) % EMBEDDED.len()].0
}

/// A random quit animation of this world ("quit", "quit_2", ...), never the one it played last
/// (twin: python title.pick_quit). Seeded from the clock like random_id.
fn pick_quit(scene: &Scene, last: &mut std::collections::HashMap<String, String>) -> String {
    let mut qs: Vec<&String> = scene.anims.keys().filter(|k| *k == "quit" || k.starts_with("quit_")).collect();
    qs.sort_by_key(|k| k[4..].trim_start_matches('_').parse::<u32>().unwrap_or(1));
    let prev = last.get(&scene.id).cloned();
    let fresh: Vec<&String> = qs.iter().copied().filter(|q| Some(*q) != prev.as_ref()).collect();
    let pool = if fresh.is_empty() { qs } else { fresh };
    let nanos = SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.subsec_nanos()).unwrap_or(0);
    let q = pool[(nanos as usize) % pool.len()].clone();
    last.insert(scene.id.clone(), q.clone());
    q
}

fn load_pair(id: &str) -> (Scene, Background) {
    (load_scene(id), load_background(id))
}

fn world_ids() -> Vec<String> {
    let mut v: Vec<String> = EMBEDDED.iter().map(|(k, _)| k.to_string()).collect();
    v.sort();
    v
}

enum Sub {
    Menu,
    New(NewGame),
    Load(LoadGame),
    Settings(Settings),
    Credits(crate::ui::screens::Credits),
    /// legacy-ironman.md: the Hall of Fame (f on the title / in the Hall of Saves)
    Fame(std::cell::RefCell<crate::ui::whyview::View>),
    /// lineage-integration.md: a pack with a lineage -> pick the start date, then start (the held New Game choice)
    Year(crate::ui::screens::YearScreen, Option<Choice>),
}

fn fame(games_dir: &str) -> Sub {
    let g = std::path::PathBuf::from(games_dir);
    Sub::Fame(std::cell::RefCell::new(crate::ui::whyview::View::panel(g.clone(), crate::ui::whyview::Panel::Fame(g, 0, false))))
}

/// One displayed world: the scene (its chapter animations give the lines, screen FX and `done`), the world's place
/// (lpc-everywhere.md: a shipped LPC place, else its own background), the LPC hero's stand point, UI theme, hero line.
struct World {
    id: String,
    scene: Scene,
    bg: Background,
    /// (centre column, feet row) of the hero in art px
    stand: (i64, i64),
    player: AnimPlayer,
    theme: Theme,
    cracked: bool,
    line: String, // hero line (no quotes, stage-direction markers stripped)
    line_t: u64,  // frame it started
    idle_i: i64,  // index of the current settings.idle line (-1 = none yet)
    anim_t: u64,  // frame the current chapter animation started (the hero's LPC row clock)
}
impl World {
    fn new(id: &str, frame: u64) -> World {
        let scene = load_scene(id);
        let (bg, stand) = world_bg(id, &scene);
        let player = AnimPlayer::new(&scene, "settings");
        World { id: id.to_string(), theme: Theme::for_palette(&scene.palette), scene, bg, stand, player, cracked: false, line: String::new(), line_t: frame, idle_i: -1, anim_t: frame }
    }
    fn play(&mut self, anim: &str, frame: u64) {
        self.player = AnimPlayer::new(&self.scene, anim);
        (self.line, self.line_t, self.idle_i, self.anim_t) = (String::new(), frame, -1, frame);
    }
    fn set_line(&mut self, s: &str, frame: u64) {
        self.line = s.replace(['*', '_'], "");
        self.line_t = frame;
    }
    /// One 16 fps step: advance the chapter animation + background; `say` lines show; while resting on
    /// `settings` (which never speaks) cycle settings.idle every IDLE_EVERY frames.
    fn tick(&mut self, dt: u32, frame: u64) {
        if let Some(s) = self.player.tick(&self.scene, dt) {
            let s = s.to_string();
            self.set_line(&s, frame);
        }
        if self.player.name == "settings" && (self.line.is_empty() || frame.saturating_sub(self.line_t) >= IDLE_EVERY) {
            let idle = self.scene.lines("settings.idle");
            self.idle_i += 1;
            let s = idle.get(self.idle_i as usize % idle.len().max(1)).cloned().unwrap_or_default();
            self.set_line(&s, frame);
        }
        if self.player.frame(&self.scene).screen_fx.iter().any(|f| f == "crack") {
            self.cracked = true;
        }
        self.bg.tick(dt);
    }
    /// The place + the LPC hero at 1x with the chapter frame's screen FX, `frame` title ticks in.
    fn scene(&self, frame: u64) -> Vec<Vec<Px>> {
        let hero = hero_frame(&self.id, &self.player.name, frame.saturating_sub(self.anim_t));
        scene_px(&self.bg, self.player.frame(&self.scene), hero.as_deref(), self.stand.0, self.stand.1, frame, self.cracked)
    }
}

const IDLE_EVERY: u64 = 160;
const MOTE: Rgb = (0xff, 0xf4, 0xd6);
const INK_PILL: Color = Color::Rgb(0x14, 0x0e, 0x1c); // the hero line's backing

// --- the LPC hero + place (lpc-everywhere.md) -----------------------------------------
const HERO_STEP: u64 = 2; // title ticks per LPC frame: 16 fps -> 8 frames/s
const FEET_ROW: i64 = 61; // LPC frame row of the feet (lpc_words PAD)
const VIEW_FOOT: usize = 16; // the feet stand this many px above the view's bottom (clear of the carousel)
const HERO_H: usize = 51; // px of an LPC body (feet to hair) the logo plaque must not hide (was 50; wuxia topknot, owner OK 2026-12-01)

/// The world's shipped LPC place (lpc_heroes.json "place") when installed, else its own background; both 1x.
/// -> (background, (centre column, feet row)): the place's stand point, else where the old sprite stood.
fn world_bg(id: &str, scene: &Scene) -> (Background, (i64, i64)) {
    let bg = load_background(id);
    let name = crate::art::lpc_words::heroes().get(id).and_then(|h| h["place"].as_str());
    if let Some(p) = name.and_then(crate::art::lpc::place) {
        let stand = (p.cx as i64, p.floor as i64);
        return (Background::still(&p.name, p.px, p.cx, p.floor, bg.crack.clone()), stand);
    }
    let (ax, ay) = (bg.anchor.0 as i64, bg.anchor.1 as i64);
    let px = &scene.anims["settings"].frames[0].px;
    let feet = px.iter().rposition(|r| r.iter().any(Option::is_some)).unwrap_or(0) as i64;
    let stand = (ax + px.first().map_or(0, |r| r.len()) as i64 / 2, ay + feet);
    (bg, stand)
}

/// The LPC row a chapter animation acts out: settings = idle (breathing), new = walk, load = spellcast, quit = hurt;
/// walk when the hero cannot draw that row.
fn hero_row(world: &str, anim: &str) -> &'static str {
    let row = if anim.starts_with("quit") { "hurt" } else {
        match anim { "settings" => "idle", "new_game" => "walk", "load_game" => "spellcast", _ => "walk" }
    };
    if crate::art::lpc_words::hero_spec(world).is_some_and(|sp| crate::art::lpc_words::drawable(&sp, row)) { row } else { "walk" }
}

/// One composed 64x64 RGBA frame of a world's hero, cached (python lru_cache 512).
fn hero_px(world: &str, row: &'static str, col: usize) -> Option<std::sync::Arc<crate::art::lpc::Frame>> {
    use std::sync::{Arc, Mutex, OnceLock};
    static C: OnceLock<Mutex<std::collections::HashMap<(String, &'static str, usize), Arc<crate::art::lpc::Frame>>>> = OnceLock::new();
    if !crate::art::lpc::available() { return None; }
    let key = (world.to_string(), row, col);
    let c = C.get_or_init(Default::default);
    if let Some(f) = c.lock().unwrap_or_else(|e| e.into_inner()).get(&key) { return Some(f.clone()); }
    let f = Arc::new(crate::art::engine::frame(&crate::art::lpc_words::hero_spec_value(world)?, row, "down", col));
    let mut g = c.lock().unwrap_or_else(|e| e.into_inner());
    if g.len() >= 512 { g.clear(); }
    g.insert(key, f.clone());
    Some(f)
}

/// The hero's 64x64 RGBA frame, t title ticks into `anim`: idle breathes (the band's BOB rule), walk steps in
/// place, hurt falls once and stays down, the rest loop; settings without an idle row stands still.
fn hero_frame(world: &str, anim: &str, t: u64) -> Option<std::sync::Arc<crate::art::lpc::Frame>> {
    let row = hero_row(world, anim);
    let n = crate::art::lpc_words::row_frames(row) as u64;
    let col = if row == "idle" { (t % 48 < 10) as u64 } else if anim == "settings" { 0 } else if row == "hurt" { (n - 1).min(t / HERO_STEP) }
        else if row == "walk" { 1 + (t / HERO_STEP) % (n - 1) } else { (t / HERO_STEP) % n };
    hero_px(world, row, col as usize)
}

/// The place + the LPC hero (feet on `floor`, centred on cx), 1x, with the chapter frame's screen FX.
fn scene_px(bg: &Background, frame: &crate::art::pixel_scene::Frame, hero: Option<&crate::art::lpc::Frame>, cx: i64, floor: i64, seed: u64, cracked: bool) -> Vec<Vec<Px>> {
    let blackout = frame.screen_fx.iter().any(|f| f == "blackout");
    let k = if frame.focus { 0.45 } else { 1.0 };
    let mut g: Vec<Vec<Px>> = bg.current().iter().map(|r| r.iter().map(|&p| Some(if blackout { (0, 0, 0) } else if k != 1.0 {
        let m = |c: u8| (c as f64 * k) as u8;
        (m(p.0), m(p.1), m(p.2))
    } else { p })).collect()).collect();
    if let (false, Some(hero)) = (blackout, hero) {
        let (x0, y0) = (cx - 32, floor - FEET_ROW);
        for (i, c) in hero.iter().enumerate() {
            let (x, y) = (x0 + (i % crate::art::lpc::FRAME) as i64, y0 + (i / crate::art::lpc::FRAME) as i64);
            if c[3] >= 128 && y >= 0 && (y as usize) < g.len() && x >= 0 && (x as usize) < g[y as usize].len() {
                g[y as usize][x as usize] = Some((c[0], c[1], c[2]));
            }
        }
    }
    if cracked {
        if let Some(cr) = &bg.crack {
            for (y, row) in cr.iter().enumerate().take(g.len()) {
                for (x, p) in row.iter().enumerate() { if p.is_some() && x < g[y].len() { g[y][x] = *p; } }
            }
        }
    }
    let rest: Vec<String> = frame.screen_fx.iter().filter(|f| *f != "blackout").cloned().collect();
    if !rest.is_empty() { apply_fx(&mut g, &rest, seed); }
    g
}

/// A w x h px window of img at 1x: art column cx on the centre column, art row `foot` on view row vf, clamped to
/// the art (a view larger than the art is centred, edges repeated). Never scaled.
fn camera(img: &[Vec<Px>], w: usize, h: usize, cx: i64, foot: i64, vf: usize) -> Vec<Vec<Px>> {
    let (ih, iw, w, h) = (img.len() as i64, img[0].len() as i64, w as i64, h as i64);
    let ox = if w <= iw { (cx - w / 2).min(iw - w).max(0) } else { (iw - w).div_euclid(2) };
    let oy = if h <= ih { (foot - vf as i64).min(ih - h).max(0) } else { (ih - h).div_euclid(2) };
    let xs: Vec<usize> = (0..w).map(|x| (x + ox).clamp(0, iw - 1) as usize).collect();
    (0..h).map(|y| { let r = &img[(y + oy).clamp(0, ih - 1) as usize]; xs.iter().map(|&x| r[x]).collect() }).collect()
}

/// View row of the hero's feet: VIEW_FOOT px above the bottom; a view shorter than the hero frames him head down
/// (feet below the edge) instead of cutting his head off.
fn view_foot(h: usize) -> usize { h.saturating_sub(VIEW_FOOT).max((h + 8).min(HERO_H + 2)) }

/// 2 or 1 = the largest logo whose plaque fits the width and leaves the hero's head clear in an h-px view; 0 = no
/// logo (short views: the page's drop cap still reads LOREBOUND). Twin of python title.logo_scale.
fn logo_scale(w: usize, h: usize) -> usize {
    [2, 1].into_iter().find(|&s| { let (lw, lh) = pixfont::logo_size(s); w >= lw + 6 && h >= lh + HERO_H + VIEW_FOOT }).unwrap_or(0)
}

/// Carousel chip: 8 x 6 px of the world's scene at 1x around the hero's hair and eyes (3 cell rows).
fn chip_for(id: &str) -> Vec<Vec<Px>> {
    let w = World::new(id, 0);
    let (cx, floor) = w.stand;
    let hero = hero_frame(id, "settings", 20);
    let g = scene_px(&w.bg, &w.scene.anims["settings"].frames[0], hero.as_deref(), cx, floor, 0, false);
    let first = hero.as_ref().and_then(|f| f.chunks(crate::art::lpc::FRAME).position(|r| r.iter().any(|c| c[3] >= 128))).unwrap_or(10) as i64;
    let top = floor - FEET_ROW + first;
    (top + 3..top + 9).map(|y| { let r = &g[y.clamp(0, g.len() as i64 - 1) as usize]; (cx - 4..cx + 4).map(|x| r[x.clamp(0, r.len() as i64 - 1) as usize]).collect() }).collect()
}

/// Text over pixels: write `s` with bg = the cell's two pixels averaged, darkened to 45%.
fn shade_text(buf: &mut Buffer, x: u16, y: u16, s: &str, st: Style) {
    for (i, ch) in s.chars().enumerate() {
        let x = x + i as u16;
        if !buf.area.contains(Position::new(x, y)) { continue; }
        let c = &buf[(x, y)];
        let mut cols: Vec<Rgb> = Vec::new();
        if matches!(c.symbol(), "▀" | "▄") { if let Color::Rgb(r, g, b) = c.fg { cols.push((r, g, b)); } }
        if let Color::Rgb(r, g, b) = c.bg { cols.push((r, g, b)); }
        let n = cols.len().max(1) as f64;
        let avg = |k: fn(&Rgb) -> u8| (cols.iter().map(|c| k(c) as f64).sum::<f64>() / n * 0.45).round() as u8;
        let bg = (!cols.is_empty()).then(|| Color::Rgb(avg(|c| c.0), avg(|c| c.1), avg(|c| c.2)));
        let cell = &mut buf[(x, y)];
        cell.reset();
        cell.set_char(ch).set_style(st);
        if let Some(b) = bg { cell.set_bg(b); }
    }
}

/// (scene, page, key row, compact). W >= 100: page = right 26 cols x (H-4) from row 1;
/// else a full-width 7-row band above the key row.
fn layout(a: Rect) -> (Rect, Rect, Rect, bool) {
    let keys = Rect { y: a.bottom() - 1, height: 1, ..a };
    let h = a.height - 1;
    if a.width >= 100 {
        (Rect::new(a.x, a.y, a.width - 26, h), Rect::new(a.right() - 26, a.y + 1, 26, h.saturating_sub(3)), keys, false)
    } else {
        let ph = 7.min(h);
        (Rect::new(a.x, a.y, a.width, h - ph), Rect::new(a.x, a.y + h - ph, a.width, ph), keys, true)
    }
}

/// Mouse cell of the scene area (h rows tall) -> carousel world offset (-2..2; the arrows are -1 / +1).
/// Twin of title.strip_hit.
fn strip_hit(x: u16, y: u16, h: u16) -> Option<i32> {
    let r0 = h.checked_sub(7)?;
    if y < r0 || y > r0 + 5 { return None; }
    match x.checked_sub(1)? {
        0 => Some(-1),
        49 => Some(1),
        dx => [(-2, 2u16, 8u16), (-1, 11, 8), (0, 20, 10), (1, 31, 8), (2, 40, 8)].iter().find(|(_, cx, w)| *cx <= dx && dx < cx + w).map(|t| t.0),
    }
}

/// What a mouse report on the title menu asks for.
#[derive(Debug, PartialEq)]
pub enum TitleAct {
    Key(KeyCode),
    World(i32),
}

/// The pixel layer, cw x ch px: the scene at 1x through the camera (hero centred, feet VIEW_FOOT px above the
/// bottom), dust motes, the logo.
fn scene_pixels(w: &World, cw: usize, ch: usize, img: &[Vec<Px>], frame: u64) -> Vec<Vec<Px>> {
    let mut g = camera(img, cw, ch, w.stand.0, w.stand.1, view_foot(ch));
    let fr = frame as f64;
    for k in 0..12u32 { // dust motes: drift up 0.1 px/frame with a sine sway, 50% over the scene
        let s = fnv1a32(&format!("mote{k}"));
        let y = (((s >> 16) % ch as u32) as f64 - fr * 0.1).rem_euclid(ch as f64) as usize;
        let x = ((s % cw as u32) as i64 + (1.5 * (fr * 0.05 + k as f64).sin()).round_ties_even() as i64).rem_euclid(cw as i64) as usize;
        let (x, y) = (x.min(cw - 1), y.min(ch - 1));
        if let Some(p) = g[y][x] { g[y][x] = Some(pixfont::lerp(p, MOTE, 0.5)); }
    }
    let scale = logo_scale(cw, ch);
    if scale > 0 {
        let lw = pixfont::logo_size(scale).0;
        pixfont::draw_logo(&mut g, ((cw - lw) / 2) as i64, 2, scale, rgb_of(w.theme.accent), frame);
    }
    g
}

fn rgb_of(c: Color) -> Rgb { if let Color::Rgb(r, g, b) = c { (r, g, b) } else { (0xff, 0xb3, 0x47) } }

/// §5 HD: (s, lw, lh, wpx, hpx) — the background (art = width x height) at the largest whole scale s
/// (device px per art px) that fits the area; lw x lh = art px needed to cover it (the last ones cropped).
fn hd_geom(sa: Rect, cell: (u16, u16), art: (usize, usize)) -> (usize, usize, usize, usize, usize) {
    let (wpx, hpx) = (sa.width as usize * cell.0 as usize, sa.height as usize * cell.1 as usize);
    let s = (wpx / art.0.max(1)).min(hpx / art.1.max(1)).max(1);
    (s, wpx.div_ceil(s), hpx.div_ceil(s), wpx, hpx)
}

/// §5 HD scene: native art resolution (the camera at lw x lh art px), holes over the text / chip cells.
fn scene_hd(w: &World, sa: Rect, frame: u64, cell: (u16, u16), holes: &[(u16, u16)]) -> (Vec<Vec<Px>>, Vec<usize>, Vec<usize>) {
    let (s, lw, lh, wpx, hpx) = hd_geom(sa, cell, (w.bg.width as usize, w.bg.height as usize));
    let (cw, ch) = (cell.0 as usize, cell.1 as usize);
    let mut g = scene_pixels(w, lw, lh, &w.scene(frame), frame);
    let (gw, gh) = (g[0].len(), g.len());
    // ponytail: holes are whole art px, so they overhang a text cell by up to s-1 device px (the frozen
    // half-block cells show there); split the edges at cell bounds if that seam ever shows.
    for &(x, y) in holes {
        let (x, y) = (x as usize, y as usize);
        for yy in y * ch / s..((y + 1) * ch).div_ceil(s).min(gh) {
            for xx in x * cw / s..((x + 1) * cw).div_ceil(s).min(gw) { g[yy][xx] = None; }
        }
    }
    (g, sixel::edges(gw, s, 1, Some(wpx)), sixel::edges(gh, s, 1, Some(hpx)))
}

/// Title screen state (everything but the sub-screens).
pub struct Title {
    hd: std::cell::RefCell<sixel::Layer>, // §5 HD scene
    ids: Vec<String>, // carousel order = world ids sorted
    chips: Vec<Vec<Vec<Px>>>,
    cur: World,
    old: Option<(World, u64)>, // world dissolving away + the frame it froze at
    sel: usize,
    pub ptr: Pointer, // the mouse hand (its cells are holes in the HD image)
}

impl Title {
    pub fn new(id: &str) -> Title {
        let ids = world_ids();
        let chips = ids.iter().map(|i| chip_for(i)).collect();
        Title { hd: std::cell::RefCell::new(sixel::Layer::new()), ids, chips, cur: World::new(id, 0), old: None, sel: 0, ptr: Pointer::default() }
    }
    /// Menu mouse: the wheel over the page steps the chapters; a click picks a chapter (a click on the
    /// picked one opens it), a carousel chip / arrow, or a key of the key row. `full` = the terminal.
    pub fn mouse(&mut self, m: &MouseEvent, full: Rect) -> Option<TitleAct> {
        let (sa, pa, ka, band) = layout(full);
        match pointer::act(m)? {
            pointer::Act::Wheel(x, y, d) => pointer::inside(pa, x, y).then_some(TitleAct::Key(if d < 0 { KeyCode::Up } else { KeyCode::Down })),
            pointer::Act::Click(x, y) if pointer::inside(ka, x, y) => pointer::title_keys_hit(x - ka.x).map(TitleAct::Key),
            pointer::Act::Click(x, y) if pointer::inside(pa, x, y) => {
                let i = pixfont::chapter_at(pa.width, pa.height, band, y - pa.y)?;
                if i == self.sel { return Some(TitleAct::Key(KeyCode::Enter)); }
                self.sel = i;
                None
            }
            pointer::Act::Click(x, y) if pointer::inside(sa, x, y) && sa.width >= 52 && sa.height >= 7 => {
                strip_hit(x - sa.x, y - sa.y, sa.height).filter(|k| *k != 0).map(TitleAct::World)
            }
            _ => None,
        }
    }
    /// ◂ / ▸: step the carousel; the old world stays frozen for the first half of the dissolve.
    fn switch(&mut self, step: i32, frame: u64) {
        let n = self.ids.len() as i32;
        let i = self.ids.iter().position(|x| *x == self.cur.id).unwrap_or(0) as i32;
        let next = World::new(&self.ids[(i + step).rem_euclid(n) as usize], frame);
        self.old = Some((std::mem::replace(&mut self.cur, next), frame));
    }

    /// `hd_ok`: nothing is drawn over the scene this frame (no Settings overlay).
    fn draw(&self, f: &mut Frame, frame: u64, wipe: Option<f64>, hd_ok: bool) {
        let t = self.cur.theme;
        let full = f.area();
        let (sa, pa, ka, compact) = layout(full);
        let buf = f.buffer_mut();
        // §5 HD: no dissolve running, a real scene area, never on the terminal's last line (a Sixel there scrolls)
        let cell = self.hd.borrow().cell.filter(|_| hd_ok && wipe.is_none() && sa.bottom() < full.bottom() && sa.width >= 10 && sa.height >= 8);
        match (cell, wipe, &self.old) {
            (Some(cell), ..) => {
                let mut l = self.hd.borrow_mut();
                // the cells (half-block snapshot + text) change only with the text layer
                if l.begin(format!("{full:?}{sa:?}{}\n{}", self.cur.id, self.cur.line)) {
                    let holes = self.draw_scene(buf, sa, &self.cur, frame, Some(cell));
                    l.freeze(buf, sa, holes);
                } else {
                    l.thaw(buf, sa);
                }
                if l.due(frame) {
                    let mut holes = l.holes.clone();
                    holes.extend(self.ptr.cells(sa)); // the pointer hand's cells stay on top
                    let (g, xb, yb) = scene_hd(&self.cur, sa, frame, cell, &holes);
                    l.queue(sa, g, xb, yb);
                }
            }
            (None, Some(a), Some((o, of))) if a < 0.5 => { self.draw_scene(buf, sa, o, *of, None); }
            _ => { self.draw_scene(buf, sa, &self.cur, frame, None); }
        }
        if let Some(a) = wipe { crate::ui::hud::wipe(buf, sa, a, t.panel); }
        pixfont::page(buf, pa, self.sel, compact);
        let (acc, mu) = (Style::default().fg(t.accent).add_modifier(Modifier::BOLD), t.muted());
        let mut keys = vec![Span::raw(" ")];
        for (i, (k, label)) in pointer::TITLE_KEYS.iter().enumerate() {
            if i > 0 { keys.push(Span::styled(" · ", mu)); }
            keys.push(Span::styled(*k, acc));
            keys.push(Span::styled(format!(" {label}"), mu));
        }
        f.render_widget(Paragraph::new(Line::from(keys)).style(Style::default().bg(t.panel)), ka);
    }

    /// Scene area for world `w` at `frame`: the place + hero at 1x, logo, the hero's line, carousel strip.
    /// `hd` (§5): the hero line sits clear of the HD logo; returns the cells drawn over the pixel layer (the image's holes).
    fn draw_scene(&self, buf: &mut Buffer, sa: Rect, w: &World, frame: u64, hd: Option<(u16, u16)>) -> Vec<(u16, u16)> {
        if sa.width < 10 || sa.height < 4 { return vec![]; }
        render_grid(scene_pixels(w, sa.width as usize, sa.height as usize * 2, &w.scene(frame), frame), &[], 0, sa, buf);
        let base: Vec<ratatui::buffer::Cell> = if hd.is_some() { sa.positions().map(|p| buf[p].clone()).collect() } else { vec![] };
        self.draw_overlays(buf, sa, w, hd);
        sa.positions().zip(&base).filter(|(p, c)| buf[*p] != **c).map(|(p, _)| (p.x - sa.x, p.y - sa.y)).collect()
    }

    fn draw_overlays(&self, buf: &mut Buffer, sa: Rect, w: &World, hd: Option<(u16, u16)>) {
        let (x0, r0) = (sa.x + 1, sa.bottom().saturating_sub(7));
        // the hero's line, whole (the old typewriter left stray first letters under the logo), on an ink pill;
        // under the logo, row 0 without one; hidden if it reaches the carousel
        let ls = logo_scale(sa.width as usize, 2 * sa.height as usize);
        let mut row = if ls > 0 { (2 + pixfont::logo_size(ls).1 - 1) / 2 + 2 } else { 0 };
        if let Some(cell) = hd {
            let (s, lw, ..) = hd_geom(sa, cell, (w.bg.width as usize, w.bg.height as usize));
            row = row.max(((2 + pixfont::logo_size(logo_scale(lw, usize::MAX / 2)).1) * s - 1) / cell.1 as usize + 2);
        }
        let row = sa.y + row as u16;
        if !w.line.is_empty() && row < r0 {
            let mut full = format!(" \u{201c}{}\u{201d} ", w.line.trim());
            let n = full.chars().count();
            if n + 2 > sa.width as usize { full = full.chars().take((sa.width as usize).saturating_sub(4)).collect::<String>() + "… "; }
            let x = sa.x + (sa.width.saturating_sub(full.chars().count() as u16)) / 2;
            buf.set_stringn(x, row, &full, sa.right().saturating_sub(x) as usize, Style::default().fg(w.theme.text).bg(INK_PILL).add_modifier(Modifier::ITALIC));
        }
        // carousel: ◂ [w-2][w-1][ W ][w+1][w+2] ▸ at the scene's bottom-left
        if sa.width < 52 || sa.height < 7 { return; }
        let n = self.ids.len() as i32;
        let ci = self.ids.iter().position(|x| *x == w.id).unwrap_or(0) as i32;
        for (d, dx) in [(-2, 2u16), (-1, 11), (1, 31), (2, 40)] {
            let mut px = self.chips[(ci + d).rem_euclid(n) as usize].clone();
            for p in px.iter_mut().flatten().flatten() { *p = (p.0 / 2, p.1 / 2, p.2 / 2); }
            render_grid(px, &[], 0, Rect::new(x0 + dx, r0 + 1, 8, 3), buf);
        }
        let fx = x0 + 20;
        render_grid(self.chips[ci as usize].clone(), &[], 0, Rect::new(fx + 1, r0 + 1, 8, 3), buf);
        let acc = Style::default().fg(w.theme.accent);
        shade_text(buf, fx, r0, "┏━━━━━━━━┓", acc);
        for r in 1..4 {
            shade_text(buf, fx, r0 + r, "┃", acc);
            shade_text(buf, fx + 9, r0 + r, "┃", acc);
        }
        shade_text(buf, fx, r0 + 4, "┗━━━━━━━━┛", acc);
        let bold = acc.add_modifier(Modifier::BOLD);
        shade_text(buf, x0, r0 + 2, "◂", bold);
        shade_text(buf, x0 + 49, r0 + 2, "▸", bold);
        let name = crate::ui::screens::world_name(&w.id).to_uppercase();
        shade_text(buf, (fx + 5).saturating_sub(name.chars().count() as u16 / 2), r0 + 5, &name, bold);
    }
}

/// lpc-art.md / lpc-everywhere.md: the Credits screen lists the LPC parts of every title hero.
fn title_credits() -> crate::ui::screens::Credits {
    let specs: Vec<serde_json::Value> = if crate::art::lpc::available() {
        crate::art::lpc_words::heroes().values().map(|w| w["spec"].clone()).collect()
    } else { vec![] };
    crate::ui::screens::Credits::new(&specs)
}

pub fn run_title<B: Backend>(terminal: &mut Terminal<B>, ptr: &mut Pointer) -> io::Result<Choice> {
    let mut ti = Title::new(random_id());
    let mut last_quit = std::collections::HashMap::new();
    let mut cfg = Config::load();
    let mut pending: Option<&str> = None; // menu key whose action is playing out
    let mut sub = Sub::Menu;
    let start = Instant::now();
    let mut wipe_at: Option<Instant> = None;
    let mut last = Instant::now();

    loop {
        let dt = last.elapsed().as_millis() as u32;
        last = Instant::now();
        let frame = start.elapsed().as_millis() as u64 * 16 / 1000; // 16 fps frame counter
        ti.cur.tick(dt, frame);
        let wipe = wipe_at.map(|s| s.elapsed().as_millis()).filter(|&a| a < crate::ui::hud::WIPE_MS).map(|a| a as f64 / crate::ui::hud::WIPE_MS as f64);
        if wipe.is_none() {
            ti.old = None;
        }
        match &mut sub {
            Sub::New(ng) => {
                ng.tick(dt, frame);
                if ng.sealed() {
                    // the wax seal has landed: open the game
                    let mut r = ng.result();
                    if !r.ng_plus.is_empty() { // legacy-ironman.md New Game+: the legend's world + LEGENDS.md
                        let x = crate::pack::legacy::ng_plus(std::path::Path::new(&cfg.games_dir), &r.ng_plus);
                        match x["game"].as_str() {
                            Some(g) => r.pack_game = std::path::Path::new(g).file_name().map(|n| n.to_string_lossy().into_owned()),
                            None => {
                                ng.unseal();
                                ng.message = format!("Could not start New Game+: {}", x["error"].as_str().unwrap_or(""));
                            }
                        }
                    } else if let Some(p) = r.pack.clone() {
                        // unwrap only on Begin, so a cancelled New Game leaves nothing behind
                        match crate::pack::worldpack::unpack(&p, std::path::Path::new(&cfg.games_dir)) {
                            Ok(d) => r.pack_game = d.file_name().map(|n| n.to_string_lossy().into_owned()),
                            Err(e) => {
                                ng.unseal();
                                ng.message = format!("Could not load that world pack: {e}");
                            }
                        }
                    }
                    if ng.sealed() {
                        let ch = Choice::New { brief: brief_text(&r), world: r.world.clone(), art: ng.hero_art.take(), ironman: r.ironman };
                        // lineage-integration.md: a pack (not NG+) that carries a lineage -> the year picker first
                        let yr = r.pack.as_ref().filter(|_| r.ng_plus.is_empty()).and(r.pack_game.as_ref())
                            .map(|g| std::path::Path::new(&cfg.games_dir).join(g))
                            .filter(|root| crate::core::store::open_campaign(root).is_ok())
                            .and_then(|root| crate::ui::screens::YearScreen::open(root, &cfg.player_alias));
                        match yr {
                            Some(y) => sub = Sub::Year(y, Some(ch)),
                            None => return Ok(ch),
                        }
                    }
                }
            }
            Sub::Load(lg) => lg.tick(frame),
            Sub::Settings(st) => st.tick(),
            _ => {}
        }

        // An action finished -> open its screen (or exit on quit).
        if let Some(key) = pending {
            if ti.cur.player.done {
                pending = None;
                match key {
                    "quit" => return Ok(Choice::Quit),
                    "load" => sub = Sub::Load(LoadGame::new(&cfg.games_dir)),
                    _ => sub = Sub::New(NewGame::new(world_ids(), &ti.cur.id, load_pair, &cfg.games_dir)),
                }
            }
        }

        ti.ptr = *ptr;
        crate::art::sixel::sync(true); // display-fixes.md: cells + Sixel as one frame (no flicker)
        let drawn = terminal.draw(|f| {
            let t = if let Sub::New(ng) = &sub { ng.theme() } else { ti.cur.theme };
            if crate::ui::hud::too_small(f, &t) {
                return;
            }
            f.render_widget(Block::default().style(t.base()), f.area());
            match &sub {
                Sub::New(ng) => ng.draw(f, f.area(), &t),
                Sub::Load(lg) => lg.draw(f, f.area(), &t),
                _ => {
                    ti.draw(f, frame, wipe, matches!(sub, Sub::Menu));
                    if let Sub::Settings(st) = &sub {
                        st.draw(f, f.area(), &t);
                    }
                    if let Sub::Credits(c) = &sub {
                        c.draw(f, f.area(), &t);
                    }
                    if let Sub::Fame(v) = &sub {
                        v.borrow_mut().draw(f, f.area(), &t);
                    }
                    if let Sub::Year(y, _) = &sub {
                        y.draw(f, f.area(), &t);
                    }
                }
            }
            ti.ptr.draw(f.buffer_mut(), &t);
        }).map(|_| ());

        // §5 HD: the scene goes out as Sixel after the cells; leaving HD repaints everything once
        let (bytes, left_hd) = ti.hd.borrow_mut().flush();
        let sent = if left_hd { Ok(()) } else { sixel::send(&bytes) };
        crate::art::sixel::sync(false);
        drawn?;
        sent?;
        if left_hd {
            terminal.clear()?;
            continue;
        }

        let size = terminal.size()?;
        let full = Rect::new(0, 0, size.width, size.height);
        // render-performance.md: drawn at 8 fps; the frame counter is wall-clock 16 fps, so the animation is unchanged
        for ev in pointer::read_events(Duration::from_millis(crate::DRAW_MS))? {
        ptr.event(&ev);
        // a mouse report becomes the key it stands for (or acts on the spot and is done)
        let key = match ev {
            Event::Key(k) if k.kind == KeyEventKind::Press => k,
            Event::Mouse(m) if full.width >= 60 && full.height >= 20 => {
                let k = match &mut sub {
                    Sub::New(ng) => ng.mouse(&m),
                    Sub::Load(lg) => lg.mouse(&m),
                    Sub::Settings(st) => st.mouse(&m),
                    Sub::Credits(_) | Sub::Fame(_) | Sub::Year(..) => None,
                    Sub::Menu if pending.is_none() => match ti.mouse(&m, full) {
                        Some(TitleAct::Key(c)) => Some(pointer::key(c)),
                        Some(TitleAct::World(step)) => {
                            ti.switch(step, frame);
                            wipe_at = Some(Instant::now());
                            None
                        }
                        None => None,
                    },
                    Sub::Menu => None,
                };
                let Some(k) = k else { continue };
                k
            }
            _ => continue,
        };
        if key.modifiers.contains(KeyModifiers::CONTROL) && key.code == KeyCode::Char('c') {
            return Ok(Choice::Quit);
        }
        let mut to_menu = false;
        match &mut sub {
            Sub::New(ng) => match ng.key(key) {
                Outcome::Cancel => to_menu = true,
                Outcome::Done(_) | Outcome::Continue => {} // Begin finishes through sealed()
            },
            Sub::Load(_) if key.code == KeyCode::Char('f') && key.modifiers.is_empty() => sub = fame(&cfg.games_dir),
            Sub::Fame(v) => {
                if v.get_mut().key(key) == crate::ui::whyview::Out::Close { sub = Sub::Menu; }
            }
            Sub::Load(lg) => match lg.key(key) {
                Outcome::Done(slug) => return Ok(Choice::Load(slug)),
                Outcome::Cancel => to_menu = true,
                Outcome::Continue => {}
            },
            Sub::Settings(st) => match st.key(key) {
                Outcome::Done(c) => {
                    cfg = c;
                    sub = Sub::Menu;
                    ti.hd = std::cell::RefCell::new(sixel::Layer::new()); // the pixels setting may have changed
                }
                Outcome::Cancel => sub = Sub::Menu,
                Outcome::Continue => {}
            },
            Sub::Credits(c) => {
                if c.key(key) { sub = Sub::Menu; }
            }
            Sub::Year(y, ch) => {
                if let Some(date) = y.key(key) {
                    // start_at BEFORE the engine starts (the turn-1 .genesis snapshot then holds the settled world)
                    let _ = crate::world::lineage::start_at(&y.root, date);
                    if let Some(c) = ch.take() { return Ok(c); }
                }
            }
            Sub::Menu => {
                if pending.is_some() {
                    continue; // lock input (incl. world switching) while an action plays out
                }
                match key.code {
                    KeyCode::Up | KeyCode::Char('k') => ti.sel = (ti.sel + MENU.len() - 1) % MENU.len(),
                    KeyCode::Down | KeyCode::Char('j') => ti.sel = (ti.sel + 1) % MENU.len(),
                    KeyCode::Left | KeyCode::Char('h') | KeyCode::Right | KeyCode::Char('l') => {
                        let step = if matches!(key.code, KeyCode::Left | KeyCode::Char('h')) { -1 } else { 1 };
                        ti.switch(step, frame);
                        wipe_at = Some(Instant::now());
                    }
                    // lpc-art.md: the Credits screen
                    KeyCode::Char('c') => sub = Sub::Credits(title_credits()),
                    KeyCode::Char('f') => sub = fame(&cfg.games_dir), // legacy-ironman.md: the Hall of Fame
                    KeyCode::Enter => {
                        let k = MENU[ti.sel].0;
                        if k == "settings" {
                            sub = Sub::Settings(Settings::new(&cfg));
                            continue;
                        }
                        pending = Some(k);
                        ti.cur.cracked = false;
                        let name = if k == "quit" { pick_quit(&ti.cur.scene, &mut last_quit) } else { anim_for(k).to_string() };
                        ti.cur.play(&name, frame);
                    }
                    _ => {}
                }
            }
        }
        if to_menu {
            sub = Sub::Menu;
            ti.cur.play("settings", frame);
        }
        }
    }
}

/// Self-check: every embedded scene parses, has all 4 animations, and each non-looping
/// action terminates while a looping `settings` keeps going. Replaces lens::selftest().
pub fn selftest() {
    for (id, _) in EMBEDDED {
        let scene = load_scene(id);
        let mut bg = load_background(id);
        assert_eq!((bg.width, bg.height), (384, 192), "{id} background not 384x192");
        assert_eq!(bg.anchor, (128, 56), "{id} sprite anchor");
        let px = &scene.anims["settings"].frames[0].px;
        assert_eq!((px[0].len(), px.len()), (128, 128), "{id} sprite not 128x128");
        bg.tick(130);
        assert!(scene.anims.contains_key("quit"), "{id} has no quit");
        let mut names: Vec<String> = ["new_game", "load_game", "settings", "quit"].iter().map(|s| s.to_string()).collect();
        names.extend(scene.anims.keys().filter(|k| k.starts_with("quit_")).cloned());
        for name in &names {   // every quit variant plays and finishes
            let mut pl = AnimPlayer::new(&scene, name);
            let looping = name == "settings";
            let mut done = false;
            for _ in 0..2000 {
                pl.tick(&scene, 62);
                if pl.done {
                    done = true;
                    break;
                }
            }
            assert!(done != looping, "{id}/{name} loop/term mismatch (done={done})");
        }
    }
    println!("title selftest ok — {} embedded scenes + backgrounds", EMBEDDED.len());
}

/// Embedded scene (json, bin) for a world id (the game screen derives its accent from it).
pub fn scene_json(id: &str) -> Packed<'static> {
    EMBEDDED.iter().find(|(k, _)| *k == id).map(|(_, v)| *v).unwrap_or(EMBEDDED[0].1)
}

#[cfg(test)]
mod render_tests {
    //! Render every screen into a TestBackend at several sizes (no panics on tiny terminals).
    //! With LB_SHOTS=<dir> set, also dumps 120x40 frames as coloured HTML for eyeballing.
    use super::*;
    use crate::ui::screens::{LoadGame, NewGame, Settings};
    use crossterm::event::{KeyEvent, KeyEventKind};
    use ratatui::backend::TestBackend;
    use ratatui::buffer::Buffer;

    /// render-performance.md: the title scene's frame cost + bytes at 160x48 (half-blocks / HD) through a counting
    /// CrosstermBackend. `cargo test --release title_bench -- --ignored --nocapture` (LB_BENCH_SECS, LB_BENCH_LEGACY=1:
    /// the old 62 ms cadence).
    #[test]
    #[ignore]
    fn title_bench() {
        use std::{cell::Cell, io::Write, rc::Rc, time::{Duration, Instant}};
        struct Count(Rc<Cell<usize>>);
        impl Write for Count {
            fn write(&mut self, b: &[u8]) -> std::io::Result<usize> { self.0.set(self.0.get() + b.len()); Ok(b.len()) }
            fn flush(&mut self) -> std::io::Result<()> { Ok(()) }
        }
        let secs: f64 = std::env::var("LB_BENCH_SECS").ok().and_then(|v| v.parse().ok()).unwrap_or(3.0);
        let legacy = std::env::var("LB_BENCH_LEGACY").is_ok();
        for hd in [false, true] {
            let mut ti = Title::new("wuxia");
            *ti.hd.borrow_mut() = crate::art::sixel::Layer::with(hd.then_some((10, 20)), 256);
            let t = ti.cur.theme;
            let n = Rc::new(Cell::new(0usize));
            let opts = ratatui::TerminalOptions { viewport: ratatui::Viewport::Fixed(Rect::new(0, 0, 160, 48)) };
            let mut term = Terminal::with_options(ratatui::backend::CrosstermBackend::new(Count(n.clone())), opts).unwrap();
            let (t0, mut last, mut busy) = (Instant::now(), Instant::now(), vec![]);
            while t0.elapsed().as_secs_f64() < secs {
                let s = Instant::now();
                let dt = last.elapsed().as_millis() as u32;
                last = s;
                let frame = t0.elapsed().as_millis() as u64 * 16 / 1000;
                ti.cur.tick(dt, frame);
                term.draw(|f| { f.render_widget(Block::default().style(t.base()), f.area()); ti.draw(f, frame, None, true) }).unwrap();
                n.set(n.get() + ti.hd.borrow_mut().flush().0.len());
                busy.push(s.elapsed().as_secs_f64());
                std::thread::sleep(Duration::from_millis(if legacy { 62 } else { crate::DRAW_MS }).saturating_sub(s.elapsed()));
            }
            let wall = t0.elapsed().as_secs_f64();
            busy.sort_by(|a, b| a.partial_cmp(b).unwrap());
            let mean = 1000.0 * busy.iter().sum::<f64>() / busy.len() as f64;
            println!("{{\"surface\": \"title\", \"mode\": \"{}\", \"legacy\": {legacy}, \"fps\": {:.1}, \"busy_pct\": {:.1}, \"frame_ms\": {mean:.2}, \"frame_p95\": {:.2}, \"kb_s\": {:.1}}}",
                if hd { "hd" } else { "half" }, busy.len() as f64 / wall, 100.0 * busy.iter().sum::<f64>() / wall,
                1000.0 * busy[(busy.len() * 95 / 100).min(busy.len() - 1)], n.get() as f64 / wall / 1024.0);
        }
    }

    /// Terminal-like HTML: fixed 9x16 px cells, all backgrounds on one layer and all glyphs on a
    /// layer above it (a bold glyph's overhang is never painted over by the next cell's bg).
    fn html(buf: &Buffer) -> String {
        let hex = |c: Color, d: &str| match c { Color::Rgb(r, g, b) => format!("#{r:02x}{g:02x}{b:02x}"), _ => d.to_string() };
        let cell = "display:inline-block;width:9px;height:16px;overflow:visible;vertical-align:top";
        let (mut bg, mut fg) = (String::new(), String::new());
        for y in 0..buf.area.height {
            for x in 0..buf.area.width {
                let c = &buf[(x, y)];
                let ch = match c.symbol() { "<" => "&lt;", ">" => "&gt;", "&" => "&amp;", " " => "&nbsp;", o => o };
                let bold = if c.modifier.contains(Modifier::BOLD) { "font-weight:bold;" } else { "" };
                let it = if c.modifier.contains(Modifier::ITALIC) { "font-style:italic;" } else { "" };
                bg += &format!("<span style='{cell};background:{}'></span>", hex(c.bg, "#120c08"));
                fg += &format!("<span style='{cell};color:{};{bold}{it}'>{ch}</span>", hex(c.fg, "#f3e9dc"));
            }
            bg += "<br>";
            fg += "<br>";
        }
        let pre = "font:16px/16px Consolas,monospace;margin:0;white-space:nowrap";
        format!("<html><head><meta charset='utf-8'></head><body style='margin:0;background:#120c08'><div style='position:relative'><div style='{pre}'>{bg}</div><div style='{pre};position:absolute;left:0;top:0'>{fg}</div></div></body></html>")
    }

    fn shot(name: &str, w: u16, h: u16, draw: impl Fn(&mut Frame)) {
        let mut term = Terminal::new(TestBackend::new(w, h)).unwrap();
        term.draw(|f| draw(f)).unwrap();
        if let (Ok(dir), 120) = (std::env::var("LB_SHOTS"), w) {
            std::fs::write(format!("{dir}/{name}.html"), html(term.backend().buffer())).unwrap();
        }
    }

    fn k(c: KeyCode) -> KeyEvent { KeyEvent::new_with_kind(c, KeyModifiers::NONE, KeyEventKind::Press) }

    /// New Game -> From a world pack: skips the campaign step, keeps the hero, unpacks on Begin.
    #[test]
    fn new_game_from_world_pack() {
        let root = std::env::temp_dir().join(format!("lb-ngpack-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        let g = root.join("glass");
        std::fs::create_dir_all(g.join("TURNS")).unwrap();
        std::fs::write(g.join("CAMPAIGN.md"), "# CAMPAIGN — Glass Coast\n").unwrap();
        crate::pack::worldpack::snapshot(&g);
        crate::pack::worldpack::pack(&g).unwrap();
        let games = root.to_str().unwrap().to_string();
        let worlds = world_ids();
        let mut ng = NewGame::new(worlds.clone(), &worlds[0], load_pair, &games);
        for _ in 0..worlds.len() + 1 { ng.key(k(KeyCode::Down)); }       // -> "From a world pack"
        ng.key(k(KeyCode::Enter));                                       // skips Campaign
        for c in "Ilse".chars() { ng.key(k(KeyCode::Char(c))); }
        ng.key(k(KeyCode::Esc));                                         // back skips Campaign too
        ng.key(k(KeyCode::Enter));
        let ctrl_n = KeyEvent::new_with_kind(KeyCode::Char('n'), KeyModifiers::CONTROL, KeyEventKind::Press);
        ng.key(ctrl_n);                                                  // -> Begin
        assert!(matches!(ng.key(k(KeyCode::Enter)), Outcome::Continue)); // the seal drops…
        ng.tick(0, 5);
        assert!(!ng.sealed());
        ng.tick(0, 10);
        assert!(ng.sealed());                                            // …then the game opens
        let mut r = ng.result();
        assert!(r.pack.is_some() && r.world.is_none() && r.hero[0].1 == "Ilse");
        let d = crate::pack::worldpack::unpack(r.pack.as_ref().unwrap(), &root).unwrap();
        r.pack_game = d.file_name().map(|n| n.to_string_lossy().into_owned());
        let b = brief_text(&r);
        assert!(b.contains("WORLD PACK") && b.contains("games/glass-coast/") && b.contains("- name: Ilse"), "{b}");
        let _ = std::fs::remove_dir_all(&root);
    }

    /// mouse-support: the title menu, the Hall of Saves, the Character Forge and Settings under the mouse.
    /// LB_SHOTS dumps the hand over a save book (LB_SHELF=<games dir> uses real save copies for that shot).
    #[test]
    fn mouse_title_and_screens() {
        use crate::ui::pointer::tests::{click, moved, wheel};
        let full = Rect::new(0, 0, 120, 40);
        let (sa, pa, ka, band) = layout(full);
        assert!(!band);
        // title: chapters (pick, then open), wheel, carousel chips + arrows, the key row
        let mut ti = Title::new("wuxia");
        let y0 = pa.y + pixfont::page_layout(pa.width, pa.height, false).chy[0];
        assert_eq!((ti.mouse(&click(pa.x + 4, y0 + 4), full), ti.sel), (None, 2));
        assert_eq!(ti.mouse(&click(pa.x + 4, y0 + 5), full), Some(TitleAct::Key(KeyCode::Enter)), "a click on the picked chapter opens it");
        assert_eq!(ti.mouse(&click(pa.x + 4, y0 + 2), full), None);
        assert_eq!(ti.sel, 1);
        assert_eq!(ti.mouse(&wheel(pa.x + 4, y0, false), full), Some(TitleAct::Key(KeyCode::Up)));
        assert_eq!(ti.mouse(&wheel(sa.x + 4, 10, true), full), None, "the wheel over the scene does nothing");
        let r0 = sa.bottom() - 7;
        assert_eq!(ti.mouse(&click(sa.x + 1, r0 + 2), full), Some(TitleAct::World(-1)));
        assert_eq!(ti.mouse(&click(sa.x + 50, r0 + 2), full), Some(TitleAct::World(1)));
        assert_eq!(ti.mouse(&click(sa.x + 3, r0 + 1), full), Some(TitleAct::World(-2)));
        assert_eq!(ti.mouse(&click(sa.x + 45, r0 + 3), full), Some(TitleAct::World(2)));
        assert_eq!((ti.mouse(&click(sa.x + 25, r0), full), ti.mouse(&click(sa.x + 25, r0 - 1), full)), (None, None), "the centre chip is the world shown");
        assert_eq!([1u16, 3, 13, 14, 27].map(|x| ti.mouse(&click(ka.x + x, ka.y), full)), [KeyCode::Left, KeyCode::Right, KeyCode::Up, KeyCode::Down, KeyCode::Enter].map(|k| Some(TitleAct::Key(k))));
        // the same at 80 cols (page = a band under the scene)
        let f80 = Rect::new(0, 0, 80, 24);
        let (_, p80, _, b80) = layout(f80);
        assert!(b80 && ti.mouse(&click(40, p80.y + 6), f80).is_none() && ti.sel == 3);
        ti.sel = 1;

        // saves for the Hall
        let root = std::env::temp_dir().join(format!("lb-mouse-screens-{}", std::process::id()));
        for (slug, turn) in [("ember-road", 12), ("glass-coast", 240), ("iron-vow", 77)] {
            let g = root.join(slug);
            std::fs::create_dir_all(g.join("TURNS")).unwrap();
            std::fs::write(g.join("STATE.md"), format!("| field | value |\n|---|---|\n| last_turn | T{turn:04} |\n| world_date | 3 Frostmonth, dusk |\n| scene | The river ferry; storm |\n| life_state | alive |\n")).unwrap();
            std::fs::write(g.join("CHARACTER.md"), "# CHARACTER — Mara Quill\n").unwrap();
            std::fs::write(g.join("CAMPAIGN.md"), "| genre | Low fantasy; river |\n| content_rating | standard |\n").unwrap();
            std::fs::write(g.join(format!("TURNS/{turn:04}.md")), "Rain lashes the deck. The ferryman will not meet your eyes.\n").unwrap();
        }
        let games = root.to_str().unwrap().to_string();
        let t = ti.cur.theme;
        let frame = |draw: &dyn Fn(&mut Frame)| { let mut term = Terminal::new(TestBackend::new(120, 40)).unwrap(); term.draw(|f| draw(f)).unwrap(); term.backend().buffer().clone() };
        let find = |buf: &Buffer, s: &str| -> (u16, u16) {
            let n = s.chars().count();
            (0..40u16).find_map(|y| { let row: Vec<&str> = (0..120u16).map(|x| buf[(x, y)].symbol()).collect(); (0..=120 - n).find(|&x| row[x..x + n].concat() == s).map(|x| (x as u16, y)) }).unwrap_or_else(|| panic!("{s:?} is not on the screen"))
        };

        // Hall of Saves: a book (pick, then resume), the wheel, the key bar, the burn page
        let mut lg = LoadGame::new(&games);
        let buf = frame(&|f| lg.draw(f, f.area(), &t));
        let book = |i: u16| click(crate::ui::hallart::X0 as u16 + i * crate::ui::hallart::PITCH as u16 + 2, 20);
        assert!(lg.mouse(&book(1)).is_none());
        assert!(lg.mouse(&click(crate::ui::hallart::X0 as u16 + 5, 20)).is_none(), "the gap between two books");
        let k = lg.mouse(&book(1)).expect("a click on the picked book resumes it");
        let second = match lg.key(k) { Outcome::Done(s) => s, _ => panic!("resume") };
        assert_eq!(lg.mouse(&wheel(20, 20, true)).map(|k| k.code), Some(KeyCode::Right));
        assert!(lg.mouse(&wheel(100, 20, true)).is_none(), "the wheel over the preview does nothing");
        let (x, y) = find(&buf, " d  delete");
        let k = lg.mouse(&click(x + 1, y)).unwrap();
        assert_eq!(k.code, KeyCode::Char('d'));
        lg.key(k);
        let buf = frame(&|f| lg.draw(f, f.area(), &t));
        let (bx, by) = find(&buf, "Burn this book?");
        assert!(lg.mouse(&book(0)).is_none() && lg.mouse(&click(bx, by)).is_none(), "only No / Yes take clicks");
        let k = lg.mouse(&click(bx, by - 1 + crate::ui::hallart::BURN_ROWS.0)).unwrap(); // No
        assert_eq!(k.code, KeyCode::Esc);
        lg.key(k);
        frame(&|f| lg.draw(f, f.area(), &t));
        lg.key(pointer::key(KeyCode::Char('d')));
        frame(&|f| lg.draw(f, f.area(), &t));
        let k = lg.mouse(&click(bx + 1, by + crate::ui::hallart::BURN_ROWS.1)).unwrap(); // Yes (the row under the label)
        lg.key(k);
        assert!(!root.join(&second).exists() && root.join(".trash").exists(), "Yes moved the picked book to .trash");
        let (x, y) = find(&buf, " esc ");
        frame(&|f| lg.draw(f, f.area(), &t));
        assert_eq!(lg.mouse(&click(x + 2, y)).map(|k| k.code), None, "the bar shows the message now");
        // the hand over a save book (shot)
        let shelf_dir = std::env::var("LB_SHELF").unwrap_or(games.clone());
        let lg2 = LoadGame::new(&shelf_dir);
        let mut p = Pointer::default();
        p.event(&moved(crate::ui::hallart::X0 as u16 + crate::ui::hallart::PITCH as u16 + 2, 22));
        let with_hand = frame(&|f| { f.render_widget(Block::default().style(t.base()), f.area()); lg2.draw(f, f.area(), &t); p.draw(f.buffer_mut(), &t) });
        assert_eq!(with_hand[(p.x + 1, p.y)].fg, Color::Rgb(11, 13, 28));
        if let Ok(dir) = std::env::var("LB_SHOTS") { std::fs::write(format!("{dir}/mouse_load_120x40.html"), html(&with_hand)).unwrap(); }

        // Character Forge: tiles, cloak swatches, fields, rating, the key bar, the wheel
        let mut ng = NewGame::new(world_ids(), "cyber_world", load_pair, &games);
        let tt = ng.theme();
        let buf = frame(&|f| ng.draw(f, f.area(), &tt));
        let (gx, gy) = find(&buf, "┏━━━━━━━━━━┓"); // the picked tile's frame: tile 2 (cyber_world) of the grid
        let (gx, gy) = (gx - 2 * crate::ui::hallart::SLOT_W, gy);
        let tile = |i: u16| click(gx + i * crate::ui::hallart::SLOT_W + 4, gy + 2);
        assert!(ng.mouse(&tile(4)).is_none());
        assert_eq!(ng.result().world.as_deref(), Some(world_ids()[4].as_str()));
        assert_eq!(ng.mouse(&wheel(gx + 3, gy + 2, true)).map(|k| k.code), Some(KeyCode::Right));
        let (sx, sy) = find(&buf, "██");
        ng.mouse(&click(sx + 8, sy)); // third swatch
        assert_eq!(ng.result().cloak, "azure");
        let (x, y) = find(&buf, " c  cloak");
        ng.mouse(&click(x + 1, y));
        assert_eq!(ng.result().cloak, "verdant");
        let k = ng.mouse(&tile(4)).expect("a click on the picked tile goes on");
        ng.key(k);
        let buf = frame(&|f| ng.draw(f, f.area(), &tt));
        let (x, y) = find(&buf, "Story pitch");
        ng.mouse(&click(x + 3, y + 1));
        ng.key(pointer::key(KeyCode::Char('x')));
        let (x, y) = find(&buf, "Mature 18+");
        ng.mouse(&click(x, y));
        assert_eq!((ng.result().pitch.as_str(), ng.result().rating.as_str()), ("x", "mature-18"));
        let (x, y) = find(&buf, "Standard");
        ng.mouse(&click(x, y));
        assert_eq!(ng.result().rating, "standard");
        let (x, y) = find(&buf, " ⏎  next");
        let k = ng.mouse(&click(x + 4, y)).unwrap(); // `⏎ next` = a step on, wherever the focus is
        ng.key(k);
        let buf = frame(&|f| ng.draw(f, f.area(), &tt));
        let (x, y) = find(&buf, "Personality");
        ng.mouse(&click(x, y));
        ng.key(pointer::key(KeyCode::Char('q')));
        assert_eq!(ng.result().hero[4].1, "q");
        ng.mouse(&wheel(x, y, false));
        ng.key(pointer::key(KeyCode::Char('l')));
        assert_eq!(ng.result().hero[3].1, "l", "the wheel walks the fields");
        let (x, y) = find(&buf, " esc  back");
        let k = ng.mouse(&click(x + 1, y)).unwrap();
        ng.key(k);
        let buf = frame(&|f| ng.draw(f, f.area(), &tt));
        assert!(buf.content().iter().any(|c| c.symbol() == "S") && find(&buf, "Story pitch").1 > 0, "esc went a step back");

        // Settings: rows, storyteller options, ◂ value ▸ rows, the border keys, the wheel
        let mut st = Settings::new(&Config::default());
        let buf = frame(&|f| st.draw(f, f.area(), &t));
        let (x, y) = find(&buf, "AWS Bedrock");
        st.mouse(&click(x, y));
        let buf = frame(&|f| st.draw(f, f.area(), &t));
        let (x, y) = find(&buf, "AWS region");
        st.mouse(&click(x, y + 1));
        st.key(pointer::key(KeyCode::Char('9')));
        let buf = frame(&|f| st.draw(f, f.area(), &t));
        find(&buf, "us-east-19");
        for _ in 0..9 { st.mouse(&wheel(60, 20, true)); }
        let buf = frame(&|f| st.draw(f, f.area(), &t));
        let (x, y) = find(&buf, "On, with the pointer hand");
        let k = st.mouse(&click(x + 3, y)).unwrap();
        st.key(k);
        let buf = frame(&|f| st.draw(f, f.area(), &t));
        let (x, y) = find(&buf, "On, no pointer hand");
        let k = st.mouse(&click(x - 2, y)).unwrap(); // the ◂ end steps back
        assert_eq!(k.code, KeyCode::Left);
        st.key(k);
        let buf = frame(&|f| st.draw(f, f.area(), &t));
        find(&buf, "On, with the pointer hand");
        let (x, y) = find(&buf, "ctrl+s save");
        assert_eq!(st.mouse(&click(x + 10, y)).map(|k| (k.code, k.modifiers)), Some((KeyCode::Char('s'), KeyModifiers::CONTROL)));
        assert!(st.mouse(&click(x + 11, y)).is_none());
        let (x, y) = find(&buf, "esc cancel");
        let k = st.mouse(&click(x, y)).unwrap();
        assert!(matches!(st.key(k), Outcome::Cancel));
        let _ = std::fs::remove_dir_all(root);
    }

    #[test]
    fn screens_render_at_all_sizes() {
        let id = "wuxia";
        let (scene, _bg) = load_pair(id);
        let t = Theme::for_palette(&scene.palette);
        let ti = Title::new(id);
        // a fake save for Load Game
        let root = std::env::temp_dir().join(format!("lb-render-{}", std::process::id()));
        let g = root.join("ember-road");
        std::fs::create_dir_all(g.join("TURNS")).unwrap();
        std::fs::write(g.join("STATE.md"), "| field | value |\n|---|---|\n| last_turn | T0012 |\n| world_date | 3 Frostmonth, dusk |\n| scene | The river ferry; storm |\n| life_state | alive |\n").unwrap();
        std::fs::write(g.join("CHARACTER.md"), "# CHARACTER — Mara Quill\n").unwrap();
        std::fs::write(g.join("CAMPAIGN.md"), "| genre | Low fantasy; river |\n| content_rating | standard |\n").unwrap();
        std::fs::write(g.join("TURNS/0012.md"), "Rain lashes the deck. The ferryman will not meet your eyes.\n").unwrap();
        let games = root.to_str().unwrap().to_string();
        let cfg = Config::default();

        for (w, h) in [(30u16, 10u16), (60, 18), (80, 24), (120, 40), (200, 60)] {
            shot("title", w, h, |f| { f.render_widget(Block::default().style(t.base()), f.area()); if !crate::ui::hud::too_small(f, &t) { ti.draw(f, 40, None, true) } });
            let mut ng = NewGame::new(world_ids(), "cyber_world", load_pair, &games);
            let tt = ng.theme();
            shot("newgame_world", w, h, |f| { f.render_widget(Block::default().style(tt.base()), f.area()); ng.draw(f, f.area(), &tt) });
            ng.key(k(KeyCode::Enter));
            for c in "The Ember Road".chars() { ng.key(k(KeyCode::Char(c))); }
            ng.key(k(KeyCode::Down));
            ng.key(k(KeyCode::Right));
            shot("newgame_campaign", w, h, |f| { f.render_widget(Block::default().style(tt.base()), f.area()); ng.draw(f, f.area(), &tt) });
            ng.key(k(KeyCode::Enter)); ng.key(k(KeyCode::Enter)); ng.key(k(KeyCode::Enter)); // rating -> difficulty -> pitch -> Hero
            for c in "Mara".chars() { ng.key(k(KeyCode::Char(c))); }
            shot("newgame_hero", w, h, |f| { f.render_widget(Block::default().style(tt.base()), f.area()); ng.draw(f, f.area(), &tt) });
            ng.key(KeyEvent::new_with_kind(KeyCode::Char('n'), KeyModifiers::CONTROL, KeyEventKind::Press));
            shot("newgame_ready", w, h, |f| { f.render_widget(Block::default().style(tt.base()), f.area()); ng.draw(f, f.area(), &tt) });
            let r = ng.result();
            assert_eq!((r.campaign.as_str(), r.rating.as_str(), r.hero[0].1.as_str()), ("The Ember Road", "mature-18", "Mara"));
            let mut lg = LoadGame::new(&games);
            shot("loadgame", w, h, |f| { f.render_widget(Block::default().style(t.base()), f.area()); lg.draw(f, f.area(), &t) });
            lg.key(k(KeyCode::Char('d')));
            shot("loadgame_confirm", w, h, |f| { f.render_widget(Block::default().style(t.base()), f.area()); lg.draw(f, f.area(), &t) });
            lg.key(k(KeyCode::Esc));
            let st = Settings::new(&cfg);
            shot("settings", w, h, |f| { f.render_widget(Block::default().style(t.base()), f.area()); if !crate::ui::hud::too_small(f, &t) { ti.draw(f, 40, None, false) }; st.draw(f, f.area(), &t) });
        }
        let mut lg = LoadGame::new(&games);
        assert!(matches!(lg.key(k(KeyCode::Enter)), Outcome::Done(ref s) if s == "ember-road"));
        let _ = std::fs::remove_dir_all(root);
    }

    /// §5 HD title: the scene goes out as one Sixel with holes over the text / chip cells, the cells
    /// under it stay frozen, later frames re-send only the rows that changed, an overlay leaves HD.
    /// SIXEL_PROOF_DIR=<dir> writes a PNG of the decoded stream.
    #[test]
    fn title_hd() {
        use crate::art::sixel::tests::decode;
        let mut ti = Title::new("wuxia");
        ti.cur.tick(0, 0);
        *ti.hd.borrow_mut() = crate::art::sixel::Layer::with(Some((10, 20)), 256);
        let t = ti.cur.theme;
        let mut term = Terminal::new(TestBackend::new(120, 40)).unwrap();
        let mut draw = |ti: &Title, frame: u64, ok: bool| {
            term.draw(|f| { f.render_widget(Block::default().style(t.base()), f.area()); ti.draw(f, frame, None, ok) }).unwrap();
            term.backend().buffer().clone()
        };
        let b1 = draw(&ti, 40, true);
        let (bytes, left) = ti.hd.borrow_mut().flush();
        assert!(!left && bytes.starts_with("\x1b7\x1b[1;1H\x1bP") && bytes.contains("\"1;1;940;780"), "one full image: 94x39 cells at 10x20 px");
        let img = decode(&bytes[bytes.find("\x1bP").unwrap()..bytes.rfind("\x1b\\").unwrap() + 2]);
        assert_eq!((img[0].len(), img.len()), (940, 780));
        assert_eq!(hd_geom(Rect::new(0, 0, 94, 39), (10, 20), (96, 48)), (9, 105, 87, 940, 780), "scale 9: 96x48 art -> 864x432 px");
        let holes = ti.hd.borrow().holes.clone();
        assert!(holes.len() > 100, "hero line + carousel cells");
        // every text cell is fully open; a hole grows by < 1 art px (9 device px) around it, no further
        for y in 0..39usize {
            for x in 0..94usize {
                let open = (0..20).all(|v| (0..10).all(|u| img[y * 20 + v][x * 10 + u].is_none()));
                let near = holes.iter().any(|&(hx, hy)| (hx as usize).abs_diff(x) <= 1 && (hy as usize).abs_diff(y) <= 1);
                assert!(if holes.contains(&(x as u16, y as u16)) { open } else { near || img[y * 20 + 10][x * 10 + 5].is_some() }, "cell {x},{y}");
            }
        }
        let rows: Vec<String> = (0..39).map(|y| (0..94).map(|x| b1[(x, y)].symbol().to_string()).collect()).collect();
        let row = rows.iter().position(|l| l.contains('\u{201c}') && l.contains('\u{201d}'));
        assert_eq!(row, Some(5), "hero line whole, not typed, just under the HD logo (2x, 33 art px at 2 px)");
        if let Ok(dir) = std::env::var("SIXEL_PROOF_DIR") {
            let flat: Vec<u8> = img.iter().flatten().flat_map(|p| { let (r, g, b) = p.unwrap_or((255, 0, 255)); [r, g, b] }).collect();
            image::save_buffer(format!("{dir}/rs_title_hd.png"), &flat, 940, 780, image::ColorType::Rgb8).unwrap();
        }
        let b2 = draw(&ti, 42, true);
        assert_eq!(b1, b2, "cells frozen under the image");
        let (part, left) = ti.hd.borrow_mut().flush();
        assert!(!left && part.contains("\x1bP") && part.len() < bytes.len() / 2, "only the changed rows: {} of {} bytes", part.len(), bytes.len());
        draw(&ti, 43, true);
        assert_eq!(ti.hd.borrow_mut().flush(), (String::new(), false), "8 fps: odd frames send nothing");
        if let Ok(dir) = std::env::var("SIXEL_PROOF_DIR") {
            // perf: 160 ticks = 10 s of the title at 120x40, grid + diff + encode
            let mut pt = crate::art::sixel::Painter::default();
            let (sa, t0, mut n, mut sent) = (Rect::new(0, 0, 94, 39), std::time::Instant::now(), 0usize, 0);
            for frame in 100..260u64 {
                ti.cur.tick(62, frame);
                if frame % crate::art::sixel::EVERY != 0 { continue; }
                let (g, xb, yb) = scene_hd(&ti.cur, sa, frame, (10, 20), &holes);
                let s = pt.paint(0, 0, g, xb, yb, 20, 256);
                n += s.len();
                sent += !s.is_empty() as usize;
            }
            let ms = t0.elapsed().as_secs_f64() * 1000.0;
            std::fs::write(format!("{dir}/rs_perf_title.txt"), format!("title 120x40: {:.2} ms per HD frame, {:.2}% of a core, {sent}/80 frames sent, {} KB/s, full image {} bytes\n", ms / 80.0, ms / 100.0, n / 10 / 1024, bytes.len())).unwrap();
        }
        draw(&ti, 44, false); // Settings overlay
        assert_eq!(ti.hd.borrow_mut().flush(), (String::new(), true), "leaving HD -> one full repaint");
    }

    /// Stage 2 title: Diorama + Carousel + Lore Book at 120x40 / 80x24 / 50x15 + mid-dissolve.
    #[test]
    fn title_v2_renders() {
        let mut ti = Title::new("wuxia");
        ti.cur.tick(0, 0); // first tick: idle line 0 starts typing
        assert_eq!((crate::ui::hud::dissolve_rank(0, 0), crate::ui::hud::dissolve_rank(1, 0), crate::ui::hud::dissolve_rank(0, 1)), (60877, 60994, 36218));
        ti.sel = 1;
        let text = |buf: &Buffer| (0..buf.area.height).map(|y| (0..buf.area.width).map(|x| buf[(x, y)].symbol().to_string()).collect::<String>() + "\n").collect::<String>();
        let render = |ti: &Title, w: u16, h: u16, wipe: Option<f64>, name: &str| {
            let mut term = Terminal::new(TestBackend::new(w, h)).unwrap();
            let t = ti.cur.theme;
            term.draw(|f| { if !crate::ui::hud::too_small(f, &t) { f.render_widget(Block::default().style(t.base()), f.area()); ti.draw(f, 37, wipe, true) } }).unwrap();
            if let Ok(dir) = std::env::var("LB_SHOTS") {
                std::fs::write(format!("{dir}/{name}.html"), html(term.backend().buffer())).unwrap();
            }
            term.backend().buffer().clone()
        };
        let b = render(&ti, 120, 40, None, "title2_120x40");
        let s = text(&b);
        for want in ["II.  Continue the Story", "IV.  Close the Book", "OREBOUND", "a text RPG", "WUXIA", "◂", "▸", "~ ❦ ~", " world "] {
            assert!(s.contains(want), "120x40 missing {want:?}");
        }
        assert_eq!(b[(94, 20)].bg, pixfont::SPINE); // page = right 26 cols, spine first
        assert!(b[(118, 21)].bg == pixfont::RIBBON && b[(118, 22)].bg == pixfont::RIBBON); // ribbon at the selected chapter (II)
        // the longest chapter label (II, 23 chars from page col 1) ends before the ribbon (cols w-2..w-1)
        assert!(b[(117, 21)].symbol() == "y" && b[(117, 21)].bg != pixfont::RIBBON);
        let b = render(&ti, 80, 24, None, "title2_80x24");
        let s = text(&b);
        assert!(s.contains("I.   Begin a New Tale") && s.contains("OREBOUND"), "80x24 page band");
        assert_eq!(b[(0, 16)].bg, pixfont::SPINE); // band = 7 rows above the key row
        let b = render(&ti, 50, 15, None, "title2_50x15");
        assert!(text(&b).contains("ENLARGE THE TERMINAL"));
        // ◂ / ▸ keeps the carousel order and wraps; mid-dissolve frame still renders
        ti.switch(1, 30);
        assert_eq!(ti.cur.id, "action_fantasy"); // wuxia is last in sorted order
        render(&ti, 120, 40, Some(0.35), "title2_dissolve");
        ti.switch(-1, 30);
        assert_eq!(ti.cur.id, "wuxia");
        for (w, h) in [(60u16, 20u16), (100, 24), (200, 60)] { render(&ti, w, h, Some(0.7), "title2_misc"); }
    }

    /// lpc-everywhere.md (python title.demo twin): the logo shrinks, then hides, rather than cover the hero's head;
    /// an LPC hero for every world acting each chapter at 1x; chips 8x6 px; the camera keeps the hero's feet put.
    /// LB_SHOTS=<dir>: every world's title at 160x48 as HTML (title_lpc_<world>.html).
    #[test]
    fn lpc_title() {
        assert_eq!((logo_scale(160, 100), logo_scale(120, 84), logo_scale(90, 44), logo_scale(112, usize::MAX / 2)), (2, 1, 0, 2));  // BOOKRPG: / LOREBOUND (9 letters wide) fits 2x at 112 cols
        assert_eq!((view_foot(92), view_foot(76), view_foot(44)), (76, 60, 52));
        assert_eq!(crate::art::lpc_words::heroes().len(), 10);
        for id in world_ids() {
            let w = World::new(&id, 0);
            let (cx, fl) = w.stand;
            assert!(32 <= cx && cx <= w.bg.width as i64 - 32 && FEET_ROW <= fl && fl < w.bg.height as i64, "{id} {cx},{fl}");
            let chip = chip_for(&id);
            assert_eq!((chip[0].len(), chip.len()), (8, 6), "{id} chip");
            if crate::art::lpc::available() {
                for anim in ["settings", "new_game", "load_game", "quit"] {
                    let f = hero_frame(&id, anim, 7).unwrap();
                    let n = f.iter().filter(|c| c[3] >= 128).count();
                    assert!(f.len() == 64 * 64 && 500 < n && n < 2600, "{id}/{anim} {n}");
                }
                let g = w.scene(0);
                let bg = w.bg.current();
                let (x, y) = (cx as usize, fl as usize);
                assert!(g[y][x] != Some(bg[y][x]) || g[y - 20][x] != Some(bg[y - 20][x]), "{id}: hero not drawn");
                let v = camera(&g, 120, 80, cx, fl, 64);
                assert!(v[64][60] == g[y][x] || (v.len(), v[0].len()) == (80, 120));
            }
            if let Ok(dir) = std::env::var("LB_SHOTS") {
                let mut ti = Title::new(&id);
                ti.cur.tick(0, 0);
                let sizes: &[(u16, u16, &str)] = match id.as_str() { "action_fantasy" => &[(160, 48, ""), (120, 40, "120x40-")], "horror" => &[(160, 48, ""), (90, 30, "narrow-")], _ => &[(160, 48, "")] };
                for &(w, h, tag) in sizes {
                    let mut term = Terminal::new(TestBackend::new(w, h)).unwrap();
                    let t = ti.cur.theme;
                    term.draw(|f| { f.render_widget(Block::default().style(t.base()), f.area()); ti.draw(f, 40, None, false) }).unwrap();
                    std::fs::write(format!("{dir}/rust-lpc-title-{tag}{id}.json"), crate::ui::hud::cells_json(term.backend().buffer())).unwrap();
                }
            }
        }
    }

    /// display-fixes.md: every title-side screen at the five checked sizes, as text + HTML into LB_SHOTS.
    /// `LB_SHOTS=<dir> LB_SHELF_GAMES=<a COPY of games/> cargo test display_sweep_title -- --ignored`
    #[test]
    #[ignore]
    fn display_sweep_title() {
        let dir = std::env::var("LB_SHOTS").expect("LB_SHOTS");
        let games = std::env::var("LB_SHELF_GAMES").unwrap_or_default();
        let text = |buf: &Buffer| (0..buf.area.height).map(|y| (0..buf.area.width).map(|x| buf[(x, y)].symbol().to_string()).collect::<String>() + "
").collect::<String>();
        let snap = |name: &str, w: u16, h: u16, draw: &dyn Fn(&mut Frame)| {
            let mut term = Terminal::new(TestBackend::new(w, h)).unwrap();
            term.draw(|f| draw(f)).unwrap();
            let b = term.backend().buffer();
            std::fs::write(format!("{dir}/{name}-{w}x{h}.txt"), text(b)).unwrap();
            std::fs::write(format!("{dir}/{name}-{w}x{h}.html"), html(b)).unwrap();
        };
        let bgd = |f: &mut Frame, t: &Theme| { f.render_widget(Block::default().style(t.base()), f.area()); };
        for (w, h) in [(80u16, 24u16), (100, 30), (120, 40), (160, 48), (200, 56), (200, 60)] {
            let mut ti = Title::new("wuxia");
            ti.cur.tick(0, 0);
            let t = ti.cur.theme;
            snap("01-title", w, h, &|f| { if !crate::ui::hud::too_small(f, &t) { bgd(f, &t); ti.draw(f, 37, None, true) } });
            let mut ng = NewGame::new(world_ids(), "wuxia", load_pair, &games);
            ng.tick(0, 3);
            let tt = ng.theme();
            snap("02-newgame", w, h, &|f| { bgd(f, &tt); ng.draw(f, f.area(), &tt) });
            ng.key(k(KeyCode::Right));
            ng.key(k(KeyCode::Right)); // wuxia -> Educational -> All genres
            ng.tick(1, 3);
            let tt = ng.theme();
            snap("03-newgame-allgenres", w, h, &|f| { bgd(f, &tt); ng.draw(f, f.area(), &tt) });
            let mut lg = LoadGame::new(&games);
            for fr in 1..=10 { lg.tick(fr); }
            snap("04-load", w, h, &|f| { bgd(f, &t); lg.draw(f, f.area(), &t) });
            let st = Settings::new(&Config::default());
            snap("05-settings", w, h, &|f| { bgd(f, &t); st.draw(f, f.area(), &t) });
        }
    }

    /// Stage 3: Hall of Saves (shelf, slide-out, preview, empty, burn page) + Character Forge
    /// (tile grid, palette swap, wax seal) at 120x40 and 80x24. LB_SHELF_GAMES = a fixtures
    /// games/ folder for the screenshots; default = a small synthetic one.
    #[test]
    fn stage3_hall_and_forge() {
        let text = |buf: &Buffer| (0..buf.area.height).map(|y| (0..buf.area.width).map(|x| buf[(x, y)].symbol().to_string()).collect::<String>() + "\n").collect::<String>();
        let snap = |name: &str, w: u16, h: u16, draw: &dyn Fn(&mut Frame)| {
            let mut term = Terminal::new(TestBackend::new(w, h)).unwrap();
            term.draw(|f| draw(f)).unwrap();
            if let Ok(dir) = std::env::var("LB_SHOTS") { std::fs::write(format!("{dir}/{name}.html"), html(term.backend().buffer())).unwrap(); }
            term.backend().buffer().clone()
        };
        let root = std::env::temp_dir().join(format!("lb-stage3-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        for (slug, st, camp) in [("ember-road", "last_turn: T0353\nlife_state: alive\nworld_date: 3 Frostmonth; dusk\n", "title: The Ember Road\ngenre: fantasy\n"),
                                 ("silent", "last_turn: T0128\nlife_state: dead [T0128]\n", "title: The Silent Orchard\ngenre: horror\n"),
                                 ("neon", "last_turn: T3221\nlife_state: alive\n", "title: Neon Debt\ngenre: cyberpunk\n")] {
            let d = root.join(slug);
            std::fs::create_dir_all(&d).unwrap();
            std::fs::write(d.join("STATE.md"), st).unwrap();
            std::fs::write(d.join("CAMPAIGN.md"), camp).unwrap();
            std::fs::write(d.join("CHARACTER.md"), "name: Mara Quill\nrole: smuggler\n").unwrap();
        }
        let games = std::env::var("LB_SHELF_GAMES").unwrap_or_else(|_| root.to_str().unwrap().to_string());
        let t = Theme::for_palette(&load_scene("wuxia").palette);
        let bgd = |f: &mut Frame, t: &Theme| { f.render_widget(Block::default().style(t.base()), f.area()); };

        // Hall of Saves
        let mut lg = LoadGame::new(&games);
        for fr in 1..=10 { lg.tick(fr); }
        let b = snap("hall_120x40", 120, 40, &|f| { bgd(f, &t); lg.draw(f, f.area(), &t) });
        let s = text(&b);
        for want in ["HALL OF SAVES", "tale(s)", "Book ", "Turn ", "resume", "delete", "export"] { assert!(s.contains(want), "hall missing {want:?}"); }
        assert!(s.contains("3.2k") || std::env::var("LB_SHELF_GAMES").is_ok());
        lg.key(k(KeyCode::Right));
        lg.tick(14); // 4 frames after the switch: old book half down, new one half up
        snap("hall_slide_120x40", 120, 40, &|f| { bgd(f, &t); lg.draw(f, f.area(), &t) });
        let b = snap("hall_80x24", 80, 24, &|f| { bgd(f, &t); lg.draw(f, f.area(), &t) });
        assert!(text(&b).contains("Book "), "80x24 preview band");
        lg.key(k(KeyCode::Char('d')));
        let b = snap("hall_burn_120x40", 120, 40, &|f| { bgd(f, &t); lg.draw(f, f.area(), &t) });
        let s = text(&b);
        assert!(s.contains("Burn this book?") && s.contains("No") && s.contains("Yes"));
        lg.key(k(KeyCode::Esc));
        let empty = root.join("none");
        std::fs::create_dir_all(&empty).unwrap();
        let lg0 = LoadGame::new(empty.to_str().unwrap());
        let b = snap("hall_empty_120x40", 120, 40, &|f| { bgd(f, &t); lg0.draw(f, f.area(), &t) });
        assert!(text(&b).contains(crate::ui::hallart::EMPTY));
        snap("hall_empty_80x24", 80, 24, &|f| { bgd(f, &t); lg0.draw(f, f.area(), &t) });

        // Character Forge: world grid (title's world preselected), hero + cloak swap, begin + seal
        let mut ng = NewGame::new(world_ids(), "wuxia", load_pair, &games);
        assert_eq!(ng.result().world.as_deref(), Some("wuxia"));
        ng.tick(0, 3);
        let tt = ng.theme();
        let b = snap("forge_world_120x40", 120, 40, &|f| { bgd(f, &tt); ng.draw(f, f.area(), &tt) });
        let s = text(&b);
        assert!(s.contains("YOUR HERO") && s.contains("WUXIA") && s.contains("STEP 1/4"), "forge world");
        // player-assets: 📌 under the pedestal (ctrl+o): a hero picture kept in memory for the campaign's first save
        assert!(s.contains("import your hero's look"), "forge pin\n{s}");
        ng.key(crate::ui::pointer::ctrl('o'));
        let d = ng.art.as_mut().expect("ctrl+o opens the import dialog");
        assert_eq!(d.tag(), "hero");
        d.paste_text(&crate::art::assetui::tests::fixture("figure_white.png"));
        while d.busy() { d.tick(); std::thread::sleep(std::time::Duration::from_millis(10)); }
        ng.key(k(KeyCode::Enter));
        if crate::art::lpc::available() {
            // lpc-look.md: a hero picture is LOOK rows on the forge's LPC hero (no pixels); ctrl+l adjusts them
            assert!(ng.art.is_none() && ng.hero_art.as_ref().is_some_and(|p| !p.look.is_empty()), "pending hero look");
            let b = snap("forge_art_120x40", 120, 40, &|f| { bgd(f, &tt); ng.draw(f, f.area(), &tt) });
            assert!(text(&b).contains("hero look kept"), "{}", text(&b));
            ng.key(crate::ui::pointer::ctrl('l'));
            let b = snap("forge_look_120x40", 120, 40, &|f| { bgd(f, &tt); ng.draw(f, f.area(), &tt) });
            assert!(ng.look.is_some() && text(&b).contains("YOUR HERO'S LOOK — new hero"), "{}", text(&b));
            ng.key(k(KeyCode::Esc));
            assert!(ng.look.is_none() && ng.hero_art.is_some());
        } else {
            ng.key(k(KeyCode::Esc));
        }
        snap("forge_world_80x24", 80, 24, &|f| { bgd(f, &tt); ng.draw(f, f.area(), &tt) });
        ng.key(k(KeyCode::Right)); // wuxia is last -> Educational (educational-genre.md), then own world (noise tile)
        let b = snap("forge_edu_120x40", 120, 40, &|f| { bgd(f, &tt); ng.draw(f, f.area(), &tt) });
        assert!(text(&b).contains("EDUCATIONAL") && text(&b).contains("Kids (8-12)"), "forge educational\n{}", text(&b));
        ng.key(k(KeyCode::Right));
        snap("forge_own_120x40", 120, 40, &|f| { bgd(f, &tt); ng.draw(f, f.area(), &tt) });
        ng.key(k(KeyCode::Left));
        ng.key(k(KeyCode::Left));
        ng.key(k(KeyCode::Char('c'))); ng.key(k(KeyCode::Char('c'))); // cloak -> azure
        ng.key(k(KeyCode::Enter)); ng.key(k(KeyCode::Enter)); ng.key(k(KeyCode::Enter)); ng.key(k(KeyCode::Enter)); ng.key(k(KeyCode::Enter)); // -> Hero (campaign, rating, difficulty, pitch)
        for c in "Lin Shuyue".chars() { ng.key(k(KeyCode::Char(c))); }
        ng.key(k(KeyCode::Down));
        for c in "outer disciple".chars() { ng.key(k(KeyCode::Char(c))); }
        ng.key(k(KeyCode::Down));
        for c in "19".chars() { ng.key(k(KeyCode::Char(c))); }
        let b = snap("forge_hero_120x40", 120, 40, &|f| { bgd(f, &tt); ng.draw(f, f.area(), &tt) });
        let s = text(&b);
        assert!(s.contains("Lin Shuyue") && s.contains("outer disciple · 19") && s.contains("[██]"), "forge hero");
        snap("forge_hero_80x24", 80, 24, &|f| { bgd(f, &tt); ng.draw(f, f.area(), &tt) });
        let ctrl_n = KeyEvent::new_with_kind(KeyCode::Char('n'), KeyModifiers::CONTROL, KeyEventKind::Press);
        ng.key(ctrl_n);
        snap("forge_begin_120x40", 120, 40, &|f| { bgd(f, &tt); ng.draw(f, f.area(), &tt) });
        // 80x24: the card is taller than the page -> it scrolls (▾ then ▴), whole card reachable
        let b = snap("forge_begin_80x24", 80, 24, &|f| { bgd(f, &tt); ng.draw(f, f.area(), &tt) });
        assert!(text(&b).contains("Ready to begin") && text(&b).contains("▾"), "80x24 card top");
        ng.key(k(KeyCode::End));
        let b = snap("forge_begin_80x24_end", 80, 24, &|f| { bgd(f, &tt); ng.draw(f, f.area(), &tt) });
        assert!(text(&b).contains("~ ❦ ~") && text(&b).contains("▴"), "80x24 card bottom reachable");
        ng.key(k(KeyCode::Home));
        ng.key(k(KeyCode::Enter));
        ng.tick(0, 6); // k = 3: the seal mid-drop
        let b = snap("forge_seal_120x40", 120, 40, &|f| { bgd(f, &tt); ng.draw(f, f.area(), &tt) });
        let s = text(&b);
        assert!(s.contains("Ready to begin") && s.contains("azure") && !ng.sealed());
        ng.tick(0, 13);
        assert!(ng.sealed() && brief_text(&ng.result()).contains("- age: 19\n") && brief_text(&ng.result()).contains("- cloak colour: azure (cosmetic)"));
        let _ = std::fs::remove_dir_all(root);
    }
}
