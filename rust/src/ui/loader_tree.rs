//! Corner loader art: seed -> sprout -> tree -> wind -> withers -> seed (GM saving / long waits).
//! LPC style at two native sizes (HD 96x48 Sixel, SB 24x12 half-block), LPAL indices only.
//! Line-for-line twin of python/rpgtui/ui/loader_tree.py (spec: docs/features/corner-loader.md, HD redraw contract).
//! INTEGER MATH ONLY; python `%` = rem_euclid, every possibly-negative division via div().
use crate::art::loaderart::{div, icos, isin, lp, ring, Canvas, Lcg, HH, HW, SH, SW, T};

pub const TREE_LOOP: i32 = 120;

const LAND: i32 = 14;
const SINK: i32 = 18;
const SPROUT: i32 = 26;
const GROW: i32 = 38;
const CALM: i32 = 66;
const WIND: i32 = 78;
const WITHER: i32 = 104;
const SUNK: i32 = 118;

type Spr = &'static [&'static str];

/// Per-size tables (HD / SB): all hand-set, one drawing path.
struct Geo {
    w: i32,
    h: i32,
    gx: i32,
    gy: i32,
    mw: i32,
    mh: i32,
    th: i32,
    th0: i32,
    bw: i32,
    tw: i32,
    bend_d: i32,
    embed: i32,
    seed: Spr,
    squash: Spr,
    stem0: i32,
    stem1: i32,
    stw: i32,
    half_l: (i32, i32, Spr),
    half_r: (i32, i32, Spr),
    open_l: (i32, i32, Spr),
    open_r: (i32, i32, Spr),
    /// foliage clumps back -> front: (cx, cy, r, grow start in p 0..256, branch root row on the trunk or -1)
    clumps: &'static [(i32, i32, i32, i32, i32)],
    /// lobe centre offsets in r/8 units, low ones first
    lobes: &'static [(i32, i32)],
    jit: i32,
    bthick: i32,
    twig: i32,
    root: i32,
    tufts: &'static [(i32, i32)],
    pebbles: &'static [(i32, i32)],
    nleaf: i32,
    nstreak: i32,
    slen: (i32, i32),
    sspeed: i32,
    sy: (i32, i32),
}

const HD: Geo = Geo {
    w: HW, h: HH, gx: 48, gy: 40, mw: 31, mh: 7,
    th: 22, th0: 12, bw: 5, tw: 3, bend_d: 1700,
    embed: 2,
    seed: &["..OOO..", ".OhabO.", "OhaabcO", "OaabbcO", "ObbbccO", "ObbcccO", ".OcccO.", "..OOO.."],
    squash: &["..OOOOO..", ".OhaabbO.", "OaabbbbcO", "ObbbbcccO", ".OcccccO.", "..OOOOO.."],
    stem0: 4, stem1: 12, stw: 2,
    half_l: (-3, -2, &["aa.", "aba", ".bb"]), half_r: (2, -2, &[".bc", "bbc", "cc."]),
    open_l: (-6, -3, &[".aa...", "aaabb.", ".abbbb", "...bbb"]),
    open_r: (2, -3, &["...bc.", "..bbcc", "bbbcc.", "bbc..."]),
    clumps: &[(41, 10, 7, 60, 22), (56, 9, 7, 80, 21), (48, 14, 9, 15, -1), (36, 18, 7, 105, 27),
              (61, 17, 7, 125, 26), (41, 24, 5, 150, 31), (56, 23, 5, 165, 30)],
    lobes: &[(-5, 4), (5, 5), (0, -6), (-6, -3), (6, -2)],
    jit: 2, bthick: 2, twig: 3, root: 2,
    tufts: &[(-24, 3), (-15, 2), (13, 2), (22, 3)],
    pebbles: &[(-9, 5), (17, 4)],
    nleaf: 5, nstreak: 10, slen: (14, 16), sspeed: 10, sy: (3, 30),
};

const SB: Geo = Geo {
    w: SW, h: SH, gx: 12, gy: 9, mw: 10, mh: 1,
    th: 6, th0: 4, bw: 2, tw: 1, bend_d: 1280,
    embed: 1,
    seed: &[".OO.", "OhbO", "ObcO", ".OO."],
    squash: &[".OOO.", "OhbcO", ".OOO."],
    stem0: 1, stem1: 4, stw: 1,
    half_l: (-1, 0, &["a"]), half_r: (1, 0, &["c"]),
    open_l: (-2, -1, &["aa", ".b"]), open_r: (1, -1, &["bc", "b."]),
    clumps: &[(10, 2, 2, 60, 5), (14, 2, 2, 80, 5), (12, 3, 3, 15, -1), (9, 5, 2, 120, 6), (15, 5, 2, 140, 6)],
    lobes: &[],
    jit: 0, bthick: 1, twig: 0, root: 1,
    tufts: &[(-7, 1), (7, 1)],
    pebbles: &[],
    nleaf: 2, nstreak: 6, slen: (5, 4), sspeed: 4, sy: (1, 7),
};

const LEAF_HD: [Spr; 4] = [&["ab", ".c"], &["abc"], &["a.", "bc"], &["ab", "bc"]]; // tumble frames
const LEAF_SB: [Spr; 2] = [&["ab"], &["a", "c"]];

/// Colour ramps (python module constants).
struct Pal {
    out: i16,
    bk: [i16; 4],
    lf: [i16; 4],
    ye: [i16; 4],
    br: [i16; 4],
    so: [i16; 3],
    grass: [i16; 3],
}

fn pal() -> Pal {
    Pal {
        out: lp("OUT"),
        bk: [lp("BK0"), lp("BK1"), lp("BK2"), lp("SH")],
        lf: [lp("LF0"), lp("LF1"), lp("LF2"), lp("LF3")],
        ye: [lp("WI0"), lp("WI1"), lp("WI2"), lp("LE2")], // turned (yellow)
        br: [lp("WI1"), lp("WI2"), lp("LE2"), lp("LE3")], // late (brown)
        so: [lp("SO0"), lp("SO1"), lp("SO2")],
        grass: [lp("LF0"), lp("LF1"), lp("LF2")],
    }
}

/// Smoothstep 0..256 for t in 0..n (cosine in/out).
fn ease(t: i32, n: i32) -> i32 {
    if t <= 0 {
        return 0;
    }
    if t >= n {
        return 256;
    }
    div(256 - icos(div(t * 32, n)), 2)
}

fn ease_out(t: i32, n: i32) -> i32 {
    if t <= 0 {
        return 0;
    }
    if t >= n {
        return 256;
    }
    isin(div(t * 16, n))
}

fn clamp(v: i32, lo: i32, hi: i32) -> i32 {
    if v < lo { lo } else if v > hi { hi } else { v }
}

/// Soil mound with a grass lip, LPC ramp lit upper left, pebbles and grass tufts that lean in the wind.
fn mound(c: &mut Canvas, g: &Geo, pl: &Pal, wd: i32, gust: i32) {
    let hd = g.w == HW;
    let mut m = Canvas::new(g.w, g.h);
    for x in g.gx - g.mw..=g.gx + g.mw {
        let dx = x - g.gx;
        let top = g.gy + div(dx * dx * g.mh, g.mw * g.mw);
        for y in top..g.h {
            let d = y - top;
            let col = if d == 0 {
                if dx < -div(g.mw, 3) { pl.grass[0] } else { pl.grass[1] }
            } else if d == 1 && (x.rem_euclid(3) != 0) == hd {
                pl.grass[2] // grass lip (HD: 2 of 3 cols)
            } else if dx * 2 + d * 3 < -g.mw && d <= 3 {
                pl.so[0]
            } else if dx * 2 > g.mw || y >= g.h - 1 - div(g.mh, 4) {
                pl.so[2]
            } else {
                pl.so[1]
            };
            m.set(x, y, col);
        }
    }
    for &(dx, dy) in g.pebbles {
        // 3x2 pebbles: lit top-left, dark bottom-right
        let (x, y) = (g.gx + dx, g.gy + div(dx * dx * g.mh, g.mw * g.mw) + dy);
        m.stamp(x, y, &["ab.", "bcc"], &[('a', lp("G0")), ('b', lp("G1")), ('c', lp("G2"))]);
    }
    let lean = if gust > 64 { div(gust * wd + 128 * wd, 256) } else { 0 };
    for &(dx, ht) in g.tufts {
        let x0 = g.gx + dx;
        let top = g.gy + div(dx * dx * g.mh, g.mw * g.mw);
        for b in 0..(if hd { 3 } else { 1 }) {
            // blades: left lit, short outer blades
            let bx = x0 + b * 2 - if hd { 2 } else { 0 };
            let bh = ht - if b != 1 && hd { 1 } else { 0 };
            for k in 1..=bh {
                let sway = if k == bh && bh > 1 { lean } else { 0 };
                let kx = if k < bh || b == 1 { 0 } else { b - 1 };
                m.set(bx + sway + kx, top - k, if b == 0 { pl.grass[0] } else { pl.grass[1] });
            }
            if hd {
                m.set(bx + 1, top - 1, pl.grass[2]); // 2-px blade base
            }
        }
    }
    let mut o = Canvas::new(g.w, g.h);
    ring(&m, &mut o, pl.out);
    c.over(&o);
    c.over(&m);
}

/// Composite the plant layer (rows < below) with a 1px OUT outline (4-neighbour).
fn rows(c: &mut Canvas, lay: &Canvas, g: &Geo, below: i32, out: i16) {
    let mut o = Canvas::new(g.w, g.h);
    ring(lay, &mut o, out);
    for y in 0..below {
        for x in 0..g.w {
            let v = lay.px[y as usize][x as usize];
            if v != T {
                c.set(x, y, v);
            } else if o.px[y as usize][x as usize] != T && y < g.gy {
                c.set(x, y, out);
            }
        }
    }
}

pub fn tree(tick: i32, seed: i64, hd: bool) -> Canvas {
    let g = if hd { &HD } else { &SB };
    let pl = pal();
    let t = tick.rem_euclid(TREE_LOOP);
    let ncl = g.clumps.len();
    let mut rng = Lcg::new(seed * 7919 + 17);
    let wd = if rng.below(2) == 0 { 1 } else { -1 };
    let jx: Vec<i32> = (0..ncl).map(|_| if g.jit != 0 { rng.below(2 * g.jit + 1) - g.jit } else { 0 }).collect();
    let mut order: Vec<usize> = (0..ncl).collect(); // turn / strip order (Fisher-Yates)
    for i in (1..ncl).rev() {
        let j = rng.below(i as i32 + 1) as usize;
        order.swap(i, j);
    }
    let mut rank = vec![0i32; ncl];
    for (i, &o) in order.iter().enumerate() {
        rank[o] = i as i32;
    }

    // wind: gust 0..256 and the bend (x256 at the top of the bend lever)
    let mut gust = 0;
    if (WIND..WITHER + 4).contains(&t) {
        gust = if t < WITHER - 2 { ease(t - WIND, 8) } else { 256 - ease(t - (WITHER - 2), 6) };
    }
    let mut bend = div(isin(t * 3) * 64 * ease(t - (CALM - 8), 8), 65536);
    bend += div(gust * (288 + div(isin(t * 9) * 80, 256)), 256) * wd;

    let mut c = Canvas::new(g.w, g.h);
    if (WIND - 4..SUNK).contains(&t) && hd {
        // HD: behind the tree
        streaks(&mut c, g, t, wd, seed);
    }
    mound(&mut c, g, &pl, wd, gust);

    let seed_key = [('O', pl.out), ('a', lp("BK0")), ('b', lp("BK1")), ('c', lp("BK2")), ('h', lp("PA1"))];
    if t < SPROUT {
        // the seed
        let (mut spr, mut sx) = (g.seed, g.gx - div(g.seed[0].len() as i32 - 1, 2));
        let n = spr.len() as i32;
        let land = g.gy - n + g.embed;
        let sy = if t < LAND {
            -n + div((land + n) * t * t, (LAND - 1) * (LAND - 1))
        } else if t == LAND {
            spr = g.squash;
            sx = g.gx - div(g.squash[0].len() as i32 - 1, 2);
            g.gy - spr.len() as i32 + g.embed
        } else if t < SINK {
            land - [div(n, 3) + 1, div(n, 3), 1][(t - LAND - 1) as usize]
        } else {
            land + div((t - SINK) * (n - 1), SPROUT - SINK - 1)
        };
        let mut lay = Canvas::new(g.w, g.h);
        lay.stamp(sx, sy, spr, &seed_key);
        for y in 0..g.gy {
            // the mound hides what has sunk (rows >= gy are never copied)
            for x in 0..g.w as usize {
                let v = lay.px[y as usize][x];
                if v != T {
                    c.px[y as usize][x] = v;
                }
            }
        }
        return c;
    }

    let mut lay = Canvas::new(g.w, g.h);
    if t < GROW {
        // sprout
        let s = g.stem0 + div(ease_out(t - SPROUT, 7) * (g.stem1 - g.stem0), 256);
        let top = g.gy - s;
        for y in top..=g.gy {
            for i in 0..g.stw {
                lay.set(g.gx + i, y, pl.lf[1 + i as usize]);
            }
        }
        if t >= SPROUT + 8 {
            leafpair(&mut lay, g, &pl, top, true);
        } else if t >= SPROUT + 5 {
            leafpair(&mut lay, g, &pl, top, false);
        }
        shear(&mut lay, g, bend);
        rows(&mut c, &lay, g, g.gy + 1, pl.out);
        return c;
    }

    // ---- the tree: growth p, wither, sink ----
    let p = ease(t - GROW, CALM - GROW - 2);
    let wth = ease(t - WITHER, SUNK - WITHER - 6); // 0..256 wither (branches, colour)
    let sink = div(ease(t - WITHER - 2, SUNK - WITHER - 4) * (g.th + 3), 256);
    let dk: usize = if wth > 96 { 1 } else { 0 };
    let th = g.th0 + div(p * (g.th - g.th0), 256);
    let ttop = g.gy - th;
    let sapling = p < 40;
    for y in ttop..=g.gy {
        // trunk: tapers, lit left, bark grooves
        if sapling {
            for i in 0..g.stw {
                lay.set(g.gx + i, y, pl.lf[1 + i as usize]);
            }
            continue;
        }
        let w = g.tw + div((g.bw - g.tw) * (y - ttop), th);
        let x0 = g.gx - div(w - 1, 2);
        let dark_from = w - 1 - if w >= 5 { 1 } else { 0 };
        for i in 0..w {
            let mut s: usize = if w == 1 {
                1
            } else if i == 0 {
                0
            } else if i >= dark_from {
                2
            } else {
                1
            };
            if 0 < i && i < w - 1 && w >= 4 && (y + i * 5).rem_euclid(7) < 2 {
                s = 2; // 2-px groove
            }
            lay.set(x0 + i, y, pl.bk[s + dk]);
        }
    }
    if !sapling && p >= 150 && wth < 200 {
        // root flare
        let w = g.bw;
        let x0 = g.gx - div(w - 1, 2);
        for k in 1..=g.root {
            lay.set(x0 - k, g.gy, pl.bk[dk]);
            lay.set(x0 + w - 1 + k, g.gy, pl.bk[2 + dk]);
        }
        if g.root > 1 {
            lay.set(x0 - 1, g.gy - 1, pl.bk[dk]);
            lay.set(x0 + w, g.gy - 1, pl.bk[2 + dk]);
        }
    }

    // branches to every clump (grow a little ahead of it, retract while withering), twigs at the tips
    let mut tips: Vec<(i32, i32)> = Vec::with_capacity(ncl);
    for k in 0..ncl {
        let (cx, cy, _, st, by) = g.clumps[k];
        let mut e = clamp(div((p - st + 50) * 256, 90), 0, 256);
        e = div(e * (256 - wth), 256);
        let cy = g.gy - div((g.gy - cy) * th, g.th); // the crown scales with the trunk
        let by = if by < 0 { by } else { g.gy - div((g.gy - by) * th, g.th) };
        let tx = g.gx + div((cx + jx[k] - g.gx) * e, 256);
        let ty = if by < 0 { cy } else { by + div((cy - by) * e, 256) };
        tips.push((tx, ty));
        if by < 0 || e <= 0 || sapling {
            continue;
        }
        for i in 0..g.bthick {
            let col = if g.bthick > 1 { pl.bk[(if i == 0 { 1 } else { 2 }) + dk] } else { pl.bk[1 + dk] };
            lay.line(g.gx, by + i, tx, ty + i, col);
        }
        if g.twig != 0 && e >= 200 {
            lay.line(tx, ty, tx - g.twig + 1, ty - g.twig, pl.bk[1 + dk]);
            lay.line(tx + 1, ty, tx + g.twig, ty - g.twig + 1, pl.bk[1 + dk]);
        }
    }
    if p <= 30 {
        // seed leaves until the crown buds
        leafpair(&mut lay, g, &pl, ttop, true);
    }

    crown(&mut lay, g, &pl, t, p, &tips, &rank);
    shear(&mut lay, g, bend);
    if sink > 0 {
        // sinking: shift down, clip at ground
        for y in (0..g.h).rev() {
            for x in 0..g.w as usize {
                lay.px[y as usize][x] = if y - sink >= 0 { lay.px[(y - sink) as usize][x] } else { T };
            }
        }
    }
    rows(&mut c, &lay, g, g.gy + 1, pl.out);
    if (WIND + 8..SUNK).contains(&t) {
        leaves(&mut c, g, &pl, t, wd, seed, &rank, &jx);
    }
    if (WIND - 4..SUNK).contains(&t) && !hd {
        // SB: in front, so the crown never chops them
        streaks(&mut c, g, t, wd, seed);
    }
    c
}

/// Two seed leaves at the stem top, lit upper-left; big = unfurled.
fn leafpair(lay: &mut Canvas, g: &Geo, pl: &Pal, top: i32, big: bool) {
    let key = [('a', pl.lf[0]), ('b', pl.lf[1]), ('c', pl.lf[2])];
    let pair = if big { [g.open_l, g.open_r] } else { [g.half_l, g.half_r] };
    for (dx, dy, spr) in pair {
        lay.stamp(g.gx + dx, top + dy, spr, &key);
    }
    if big && g.w == HW {
        lay.set(g.gx, top - 1, pl.lf[0]);
        lay.set(g.gx + 1, top - 1, pl.lf[1]);
    }
}

/// Bend the plant: row y shifts by bend * (gy - y) / bend_d px (the base stays put).
fn shear(lay: &mut Canvas, g: &Geo, bend: i32) {
    for y in 0..g.gy {
        let o = div(bend * (g.gy - y) + div(g.bend_d, 2), g.bend_d);
        if o == 0 {
            continue;
        }
        let row = lay.px[y as usize].clone();
        lay.px[y as usize] = (0..g.w).map(|x| if (0..g.w).contains(&(x - o)) { row[(x - o) as usize] } else { T }).collect();
    }
}

/// LPC foliage: each clump = a disc + lobes; every lobe lit from its own upper left, a dark line under the
/// lobes in front, lit rims where a clump overlaps one behind, 2-px leaf dabs inside.
fn crown(lay: &mut Canvas, g: &Geo, pl: &Pal, t: i32, p: i32, tips: &[(i32, i32)], rank: &[i32]) {
    let ncl = g.clumps.len();
    let nl = g.lobes.len() as i32 + 1;
    let mut own = vec![vec![-1i32; g.w as usize]; g.h as usize];
    let mut geo: Vec<(i32, i32, i32)> = Vec::new(); // per (k, lobe): (cx, cy, r)
    for k in 0..ncl {
        let (_, _, r, st, _) = g.clumps[k];
        let mut q = clamp(div((p - st) * 256, 90), 0, 256);
        let ts = WIND + 10 + rank[k] * 2; // torn off over 4 ticks from here
        if t >= ts {
            q = div(q * clamp(256 - (t - ts) * 64, 0, 256), 256);
        }
        let mut rr = div(q * r + 128, 256);
        if q > 0 && rr < 1 {
            rr = 1;
        }
        let (x0, y0) = tips[k]; // the clump sits on its branch tip
        for j in 0..nl {
            let (lx, ly, lr) = if j == 0 {
                (x0, y0, rr)
            } else {
                let (ox, oy) = g.lobes[(j - 1) as usize];
                (x0 + div(ox * rr, 8), y0 + div(oy * rr, 8), div(rr * 5 + 4, 9))
            };
            geo.push((lx, ly, lr));
            if rr < 1 || lr < 1 {
                continue;
            }
            let lim = lr * lr + lr;
            for y in ly - lr..=ly + lr {
                for x in lx - lr..=lx + lr {
                    if (x - lx) * (x - lx) + (y - ly) * (y - ly) <= lim && (0..g.h).contains(&y) && (0..g.w).contains(&x) {
                        own[y as usize][x as usize] = k as i32 * nl + j;
                    }
                }
            }
        }
    }
    for y in 0..g.h {
        for x in 0..g.w {
            let o = own[y as usize][x as usize];
            if o < 0 {
                continue;
            }
            let k = div(o, nl);
            let (lx, ly, lr) = geo[o as usize];
            let v = div((x - lx + y - ly) * 16, lr);
            let mut s: usize = if v <= -14 && y < ly {
                0
            } else if v <= 3 {
                1
            } else if v <= 15 {
                2
            } else {
                3
            };
            if g.w == HW && (1..=2).contains(&s) && lr >= 4 && y.rem_euclid(3) == 0 && (x + y * 2 + k).rem_euclid(7) < 2 {
                s -= 1; // 2-px leaf dab
            }
            let above = if y > 0 { own[(y - 1) as usize][x as usize] } else { -1 };
            let below = if y + 1 < g.h { own[(y + 1) as usize][x as usize] } else { -1 };
            if above > o && div(above, nl) >= k {
                s = if s >= 1 { 3 } else { 2 }; // shadow under a lobe / clump in front
            } else if 0 <= above && div(above, nl) < k {
                s = if s <= 2 { 0 } else { 1 }; // lit rim over a clump behind
            } else if below < 0 && s < 2 {
                s = 2;
            }
            let tt = t - (WIND + 4 + rank[k as usize] * 2);
            lay.set(x, y, if tt < 0 { pl.lf[s] } else if tt < 6 { pl.ye[s] } else { pl.br[s] });
        }
    }
}

/// Wind: streaks with a bright head WN0, body WN1, tail WN2 and a 1-px step; the head curls up.
fn streaks(c: &mut Canvas, g: &Geo, t: i32, wd: i32, seed: i64) {
    let hd = g.w == HW;
    let (wn0, wn1, wn2) = (lp("WN0"), lp("WN1"), lp("WN2"));
    let mut rng = Lcg::new(seed * 31 + 5);
    for i in 0..g.nstreak {
        let t0 = WIND - 4 + i * 3 + rng.below(3);
        let y = g.sy.0 + rng.below(g.sy.1);
        let ln = g.slen.0 + rng.below(g.slen.1);
        let dt = t - t0;
        if dt < 0 {
            continue;
        }
        let hx = (if wd > 0 { -1 } else { g.w }) + wd * g.sspeed * dt;
        if (0..ln).filter(|j| (0..g.w).contains(&(hx - wd * j))).count() < 3 {
            continue; // never a lone tail pixel at the edge
        }
        for j in 0..ln {
            let yy = y - if j < div(ln, 2) && hd { 1 } else { 0 };
            let col = if j < div(ln, 4) { wn0 } else if j < div(ln * 3, 4) { wn1 } else { wn2 };
            c.set(hx - wd * j, yy, col);
            if j == div(ln, 2) && hd {
                c.set(hx - wd * j, y - 1, col); // the step stays 4-connected
            }
        }
        if hd && i % 2 == 0 {
            // curl at the head
            c.set(hx + wd, y - 1, wn0);
            c.set(hx + wd, y - 2, wn0);
            c.set(hx + wd, y - 3, wn1);
            c.set(hx, y - 3, wn1);
        }
    }
}

/// Torn leaves: nleaf per clump at its strip time, tumbling downwind with a flutter, hidden by the mound.
#[allow(clippy::too_many_arguments)]
fn leaves(c: &mut Canvas, g: &Geo, pl: &Pal, t: i32, wd: i32, seed: i64, rank: &[i32], jx: &[i32]) {
    let hd = g.w == HW;
    let mut rng = Lcg::new(seed * 131 + 9);
    let mut lay = Canvas::new(g.w, g.h);
    let frames: &[Spr] = if hd { &LEAF_HD } else { &LEAF_SB };
    for k in 0..g.clumps.len() {
        let (cx, cy, r, _, _) = g.clumps[k];
        for n in 0..g.nleaf {
            let t0 = WIND + 10 + rank[k] * 2 + div(n, 2);
            // draws consumed even for unspawned leaves
            let x0 = cx + jx[k] + rng.below(2 * r + 1) - r;
            let y0 = cy + rng.below(r + 1) - div(r, 2);
            let ph = rng.below(4);
            let sp = if hd { 3 + rng.below(3) } else { 1 + rng.below(2) };
            let dt = t - t0;
            if dt < 0 {
                continue;
            }
            let x = x0 + wd * (sp * dt + div(dt * dt, 4) + 1); // the gust carries them faster
            let y = y0 + div(dt * (2 + ph % 2), 2) + div(isin(dt * 8 + ph * 16) * if hd { 3 } else { 1 }, 256);
            let fr = frames[(dt + ph).rem_euclid(frames.len() as i32) as usize];
            if !(0..=g.w - fr[0].len() as i32).contains(&x) {
                continue; // never half a leaf at the edge
            }
            let ramp = if (n + k as i32) % 3 != 0 { &pl.ye } else { &pl.br };
            lay.stamp(x, y, fr, &[('a', ramp[0]), ('b', ramp[1]), ('c', ramp[2])]);
        }
    }
    for y in g.gy..g.h {
        // leaves pass behind the mound edge only above
        for x in 0..g.w as usize {
            if c.px[y as usize][x] != T {
                lay.px[y as usize][x] = T;
            }
        }
    }
    c.over(&lay); // particles: no outline (LPC), so no dark holes
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn loader_tree_matches_python() {
        let v: serde_json::Value =
            serde_json::from_str(include_str!("../../../python/rpgtui/data/loader_tree_vectors.json")).unwrap();
        let cases = v["cases"].as_array().unwrap();
        assert!(cases.len() >= 24);
        for cs in cases {
            let (tk, sd) = (cs["tick"].as_i64().unwrap() as i32, cs["seed"].as_i64().unwrap());
            let hd = cs["hd"].as_bool().unwrap();
            assert_eq!(tree(tk, sd, hd).digest(), cs["digest"].as_str().unwrap(), "tick {tk} seed {sd} hd {hd}");
        }
        for hd in [true, false] {
            for sd in [0, 7] {
                let f = tree(0, sd, hd);
                assert_eq!((f.w, f.h), if hd { (HW, HH) } else { (SW, SH) });
                assert_eq!(tree(TREE_LOOP, sd, hd).digest(), f.digest(), "loop seam {sd} {hd}");
                assert_eq!(tree(TREE_LOOP - 1, sd, hd).digest(), tree(-1, sd, hd).digest());
            }
        }
    }
}
