//! The title as one pixel picture: the world's LPC place (else its own background), its LPC hero breathing on the
//! stand point, the logo plaque (the TUI's title.rs layers, drawn whole at 1x), and the menu + world switch drawn INTO
//! the scene in the shared gui/ui/font5x7.json (embedded). The GUI zooms it by an integer, nearest only, and extends it
//! to cover the whole pane (the TUI title's camera: a view larger than the art is centred, its edges repeated), so a
//! full screen has no dark bars. Alive as the TUI title: a world background runs its ambient loop (palette colour
//! cycling, DT_MS per title tick; a shipped LPC place is a still picture) and 12 dust motes drift up with a sine sway.
//! Twin: gui/python/lorebound_gui/title.py (same pixels for the same world, tick, selection and pane size; same hit boxes).
//! The TUI's title helpers (world_bg, stand, hero_frame, scene_px, logo_scale) are private to rust/src/ui/title.rs,
//! so this file restates them for the "settings" chapter (no screen FX, no focus dim: that frame has none), and camera /
//! view_foot likewise.
use lorebound_core::art::pixel_scene::{Px, Scene};
type Rgb = (u8, u8, u8);
use lorebound_core::art::{lpc, lpc_words};
use lorebound_core::ui::pixfont::{self, lerp};
use lorebound_core::ui::{screens, title};
use std::collections::{HashMap, HashSet};
use std::sync::OnceLock;

const FEET_ROW: i64 = 61; // LPC frame row of the feet
const HERO_H: usize = 51; // title.rs HERO_H
const VIEW_FOOT: usize = 16; // title.rs VIEW_FOOT
pub const MENU: [(&str, &str); 4] = [("new", "NEW GAME"), ("load", "LOAD GAME"), ("settings", "SETTINGS"), ("quit", "QUIT")];
pub const CREAM: Rgb = (0xf3, 0xe9, 0xd2);
const SHADOW: Rgb = (0x12, 0x0b, 0x10);
const PLAQUE: Rgb = (0x14, 0x0e, 0x1c);
const MOTE: Rgb = (0xff, 0xf4, 0xd6); // rust ui/title.rs MOTE
const DT_MS: u64 = 62; // scene_view DT_MS: one title tick of the background's ambient loop

fn font() -> &'static HashMap<char, Vec<Vec<bool>>> {
    static F: OnceLock<HashMap<char, Vec<Vec<bool>>>> = OnceLock::new();
    F.get_or_init(|| {
        let v: serde_json::Value = serde_json::from_str(crate::FONT5X7).expect("font5x7.json");
        v.as_object().unwrap().iter().filter(|(k, _)| k.as_str() != "_").map(|(k, g)| {
            (k.chars().next().unwrap(), g.as_str().unwrap().split('/').map(|r| r.chars().map(|c| c == '1').collect()).collect())
        }).collect()
    })
}

/// The title worlds in carousel order (title.rs world_ids = the lpc_heroes.json keys, sorted).
pub fn worlds() -> Vec<String> {
    let mut v: Vec<String> = lpc_words::heroes().keys().cloned().collect();
    v.sort();
    v
}

fn scene_of(world: &str) -> Option<Scene> { Scene::from_json(title::scene_json(world)).ok() }

/// The world's one-line character (the New Game hint, the title's caption).
pub fn hint(world: &str) -> String { scene_of(world).map(|s| s.character).unwrap_or_default() }

/// Hit boxes in art px: (action, x0, y0, x1, y1). Menu items left of the hero (vertically centred), the world switch
/// "< NAME >" bottom right; actions: new / load / settings / quit / prev / next.
pub fn layout(w: i64, h: i64, world: &str) -> Vec<(&'static str, i64, i64, i64, i64)> {
    let s = if h >= 150 { 2 } else { 1 };
    let (step, n) = (12 * s, MENU.len() as i64);
    let y0 = (h - (n * 7 * s + (n - 1) * 5 * s)).div_euclid(2) + 4 * s;
    let x0 = 11 * s;
    let mut out: Vec<_> = MENU.iter().enumerate().map(|(i, (k, label))| {
        let i = i as i64;
        (*k, x0 - 8 * s, y0 + i * step - 2 * s, x0 + label.len() as i64 * 6 * s + s, y0 + i * step + 9 * s)
    }).collect();
    let name = format!("< {} >", lorebound_core::world_name(world).to_uppercase());
    let len = name.chars().count() as i64;
    let (tx, ty) = (w - len * 6 - 6, h - 13);
    out.push(("prev", tx - 2, ty - 2, tx + 6, ty + 9));
    out.push(("next", tx + (len - 1) * 6 - 1, ty - 2, tx + len * 6 + 1, ty + 9));
    out
}

/// s in the 5x7 font at (x, y), scale x scale px per font px, with a 1-font-px drop shadow.
pub fn text(img: &mut [Vec<Px>], x: i64, y: i64, s: &str, col: Rgb, scale: i64) {
    let f = font();
    let mut lit = HashSet::new();
    for (i, ch) in s.chars().enumerate() {
        for (r, row) in f.get(&ch).unwrap_or(&f[&' ']).iter().enumerate() {
            for (c, &bit) in row.iter().enumerate() {
                if bit {
                    for dy in 0..scale { for dx in 0..scale { lit.insert((x + (i as i64 * 6 + c as i64) * scale + dx, y + r as i64 * scale + dy)); } }
                }
            }
        }
    }
    let (h, w) = (img.len() as i64, img.first().map_or(0, |r| r.len()) as i64);
    for &(px, py) in &lit {
        let (sx, sy) = (px + scale, py + scale);
        if !lit.contains(&(sx, sy)) && (0..h).contains(&sy) && (0..w).contains(&sx) { img[sy as usize][sx as usize] = Some(SHADOW); }
    }
    for &(px, py) in &lit {
        if (0..h).contains(&py) && (0..w).contains(&px) { img[py as usize][px as usize] = Some(col); }
    }
}

fn shade(img: &mut [Vec<Px>], x0: i64, y0: i64, x1: i64, y1: i64, to: Rgb, t: f64) {
    let (h, w) = (img.len() as i64, img.first().map_or(0, |r| r.len()) as i64);
    for y in y0.max(0)..y1.min(h) {
        for x in x0.max(0)..x1.min(w) {
            let p = &mut img[y as usize][x as usize];
            *p = Some(lerp(p.unwrap_or(PLAQUE), to, t));
        }
    }
}

/// The frame of an ambient loop [(ms, grid), ...] showing `ms` into it (Background::tick from 0, as a pure function).
pub fn bg_frame<T>(frames: &[(u32, T)], ms: u64) -> usize {
    let mut ms = ms % frames.iter().map(|f| f.0 as u64).sum::<u64>().max(1);
    for (i, f) in frames.iter().enumerate() {
        if ms < f.0 as u64 { return i; }
        ms -= f.0 as u64;
    }
    0
}

/// The integer zoom of the title art in a pw x ph pane (1..6): the largest that shows the whole art.
pub fn zoom(iw: usize, ih: usize, pw: usize, ph: usize) -> usize {
    if iw == 0 || ih == 0 { 1 } else { (pw / iw).min(ph / ih).clamp(1, 6) }
}

/// rust ui/title.rs camera (private there): a w x h px window of img at 1x, art column cx on the centre column, art
/// row `foot` on view row vf, clamped to the art (a view larger than the art is centred, edges repeated).
fn camera(img: &[Vec<Px>], w: usize, h: usize, cx: i64, foot: i64, vf: usize) -> Vec<Vec<Px>> {
    let (ih, iw, w, h) = (img.len() as i64, img[0].len() as i64, w as i64, h as i64);
    let ox = if w <= iw { (cx - w / 2).min(iw - w).max(0) } else { (iw - w).div_euclid(2) };
    let oy = if h <= ih { (foot - vf as i64).min(ih - h).max(0) } else { (ih - h).div_euclid(2) };
    let xs: Vec<usize> = (0..w).map(|x| (x + ox).clamp(0, iw - 1) as usize).collect();
    (0..h).map(|y| { let r = &img[(y + oy).clamp(0, ih - 1) as usize]; xs.iter().map(|&x| r[x]).collect() }).collect()
}

/// rust ui/title.rs view_foot (private there).
fn view_foot(h: usize) -> usize { h.saturating_sub(VIEW_FOOT).max((h + 8).min(HERO_H + 2)) }

/// (H x W rows, zoom): the place + hero (a world background on its ambient frame for tick t), extended by the camera
/// to cover a pw x ph pane at the zoom, the motes, the logo, the menu (item `sel` lit) and the world switch. No pane
/// size (0): the art alone at zoom 1. Empty without assets/lpc.
pub fn scene(world: &str, t: u64, sel: usize, pw: usize, ph: usize) -> (Vec<Vec<Px>>, usize) {
    let (Some(spec), true) = (lpc_words::hero_spec(world), lpc::available()) else { return (vec![], 1) };
    let place = lpc_words::heroes().get(world).and_then(|h| h["place"].as_str()).and_then(lpc::place);
    let (mut g, cx, floor): (Vec<Vec<Px>>, i64, i64) = match place {
        Some(p) => (p.px.iter().map(|r| r.iter().map(|&c| Some(c)).collect()).collect(), p.cx as i64, p.floor as i64),
        None => {
            let bg = lorebound_core::load_background(world);
            let px = scene_of(world).map(|s| s.anims["settings"].frames[0].px.clone()).unwrap_or_default();
            let feet = px.iter().rposition(|r| r.iter().any(Option::is_some)).unwrap_or(0) as i64;
            let cx = bg.anchor.0 as i64 + px.first().map_or(0, |r| r.len()) as i64 / 2;
            let i = bg_frame(&bg.frames, t * DT_MS); // the ambient loop (palette colour cycling)
            (bg.frames[i].1.iter().map(|r| r.iter().map(|&c| Some(c)).collect()).collect(), cx, bg.anchor.1 as i64 + feet)
        }
    };
    // title.rs hero_frame("settings", t): idle breathes (frame 1 for 10 of every 48 ticks), else walk frame 0
    let (row, col) = if lpc_words::drawable(&spec, "idle") { ("idle", (t % 48 < 10) as usize) } else { ("walk", 0) };
    let hero = lpc::frame(&spec, row, "down", col);
    let (x0, y0) = (cx - 32, floor - FEET_ROW);
    for (i, c) in hero.iter().enumerate() {
        let (x, y) = (x0 + (i % lpc::FRAME) as i64, y0 + (i / lpc::FRAME) as i64);
        if c[3] >= 128 && y >= 0 && (y as usize) < g.len() && x >= 0 && (x as usize) < g[y as usize].len() {
            g[y as usize][x as usize] = Some((c[0], c[1], c[2]));
        }
    }
    let mut z = 1;
    if pw > 0 && ph > 0 {
        z = zoom(g[0].len(), g.len(), pw, ph);
        let (cw, ch) = (pw.div_ceil(z), ph.div_ceil(z));
        g = camera(&g, cw, ch, cx, floor, view_foot(ch));
    }
    let (w, h) = (g[0].len(), g.len());
    for i in 0..12u32 { // dust motes (rust ui/title.rs scene_pixels): drift up 0.1 px/tick with a sine sway, 50% over
        let s = lorebound_core::ui::hud::fnv1a32(&format!("mote{i}"));
        let y = (((s >> 16) % h as u32) as f64 - t as f64 * 0.1).rem_euclid(h as f64) as usize;
        let x = ((s % w as u32) as i64 + (1.5 * (t as f64 * 0.05 + i as f64).sin()).round_ties_even() as i64).rem_euclid(w as i64) as usize;
        let (x, y) = (x.min(w - 1), y.min(h - 1));
        if let Some(p) = g[y][x] { g[y][x] = Some(lerp(p, MOTE, 0.5)); }
    }
    let acc = screens::world_accent(world);
    let s = [2, 1].into_iter().find(|&s| { let (lw, lh) = pixfont::logo_size(s); w >= lw + 6 && h >= lh + HERO_H + VIEW_FOOT }).unwrap_or(0);
    if s > 0 {
        pixfont::draw_logo(&mut g, ((w - pixfont::logo_size(s).0) / 2) as i64, 2, s, acc, t);
    }
    let boxes = layout(w as i64, h as i64, world);
    let ms = if h >= 150 { 2 } else { 1 };
    for (i, (&(_, x0, y0, x1, y1), (_, label))) in boxes.iter().zip(MENU.iter()).enumerate() {
        let on = i == sel;
        shade(&mut g, x0, y0, x1, y1, PLAQUE, if on { 0.7 } else { 0.5 });
        if on { // the lit item: an accent glow on its backing + the pixel cursor
            shade(&mut g, x0, y0, x1, y1, acc, 0.15);
            text(&mut g, x0 + 2 * ms, y0 + 2 * ms, ">", acc, ms);
        }
        text(&mut g, x0 + 8 * ms, y0 + 2 * ms, label, if on { acc } else { lerp(CREAM, PLAQUE, 0.2) }, ms);
    }
    let name = format!("< {} >", lorebound_core::world_name(world).to_uppercase());
    let (_, px0, py0, _, _) = boxes[boxes.len() - 2];
    shade(&mut g, px0, py0, px0 + 2 + name.chars().count() as i64 * 6 + 3, py0 + 11, PLAQUE, 0.6);
    text(&mut g, px0 + 2, py0 + 2, &name, acc, 1);
    (g, z)
}

/// The scene-matching margin colour: the picture's bottom-left pixel, darkened (the ground runs into the margin).
pub fn letterbox(img: &[Vec<Px>]) -> Rgb {
    img.last().and_then(|r| r.first().copied().flatten()).map_or(PLAQUE, |p| lerp(p, PLAQUE, 0.5))
}
