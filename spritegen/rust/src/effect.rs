//! Twin of spritegen/effect.py: TAGS -> pixel spell / status / hit effects, alone or on a character (pixel-identical).
//! ponytail: taxonomy() and the previews are not ported; body_of's largest-piece pick on an exact size tie follows
//! HashSet order, not CPython's set order (no tie seen in practice).
use crate::lpc;
use crate::util::*;
use crate::weapon as W;
use std::collections::{HashMap, HashSet};
use std::f64::consts::PI;

const TAU: f64 = 2.0 * PI;
pub type P = (i32, i32);
pub type Mask = HashSet<P>;

pub const RAMPS: [(&str, [Rgb; 5]); 12] = [
    ("fire", [[255, 250, 214], [255, 222, 96], [255, 138, 30], [206, 62, 26], [112, 26, 30]]),
    ("frost", [[255, 255, 255], [212, 248, 255], [159, 232, 255], [84, 158, 228], [44, 74, 158]]),
    ("lightning", [[255, 255, 255], [255, 252, 196], [255, 242, 122], [150, 136, 255], [70, 56, 160]]),
    ("poison", [[236, 255, 176], [170, 240, 90], [111, 220, 60], [52, 140, 56], [30, 74, 50]]),
    ("shadow", [[214, 168, 255], [148, 88, 210], [90, 42, 138], [54, 22, 88], [26, 10, 42]]),
    ("holy", [[255, 255, 255], [255, 250, 206], [255, 232, 154], [232, 178, 80], [160, 104, 52]]),
    ("arcane", [[255, 232, 255], [240, 150, 255], [186, 92, 240], [116, 58, 200], [58, 32, 122]]),
    ("water", [[236, 255, 255], [148, 226, 255], [68, 160, 236], [38, 98, 200], [22, 48, 120]]),
    ("earth", [[240, 222, 172], [200, 160, 100], [150, 110, 62], [100, 70, 42], [58, 40, 30]]),
    ("wind", [[255, 255, 255], [222, 250, 240], [172, 230, 214], [110, 180, 170], [66, 118, 122]]),
    ("blood", [[255, 168, 168], [230, 58, 70], [176, 16, 32], [112, 8, 24], [60, 4, 18]]),
    ("nature", [[242, 255, 200], [172, 236, 110], [90, 190, 70], [40, 132, 62], [22, 80, 52]]),
];
pub fn ramp_of(el: &str) -> Option<[Rgb; 5]> {
    RAMPS.iter().find(|r| r.0 == el).map(|r| r.1)
}
const EL_EXTRA: [(&str, &str); 15] = [("runes", "arcane"), ("runic", "arcane"), ("magic", "arcane"), ("mana", "arcane"),
    ("aqua", "water"), ("tidal", "water"), ("stone", "earth"), ("rock", "earth"), ("air", "wind"), ("gale", "wind"),
    ("leaf", "nature"), ("verdant", "nature"), ("life", "nature"), ("acid", "poison"), ("light", "holy")];
fn el_syn(w: &str) -> Option<&'static str> {
    if let Some(e) = EL_EXTRA.iter().find(|e| e.0 == w) {
        return Some(e.1);
    }
    // later FX_WORDS entries win on a repeated word (dict update order)
    W::FX_WORDS.iter().rev().filter(|(el, _)| ramp_of(el).is_some()).find(|(_, ws)| ws.contains(&w)).map(|(el, _)| *el)
}
type Style = (&'static str, f64, f64);
const STYLE: [(&str, Style); 12] = [("fire", ("flame", 0.0, -8.0)), ("frost", ("shard", 0.0, 2.0)),
    ("lightning", ("zap", 0.0, 0.0)), ("poison", ("bubble", 0.0, -5.0)), ("shadow", ("wisp", 2.0, -6.0)),
    ("holy", ("star", 0.0, -6.0)), ("arcane", ("dot", 0.0, -4.0)), ("water", ("drop", 0.0, 8.0)),
    ("earth", ("rock", 0.0, 10.0)), ("wind", ("streak", 8.0, 0.0)), ("blood", ("drop", 0.0, 10.0)), ("nature", ("leaf", 3.0, 5.0))];
fn mote_of(st: &str) -> &'static [(i32, i32, i32)] {
    match st {
        "flame" => &[(0, 0, 0), (0, -1, 1)],
        "shard" => &[(0, 0, 0), (1, 1, 1), (-1, -1, 1), (1, -1, 1), (-1, 1, 1)],
        "zap" => &[(0, 0, 0), (1, -1, 0), (-1, 1, 1)],
        "bubble" => &[(0, -1, 0), (1, 0, 1), (-1, 0, 1), (0, 1, 2)],
        "wisp" => &[(0, 0, 0), (1, -1, 1), (2, -1, 2)],
        "star" => &[(0, 0, 0), (1, 0, 1), (-1, 0, 1), (0, 1, 1), (0, -1, 1)],
        "dot" => &[(0, 0, 0), (0, 1, 2)],
        "drop" => &[(0, 0, 0), (0, -1, 1)],
        "rock" => &[(0, 0, 1), (1, 0, 1), (0, 1, 2), (1, 1, 2)],
        "streak" => &[(0, 0, 0), (-1, 0, 1), (-2, 0, 2)],
        _ => &[(0, 0, 0), (1, 1, 1)], // leaf
    }
}
pub const KINDS: [(&str, (&str, i64, bool, &str)); 29] = [
    ("bolt", ("projectile", 8, true, "fire")), ("orb", ("projectile", 8, true, "arcane")),
    ("arrow", ("projectile", 6, true, "wind")), ("beam", ("projectile", 12, false, "holy")),
    ("arc", ("projectile", 10, false, "lightning")), ("explosion", ("burst", 10, false, "fire")), ("nova", ("burst", 9, false, "frost")),
    ("shockwave", ("burst", 8, false, "earth")),
    ("circle", ("area", 12, true, "arcane")), ("rain", ("area", 8, true, "water")), ("pillar", ("area", 12, false, "holy")),
    ("glow", ("aura", 8, true, "arcane")), ("flames", ("aura", 8, true, "fire")), ("sparks", ("aura", 8, true, "lightning")),
    ("shield", ("aura", 8, true, "holy")), ("smoke", ("aura", 12, true, "shadow")),
    ("slash", ("hit", 6, false, "white")), ("impact", ("hit", 6, false, "white")), ("crit", ("hit", 7, false, "holy")),
    ("splat", ("hit", 7, false, "blood")),
    ("heal", ("support", 12, false, "nature")), ("buff", ("support", 12, false, "holy")),
    ("debuff", ("support", 12, false, "shadow")), ("chains", ("support", 12, false, "grey")),
    ("portal", ("summon", 14, false, "arcane")), ("teleport", ("summon", 12, false, "arcane")),
    ("sleep", ("status", 12, true, "frost")), ("stun", ("status", 8, true, "holy")), ("bubbles", ("status", 10, true, "poison")),
];
const KIND_SYN: &[(&str, &str)] = & [("missile", "bolt"), ("projectile", "bolt"), ("ball", "orb"), ("sphere", "orb"),
    ("trail", "arrow"), ("ray", "beam"), ("laser", "beam"), ("blast", "explosion"), ("boom", "explosion"),
    ("burst", "explosion"), ("wave", "shockwave"), ("quake", "shockwave"), ("zone", "circle"), ("sigil", "circle"),
    ("area", "circle"), ("column", "pillar"), ("aura", "glow"), ("halo", "glow"), ("barrier", "shield"),
    ("bubble", "shield"), ("ward", "shield"), ("mist", "smoke"), ("fog", "smoke"), ("cut", "slash"), ("slice", "slash"),
    ("hit", "impact"), ("strike", "impact"), ("punch", "impact"), ("critical", "crit"), ("splatter", "splat"),
    ("ichor", "splat"), ("gore", "splat"), ("mend", "heal"), ("cure", "heal"), ("regen", "heal"), ("bless", "buff"),
    ("empower", "buff"), ("curse", "debuff"), ("hex", "debuff"), ("weaken", "debuff"), ("bind", "chains"),
    ("chain", "chains"), ("summon", "portal"), ("gate", "portal"), ("rift", "portal"), ("blink", "teleport"),
    ("warp", "teleport"), ("fade", "teleport"), ("zzz", "sleep"), ("asleep", "sleep"), ("stunned", "stun"),
    ("dizzy", "stun"), ("stars", "stun"), ("poisoned", "bubbles"), ("sick", "bubbles"), ("status", "stun")];
const SIZE: [(&str, f64); 6] = [("small", 0.7), ("medium", 1.0), ("large", 1.4), ("tiny", 0.55), ("big", 1.4), ("huge", 1.7)];
const INTENSITY: [(&str, f64); 7] = [("low", 0.6), ("faint", 0.6), ("weak", 0.6), ("normal", 1.0), ("high", 1.6),
    ("strong", 1.6), ("intense", 1.6)];
const SPEED: [(&str, f64); 3] = [("slow", 1.5), ("fast", 0.7), ("quick", 0.7)];
const KEYS: [(&str, &str); 9] = [("kind", "kind"), ("type", "kind"), ("status", "kind"), ("element", "element"),
    ("color", "element"), ("colour", "element"), ("size", "size"), ("intensity", "intensity"), ("speed", "speed")];

fn look<'a, T: Copy>(t: &'a [(&'a str, T)], k: &str) -> Option<T> {
    t.iter().find(|e| e.0 == k).map(|e| e.1)
}

fn classify(w: &str) -> Option<(&'static str, String)> {
    let kind = |k: &str| KINDS.iter().find(|e| e.0 == k).map(|e| e.0);
    if let Some(k) = kind(w).or_else(|| look(KIND_SYN, w)) {
        return Some(("kind", k.to_string()));
    }
    if ramp_of(w).is_some() {
        return Some(("element", w.to_string()));
    }
    if let Some(e) = el_syn(w) {
        return Some(("element", e.to_string()));
    }
    let hex = w.len() == 7 && w.starts_with('#') && w[1..].chars().all(|c| "0123456789abcdef".contains(c));
    if W::NAMED.iter().any(|(k, v)| *k == w && v.starts_with('#')) || hex {
        return Some(("element", w.to_string()));
    }
    for (cat, has) in [("size", look(&SIZE, w).is_some()), ("intensity", look(&INTENSITY, w).is_some()),
                       ("speed", look(&SPEED, w).is_some())] {
        if has {
            return Some((cat, w.to_string()));
        }
    }
    None
}

#[derive(Clone, Debug)]
pub struct Fx {
    pub kind: String,
    pub group: &'static str,
    pub element: String,
    pub ramp: [Rgb; 5],
    pub style: Style,
    pub size: f64,
    pub intensity: f64,
    pub speed: String,
    pub frames: i64,
    pub looped: bool,
    pub seed: i64,
    pub used: Vec<String>,
    pub ignored: Vec<String>,
}

pub fn crc32(b: &[u8]) -> u32 {
    let mut c = 0xFFFF_FFFFu32;
    for &x in b {
        c ^= x as u32;
        for _ in 0..8 {
            c = if c & 1 != 0 { (c >> 1) ^ 0xEDB8_8320 } else { c >> 1 };
        }
    }
    !c
}

/// Tags -> effect spec. Later tags win; missing kind = bolt, missing element = the kind's default.
pub fn build(tags: &[String]) -> Fx {
    let (mut got, mut used, mut ignored, mut seed): (HashMap<&str, String>, Vec<String>, Vec<String>, Option<i64>) =
        (HashMap::new(), vec![], vec![], None);
    for tag in tags {
        let low = tag.trim().to_lowercase();
        let (key, val) = match low.split_once(':') {
            Some((k, v)) => (k.to_string(), v.to_string()),
            None => (String::new(), low.clone()),
        };
        let mut val = val.trim().replace(' ', "_");
        if key == "seed" && !val.is_empty() && val.chars().all(|c| c.is_ascii_digit()) {
            seed = Some(val.parse().unwrap_or(0));
            used.push(tag.clone());
            continue;
        }
        if key == "status" && (val == "poison" || val == "poisoned") {
            val = "bubbles".into();
        }
        let kk = look(&KEYS, &key);
        let mut hit = if kk.is_some() || key.is_empty() { classify(&val) } else { None };
        if hit.as_ref().is_some_and(|h| !key.is_empty() && kk != Some(h.0)) {
            hit = None;
        }
        if (key == "speed" || key == "intensity") && val == "normal" {
            hit = Some((if key == "speed" { "speed" } else { "intensity" }, "normal".into()));
        }
        match hit {
            Some((cat, v)) => {
                got.insert(cat, v);
                used.push(tag.clone());
            }
            None => ignored.push(tag.clone()),
        }
    }
    let kind = got.get("kind").cloned().unwrap_or_else(|| "bolt".into());
    let (group, base, looped, el_default) = look(&KINDS, &kind).unwrap();
    let el = got.get("element").cloned().unwrap_or_else(|| el_default.into());
    let ramp = ramp_of(&el).unwrap_or_else(|| {
        let r6 = W::ramp(&el);
        [r6[5], r6[4], r6[3], r6[2], r6[1]]
    });
    let speed = got.get("speed").cloned().unwrap_or_else(|| "normal".into());
    let frames = 4.max(pyround(base as f64 * look(&SPEED, &speed).unwrap_or(1.0)));
    Fx {
        group,
        style: look(&STYLE, &el).unwrap_or(("star", 0.0, -5.0)),
        size: look(&SIZE, got.get("size").map_or("medium", |s| s.as_str())).unwrap(),
        intensity: look(&INTENSITY, got.get("intensity").map_or("normal", |s| s.as_str())).unwrap(),
        seed: seed.unwrap_or_else(|| crc32(format!("{kind}:{el}").as_bytes()) as i64),
        kind,
        element: el,
        ramp,
        speed,
        frames,
        looped,
        used,
        ignored,
    }
}

// ---------------------------------------------------------------- drawing primitives

const BAYER: [i32; 16] = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5];

/// Ordered dither: is pixel (x, y) still drawn at coverage f (0..1)?
pub fn keep(x: i64, y: i64, f: f64) -> bool {
    (BAYER[((y & 3) * 4 + (x & 3)) as usize] as f64) < f * 16.0
}
fn clamp(x: f64) -> f64 {
    1.0f64.min(0.0f64.max(x))
}
fn ease(x: f64) -> f64 {
    1.0 - (1.0 - clamp(x)).powf(2.0)
}
fn adiff(a: f64, b: f64) -> f64 {
    (pymod(a - b + PI, TAU) - PI).abs()
}
fn b2f(b: bool) -> f64 {
    if b { 1.0 } else { 0.0 }
}

pub struct Canvas {
    pub n: i32,
    pub seed: i64,
    pub u: HashMap<P, usize>,
    pub o: HashMap<P, usize>,
}

impl Canvas {
    fn new(n: i32, seed: i64) -> Self {
        Canvas { n, seed, u: HashMap::new(), o: HashMap::new() }
    }
    fn put(&mut self, x: f64, y: f64, i: f64, under: bool, f: f64) {
        let (x, y) = (x.floor() as i64, y.floor() as i64);
        if !(0 <= x && x < self.n as i64 && 0 <= y && y < self.n as i64) || (f < 1.0 && !keep(x, y, f)) {
            return;
        }
        let d = if under { &mut self.u } else { &mut self.o };
        let i = 4.min(0.max(i.trunc() as i64)) as usize;
        let e = d.entry((x as i32, y as i32)).or_insert(9);
        if *e > i {
            *e = i;
        }
    }
    fn p(&mut self, x: f64, y: f64, i: f64) {
        self.put(x, y, i, false, 1.0)
    }
    /// Seeded 0..1. weapon._hash of neighbouring keys is correlated, so mix it (murmur3 finaliser).
    fn r(&self, k: &[i64]) -> f64 {
        let mut xs = vec![self.seed];
        xs.extend_from_slice(k);
        let mut h = fnv(&xs) as u64;
        h = ((h ^ (h >> 16)) * 0x85EB_CA6B) & 0xFFFF_FFFF;
        h = ((h ^ (h >> 13)) * 0xC2B2_AE35) & 0xFFFF_FFFF;
        (h ^ (h >> 16)) as f64 / 4294967296.0
    }
    fn mote(&mut self, st: &str, x: f64, y: f64, i: f64, big: bool, under: bool, f: f64) {
        let m = mote_of(st);
        for &(dx, dy, di) in if big { m } else { &m[..1] } {
            self.put(x + dx as f64, y + dy as f64, i + di as f64, under, f);
        }
    }
    /// Pixels around (x0, y0) with their centre offsets.
    fn bx(x0: f64, y0: f64, rx: f64, ry: f64) -> Vec<(f64, f64, f64, f64)> {
        let mut v = vec![];
        for y in ((y0 - ry).floor() as i64 - 1)..((y0 + ry).ceil() as i64 + 2) {
            for x in ((x0 - rx).floor() as i64 - 1)..((x0 + rx).ceil() as i64 + 2) {
                let (xf, yf) = (x as f64, y as f64);
                v.push((xf, yf, xf + 0.5 - x0, yf + 0.5 - y0));
            }
        }
        v
    }
    fn line(&mut self, x0: f64, y0: f64, x1: f64, y1: f64, i0: f64) {
        let n = 1.max(pyround((x1 - x0).abs().max((y1 - y0).abs())));
        for k in 0..=n {
            let k = k as f64;
            let n = n as f64;
            self.p(x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n, i0);
        }
    }
    /// An ellipse outline; back = the index for its far (upper) half, drawn behind the character.
    fn ring(&mut self, x0: f64, y0: f64, rx: f64, ry: f64, i: f64, back: Option<f64>, f: f64) {
        let steps = 12.max((TAU * rx.max(ry) * 1.5) as i64);
        for k in 0..steps {
            let a = TAU * k as f64 / steps as f64;
            let far = a.sin() < 0.0;
            let b = far && back.is_some();
            self.put(x0 + a.cos() * rx, y0 + a.sin() * ry, if b { back.unwrap() } else { i }, b, f);
        }
    }
}

fn glyph_rows(name: &str) -> &'static [&'static str] {
    match name {
        "z4" => &["1111", "..1.", ".1..", "1111"],
        "z5" => &["11111", "...1.", "..1..", ".1...", "11111"],
        "eye" => &[".111.", "1.1.1", ".111."],
        "skull" => &[".111.", "1.1.1", ".111.", ".1.1."],
        _ => &["1...1", ".1.1.", "..1..", ".1.1.", "1...1"],
    }
}
fn glyph(c: &mut Canvas, name: &str, x: f64, y: f64, i: f64, f: f64) {
    for (j, row) in glyph_rows(name).iter().enumerate() {
        for (k, ch) in row.chars().enumerate() {
            if ch == '1' {
                c.put(x + k as f64 + 1.0, y + j as f64 + 1.0, 4.0, false, f);
                c.put(x + k as f64, y + j as f64, i, false, f);
            }
        }
    }
}

/// {(x, y): steps} for pixels within maxd (8-neighbour steps) outside the mask.
fn dist(mask: &Mask, maxd: i64) -> HashMap<P, i64> {
    let mut out = HashMap::new();
    let mut edge: Vec<P> = mask.iter().copied().collect();
    for d in 1..=maxd {
        let mut nxt = vec![];
        for &(x, y) in &edge {
            for dx in -1..=1 {
                for dy in -1..=1 {
                    let q = (x + dx, y + dy);
                    if !mask.contains(&q) && !out.contains_key(&q) {
                        out.insert(q, d);
                        nxt.push(q);
                    }
                }
            }
        }
        edge = nxt;
    }
    out
}

pub struct G<'a> {
    pub mask: &'a Mask,
    pub full: &'a Mask,
    pub real: bool,
    pub l: f64,
    pub r: f64,
    pub top: f64,
    pub bot: f64,
    pub cx: f64,
    pub cy: f64,
    pub dx: f64,
    pub dy: f64,
    pub pr: f64,
    pub ox: f64,
    pub oy: f64,
    pub hx: f64,
    pub hy: f64,
    pub px: f64,
    pub py: f64,
    pub tgt: Option<(f64, f64, f64)>,
    pub dist: HashMap<P, i64>,
    pub ring1: Vec<P>,
    pub ring2: Vec<P>,
}

// ---------------------------------------------------------------- effects

fn shed(c: &mut Canvas, s: &Fx, p: f64, hx: f64, hy: f64, dx: f64, dy: f64, length: f64, spread: f64, count: i64) {
    let (st, vx, vy) = s.style;
    for k in 0..count {
        let ph = pymod(p + c.r(&[k, 5]), 1.0);
        let side = (c.r(&[k, 6]) - 0.5) * 2.0 * spread;
        let x = hx - dx * ph * length - dy * side + vx * ph * 0.5;
        let y = hy - dy * ph * length + dx * side + vy * ph * 0.5;
        c.mote(st, x, y, 1.0 + ph * 3.0, ph < 0.5, false, 1.0 - ph * 0.6);
    }
}

fn bolt(c: &mut Canvas, s: &Fx, p: f64, g: &G) {
    let (z, hx, hy, dx, dy) = (s.size, g.hx, g.hy, g.dx, g.dy);
    let (r, t) = ((3.0 + 0.5 * (TAU * 2.0 * p).sin()) * z, 12.0 * z);
    for (x, y, px, py) in Canvas::bx(hx, hy, t + r + 2.0, t + r + 2.0) {
        let (u, v) = (px * dx + py * dy, -px * dy + py * dx);
        if u >= 0.0 {
            let e = hypot(u / (r * 1.3), v / r);
            if e <= 1.0 {
                c.p(x, y, if e < 0.5 { 0.0 } else if e < 0.8 { 1.0 } else { 2.0 });
            }
        } else if u > -t {
            let k = -u / t;
            let w = r * (1.0 - k).powf(0.8) * (1.0 + 0.3 * (TAU * 2.0 * p + u * 0.8).sin());
            if v.abs() <= w {
                let e = v.abs() / w;
                c.p(x, y, if k < 0.15 && e < 0.45 { 0.0 } else { (1 + (k * 3.0) as i64) as f64 + b2f(e > 0.6) });
            }
        }
    }
    shed(c, s, p, hx, hy, dx, dy, t * 1.5, r, (5.0 * s.intensity) as i64 + 2);
}

fn orb(c: &mut Canvas, s: &Fx, p: f64, g: &G) {
    let (z, hx, hy) = (s.size, g.hx, g.hy);
    let r = (4.5 + 0.5 * (TAU * p).sin()) * z;
    for (x, y, px, py) in Canvas::bx(hx, hy, r, r) {
        let d = hypot(px, py) / r;
        if d <= 1.0 {
            let h = hypot(px + r * 0.35, py + r * 0.35) / r;
            c.p(x, y, if d > 0.84 { 3.0 } else if h < 0.4 { 0.0 } else if h < 0.85 { 1.0 } else { 2.0 });
        }
    }
    let k_n = (3.0 * s.intensity) as i64 + 1;
    for k in 0..k_n {
        let a = TAU * (p + k as f64 / k_n as f64);
        let front = a.sin() > 0.0;
        c.mote(s.style.0, hx + a.cos() * (r + 3.0), hy + a.sin() * (r + 3.0) * 0.4, if front { 1.0 } else { 3.0 }, front, !front, 1.0);
    }
    shed(c, s, p, hx, hy, g.dx, g.dy, 8.0 * z, r * 0.7, (3.0 * s.intensity) as i64 + 1);
}

fn arrow(c: &mut Canvas, s: &Fx, p: f64, g: &G) {
    let (z, hx, hy, dx, dy) = (s.size, g.hx, g.hy, g.dx, g.dy);
    let t = 16.0 * z;
    let at = |u: f64, v: f64| (hx + dx * u - dy * v, hy + dy * u + dx * v);
    for u in 0..4 {
        let half = (3 - u) as f64 * 0.6;
        for v in -(half.ceil() as i64)..=(half.ceil() as i64) {
            if (v as f64).abs() <= half {
                let (x, y) = at(u as f64, v as f64);
                c.p(x, y, if u == 3 || v == 0 { 0.0 } else { 1.0 });
            }
        }
    }
    for j2 in 2..((t * 2.0) as i64) {
        let j = j2 as f64 / 2.0;
        let k = j / t;
        let (x, y) = at(-j, 0.0);
        c.put(x, y, k * 4.0, false, 1.0 - k * 0.7);
        if t * 0.2 < j && j < t * 0.75 && ((j as i64) - (p * 8.0) as i64).rem_euclid(4) < 2 {
            let (x, y) = at(-j, 1.6);
            c.p(x, y, 3.0);
            let (x, y) = at(-j, -1.6);
            c.p(x, y, 3.0);
        }
    }
    shed(c, s, p, hx, hy, dx, dy, t, 2.0, (3.0 * s.intensity) as i64 + 1);
}

fn beam(c: &mut Canvas, s: &Fx, p: f64, g: &G) {
    let (z, ox, oy, dx, dy, n) = (s.size, g.ox, g.oy, g.dx, g.dy, c.n);
    let mut f = 1.0;
    let w;
    if p < 0.2 {
        w = 0.5;
    } else if p < 0.7 {
        w = (2.6 + 0.4 * (p * 40.0).sin()) * z;
    } else {
        let k = (p - 0.7) / 0.3;
        w = 0.5f64.max(2.8 * z * (1.0 - k));
        f = 1.0 - k;
    }
    let length = match g.tgt {
        Some((_, _, l)) => l,
        None => {
            let mut l = 0i64;
            let nf = n as f64;
            while 0.0 <= ox + dx * (l as f64) && ox + dx * (l as f64) < nf && 0.0 <= oy + dy * (l as f64) && oy + dy * (l as f64) < nf {
                l += 1;
            }
            l as f64
        }
    };
    let (ex, ey, pad) = (ox + dx * length, oy + dy * length, w * 1.25 + 1.0);
    let y0 = 0i64.max((oy.min(ey) - pad).floor() as i64);
    let y1 = (n as i64).min((oy.max(ey) + pad).ceil() as i64 + 1);
    let x0 = 0i64.max((ox.min(ex) - pad).floor() as i64);
    let x1 = (n as i64).min((ox.max(ex) + pad).ceil() as i64 + 1);
    for y in y0..y1 {
        for x in x0..x1 {
            let (px, py) = (x as f64 + 0.5 - ox, y as f64 + 0.5 - oy);
            let (u, v) = (px * dx + py * dy, (-px * dy + py * dx).abs());
            if !(0.0 <= u && u <= length) || (p < 0.2 && c.r(&[ifloordiv(u as i64, 3), (p * 100.0) as i64]) < 0.3) {
                continue;
            }
            let ww = w * (1.0 + 0.25 * (u * 0.6 - p * 30.0).sin());
            if v <= ww.max(0.5) {
                let e = v / (ww + 0.5);
                c.put(x as f64, y as f64, if e < 0.4 { 0.0 } else if e < 0.75 { 1.0 } else { 2.0 }, false, f);
            }
        }
    }
    if let Some((tx, ty, _)) = g.tgt {
        if (0.2..0.75).contains(&p) {
            let s2 = Fx { size: z * 0.7, ..s.clone() };
            impact(c, &s2, pymod((p - 0.2) / 0.55 * 2.0, 1.0), tx, ty);
        }
    }
    let fr = (w + 2.0) * 1.2;
    for (x, y, px, py) in Canvas::bx(ox, oy, fr, fr) {
        let d = hypot(px, py) / fr;
        if d <= 1.0 {
            c.put(x, y, if d < 0.5 { 0.0 } else { 1.0 }, false, f);
        }
    }
    for k in 0..((6.0 * s.intensity) as i64 + 2) {
        let along = pymod(c.r(&[k]) + p * 2.0, 1.0) * length;
        let side = (w + 1.5) * if k % 2 != 0 { 1.0 } else { -1.0 };
        c.put(ox + dx * along - dy * side, oy + dy * along + dx * side, 2.0, false, f);
    }
}

/// 1 px strokes through pts (index i); halo = a cool 1 px glow (index 3) around them.
fn zigzag(c: &mut Canvas, pts: &[(f64, f64)], i: f64, halo: bool, f: f64) {
    for w in pts.windows(2) {
        let ((x0, y0), (x1, y1)) = (w[0], w[1]);
        let m = 1.max(pyround((x1 - x0).abs().max((y1 - y0).abs())));
        for k in 0..=m {
            let (x, y) = (x0 + (x1 - x0) * k as f64 / m as f64, y0 + (y1 - y0) * k as f64 / m as f64);
            c.put(x, y, i, false, f);
            if halo {
                for (ex, ey) in [(1.0, 0.0), (-1.0, 0.0), (0.0, 1.0), (0.0, -1.0)] {
                    c.put(x + ex, y + ey, 3.0, false, f);
                }
            }
        }
    }
}

/// Chain lightning: a jagged bolt from the caster to the target (or the frame edge) with forks, struck anew every
/// frame; bright strikes (white core, cool glow) alternate with dim ones.
fn arc(c: &mut Canvas, s: &Fx, p: f64, g: &G) {
    let (z, ox, oy, dx, dy, n) = (s.size, g.ox, g.oy, g.dx, g.dy, c.n);
    let fi = (p * s.frames as f64) as i64;
    let length = match g.tgt {
        Some((_, _, l)) => l,
        None => {
            let mut l = 0i64;
            let nf = n as f64;
            while 0.0 <= ox + dx * (l as f64) && ox + dx * (l as f64) < nf && 0.0 <= oy + dy * (l as f64) && oy + dy * (l as f64) < nf {
                l += 1;
            }
            l as f64
        }
    };
    let reach = length * ease(p / 0.2);
    let f = 1.0 - clamp((p - 0.7) / 0.3);
    let hot = fi % 2 == 0;
    let at = |u: f64, v: f64| (ox + dx * u - dy * v, oy + dy * u + dx * v);
    let seg = 2.max((reach / (5.0 * z)) as i64);
    let (mut uv, mut v) = (vec![(0.0, 0.0)], 0.0);
    for j in 1..=seg {
        v = v * 0.45 + (c.r(&[j, fi]) - 0.5) * 6.0 * z;
        uv.push((reach * j as f64 / seg as f64, if j == seg && g.tgt.is_some() { 0.0 } else { v }));
    }
    let main: Vec<(f64, f64)> = uv.iter().map(|&(u, w)| at(u, w)).collect();
    zigzag(c, &main, if hot { 0.0 } else { 1.0 }, hot, f);
    if p >= 0.2 {
        for b in 0..(2 + (2.0 * s.intensity) as i64) {
            let (u0, v0) = uv[1 + (c.r(&[b, fi, 7]) * (uv.len() - 2) as f64) as usize];
            let a = (0.45 + 0.6 * c.r(&[b, fi, 8])) * if c.r(&[b, fi, 9]) < 0.5 { 1.0 } else { -1.0 };
            let ln = (5.0 + 7.0 * c.r(&[b, fi, 10])) * z;
            let mut fork = vec![at(u0, v0)];
            for q in 1..=3i64 {
                let jit = (c.r(&[b, fi, q + 10]) - 0.5) * 2.5 * z;
                fork.push(at(u0 + a.cos() * ln * q as f64 / 3.0, v0 + a.sin() * ln * q as f64 / 3.0 + jit));
            }
            zigzag(c, &fork, if hot { 1.0 } else { 2.0 }, false, f);
        }
    }
    if let Some((tx, ty, _)) = g.tgt {
        if (0.2..0.75).contains(&p) {
            let s2 = Fx { size: z * 0.7, ..s.clone() };
            impact(c, &s2, pymod((p - 0.2) / 0.55 * 2.0, 1.0), tx, ty);
        }
    }
    let fr = (if hot { 3.0 } else { 2.0 }) * z;
    for (x, y, px, py) in Canvas::bx(ox, oy, fr, fr) {
        let d = hypot(px, py) / fr;
        if d <= 1.0 {
            c.put(x, y, if d < 0.5 { 0.0 } else { 1.0 }, false, f);
        }
    }
    for k in 0..((3.0 * s.intensity) as i64 + 1) {
        let (x, y) = at(c.r(&[k, fi, 20]) * reach, (c.r(&[k, fi, 21]) - 0.5) * 8.0 * z);
        c.mote("zap", x, y, 1.0, true, false, f);
    }
}

fn explosion(c: &mut Canvas, s: &Fx, p: f64, g: &G) {
    let (z, x0, y0) = (s.size, g.cx, g.cy);
    let ph: Vec<f64> = (0..3).map(|i| c.r(&[9, i]) * TAU).collect();
    let rm = 11.0 * z;
    let r = 2.0f64.max(rm * ease(p / 0.45));
    let hole = 0.0f64.max((p - 0.45) / 0.55) * 1.1;
    let fade = 1.0 - clamp((p - 0.55) / 0.45);
    for (x, y, px, py) in Canvas::bx(x0, y0, rm * 1.3, rm * 1.3) {
        let (d, a) = (hypot(px, py), py.atan2(px));
        let e = 1.0 + 0.16 * (3.0 * a + ph[0]).sin() + 0.1 * (5.0 * a + ph[1]).sin() + 0.07 * (7.0 * a + ph[2]).sin();
        let dn = d / (r * e);
        if hole <= dn && dn <= 1.0 {
            let heat = (1.0 - dn * 0.8) * (1.25 - 1.3 * p);
            let i = if heat > 0.75 { 0.0 } else if heat > 0.5 { 1.0 } else if heat > 0.28 { 2.0 } else if heat > 0.1 { 3.0 } else { 4.0 };
            c.put(x, y, i, false, fade);
        }
    }
    if p < 0.12 {
        for (x, y, px, py) in Canvas::bx(x0, y0, 3.0 * z, 3.0 * z) {
            if hypot(px, py) <= 3.0 * z {
                c.p(x, y, 0.0);
            }
        }
    }
    if p > 0.3 {
        for k in 0..6 {
            let a = TAU * k as f64 / 6.0 + c.r(&[k]);
            let (sx, sy) = (x0 + a.cos() * r * 0.75, y0 + a.sin() * r * 0.6 - p * 5.0 * z);
            let pr = (1.5 + 2.5 * p) * z;
            for (x, y, px, py) in Canvas::bx(sx, sy, pr, pr) {
                if hypot(px, py) <= pr {
                    c.put(x, y, if px + py > 0.0 { 4.0 } else { 3.0 }, false, fade * 0.9);
                }
            }
        }
    }
    let st = s.style.0;
    for k in 0..((8.0 * s.intensity) as i64) {
        let (a, sp) = (TAU * c.r(&[k, 2]), (8.0 + 10.0 * c.r(&[k, 3])) * z);
        if p < 0.9 {
            c.mote(st, x0 + a.cos() * sp * p, y0 + a.sin() * sp * p + 14.0 * z * p * p, 1.0 + 3.0 * p, p < 0.5, false, 1.0 - p);
        }
    }
}

fn nova(c: &mut Canvas, s: &Fx, p: f64, g: &G) {
    let (z, x0, y0) = (s.size, g.cx, g.cy);
    let r = 20.0 * z * ease(p * 1.1);
    let th = 1.0f64.max(3.2 * z * (1.0 - p));
    let fade = 1.0 - clamp((p - 0.5) / 0.5);
    for (x, y, px, py) in Canvas::bx(x0, y0, r + 1.0, r + 1.0) {
        let d = hypot(px, py);
        if r - th <= d && d <= r {
            let e = (r - d) / th;
            c.put(x, y, if e < 0.3 { 0.0 } else if e < 0.65 { 1.0 } else { 2.0 }, false, fade);
        } else if (d - r * 0.62).abs() < 0.6 {
            c.put(x, y, 3.0, false, fade * 0.5);
        }
    }
    if p < 0.25 {
        let fr = 4.0 * z * (1.0 - p / 0.25) + 1.0;
        for (x, y, px, py) in Canvas::bx(x0, y0, fr, fr) {
            if hypot(px, py) <= fr {
                c.p(x, y, if hypot(px, py) < fr * 0.6 { 0.0 } else { 1.0 });
            }
        }
    }
    let k_n = (8.0 * s.intensity) as i64 + 2;
    for k in 0..k_n {
        let a = TAU * (k as f64 / k_n as f64 + c.r(&[k]) * 0.05);
        c.mote(s.style.0, x0 + a.cos() * (r + 1.5), y0 + a.sin() * (r + 1.5), 1.0, true, false, fade);
    }
}

fn shockwave(c: &mut Canvas, s: &Fx, p: f64, g: &G) {
    let (z, x0, y0) = (s.size, g.cx, g.bot);
    let rm = 22.0 * z;
    let rx = 1.0f64.max(rm * ease(p * 1.15));
    let ry = rx * 0.38;
    let fade = 1.0 - clamp((p - 0.4) / 0.6);
    for (x, y, px, py) in Canvas::bx(x0, y0, rx, ry) {
        let d = hypot(px / rx, py / ry) * rx;
        if rx - 2.5 * z <= d && d <= rx {
            c.put(x, y, (if py > 0.0 { 1.0 } else { 2.0 }) + b2f(d < rx - 1.2), py < 0.0, fade);
        }
    }
    for k in 0..((10.0 * s.intensity) as i64 + 3) {
        let (a, t0) = (TAU * c.r(&[k]), 0.1 + 0.5 * c.r(&[k, 1]));
        if p < t0 {
            continue;
        }
        let q = (p - t0) / (1.0 - t0);
        let rr = rm * ease(t0 * 1.15);
        let lift = 12.0 * z * q - 14.0 * z * q * q;
        c.mote(s.style.0, x0 + a.cos() * rr * (1.0 + 0.3 * q), y0 + a.sin() * rr * 0.38 - lift, 2.0 + q * 2.0, true,
               a.sin() < 0.0, 1.0 - q);
    }
}

fn circle(c: &mut Canvas, s: &Fx, p: f64, g: &G) {
    let (z, x0, y0) = (s.size, g.cx, g.bot);
    let (r, ky) = (14.0 * z, 0.42);
    for (x, y, px, py) in Canvas::bx(x0, y0, r, r * ky) {
        let d = hypot(px / r, py / (r * ky)) * r;
        if r - 1.1 <= d && d <= r {
            c.put(x, y, if adiff((py / ky).atan2(px), TAU * p) < 0.35 { 0.0 } else { 1.0 }, py < 0.0, 1.0);
        } else if r - 4.2 <= d && d <= r - 3.2 {
            c.put(x, y, 2.0, py < 0.0, 1.0);
        }
    }
    for k in 0..12 {
        let a = TAU * (k as f64 + p) / 12.0;
        let rrs: &[f64] = if k % 2 != 0 { &[r - 2.2] } else { &[r - 2.2, r - 1.6] };
        for &rr in rrs {
            c.put(x0 + a.cos() * rr, y0 + a.sin() * rr * ky, 1.0, a.sin() < 0.0, 1.0);
        }
    }
    let pts: Vec<(f64, f64)> = (0..5).map(|j| TAU * j as f64 / 5.0 - TAU * p / 5.0 - PI / 2.0)
        .map(|a| (x0 + a.cos() * (r - 4.5), y0 + a.sin() * (r - 4.5) * ky)).collect();
    for j in 0..5 {
        let ((ax, ay), (bx, by)) = (pts[j], pts[(j + 2) % 5]);
        let n = 1.max(pyround((bx - ax).abs().max((by - ay).abs())));
        for t in 0..=n {
            let (t, nf) = (t as f64, n as f64);
            let y = ay + (by - ay) * t / nf;
            c.put(ax + (bx - ax) * t / nf, y, 2.0, y < y0, 1.0);
        }
    }
    let k_n = (6.0 * s.intensity) as i64 + 2;
    for k in 0..k_n {
        let (a, ph) = (TAU * c.r(&[k]), pymod(p + k as f64 / k_n as f64, 1.0));
        c.mote(s.style.0, x0 + a.cos() * r, y0 + a.sin() * r * ky - ph * 12.0 * z, 1.0 + ph * 3.0, ph < 0.5, a.sin() < 0.0, 1.0 - ph);
    }
}

fn rain(c: &mut Canvas, s: &Fx, p: f64, g: &G) {
    let (z, x0, y0) = (s.size, g.cx, g.bot);
    let (r, h) = (14.0 * z, 34.0 * z);
    let slant = if s.style.0 == "streak" { 0.5 } else { 0.2 };
    c.ring(x0, y0, r, r * 0.38, 4.0, Some(4.0), 0.5);
    for k in 0..((14.0 * s.intensity) as i64 + 4) {
        let (tx, ty) = (x0 + (c.r(&[k]) - 0.5) * 1.8 * r, y0 + (c.r(&[k, 1]) - 0.5) * 0.7 * r);
        let ph = pymod(p + c.r(&[k, 2]), 1.0);
        if ph < 0.8 {
            let q = ph / 0.8;
            let (x, y) = (tx - (1.0 - q) * h * slant, ty - (1.0 - q) * h);
            c.p(x, y, 0.0);
            for j in 1..=3 {
                c.p(x - j as f64 * slant, y - j as f64, j as f64);
            }
        } else {
            let q = (ph - 0.8) / 0.2;
            for sx in [-1.0, 1.0] {
                c.p(tx + sx * (1.0 + q * 2.0), ty - 1.0 + q, 2.0);
            }
            if q < 0.5 {
                c.p(tx, ty, 1.0);
            }
        }
    }
}

fn pillar(c: &mut Canvas, s: &Fx, p: f64, g: &G) {
    let (z, x0, y0) = (s.size, g.cx, g.bot);
    let w0 = 6.0 * z;
    if p < 0.2 {
        let q = p / 0.2;
        let rx = w0 * q + 1.0;
        for (x, y, px, py) in Canvas::bx(x0, y0, rx, rx * 0.4) {
            let e = hypot(px / rx, py / (rx * 0.4));
            if e <= 1.0 {
                c.put(x, y, if e > 0.75 { 1.0 } else { 2.0 }, py < 0.0, 1.0);
            }
        }
        for k in 0..((6.0 * s.intensity) as i64 + 2) {
            let (a, rr) = (TAU * c.r(&[k]), 14.0 * z * (1.0 - q));
            c.p(x0 + a.cos() * rr, y0 + a.sin() * rr * 0.4 - 2.0, 1.0);
        }
        return;
    }
    let h = (y0 - 1.0) * ease((p - 0.2) / 0.15);
    let fade = 1.0 - clamp((p - 0.72) / 0.28);
    let w = w0 * (0.35 + 0.65 * fade);
    for y in ((y0 - h).floor() as i64)..=(y0.ceil() as i64) {
        let yf = y as f64;
        let ww = w * (1.0 + 0.12 * (yf * 0.45 + p * 25.0).sin()) * 1.0f64.min((yf - (y0 - h)) / 5.0 + 0.35);
        let band = ifloordiv(y + (p * 60.0) as i64, 2).rem_euclid(4) == 0;
        for x in ((x0 - ww).floor() as i64)..=((x0 + ww).ceil() as i64) {
            let e = (x as f64 + 0.5 - x0).abs() / ww.max(0.5);
            if e <= 1.0 {
                let i = if e < 0.3 { 0.0 } else if e < 0.6 { 1.0 } else if e < 0.85 { 2.0 } else { 3.0 };
                c.put(x as f64, yf, i + b2f(band), false, fade);
            }
        }
    }
    c.ring(x0, y0, w + 2.0, (w + 2.0) * 0.4, 1.0, Some(2.0), fade);
    let k_n = (6.0 * s.intensity) as i64 + 2;
    for k in 0..k_n {
        let ph = pymod(p * 2.0 + k as f64 / k_n as f64, 1.0);
        let side = (w + 1.5 + c.r(&[k]) * 3.0) * if k % 2 != 0 { 1.0 } else { -1.0 };
        c.mote(s.style.0, x0 + side, y0 - ph * h, 1.0 + ph * 2.0, ph < 0.5, false, fade * (1.0 - ph));
    }
}

fn glow(c: &mut Canvas, s: &Fx, p: f64, g: &G) {
    let th = 2.6 + 0.9 * (TAU * p).sin();
    for (&(x, y), &d) in &g.dist {
        if d as f64 <= th {
            c.put(x as f64, y as f64, d as f64, true, if d <= 2 { 1.0 } else if d == 3 { 0.5 } else { 0.25 });
        }
    }
    let ring2 = &g.ring2;
    let k_n = (4.0 * s.intensity) as i64 + 1;
    for k in 0..k_n {
        let ph = pymod(p + k as f64 / k_n as f64, 1.0);
        if ph < 0.3 && !ring2.is_empty() {
            let (x, y) = ring2[(c.r(&[k]) * ring2.len() as f64) as usize];
            c.mote("star", x as f64, y as f64, 0.0, 0.08 < ph && ph < 0.22, false, 1.0);
        }
    }
}

fn flames(c: &mut Canvas, s: &Fx, p: f64, g: &G) {
    let (z, nn, mask) = (s.size, s.intensity, g.mask);
    let hm = (3.0 + 4.0 * z) * (0.7 + 0.3 * nn);
    for &(x, y) in &g.ring1 {
        let side: i64 = if mask.contains(&(x - 1, y)) { 1 } else if mask.contains(&(x + 1, y)) { -1 } else { 0 };
        let a = if side != 0 { y } else { x } as i64;
        let k = ifloordiv(a, 3) + if side != 0 { 1000 * side } else { 0 };
        let lean = 1.0 - (a as f64 + 0.5 - ((ifloordiv(a, 3) * 3) as f64 + 1.5)).abs() / 2.2;
        let mut h = hm * (0.45 + 0.55 * c.r(&[k])) * (0.75 + 0.25 * (TAU * (2.0 * p + c.r(&[k, 1]))).sin()) * lean;
        h *= if side != 0 { 0.8 } else { 1.0 };
        for j in 0..=(h as i64) {
            let q = j as f64 / h.max(1.0);
            let sway = (TAU * (p + c.r(&[k, 2])) + j as f64 * 0.5).sin() * q * 1.6;
            let sx = x as i64 + pyround(side as f64 * q * q * h * 0.7 + sway);
            if !mask.contains(&(sx as i32, y - j as i32)) {
                c.put(sx as f64, (y as i64 - j) as f64, if q < 0.3 { 1.0 } else if q < 0.65 { 2.0 } else { 3.0 }, true, 1.0);
            }
        }
    }
    let k_n = (5.0 * nn) as i64 + 2;
    for k in 0..k_n {
        let ph = pymod(p + k as f64 / k_n as f64, 1.0);
        let x = g.l + c.r(&[k]) * (g.r - g.l) + (TAU * (ph + c.r(&[k, 3]))).sin() * 1.5;
        c.mote(s.style.0, x, g.top + (g.bot - g.top) * 0.3 - ph * 14.0 * z, 1.0 + ph * 2.0, ph < 0.4, false, 1.0 - ph);
    }
}

fn sparks(c: &mut Canvas, s: &Fx, p: f64, g: &G) {
    let fi = (p * s.frames as f64) as i64;
    let pts = &g.ring1;
    if fi % 2 == 0 {
        for &(x, y) in pts {
            c.put(x as f64, y as f64, 3.0, true, 0.5);
        }
    }
    for k in 0..(2 + (2.0 * s.intensity) as i64) {
        let (ax, ay) = pts[(c.r(&[k, fi]) * pts.len() as f64) as usize];
        let (ax, ay) = (ax as f64, ay as f64);
        let (a, ln) = (c.r(&[k, fi, 1]) * TAU, (5.0 + 4.0 * c.r(&[k, fi, 2])) * s.size);
        let (bx, by) = (ax + a.cos() * ln, ay + a.sin() * ln);
        let mut prev = (ax, ay);
        for j in 1..5 {
            let t = j as f64 / 4.0;
            let jx = if j == 4 { 0.0 } else { (c.r(&[k, fi, j + 3]) - 0.5) * 4.0 };
            let pt = (ax + (bx - ax) * t - a.sin() * jx, ay + (by - ay) * t + a.cos() * jx);
            c.line(prev.0, prev.1, pt.0, pt.1, 0.0);
            prev = pt;
        }
        for (dx, dy) in [(1.0, 0.0), (-1.0, 0.0), (0.0, 1.0), (0.0, -1.0)] {
            c.p(ax + dx, ay + dy, 2.0);
        }
    }
}

fn shield(c: &mut Canvas, s: &Fx, p: f64, g: &G) {
    let z = s.size;
    let (x0, y0) = (g.cx, (g.top + g.bot) / 2.0);
    let pulse = 0.5 * (TAU * p).sin();
    let (rx, ry) = ((g.r - g.l) / 2.0 + 5.0 * z + pulse, (g.bot - g.top) / 2.0 + 4.0 * z + pulse);
    let rim = 1.0 - 1.3 / rx.min(ry);
    for (x, y, px, py) in Canvas::bx(x0, y0, rx, ry) {
        let e = hypot(px / rx, py / ry);
        if e > 1.0 {
            continue;
        }
        let a = (py / ry).atan2(px / rx);
        if e >= rim {
            c.p(x, y, if adiff(a, -2.3) < 0.6 { 0.0 } else if adiff(a, TAU * p - PI) < 0.45 { 1.0 } else { 2.0 });
        } else if e > 0.78 && adiff(a, -2.3) < 0.5 {
            c.put(x, y, 1.0, false, 0.5);
        } else {
            c.put(x, y, 3.0, false, 0.07);
        }
    }
}

fn smoke(c: &mut Canvas, s: &Fx, p: f64, g: &G) {
    let z = s.size;
    let k_n = (8.0 * s.intensity) as i64 + 3;
    for k in 0..k_n {
        let ph = pymod(p + k as f64 / k_n as f64, 1.0);
        let sx = g.l + c.r(&[k]) * (g.r - g.l);
        let sy = g.bot - c.r(&[k, 1]) * (g.bot - g.top) * 0.5;
        let (x, y) = (sx + (TAU * (ph + c.r(&[k, 2]))).sin() * 2.0, sy - ph * 20.0 * z);
        let pr = (1.2 + 2.3 * ph) * z;
        for (qx, qy, px, py) in Canvas::bx(x, y, pr, pr) {
            if hypot(px, py) <= pr {
                let i = if px + py < -pr * 0.5 { 2.0 } else if px + py < pr * 0.4 { 3.0 } else { 4.0 };
                c.put(qx, qy, i, k % 2 == 0, 1.0 - ph.powf(1.5));
            }
        }
    }
}

fn slash(c: &mut Canvas, s: &Fx, p: f64, g: &G) {
    let z = s.size;
    let (x0, y0, r) = (g.cx - 2.0, g.cy + 4.0, 13.0 * z);
    let (a0, a1) = (-2.6, 0.5);
    let head = a0 + (a1 - a0) * ease(p / 0.35);
    let tail = a0 + (a1 - a0) * clamp((p - 0.25) / 0.6).powf(1.2);
    let fade = 1.0 - clamp((p - 0.6) / 0.4);
    if head - tail > 0.05 {
        for (x, y, px, py) in Canvas::bx(x0, y0, r, r) {
            let (d, a) = (hypot(px, py), py.atan2(px));
            if tail <= a && a <= head {
                let q = (a - tail) / (head - tail);
                let th = 3.2 * z * (PI * q).sin().powf(0.8);
                if r - th <= d && d <= r {
                    let e = (r - d) / th.max(0.5);
                    c.put(x, y, if e < 0.35 || q > 0.92 { 0.0 } else if e < 0.7 { 1.0 } else { 2.0 }, false, fade);
                }
            }
        }
    }
    let (tx, ty) = (x0 + head.cos() * r, y0 + head.sin() * r);
    for k in 0..((3.0 * s.intensity) as i64 + 1) {
        let a = c.r(&[k]) * TAU;
        c.mote(s.style.0, tx + a.cos() * p * 8.0, ty + a.sin() * p * 8.0, 1.0 + p * 3.0, p < 0.4, false, 1.0 - p);
    }
}

/// Star rays [(angle, length)] drawn from start*length to grow*length; wid > 0 tapers a thick ray.
fn rays(c: &mut Canvas, x0: f64, y0: f64, rs: &[(f64, f64)], grow: f64, start: f64, wid: f64) {
    for &(a, ln) in rs {
        for j in ((ln * start) as i64)..=((ln * grow) as i64) {
            let q = j as f64 / ln;
            let (x, y) = (x0 + a.cos() * j as f64, y0 + a.sin() * j as f64);
            c.p(x, y, q * 3.5);
            let half = wid * (1.0 - q);
            for v in 1..=(half.ceil() as i64) {
                let vf = v as f64;
                if vf <= half {
                    c.p(x - a.sin() * vf, y + a.cos() * vf, 1.0 + q * 3.0);
                    c.p(x + a.sin() * vf, y - a.cos() * vf, 1.0 + q * 3.0);
                }
            }
        }
    }
}

fn impact(c: &mut Canvas, s: &Fx, p: f64, x0: f64, y0: f64) {
    let z = s.size;
    let rs: Vec<(f64, f64)> = (0..8).map(|k| (TAU * k as f64 / 8.0 + c.r(&[k]) * 0.3,
                                             (5.0 + 5.0 * c.r(&[k, 1])) * z * if k % 2 == 0 { 1.3 } else { 0.8 })).collect();
    rays(c, x0, y0, &rs, ease(p / 0.3), clamp((p - 0.3) / 0.6), 0.0);
    if p < 0.2 {
        let fr = (3.5 - 8.0 * p) * z;
        for (x, y, px, py) in Canvas::bx(x0, y0, fr, fr) {
            if hypot(px, py) <= fr {
                c.p(x, y, 0.0);
            }
        }
    }
    if 0.15 < p && p < 0.6 {
        c.ring(x0, y0, 12.0 * z * p, 12.0 * z * p, 2.0, None, 0.5);
    }
    for k in 0..((6.0 * s.intensity) as i64) {
        let a = TAU * c.r(&[k, 4]);
        c.put(x0 + a.cos() * p * 14.0 * z, y0 + a.sin() * p * 14.0 * z + 6.0 * p * p, 2.0, false, 1.0 - p);
    }
}

fn crit(c: &mut Canvas, s: &Fx, p: f64, g: &G) {
    let (z, x0, y0) = (s.size, g.cx, g.cy);
    if g.real && p < 0.3 {
        for &(x, y) in g.full {
            c.put(x as f64, y as f64, if p < 0.15 { 0.0 } else { 1.0 }, false, if p < 0.15 { 1.0 } else { 0.5 });
        }
    }
    let rs: Vec<(f64, f64)> = (0..8).map(|k| (TAU * k as f64 / 8.0 - PI / 2.0, if k % 2 == 0 { 16.0 } else { 8.0 } * z)).collect();
    rays(c, x0, y0, &rs, ease(p / 0.2), clamp((p - 0.4) / 0.6), 1.6 * z);
    if p < 0.15 {
        let fr = 6.0 * z;
        for (x, y, px, py) in Canvas::bx(x0, y0, fr, fr) {
            if hypot(px, py) <= fr {
                c.p(x, y, if hypot(px, py) < fr * 0.6 { 0.0 } else { 1.0 });
            }
        }
    }
    if 0.1 < p && p < 0.75 {
        let q = (p - 0.1) / 0.65;
        let rr = 18.0 * z * ease(q);
        c.ring(x0, y0, rr, rr, 1.0 + q * 2.0, None, 1.0 - q);
        c.ring(x0, y0, rr - 1.0, rr - 1.0, 2.0 + q * 2.0, None, 1.0 - q);
    }
    for k in 0..((5.0 * s.intensity) as i64 + 1) {
        let ph = clamp((p - 0.2) / 0.8);
        let a = TAU * c.r(&[k]);
        if 0.0 < ph && ph < 1.0 {
            c.mote("star", x0 + a.cos() * (6.0 + 10.0 * ph) * z, y0 + a.sin() * (6.0 + 10.0 * ph) * z, 0.0 + ph * 2.0,
                   ph < 0.5, false, 1.0 - ph);
        }
    }
}

fn splat(c: &mut Canvas, s: &Fx, p: f64, g: &G) {
    let (z, x0, y0, gy) = (s.size, g.cx, g.cy, g.bot);
    if p < 0.45 {
        let rr = 3.0 * z * ease(p / 0.15) * (1.0 - clamp((p - 0.15) / 0.3)) + 0.5;
        for (x, y, px, py) in Canvas::bx(x0, y0, rr * 1.3, rr * 1.3) {
            let a = py.atan2(px);
            if hypot(px, py) <= rr * (1.0 + 0.25 * (5.0 * a + c.r(&[1]) * TAU).sin()) {
                c.p(x, y, if hypot(px, py) < rr * 0.6 { 1.0 } else { 2.0 });
            }
        }
    }
    let stain = 1.0 - clamp((p - 0.6) / 0.4);
    for k in 0..((9.0 * s.intensity) as i64 + 3) {
        let (a, sp) = (-PI / 2.0 + (c.r(&[k]) - 0.5) * 2.6, (6.0 + 9.0 * c.r(&[k, 1])) * z);
        let (vx, vy) = (a.cos() * sp * 1.4, a.sin() * sp * 1.4);
        let (x, y) = (x0 + vx * p, y0 + vy * p + 26.0 * z * p * p);
        let sgn = |b: bool| if b { 1.0 } else { -1.0 };
        if y >= gy && vy + 52.0 * z * p > 0.0 {
            c.put(x, gy, 3.0, false, stain);
            c.put(x + sgn(vx > 0.0), gy, 4.0, false, stain);
        } else {
            c.p(x, y, 1.0);
            c.p(x - sgn(vx > 0.0), y - sgn(vy + 52.0 * z * p > 0.0), 2.0);
        }
    }
}

fn heal(c: &mut Canvas, s: &Fx, p: f64, g: &G) {
    let (l, r, top, bot) = (g.l, g.r, g.top, g.bot);
    for k in 0..((8.0 * s.intensity) as i64 + 3) {
        let t0 = c.r(&[k, 1]) * 0.45;
        let q = (p - t0) / 0.55;
        if !(0.0 <= q && q < 1.0) {
            continue;
        }
        let (x, y) = (l - 3.0 + c.r(&[k]) * (r - l + 6.0), bot - 2.0 - q * (bot - top + 6.0));
        let (f, back) = (1.0 - clamp((q - 0.6) / 0.4), k % 2 == 0);
        if k % 3 == 0 {
            let arm = if q < 0.6 { 2 } else { 1 };
            c.put(x, y, 0.0, back, f);
            for j in 1..=arm {
                let j = j as f64;
                for (dx, dy) in [(j, 0.0), (-j, 0.0), (0.0, j), (0.0, -j)] {
                    c.put(x + dx, y + dy, 1.0, back, f);
                }
            }
        } else {
            c.mote("star", x, y, 0.0, (TAU * (q * 2.0 + c.r(&[k, 2]))).sin() > 0.0, back, f);
        }
    }
    if p < 0.7 {
        let rx = (r - l) / 2.0 + 3.0 + 2.0 * p;
        c.ring(g.cx, bot, rx, rx * 0.35, 2.0, Some(3.0), 1.0 - clamp((p - 0.4) / 0.3));
    }
    if g.real {
        for &(x, y) in &g.ring1 {
            c.put(x as f64, y as f64, 1.0, true, 0.6 * clamp((p / 0.2).min((0.8 - p) / 0.2)));
        }
    }
}

fn buff(c: &mut Canvas, s: &Fx, p: f64, g: &G) {
    let (l, r, top, bot, x0) = (g.l, g.r, g.top, g.bot, g.cx);
    let hw = (r - l) / 2.0 + 3.0;
    if p < 0.75 {
        let q = clamp(p / 0.6);
        let yr = bot - (bot - top + 2.0) * (q * q * (3.0 - 2.0 * q));
        let f = 1.0 - clamp((p - 0.6) / 0.15);
        for j in 0..3 {
            let steps = (TAU * hw * 1.5) as i64;
            for k in 0..steps {
                let a = TAU * k as f64 / steps as f64;
                if j != 0 && a.sin() < 0.0 {
                    continue;
                }
                let idx = (if a.sin() > 0.5 { 0.0 } else if a.sin() > 0.0 { 1.0 } else { 2.0 }) + j as f64;
                c.put(x0 + a.cos() * hw, yr + a.sin() * 2.0 + j as f64 * 2.0, idx, a.sin() < 0.0, f * [1.0, 0.5, 0.25][j]);
            }
        }
    }
    for k in 0..((4.0 * s.intensity) as i64 + 2) {
        let t0 = 0.15 + c.r(&[k, 1]) * 0.4;
        let q = (p - t0) / 0.45;
        if 0.0 <= q && q < 1.0 {
            let (x, y) = (x0 + (c.r(&[k]) - 0.5) * (hw * 2.0 + 4.0), bot - 4.0 - q * (bot - top));
            let f = 1.0 - clamp((q - 0.7) / 0.3);
            for j in 0..3 {
                let jf = j as f64;
                c.put(x - jf, y + jf, jf, false, f);
                c.put(x + jf, y + jf, jf, false, f);
            }
        }
    }
}

fn debuff(c: &mut Canvas, s: &Fx, p: f64, g: &G) {
    let (l, r, top, bot, x0) = (g.l, g.r, g.top, g.bot, g.cx);
    let names = ["eye", "skull", "hex"];
    for k in 0..((3.0 * s.intensity) as i64 + 2) {
        let t0 = c.r(&[k, 1]) * 0.35;
        let q = (p - t0) / 0.6;
        if 0.0 <= q && q < 1.0 {
            let (x, y) = (x0 - 2.0 + (c.r(&[k]) - 0.5) * (r - l + 10.0), top - 8.0 + q * (bot - top) * 0.6);
            glyph(c, names[(k % 3) as usize], x, y, 1.0, 1.0f64.min(q * 4.0).min(1.0 - clamp((q - 0.6) / 0.4)));
        }
    }
    for k in 0..((4.0 * s.intensity) as i64 + 2) {
        let t0 = 0.1 + c.r(&[k, 3]) * 0.4;
        let q = (p - t0) / 0.45;
        if 0.0 <= q && q < 1.0 {
            let x = x0 + (if k % 2 != 0 { l - x0 - 3.0 } else { r - x0 + 3.0 }) + (c.r(&[k, 4]) - 0.5) * 2.0;
            let y = top + q * (bot - top);
            for j in 0..3 {
                let jf = j as f64;
                c.put(x - jf, y - jf, 2.0 + jf * 0.5, false, 1.0 - q);
                c.put(x + jf, y - jf, 2.0 + jf * 0.5, false, 1.0 - q);
            }
        }
    }
    if g.real {
        for &(x, y) in &g.ring1 {
            c.put(x as f64, y as f64, 3.0, true, 0.5 * clamp(((p - 0.2) / 0.1).min((0.8 - p) / 0.1)));
        }
    }
}

fn chains(c: &mut Canvas, _s: &Fx, p: f64, g: &G) {
    let (l, r, top, bot, x0) = (g.l, g.r, g.top, g.bot, g.cx);
    let hw = (r - l) / 2.0 + 3.0;
    let m = ifloordiv(8.max((TAU * hw / 4.2) as i64), 2) * 2;
    let wrap = ease(p / 0.35);
    let fall = clamp((p - 0.72) / 0.28);
    let glint = if 0.35 < p && p < 0.72 { (clamp((p - 0.35) / 0.37) * m as f64) as i64 } else { -1 };
    const FACE: [(f64, f64, f64); 8] = [(-1., -1., 1.), (0., -1., 1.), (-2., 0., 2.), (1., 0., 2.), (-1., 1., 3.), (0., 1., 3.),
                                        (-1., 0., 4.), (0., 0., 4.)];
    const EDGE: [(f64, f64, f64); 3] = [(-1., 0., 1.), (0., 0., 1.), (1., 0., 1.)];
    for j in 0..2i64 {
        let (yc, tilt) = (top + (bot - top) * (0.42 + 0.22 * j as f64), if j == 0 { 0.18 } else { -0.18 });
        for i in 0..m {
            if i as f64 / m as f64 >= wrap {
                break;
            }
            let a = TAU * i as f64 / m as f64 + j as f64;
            let x = x0 + a.cos() * hw;
            let y = yc + a.sin() * 2.5 + tilt * (x - x0) + 30.0 * fall * fall * (0.5 + c.r(&[i, j]));
            let (back, f) = (a.sin() < 0.0, 1.0 - fall);
            let hot = i == glint;
            let px: &[(f64, f64, f64)] = if i % 2 == 0 { &FACE } else { &EDGE };
            for &(ddx, ddy, idx) in px {
                c.put(x + ddx, y + ddy, if hot && idx < 3.0 { 0.0 } else { idx }, back, f);
            }
            if !back {
                for &(ddx, ddy, _) in px {
                    for (ox, oy) in [(1.0, 0.0), (-1.0, 0.0), (0.0, 1.0), (0.0, -1.0)] {
                        c.put(x + ddx + ox, y + ddy + oy, 4.0, false, f);
                    }
                }
            }
        }
    }
}

/// (rx, ry, openness) of the portal at progress p: opens, holds, closes.
fn portal_shape(p: f64, r: f64) -> (f64, f64, f64) {
    let op = if p < 0.75 { ease(p / 0.25) } else { 1.0 - ease((p - 0.75) / 0.25) };
    (r * 0.55 * (0.6 + 0.4 * op), r * op, op)
}

fn portal(c: &mut Canvas, s: &Fx, p: f64, g: &G) {
    let (z, x0, y0) = (s.size, g.px, g.py);
    let r = g.pr;
    let (rx, ry, op) = portal_shape(p, r);
    if ry >= 1.0 {
        for (x, y, px, py) in Canvas::bx(x0, y0, rx, ry) {
            let e = hypot(px / rx, py / ry);
            if e > 1.0 {
                continue;
            }
            let a = (py / ry).atan2(px / rx);
            if e > 0.82 {
                c.p(x, y, if adiff(a, -2.2) < 0.5 { 0.0 } else { 1.0 });
            } else {
                let arm = (3.0 * a + e * 7.0 - TAU * p * 3.0).sin();
                c.p(x, y, if e < 0.15 { 1.0 } else if arm > 0.2 { 2.0 } else if e > 0.45 { 3.0 } else { 4.0 });
            }
        }
    }
    let k_n = (8.0 * s.intensity) as i64 + 3;
    for k in 0..k_n {
        let ph = pymod(p * 2.0 + k as f64 / k_n as f64, 1.0);
        let (rad, a) = ((1.0 - ph) * r * 1.6, TAU * c.r(&[k]) + ph * 3.0);
        c.put(x0 + a.cos() * rad * 0.6, y0 + a.sin() * rad, 1.0, false, op);
    }
    if 0.82 < p && p < 0.95 {
        let rs: Vec<(f64, f64)> = (0..4).map(|k| (TAU * k as f64 / 4.0, 6.0 * z)).collect();
        rays(c, x0, y0, &rs, 1.0, 0.0, 0.0);
    }
}

fn teleport(c: &mut Canvas, s: &Fx, p: f64, g: &G) {
    let (l, r, top, bot, x0) = (g.l, g.r, g.top, g.bot, g.cx);
    let vis = (PI * clamp((p - 0.1) / 0.8)).sin();
    let wc = 6.0 * s.size * vis;
    if wc >= 0.5 {
        for y in ((top - 8.0).floor() as i64)..(bot.ceil() as i64 + 2) {
            for x in ((x0 - wc).floor() as i64)..=((x0 + wc).ceil() as i64) {
                let e = (x as f64 + 0.5 - x0).abs() / wc;
                if e <= 1.0 {
                    let streak = (y + (p * 48.0) as i64 + (c.r(&[x]) * 8.0) as i64).rem_euclid(6) < 2;
                    let i = (if e < 0.3 { 0.0 } else if e < 0.65 { 1.0 } else { 2.0 }) + b2f(streak);
                    c.put(x as f64, y as f64, i, false, if e < 0.3 { 1.0 } else { 0.5 });
                }
            }
        }
    }
    c.ring(x0, bot, (r - l) / 2.0 + 4.0, ((r - l) / 2.0 + 4.0) * 0.35, 1.0, Some(2.0), vis);
    let k_n = (6.0 * s.intensity) as i64 + 2;
    for k in 0..k_n {
        let ph = pymod(p * 2.0 + k as f64 / k_n as f64, 1.0);
        c.mote(s.style.0, l - 2.0 + c.r(&[k]) * (r - l + 4.0), bot - ph * (bot - top + 10.0), 1.0 + ph * 2.0, ph < 0.4, false,
               vis * (1.0 - ph));
    }
}

fn sleep(c: &mut Canvas, _s: &Fx, p: f64, g: &G) {
    for k in 0..3 {
        let ph = pymod(p + k as f64 / 3.0, 1.0);
        glyph(c, if ph < 0.45 { "z4" } else { "z5" }, g.cx + 2.0 + ph * 7.0, g.top - 6.0 - ph * 13.0, 1.0,
              1.0 - clamp((ph - 0.7) / 0.3));
    }
}

fn stun(c: &mut Canvas, s: &Fx, p: f64, g: &G) {
    let (z, x0, y0) = (s.size, g.cx, g.top - 3.0);
    for k in 0..3 {
        let a = TAU * (p + k as f64 / 3.0);
        let front = a.sin() > 0.0;
        let (x, y) = (x0 + a.cos() * 7.0 * z, y0 + a.sin() * 2.5);
        c.mote("star", x, y, if front { 0.0 } else { 2.0 }, true, false, 1.0);
        if front {
            for (dx, dy) in [(2.0, 0.0), (-2.0, 0.0), (0.0, 2.0), (0.0, -2.0)] {
                c.p(x + dx, y + dy, 2.0);
            }
        }
    }
}

fn bubbles(c: &mut Canvas, s: &Fx, p: f64, g: &G) {
    let k_n = (4.0 * s.intensity) as i64 + 1;
    for k in 0..k_n {
        let ph = pymod(p + k as f64 / k_n as f64, 1.0);
        let x = g.cx + (c.r(&[k]) - 0.5) * 10.0 + (TAU * (ph + c.r(&[k, 1]))).sin() * 1.5;
        let y = g.top + 2.0 - ph * 12.0;
        if ph > 0.85 {
            for (dx, dy) in [(-2.0, -2.0), (2.0, -2.0), (-2.0, 2.0), (2.0, 2.0)] {
                c.p(x + dx, y + dy, 2.0);
            }
        } else if ph < 0.45 {
            c.mote("bubble", x, y, 1.0, true, false, 1.0);
        } else {
            c.ring(x, y, 2.0, 2.0, 1.0, None, 1.0);
            c.p(x - 1.0, y - 1.0, 0.0);
        }
    }
}

fn draw(kind: &str, c: &mut Canvas, s: &Fx, p: f64, g: &G) {
    match kind {
        "bolt" => bolt(c, s, p, g),
        "orb" => orb(c, s, p, g),
        "arrow" => arrow(c, s, p, g),
        "beam" => beam(c, s, p, g),
        "arc" => arc(c, s, p, g),
        "explosion" => explosion(c, s, p, g),
        "nova" => nova(c, s, p, g),
        "shockwave" => shockwave(c, s, p, g),
        "circle" => circle(c, s, p, g),
        "rain" => rain(c, s, p, g),
        "pillar" => pillar(c, s, p, g),
        "glow" => glow(c, s, p, g),
        "flames" => flames(c, s, p, g),
        "sparks" => sparks(c, s, p, g),
        "shield" => shield(c, s, p, g),
        "smoke" => smoke(c, s, p, g),
        "slash" => slash(c, s, p, g),
        "impact" => impact(c, s, p, g.cx, g.cy),
        "crit" => crit(c, s, p, g),
        "splat" => splat(c, s, p, g),
        "heal" => heal(c, s, p, g),
        "buff" => buff(c, s, p, g),
        "debuff" => debuff(c, s, p, g),
        "chains" => chains(c, s, p, g),
        "portal" => portal(c, s, p, g),
        "teleport" => teleport(c, s, p, g),
        "sleep" => sleep(c, s, p, g),
        "stun" => stun(c, s, p, g),
        _ => bubbles(c, s, p, g),
    }
}

// ---------------------------------------------------------------- frames

/// Frame number -> 0..1 through the effect (loops wrap; play-once effects hold their last frame).
pub fn progress(s: &Fx, t: i64) -> f64 {
    let n = s.frames;
    if s.looped { t.rem_euclid(n) as f64 / n as f64 } else { t.min(n - 1) as f64 / n as f64 }
}

/// A stand-in body (64 px LPC proportions) for effects drawn without a character.
fn capsule(n: i32) -> Mask {
    let (cx, cy) = (n as f64 / 2.0, n as f64 / 2.0);
    let mut m = Mask::new();
    for y in 0..n {
        for x in 0..n {
            if hypot(x as f64 + 0.5 - cx, y as f64 + 0.5 - (cy - 14.0)) <= 5.0 {
                m.insert((x, y));
            }
        }
    }
    for y in ((cy - 9.0) as i32)..((cy + 22.0) as i32) {
        for x in ((cx - 7.0) as i32)..((cx + 7.0) as i32) {
            m.insert((x, y));
        }
    }
    m
}

pub fn mask_of(img: &Grid) -> Mask {
    let mut m = Mask::new();
    for y in 0..img.h {
        for x in 0..img.w {
            if img.get(x, y)[3] != 0 {
                m.insert((x as i32, y as i32));
            }
        }
    }
    m
}

/// The body without thin protrusions: a 5 x 5 opening of the mask, then its largest 8-connected piece. Falls back to
/// the whole mask if that would lose most of it.
pub fn body_of(mask: &Mask) -> Mask {
    let mut core: Mask = mask.clone();
    for (dx, dy) in [(1, 0), (0, 1)] {
        core = core.iter().copied().filter(|&(x, y)| [-2, -1, 1, 2].iter().all(|k| core.contains(&(x + dx * k, y + dy * k)))).collect();
    }
    for (dx, dy) in [(1, 0), (0, 1)] {
        core = core.iter().flat_map(|&(x, y)| (-2..3).map(move |k| (x + dx * k, y + dy * k))).collect();
    }
    core.retain(|q| mask.contains(q));
    let (mut best, mut seen): (Mask, Mask) = (Mask::new(), Mask::new());
    for &q in &core {
        if seen.contains(&q) {
            continue;
        }
        let (mut piece, mut stack) = (Mask::from([q]), vec![q]);
        seen.insert(q);
        while let Some((x, y)) = stack.pop() {
            for i in -1..=1 {
                for j in -1..=1 {
                    let nb = (x + i, y + j);
                    if core.contains(&nb) && !seen.contains(&nb) {
                        seen.insert(nb);
                        piece.insert(nb);
                        stack.push(nb);
                    }
                }
            }
        }
        if piece.len() > best.len() {
            best = piece;
        }
    }
    if best.len() as f64 > mask.len() as f64 * 0.4 { best } else { mask.clone() }
}

fn dirv(direction: &str) -> (f64, f64) {
    match direction { "left" => (-1.0, 0.0), "down" => (0.0, 1.0), "up" => (0.0, -1.0), _ => (1.0, 0.0) }
}

/// (ox, oy, hx, hy) of an effect drawn alone: cast from the frame's edge, a missile's head 14% of it past the centre.
fn alone(nf: f64, dx: f64, dy: f64) -> (f64, f64, f64, f64) {
    let (ox, oy) = if dx > 0.0 { (3.0, nf / 2.0) } else if dx < 0.0 { (nf - 4.0, nf / 2.0) }
                   else { (nf / 2.0, if dy > 0.0 { 3.0 } else { nf - 4.0 }) };
    (ox, oy, nf / 2.0 + dx * nf * 0.14, nf / 2.0 + dy * nf * 0.14)
}

/// Where a projectile meets its caster in frame(s, t, size, direction): a beam / arc starts there, a bolt / orb / arrow
/// flies with its head there. None for other kinds. A caller with a hand to cast from puts this point on it.
pub fn launch(s: &Fx, size: usize, direction: &str) -> Option<(f64, f64)> {
    if s.group != "projectile" {
        return None;
    }
    let (dx, dy) = dirv(direction);
    let (ox, oy, hx, hy) = alone(size as f64, dx, dy);
    Some(if s.kind == "beam" || s.kind == "arc" { (ox, oy) } else { (hx, hy) })
}

#[allow(clippy::too_many_arguments)]
fn render<'a>(s: &Fx, t: i64, n: i32, mask: &'a Mask, real: bool, direction: &str, target: Option<(f64, f64)>,
              full: &'a Mask, summon_h: i64) -> (Canvas, G<'a>) {
    let p = progress(s, t);
    let l = mask.iter().map(|q| q.0).min().unwrap() as f64;
    let r = mask.iter().map(|q| q.0).max().unwrap() as f64;
    let top = mask.iter().map(|q| q.1).min().unwrap() as f64;
    let bot = mask.iter().map(|q| q.1).max().unwrap() as f64;
    let target = target.filter(|t| t.0 != 0.0 || t.1 != 0.0);
    let mut direction = direction;
    if let (Some((tx, ty)), true) = (target, real) {
        direction = if tx.abs() >= ty.abs() { if tx > 0.0 { "right" } else { "left" } } else if ty > 0.0 { "down" } else { "up" };
    }
    let (dx, dy) = dirv(direction);
    let cx = (l + r + 1.0) / 2.0;
    let cy = top + (bot - top) * 0.45;
    let pr = (11.0 * s.size).max(summon_h as f64 * 0.55 + 2.0);
    let nf = n as f64;
    let mut g = G { mask, full, real, l, r, top, bot, cx, cy, dx, dy, pr, ox: 0.0, oy: 0.0, hx: 0.0, hy: 0.0, px: 0.0, py: 0.0,
                    tgt: None, dist: HashMap::new(), ring1: vec![], ring2: vec![] };
    if real {
        g.ox = if dx > 0.0 { r + 2.0 } else if dx < 0.0 { l - 2.0 } else { cx + 3.0 };
        g.oy = if dx != 0.0 { cy - 2.0 } else if dy < 0.0 { top + 4.0 } else { cy + 2.0 };
        let travel = 6.0 + 44.0 * p;
        g.hx = g.ox + dx * travel;
        g.hy = g.oy + dy * travel;
        g.px = cx + (if dx >= 0.0 { 1.0 } else { -1.0 }) * ((r - l) / 2.0 + pr * 0.55 + 4.0);
        g.py = bot - pr;
    } else {
        (g.ox, g.oy, g.hx, g.hy) = alone(nf, dx, dy);
        g.px = nf / 2.0;
        g.py = nf / 2.0;
        if s.group == "status" {
            g.top = top.max(nf * 0.42);
        }
    }
    if let Some((t0, t1)) = target {
        let (ex, ey);
        if real {
            ex = cx + t0;
            ey = cy + t1;
        } else {
            let d = hypot(t0, t1);
            let (ux, uy) = (t0 / d, t1 / d);
            g.ox = nf / 2.0 - ux * nf * 0.38;
            g.oy = nf / 2.0 - uy * nf * 0.38;
            ex = nf / 2.0 + ux * nf * 0.38;
            ey = nf / 2.0 + uy * nf * 0.38;
        }
        let ln = 1.0f64.max(hypot(ex - g.ox, ey - g.oy));
        g.tgt = Some((ex, ey, ln));
        g.dx = (ex - g.ox) / ln;
        g.dy = (ey - g.oy) / ln;
    }
    if s.group == "aura" || s.group == "support" {
        g.dist = dist(mask, 4);
        g.ring1 = g.dist.iter().filter(|e| *e.1 == 1).map(|e| *e.0).collect();
        g.ring1.sort();
        g.ring2 = g.dist.iter().filter(|e| *e.1 == 2).map(|e| *e.0).collect();
        g.ring2.sort();
    }
    let mut c = Canvas::new(n, s.seed);
    let kind = s.kind.as_str();
    match g.tgt {
        Some((tx, ty, _)) if ["bolt", "orb", "arrow"].contains(&kind) => {
            if p < 0.75 {
                let q = p / 0.75;
                g.hx = g.ox + (tx - g.ox) * q;
                g.hy = g.oy + (ty - g.oy) * q;
                draw(kind, &mut c, s, p, &g);
            } else {
                impact(&mut c, &Fx { size: s.size * 0.8, ..s.clone() }, (p - 0.75) / 0.25, tx, ty);
            }
        }
        _ => draw(kind, &mut c, s, p, &g),
    }
    (c, g)
}

fn put_px(out: &mut Grid, x: usize, y: usize, px: Px) {
    let d = out.get(x, y);
    if px[3] == 255 || d[3] == 0 {
        out.set(x, y, px);
    } else {
        let mut d = d;
        lpc::over_px(&mut d, &px);
        out.set(x, y, d);
    }
}

/// (drawn under the effect's front layer, drawn over it): the summoned figure stepping out of the portal.
fn summoned(s: &Fx, p: f64, img: &Grid, g: &G, n: i32) -> HashMap<P, Px> {
    let sm = mask_of(img);
    let mut layer = HashMap::new();
    if sm.is_empty() || p < 0.3 {
        return layer;
    }
    let xmin = sm.iter().map(|q| q.0).min().unwrap() as f64;
    let xmax = sm.iter().map(|q| q.0).max().unwrap() as f64;
    let ymax = sm.iter().map(|q| q.1).max().unwrap() as f64;
    let r = g.pr;
    let (ox, oy) = (pyround(g.px - (xmin + xmax + 1.0) / 2.0) as i32, pyround(g.py + r - 1.0 - ymax) as i32);
    let (rx, ry, _) = portal_shape(p, r);
    let q = clamp((p - 0.3) / 0.45);
    for &(x, y) in &sm {
        let (xx, yy) = (x + ox, y + oy);
        if !(0 <= xx && xx < n && 0 <= yy && yy < n) {
            continue;
        }
        let mut px = img.get(x as usize, y as usize);
        if p < 0.75 {
            if ry < 1.0 || hypot((xx as f64 + 0.5 - g.px) / rx, (yy as f64 + 0.5 - g.py) / ry) > 0.82 {
                continue;
            }
            if BAYER[((yy & 3) * 4 + (xx & 3)) as usize] as f64 >= q * 16.0 {
                let rim = [(1, 0), (-1, 0), (0, 1), (0, -1)].iter().any(|(i, j)| !sm.contains(&(x + i, y + j)));
                let c = s.ramp[if rim { 1 } else { 4 }];
                px = [c[0], c[1], c[2], 255];
            }
        }
        layer.insert((xx, yy), px);
    }
    layer
}

/// Paint only the touched pixels: behind-layer under the body, then the body's own pixels stay, then front.
fn compose(s: &Fx, c: &Canvas, body: Option<Grid>, n: usize, top: &HashMap<P, Px>) -> Grid {
    let ramp = s.ramp;
    let mut out = body.unwrap_or_else(|| Grid::new(n, n));
    for (&(x, y), &i) in &c.u {
        let (x, y) = (x as usize, y as usize);
        let cur = out.get(x, y);
        if cur[3] < 255 {
            let mut col = [ramp[i][0], ramp[i][1], ramp[i][2], 255];
            if cur[3] != 0 {
                lpc::over_px(&mut col, &cur);
            }
            out.set(x, y, col);
        }
    }
    for (&(x, y), &i) in &c.o {
        out.set(x as usize, y as usize, [ramp[i][0], ramp[i][1], ramp[i][2], 255]);
    }
    for (&(x, y), &px) in top {
        put_px(&mut out, x as usize, y as usize, px);
    }
    out
}

fn height(img: &Grid) -> i64 {
    let ys: Vec<usize> = (0..img.h).filter(|&y| (0..img.w).any(|x| img.get(x, y)[3] != 0)).collect();
    if ys.is_empty() { 0 } else { (ys[ys.len() - 1] - ys[0] + 1) as i64 }
}

/// Frame t of the effect alone (auras hug a stand-in 64 px body centred in the canvas).
pub fn frame(s: &Fx, t: i64, size: usize, direction: &str, target: Option<(f64, f64)>, summon: Option<&Grid>) -> Grid {
    let sh = match summon { Some(im) if s.kind == "portal" => height(im), _ => 0 };
    let cap = capsule(size as i32);
    let (c, g) = render(s, t, size as i32, &cap, false, direction, target, &cap, sh);
    let top = if sh != 0 { summoned(s, progress(s, t), summon.unwrap(), &g, size as i32) } else { HashMap::new() };
    compose(s, &c, None, size, &top)
}

/// Frame t of the effect on a composed character frame (any square size): behind-layer, the character (dissolved for
/// teleport), front-layer. body_mask: the body without held weapons (empty / None = body_of(the sprite's mask)).
#[allow(clippy::too_many_arguments)]
pub fn on_character(s: &Fx, char_img: &Grid, t: i64, direction: &str, body_mask: Option<&Mask>,
                    target: Option<(f64, f64)>, summon: Option<&Grid>) -> Grid {
    let n = char_img.w;
    let full = mask_of(char_img);
    if full.is_empty() {
        return frame(s, t, n, direction, target, summon);
    }
    let bm = match body_mask {
        None => body_of(&full),
        Some(m) if m.is_empty() => full.clone(),
        Some(m) => m.clone(),
    };
    let sh = match summon { Some(im) if s.kind == "portal" => height(im), _ => 0 };
    let (c, g) = render(s, t, n as i32, &bm, true, direction, target, &full, sh);
    let p = progress(s, t);
    let mut body = Grid { w: n, h: n, px: char_img.px.clone() };
    if s.kind == "teleport" {
        let vis = if p < 0.5 { 1.0 - clamp((p - 0.05) / 0.35) } else { clamp((p - 0.6) / 0.35) };
        for &(x, y) in &full {
            let b = BAYER[((y & 3) * 4 + (x & 3)) as usize] as f64;
            if b >= vis * 16.0 {
                let r = s.ramp[1];
                body.set(x as usize, y as usize, if b < vis * 16.0 + 2.0 && vis > 0.0 { [r[0], r[1], r[2], 255] } else { [0; 4] });
            }
        }
    }
    let top = if sh != 0 { summoned(s, p, summon.unwrap(), &g, n as i32) } else { HashMap::new() };
    compose(s, &c, Some(body), n, &top)
}
