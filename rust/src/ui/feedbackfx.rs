//! Classic feedback FX: item-get pop-up, chest opening, rank-up fanfare, quest complete, title earned, standing
//! up / down, party join. Line-for-line twin of python/rpgtui/ui/feedbackfx.py (the reference); spec
//! docs/features/feedback-fx.md. INTEGER MATH ONLY, pixel-identical (Canvas::digest) to Python.
//! Two native sizes: SB 32x16 (half-block, 32 cols x 8 rows) and HD 128x64 (Sixel, same box 1:1).
#![allow(dead_code)] // wired at integration (docs/features/feedback-fx.md "Must fix at integration")
use crate::art::loaderart::{div, icos, isin, lp, ring, Canvas, Lcg, LPAL, T};
use serde_json::Value;

pub const SW: i32 = 32;
pub const SH: i32 = 16;
pub const HW: i32 = 128;
pub const HH: i32 = 64;
pub const LEN: i32 = 14;
pub const KINDS: [&str; 8] = ["item", "chest", "level", "quest", "title", "rep_up", "rep_down", "join"];
pub const RARITIES: [&str; 5] = ["common", "uncommon", "rare", "epic", "legendary"];
/// epic purple, appended after LPAL (indices 59..62)
const XPAL: [(&str, &str); 4] = [("PU0", "#e6b4ff"), ("PU1", "#a45ad8"), ("PU2", "#5e2c8e"), ("PU3", "#341848")];
const POP: [i32; 5] = [2, 5, 8, 10, 9];
const RISE: [i32; 7] = [12, 8, 4, 0, -2, -1, 0];
const SHAKE: [i32; 4] = [0, 1, -1, 1];

/// FXPAL index by name (python C[name]).
pub fn col(name: &str) -> i16 {
    match XPAL.iter().position(|(n, _)| *n == name) {
        Some(i) => (LPAL.len() + i) as i16,
        None => lp(name),
    }
}
pub fn hex(i: i16) -> &'static str {
    let i = i as usize;
    if i < LPAL.len() { LPAL[i].1 } else { XPAL[i - LPAL.len()].1 }
}
/// (r, g, b) of an FXPAL index (pass to loaderart::shrink).
pub fn rgb(i: i16) -> (u8, u8, u8) {
    let h = hex(i);
    let v = |a: usize| u8::from_str_radix(&h[a..a + 2], 16).unwrap();
    (v(1), v(3), v(5))
}

fn ramp_names(tone: &str) -> [&'static str; 4] {
    match tone {
        "uncommon" => ["GR0", "GR1", "GR2", "LF3"],
        "rare" => ["BL0", "BL1", "BL2", "INK1"],
        "epic" => ["PU0", "PU1", "PU2", "PU3"],
        "legendary" => ["AU0", "AU1", "AU2", "AU3"],
        "red" => ["RD0", "RD1", "RD2", "RD3"],
        _ => ["FE0", "FE1", "FE2", "FE3"],
    }
}
fn tone_of(kind: &str) -> &'static str {
    match kind {
        "level" | "quest" | "title" => "legendary",
        "rep_up" => "uncommon",
        "rep_down" | "join" => "red",
        _ => "common",
    }
}

#[derive(Clone, Copy)]
enum S {
    R(usize),
    N(&'static str),
}
type Part = (&'static [(i32, i32)], S);
use S::{N, R};

const GEM: &[Part] = &[(&[(-3, -4), (3, -4), (5, -1), (-5, -1)], R(1)), (&[(-1, -4), (1, -4), (2, -1), (-2, -1)], R(0)),
    (&[(-5, -1), (5, -1), (0, 5)], R(2)), (&[(-5, -1), (-1, -1), (0, 5)], R(1))];
const ARROW: &[Part] = &[(&[(0, -6), (6, 0), (-6, 0)], R(1)), (&[(0, -6), (0, 0), (-6, 0)], R(0)),
    (&[(-2, 0), (2, 0), (2, 6), (-2, 6)], R(2)), (&[(-2, 0), (0, 0), (0, 6), (-2, 6)], R(1))];
const PALE_ARROW: &[Part] = &[(&[(0, -6), (6, 0), (-6, 0)], N("PA0")), (&[(0, -6), (0, 0), (-6, 0)], N("PA0")),
    (&[(-2, 0), (2, 0), (2, 6), (-2, 6)], N("PA2")), (&[(-2, 0), (0, 0), (0, 6), (-2, 6)], N("PA0"))];
const SCROLL: &[Part] = &[(&[(-5, -4), (5, -4), (5, 4), (-5, 4)], N("PA1")), (&[(-5, -4), (-3, -4), (-3, 4), (-5, 4)], N("PA0")),
    (&[(-3, -2), (3, -2), (3, -1), (-3, -1)], N("PA3")), (&[(-3, 1), (1, 1), (1, 2), (-3, 2)], N("PA3")),
    (&[(-6, -6), (6, -6), (6, -3), (-6, -3)], N("PA2")), (&[(-6, 3), (6, 3), (6, 6), (-6, 6)], N("PA2"))];
const CROWN: &[Part] = &[(&[(-6, -1), (6, -1), (6, 3), (-6, 3)], R(1)), (&[(-6, -1), (-6, -5), (-3, -1)], R(0)),
    (&[(-3, -1), (0, -6), (3, -1)], R(0)), (&[(3, -1), (6, -5), (6, -1)], R(1)), (&[(-6, 2), (6, 2), (6, 3), (-6, 3)], R(2)),
    (&[(-1, 0), (1, 0), (1, 2), (-1, 2)], N("RD1")), (&[(-4, 0), (-3, 0), (-3, 2), (-4, 2)], N("BL1")),
    (&[(3, 0), (4, 0), (4, 2), (3, 2)], N("BL1"))];
const SHIELD: &[Part] = &[(&[(-5, -5), (5, -5), (5, 1), (0, 6), (-5, 1)], R(2)), (&[(-5, -5), (0, -5), (0, 6), (-5, 1)], R(1)),
    (&[(-5, -5), (5, -5), (5, -4), (-5, -4)], R(0))];
const HEART: &[Part] = &[(&[(-6, 0), (-6, -2), (-4, -4), (-2, -4), (0, -2), (0, 5)], R(1)),
    (&[(6, 0), (6, -2), (4, -4), (2, -4), (0, -2), (0, 5)], R(2)), (&[(-5, -2), (-4, -3), (-3, -3), (-3, -2)], R(0))];
const CHEST: &[Part] = &[(&[(-6, -1), (6, -1), (6, 4), (-6, 4)], N("LE1")), (&[(-6, 3), (6, 3), (6, 4), (-6, 4)], N("LE2")),
    (&[(-5, -1), (-3, -1), (-3, 4), (-5, 4)], N("AU2")), (&[(3, -1), (5, -1), (5, 4), (3, 4)], N("AU2")),
    (&[(-1, -1), (1, -1), (1, 1), (-1, 1)], N("AU0"))];
const LID: &[Part] = &[(&[(-6, -1), (-6, -3), (-5, -4), (5, -4), (6, -3), (6, -1)], N("LE0")),
    (&[(-5, -4), (-3, -4), (-3, -1), (-5, -1)], N("AU1")), (&[(3, -4), (5, -4), (5, -1), (3, -1)], N("AU1"))];
const LID_OPEN: &[Part] = &[(&[(-6, -1), (6, -1), (5, -5), (-5, -5)], N("LE2")), (&[(-5, -5), (5, -5), (5, -4), (-5, -4)], N("LE0")),
    (&[(-5, -1), (5, -1), (5, 0), (-5, 0)], N("GL0"))];
const GAP: &[Part] = &[(&[(-5, -2), (5, -2), (5, -1), (-5, -1)], N("GL0"))];
const BEAM: &[Part] = &[(&[(-4, -1), (4, -1), (7, -11), (-7, -11)], N("GL1")), (&[(-2, -1), (2, -1), (3, -11), (-3, -11)], N("GL0"))];
const CHECK: [(i32, i32); 3] = [(-3, 0), (-1, 2), (3, -3)];

/// Fill a convex polygon (edge coordinates, any winding): every pixel whose centre is inside or on an edge.
fn poly(c: &mut Canvas, pts: &[(i32, i32)], cl: i16) {
    let n = pts.len();
    let (x0, x1) = (pts.iter().map(|p| p.0).min().unwrap(), pts.iter().map(|p| p.0).max().unwrap());
    let (y0, y1) = (pts.iter().map(|p| p.1).min().unwrap(), pts.iter().map(|p| p.1).max().unwrap());
    for y in y0..y1 {
        for x in x0..x1 {
            let (mut pos, mut neg) = (false, false);
            for i in 0..n {
                let ((ax, ay), (bx, by)) = (pts[i], pts[(i + 1) % n]);
                let cr = (bx - ax) * (2 * y + 1 - 2 * ay) - (by - ay) * (2 * x + 1 - 2 * ax);
                pos |= cr > 0;
                neg |= cr < 0;
            }
            if !(pos && neg) {
                c.set(x, y, cl);
            }
        }
    }
}

/// Icon parts scaled by u * num / den around (ox, oy); flip mirrors y (a down arrow).
#[allow(clippy::too_many_arguments)]
fn shape(c: &mut Canvas, ox: i32, oy: i32, u: i32, num: i32, den: i32, parts: &[Part], ramp: &[i16; 4], flip: bool) {
    for (pts, s) in parts {
        let cl = match s { R(i) => ramp[*i], N(n) => col(n) };
        let p: Vec<(i32, i32)> = pts.iter()
            .map(|&(x, y)| (ox + div(x * u * num, den), oy + div((if flip { -y } else { y }) * u * num, den)))
            .collect();
        poly(c, &p, cl);
    }
}

fn glint(c: &mut Canvas, ox: i32, oy: i32, u: i32, k: i32) {
    if k >= 5 {
        let s = if u == 1 { 1 } else { 2 };
        c.rect(ox + div(-3 * u * k, 8), oy + div(-3 * u * k, 8), s, s, col("FE0"));
    }
}

fn ellipse_pt(cx: i32, cy: i32, r: i32, a: i32) -> (i32, i32) {
    (cx + div(2 * r * icos(a), 256), cy + div(r * isin(a), 256))
}

fn burst(c: &mut Canvas, cx: i32, cy: i32, a: i32, u: i32, ramp: &[i16; 4]) {
    if !(0..=2).contains(&a) {
        return;
    }
    let r = (4 + 3 * a) * u;
    let rs: Vec<i32> = if u > 1 { vec![r, r - 1] } else { vec![r] };
    for r in rs {
        for j in 0..32 {
            let ((x0, y0), (x1, y1)) = (ellipse_pt(cx, cy, r, 2 * j), ellipse_pt(cx, cy, r, 2 * j + 2));
            c.line(x0, y0, x1, y1, ramp[a as usize]);
        }
    }
}

#[allow(clippy::too_many_arguments)]
fn rays(c: &mut Canvas, cx: i32, cy: i32, a: i32, t: i32, u: i32, ramp: &[i16; 4], seed: i64) {
    if a < 0 {
        return;
    }
    let (n, rem) = (if u == 1 { 8 } else { 12 }, LEN - 1 - t);
    let (r0, r1) = (5 * u, (6 + 2 * a.min(4)) * u);
    for i in 0..n {
        if rem == 0 && i % 2 == 1 {
            continue;
        }
        let cl = if rem >= 3 { ramp[(i % 2) as usize] } else if rem >= 1 { ramp[2] } else { ramp[3] };
        let ang = div(i * 64, n) + a + seed.rem_euclid(8) as i32;
        let ((x0, y0), (x1, y1)) = (ellipse_pt(cx, cy, r0, ang), ellipse_pt(cx, cy, r1, ang));
        c.line(x0, y0, x1, y1, cl);
        if u > 1 {
            c.line(x0 + 1, y0, x1 + 1, y1, cl);
        }
    }
}

fn spark(c: &mut Canvas, x: i32, y: i32, a: i32, u: i32, ramp: &[i16; 4]) {
    if !(0..=3).contains(&a) {
        return;
    }
    let arm = [0, 1, 1, 0][a as usize] * if u == 1 { 1 } else { 3 };
    let cl = ramp[[0, 0, 1, 2][a as usize]];
    for d in 1..=arm {
        c.set(x - d, y, cl);
        c.set(x + d, y, cl);
        c.set(x, y - d, cl);
        c.set(x, y + d, cl);
    }
    c.set(x, y, if a < 3 { col("FE0") } else { cl });
}

fn check(c: &mut Canvas, ox: i32, oy: i32, u: i32, t: i32) {
    if t < 5 {
        return;
    }
    let p: Vec<(i32, i32)> = CHECK.iter().map(|&(x, y)| (ox + x * u, oy + y * u)).collect();
    let mid = |a: (i32, i32), b: (i32, i32)| (div(a.0 + b.0, 2), div(a.1 + b.1, 2));
    let mut segs = vec![if t == 5 { (p[0], mid(p[0], p[1])) } else { (p[0], p[1]) }];
    if t == 7 {
        segs.push((p[1], mid(p[1], p[2])));
    } else if t >= 8 {
        segs.push((p[1], p[2]));
    }
    for ((x0, y0), (x1, y1)) in segs {
        if u > 1 {
            for dy in -1..=1 {
                for dx in -1..=1 {
                    c.line(x0 + dx, y0 + dy, x1 + dx, y1 + dy, col("GR2"));
                }
            }
        }
        c.line(x0, y0, x1, y1, col(if u == 1 { "GR1" } else { "GR0" }));
    }
}

/// One frame of an effect; frame(t >= LEN) holds the last one; unknown kind = blank canvas.
pub fn frame(kind: &str, tick: i32, rarity: &str, seed: i64, hd: bool) -> Canvas {
    let (w, h, u) = if hd { (HW, HH, 4) } else { (SW, SH, 1) };
    let (mut c, mut ic) = (Canvas::new(w, h), Canvas::new(w, h));
    let Some(ki) = KINDS.iter().position(|k| *k == kind) else { return c };
    let t = tick.clamp(0, LEN - 1);
    let tone = if kind == "item" || kind == "chest" {
        if RARITIES.contains(&rarity) { rarity } else { "common" }
    } else {
        tone_of(kind)
    };
    let ramp = ramp_names(tone).map(col);
    let (cx, cy) = (w / 2, h / 2);
    let k = if (t as usize) < POP.len() { POP[t as usize] } else { 8 };
    let sh = if t < 4 { SHAKE[t as usize] * if u == 1 { 1 } else { 2 } } else { 0 };
    let mut rng = Lcg::new(seed * 31 + ki as i64 + 1);
    let b0 = match kind { "chest" => 7, "level" => 3, "rep_down" => -1, _ => 0 };
    let b = b0.max(0);
    let mut sparks = Vec::new();
    for _ in 0..6 {
        let x = 1 + rng.below(30);
        let y = 1 + rng.below(14);
        let born = b + 1 + rng.below(LEN - 4 - b);
        sparks.push((x, y, born));
    }
    let mut motes = Vec::new();
    for _ in 0..5 {
        let x = rng.below(32);
        motes.push((x, rng.below(8)));
    }
    let mut chevs = Vec::new();
    for _ in 0..4 {
        let x = 2 + rng.below(28);
        chevs.push((x, rng.below(16)));
    }
    let fy = if kind == "chest" { 3 * u } else { cy };

    // background
    if kind == "level" && t < 13 {
        let pw = if t < 10 { (t + 1).min(4) } else { 1 };
        c.rect(cx - pw * u, 0, 2 * pw * u, h, col("GL1"));
        if t < 10 {
            c.rect(cx - div(pw * u, 2), 0, pw * u, h, col("GL0"));
        }
    }
    if kind == "chest" && t >= 5 {
        shape(&mut c, cx, 11 * u, u, 8, 8, if t < 11 { BEAM } else { &BEAM[1..] }, &ramp, false);
    }
    if kind == "rep_down" {
        for &(x, y) in &motes {
            c.rect(x * u, (y + t) * u, (u / 2).max(1), (u / 2).max(1), col("G2"));
        }
    }
    if b0 >= 0 && t >= b0 {
        burst(&mut c, cx, fy, t - b0, u, &ramp);
        rays(&mut c, cx, fy, t - b0 - 2, t, u, &ramp, seed);
        for &(x, y, born) in &sparks {
            spark(&mut c, x * u + u / 2, y * u + u / 2, t - born, u, &ramp);
        }
    }
    if kind == "level" && t >= 1 {
        for &(x, off) in &chevs {
            let (y, a) = ((15 - (2 * t + off) % 16) * u, if u == 1 { 1 } else { 3 });
            c.line(x * u - a, y + a, x * u, y, col("AU0"));
            c.line(x * u, y, x * u + a, y + a, col("AU0"));
        }
    }

    // icon
    match kind {
        "item" => {
            shape(&mut ic, cx, cy, u, k, 8, GEM, &ramp, false);
            glint(&mut ic, cx, cy, u, k);
        }
        "chest" => {
            let (ox, oy) = (cx + sh, 11 * u);
            shape(&mut ic, ox, oy, u, 8, 8, CHEST, &ramp, false);
            if t < 4 {
                shape(&mut ic, ox, oy, u, 8, 8, LID, &ramp, false);
            } else if t == 4 {
                shape(&mut ic, ox, oy - u, u, 8, 8, LID, &ramp, false);
                shape(&mut ic, ox, oy, u, 8, 8, GAP, &ramp, false);
            } else {
                shape(&mut ic, ox, oy, u, 8, 8, LID_OPEN, &ramp, false);
            }
            if t >= 6 {
                let gy = oy + [-3, -5, -7, -8][(t - 6).min(3) as usize] * u;
                shape(&mut ic, cx, gy, u, 5, 8, GEM, &ramp, false);
                glint(&mut ic, cx, gy, u, 5);
            }
        }
        "level" => {
            let r = if (t as usize) < RISE.len() { RISE[t as usize] } else { 0 };
            shape(&mut ic, cx, cy + r * u, u, 8, 8, ARROW, &ramp, false);
        }
        "quest" => {
            shape(&mut ic, cx, cy, u, k, 8, SCROLL, &ramp, false);
            check(&mut ic, cx, cy, u, t);
        }
        "title" => {
            shape(&mut ic, cx, cy, u, k, 8, CROWN, &ramp, false);
            if (6..=9).contains(&t) {
                let s = (10 + (t - 6) * 6) * u;
                for y in 0..h {
                    for x in 0..w {
                        if ic.px[y as usize][x as usize] != T && (0..2 * u).contains(&(x + y - s)) {
                            ic.px[y as usize][x as usize] = col("FE0");
                        }
                    }
                }
            }
        }
        "rep_up" | "rep_down" => {
            let ox = if kind == "rep_down" { cx + sh } else { cx };
            shape(&mut ic, ox, cy, u, k, 8, SHIELD, &ramp, false);
            shape(&mut ic, ox, cy, u, k * 5, 64, PALE_ARROW, &ramp, kind == "rep_down");
            glint(&mut ic, ox, cy, u, k);
        }
        _ => {
            shape(&mut ic, cx, cy, u, k, 8, HEART, &ramp, false);
            glint(&mut ic, cx, cy, u, k);
        }
    }

    let mut ol = Canvas::new(w, h);
    ring(&ic, &mut ol, col("OUT"));
    c.over(&ic);
    c.over(&ol);
    c
}

// ---- code event -> effect ----
#[derive(Debug, Clone, PartialEq)]
pub struct Fx {
    pub kind: &'static str,
    pub rarity: String,
    pub head: &'static str,
    pub line: String,
    pub color: &'static str,
}

fn txt(s: &str) -> String {
    s.split_whitespace().collect::<Vec<_>>().join(" ").chars().take(40).collect()
}
fn field(ev: &Value, k: &str) -> String {
    txt(ev.get(k).and_then(Value::as_str).unwrap_or(""))
}

/// {"event": item_get|chest_open|level_up|quest_done|title_earned|rep_tier|party_join, ..payload} -> Fx or None.
pub fn trigger(ev: &Value) -> Option<Fx> {
    ev.as_object()?;
    let rar = field(ev, "rarity").to_lowercase();
    let mut rar = if RARITIES.contains(&rar.as_str()) { rar } else { "common".to_string() };
    let (kind, head, line) = match ev.get("event").and_then(Value::as_str)? {
        "item_get" => ("item", "ITEM GET", field(ev, "name")),
        "chest_open" => ("chest", "CHEST OPENED", field(ev, "name")),
        "level_up" => ("level", "RANK UP", txt(&format!("{} {}", field(ev, "archetype"), field(ev, "rank")))),
        "quest_done" => ("quest", "QUEST COMPLETE", field(ev, "title")),
        "title_earned" => ("title", "TITLE EARNED", field(ev, "title")),
        "rep_tier" => {
            let (a, b) = (ev.get("from").and_then(Value::as_i64)?, ev.get("to").and_then(Value::as_i64)?);
            if a == b {
                return None;
            }
            let (k, hd) = if b > a { ("rep_up", "STANDING RISES") } else { ("rep_down", "STANDING FALLS") };
            let parts: Vec<String> = [field(ev, "faction"), field(ev, "tier")].into_iter().filter(|x| !x.is_empty()).collect();
            (k, hd, txt(&parts.join(": ")))
        }
        "party_join" => ("join", "JOINED THE PARTY", field(ev, "name")),
        _ => return None,
    };
    if kind != "item" && kind != "chest" {
        rar.clear();
    }
    let tone = if rar.is_empty() { tone_of(kind) } else { rar.as_str() };
    let color = hex(col(ramp_names(tone)[1]));
    Some(Fx { kind, rarity: rar, head, line, color })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn feedbackfx_matches_python() {
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/feedbackfx_vectors.json")).unwrap();
        let cases = v["cases"].as_array().unwrap();
        assert!(cases.len() >= 100);
        for cs in cases {
            let (kind, tk, rar) = (cs["kind"].as_str().unwrap(), cs["tick"].as_i64().unwrap() as i32, cs["rarity"].as_str().unwrap());
            let (sd, hd) = (cs["seed"].as_i64().unwrap(), cs["hd"].as_bool().unwrap());
            let f = frame(kind, tk, rar, sd, hd);
            assert_eq!((f.w, f.h), if hd { (HW, HH) } else { (SW, SH) });
            assert_eq!(f.digest(), cs["digest"].as_str().unwrap(), "{cs}");
        }
        for kind in KINDS {
            for hd in [false, true] {
                assert_eq!(frame(kind, LEN + 5, "", 3, hd).digest(), frame(kind, LEN - 1, "", 3, hd).digest(), "{kind} hold");
            }
        }
        assert_eq!(frame("nope", 3, "", 0, false).digest(), Canvas::new(SW, SH).digest());
        assert_eq!(col("PU0"), 59);
        assert_eq!(rgb(col("PU1")), (0xa4, 0x5a, 0xd8));
        for tc in v["triggers"].as_array().unwrap() {
            let got = trigger(&tc["event"]).map(|f| serde_json::json!({
                "kind": f.kind, "rarity": f.rarity, "head": f.head, "line": f.line, "color": f.color}));
            assert_eq!(got.unwrap_or(Value::Null), tc["want"], "{}", tc["event"]);
        }
    }
}
