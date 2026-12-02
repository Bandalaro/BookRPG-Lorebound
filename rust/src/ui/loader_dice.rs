//! Corner loader art: the die, LPC style, two native sizes (HD 96x48 / SB 24x12). Line-for-line twin of
//! python/rpgtui/ui/loader_dice.py (the reference); spec docs/features/corner-loader.md ("HD redraw contract").
//! INTEGER MATH ONLY, pixel-identical (Canvas::digest) to Python.
use crate::art::loaderart::{div, icos, isin, lp, ring, Canvas, Lcg, HH, HW, SH, SW, T};

pub const TUMBLE: i32 = 14; // tick the die lands on (squash)
/// outcome effect ticks after the landing (1.33 s): one per degree, see effect()
pub const EFX: i32 = 16;
pub const REST: i32 = TUMBLE + EFX; // from here the frame is constant (crit: loops every CRIT_LOOP)
/// exceptional .. critical failure (python MOODS)
#[allow(dead_code)]
pub const MOODS: [&str; 6] = ["", "crit", "success", "partial", "fail", "fumble"];
pub const CRIT_LOOP: i32 = 8;

/// per size: canvas w, h, front face FW (square), top face TH rows, side face SD cols, throw distance,
/// hop 1 / hop 2 height factor, ground gap under the die, pip size, the 1's pip size
const GEO_HD: [i32; 11] = [HW, HH, 26, 8, 8, 24, 16, 8, 1, 6, 8];
const GEO_SB: [i32; 11] = [SW, SH, 7, 2, 2, 6, 4, 2, 0, 1, 3];

/// pip grid cells (gx, gy) in 0..2 per d6 value
fn pips(val: i32) -> &'static [(i32, i32)] {
    match val {
        1 => &[(1, 1)],
        2 => &[(2, 0), (0, 2)],
        3 => &[(2, 0), (1, 1), (0, 2)],
        4 => &[(0, 0), (2, 0), (0, 2), (2, 2)],
        5 => &[(0, 0), (2, 0), (1, 1), (0, 2), (2, 2)],
        6 => &[(0, 0), (0, 1), (0, 2), (2, 0), (2, 1), (2, 2)],
        _ => panic!("no pips for {val}"),
    }
}

/// HD numerals: 6x10, 2px strokes, '#' = ink (advance 8)
const FONT_HD: [[&str; 10]; 10] = [
    [".####.", "##..##", "##..##", "##..##", "##..##", "##..##", "##..##", "##..##", "##..##", ".####."],
    ["..##..", ".###..", "####..", "..##..", "..##..", "..##..", "..##..", "..##..", "..##..", "######"],
    [".####.", "##..##", "....##", "....##", "...##.", "..##..", ".##...", "##....", "##....", "######"],
    [".####.", "##..##", "....##", "....##", "..###.", "....##", "....##", "....##", "##..##", ".####."],
    ["...##.", "..###.", ".####.", "##.##.", "##.##.", "######", "...##.", "...##.", "...##.", "...##."],
    ["######", "##....", "##....", "#####.", "....##", "....##", "....##", "....##", "##..##", ".####."],
    [".####.", "##..##", "##....", "##....", "#####.", "##..##", "##..##", "##..##", "##..##", ".####."],
    ["######", "....##", "....##", "...##.", "...##.", "..##..", "..##..", "..##..", "..##..", "..##.."],
    [".####.", "##..##", "##..##", "##..##", ".####.", "##..##", "##..##", "##..##", "##..##", ".####."],
    [".####.", "##..##", "##..##", "##..##", ".#####", "....##", "....##", "##..##", "##..##", ".####."],
];
/// SB numerals: 3x5 (advance 4)
const FONT_SB: [[&str; 5]; 10] = [
    ["###", "#.#", "#.#", "#.#", "###"], [".#.", "##.", ".#.", ".#.", "###"], ["##.", "..#", ".#.", "#..", "###"],
    ["##.", "..#", ".#.", "..#", "##."], ["#.#", "#.#", "###", "..#", "..#"], ["###", "#..", "##.", "..#", "##."],
    [".##", "#..", "###", "#.#", "###"], ["###", "..#", ".#.", ".#.", ".#."], ["###", "#.#", "###", "#.#", "###"],
    ["###", "#.#", "###", "..#", "##."],
];

/// python FUMBLE: the die goes cold grey, the reds one step darker (applied once, not chained)
fn fumble(k: i16) -> Option<i16> {
    let map = [("IV0", "FE1"), ("IV1", "G0"), ("IV2", "G1"), ("IV3", "G2"), ("IV4", "G3"), ("RD0", "RD1"),
               ("RD1", "RD2"), ("RD2", "RD3")];
    map.iter().find(|(a, _)| lp(a) == k).map(|(_, b)| lp(b))
}

fn roll(o: [i32; 3], axis: i32) -> [i32; 3] {
    let [f, t, s] = o;
    if axis == 0 { [t, 7 - f, s] } else { [s, t, 7 - f] }
}

fn unroll(o: [i32; 3], axis: i32) -> [i32; 3] {
    let [f, t, s] = o;
    if axis == 0 { [7 - t, f, s] } else { [7 - s, t, f] }
}

/// Face-local (u, v) -> screen. fc 0 front, 1 top (u < fw, v < th), 2 side (u < sw, v < fh).
fn pt(g: [i32; 6], fc: i32, u: i32, v: i32) -> (i32, i32) {
    let [x0, y0, fw, _fh, th, sw] = g;
    match fc {
        0 => (x0 + u, y0 + th + v),
        1 => (x0 + div(sw * (th - v), th) + u, y0 + v),
        _ => (x0 + fw + u, y0 + th + v - div(th * (u + 1), sw)),
    }
}

/// Is (u, v) inside the pw x ph pixel oval?
fn inside(u: i32, v: i32, pw: i32, ph: i32) -> bool {
    if u < 0 || v < 0 || u >= pw || v >= ph {
        return false;
    }
    let (a, b) = (2 * u + 1 - pw, 2 * v + 1 - ph);
    a * a * ph * ph + b * b * pw * pw <= pw * pw * ph * ph
}

/// An inset oval pip at face-local (u0, v0) (python _pip).
#[allow(clippy::too_many_arguments)]
fn pip(c: &mut Canvas, g: [i32; 6], fc: i32, u0: i32, v0: i32, pw: i32, ph: i32, lit: bool) {
    for v in -1..ph + 1 {
        for u in -1..pw + 1 {
            let mut col = -1;
            if inside(u, v, pw, ph) {
                col = lp("RD1");
                if lit {
                    let rim = !(inside(u - 1, v, pw, ph) && inside(u + 1, v, pw, ph)
                        && inside(u, v - 1, pw, ph) && inside(u, v + 1, pw, ph));
                    let d = (2 * u + 1 - pw) * ph + (2 * v + 1 - ph) * pw;
                    if rim && d <= 0 {
                        col = lp("RD3");
                    } else if !(inside(u - 1, v - 1, pw, ph) && inside(u - 1, v, pw, ph) && inside(u, v - 1, pw, ph)) {
                        col = lp("RD2");
                    } else if rim && d >= pw * ph {
                        col = lp("RD0");
                    }
                }
            } else if lit && (inside(u - 1, v, pw, ph) || inside(u, v - 1, pw, ph))
                && (2 * u + 1 - pw) * ph + (2 * v + 1 - ph) * pw > pw * ph {
                col = lp("IV0");
            }
            if col >= 0 {
                let (x, y) = pt(g, fc, u0 + u, v0 + v);
                c.set(x, y, col);
            }
        }
    }
}

/// The d6 pips of val on face fc (w x h), sized to the face's foreshortening (python _pips).
#[allow(clippy::too_many_arguments)]
fn pips_on(c: &mut Canvas, g: [i32; 6], fc: i32, w: i32, h: i32, val: i32, geo: &[i32; 11], big: bool) {
    let (fwd, pd, p1) = (geo[2], geo[9], geo[10]);
    let mn = if fwd > 8 { 3 } else { 5 };
    if w < mn || h < mn {
        return;
    }
    for &(gx, gy) in pips(val) {
        let sz = if val == 1 { p1 } else { pd };
        let (mut pw, mut ph) = (div(sz * w + div(fwd, 2), fwd), div(sz * h + div(fwd, 2), fwd));
        pw = pw.min(sz);
        ph = ph.min(sz);
        if 3 * pw > w && val != 1 {
            pw = div(w, 3);
        }
        if 3 * ph > h && val != 1 {
            ph = div(h, 3);
        }
        if pw < 1 || ph < 1 {
            return;
        }
        let (mu, mv) = (div(w - 3 * pw, 4).max(0), div(h - 3 * ph, 4).max(0));
        let mut u0 = div(gx * (w - pw - 2 * mu), 2) + mu;
        let mut v0 = div(gy * (h - ph - 2 * mv), 2) + mv;
        if val == 1 {
            u0 = div(w - pw, 2);
            v0 = div(h - ph, 2);
        }
        if pw == 3 && ph == 3 {
            // the small die's 1: a plus reads round
            for (du, dv) in [(1, 0), (0, 1), (1, 1), (2, 1), (1, 2)] {
                let (x, y) = pt(g, fc, u0 + du, v0 + dv);
                c.set(x, y, lp("RD1"));
            }
        } else {
            pip(c, g, fc, u0, v0, pw, ph, big && pw >= 4 && ph >= 4);
        }
    }
}

/// The numeral on the front face, centred, only when it fits (python _text).
fn text(c: &mut Canvas, g: [i32; 6], w: i32, h: i32, txt: &str, hd: bool, ink: i16) {
    let (fw_, fh_, adv) = if hd { (6, 10, 8) } else { (3, 5, 4) };
    let digits: Vec<usize> = txt.bytes().map(|b| (b - b'0') as usize).collect();
    let tw = adv * digits.len() as i32 - (adv - fw_);
    if w < tw || h < fh_ {
        return;
    }
    let (u0, v0) = (div(w - tw, 2), div(h - fh_, 2));
    let ink_at = |u: i32, v: i32| -> bool {
        if u < 0 || v < 0 || v >= fh_ || u >= tw {
            return false;
        }
        let (i, du) = (div(u, adv), u - adv * div(u, adv));
        let row = if hd { FONT_HD[digits[i as usize]][v as usize] } else { FONT_SB[digits[i as usize]][v as usize] };
        du < fw_ && row.as_bytes()[du as usize] == b'#'
    };
    for v in 0..fh_ {
        for u in 0..tw {
            let mut col = -1;
            if ink_at(u, v) {
                col = ink;
                if hd && !(ink_at(u - 1, v) && ink_at(u, v - 1)) {
                    col = lp("RD2");
                }
            }
            if col >= 0 {
                let (x, y) = pt(g, 0, u0 + u, v0 + v);
                c.set(x, y, col);
            }
        }
    }
}

/// Ivory/bone shading per face, light from the upper left (python _face_col).
fn face_col(fc: i32, u: i32, v: i32, w: i32, h: i32, hd: bool) -> i16 {
    if fc == 0 {
        let mut nm = "IV1";
        if v == h - 1 || (u == w - 1 && v > 0) {
            nm = if hd { "IV3" } else { "IV2" };
        } else if hd && (v == h - 2 || u == w - 2) && u > 0 && v > 0 {
            nm = "IV2";
        } else if v == 0 || u == 0 || (hd && v == 1 && u < w - 3) {
            nm = "IV0";
        }
        if v == h - 1 && u == w - 1 {
            nm = if hd { "IV4" } else { "IV3" };
        }
        return lp(nm);
    }
    if fc == 1 {
        let mut nm = "IV0";
        if (hd && v == 0) || (u == w - 1 && h > 1) {
            nm = "IV1";
        }
        return lp(nm);
    }
    let mut nm = "IV3";
    if u == 0 || v == 0 {
        nm = "IV2";
    } else if hd && (v == h - 1 || u == w - 1) {
        nm = "IV4";
    }
    lp(nm)
}

/// Round the silhouette's corners: clear every opaque px with at most 4 opaque 8-neighbours.
fn round(b: &mut Canvas) {
    let mut hit = Vec::new();
    for y in 0..b.h {
        for x in 0..b.w {
            if b.get(x, y) != T {
                let mut n = 0;
                for dy in -1..=1 {
                    for dx in -1..=1 {
                        if (dx != 0 || dy != 0) && b.get(x + dx, y + dy) != T {
                            n += 1;
                        }
                    }
                }
                if n <= 4 {
                    hit.push((x, y));
                }
            }
        }
    }
    for (x, y) in hit {
        b.set(x, y, T);
    }
}

/// ring(c, c, col) of python (ring collects before it paints, so a snapshot is the same).
fn ring_self(c: &mut Canvas, col: i16) {
    let src = c.clone();
    ring(&src, c, col);
}

/// The outlined die body on its own canvas; ox, oy = top-left of the outline box.
#[allow(clippy::too_many_arguments)]
fn die(geo: &[i32; 11], ox: i32, oy: i32, fw: i32, fh: i32, th: i32, sw: i32, o: [i32; 3], txts: &[String],
       numeral: bool, mood: &str, big: bool) -> Canvas {
    let hd = geo[0] == HW;
    let mut b = Canvas::new(geo[0], geo[1]);
    let g = [ox + 1, oy + 1, fw, fh, th, sw];
    for v in 0..fh {
        for u in 0..fw {
            let (x, y) = pt(g, 0, u, v);
            b.set(x, y, face_col(0, u, v, fw, fh, hd));
        }
    }
    for v in 0..th {
        for u in 0..fw {
            let (x, y) = pt(g, 1, u, v);
            b.set(x, y, face_col(1, u, v, fw, th, hd));
        }
    }
    for u in 0..sw {
        for v in 0..fh {
            let (x, y) = pt(g, 2, u, v);
            b.set(x, y, face_col(2, u, v, sw, fh, hd));
        }
    }
    if hd {
        round(&mut b);
    }
    let fum = mood == "fumble";
    if numeral {
        text(&mut b, g, fw, fh, &txts[o[0] as usize], hd, lp("RD1"));
        // numerals only on the front; a big top/side face shows a blurred dash, a number seen mid-spin
        let dl = if hd { 18 } else { 4 };
        if th >= if hd { 12 } else { 4 } {
            for u in div(fw - dl, 2)..div(fw - dl, 2) + dl {
                for dv in 0..2 {
                    let (x, y) = pt(g, 1, u, div(th, 2) - 1 + dv);
                    b.set(x, y, if dv != 0 { lp("RD2") } else { lp("RD1") });
                }
            }
        }
        if sw >= if hd { 16 } else { 4 } {
            for u in div(sw - dl, 2)..div(sw - dl, 2) + dl {
                for dv in 0..2 {
                    let (x, y) = pt(g, 2, u, div(fh, 2) - 1 + dv);
                    b.set(x, y, if dv != 0 { lp("RD2") } else { lp("RD1") });
                }
            }
        }
    } else {
        pips_on(&mut b, g, 0, fw, fh, o[0], geo, big);
        pips_on(&mut b, g, 1, fw, th, o[1], geo, big);
        pips_on(&mut b, g, 2, sw, fh, o[2], geo, big);
    }
    if fum {
        for y in 0..b.h {
            for x in 0..b.w {
                if let Some(k) = fumble(b.get(x, y)) {
                    b.set(x, y, k);
                }
            }
        }
    }
    ring_self(&mut b, lp("OUT"));
    b
}

/// A 4-point twinkle: white core, gold arms (longer when big).
fn star(c: &mut Canvas, x: i32, y: i32, big: bool, hd: bool) {
    c.set(x, y, lp("FE0"));
    for (dx, dy) in [(1, 0), (-1, 0), (0, 1), (0, -1)] {
        c.set(x + dx, y + dy, if hd || big { lp("GL0") } else { lp("GL1") });
        if hd {
            c.set(x + 2 * dx, y + 2 * dy, lp("GL1"));
            if big {
                c.set(x + 3 * dx, y + 3 * dy, lp("GL1"));
                c.set(x + dx + dy, y + dy + dx, lp("GL1"));
            }
        }
    }
}

/// A particle: HD a 4x4 rounded blob with a bright core up-left, SB a 2x1 dash.
fn mote(c: &mut Canvas, x: i32, y: i32, col: i16, core: i16, hd: bool) {
    if hd {
        c.rect(x + 1, y, 2, 4, col);
        c.rect(x, y + 1, 4, 2, col);
        c.set(x + 1, y + 1, core);
    } else {
        c.set(x, y, core);
        c.set(x + 1, y, col);
    }
}

/// A 2px line (a 2x2 brush).
fn thick(c: &mut Canvas, x0: i32, y0: i32, x1: i32, y1: i32, col: i16) {
    c.line(x0, y0, x1, y1, col);
    c.line(x0 + 1, y0, x1 + 1, y1, col);
    c.line(x0, y0 + 1, x1, y1 + 1, col);
    c.line(x0 + 1, y0 + 1, x1 + 1, y1 + 1, col);
}

fn silhouette(c: &Canvas) -> Canvas {
    let mut m = Canvas::new(c.w, c.h);
    for y in 0..c.h {
        for x in 0..c.w {
            if c.get(x, y) != T {
                m.set(x, y, 0);
            }
        }
    }
    m
}

/// Outcome effect (python _effect), e = ticks since landing, die box x0..x1, top oy; front=false draws what
/// sits behind the die.
#[allow(clippy::too_many_arguments)]
fn effect(c: &mut Canvas, geo: &[i32; 11], e: i32, mood: &str, seed: i64, x0: i32, x1: i32, oy: i32, front: bool) {
    let hd = geo[0] == HW;
    let (cw, ch) = (geo[0], geo[1]);
    let (cx, cy) = (div(x0 + x1, 2), div(oy + ch, 2));
    let mut r = Lcg::new(seed * 31 + 5);
    if mood == "crit" && !front {
        if hd && e < 10 {
            for i in 0..8 {
                let a = i * 8 + 4 * (i % 2);
                let (r0, ry, ln) = (24 + 2 * e, 20 + e, if i % 2 != 0 { 6 } else { 10 });
                let col = if e < 3 { lp("FE0") } else if e < 7 { lp("GL0") } else { lp("GL1") };
                thick(c, cx + div(icos(a) * r0, 256), cy + div(isin(a) * ry, 256),
                      cx + div(icos(a) * (r0 + ln), 256), cy + div(isin(a) * (ry + div(ln, 2)), 256), col);
            }
        }
    } else if mood == "crit" {
        if !hd && e < 6 {
            // the small die's rays: dashes flying out level
            let col = if e < 2 { lp("FE0") } else if e < 4 { lp("GL0") } else { lp("GL1") };
            c.line(x0 - 3 - e, cy, x0 - 2 - e, cy, col);
            c.line(x1 + 2 + e, cy, x1 + 3 + e, cy, col);
        }
        for _ in 0..if hd { 5 } else { 3 } {
            let (sx, sy, s0) = if hd {
                (4 + r.below(88), 3 + r.below(18), 1 + r.below(8))
            } else {
                (1 + r.below(22), 1 + r.below(4), 1 + r.below(8))
            };
            if s0 <= e && e < s0 + 6 {
                star(c, sx, sy, e - s0 == 2 || e - s0 == 3, hd);
            }
        }
    } else if mood == "success" && e < 11 {
        // a ground ring around the die's base: its back half behind the die, its front half over it
        let (rx, ry) = if hd { (10 + 3 * e, 2 + div(e, 3)) } else { (div(x1 - x0, 2) + 1 + div(e, 2), 1) };
        let gy = ch - 1 - ry;
        let col = if e < 4 { lp("GR0") } else if e < 8 { lp("GR1") } else { lp("GR2") };
        for a in 0..64 {
            let sn = isin(a);
            if (sn > 0) == front {
                let (px, py) = (cx + div(icos(a) * rx, 256), gy + div(sn * ry, 256));
                let (qx, qy) = (cx + div(icos(a + 1) * rx, 256), gy + div(isin(a + 1) * ry, 256));
                c.line(px, py, qx, qy, col);
                if hd {
                    c.line(px + 1, py, qx + 1, qy, col);
                }
            }
        }
        if front {
            for _ in 0..if hd { 5 } else { 2 } {
                let (sx, d0) = (x0 - 8 + r.below(x1 - x0 + 14), r.below(4));
                if d0 <= e && e < d0 + 8 {
                    let d = e - d0;
                    let sy = if hd { oy - 1 - d } else { oy + 2 - div(d, 2) };
                    mote(c, sx, sy, if d < 5 { lp("GR1") } else { lp("GR2") }, if d < 5 { lp("GR0") } else { lp("GR1") }, hd);
                }
            }
        }
    } else if mood == "partial" && front {
        if e < 12 {
            for k in 0..if hd { 5 } else { 2 } {
                let (px, py);
                if hd {
                    let (vx, vy) = (1 + k + r.below(2), 2 + r.below(4));
                    px = x1 - 6 + vx * e;
                    py = oy + 3 - vy * e + div(e * e, 2);
                } else {
                    let (vx, vy) = (1 + r.below(2), 1 + r.below(2));
                    px = x1 - 2 + div(vx * e, 2);
                    py = oy + 1 - div(vy * e, 2) + div(e * e, 8);
                }
                let col = if e < 4 { lp("AM0") } else if e < 8 { lp("AM1") } else { lp("WI2") };
                mote(c, px, py, col, if e < 3 { lp("FE0") } else if e < 7 { lp("GL0") } else { col }, hd);
            }
        }
    } else if mood == "fail" && (front || hd) {
        if e < 13 {
            let mut p = Canvas::new(cw, ch);
            for k in 0..if hd { 3 } else { 2 } {
                if hd {
                    if (k == 1) == front {
                        continue; // the centre puff sits behind the die
                    }
                    let rad = [3, 4, 5, 6, 6, 6, 6, 5, 5, 4, 4, 3, 3][e as usize] - (k % 2);
                    let ramp = if e < 8 { [lp("G0"), lp("G1"), lp("G2")] } else { [lp("G1"), lp("G2"), lp("G2")] };
                    let py = if k == 1 { oy + 2 - div(e, 2) } else { oy + 8 - div(2 * e, 3) };
                    p.ball(cx + (k - 1) * (16 + e), py, rad, &ramp);
                    if rad >= 4 {
                        // a second lobe makes it a cloud
                        p.ball(cx + (k - 1) * (16 + e + rad - 1), py - rad + 1, rad - 2, &ramp);
                    }
                } else {
                    let sx = if k == 0 { x0 - 2 - div(e, 3) } else { x1 + 1 + div(e, 3) };
                    let sy = oy + 2 - div(e, 3);
                    p.rect(sx, sy, 2, if e < 9 { 2 } else { 1 }, if e < 9 { lp("G1") } else { lp("G2") });
                    if e < 9 {
                        p.set(sx, sy, lp("G0"));
                    }
                }
            }
            if hd {
                ring_self(&mut p, if e < 8 { lp("G3") } else { lp("G2") });
            }
            c.over(&p);
        }
    } else if mood == "fumble" && front {
        if e < 3 {
            let m = silhouette(c);
            ring(&m, c, if e < 2 { lp("RD0") } else { lp("RD1") });
            if hd {
                let m = silhouette(c);
                ring(&m, c, if e < 2 { lp("RD1") } else { lp("RD2") });
            }
        }
        if e < if hd { 12 } else { 7 } {
            for k in 0..if hd { 4 } else { 2 } {
                let sd = if k % 2 != 0 { 1 } else { -1 };
                let vx = 1 + r.below(2);
                if hd {
                    let px = (if k % 2 != 0 { x1 - 2 } else { x0 - 2 }) + sd * (vx + k / 2) * e;
                    let py = oy + 6 + 6 * (k / 2) - 3 * e + div(e * e, 2);
                    let mut s = Canvas::new(cw, ch);
                    s.rect(px, py, 5, 2, lp("G0"));
                    s.rect(px + if k % 2 != 0 { 2 } else { 0 }, py + 2, 3, 1, lp("G1"));
                    s.rect(px, py, 2, 1, lp("FE1"));
                    ring_self(&mut s, lp("OUT"));
                    c.over(&s);
                } else {
                    let px = (if k % 2 != 0 { x1 + 1 } else { x0 - 2 }) + sd * div(vx * e, 2);
                    let py = oy + 2 - e + div(e * e, 6);
                    c.rect(px, py, 2, 1, lp("G0"));
                }
            }
        }
    }
}

/// The fumble's crack down the front face, between the pip columns (python _crack).
fn crack(c: &mut Canvas, hd: bool, x: i32, oy: i32, fw: i32, th: i32) {
    let (mx, y0) = (x + 1 + div(2 * fw, 3), oy + th + 1);
    if !hd {
        c.line(mx, y0, mx, y0 + 1, lp("OUT"));
        c.set(mx - 1, y0 + 2, lp("OUT"));
        return;
    }
    c.line(mx, y0, mx + 1, y0 - 2, lp("OUT")); // over the edge into the top face
    let (mut px, mut py) = (mx, y0);
    for (dx, dy) in [(-1, 3), (0, 6), (-1, 9), (0, 12), (-1, 15)] {
        c.line(px, py, mx + dx, y0 + dy, lp("OUT"));
        px = mx + dx;
        py = y0 + dy;
    }
}

pub fn frame(tick: i32, face: i32, mood: &str, seed: i64, hd: bool) -> Canvas {
    let geo = if hd { &GEO_HD } else { &GEO_SB };
    let [cw, ch, fwd, thd, sdd, trav, hx1, hx2, gap, _, _] = *geo;
    let t = tick.max(0);
    let numeral = !(1..=6).contains(&face);
    let val = face.clamp(0, 999);
    let txt = val.to_string();
    let n = txt.len() as i32;
    let mut fwr = if hd { 8 * n - 2 + 8 } else { 4 * n - 1 + 4 };
    if !numeral || fwr < fwd {
        fwr = fwd;
    }
    let wd = fwr + sdd + 2;
    let mut r = Lcg::new(seed);
    let dirn = r.below(2);
    let l1 = 6 + r.below(2); // hop 1 length (hop 2 = the rest up to TUMBLE)
    let axes = [r.below(2), r.below(2), r.below(2)]; // axis of each quarter turn
    let fr = if numeral { 1 } else { face };
    let adj: Vec<i32> = (1..7).filter(|&k| k != fr && k != 7 - fr).collect();
    let top = adj[r.below(4) as usize];
    let adj2: Vec<i32> = adj.iter().copied().filter(|&k| k != top && k != 7 - top).collect();
    let side = adj2[r.below(2) as usize];
    // numeral die: face id -> label (the landing face carries the real value)
    let mut txts = vec![String::new()];
    for _ in 0..6 {
        txts.push(r.below(10).to_string());
    }
    if numeral {
        txts[fr as usize] = txt.clone();
    }
    let mut o = [fr, top, side];
    for i in (0..3).rev() {
        o = unroll(o, axes[i]);
    }

    let xe = div(cw - wd, 2);
    let xs = (if dirn == 0 { xe - trav } else { xe + trav }).clamp(0, cw - wd);

    // pose
    let sq = if hd { 2 } else { 1 }; // squash depth
    let tmin = if hd { 3 } else { 1 }; // top face rows while it spins on its side axis
    let (mut fw, mut fh, mut th, mut sw, mut lift, mut x, mut q, mut big) = (fwr, fwd, thd, sdd, 0, xe, 3, true);
    if t >= TUMBLE {
        if t == TUMBLE {
            th = if hd { thd - sq * 2 } else { 1 }; // landing squash
            fh = fwd - sq;
            fw = fwr + 2 * sq;
        } else if t == TUMBLE + 1 {
            lift = if hd { 3 } else { 1 }; // settle bounce
        } else if t == TUMBLE + 2 {
            lift = if hd { 1 } else { 0 };
            if !hd {
                fw = fwr + 1;
            }
        }
    } else if t == 0 {
        x = xs; // at rest, about to be thrown
        q = 0;
    } else {
        x = xs + div((xe - xs) * (t - 1), TUMBLE - 1);
        let (k, ln, hx, turns, qb) = if t < 1 + l1 { (t - 1, l1, hx1, 2, 0) } else { (t - 1 - l1, TUMBLE - 1 - l1, hx2, 1, 2) };
        lift = div(2 * hx * k * (ln - k), ln * ln);
        let ph = div(256 * turns * k, ln);
        q = qb + div(ph, 256);
        let frac = ph - 256 * div(ph, 256);
        th = tmin;
        sw = sdd;
        big = false;
        let tot = fwd + thd - 1;
        if t == 1 {
            th = if hd { thd - sq * 2 } else { 1 }; // anticipation crouch
            fh = fwd - sq;
            fw = fwr + 2 * sq;
            big = true;
        } else if q < 3 && axes[q as usize] == 0 {
            th = tmin + div((tot - 2 * tmin) * frac, 256);
            fh = tot - th;
        } else if q < 3 {
            sw = sdd + div((fwr - sdd) * frac, 256);
            fw = fwr + sdd - sw;
        }
    }
    for &a in axes.iter().take(q as usize) {
        o = roll(o, a);
    }

    let hdt = th + fh + 2;
    let oy = ch - gap - hdt - lift;
    let e = t - TUMBLE;
    let mut c = Canvas::new(cw, ch);
    let xr = x + fw + sw + 1; // right edge of the outline box
    // ground shadow (light from the upper left: it falls a little to the right), shrinking as the die rises
    if hd {
        let (l0, r0) = (x + 3 + lift, xr + 3 - lift);
        c.rect(l0 + 2, ch - 2, r0 - l0 - 3, 1, lp("SH"));
        c.rect(l0, ch - 1, r0 - l0 + 1, 1, lp("SH"));
    } else if lift > 0 {
        c.line(x + 1 + lift, ch - 1, xr - lift, ch - 1, lp("SH"));
    }
    if (2..=4).contains(&t) {
        // launch streaks trailing the throw
        let sx = if xs < xe { -1 } else { 1 };
        let tx = if xs < xe { x - 3 } else { xr + 3 };
        if hd {
            c.rect(tx + if sx < 0 { sx * 10 } else { 0 }, oy + 10, 10, 2, lp("IV3"));
            c.rect(tx + if sx < 0 { sx * 6 } else { 0 }, oy + 22, 6, 2, lp("IV3"));
            c.rect(tx - sx * 2 + if sx < 0 { sx * 4 } else { 0 }, oy + 16, 4, 1, lp("FE2"));
        } else {
            let tx = if xs < xe { x - 1 } else { xr + 1 };
            c.line(tx, oy + 2, tx + sx, oy + 2, lp("IV3"));
            c.line(tx, oy + 5, tx + 2 * sx, oy + 5, lp("IV3"));
        }
    }
    if (TUMBLE..=TUMBLE + 2).contains(&t) {
        // landing dust: puffs kick out and rise
        let d = t - TUMBLE;
        let col = if d == 0 { lp("FE1") } else if d == 1 { lp("FE2") } else { lp("G1") };
        let dk = if d == 0 { lp("FE2") } else if d == 1 { lp("G1") } else { lp("G2") };
        for (sx, bx) in [(-1, x - 2), (1, xr + 2)] {
            if hd {
                let px = bx + sx * 4 * d - if sx < 0 { 3 } else { 0 };
                let mut p = Canvas::new(cw, ch);
                p.ball(px + 2, ch - 3 - 2 * d, 3 - if d == 2 { 1 } else { 0 }, &[col, dk, dk]);
                c.over(&p);
            } else {
                let px = bx + sx * d - if sx < 0 { 1 } else { 0 };
                c.rect(px, ch - 1 - d, 2, 1, col);
            }
        }
    }
    if (0..EFX).contains(&e) {
        effect(&mut c, geo, e, mood, seed, x, xr, oy, false);
    }
    let b = die(geo, x, oy, fw, fh, th, sw, o, &txts, numeral, mood, big);
    c.over(&b);
    if mood == "fumble" && e >= 1 {
        crack(&mut c, hd, x, oy, fw, th);
    }
    if (0..EFX).contains(&e) {
        effect(&mut c, geo, e, mood, seed, x, xr, oy, true);
    }
    if mood == "crit" && t >= TUMBLE {
        let ph = (t - TUMBLE).rem_euclid(CRIT_LOOP);
        let hot = (2..=5).contains(&ph);
        let mut hc = Canvas::new(cw, ch); // the halo hugs the die, over its shadow too
        ring(&b, &mut hc, if hot { lp("GL0") } else { lp("GL1") });
        if hot && hd && (ph == 3 || ph == 4) {
            let mut m = silhouette(&b);
            m.over(&hc);
            ring(&m, &mut hc, lp("GL1"));
        }
        c.over(&hc);
        if hot && hd {
            // twinkles in the empty space beside the die
            let sx = if ph % 2 == 0 { x - 10 } else { xr + 12 };
            let sy = if ph % 2 == 0 { 10 } else { 24 };
            star(&mut c, sx, sy, ph == 3 || ph == 4, hd);
        } else if hot {
            star(&mut c, if ph % 2 == 0 { x - 2 } else { xr + 3 }, if ph % 2 == 0 { 2 } else { 5 }, false, hd);
        }
    }
    c
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn loader_dice_matches_python() {
        let v: serde_json::Value =
            serde_json::from_str(include_str!("../../../python/rpgtui/data/loader_dice_vectors.json")).unwrap();
        let cases = v["cases"].as_array().unwrap();
        assert!(cases.len() >= 2 * 12);
        for cs in cases {
            let (tk, sd) = (cs["tick"].as_i64().unwrap() as i32, cs["seed"].as_i64().unwrap());
            let (fc, md, hd) = (cs["face"].as_i64().unwrap() as i32, cs["mood"].as_str().unwrap(), cs["hd"].as_bool().unwrap());
            let f = frame(tk, fc, md, sd, hd);
            assert_eq!((f.w, f.h), if hd { (HW, HH) } else { (SW, SH) });
            assert_eq!(f.digest(), cs["digest"].as_str().unwrap(), "{cs}");
        }
        for hd in [true, false] {
            for f in [1, 2, 3, 4, 5, 6, 20, 100, 999, 0, -5, 5000] {
                for sd in [0, 7] {
                    for md in ["", "fumble", "success", "partial", "fail"] {
                        let rest = frame(REST, f, md, sd, hd).digest();
                        for k in [1, 5, 17] {
                            assert_eq!(frame(REST + k, f, md, sd, hd).digest(), rest, "rest {f} {sd} {md:?} {hd}");
                        }
                    }
                    for k in 0..CRIT_LOOP {
                        assert_eq!(frame(REST + k, f, "crit", sd, hd).digest(),
                                   frame(REST + k + 3 * CRIT_LOOP, f, "crit", sd, hd).digest(), "crit {f} {sd} {hd}");
                    }
                }
            }
        }
    }
}
