//! Stage 3 renderers (docs/features/game-ui-v2.md §3.1–3.3) — twin of python rpgtui/social/hall.py
//! (bookshelf, preview card, burn page) and rpgtui/ui/forge.py (YOUR HERO pedestal, cloak swap,
//! WORLD tile grid, BEGIN card + wax seal). Pure painters into a ratatui Buffer at a Rect;
//! screens.rs owns state, keys and layout. Numbers follow §3.3 exactly.
use crate::ui::hud::fnv1a32;
use crate::art::pixel_scene::{fit, render_grid, Background, Px};
use crate::ui::pixfont::{self, seal_l, Rgb};
use ratatui::{buffer::Buffer, layout::Rect, style::{Color, Modifier, Style}};

pub type Grid = Vec<Vec<Px>>;

const fn hx(h: u32) -> Rgb { ((h >> 16) as u8, (h >> 8) as u8, h as u8) }
pub const WOOD: Rgb = hx(0x2a1a10);
const GRAIN: Rgb = hx(0x33200f);
const PLANK: Rgb = hx(0x4a2c16);
const PLANK_LIP: Rgb = hx(0x5e3a1d);
const GLINT: Rgb = hx(0xfff1b0);
const GOLD: Rgb = hx(0xc9a227);
const STONE: Rgb = hx(0x5a5a66);
const CROSS: Rgb = hx(0x2a2a33);
const GRASS: Rgb = hx(0x3a5a2a);
pub const TEXT: Rgb = hx(0xf3e6cf);
pub const MUTED: Rgb = hx(0xb39a7c);
pub const PANEL: Rgb = hx(0x1e140d);
const BAD: Rgb = hx(0xff7a7a);
const INK: Rgb = hx(0x3a2616);
const MUTED_INK: Rgb = hx(0x8a6a3a);
const RED: Rgb = hx(0xc0392b);
const RED_DK: Rgb = hx(0x8e2b20);
const PED: Rgb = hx(0x4a3626);
const PED_LIP: Rgb = hx(0x6b4a2b);
const EMBER_FRONT: Rgb = hx(0xf2a541);
const EMBER_BACK: Rgb = hx(0x6b4a2b);
const NOISE_A: Rgb = hx(0xc9bfda);
const NOISE_B: Rgb = hx(0x2a2140);
const CRATE: Rgb = hx(0x8a5a2a);
const SEAL: Rgb = hx(0xa3232f);
const SEAL_GLYPH: Rgb = hx(0x6e1520);

pub const BOOK_W: usize = 5;
pub const PITCH: usize = 6;
pub const LIFT: usize = 4;
pub const LIFT_FRAMES: u8 = 8;
pub const X0: usize = 4;
pub const PREVIEW_W: u16 = 34;
pub const PREVIEW_BAND: u16 = 10;
pub const EMPTY: &str = "No tales yet — begin one from the title.";
pub const KEYS: &str = "⏎ resume  d delete  e export  f fame";
pub const BURN: (u16, u16) = (44, 11);
pub const BURN_ROWS: (u16, u16) = (6, 8);
pub const HERO_W: u16 = 34;
pub const HERO_BAND: u16 = 12;
pub const SWATCHES: [(&str, Option<Rgb>); 4] = [("own colours", None), ("crimson", Some(hx(0xc0392b))), ("azure", Some(hx(0x3a7bd5))), ("verdant", Some(hx(0x3b9a5a)))];
pub const SLOT_W: u16 = 12;
pub const SLOT_H: u16 = 5;
pub const TILE_W: u16 = 10;
pub const TILE_H: u16 = 3;
pub const SEAL_FRAMES: u64 = 6;
pub const SEAL_HOLD: u64 = 4;

pub fn col(c: Rgb) -> Color { Color::Rgb(c.0, c.1, c.2) }
pub fn lerp(a: Rgb, b: Rgb, t: f64) -> Rgb {
    let m = |x: u8, y: u8| (x as f64 + (y as f64 - x as f64) * t).round() as u8;
    (m(a.0, b.0), m(a.1, b.1), m(a.2, b.2))
}

// ------------------------------------------------------------------ canvas helpers
/// Fill `r` with `bg` (clipped).
pub fn fill(buf: &mut Buffer, r: Rect, bg: Rgb) {
    let r = r.intersection(buf.area);
    for y in r.top()..r.bottom() { for x in r.left()..r.right() { buf[(x, y)].reset(); buf[(x, y)].set_char(' ').set_bg(col(bg)); } }
}
/// Text at (x, y) relative to `r`, clipped to it; bg None keeps the cell's background.
pub fn text(buf: &mut Buffer, r: Rect, x: u16, y: u16, s: &str, fg: Rgb, bg: Option<Rgb>, m: Modifier) {
    let (ax, ay) = (r.x + x, r.y + y);
    if y >= r.height || x >= r.width || !buf.area.contains((ax, ay).into()) { return; }
    let n = (r.right().min(buf.area.right()) - ax) as usize;
    for (i, ch) in s.chars().take(n).enumerate() {
        let c = &mut buf[(ax + i as u16, ay)];
        c.set_char(ch).set_fg(col(fg)).set_style(Style::default().add_modifier(m));
        if let Some(b) = bg { c.set_bg(col(b)); }
    }
}
/// Paint a pixel grid with its top-left at cell (x, y) of `r`; None pixels show what's there.
pub fn pixels(buf: &mut Buffer, r: Rect, x: u16, y: u16, g: &Grid) {
    let mut g = g.clone();
    if g.len() % 2 == 1 { g.push(vec![None; g[0].len()]); }
    let a = Rect::new(r.x + x, r.y + y, r.width.saturating_sub(x), r.height.saturating_sub(y)).intersection(buf.area);
    if a.width > 0 && a.height > 0 { render_grid(g, &[], 0, a, buf); }
}
/// textwrap.wrap(text, width) cut to `lines` with a trailing "…" (twin of python hud.wrap).
pub fn wrap(s: &str, w: usize, lines: usize) -> Vec<String> {
    let w = w.max(1);
    let mut v: Vec<String> = crate::wrap_lines(s, w).into_iter().map(|l| l.trim_end().to_string()).filter(|l| !l.is_empty()).collect();
    if v.is_empty() { v.push(String::new()); }
    if v.len() > lines {
        v.truncate(lines.max(1));
        let last = v.pop().unwrap();
        v.push(last.chars().take(w - 1).collect::<String>().trim_end().to_string() + "…");
    }
    v
}

// ------------------------------------------------------------------ hall pieces
/// `\b(dead|deceased)\b` on the lower-cased life_state.
pub fn is_dead(life: &str) -> bool {
    life.to_lowercase().split(|c: char| !c.is_alphanumeric() && c != '_').any(|w| w == "dead" || w == "deceased")
}
pub fn spine_h(turns: u64) -> usize { (10.0 + 4.0 * (1.0 + turns as f64).ln() + 0.5).floor().clamp(12.0, 34.0) as usize }
pub fn turns_label(n: u64) -> String {
    if n < 1000 { return n.to_string(); }
    let s = format!("{:.1}", n as f64 / 1000.0);
    format!("{}k", s.trim_end_matches('0').trim_end_matches('.'))
}
pub fn roman(mut n: u64) -> String {
    let mut s = String::new();
    for (v, r) in [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"), (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")] {
        while n >= v { s += r; n -= v; }
    }
    s
}
pub fn book_no(turns: u64) -> u64 { turns.div_ceil(50).max(1) }
pub fn progress(turns: u64) -> String { "■".repeat((book_no(turns) - 1).min(11) as usize) + "□" }

pub fn spine(h: usize, acc: Rgb) -> Grid {
    let dark = ((acc.0 as f64 * 0.65).round() as u8, (acc.1 as f64 * 0.65).round() as u8, (acc.2 as f64 * 0.65).round() as u8);
    let light = lerp(acc, (255, 255, 255), 0.2);
    (0..h).map(|y| if y == 3 || y + 4 == h { vec![Some(GOLD); BOOK_W] } else { vec![Some(dark), Some(acc), Some(acc), Some(acc), Some(light)] }).collect()
}
pub fn gravestone() -> Grid {
    [".SSS.", "SSCSS", "SCCCS", "SSCSS", "SSCSS", "SSSSS", "SSSSS", "SSSSS", "GSSSG", "GGGGG"].iter()
        .map(|r| r.chars().map(|c| match c { 'S' => Some(STONE), 'C' => Some(CROSS), 'G' => Some(GRASS), _ => None }).collect()).collect()
}
/// Short shelf: squeeze heights so 34 -> cap (6 stays 6).
pub fn scaled_h(h: usize, cap: i64) -> usize {
    if cap >= 34 { return h; }
    (6.0 + ((h as f64 - 6.0) * (cap - 6).max(0) as f64 / 28.0 + 0.5).floor()) as usize
}
pub fn visible(w: usize) -> usize { ((w + 1).saturating_sub(2 * X0) / PITCH).max(1) }
/// Mouse cell x (relative to the shelf) -> book index (twin of hall.book_at).
pub fn book_at(x: usize, w: usize, n: usize, scroll: usize) -> Option<usize> {
    if x < X0 || (x - X0) % PITCH >= BOOK_W { return None; }
    let k = (x - X0) / PITCH;
    (scroll + k < n && k < visible(w)).then_some(scroll + k)
}
/// Row of the burn page -> 0 = No, 1 = Yes (the label row or the one under it).
pub fn burn_hit(y: u16) -> Option<usize> {
    [BURN_ROWS.0, BURN_ROWS.1].iter().position(|&r| r <= y && y <= r + 1)
}
/// Cell of YOUR HERO (relative to its inner rect w x h) -> cloak swatch (twin of forge.swatch_at).
pub fn swatch_at(_w: u16, h: u16, band: bool, x: u16, y: u16) -> Option<usize> {
    let (tx, ty) = if band { (34u16, h.saturating_sub(4) / 2) } else { (1, h.saturating_sub(5)) };
    let k = (x.checked_sub(tx + 6)? / 4) as usize;
    (y == ty + 3 && k < SWATCHES.len()).then_some(k)
}
/// Cell of the WORLD grid -> tile index (twin of forge.tile_at).
pub fn tile_at(w: u16, h: u16, n: usize, top: usize, x: u16, y: u16) -> Option<usize> {
    let (cols, c, r) = (grid_cols(w), (x / SLOT_W) as usize, (y / SLOT_H) as usize);
    let i = (r + top) * cols + c;
    (c < cols && r < grid_rows(h) && i < n).then_some(i)
}
pub fn scroll_for(sel: usize, scroll: usize, w: usize) -> usize {
    let n = visible(w);
    if sel < scroll { sel } else if sel >= scroll + n { sel + 1 - n } else { scroll }
}
/// (plank top px, count row): a 23-row unit centred; a short shelf pins it to the bottom.
pub fn shelf_rows(h: usize) -> (usize, usize) {
    let cr = if h >= 23 { (h - 23) / 2 + 22 } else { h - 1 };
    (2 * cr.saturating_sub(2), cr)
}

/// A book on the shelf: (dead, turns, accent).
pub struct ShelfBook { pub dead: bool, pub turns: u64, pub accent: Rgb }

/// The bookcase into `r`: lifts[i] = 0..=8 (px = lift/2), scroll = first visible book.
pub fn shelf(buf: &mut Buffer, r: Rect, books: &[ShelfBook], sel: usize, lifts: &[u8], scroll: usize, frame: u64) {
    let (w, h) = (r.width as usize, r.height as usize);
    if w < 12 || h < 4 { return; }
    let (p, cr) = shelf_rows(h);
    let cap = p as i64 - LIFT as i64 - 2;
    let mut px: Grid = (0..2 * h).map(|y| (0..w).map(|x| Some(if (x + 3 * y) % 11 == 0 { GRAIN } else { WOOD })).collect()).collect();
    for (y, row) in px.iter_mut().enumerate() {
        for (x, c) in row.iter_mut().enumerate() {
            if x < 2 || x >= w - 2 || y < 3 || y >= 2 * h - 2 { *c = Some(if y == 2 { PLANK_LIP } else { PLANK }); }
        }
    }
    for (y, row) in px.iter_mut().enumerate().skip(p).take(4) { for c in row.iter_mut() { *c = Some(if y == p { PLANK_LIP } else { PLANK }); } }
    let mut labels = vec![];
    for k in 0..visible(w) {
        let i = scroll + k;
        let Some(b) = books.get(i) else { break };
        let bx = X0 + k * PITCH;
        let art = if b.dead { gravestone() } else { spine(scaled_h(spine_h(b.turns), cap), b.accent) };
        let top = p as i64 - art.len() as i64 - (lifts.get(i).copied().unwrap_or(0) / 2) as i64;
        for (yy, row) in art.iter().enumerate() {
            for (xx, c) in row.iter().enumerate() {
                let y = top + yy as i64;
                if c.is_some() && y >= 0 && (y as usize) < 2 * h && bx + xx < w { px[y as usize][bx + xx] = *c; }
            }
        }
        if i == sel && (frame / 4) % 2 == 0 && top - 2 >= 0 { px[(top - 2) as usize][bx + 2] = Some(GLINT); }
        labels.push((bx, turns_label(b.turns), i == sel));
    }
    pixels(buf, r, 0, 0, &px);
    for (bx, lab, on) in labels {
        let x = bx + (6usize.saturating_sub(lab.chars().count())) / 2;
        text(buf, r, x as u16, cr as u16, &lab, if on { GLINT } else { MUTED }, Some(WOOD), if on { Modifier::BOLD } else { Modifier::empty() });
    }
    if scroll > 0 { text(buf, r, 2, cr as u16, "◂", GLINT, Some(WOOD), Modifier::BOLD); }
    if scroll + visible(w) < books.len() { text(buf, r, (w - 3) as u16, cr as u16, "▸", GLINT, Some(WOOD), Modifier::BOLD); }
    if books.is_empty() {
        let n = EMPTY.chars().count();
        text(buf, r, 2.max(w.saturating_sub(n) / 2) as u16, (p / 2).saturating_sub(2) as u16, EMPTY, MUTED, Some(WOOD), Modifier::ITALIC);
    }
}

/// What the preview card shows for one save.
pub struct PreviewBook<'a> { pub hero: &'a str, pub info: &'a str, pub turns: u64, pub dead: bool, pub accent: Rgb, pub date: &'a str, pub excerpt: &'a str }

/// Preview window inner area. Wide: picture on top (w x 8 rows), text from row 9.
/// Band: picture at the left (32 x h), text at x 34.
pub fn preview(buf: &mut Buffer, r: Rect, bg: &Background, b: &PreviewBook, band: bool) {
    fill(buf, r, PANEL);
    let (w, h) = (r.width as usize, r.height as usize);
    let src: Grid = bg.frames[0].1.iter().map(|row| row.iter().map(|p| Some(*p)).collect()).collect();
    let (tx, ty, tw) = if band {
        let img = fit(src, 32, r.height);
        pixels(buf, r, 0, ((h - img.len() / 2) / 2) as u16, &img);
        (34u16, 0usize, w.saturating_sub(35))
    } else {
        let img = fit(src, r.width, 8);
        pixels(buf, r, ((w - img[0].len()) / 2) as u16, 0, &img);
        (0, 9, w)
    };
    if tw < 8 { return; }
    let mut y = ty;
    let who = if b.info.is_empty() { b.hero.to_string() } else { format!("{} · {}", b.hero, b.info) };
    for ln in wrap(&who, tw, 2) { text(buf, r, tx, y as u16, &ln, TEXT, None, Modifier::BOLD); y += 1; }
    if b.dead { text(buf, r, tx, y as u16, "✝ fallen", BAD, None, Modifier::BOLD); y += 1; }
    let meta = format!("Turn {} · Book {}", b.turns, roman(book_no(b.turns))) + &if b.date.is_empty() { String::new() } else { format!(" · {}", b.date) };
    for ln in wrap(&meta, tw, 2) { text(buf, r, tx, y as u16, &ln, MUTED, None, Modifier::empty()); y += 1; }
    text(buf, r, tx, y as u16, &progress(b.turns), b.accent, None, Modifier::empty());
    y += 2;
    if !b.excerpt.is_empty() && y + 1 < h {
        text(buf, r, tx, y as u16, "Last scene", b.accent, None, Modifier::BOLD);
        for ln in wrap(b.excerpt, tw, h - y - 1) { y += 1; text(buf, r, tx, y as u16, &ln, TEXT, None, Modifier::ITALIC); }
    }
}

/// "Burn this book?" — Stage 2 parchment page (44x11 at `r`), `sel` 0 = No, 1 = Yes.
pub fn burn_page(buf: &mut Buffer, r: Rect, sel: usize, title: &str) {
    pixfont::parchment(buf, r);
    let w = r.width as usize;
    let none = Modifier::empty();
    text(buf, r, 3, 1, "Burn this book?", RED_DK, None, Modifier::BOLD);
    text(buf, r, 3, 2, &wrap(title, w.saturating_sub(6), 1)[0], INK, None, Modifier::ITALIC);
    text(buf, r, 3, 3, "it moves to games/.trash/ — recoverable", MUTED_INK, None, none);
    for (i, (label, y)) in [("No", BURN_ROWS.0), ("Yes", BURN_ROWS.1)].into_iter().enumerate() {
        let on = i == sel;
        text(buf, r, 3, y, label, if on { RED_DK } else { INK }, None, if on { Modifier::BOLD } else { none });
        if on { for yy in [y, y + 1] { text(buf, r, r.width - 2, yy, "  ", INK, Some(RED), none); } }
    }
    text(buf, r, (r.width.saturating_sub(5)) / 2, r.height - 1, "~ ❦ ~", MUTED_INK, None, none);
}

// ------------------------------------------------------------------ forge: cloak swap
fn hsv(p: Rgb) -> (f64, f64, f64) {
    let (r, g, b) = (p.0 as f64 / 255.0, p.1 as f64 / 255.0, p.2 as f64 / 255.0);
    let (mx, mn) = (r.max(g).max(b), r.min(g).min(b));
    if mx == mn { return (0.0, 0.0, mx); }
    let (s, d) = ((mx - mn) / mx, mx - mn);
    let (rc, gc, bc) = ((mx - r) / d, (mx - g) / d, (mx - b) / d);
    let h = if r == mx { bc - gc } else if g == mx { 2.0 + rc - bc } else { 4.0 + gc - rc };
    ((h / 6.0).rem_euclid(1.0), s, mx)
}
fn rgb_of_hsv(h: f64, s: f64, v: f64) -> Rgb {
    let to = |x: f64| (x * 255.0 + 0.5).floor() as u8;
    if s == 0.0 { return (to(v), to(v), to(v)); }
    let i = (h * 6.0).floor();
    let f = h * 6.0 - i;
    let (p, q, t) = (v * (1.0 - s), v * (1.0 - s * f), v * (1.0 - s * (1.0 - f)));
    let (r, g, b) = match (i as i64).rem_euclid(6) { 0 => (v, t, p), 1 => (q, v, p), 2 => (p, v, t), 3 => (p, q, v), 4 => (t, p, v), _ => (v, p, q) };
    (to(r), to(g), to(b))
}
fn vivid(p: Rgb) -> bool { let (_, s, v) = hsv(p); s >= 0.35 && v >= 0.2 }
fn hue_d(a: f64, b: f64) -> f64 { let d = (a - b).abs() % 1.0; d.min(1.0 - d) }

/// Hue to recolour: the accent's hue; if < 12 vivid pixels of `px` are within 0.06 of it, the centre
/// of the most-populated of 12 hue buckets (tie -> lowest).
pub fn cloak_hue(accent: Rgb, px: &Grid) -> f64 {
    let ah = hsv(accent).0;
    let viv: Vec<Rgb> = px.iter().flatten().flatten().copied().filter(|p| vivid(*p)).collect();
    if viv.is_empty() || viv.iter().filter(|p| hue_d(hsv(**p).0, ah) <= 0.06).count() >= 12 { return ah; }
    let mut c = [0usize; 12];
    for p in &viv { c[((hsv(*p).0 * 12.0) as usize) % 12] += 1; }
    let best = *c.iter().max().unwrap();
    (c.iter().position(|&n| n == best).unwrap() as f64 + 0.5) / 12.0
}
/// Vivid pixels within 0.06 of `hue` take the swatch's hue + saturation; value = pixel v · swatch v.
pub fn swap(px: &Grid, hue: f64, swatch: Option<Rgb>) -> Grid {
    let Some(sw) = swatch else { return px.clone() };
    let (sh, ss, sv) = hsv(sw);
    px.iter().map(|row| row.iter().map(|p| match p {
        Some(c) if vivid(*c) && hue_d(hsv(*c).0, hue) <= 0.06 => Some(rgb_of_hsv(sh, ss, hsv(*c).2 * sv)),
        _ => *p,
    }).collect()).collect()
}

// ------------------------------------------------------------------ forge: YOUR HERO
/// Pedestal + embers + halo + standing sprite (`px` already swapped) + name / role · age / cloak.
/// Wide: text = bottom 5 rows. Band: scene = left 32 cols, text at x 34.
#[allow(clippy::too_many_arguments)]
pub fn hero(buf: &mut Buffer, r: Rect, px: Option<&Grid>, accent: Rgb, frame: u64, name: &str, role_age: &str, swatch: usize, band: bool) {
    fill(buf, r, PANEL);
    let (w, h) = (r.width as usize, r.height as usize);
    let (sw, sh) = if band { (w.min(32), h) } else { (w, h.saturating_sub(5)) };
    if sh >= 4 && sw >= 18 {
        let ph = 2 * sh;
        let mut g: Grid = vec![vec![Some(PANEL); sw]; ph];
        let n = px.map_or(128, |p| p.len()) as i64; // sprite height (128 HD art 2; 64 / 32 before)
        let s = if sw >= 66 && ph as i64 >= 2 * n + 4 * 2 + 3 { 2 } else { 1 };
        let ped_top = ph as i64 - 4 * s - 1;
        let cx = (sw / 2) as i64;
        let spr: Option<Grid> = px.map(|px| {
            let spr: Grid = if s == 1 { px.clone() } else { px.iter().flat_map(|r| { let row: Vec<Px> = r.iter().flat_map(|p| [*p, *p]).collect(); [row.clone(), row] }).collect() };
            if ped_top - (spr.len() as i64) < 0 { // no room even at 1x: every z-th px (picked, never averaged; python forge.hero)
                let z = (px.len() as i64 + ped_top - 1) / ped_top;
                px.iter().skip((px.len() - 1) % z as usize).step_by(z as usize).map(|r| r.iter().step_by(z as usize).copied().collect()).collect()
            } else { spr }
        });
        let hn = spr.as_ref().map_or(n * s, |g| g.len() as i64).max(1); // the halo follows the sprite as drawn
        let hy = ped_top - hn / 2; // soft accent halo behind the hero (alpha .16 at centre)
        for (y, row) in g.iter_mut().enumerate() {
            for (x, c) in row.iter_mut().enumerate() {
                let d = (((x as f64 - cx as f64) / (14 * hn / 32).max(1) as f64).powi(2) + ((y as f64 - hy as f64) / (18 * hn / 32).max(1) as f64).powi(2)).sqrt();
                if d < 1.0 { *c = Some(lerp(PANEL, accent, 0.16 * (1.0 - d))); }
            }
        }
        let a = 0.3 + 0.15 * (frame as f64 * std::f64::consts::TAU / 32.0).sin();
        let embers: Vec<(i64, i64, bool)> = (0..10).map(|i| {
            let t = frame as f64 * 0.08 + i as f64 * std::f64::consts::TAU / 10.0;
            (cx + (9.0 * s as f64 * t.cos()).round() as i64, ped_top + s + (2.0 * s as f64 * t.sin()).round() as i64, t.sin() > 0.0)
        }).collect();
        let dot = |g: &mut Grid, x: i64, y: i64, c: Rgb| if x >= 0 && (x as usize) < sw && y >= 0 && (y as usize) < ph { g[y as usize][x as usize] = Some(c); };
        for &(x, y, f) in &embers { if !f { dot(&mut g, x, y, EMBER_BACK); } }
        for y in 0..3 * s {
            let c = if y < s { PED_LIP } else if y < 2 * s { lerp(PED, accent, a) } else { PED };
            for x in cx - 8 * s..cx + 8 * s { dot(&mut g, x, ped_top + y, c); }
        }
        if let Some(spr) = &spr {
            let (sx, sy) = (cx - (spr[0].len() / 2) as i64, ped_top - spr.len() as i64);
            for (y, row) in spr.iter().enumerate() { for (x, p) in row.iter().enumerate() { if let Some(c) = p { dot(&mut g, sx + x as i64, sy + y as i64, *c); } } }
        }
        for &(x, y, f) in &embers { if f { dot(&mut g, x, y, EMBER_FRONT); } }
        pixels(buf, r, if band { 0 } else { ((w - sw) / 2) as u16 }, 0, &g);
    }
    let (tx, ty, tw) = if band { (34u16, (h.saturating_sub(4) / 2) as u16, w.saturating_sub(35)) } else { (1, h.saturating_sub(5) as u16, w.saturating_sub(2)) };
    if tw < 8 { return; }
    text(buf, r, tx, ty, &wrap(if name.is_empty() { "Your hero" } else { name }, tw, 1)[0], if name.is_empty() { MUTED } else { TEXT }, None, if name.is_empty() { Modifier::ITALIC } else { Modifier::BOLD });
    text(buf, r, tx, ty + 1, &wrap(if role_age.is_empty() { "role · age" } else { role_age }, tw, 1)[0], MUTED, None, if role_age.is_empty() { Modifier::ITALIC } else { Modifier::empty() });
    text(buf, r, tx, ty + 3, "cloak", MUTED, None, Modifier::empty());
    for (i, (_, c)) in SWATCHES.iter().enumerate() {
        let x = tx + 6 + 4 * i as u16;
        if i == swatch {
            text(buf, r, x, ty + 3, "[", accent, None, Modifier::BOLD);
            text(buf, r, x + 3, ty + 3, "]", accent, None, Modifier::BOLD);
        }
        text(buf, r, x + 1, ty + 3, "██", c.unwrap_or(accent), None, Modifier::empty());
    }
}

// ------------------------------------------------------------------ forge: WORLD grid
/// The background's frame 0, centre-cropped to 10:6, the centre px of each block picked (crisp, never averaged;
/// python forge.world_tile).
pub fn world_tile(bg: &Background) -> Grid {
    let px = &bg.frames[0].1;
    let m = px[0].len() / 12;
    let (w, h, tw, th) = (px[0].len() - 2 * m, px.len(), TILE_W as usize, TILE_H as usize);
    (0..2 * th).map(|y| (0..tw).map(|x| Some(px[(2 * y + 1) * h / (4 * th)][m + (2 * x + 1) * w / (2 * tw)])).collect()).collect()
}
pub fn noise_tile(frame: u64) -> Grid {
    (0..2 * TILE_H).map(|y| (0..TILE_W).map(|x| Some(if fnv1a32(&format!("{frame},{x},{y}")) & 1 == 1 { NOISE_A } else { NOISE_B })).collect()).collect()
}
pub fn crate_tile() -> Grid {
    (0..2 * TILE_H as usize).map(|y| (0..TILE_W as usize).map(|x| Some(if (2..=7).contains(&x) && (1..=5).contains(&y) { if y == 3 { GOLD } else { CRATE } } else { WOOD })).collect()).collect()
}
pub fn grid_cols(w: u16) -> usize { (w / SLOT_W).clamp(1, 6) as usize }
pub fn grid_rows(h: u16) -> usize { (h.saturating_sub(1) / SLOT_H).max(1) as usize }
pub fn grid_scroll(sel: usize, top: usize, w: u16, h: u16) -> usize {
    let (r, n) = (sel / grid_cols(w), grid_rows(h));
    if r < top { r } else if r >= top + n { r + 1 - n } else { top }
}
/// Tiles (`tiles[i]`, already the right picture for the frame) in slots of 12x5, selected framed
/// in accent, the selected name under the visible rows.
pub fn grid(buf: &mut Buffer, r: Rect, tiles: &[Grid], names: &[String], sel: usize, top: usize, accent: Rgb) {
    fill(buf, r, PANEL);
    let (cols, rows) = (grid_cols(r.width), grid_rows(r.height));
    for (i, tile) in tiles.iter().enumerate() {
        let rr = (i / cols) as i64 - top as i64;
        if rr < 0 || rr >= rows as i64 { continue; }
        let (x, y) = ((i % cols) as u16 * SLOT_W, rr as u16 * SLOT_H);
        pixels(buf, r, x + 1, y + 1, tile);
        if i == sel {
            let m = Modifier::empty();
            text(buf, r, x, y, &format!("┏{}┓", "━".repeat(TILE_W as usize)), accent, None, m);
            for yy in 1..=TILE_H { text(buf, r, x, y + yy, "┃", accent, None, m); text(buf, r, x + TILE_W + 1, y + yy, "┃", accent, None, m); }
            text(buf, r, x, y + TILE_H + 1, &format!("┗{}┛", "━".repeat(TILE_W as usize)), accent, None, m);
        }
    }
    let ny = rows.min(tiles.len().div_ceil(cols) - top) as u16 * SLOT_H;
    let name = names[sel].to_uppercase();
    text(buf, r, ((cols as u16 * SLOT_W).saturating_sub(name.chars().count() as u16)) / 2, ny, &name, accent, None, Modifier::BOLD);
}

// ------------------------------------------------------------------ forge: BEGIN card
pub fn seal() -> Grid {
    let mut g: Grid = ["..XXX..", ".XXXXX.", "XXXXXXX", "XXXXXXX", "XXXXXXX", ".XXXXX.", "..XXX.."].iter()
        .map(|r| r.chars().map(|c| (c == 'X').then_some(SEAL)).collect()).collect();
    for (y, row) in seal_l().iter().enumerate() { for (x, b) in row.bytes().enumerate() { if b == b'1' { g[1 + y][2 + x] = Some(SEAL_GLYPH); } } }
    g
}
pub fn card_h(rows: usize) -> u16 { rows as u16 + 6 }
/// Parchment summary at `r` (height card_h): heading, key/value rows, hint, ornament; `seal_k` =
/// frames since Begin (falls 2 px/frame, lands at px y 2, top-right cols w-9..w-3).
pub fn card(buf: &mut Buffer, r: Rect, rows: &[(&str, String)], seal_k: Option<u64>) {
    pixfont::parchment(buf, r);
    let (w, h) = (r.width as usize, r.height);
    text(buf, r, 2, 1, "Ready to begin", RED_DK, None, Modifier::BOLD);
    for (i, (k, v)) in rows.iter().enumerate() {
        let y = 3 + i as u16;
        text(buf, r, 2, y, &format!("{k:<12}"), MUTED_INK, None, Modifier::empty());
        let shown = wrap(if v.is_empty() { "— asked during setup" } else { v }, w.saturating_sub(16).max(1), 1).remove(0);
        text(buf, r, 14, y, &shown, if v.is_empty() { MUTED_INK } else { INK }, None, if v.is_empty() { Modifier::ITALIC } else { Modifier::BOLD });
    }
    text(buf, r, 2, h.saturating_sub(2), &wrap("The Game Master will still ask a few questions to finish your hero.", w.saturating_sub(4), 1)[0], MUTED_INK, None, Modifier::ITALIC);
    text(buf, r, 2.max((w.saturating_sub(5) / 2) as u16), h.saturating_sub(1), "~ ❦ ~", MUTED_INK, None, Modifier::empty());
    if let Some(k) = seal_k.filter(|&k| k > 0) {
        let y = 2 - (SEAL_FRAMES - k.min(SEAL_FRAMES)) as i64 * 2; // even: 2 px per frame
        let cut = (-y).max(0) as usize;
        let g: Grid = seal().into_iter().skip(cut).collect();
        if !g.is_empty() && w >= 9 { pixels(buf, r, (w - 9) as u16, ((y + cut as i64) / 2) as u16, &g); }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn hall_and_forge_numbers() {
        assert_eq!([0, 7, 42, 353, 3221].map(spine_h), [12, 18, 25, 33, 34]);
        assert_eq!([7, 250, 1500, 3221, 12345, 100000].map(turns_label), ["7", "250", "1.5k", "3.2k", "12.3k", "100k"]);
        assert_eq!((roman(65), roman(1), book_no(0), book_no(50), book_no(51)), ("LXV".into(), "I".into(), 1, 1, 2));
        assert_eq!((progress(10), progress(120), progress(3221)), ("□".into(), "■■□".into(), "■".repeat(11) + "□"));
        assert!(is_dead("deceased") && is_dead("dead [T0128]") && !is_dead("undead lord") && !is_dead("alive"));
        let s = spine(20, (200, 100, 0));
        assert_eq!((s[3][0], s[16][4], s[0][0], s[0][4]), (Some(GOLD), Some(GOLD), Some((130, 65, 0)), Some((211, 131, 51))));
        assert_eq!((scaled_h(34, 34), scaled_h(34, 12), scaled_h(12, 12)), (34, 12, 7));
        assert_eq!((scroll_for(15, 0, 80), scroll_for(2, 5, 80)), (15 - visible(80) + 1, 2));
        assert_eq!((gravestone()[2][1], gravestone()[0][0], gravestone()[8][0]), (Some(CROSS), None, Some(GRASS)));
        assert_eq!((grid_cols(82), grid_cols(30), grid_rows(11), grid_rows(7)), (6, 2, 2, 1));
        assert_eq!((grid_scroll(7, 0, 76, 7), grid_scroll(0, 1, 76, 7)), (1, 0));
        assert_ne!(noise_tile(1), noise_tile(2));
        assert_eq!((seal()[0][0], seal()[3][0], seal()[1][2]), (None, Some(SEAL), Some(SEAL_GLYPH)));
        // swap: a vivid red sprite turns azure-ish, greys stay
        let px: Grid = vec![vec![Some((200, 30, 30)); 4], vec![Some((90, 90, 90)); 4]].into_iter().cycle().take(8).collect();
        let hue = cloak_hue((210, 40, 40), &px);
        let out = swap(&px, hue, SWATCHES[2].1);
        assert!(out[0][0].unwrap().2 > out[0][0].unwrap().0 && out[1][0] == Some((90, 90, 90)));
        assert_eq!(rgb_of_hsv(hsv((58, 123, 213)).0, hsv((58, 123, 213)).1, hsv((58, 123, 213)).2), (58, 123, 213));
        // a landed seal sits at the card's top-right: px rows 2..8 -> cells 1..4
        let mut buf = Buffer::empty(Rect::new(0, 0, 40, 9));
        card(&mut buf, Rect::new(0, 0, 40, 9), &[("World", "Wuxia".into()), ("Hero", String::new())], Some(6));
        assert_eq!((buf[(34, 1)].fg, buf[(34, 2)].fg), (col(SEAL), col(SEAL)));
        card(&mut buf, Rect::new(0, 0, 40, 9), &[("World", "Wuxia".into())], Some(1)); // mostly above: clipped
    }
}
