//! Shared base for the corner loading animations (loader.rs). Twin of python/rpgtui/art/loaderart.py:
//! same palette order, integer trig, LCG, canvas and digest, so frames are pixel-identical.
//! INTEGER MATH ONLY. A pixel is a palette index (i16) or T (-1, transparent).
#![allow(dead_code)]
use sha2::{Digest, Sha256};

pub const W: i32 = 48; // HD art 2 (2026-11-20; was 24x12); half-block slot = shrink(k = 2)
pub const H: i32 = 24;
pub const FPS: u32 = 12;
pub const T: i16 = -1;

/// (name, "#rrggbb") in the same order as python _P; index = palette index.
pub const PAL: [(&str, &str); 41] = [
    ("OUT", "#1a1220"),
    ("IV0", "#fffdf8"),
    ("IV1", "#f2e8dc"),
    ("IV2", "#d8c8b8"),
    ("IV3", "#a89080"),
    ("PIP", "#b01c2c"),
    ("PIPHI", "#e65a64"),
    ("PIPLO", "#6e101e"),
    ("GLOW0", "#ffdc78"),
    ("GLOW1", "#ff8a3c"),
    ("G0", "#9a9aa6"),
    ("G1", "#6a6a78"),
    ("G2", "#45454f"),
    ("PA0", "#fbf0d0"),
    ("PA1", "#efd9a8"),
    ("PA2", "#d2b27a"),
    ("PA3", "#9c7a48"),
    ("LE0", "#a0522d"),
    ("LE1", "#7a3a1e"),
    ("LE2", "#4e2412"),
    ("AU0", "#ffe8a0"),
    ("AU1", "#d4a83c"),
    ("AU2", "#8a6420"),
    ("INK", "#1c2440"),
    ("FE0", "#ffffff"),
    ("FE1", "#d8dcec"),
    ("FE2", "#9aa2c0"),
    ("BK0", "#8a5a34"),
    ("BK1", "#5e3a20"),
    ("BK2", "#3a2414"),
    ("LF0", "#9be06a"),
    ("LF1", "#5cb840"),
    ("LF2", "#2e7a2c"),
    ("LF3", "#1a4a22"),
    ("WI0", "#e8c060"),
    ("WI1", "#c07a30"),
    ("WI2", "#7a4a24"),
    ("SO0", "#6a4a34"),
    ("SO1", "#3e2a1e"),
    ("WN0", "#e8f4ff"),
    ("WN1", "#a8c4dc"),
];

/// Palette index by name (python P[name]); panics on a typo, caught by the tests.
pub fn p(name: &str) -> i16 {
    PAL.iter().position(|(n, _)| *n == name).unwrap_or_else(|| panic!("no palette entry {name}")) as i16
}

// ---- LPC-style corner loaders (lpc-ui.md §4; twin of python loaderart._L). Two native sizes, never a shrink of
// each other: HD 96x48 (Sixel, 1:1 on the slot's device px) and SB 24x12 (half-block slot). Own palette so
// bagart's indices never move. Append only, same order as Python.
pub const HW: i32 = 96;
pub const HH: i32 = 48;
pub const SW: i32 = 24;
pub const SH: i32 = 12;
pub const LPAL: [(&str, &str); 59] = [
    ("OUT", "#22140e"),
    ("SH", "#3b2418"),
    ("IV0", "#fff8e8"),
    ("IV1", "#f0dcc0"),
    ("IV2", "#d4b894"),
    ("IV3", "#a8835e"),
    ("IV4", "#6e5038"),
    ("RD0", "#f06a5a"),
    ("RD1", "#c8323c"),
    ("RD2", "#8a1c2c"),
    ("RD3", "#521020"),
    ("AU0", "#fff0b0"),
    ("AU1", "#f2c75c"),
    ("AU2", "#c88c2c"),
    ("AU3", "#8a5418"),
    ("PA0", "#fff4d8"),
    ("PA1", "#f2deb0"),
    ("PA2", "#d9b77e"),
    ("PA3", "#a98252"),
    ("LE0", "#c06a3c"),
    ("LE1", "#8e4628"),
    ("LE2", "#5e2c1a"),
    ("LE3", "#3a1a10"),
    ("INK", "#1e1a2e"),
    ("INK1", "#3c3458"),
    ("FE0", "#ffffff"),
    ("FE1", "#dfe4f0"),
    ("FE2", "#a6aec8"),
    ("FE3", "#6c7294"),
    ("BK0", "#b07848"),
    ("BK1", "#84542e"),
    ("BK2", "#5a361c"),
    ("LF0", "#b8e86a"),
    ("LF1", "#74c044"),
    ("LF2", "#3a8a34"),
    ("LF3", "#1e5428"),
    ("WI0", "#f0c868"),
    ("WI1", "#cc8838"),
    ("WI2", "#8a5228"),
    ("SO0", "#7a5236"),
    ("SO1", "#4e3220"),
    ("SO2", "#2e1c12"),
    ("WN0", "#f4faff"),
    ("WN1", "#b4d0e8"),
    ("WN2", "#7896b8"),
    ("G0", "#c4bcb4"),
    ("G1", "#8e8680"),
    ("G2", "#5c5654"),
    ("G3", "#36322f"),
    ("GR0", "#c8f5a0"),
    ("GR1", "#6ed47a"),
    ("GR2", "#2e8a50"),
    ("AM0", "#ffd27a"),
    ("AM1", "#f09a3a"),
    ("GL0", "#fff6c8"),
    ("GL1", "#ffc850"),
    ("BL0", "#9ad8ff"),
    ("BL1", "#4a90d8"),
    ("BL2", "#2a4e94"),
];
/// LPC palette index by name (python LP[name]).
pub fn lp(name: &str) -> i16 {
    LPAL.iter().position(|(n, _)| *n == name).unwrap_or_else(|| panic!("no LPC colour {name}")) as i16
}
pub fn lrgb(i: i16) -> (u8, u8, u8) {
    let h = LPAL[i as usize].1;
    let v = |a: usize| u8::from_str_radix(&h[a..a + 2], 16).unwrap();
    (v(1), v(3), v(5))
}

/// (r, g, b) of a palette index.
pub fn rgb(i: i16) -> (u8, u8, u8) {
    let h = PAL[i as usize].1;
    let c = |k: usize| u8::from_str_radix(&h[k..k + 2], 16).unwrap();
    (c(1), c(3), c(5))
}

pub const SIN64: [i32; 64] = [0, 25, 50, 74, 98, 121, 142, 162, 181, 198, 213, 226, 237, 245, 251, 255, 256, 255, 251,
    245, 237, 226, 213, 198, 181, 162, 142, 121, 98, 74, 50, 25, 0, -25, -50, -74, -98, -121, -142, -162, -181, -198,
    -213, -226, -237, -245, -251, -255, -256, -255, -251, -245, -237, -226, -213, -198, -181, -162, -142, -121, -98,
    -74, -50, -25];

pub fn isin(i: i32) -> i32 { SIN64[i.rem_euclid(64) as usize] }
pub fn icos(i: i32) -> i32 { SIN64[(i + 16).rem_euclid(64) as usize] }
/// Floor division (b > 0) — python `a // b`.
pub fn div(a: i32, b: i32) -> i32 { a.div_euclid(b) }

/// Seeded generator; next() -> 0..2^31-1 (python Lcg).
pub struct Lcg(u64);
impl Lcg {
    pub fn new(seed: i64) -> Self { Lcg((seed as u64) & 0x7FFF_FFFF) }
    pub fn next(&mut self) -> i32 {
        self.0 = (self.0.wrapping_mul(1103515245).wrapping_add(12345)) & 0x7FFF_FFFF;
        self.0 as i32
    }
    pub fn below(&mut self, n: i32) -> i32 { (self.next() >> 8) % n }
}

/// W x H pixels; px[y][x] = palette index or T. Drawing clips at the edges.
#[derive(Clone)]
pub struct Canvas {
    pub w: i32,
    pub h: i32,
    pub px: Vec<Vec<i16>>,
}

impl Default for Canvas {
    fn default() -> Self { Canvas::new(W, H) }
}

impl Canvas {
    pub fn new(w: i32, h: i32) -> Self { Canvas { w, h, px: vec![vec![T; w as usize]; h as usize] } }

    pub fn set(&mut self, x: i32, y: i32, c: i16) {
        if (0..self.w).contains(&x) && (0..self.h).contains(&y) {
            self.px[y as usize][x as usize] = c;
        }
    }

    pub fn get(&self, x: i32, y: i32) -> i16 {
        if (0..self.w).contains(&x) && (0..self.h).contains(&y) { self.px[y as usize][x as usize] } else { T }
    }

    pub fn rect(&mut self, x: i32, y: i32, w: i32, h: i32, c: i16) {
        for yy in y..y + h {
            for xx in x..x + w {
                self.set(xx, yy, c);
            }
        }
    }

    /// Bresenham, both ends inclusive.
    pub fn line(&mut self, mut x0: i32, mut y0: i32, x1: i32, y1: i32, c: i16) {
        let (dx, dy) = ((x1 - x0).abs(), -(y1 - y0).abs());
        let (sx, sy) = (if x0 < x1 { 1 } else { -1 }, if y0 < y1 { 1 } else { -1 });
        let mut err = dx + dy;
        loop {
            self.set(x0, y0, c);
            if x0 == x1 && y0 == y1 {
                return;
            }
            let e2 = 2 * err;
            if e2 >= dy {
                err += dy;
                x0 += sx;
            }
            if e2 <= dx {
                err += dx;
                y0 += sy;
            }
        }
    }

    /// Hand-pixeled sprite: one char per pixel, '.' = transparent, others via key (char -> index).
    pub fn stamp(&mut self, x: i32, y: i32, rows: &[&str], key: &[(char, i16)]) {
        for (dy, row) in rows.iter().enumerate() {
            for (dx, ch) in row.chars().enumerate() {
                if ch != '.' {
                    let c = key.iter().find(|(k, _)| *k == ch).unwrap_or_else(|| panic!("no key for {ch:?}")).1;
                    self.set(x + dx as i32, y + dy as i32, c);
                }
            }
        }
    }

    /// A lit disc of radius r (python Canvas.ball): shaded by distance from a highlight up-left of the
    /// centre; ramp runs light -> dark, its last entry is left for the outline.
    pub fn ball(&mut self, cx: i32, cy: i32, r: i32, ramp: &[i16]) {
        let n = ramp.len() as i32 - 1;
        for y in cy - r..=cy + r {
            for x in cx - r..=cx + r {
                let (dx, dy) = (x - cx, y - cy);
                if dx * dx + dy * dy <= r * r + r {
                    let (hx, hy) = (dx + div(r, 2), dy + div(r, 2));
                    let k = div((hx * hx + hy * hy) * n, 4 * r * r + 1);
                    self.set(x, y, ramp[k.min(n - 1) as usize]);
                }
            }
        }
    }

    /// Paste every opaque pixel of src.
    pub fn over(&mut self, src: &Canvas) {
        for (d, s) in self.px.iter_mut().zip(&src.px) {
            for (dv, sv) in d.iter_mut().zip(s) { if *sv != T { *dv = *sv; } }
        }
    }

    /// Parity hash (python Canvas.digest): sha256 of comma-joined rows joined by '/', 16 hex chars.
    pub fn digest(&self) -> String {
        let s = self.px.iter()
            .map(|r| r.iter().map(|v| v.to_string()).collect::<Vec<_>>().join(","))
            .collect::<Vec<_>>().join("/");
        Sha256::digest(s.as_bytes()).iter().take(8).map(|b| format!("{b:02x}")).collect()
    }
}

/// Outline (python loaderart.ring): col on every transparent dst pixel 4-adjacent to an opaque src pixel.
pub fn ring(src: &Canvas, dst: &mut Canvas, col: i16) {
    let mut hit = Vec::new();
    for y in 0..src.h {
        for x in 0..src.w {
            if dst.get(x, y) == T && src.get(x, y) == T && (src.get(x - 1, y) != T || src.get(x + 1, y) != T
                || src.get(x, y - 1) != T || src.get(x, y + 1) != T) { hit.push((x, y)); }
        }
    }
    for (x, y) in hit { dst.set(x, y, col); }
}

/// Downscale for the half-block view by PICKING (python loaderart.shrink; ART-STANDARD §4, never averaged; was a box
/// mean until 2026-12-01): (w / k) x (h / k) cells, each the first opaque px of its k x k block (row-major), or None
/// when all transparent. `_bg` is unused (kept for callers).
/// `rgb` maps a palette index to its colour (loaderart::rgb or bagart::rgb).
pub fn shrink(c: &Canvas, k: i32, rgb: impl Fn(i16) -> (u8, u8, u8), _bg: (u8, u8, u8)) -> Vec<Vec<Option<(u8, u8, u8)>>> {
    (0..c.h / k).map(|by| (0..c.w / k).map(|bx| {
        (by * k..by * k + k).flat_map(|y| (bx * k..bx * k + k).map(move |x| c.px[y as usize][x as usize])).find(|&i| i != T).map(&rgb)
    }).collect()).collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn base_matches_python() {
        let mut c = Canvas::default();
        c.line(0, 0, 23, 11, p("INK"));
        c.stamp(2, 2, &["ab", ".a"], &[('a', p("OUT")), ('b', p("FE0"))]);
        let (mut b, mut d) = (Canvas::default(), Canvas::default());
        b.ball(36, 12, 6, &[p("LF0"), p("LF1"), p("LF2"), p("LF3"), p("LF3")]);
        ring(&b, &mut d, p("LF3"));
        c.over(&b);
        c.over(&d);
        let mut r = Lcg::new(7);
        assert_eq!([r.next(), r.next(), r.next()], [1282168116, 642666333, 712265938]);
        assert_eq!(c.digest(), "1d0bb4096d33e58a");
        let s = shrink(&c, 2, rgb, (0, 0, 0));
        assert_eq!((s.len(), s[0].len()), ((H / 2) as usize, (W / 2) as usize));
        assert_eq!((s[0][0], s[6][17], s[0][20]), (Some((28, 36, 64)), Some((155, 224, 106)), None)); // picked (python prints the same)
        assert_eq!(shrink(&c, 1, rgb, (0, 0, 0))[11][23], Some((0x1c, 0x24, 0x40)));
        assert!(isin(16) == 256 && icos(0) == 256 && isin(48) == -256 && div(-7, 2) == -4);
        assert!(c.get(23, 11) == p("INK") && c.get(3, 2) == p("FE0") && c.get(2, 3) == T);
        assert_eq!(rgb(p("WN1")), (0xa8, 0xc4, 0xdc));
    }
}
