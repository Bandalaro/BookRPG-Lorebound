//! Corner loader art: the flipping book (GM reading rules / the save) and the quill writing on a
//! scroll (GM writing). LPC style at two native sizes: HD 96x48 (Sixel) and SB 24x12 (half-block); LPAL only.
//! Line-for-line twin of python/rpgtui/ui/loader_book.py — pixel-identical. Spec: docs/features/corner-loader.md
//! ("HD redraw contract (2026-11-24)"). INTEGER MATH ONLY.
use crate::art::loaderart::{div, icos, isin, lp, Canvas, Lcg, HH, HW, SH, SW, T};

pub const BOOK_LOOP: i32 = 36;

// ---------------------------------------------------------------- book
/// Book geometry per size: left page column d (px from the spine) sits at x = s - d, right page at s + 1 + d.
/// top[d] = the page's top outline row, bot[d] = the first row under the page face (the page-stack edge).
struct Bg {
    w: i32, h: i32, s: i32, nd: i32,
    top: &'static [i32], bot: &'static [i32],
    th0: i32, thn: i32, cov: (i32, i32, i32), // cover top row, bottom outline row, side margin
    gut: (i32, i32, i32),                     // gutter shade bands: PA3 <= a, PA2 <= b, PA1 <= c
    toff: i32, tsp: i32, lines: i32, min_: i32, mout: i32, cap: i32,
    rib: (i32, i32, i32), fore: i32,          // ribbon width, first row, tail end row; lift fore/64 per step
}
const HD_TOP: [i32; 40] = [12, 10, 9, 8, 8, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7,
    7, 7, 7, 7, 7, 7, 8, 8, 9, 10, 11];
const HD_BOT: [i32; 40] = [39, 38, 37, 37, 36, 36, 36, 36, 36, 36, 36, 36, 36, 36, 36, 36, 36, 36, 36, 36, 36, 36,
    36, 36, 36, 36, 36, 36, 36, 36, 36, 36, 36, 36, 36, 36, 36, 36, 36, 36];
const BG_HD: Bg = Bg {
    w: HW, h: HH, s: 47, nd: 40, top: &HD_TOP, bot: &HD_BOT, th0: 3, thn: 3, cov: (13, 43, 5), gut: (1, 4, 8),
    toff: 5, tsp: 3, lines: 7, min_: 5, mout: 4, cap: 5, rib: (3, 15, 47), fore: 5,
};
const BG_SB: Bg = Bg {
    w: SW, h: SH, s: 11, nd: 10, top: &[3, 2, 1, 1, 1, 1, 1, 1, 1, 2], bot: &[8, 8, 7, 7, 7, 7, 7, 7, 7, 7],
    th0: 1, thn: 2, cov: (4, 10, 1), gut: (0, 1, 1),
    toff: 2, tsp: 2, lines: 2, min_: 2, mout: 1, cap: 2, rib: (2, 8, 11), fore: 4,
};

fn px(g: &Bg, side: i32, d: i32) -> i32 {
    if side == 0 { g.s - d } else { g.s + 1 + d }
}

/// Per page line (left 0..lines-1, right after): per reading column 1 ink / 0 gap. Each page's last line ends
/// short (a paragraph end); the first left lines leave room for the drop capital.
fn words(g: &Bg, seed: i64) -> Vec<Vec<u8>> {
    let mut r = Lcg::new(seed * 7919 + 17);
    let tw = g.nd - g.min_ - g.mout;
    let big = if g.w == HW { 1 } else { 0 };
    let mut out = Vec::new();
    for i in 0..2 * g.lines {
        let last = i % g.lines == g.lines - 1;
        let n = if !last { tw - r.below(3) } else { div(tw, 3) + r.below(div(tw, 3)) };
        let (mut row, mut w, mut lim) = (Vec::new(), 0, 2 + big * 2 + r.below(3 + big * 3));
        for k in 0..tw {
            if k >= n || (i < 2 && k < g.cap + 1) {
                row.push(0);
            } else if w >= lim && k < n - 3 {
                row.push(0);
                if big == 1 {
                    row.push(0); // HD: two-column word gaps
                }
                w = -1;
                lim = 2 + big * 2 + r.below(3 + big * 3);
            } else {
                row.push(1);
            }
            w += 1;
        }
        row.truncate(tw as usize);
        out.push(row);
    }
    out
}

/// Text pixel on page side at yr rows below the page's top outline, column d: an LPAL index or T.
fn ink(g: &Bg, words: &[Vec<u8>], side: i32, yr: i32, d: i32) -> i16 {
    let k = if side == 0 { g.nd - 1 - g.mout - d } else { d - g.min_ }; // reading column, left to right
    let tw = g.nd - g.min_ - g.mout;
    if k < 0 || k >= tw {
        return T;
    }
    let (cap, toff, tsp) = (g.cap, g.toff, g.tsp);
    if side == 0 && k < cap && toff - 1 <= yr && yr < toff - 1 + cap {
        // illuminated drop capital
        if g.w != HW {
            return if k == 0 && yr == toff - 1 { lp("RD1") } else { lp("RD2") };
        }
        let (e, f) = (k, yr - toff + 1);
        if e == 0 || e == cap - 1 || f == 0 || f == cap - 1 {
            return if e == 0 || f == 0 { lp("AU1") } else { lp("AU3") }; // gilt frame, lit upper-left
        }
        return if e + f <= 3 { lp("RD0") } else if e + f <= 4 { lp("RD1") } else { lp("RD2") };
    }
    let yy = yr - toff;
    if yy < 0 || yy % tsp != 0 || div(yy, tsp) >= g.lines {
        return T;
    }
    let j = div(yy, tsp);
    if words[(side * g.lines + j) as usize][k as usize] == 0 {
        return T;
    }
    if side == 1 && j == 0 && g.w == HW {
        return lp("RD2"); // a rubric heading
    }
    lp("INK1")
}

fn face(g: &Bg, side: i32, d: i32) -> i16 {
    let (a, b, c) = g.gut;
    if d <= a {
        return lp("PA3");
    }
    if d <= b {
        return lp("PA2");
    }
    if d <= c || side == 1 || d == g.nd - 1 {
        return lp("PA1");
    }
    lp("PA0")
}

/// The leather boards behind the pages: lit from the upper left, a dark front band, gilt corner caps.
fn cover(c: &mut Canvas, g: &Bg) {
    let (top, bot, m) = g.cov;
    let (x0, x1) = (px(g, 0, g.nd - 1) - m, px(g, 1, g.nd - 1) + m);
    let hd = g.w == HW;
    for y in top..=bot {
        for x in x0..=x1 {
            let edge = x == x0 || x == x1 || y == top || y == bot;
            let corner = (x == x0 || x == x1) && (y == top || y == bot);
            if corner {
                continue;
            }
            if edge {
                c.set(x, y, lp("OUT"));
            } else if y >= bot - (if hd { 2 } else { 1 }) {
                c.set(x, y, if y == bot - 1 { lp("LE3") } else { lp("LE2") }); // the boards' front edge
            } else if x <= g.s {
                c.set(x, y, if x == x0 + 1 || y == top + 1 { lp("LE0") } else { lp("LE1") });
            } else {
                c.set(x, y, if y == top + 1 { lp("LE1") } else { lp("LE2") });
            }
        }
    }
    if hd {
        for dx in -3..5 {
            // the rounded spine bulges under the book
            c.set(g.s + dx, bot, if (-2..=3).contains(&dx) { lp("LE3") } else { lp("OUT") });
            c.set(g.s + dx, bot + 1, if (-2..=3).contains(&dx) { lp("OUT") } else { T });
        }
        // gilt corner caps: lit legs AU0, body AU1, shade AU2, rim AU3
        let caps: [(i32, i32, [&str; 5]); 4] = [
            (x0 + 1, top + 1, ["aaaad", "abbd.", "abd..", "ad...", "d...."]),
            (x1 - 5, top + 1, ["daaaa", ".dbbc", "..dbc", "...dc", "....d"]),
            (x0 + 1, bot - 5, ["d....", "ad...", "abd..", "abbd.", "acccd"]),
            (x1 - 5, bot - 5, ["....d", "...dc", "..dbc", ".dbbc", "dcccc"]),
        ];
        let key = [('a', lp("AU0")), ('b', lp("AU1")), ('c', lp("AU2")), ('d', lp("AU3"))];
        for (cx, cy, rows) in caps.iter() {
            c.stamp(*cx, *cy, rows, &key);
        }
    } else {
        c.stamp(x0 + 1, bot - 2, &["a.", "bb"], &[('a', lp("AU1")), ('b', lp("AU2"))]);
        c.stamp(x1 - 2, bot - 2, &[".a", "bb"], &[('a', lp("AU2")), ('b', lp("AU3"))]);
    }
}

/// A silk bookmark lying in the gutter and hanging out under the book, the tail swaying, forked end.
fn ribbon(c: &mut Canvas, g: &Bg, tick: i32) {
    let (rw, r0, r1) = g.rib;
    let hd = g.w == HW;
    let bot = g.cov.1;
    let sway = if hd { div(isin(div(tick * 64, BOOK_LOOP)) * 3, 256) } else { 0 }; // -2..2 px, loops with the book
    let ramp: Vec<i16> = if hd { vec![lp("RD0"), lp("RD1"), lp("RD2")] } else { vec![lp("RD1"), lp("RD2")] };
    for y in r0..=r1 {
        let mut off = 0;
        if y > bot && hd {
            off = div(sway * (y - bot), r1 - bot); // the tail bends more toward its end
        }
        let x = g.s - div(rw - 1, 2) + off;
        let fork = hd && y >= r1 - 1;
        for i in 0..rw {
            if fork && i == 1 {
                continue;
            }
            c.set(x + i, y, ramp[i as usize]);
        }
        if y > bot {
            if c.get(x - 1, y) == T {
                c.set(x - 1, y, lp("OUT"));
            }
            if c.get(x + rw, y) == T {
                c.set(x + rw, y, lp("OUT"));
            }
            if fork {
                c.set(x + 1, y, if y == r1 - 1 { lp("OUT") } else { T });
            }
        }
    }
}

// per flip tick: (theta, curl) in 64ths of a turn; theta 0 = flat right, 32 = flat left.
// curl bends the free edge ahead (+) or behind (-) the spine end -> the page reads as curved paper.
const FLIP: [(i32, i32); 15] = [
    (0, 3), (0, 5), (0, 6), // anticipation: the outer corner peels up
    (2, 7), (5, 8), (9, 8), (13, 6), (16, 3), (19, -2), (22, -6), (25, -8), (28, -8), (30, -7),
    (32, -5), (32, -3), // lands spine first, the free edge floats down
];
const FLIP_AT: i32 = 12;

/// Turning page brightness by angle: the front tilts toward the upper-left light, the back away.
fn shade(phi: i32) -> i16 {
    if phi <= 5 {
        return lp("PA1");
    }
    if phi <= 13 {
        return lp("PA0");
    }
    if phi <= 17 {
        return lp("PA1");
    }
    if phi <= 26 {
        return lp("PA2");
    }
    if phi <= 29 {
        return lp("PA1");
    }
    lp("PA0")
}

pub fn book(tick: i32, seed: i64, hd: bool) -> Canvas {
    let t = tick.rem_euclid(BOOK_LOOP);
    let g = if hd { &BG_HD } else { &BG_SB };
    let (w, h, nd) = (g.w, g.h, g.nd);
    let mut c = Canvas::new(w, h);
    let thick = g.th0 + Lcg::new(seed * 31 + 3).below(g.thn); // page count -> stack thickness
    let words = words(g, seed);
    cover(&mut c, g);
    for side in 0..2 {
        for d in 0..nd {
            let (x, top, bot) = (px(g, side, d), g.top[d as usize], g.bot[d as usize]);
            c.set(x, top, lp("OUT"));
            for y in top + 1..bot {
                let v = ink(g, &words, side, y - top, d);
                c.set(x, y, if v != T { v } else { face(g, side, d) });
            }
            for y in bot..bot + thick {
                // page edges: thin light/dark leaves
                c.set(x, y, if (y - bot) % 2 == 1 || d == nd - 1 { lp("PA3") } else { lp("PA2") });
            }
            c.set(x, bot + thick, lp("OUT"));
        }
        let xo = px(g, side, nd); // outer page edge outline
        for y in g.top[(nd - 1) as usize]..g.bot[(nd - 1) as usize] + thick + 1 {
            c.set(xo, y, lp("OUT"));
        }
    }
    ribbon(&mut c, g, t);
    if hd && (2..=4).contains(&t) {
        // a glint runs over the top-left gilt cap
        let x0 = px(g, 0, nd - 1) - g.cov.2;
        let k = t - 2;
        c.set(x0 + 1 + k, g.cov.0 + 1, lp("GL0"));
        c.set(x0 + 2 + k, g.cov.0 + 1, lp("GL0"));
    }
    let k = t - FLIP_AT;
    if k < 0 || k >= FLIP.len() as i32 {
        return c;
    }
    let (theta, curl) = FLIP[k as usize];
    // walk the page from the spine in half-pixel steps (offset, lift in 1/256 px), filling columns
    let mut mask = vec![vec![T; w as usize]; h as usize];
    let (mut x_fp, mut y_fp) = (0, 0);
    let n = 2 * nd;
    for i in 0..n {
        let d = div(i, 2);
        let phi = (theta + div(curl * i, n - 1)).clamp(0, 32);
        let s = x_fp + div(icos(phi), 4); // sample midpoint
        let sx = g.s + 1 + div(s, 256); // floor: s < 0 lands on the left page
        x_fp += div(icos(phi), 2);
        y_fp += div(isin(phi) * g.fore, 64); // height foreshortened: seen from above
        let lift = div(y_fp + 128, 256);
        let top = g.top[d as usize] - lift;
        let mut col = shade(phi);
        if i >= n - 2 && col != lp("PA0") {
            col -= 1; // free edge catches the light
        }
        let flat = icos(phi) >= 180 || icos(phi) <= -180;
        for y in top + 1..g.bot[d as usize] - lift {
            if (0..w).contains(&sx) && (0..h).contains(&y) {
                let mut v = T;
                if flat {
                    // text rides on the page while it is flat
                    v = if icos(phi) > 0 { ink(g, &words, 1, y - top, d) } else { ink(g, &words, 0, y - top, d) };
                }
                mask[y as usize][sx as usize] = if v != T { v } else { col };
            }
        }
    }
    // drop shadow to the lower right (light from the upper left), outline, then the page itself
    let sh = if hd { 2 } else { 1 };
    let paper = [lp("PA0"), lp("PA1"), lp("PA2")];
    for y in 0..h {
        for x in 0..w {
            if y >= 1 && x >= sh && mask[y as usize][x as usize] == T
                && mask[(y - 1) as usize][(x - sh) as usize] != T
            {
                let v = c.get(x, y);
                if paper.contains(&v) {
                    c.set(x, y, v + 1);
                } else if v == lp("INK1") {
                    c.set(x, y, lp("INK"));
                }
            }
        }
    }
    let at = |m: &Vec<Vec<i16>>, x: i32, y: i32| m[y as usize][x as usize];
    for y in 0..h {
        for x in 0..w {
            if at(&mask, x, y) == T {
                for (dx, dy) in [(1, 0), (-1, 0), (0, 1), (0, -1)] {
                    if (0..w).contains(&(x + dx)) && (0..h).contains(&(y + dy)) && at(&mask, x + dx, y + dy) != T {
                        if ![lp("RD0"), lp("RD1"), lp("RD2")].contains(&c.get(x, y)) {
                            c.set(x, y, lp("OUT"));
                        }
                        break;
                    }
                }
            }
        }
    }
    for y in 0..h {
        for x in 0..w {
            if at(&mask, x, y) != T {
                c.set(x, y, at(&mask, x, y));
            }
        }
    }
    c
}

// ---------------------------------------------------------------- quill
// A horizontal scroll: parchment rolls (with wooden knobs) at both ends, the sheet between. The quill writes
// NL lines, a drop of ink falls at the end, then the sheet rolls left into the left roll and fresh parchment
// comes off the right one; the quill swoops back to the first line. Same ticks at both sizes.
const SLOT: i32 = 24; // ticks per line: writing, then the quill rests
const HOP: i32 = 4;
const NL: i32 = 2;
const ROLL_AT: i32 = NL * (SLOT + HOP); // 56
const ROLL_N: i32 = 12; // roll ticks
pub const QUILL_LOOP: i32 = ROLL_AT + ROLL_N + 4; // + the swoop back = 72

struct Qg {
    w: i32, h: i32, rl: (i32, i32), rr: (i32, i32), r0: i32, r1: i32, s0: i32, s1: i32, rows: [i32; 2],
    x0: i32, cpt: i32, park: (i32, i32), swoop: ([i32; 4], [i32; 4]), drop: i32, roll: [i32; 12], seam: i32,
}
const QG_HD: Qg = Qg {
    w: HW, h: HH, rl: (3, 12), rr: (64, 73), r0: 16, r1: 43, s0: 18, s1: 41, rows: [27, 36], x0: 17, cpt: 4,
    park: (58, 26), swoop: ([50, 40, 28, 19], [24, 21, 24, 27]), drop: 1,
    roll: [0, 1, 3, 6, 11, 17, 24, 31, 38, 44, 48, 50], seam: 5,
};
const QG_SB: Qg = Qg {
    w: SW, h: SH, rl: (0, 3), rr: (16, 19), r0: 3, r1: 10, s0: 3, s1: 10, rows: [6, 8], x0: 5, cpt: 1,
    park: (14, 6), swoop: ([13, 10, 7, 5], [5, 5, 5, 6]), drop: 0,
    roll: [0, 0, 1, 2, 3, 5, 7, 9, 10, 11, 12, 12], seam: 4,
};

fn qkey() -> [(char, i16); 9] {
    [('o', lp("OUT")), ('0', lp("FE0")), ('1', lp("FE1")), ('2', lp("FE2")), ('3', lp("FE3")), ('s', lp("IV1")),
     ('S', lp("IV2")), ('n', lp("INK")), ('i', lp("INK1"))]
}
const QUILL_HD: [&str; 22] = [
    // nib at (1, 21): a swan quill lit from the upper left, barbs sweeping to the tip
    "......................oooooo....oo...",
    "...................ooo000000oooo0so..",
    ".................oo00000000000000sso.",
    "...............oo000000011000ssss3o..",
    "..............o000001111011sss233o...",
    ".............o0000111112sss223333o...",
    "............o000111121sss2223333o....",
    "...........o00011211sss22233333o.....",
    "..........o00111211sss222333oo.......",
    "..........o0111211sss22333oo.........",
    ".........o0011121sss233333o..........",
    ".........o011211sss23333oo...........",
    "........o00121sss233ooo..............",
    "........o0111sss2333o................",
    ".......o0o1sss2333oo.................",
    ".......oo.sss233oo...................",
    ".........oSSoooo.....................",
    ".......ooSSo.........................",
    ".....ooSSoo..........................",
    "...ooSSoo............................",
    ".oiSSoo..............................",
    "ono.o................................",
];
const QUILL_SB: [&str; 6] = [
    // nib at (0, 5)
    "....ooo.",
    "..oo001o",
    ".o0012o.",
    ".o12oo..",
    ".soo....",
    "no......",
];
fn qnib(hd: bool) -> (i32, i32) {
    if hd { (1, 21) } else { (0, 5) }
}

/// Handwriting for one line: per column a bitmask of ink rows, bit r + 5 for row r of the baseline (rows -5..2).
/// HD letters are 3 columns + a 1-column joint, words split by 3-column gaps; SB writes 1-column letters in
/// 2..4-letter words.
fn letters(g: &Qg, seed: i64, line: i32, n_t: i32) -> Vec<i32> {
    let mut r = Lcg::new(seed * 131 + line as i64 * 17 + 5);
    let n = div(n_t * g.cpt, 2) as usize;
    let mut out: Vec<i32> = Vec::new();
    if g.w != HW {
        let (mut w, mut lim) = (0, 2 + r.below(3));
        while out.len() < n {
            if w >= lim && out.len() + 2 < n {
                out.push(0);
                w = 0;
                lim = 2 + r.below(3);
            } else {
                out.push(1 << 5 | if r.below(4) == 0 { 1 << 4 } else { 0 }); // baseline, sometimes a tall stroke
                w += 1;
            }
        }
        return out;
    }
    let xh = 0b00111000; // rows -2..0
    // letter shapes as 3 column masks: n, o, e, l, d, p, t, a
    let shapes: [[i32; 3]; 8] = [
        [xh, 1 << 3, xh], [xh, 1 << 3 | 1 << 5, xh], [xh, 1 << 3 | 1 << 4 | 1 << 5, 1 << 3 | 1 << 4],
        [0b00111111, 1 << 5, 0], [xh, 1 << 3 | 1 << 5, 0b00111111], [0b11111000, 1 << 3 | 1 << 5, xh],
        [0b00111100, 1 << 3 | 1 << 5, 0], [1 << 4 | 1 << 5, 1 << 3 | 1 << 5, xh],
    ];
    let (mut w, mut lim) = (0, 2 + r.below(4));
    while out.len() < n {
        if w >= lim && out.len() + 6 < n {
            out.extend([0, 0, 0]);
            w = 0;
            lim = 2 + r.below(4);
        } else {
            if w > 0 {
                out.push(1 << 5); // the joint along the baseline
            }
            out.extend(shapes[r.below(8) as usize]);
            w += 1;
        }
    }
    out.truncate(n);
    out
}

/// (top row, bottom row) of a column mask, relative to the baseline.
fn span(m: i32) -> (i32, i32) {
    let (mut lo, mut hi) = (9, -9);
    for b in 0..8 {
        if m >> b & 1 == 1 {
            lo = lo.min(b - 5);
            hi = hi.max(b - 5);
        }
    }
    (lo, hi)
}

/// Ticks spent writing a line (the same at both sizes); the last line of the sheet ends short.
fn n_t(seed: i64, line: i32) -> i32 {
    let mut r = Lcg::new(seed * 977 + line as i64 * 31 + 11);
    if line < NL - 1 { 15 + r.below(6) } else { 9 + r.below(6) }
}

/// (nib x, nib y, line being written or NL = rolling, columns written on it, ticks into the pause or -1).
fn nib(g: &Qg, t: i32, seed: i64) -> (i32, i32, i32, i32, i32) {
    let li = div(t, SLOT + HOP);
    let hd = g.w == HW;
    if li < NL {
        let k = t - li * (SLOT + HOP);
        let nt = n_t(seed, li);
        let cols = letters(g, seed, li, nt);
        let row = g.rows[li as usize];
        let lift = if hd { 2 } else { 1 };
        if k < nt {
            let done = div((k + 1) * g.cpt, 2);
            let (lo, hi) = if done > 0 { span(cols[(done - 1) as usize]) } else { (0, 0) };
            let mut dy = if hd { -1 } else { 0 };
            if lo <= -3 {
                dy = if hd { -3 } else { -1 }; // riding up an ascender
            } else if hi >= 1 {
                dy = if hd { 1 } else { 0 };
            }
            return (g.x0 + done - 1, row + dy, li, done, -1);
        }
        let ex = g.x0 + cols.len() as i32;
        if k < SLOT {
            // pause at the line end: lifted, a slow bob
            return (ex, row - lift - div(k - nt, 3) % 2, li, cols.len() as i32, k - nt);
        }
        let hh = k - SLOT; // 0..3: arc to the next line start / the park
        let (tx, ty) = if li < NL - 1 { (g.x0, g.rows[(li + 1) as usize] - lift) } else { g.park };
        let x = ex + div((tx - ex) * (hh + 1), HOP);
        let y = row - lift + div((ty - row + lift) * (hh + 1), HOP) - [0, lift, lift, 0][hh as usize];
        return (x, y, li, cols.len() as i32, -1);
    }
    let k = t - ROLL_AT; // roll on with the quill parked, then swoop back
    if k < ROLL_N {
        return (g.park.0, g.park.1 - div(k, 3) % 2, NL, 0, -1);
    }
    let hh = (k - ROLL_N) as usize; // anticipation (rise) then touch down at line 0
    (g.swoop.0[hh], g.swoop.1[hh], NL, 0, -1)
}

/// A rolled parchment cylinder standing up, lit from the left, its seams sliding as it turns, with turned
/// wooden knobs and brass collars above and below.
fn roll(c: &mut Canvas, g: &Qg, x0: i32, x1: i32, turn: i32) {
    let hd = g.w == HW;
    let (r0, r1) = (g.r0, g.r1);
    let n = x1 - x0 - 1; // inner width
    let ramp: Vec<i16> = if hd {
        vec![lp("PA0"), lp("PA0"), lp("PA1"), lp("PA1"), lp("PA2"), lp("PA3")]
    } else {
        vec![lp("PA1"), lp("PA3")]
    };
    for y in r0..=r1 {
        c.set(x0, y, lp("OUT"));
        c.set(x1, y, lp("OUT"));
        for i in 0..n {
            let mut v = ramp[(i * ramp.len() as i32 / n) as usize];
            if (i + turn) % g.seam == 0 && 0 < i && i < n - 1 && hd {
                v = if v != lp("PA3") { v + 1 } else { v }; // the edge of the rolled sheet
            }
            c.set(x0 + 1 + i, y, v);
        }
    }
    // knobs: wood cap (BK ramp) + brass collar next to the roll
    if hd {
        for top in [true, false] {
            let yc = if top { r0 - 1 } else { r1 + 1 }; // brass collar row
            let yw = if top { r0 - 2 } else { r1 + 2 }; // wood row
            let ye = if top { r0 - 3 } else { r1 + 3 }; // outline row
            for x in x0 - 1..x1 + 2 {
                let i = x - x0;
                let rim = x == x0 - 1 || x == x1 + 1;
                c.set(x, yc, if rim { lp("OUT") } else if i <= 1 { lp("AU0") } else if i <= n - 2 { lp("AU1") } else { lp("AU2") });
                c.set(x, yw, if rim { lp("OUT") } else if i <= 2 { lp("BK0") } else if i <= n - 1 { lp("BK1") } else { lp("BK2") });
                if x0 <= x && x <= x1 {
                    c.set(x, ye, lp("OUT"));
                }
            }
            for x in x0 + 2..x1 - 1 {
                // the finial
                c.set(x, ye + if top { -1 } else { 1 }, lp("OUT"));
                c.set(x, ye, if x > x0 + 3 { lp("BK1") } else { lp("BK0") });
            }
        }
    } else {
        for y in [r0 - 1, r1 + 1] {
            c.set(x0, y, lp("OUT"));
            c.set(x1, y, lp("OUT"));
            c.set(x0 + 1, y, lp("BK0"));
            c.set(x0 + 2, y, lp("BK1"));
        }
    }
}

pub fn quill(tick: i32, seed: i64, hd: bool) -> Canvas {
    let t = tick.rem_euclid(QUILL_LOOP);
    let g = if hd { &QG_HD } else { &QG_SB };
    let mut c = Canvas::new(g.w, g.h);
    let (nx, mut ny, li, done, pause) = nib(g, t, seed);
    let k = t - ROLL_AT;
    let off = if li == NL && k < ROLL_N { g.roll[k as usize] } else { 0 };
    let (xl, xr) = (g.rl.1, g.rr.0); // the sheet runs between the rolls
    let (s0, s1) = (g.s0, g.s1);
    for x in xl + 1..xr {
        // sheet: lit from the upper left
        c.set(x, s0, lp("OUT"));
        c.set(x, s1, lp("OUT"));
        for y in s0 + 1..s1 {
            let mut v = lp("PA1");
            if y == s0 + 1 && hd {
                v = lp("PA0");
            }
            if y >= s1 - (if hd { 2 } else { 1 }) || x >= xr - (if hd { 2 } else { 1 }) {
                v = lp("PA2"); // the far roll's shade, the curling bottom edge
            }
            c.set(x, y, v);
        }
    }
    // ink: written lines, scrolled left by the roll and swallowed by the left roll
    if li < NL || k < ROLL_N {
        for i in 0..NL {
            if li < i {
                break;
            }
            let cols = letters(g, seed, i, n_t(seed, i));
            let n = if li == i { done } else { cols.len() as i32 };
            let y = g.rows[i as usize];
            for x in 0..n {
                let sx = g.x0 + x - off;
                if sx <= xl {
                    continue;
                }
                for b in 0..8 {
                    if cols[x as usize] >> b & 1 == 1 {
                        let wet = li == i && pause < 0 && x >= n - g.cpt;
                        c.set(sx, y + b - 5, if wet { lp("INK1") } else { lp("INK") });
                    }
                }
            }
            let blot = (li > i || (li == i && pause >= 3 + g.drop)) && i == NL - 1;
            if blot {
                // the fallen ink drop: a full stop
                let bx = g.x0 + cols.len() as i32 - off;
                for dx in 0..if hd { 3 } else { 2 } {
                    if bx + dx > xl {
                        c.set(bx + dx, y, lp("INK"));
                        if hd && dx < 2 {
                            c.set(bx + dx, y - 1, if dx > 0 { lp("INK") } else { lp("INK1") });
                        }
                    }
                }
            }
        }
    }
    roll(&mut c, g, g.rl.0, g.rl.1, off);
    roll(&mut c, g, g.rr.0, g.rr.1, off);
    if li == NL - 1 && 0 <= pause && pause < 3 + g.drop {
        // an ink drop gathers at the nib and falls
        if hd {
            let fy = ny + 1 + [0, 0, 2, 4][pause as usize];
            let rows = ["io", "nn", "nn"];
            let m = 2 + if pause > 0 { 1 } else { 0 };
            c.stamp(nx, fy, &rows[..m], &[('i', lp("INK1")), ('n', lp("INK")), ('o', lp("INK"))]);
        } else {
            c.set(nx, ny + 1 + pause, lp("INK"));
            c.set(nx, ny + 2 + pause, lp("INK"));
        }
    }
    if li == NL && (k == 10 || k == 11) {
        // the fresh parchment glints
        let (gx, gy) = if hd { (40, 30) } else { (10, 7) };
        c.set(gx, gy, lp("FE0"));
        let arm: &[(i32, i32)] = if k == 10 { &[(1, 0), (-1, 0), (0, 1), (0, -1), (2, 0), (-2, 0)] } else { &[(1, 0), (-1, 0)] };
        for (dx, dy) in arm {
            c.set(gx + dx, gy + dy, lp("FE1"));
        }
    }
    let (qx, qy) = qnib(hd);
    ny = ny.max(qy); // the feather tip never leaves the canvas
    c.stamp(nx - qx, ny - qy, if hd { &QUILL_HD[..] } else { &QUILL_SB[..] }, &qkey());
    c
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn loader_book_matches_python() {
        let v: serde_json::Value =
            serde_json::from_str(include_str!("../../../python/rpgtui/data/loader_book_vectors.json")).unwrap();
        let cases = v["cases"].as_array().unwrap();
        assert!(cases.len() >= 96);
        for cs in cases {
            let (tk, sd) = (cs["tick"].as_i64().unwrap() as i32, cs["seed"].as_i64().unwrap());
            let hd = cs["hd"].as_bool().unwrap();
            let f = cs["fn"].as_str().unwrap();
            let got = match f { "book" => book(tk, sd, hd), "quill" => quill(tk, sd, hd), _ => panic!("fn {f}") };
            assert_eq!((got.w, got.h), if hd { (HW, HH) } else { (SW, SH) });
            assert_eq!(got.digest(), cs["digest"].as_str().unwrap(), "{f} tick {tk} seed {sd} hd {hd}");
        }
        for hd in [true, false] {
            for sd in [0, 7] {
                assert_eq!(book(BOOK_LOOP, sd, hd).digest(), book(0, sd, hd).digest(), "book seam {sd}");
                assert_eq!(book(BOOK_LOOP - 1, sd, hd).digest(), book(-1, sd, hd).digest());
                assert_eq!(quill(QUILL_LOOP, sd, hd).digest(), quill(0, sd, hd).digest(), "quill seam {sd}");
                assert_eq!(quill(QUILL_LOOP - 1, sd, hd).digest(), quill(-1, sd, hd).digest());
            }
        }
    }
}
