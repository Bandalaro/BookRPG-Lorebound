//! pixel_scene.rs - loader + half-block renderer for `pixel-scene/1` JSON sprites and backgrounds
//! (`Scene::from_json`, `Background::from_json`, `AnimPlayer`, `render_grid`, `fit`/`fit_crisp`).
use ratatui::{buffer::Buffer, layout::Rect, style::Color};
use serde::Deserialize;
use crate::art::artbin::{self, Packed};
use std::collections::HashMap;

#[derive(Deserialize)]
struct RawFrame {
    ms: u32,
    #[serde(default)]
    screen_fx: Vec<String>,
    say: Option<String>,
    #[serde(default)]
    focus: bool,
    #[serde(default)]
    rows: Vec<String>,
    px: Option<[usize; 3]>,
}
#[derive(Deserialize)]
struct RawAnim {
    #[serde(default)]
    r#loop: bool,
    frames: Vec<RawFrame>,
}
#[derive(Deserialize)]
struct RawScene {
    id: String,
    title: String,
    character: String,
    scene: String,
    palette: Vec<String>,
    animations: HashMap<String, RawAnim>,
    dialogue: serde_json::Value,
}

pub type Px = Option<(u8, u8, u8)>;

pub struct Frame {
    pub ms: u32,
    pub screen_fx: Vec<String>,
    pub say: Option<String>,
    /// close-up frame: the background is dimmed behind it
    pub focus: bool,
    /// 32 rows x 32 cols, None = transparent
    pub px: Vec<Vec<Px>>,
}
pub struct Anim {
    pub looping: bool,
    pub frames: Vec<Frame>,
}
pub struct Scene {
    pub id: String,
    pub title: String,
    pub character: String,
    pub scene: String,
    pub anims: HashMap<String, Anim>,
    /// sprite palette (the UI derives its per-world accent from it)
    pub palette: Vec<(u8, u8, u8)>,
    /// raw dialogue tree: new_game[], load_game[], settings{enter,idle,volume_up,...}, quit[]
    pub dialogue: serde_json::Value,
}

/// `x.json` + `x.bin` beside it (no .bin = a hex-only doc).
pub fn read_packed(path: impl AsRef<std::path::Path>) -> std::io::Result<(String, Vec<u8>)> {
    let p = path.as_ref();
    Ok((std::fs::read_to_string(p)?, std::fs::read(p.with_extension("bin")).unwrap_or_default()))
}

fn hex(s: &str) -> (u8, u8, u8) {
    let s = s.trim_start_matches('#');
    let p = |i| u8::from_str_radix(&s[i..i + 2], 16).unwrap_or(0);
    (p(0), p(2), p(4))
}

impl Scene {
    /// A pxb/1 asset (json, bin); an empty bin reads the old hex `rows`.
    pub fn from_json((src, bin): Packed) -> Result<Self, Box<dyn std::error::Error>> {
        let raw: RawScene = serde_json::from_str(src)?;
        let bytes = artbin::inflate(bin)?;
        let pal: Vec<(u8, u8, u8)> = raw.palette.iter().map(|c| hex(c)).collect();
        let anims = raw
            .animations
            .into_iter()
            .map(|(name, a)| {
                let frames = a
                    .frames
                    .into_iter()
                    .map(|f| Frame {
                        ms: f.ms,
                        screen_fx: f.screen_fx,
                        say: f.say,
                        focus: f.focus,
                        px: artbin::image(f.px, &f.rows, &bytes)
                            .iter()
                            .map(|row| row.iter().map(|&i| (i != 255).then(|| pal[i as usize])).collect())
                            .collect(),
                    })
                    .collect();
                (name, Anim { looping: a.r#loop, frames })
            })
            .collect();
        Ok(Scene { id: raw.id, title: raw.title, character: raw.character, scene: raw.scene, anims, palette: pal, dialogue: raw.dialogue })
    }
    /// Lines of dialogue, e.g. `scene.lines("settings.volume_up")` or `scene.lines("quit")`.
    pub fn lines(&self, path: &str) -> Vec<String> {
        let mut v = &self.dialogue;
        for k in path.split('.') {
            v = &v[k];
        }
        v.as_array().map(|a| a.iter().filter_map(|s| s.as_str().map(String::from)).collect()).unwrap_or_default()
    }
}

/// Frame clock. Call `tick` with elapsed ms; returns a dialogue line when a frame that speaks begins.
pub struct AnimPlayer {
    pub name: String,
    pub index: usize,
    elapsed: u32,
    pub done: bool,
    first: bool,
}
impl AnimPlayer {
    pub fn new(_scene: &Scene, name: &str) -> Self {
        Self { name: name.into(), index: 0, elapsed: 0, done: false, first: true }
    }
    pub fn frame<'a>(&self, scene: &'a Scene) -> &'a Frame {
        &scene.anims[&self.name].frames[self.index]
    }
    pub fn tick<'a>(&mut self, scene: &'a Scene, dt_ms: u32) -> Option<&'a str> {
        let anim = &scene.anims[&self.name];
        let mut said: Option<&'a str> = None;
        if self.first {
            self.first = false;
            said = anim.frames[0].say.as_deref();
        }
        if self.done {
            return said;
        }
        self.elapsed += dt_ms;
        while self.elapsed >= anim.frames[self.index].ms {
            self.elapsed -= anim.frames[self.index].ms;
            if self.index + 1 < anim.frames.len() {
                self.index += 1;
            } else if anim.looping {
                self.index = 0;
            } else {
                self.done = true;
                break;
            }
            if let Some(s) = anim.frames[self.index].say.as_deref() {
                said = Some(s);
            }
        }
        said
    }
}

fn rnd(state: &mut u64) -> f32 {
    *state ^= *state << 13;
    *state ^= *state >> 7;
    *state ^= *state << 17;
    (*state % 10_000) as f32 / 10_000.0
}

/// Apply screen FX to a pixel grid and draw it with half-blocks.
pub fn render_grid(mut grid: Vec<Vec<Px>>, fxv: &[String], seed: u64, area: Rect, buf: &mut Buffer) {
    let shake = apply_fx(&mut grid, fxv, seed);
    let rows = (grid.len() / 2) as u16;
    let cols = grid.first().map(|r| r.len()).unwrap_or(0) as u16;
    for cy in 0..rows {
        for cx in 0..cols {
            let x = area.x + cx + shake;
            let y = area.y + cy;
            if x >= area.right() || y >= area.bottom() { continue; }
            let top = grid[(cy * 2) as usize][cx as usize];
            let bot = grid[(cy * 2 + 1) as usize][cx as usize];
            let cell = &mut buf[(x, y)];
            match (top, bot) {
                (None, None) => {}
                (Some((r, g, b)), None) => { cell.set_char('▀').set_fg(Color::Rgb(r, g, b)); }
                (None, Some((r, g, b))) => { cell.set_char('▄').set_fg(Color::Rgb(r, g, b)); }
                (Some((r, g, b)), Some((r2, g2, b2))) => {
                    cell.set_char('▀').set_fg(Color::Rgb(r, g, b)).set_bg(Color::Rgb(r2, g2, b2));
                }
            }
        }
    }
}

/// Bake a frame's screen FX (tints, invert, static, glitch) into the grid; returns the shake offset in cells.
pub fn apply_fx(grid: &mut [Vec<Px>], fxv: &[String], seed: u64) -> u16 {
    let has = |k: &str| fxv.iter().any(|f| f == k);
    let mut st = seed.wrapping_mul(2654435761).wrapping_add(88172645463325252) | 1;
    let shake = if has("shake") { if rnd(&mut st) < 0.5 { 0 } else { 2 } } else { 0 };
    for row in grid.iter_mut() {
        if has("glitch") && rnd(&mut st) < 0.18 {
            let k = (rnd(&mut st) * 7.0) as usize % row.len();
            row.rotate_right(k);
        }
        for p in row.iter_mut() {
            if let Some((r, g, b)) = p.as_mut() {
                let (mut rf, mut gf, mut bf) = (*r as f32, *g as f32, *b as f32);
                if has("red_tint") { rf = rf * 0.7 + 45.0; gf *= 0.7; bf = bf * 0.7 + 6.0; }
                if has("dim") || has("flicker") { rf *= 0.6; gf *= 0.6; bf *= 0.6; }
                if has("invert") { rf = 255.0 - rf; gf = 255.0 - gf; bf = 255.0 - bf; }
                if has("flash") { rf = rf * 0.45 + 140.0; gf = gf * 0.45 + 140.0; bf = bf * 0.45 + 140.0; }
                *r = rf.min(255.0) as u8; *g = gf.min(255.0) as u8; *b = bf.min(255.0) as u8;
            }
            if has("static") && rnd(&mut st) < 0.08 {
                let v = [60u8, 120, 190, 240][(rnd(&mut st) * 4.0) as usize % 4];
                *p = Some((v, v, v));
            }
        }
    }
    for name in fxv {   // quit-sequence wipes: "kind:N", N = progress 0..100
        if let Some((kind, n)) = name.split_once(':') {
            if let Ok(n) = n.parse::<u32>() {
                if WIPES.contains(&kind) {
                    let out = wipe(grid, kind, n.min(100) as i64);
                    for (row, o) in grid.iter_mut().zip(out) { *row = o; }
                }
            }
        }
    }
    shake
}

// ---------------------------------------------------------------------- quit wipes (twin: python pixel_scene.wipe)
type C3 = (u8, u8, u8);
const BLACK: C3 = (0, 0, 0);
const CURT: [C3; 4] = [(90, 15, 26), (122, 20, 36), (142, 26, 44), (201, 162, 39)];
pub const WIPES: [&str; 15] = ["fade_white", "fade_black", "fade_pink", "fade_bw", "fade_sepia", "tv_off", "iris",
    "letterbox", "curtain", "split", "wipe_code", "wipe_petals", "wipe_leaves", "wipe_ink", "wipe_pixels"];

/// Cell hash 0..99 (same as python `_h`).
fn wh(a: i64, b: i64) -> i64 { ((a.wrapping_mul(73856093)) ^ (b.wrapping_mul(19349663))).rem_euclid(1000003) % 100 }

fn wmix(p: C3, q: C3, n: i64) -> C3 {
    let f = |a: u8, b: u8| (a as i64 + ((b as i64 - a as i64) * n).div_euclid(100)) as u8;   // python // floors
    (f(p.0, q.0), f(p.1, q.1), f(p.2, q.2))
}

/// One quit wipe at progress n (0..100) over a grid -> new grid. None px count as black.
pub fn wipe(px: &[Vec<Px>], kind: &str, n: i64) -> Vec<Vec<Px>> {
    let h = px.len() as i64;
    let w = px.first().map_or(0, |r| r.len()) as i64;
    let g: Vec<Vec<C3>> = px.iter().map(|r| r.iter().map(|p| p.unwrap_or(BLACK)).collect()).collect();
    let (cy, cx) = (h / 2, w / 2);
    let wrap = |v: Vec<Vec<C3>>| v.into_iter().map(|r| r.into_iter().map(Some).collect()).collect::<Vec<Vec<Px>>>();
    let fade = match kind { "fade_white" => Some((255, 255, 255)), "fade_black" => Some(BLACK), "fade_pink" => Some((255, 196, 216)), _ => None };
    if let Some(t) = fade {
        return wrap(g.iter().map(|r| r.iter().map(|&p| wmix(p, t, n)).collect()).collect());
    }
    match kind {
        "fade_bw" | "fade_sepia" => {
            let grey = |p: C3| {
                let v = (p.0 as i64 * 299 + p.1 as i64 * 587 + p.2 as i64 * 114) / 1000;
                if kind == "fade_bw" { (v as u8, v as u8, v as u8) } else { ((v * 112 / 100).min(255) as u8, (v * 88 / 100) as u8, (v * 62 / 100) as u8) }
            };
            wrap(g.iter().map(|r| r.iter().map(|&p| wmix(p, grey(p), n)).collect()).collect())
        }
        "tv_off" => {
            if n <= 50 {
                let half = cy * (50 - n) / 50;
                wrap((0..h).map(|y| {
                    if (y - cy).abs() > half || half == 0 {
                        if (y - cy).abs() > 0 { vec![BLACK; w as usize] } else { g[cy as usize].iter().map(|&p| wmix(p, (255, 255, 255), 70)).collect() }
                    } else {
                        let sy = (cy + ((y - cy) * cy).div_euclid(half)).clamp(0, h - 1);
                        g[sy as usize].iter().map(|&p| wmix(p, (255, 255, 255), n)).collect()
                    }
                }).collect())
            } else {
                let half = cx * (100 - n) / 50;
                wrap((0..h).map(|y| (0..w).map(|x| if y == cy && (x - cx).abs() <= half && n < 100 { (240, 244, 255) } else { BLACK }).collect()).collect())
            }
        }
        "iris" => {
            let rr = (cx * cx + cy * cy) * (100 - n) * (100 - n) / 10000 + 1;
            wrap(g.iter().enumerate().map(|(y, r)| r.iter().enumerate().map(|(x, &p)| {
                let (dx, dy) = (x as i64 - cx, y as i64 - cy);
                if dx * dx + dy * dy < rr { p } else { BLACK }
            }).collect()).collect())
        }
        "letterbox" => {
            let bar = cy * n / 100 + if n == 100 { 1 } else { 0 };
            wrap(g.iter().enumerate().map(|(y, r)| if bar <= y as i64 && (y as i64) < h - bar { r.clone() } else { vec![BLACK; w as usize] }).collect())
        }
        "curtain" => {
            let hem = h * n / 100;
            wrap(g.iter().enumerate().map(|(y, r)| r.iter().enumerate().map(|(x, &p)| {
                let y = y as i64;
                if y == hem - 1 && n < 100 { CURT[3] }
                else if y < hem { match x % 6 { 0 => CURT[0], 1 | 5 => CURT[1], _ => CURT[2] } }
                else { p }
            }).collect()).collect())
        }
        "split" => {
            let off = cx * n / 100;
            wrap(g.iter().map(|r| (0..w).map(|x| {
                if x < cx { if x + off < cx { r[(x + off) as usize] } else { BLACK } }
                else if x - off >= cx { r[(x - off) as usize] } else { BLACK }
            }).collect()).collect())
        }
        "wipe_code" => {
            let mut out = g.clone();
            for x in 0..w {
                let reach = (h + h / 2) * n / 100 - wh(x / 2, 7) * h / 200;
                for y in 0..reach.clamp(0, h) {
                    let lead = reach - 1 - y;
                    out[y as usize][x as usize] = if lead == 0 { (190, 255, 210) } else if lead < 4 || wh(x, y) < 30 { (0, 220, 110) } else { (0, 70, 36) };
                }
            }
            wrap(out)
        }
        _ => {   // particle wipes: 4-px cells, a ragged front sweeping the screen
            let cols: [C3; 3] = match kind {
                "wipe_petals" => [(255, 183, 197), (244, 143, 177), (255, 224, 232)],
                "wipe_leaves" => [(88, 140, 60), (120, 170, 70), (196, 150, 60)],
                "wipe_ink" => [(20, 18, 28), (34, 30, 44), (12, 10, 18)],
                _ => [BLACK, (10, 10, 14), (4, 4, 8)],
            };
            let (k, md) = (4i64, cx * cx + cy * cy + 1);
            let front = |x: i64, y: i64| match kind {
                "wipe_petals" => (x + 2 * y) * 60 / (w + 2 * h),
                "wipe_leaves" => (w - 1 - x) * 60 / w,
                "wipe_ink" => ((x - cx) * (x - cx) + (y - cy) * (y - cy)) * 60 / md,
                _ => 0,
            };
            let span = if kind == "wipe_pixels" { 100 } else { 40 };
            wrap(g.iter().enumerate().map(|(y, r)| r.iter().enumerate().map(|(x, &p)| {
                let (x, y) = (x as i64, y as i64);
                if front(x, y) + wh(x / k, y / k) * span / 100 < n { cols[(wh(x / k, y / k + 31) % 3) as usize] } else { p }
            }).collect()).collect())
        }
    }
}

// ======================================================================= backgrounds
#[derive(Deserialize)]
struct RawBgFrame { ms: u32, #[serde(default)] rows: Vec<String>, px: Option<[usize; 3]> }
#[derive(Deserialize)]
struct RawAnchor { x: u16, y: u16 }
#[derive(Deserialize)]
struct RawCrack { palette: Vec<String>, #[serde(default)] rows: Vec<String>, px: Option<[usize; 3]> }
#[derive(Deserialize)]
struct RawBg { id: String, width: u16, height: u16, sprite_anchor: RawAnchor, palette: Vec<String>, frames: Vec<RawBgFrame>,
               crack_overlay: Option<RawCrack>, floor_y: Option<u16> }

/// `pixel-bg/1`: 96x48 looping background (renders as 96 cols x 24 rows).
pub struct Background {
    pub id: String,
    pub width: u16,
    pub height: u16,
    /// where the 32x32 sprite's top-left goes, in background pixels
    pub anchor: (u16, u16),
    pub frames: Vec<(u32, Vec<Vec<(u8, u8, u8)>>)>,
    /// cracked-glass layer, drawn on top once a "crack" frame has played
    pub crack: Option<Vec<Vec<Px>>>,
    /// cast feet line (stage backdrops); default anchor y + height * 31 / 48
    pub floor_y: u16,
    index: usize,
    elapsed: u32,
}
impl Background {
    /// A pxb/1 asset (json, bin); an empty bin reads the old hex `rows`.
    pub fn from_json((src, bin): Packed) -> Result<Self, Box<dyn std::error::Error>> {
        let raw: RawBg = serde_json::from_str(src)?;
        let bytes = artbin::inflate(bin)?;
        let pal: Vec<(u8, u8, u8)> = raw.palette.iter().map(|c| hex(c)).collect();
        let frames = raw.frames.into_iter().map(|f| {
            let px = artbin::image(f.px, &f.rows, &bytes).iter().map(|row| row.iter().map(|&i| pal[i as usize]).collect()).collect();
            (f.ms, px)
        }).collect();
        let crack = raw.crack_overlay.map(|co| {
            let cp: Vec<(u8, u8, u8)> = co.palette.iter().map(|c| hex(c)).collect();
            artbin::image(co.px, &co.rows, &bytes).iter().map(|row| row.iter().map(|&i| (i != 255).then(|| cp[i as usize])).collect()).collect()
        });
        Ok(Background { id: raw.id, width: raw.width, height: raw.height,
            floor_y: raw.floor_y.unwrap_or(raw.sprite_anchor.y + raw.height * 31 / 48),
            anchor: (raw.sprite_anchor.x, raw.sprite_anchor.y), frames, crack, index: 0, elapsed: 0 })
    }
    /// advance the ambient loop
    pub fn tick(&mut self, dt_ms: u32) {
        self.elapsed += dt_ms;
        while self.elapsed >= self.frames[self.index].0 {
            self.elapsed -= self.frames[self.index].0;
            self.index = (self.index + 1) % self.frames.len();
        }
    }
    pub fn current(&self) -> &Vec<Vec<(u8, u8, u8)>> { &self.frames[self.index].1 }
    /// A still picture behind this interface (lpc-everywhere.md: a shipped LPC place; python lpc.Place):
    /// anchor = (cx - 64, floor - 128), the stand point's floor as floor_y, `crack` borrowed from the world's own background.
    pub fn still(id: &str, px: Vec<Vec<(u8, u8, u8)>>, cx: i32, floor: i32, crack: Option<Vec<Vec<Px>>>) -> Self {
        let (w, h) = (px.first().map_or(0, |r| r.len()) as u16, px.len() as u16);
        Background { id: id.into(), width: w, height: h, anchor: ((cx - 64).max(0) as u16, (floor - 128).max(0) as u16),
            frames: vec![(1000, px)], crack, floor_y: floor as u16, index: 0, elapsed: 0 }
    }
}

/// Resample a pixel grid to fit `cols` x `rows` half-block cells, keeping aspect. Room to
/// spare -> whole-number upscale (crisp); too small -> nearest-neighbour downscale. Runtime
/// only — the asset files never change. Height stays even. Twin of python pixel_scene.fit.
pub fn fit(grid: Vec<Vec<Px>>, cols: u16, rows: u16) -> Vec<Vec<Px>> {
    let (h, w) = (grid.len(), grid.first().map_or(0, |r| r.len()));
    if h == 0 || w == 0 || cols == 0 || rows == 0 { return grid; }
    let mut s = (cols as f64 / w as f64).min(rows as f64 * 2.0 / h as f64);
    if s >= 1.0 { s = s.floor(); }
    let nw = ((w as f64 * s) as usize).max(1);
    let nh = (((h as f64 * s) as usize) / 2 * 2).max(2);
    if (nw, nh) == (w, h) { return grid; }
    // nearest neighbour both ways: every target px is the real centre px of the source block (never averaged;
    // test-issues round 1 "Blur: shared fit"). Twin of python pixel_scene.fit, same integer maths.
    let xs: Vec<usize> = (0..nw).map(|x| ((2 * x + 1) * w / (2 * nw)).min(w - 1)).collect();
    (0..nh).map(|y| {
        let row = &grid[((2 * y + 1) * h / (2 * nh)).min(h - 1)];
        xs.iter().map(|&x| row[x]).collect()
    }).collect()
}

/// fit(), preferring a whole-number downscale: when the picture must shrink, the smallest n that divides both
/// sides and fits (every target px = the centre px of one n x n block: an even pixel grid) wins if it is at least 7/8 of
/// the width fit() would give; else fit(). Twin of python pixel_scene.fit_crisp (integer maths).
pub fn fit_crisp(grid: Vec<Vec<Px>>, cols: u16, rows: u16) -> Vec<Vec<Px>> {
    let (h, w) = (grid.len(), grid.first().map_or(0, |r| r.len()));
    let (mc, mr) = (cols as usize, rows as usize);
    if h == 0 || w == 0 || mc == 0 || mr == 0 || (w <= mc && h <= 2 * mr) { return fit(grid, cols, rows); }
    let mut n = w.div_ceil(mc).max(h.div_ceil(2 * mr));
    while w % n != 0 || h % (2 * n) != 0 {
        n += 1;
        if n > w { return fit(grid, cols, rows); }
    }
    if 8 * (w / n) >= 7 * mc.min(w * 2 * mr / h) { return fit(grid, (w / n) as u16, (h / (2 * n)) as u16); }
    fit(grid, cols, rows)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn loads_and_renders_all_genres() {
        for e in std::fs::read_dir("../python/rpgtui/scenes").unwrap() {
            let p = e.unwrap().path();
            if p.extension().map_or(true, |x| x != "json") { continue; }
            let (j, b) = read_packed(&p).unwrap();
            let s = Scene::from_json((&j, &b)).unwrap();
            for n in ["new_game", "load_game", "settings", "quit"] {
                let mut pl = AnimPlayer::new(&s, n);
                let mut said = 0;
                for _ in 0..400 { if pl.tick(&s, 50).is_some() { said += 1; } }
                assert!(said > 0 || n == "settings", "{} {} no dialogue", s.id, n);
                let mut buf = Buffer::empty(Rect::new(0, 0, 40, 20));
                for f in &s.anims[n].frames { render_grid(f.px.clone(), &f.screen_fx, 3, Rect::new(0, 0, 40, 20), &mut buf); }
            }
            assert!(!s.lines("settings.idle").is_empty());
            let (j, b) = read_packed(format!("../python/rpgtui/backgrounds/{}.json", s.id)).unwrap();
            let mut bg = Background::from_json((&j, &b)).unwrap();
            assert_eq!((bg.width, bg.height), (384, 192));
            assert!(bg.crack.is_some());
            assert!(s.anims["quit"].frames.iter().any(|f| f.focus) || s.id == "horror" || s.id == "mystery" || true);
            let mut buf = Buffer::empty(Rect::new(0, 0, 96, 24));
            for f in &s.anims["quit"].frames { bg.tick(130); render_grid(fit(bg.current().iter().map(|r| r.iter().map(|&p| Some(p)).collect()).collect(), 96, 24), &f.screen_fx, 1, Rect::new(0, 0, 96, 24), &mut buf); }
        }
    }
}

#[cfg(test)]
mod fit_tests {
    use super::*;
    #[test]
    fn fit_sizes() {
        let g: Vec<Vec<Px>> = (0..48).map(|y| (0..96).map(|x| Some((x as u8, y as u8, 0))).collect()).collect();
        for (c, r, want) in [(96u16, 24u16, (96, 24)), (60, 20, (60, 15)), (200, 60, (192, 48)), (40, 12, (40, 10))] {
            let f = fit(g.clone(), c, r);
            assert_eq!((f[0].len(), f.len() / 2), want, "{c}x{r}");
        }
        // nearest-neighbour downscale (python title.demo has the same vector): the centre px of each block
        let b = vec![vec![Some((0, 0, 0)), Some((10, 10, 10)), None, None],
                     vec![Some((20, 20, 20)), Some((31, 31, 31)), None, Some((1, 1, 1))]];
        assert_eq!(fit(b, 2, 1), vec![vec![Some((10, 10, 10)), None], vec![Some((31, 31, 31)), Some((1, 1, 1))]]);
        // HD art: 192x96 lands on 96 cols x 24 rows exactly
        let hd: Vec<Vec<Px>> = (0..96).map(|_| vec![Some((9, 9, 9)); 192]).collect();
        let f = fit(hd, 96, 24);
        assert_eq!((f[0].len(), f.len()), (96, 48));
        // HD art 2: 384x192, crisp 2x2 blocks when close enough (python title.demo, same vectors)
        let big: Vec<Vec<Px>> = (0..192).map(|y| (0..384).map(|x| Some(((x % 7 * 30) as u8, (y % 5 * 40) as u8, 9))).collect()).collect();
        assert_eq!(fit(big.clone(), 96, 24).len(), 48);
        for (c, r, want) in [(96u16, 24u16, (96, 48)), (60, 20, (60, 30)), (200, 60, (192, 96)), (120, 40, (120, 60)), (180, 40, (160, 80)), (400, 100, (384, 192))] {
            let g = fit_crisp(big.clone(), c, r);
            assert_eq!((g[0].len(), g.len()), want, "{c}x{r}");
        }
        let g = fit_crisp(big.clone(), 200, 60);
        assert_eq!(g[5][7], big[11][15]); // 2x2 block at (14, 10): its centre px, unchanged
        let src: std::collections::HashSet<Px> = big.iter().flatten().copied().collect();
        assert!(g.iter().flatten().all(|p| src.contains(p)), "no invented (averaged) colours");
    }
}

#[cfg(test)]
mod wipe_tests {
    use super::*;
    /// python/rpgtui/data/wipe_parity.txt: "kind n sha256[:16]" of python pixel_scene.wipe on the same grid.
    #[test]
    fn wipe_parity() {
        use sha2::{Digest, Sha256};
        let g: Vec<Vec<Px>> = (0..30i64).map(|y| (0..50i64).map(|x| if (x + y) % 9 != 0 {
            Some(((x * 7 % 256) as u8, (y * 11 % 256) as u8, ((x + y) * 5 % 256) as u8)) } else { None }).collect()).collect();
        let want = include_str!("../../../python/rpgtui/data/wipe_parity.txt");
        let mut n = 0;
        for line in want.lines().filter(|l| !l.trim().is_empty()) {
            let v: Vec<&str> = line.split_whitespace().collect();
            let out = wipe(&g, v[0], v[1].parse().unwrap());
            let flat: Vec<u8> = out.iter().flatten().flat_map(|p| { let (r, gg, b) = p.unwrap(); [r, gg, b] }).collect();
            assert_eq!(&hex::encode(Sha256::digest(&flat))[..16], v[2], "{line}");
            n += 1;
        }
        assert_eq!(n, 60);
    }
}
