//! Twin of spritegen/weapon.py: words -> weapon spec -> pixels on any LPC animation frame (pixel-identical).
use crate::lpc;
use crate::util::*;
use regex::Regex;
use serde_json::Value;
use std::collections::{BTreeSet, HashMap, HashSet};
use std::sync::OnceLock;

// ---------------------------------------------------------------- materials

pub const NAMED: [(&str, &str); 29] = [
    ("obsidian", "#3a3350"), ("jade", "#4fae7a"), ("crystal", "#9fe3f2"), ("bone", "#e2d9c0"), ("ruby", "#c22b3a"),
    ("sapphire", "#2f5fd0"), ("emerald", "#2fa85a"), ("amethyst", "#8a4fc8"), ("blackiron", "#3c3c46"), ("rose", "#e58aa5"),
    ("leather", "#7a4a2a"), ("red", "#c8322e"), ("blue", "#3a6fd8"), ("green", "#3f9a48"), ("black", "#33303a"),
    ("white", "#eeeeee"), ("purple", "#8048c0"), ("yellow", "#e6c832"), ("orange", "#e07a28"), ("pink", "#e878b0"),
    ("cyan", "#40c8d8"), ("brown", "#7a5230"), ("grey", "#8a8a92"), ("gray", "#8a8a92"), ("crimson", "#a81830"),
    ("golden", "gold"), ("wooden", "wood.oak"), ("", ""), ("", ""),
];

pub fn named(k: &str) -> Option<&'static str> {
    NAMED.iter().find(|(n, _)| !n.is_empty() && *n == k).map(|(_, v)| *v)
}
pub fn named_keys() -> impl Iterator<Item = &'static str> {
    NAMED.iter().filter(|(n, _)| !n.is_empty()).map(|(n, _)| *n)
}

/// A 6-colour ramp, dark -> light: an LPC ramp ("steel", "gold", "wood.oak", "cloth.red") or any "#rrggbb".
pub fn ramp(key: &str) -> Vec<Rgb> {
    static CACHE: OnceLock<std::sync::Mutex<HashMap<String, Vec<Rgb>>>> = OnceLock::new();
    let c = CACHE.get_or_init(Default::default);
    if let Some(r) = c.lock().unwrap().get(key) {
        return r.clone();
    }
    let r = ramp_uncached(key);
    c.lock().unwrap().insert(key.to_string(), r.clone());
    r
}

fn ramp_uncached(key0: &str) -> Vec<Rgb> {
    let key = named(key0).unwrap_or(key0);
    if key.starts_with('#') {
        let c = hex_rgb(key);
        let (r, g, b) = (c[0] as f64 / 255.0, c[1] as f64 / 255.0, c[2] as f64 / 255.0);
        let (h, s, v) = rgb_to_hsv(r, g, b);
        let mut out = vec![];
        for (k, sat) in [(0.22, 1.15), (0.45, 1.1), (0.68, 1.0), (0.85, 0.95), (1.0, 0.8), (1.18, 0.35)] {
            let (r, g, b) = hsv_to_rgb(h, (s * sat).min(1.0), (v * k).min(1.0));
            out.push([pyround(r * 255.0) as u8, pyround(g * 255.0) as u8, pyround(b * 255.0) as u8]);
        }
        return out;
    }
    let first = key.split('.').next().unwrap_or("");
    let mut mats: Vec<&str> = vec![];
    if key.contains('.') {
        mats.push(first);
    }
    mats.extend(["metal", "wood", "cloth"]);
    for mat in mats {
        let k = if key.contains('.') && first == mat { key.splitn(2, '.').nth(1).unwrap() } else { key };
        if let Some(got) = lpc::ramp(mat, k) {
            return got;
        }
    }
    ramp("#8a8a92")
}

// ---------------------------------------------------------------- shapes (weapon space)

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum K {
    Seg,
    Disc,
    Arc,
    Line,
}

#[derive(Clone, Debug)]
pub struct Shape {
    pub k: K,
    pub u0: f64, pub u1: f64, pub w0: f64, pub w1: f64, pub c0: f64, pub c1: f64,
    pub u: f64, pub v: f64, pub r: f64, pub r0: f64, pub r1: f64, pub a0: f64, pub a1: f64,
    pub v0: f64, pub v1: f64, pub w: f64,
    pub mat: String,
    pub fx: bool,
    pub ol: usize,
    pub grip: bool,
    pub saw: bool,
    pub fuller: bool,
}

fn blank(k: K, mat: &str) -> Shape {
    Shape { k, u0: 0., u1: 0., w0: 0., w1: 0., c0: 0., c1: 0., u: 0., v: 0., r: 0., r0: 0., r1: 0., a0: 0., a1: 0.,
            v0: 0., v1: 0., w: 0., mat: mat.into(), fx: false, ol: 0, grip: false, saw: false, fuller: false }
}

pub fn seg(u0: f64, u1: f64, w0: f64, w1: f64, mat: &str) -> Shape {
    Shape { u0, u1, w0, w1, ..blank(K::Seg, mat) }
}
fn segc(u0: f64, u1: f64, w0: f64, w1: f64, mat: &str, c0: f64, c1: f64) -> Shape {
    Shape { c0, c1, ..seg(u0, u1, w0, w1, mat) }
}
pub fn disc(u: f64, v: f64, r: f64, mat: &str) -> Shape {
    Shape { u, v, r, ..blank(K::Disc, mat) }
}
pub fn arc(u: f64, v: f64, r0: f64, r1: f64, a0: f64, a1: f64, mat: &str) -> Shape {
    Shape { u, v, r0, r1, a0, a1, ..blank(K::Arc, mat) }
}
pub fn line(u0: f64, v0: f64, u1: f64, v1: f64, w: f64, mat: &str) -> Shape {
    Shape { u0, v0, u1, v1, w, ..blank(K::Line, mat) }
}
trait Fx {
    fn fx(self) -> Self;
    fn ol(self, o: usize) -> Self;
}
impl Fx for Shape {
    fn fx(mut self) -> Self {
        self.fx = true;
        self
    }
    fn ol(mut self, o: usize) -> Self {
        self.ol = o;
        self
    }
}

/// Shade 0..1 when (u, v) is inside the shape, else None.
pub fn hit(sh: &Shape, u: f64, v: f64, thin: f64) -> Option<f64> {
    match sh.k {
        K::Seg => {
            if !(sh.u0 <= u && u <= sh.u1) {
                return None;
            }
            let f = (u - sh.u0) / (sh.u1 - sh.u0).max(1e-6);
            let mut hw = (sh.w0 + (sh.w1 - sh.w0) * f).max(thin);
            if sh.saw && (u as i64) % 2 != 0 {
                hw *= 0.7;
            }
            let d = v - (sh.c0 + (sh.c1 - sh.c0) * f);
            if d.abs() > hw {
                return None;
            }
            let t = (d + hw) / (2.0 * hw);
            if thin < 0.3 {
                if sh.grip {
                    return Some(if ((u * 1.7) as i64) % 2 != 0 { 0.15 } else { 0.7 });
                }
                if sh.fx && (sh.fuller || hw >= 0.9) && d.abs() < 0.16 * hw + 0.08 && f < 0.8 {
                    return Some(0.1);
                }
                if sh.fx && d > hw - 0.3 {
                    return Some(1.0);
                }
            }
            Some(t)
        }
        K::Line => {
            let (du, dv) = (sh.u1 - sh.u0, sh.v1 - sh.v0);
            let f = (((u - sh.u0) * du + (v - sh.v0) * dv) / (du * du + dv * dv).max(1e-6)).min(1.0).max(0.0);
            if hypot(u - sh.u0 - f * du, v - sh.v0 - f * dv) <= sh.w.max(thin) { Some(0.5) } else { None }
        }
        K::Disc => {
            let (du, dv) = (u - sh.u, v - sh.v);
            let d = hypot(du, dv);
            let r = sh.r.max(thin);
            if sh.r0 <= d && d <= r { Some((dv + r) / (2.0 * r)) } else { None }
        }
        K::Arc => {
            let (du, dv) = (u - sh.u, v - sh.v);
            let d = hypot(du, dv);
            if !(sh.r0 <= d && d <= sh.r1.max(sh.r0 + 2.0 * thin)) {
                return None;
            }
            let ang = pymod(degrees(dv.atan2(du)), 360.0);
            let (a0, a1) = (pymod(sh.a0, 360.0), pymod(sh.a1, 360.0));
            let inside = if a0 <= a1 { a0 <= ang && ang <= a1 } else { ang >= a0 || ang <= a1 };
            if inside { Some((d - sh.r0) / (sh.r1 - sh.r0).max(1e-6)) } else { None }
        }
    }
}

// ---------------------------------------------------------------- specs

#[derive(Clone, Debug)]
pub struct BowInfo {
    pub hh: f64,
    pub u: f64,
    pub string: String,
    pub wood: String,
    pub arrow: bool,
}

#[derive(Clone, Debug)]
pub struct ShieldInfo {
    pub shape: String,
    pub face: String,
    pub rim: String,
    pub emblem: String,
}

#[derive(Clone, Debug)]
pub struct FxSpec {
    pub kind: String,
    pub color: String,
}

#[derive(Clone, Debug, Default)]
pub struct Report {
    pub kind: String,
    pub understood: Vec<String>,
    pub ignored: Vec<String>,
}

#[derive(Clone, Debug)]
pub struct Spec {
    pub shapes: Vec<Shape>,
    pub curve: f64,
    pub length: f64,
    pub hold: f64,
    pub back: f64,
    pub set: String,
    pub bow: Option<BowInfo>,
    pub shield: Option<ShieldInfo>,
    pub kind: String,
    pub scale: f64,
    pub fx: Vec<FxSpec>,
    pub report: Report,
}

fn spec(shapes: Vec<Shape>, curve: f64, length: f64, hold: f64, back: f64, set: &str) -> Spec {
    Spec { shapes, curve, length, hold, back, set: set.into(), bow: None, shield: None, kind: String::new(), scale: 1.0,
           fx: vec![], report: Report::default() }
}

/// The material overrides parse() hands a preset (Python's **m).
#[derive(Clone, Debug, Default)]
pub struct M {
    pub map: Vec<(String, String)>,
    pub recurve: bool,
}
impl M {
    fn get<'a>(&'a self, k: &str, d: &'a str) -> &'a str {
        self.map.iter().rev().find(|(a, _)| a == k).map(|(_, v)| v.as_str()).unwrap_or(d)
    }
    fn set(&mut self, k: &str, v: &str) {
        self.map.retain(|(a, _)| a != k);
        self.map.push((k.into(), v.into()));
    }
}

#[allow(clippy::too_many_arguments)]
pub fn sword(length: f64, w0: f64, w1: f64, curve: f64, tip: &str, guard: &str, guard_w: f64, grip: f64, pommel: &str,
             m: &M, saw: bool, fuller: bool, edge: &str) -> Spec {
    let (blade, hilt, wrap) = (m.get("blade", "steel"), m.get("hilt", "brass"), m.get("wrap", "leather"));
    let tl = (length * 0.25).min(3.0);
    let mut shapes = vec![Shape { grip: true, ..seg(-grip, 0.0, 0.75, 0.75, wrap) }];
    match pommel {
        "round" => shapes.push(disc(-grip - 0.8, 0.0, 1.3, hilt)),
        "ring" => shapes.push(Shape { r0: 0.9, ..disc(-grip - 1.5, 0.0, 1.9, hilt) }),
        "spike" => shapes.push(seg(-grip - 2.5, -grip, 0.3, 0.9, hilt)),
        "hook" => shapes.push(arc(-grip - 0.2, 1.3, 0.7, 1.9, 150.0, 300.0, hilt)),
        _ => {}
    }
    match guard {
        "cross" => shapes.push(seg(-0.6, 0.6, guard_w, guard_w, hilt)),
        "disc" => shapes.push(seg(-0.5, 0.5, guard_w * 0.7, guard_w * 0.7, hilt)),
        "bow" => {
            shapes.push(seg(-0.6, 0.6, guard_w * 0.8, guard_w * 0.8, hilt));
            shapes.push(segc(-grip, 0.0, 0.4, 0.4, hilt, 2.2, 2.2));
        }
        "crescent" => shapes.push(arc(1.0, 0.0, guard_w - 0.9, guard_w, 100.0, 260.0, hilt)),
        _ => {}
    }
    let back = if edge == "single" { -w1 * 0.9 } else { 0.0 };
    shapes.push(Shape { saw, fuller, ..seg(0.0, length - tl, w0, w1, blade).fx().ol(1) });
    match tip {
        "point" => shapes.push(seg(length - tl, length, w1, 0.3, blade).fx().ol(1)),
        "clip" => shapes.push(segc(length - tl, length, w1, 0.3, blade, 0.0, -back + w1 * 0.6).fx().ol(1)),
        "round" => {
            shapes.push(seg(length - tl, length - w1, w1, w1, blade).fx().ol(1));
            shapes.push(disc(length - w1, 0.0, w1, blade).fx().ol(1));
        }
        _ => shapes.push(seg(length - tl, length, w1, w1, blade).fx().ol(1)),
    }
    spec(shapes, curve, length, 0.0, grip + 2.5, "hand")
}

pub fn hafted(shaft: f64, head: &str, size: f64, hold: f64, m: &M, butt: bool) -> Spec {
    let (wood, metal) = (m.get("wood", "wood.oak"), m.get("metal", "steel"));
    let top = shaft - hold;
    let mut sh = vec![seg(-hold, top, 0.7, 0.7, wood)];
    if butt {
        sh.push(disc(-hold, 0.0, 1.1, metal));
    }
    match head {
        "axe" => sh.push(arc(top - size * 0.5, 0.0, 0.0, size, 48.0, 132.0, metal).fx().ol(1)),
        "double-axe" => {
            sh.push(arc(top - size * 0.6, 0.0, 0.0, size, 40.0, 140.0, metal).fx().ol(1));
            sh.push(arc(top - size * 0.6, 0.0, 0.0, size, 220.0, 320.0, metal).fx().ol(1));
        }
        "mace" => sh.push(disc(top, 0.0, size * 0.6, metal).fx()),
        "morningstar" => {
            sh.push(disc(top, 0.0, size * 0.55, metal).fx());
            sh.push(seg(top - 0.4, top + 0.4, size * 0.95, size * 0.95, metal).fx());
            sh.push(seg(top - size * 0.95, top + size * 0.95, 0.4, 0.4, metal).fx());
        }
        "hammer" => sh.push(seg(top - size * 0.45, top + size * 0.45, size * 0.9, size * 0.9, metal).fx()),
        "spear" => {
            sh.push(seg(top - 1.5, top, 0.9, 0.9, metal));
            sh.push(Shape { fuller: true, ..seg(top, top + size * 0.4, 0.5, size * 0.42, metal).fx().ol(1) });
            sh.push(Shape { fuller: true, ..seg(top + size * 0.4, top + size * 1.6, size * 0.42, 0.25, metal).fx().ol(1) });
        }
        "trident" => {
            sh.push(seg(top - 1.5, top, 0.9, 0.9, metal));
            sh.push(seg(top, top + 1.2, size, size, metal).fx().ol(1));
            for c in [-size * 0.85, 0.0, size * 0.85] {
                sh.push(segc(top + 1.2, top + size * if c == 0.0 { 2.0 } else { 1.6 }, 0.45, 0.25, metal, c, c).fx().ol(1));
            }
        }
        "orb" => {
            sh.push(arc(top, 0.0, size * 0.45, size * 0.7, 150.0, 210.0, wood));
            sh.push(disc(top + size * 0.35, 0.0, size * 0.5, metal).fx());
        }
        "crook" => sh.push(arc(top, size * 0.6, size * 0.35, size * 0.7, 200.0, 90.0, wood)),
        "scythe" => {
            sh.push(seg(top - 1.5, top + 0.6, 0.95, 0.95, metal));
            sh.push(arc(top - size * 1.5, 0.6, size * 1.22, size * 1.62, 352.0, 84.0, metal).fx().ol(1));
        }
        "halberd" => {
            sh.push(arc(top - size * 0.7, 0.0, 0.0, size * 1.15, 50.0, 130.0, metal).fx().ol(1));
            sh.push(seg(top, top + size * 1.2, size * 0.22, 0.25, metal).fx().ol(1));
            sh.push(segc(top - size * 0.95, top - size * 0.45, 0.5, 0.5, metal, -1.6, -2.6).fx().ol(1));
        }
        "club" => {
            sh.push(seg(top - size * 1.5, top, 0.8, size * 0.42, wood).fx());
            sh.push(disc(top, 0.0, size * 0.42, wood).fx());
            for k in 0..3 {
                sh.push(disc(top - k as f64 * 1.7, if k % 2 != 0 { 0.9 } else { -0.9 }, 0.5, metal));
            }
        }
        "crystal" => {
            sh.push(seg(top - 0.8, top, 1.0, 1.0, "gold"));
            sh.push(seg(top, top + size * 0.5, 0.45, size * 0.5, metal).fx().ol(1));
            sh.push(seg(top + size * 0.5, top + size * 1.3, size * 0.5, 0.25, metal).fx().ol(1));
        }
        _ => {}
    }
    spec(sh, 0.0, top + size * 1.6, hold, hold + 1.5, if hold >= 10.0 { "pole" } else { "hand" })
}

pub fn bow(height: f64, belly: f64, m: &M) -> Spec {
    let (wood, string) = (m.get("wood", "wood.oak"), m.get("string", "bone"));
    let hh = height / 2.0;
    let r = (hh * hh + belly * belly) / (2.0 * belly);
    let th = degrees((hh / r).min(1.0).asin());
    let (front, back) = (belly / 2.0, -belly / 2.0);
    let mut sh = vec![arc(front - r, 0.0, r - 0.7, r + 0.7, -th, th, wood).fx(), seg(front - 1.2, front + 1.0, 1.6, 1.6, "leather")];
    if m.recurve {
        for sg in [-1.0, 1.0] {
            sh.push(line(back, sg * hh, back + 2.4, sg * (hh + 1.6), 0.7, wood).fx());
        }
    }
    let mut s = spec(sh, 0.0, hh + 3.0, 0.0, hh + 3.0, "bow");
    s.bow = Some(BowInfo { hh, u: back, string: string.into(), wood: wood.into(), arrow: true });
    s
}

pub fn crossbow(m: &M) -> Spec {
    let (wood, metal, string) = (m.get("wood", "wood.oak"), m.get("metal", "steel"), m.get("string", "bone"));
    let sh = vec![seg(-7.0, 6.0, 0.9, 0.9, wood), seg(-7.0, -4.0, 1.5, 1.0, wood),
                  arc(-3.0, 0.0, 8.3, 9.7, -42.0, 42.0, metal).fx().ol(1), seg(-1.0, 7.5, 0.35, 0.35, metal)];
    let mut s = spec(sh, 0.0, 10.0, 0.0, 10.0, "bow");
    s.bow = Some(BowInfo { hh: 6.0, u: 3.7, string: string.into(), wood: wood.into(), arrow: false });
    s
}

pub const SHIELDS: [(&str, (f64, f64)); 5] =
    [("round", (1.0, 1.0)), ("buckler", (0.62, 0.62)), ("kite", (1.0, 1.35)), ("heater", (1.0, 1.12)), ("tower", (1.1, 1.5))];
fn shield_dims(s: &str) -> (f64, f64) {
    SHIELDS.iter().find(|x| x.0 == s).map(|x| x.1).unwrap_or((1.0, 1.0))
}

pub fn shield(m: &M) -> Spec {
    let mut s = spec(vec![], 0.0, 13.0, 0.0, 13.0, "off");
    s.shield = Some(ShieldInfo { shape: m.get("shape", "round").into(), face: m.get("face", "wood.oak").into(),
                                 rim: m.get("rim", "steel").into(), emblem: m.get("emblem", "boss").into() });
    s
}

fn in_shield(shape: &str, nx: f64, ny: f64) -> bool {
    match shape {
        "round" | "buckler" => nx * nx + ny * ny <= 1.0,
        "tower" => nx.abs().max(ny.abs()) <= 1.0 && nx.abs() + ny.abs() <= 1.85,
        "heater" => -1.0 <= ny && ny <= 1.0 && nx.abs() <= if ny <= 0.0 { 1.0 } else { 1.0 - ny * ny },
        _ => {
            if ny <= -0.3 {
                nx * nx + ((ny + 0.3) / 0.7).powi(2) <= 1.0
            } else {
                ny <= 1.0 && nx.abs() <= 1.0 - (ny + 0.3) / 1.3
            }
        }
    }
}

/// A frame's anchor (anchors.json entry, plus the bow's per-frame pull / arrow).
#[derive(Clone, Debug, Default)]
pub struct An {
    pub x: f64,
    pub y: f64,
    pub a: f64,
    pub s: f64,
    pub b: bool,
    pub butt: bool,
    pub r: bool,
    pub w: Option<f64>,
    pub h: Option<f64>,
    pub pull: f64,
    pub arrow: bool,
}

fn an_of(v: &Value) -> Option<An> {
    if v.is_null() {
        return None;
    }
    let f = |k: &str| v.get(k).and_then(|x| x.as_f64());
    Some(An { x: f("x")?, y: f("y")?, a: f("a").unwrap_or(0.0), s: f("s").unwrap_or(1.0), b: v["b"].as_bool().unwrap_or(false),
              butt: v["o"].as_str() == Some("butt"), r: v.get("r").is_some_and(|r| !r.is_null()), w: f("w"), h: f("h"),
              pull: 0.0, arrow: false })
}

pub type Out = (PixMap, HashSet<(i32, i32)>, HashSet<(i32, i32)>);

fn shield_px(sp: &Spec, an: &An, size: i32) -> Out {
    let sh = sp.shield.as_ref().unwrap();
    let off = (size - 64).div_euclid(2);
    let (sx, sy) = shield_dims(&sh.shape);
    let k = sp.scale * an.s;
    let (bw, bh) = (an.w.unwrap_or(20.0) / 2.0 * k, an.h.unwrap_or(24.0) / 2.0 * k);
    let (hw, hh) = (bw * sx, bh * sy);
    let (cx, cy) = (an.x + off as f64, an.y + off as f64 + (hh - bh) * 0.35);
    let (face, rim) = (ramp(&sh.face), ramp(&sh.rim));
    let mut inside = HashSet::new();
    for y in 0.max((cy - hh) as i32 - 1)..size.min((cy + hh) as i32 + 2) {
        for x in 0.max((cx - hw) as i32 - 1)..size.min((cx + hw) as i32 + 2) {
            if in_shield(&sh.shape, (x as f64 + 0.5 - cx) / hw, (y as f64 + 0.5 - cy) / hh) {
                inside.insert((x, y));
            }
        }
    }
    let (mut out, mut body) = (PixMap::new(), HashSet::new());
    let em = sh.emblem.as_str();
    let mut rims = vec![];
    for &(x, y) in &inside {
        let (mx, my) = (x as f64 + 0.5 - cx, y as f64 + 0.5 - cy);
        let near = [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)];
        let c = if near.iter().any(|n| !inside.contains(n)) {
            rim[3]
        } else if em == "boss" && mx * mx + my * my <= (0.24 * hw.min(hh)).powi(2) + 1.0 {
            rim[if mx + my < 0.0 { 4 } else { 2 }]
        } else if em == "cross" && (mx.abs() < 1.0 || (my + hh * 0.15).abs() < 1.0) {
            rim[4]
        } else if em == "stripe" && mx.abs() < 1.0f64.max(hw * 0.22) {
            rim[4]
        } else {
            body.insert((x, y));
            face[(3.4 - 1.6 * mx / hw - 1.2 * my / hh).trunc().clamp(1.0, 5.0) as usize]
        };
        out.insert((x, y), [c[0], c[1], c[2], 255]);
        for n in near {
            if !inside.contains(&n) && 0 <= n.0 && n.0 < size && 0 <= n.1 && n.1 < size {
                rims.push(n);
            }
        }
    }
    for n in rims {
        out.entry(n).or_insert([rim[0][0], rim[0][1], rim[0][2], 255]);
    }
    (out, body, HashSet::new())
}

// ---------------------------------------------------------------- words -> spec

const HAFTED: [&str; 14] = ["axe", "battleaxe", "halberd", "mace", "morningstar", "hammer", "warhammer", "club", "spear",
                            "trident", "staff", "crook", "wand", "scythe"];
const BOWS: [&str; 4] = ["bow", "longbow", "shortbow", "crossbow"];
pub const PRESETS: [&str; 34] = ["bow", "longbow", "shortbow", "crossbow", "shield", "buckler", "shashka", "sabre",
    "scimitar", "katana", "longsword", "greatsword", "sword", "rapier", "dagger", "knife", "cleaver", "machete", "falchion",
    "flamberge", "axe", "battleaxe", "halberd", "mace", "morningstar", "hammer", "warhammer", "club", "spear", "trident",
    "staff", "crook", "wand", "scythe"];

pub fn preset(kind: &str, m: &M) -> Spec {
    let sw = |l, w0, w1, curve, tip, guard, gw, grip, pommel, edge, fuller, saw| {
        sword(l, w0, w1, curve, tip, guard, gw, grip, pommel, m, saw, fuller, edge)
    };
    match kind {
        "bow" => bow(38.0, 7.0, m),
        "longbow" => bow(46.0, 8.0, m),
        "shortbow" => bow(28.0, 5.5, m),
        "crossbow" => crossbow(m),
        "shield" => shield(m),
        "buckler" => {
            let mut m2 = M { map: vec![("shape".into(), "buckler".into())], recurve: m.recurve };
            for (k, v) in &m.map {
                m2.set(k, v);
            }
            shield(&m2)
        }
        "shashka" => sw(16.0, 1.0, 0.8, 0.07, "clip", "none", 3.0, 4.0, "hook", "single", false, false),
        "sabre" => sw(16.0, 1.1, 0.9, 0.13, "clip", "bow", 3.0, 4.0, "round", "single", false, false),
        "scimitar" => sw(15.0, 1.0, 1.7, 0.22, "clip", "cross", 2.2, 4.0, "round", "single", false, false),
        "katana" => sw(17.0, 0.9, 0.8, 0.06, "clip", "disc", 2.0, 5.0, "none", "single", false, false),
        "longsword" => sw(19.0, 1.2, 0.9, 0.0, "point", "cross", 3.6, 5.0, "round", "double", true, false),
        "greatsword" => sw(24.0, 1.7, 1.3, 0.0, "point", "cross", 4.5, 6.0, "round", "double", true, false),
        "sword" => sw(15.0, 1.1, 0.8, 0.0, "point", "cross", 3.0, 4.0, "round", "double", false, false),
        "rapier" => sw(19.0, 0.5, 0.4, 0.0, "point", "crescent", 2.6, 4.0, "round", "double", false, false),
        "dagger" => sw(7.0, 1.0, 0.6, 0.0, "point", "cross", 2.0, 3.0, "round", "double", false, false),
        "knife" => sw(6.0, 0.9, 0.7, 0.0, "clip", "none", 3.0, 3.0, "none", "single", false, false),
        "cleaver" => sw(8.0, 2.2, 2.4, 0.0, "flat", "none", 3.0, 3.0, "none", "single", false, false),
        "machete" => sw(13.0, 1.2, 1.9, 0.0, "clip", "none", 3.0, 4.0, "none", "single", false, false),
        "falchion" => sw(14.0, 1.2, 2.0, 0.08, "clip", "cross", 2.6, 4.0, "round", "single", false, false),
        "flamberge" => sw(20.0, 1.4, 1.1, 0.0, "point", "cross", 4.0, 5.0, "round", "double", false, true),
        "axe" => hafted(15.0, "axe", 5.5, 4.0, m, false),
        "battleaxe" => hafted(20.0, "double-axe", 5.5, 6.0, m, false),
        "halberd" => hafted(42.0, "halberd", 5.0, 16.0, m, false),
        "mace" => hafted(14.0, "mace", 4.0, 4.0, m, false),
        "morningstar" => hafted(15.0, "morningstar", 4.0, 4.0, m, false),
        "hammer" => hafted(15.0, "hammer", 3.5, 4.0, m, false),
        "warhammer" => hafted(22.0, "hammer", 5.0, 6.0, m, false),
        "club" => hafted(15.0, "club", 5.5, 4.0, m, false),
        "spear" => hafted(42.0, "spear", 4.0, 16.0, m, false),
        "trident" => hafted(42.0, "trident", 3.4, 16.0, m, false),
        "staff" => hafted(38.0, "orb", 4.0, 15.0, m, false),
        "crook" => hafted(38.0, "crook", 5.0, 15.0, m, false),
        "wand" => {
            let mut m2 = M { map: vec![("metal".into(), "crystal".into())], recurve: m.recurve };
            for (k, v) in &m.map {
                m2.set(k, v);
            }
            hafted(10.0, "crystal", 3.2, 2.0, &m2, false)
        }
        "scythe" => hafted(42.0, "scythe", 6.0, 16.0, m, false),
        _ => sw(15.0, 1.1, 0.8, 0.0, "point", "cross", 3.0, 4.0, "round", "double", false, false),
    }
}

const SYN: [(&str, &str); 37] = [("saber", "sabre"), ("cutlass", "sabre"), ("tulwar", "scimitar"), ("talwar", "scimitar"),
    ("shamshir", "scimitar"), ("kilij", "scimitar"), ("claymore", "greatsword"), ("zweihander", "greatsword"),
    ("broadsword", "longsword"), ("blade", "sword"), ("estoc", "rapier"), ("foil", "rapier"), ("dirk", "dagger"),
    ("stiletto", "dagger"), ("kukri", "machete"), ("hatchet", "axe"), ("tomahawk", "axe"), ("greataxe", "battleaxe"),
    ("maul", "warhammer"), ("cudgel", "club"), ("lance", "spear"), ("pike", "spear"), ("javelin", "spear"),
    ("glaive", "halberd"), ("naginata", "halberd"), ("rod", "staff"), ("sceptre", "wand"), ("scepter", "wand"),
    ("sickle", "scythe"), ("wakizashi", "katana"), ("tachi", "katana"), ("nodachi", "katana"), ("flail", "morningstar"),
    ("targe", "shield"), ("arbalest", "crossbow"), ("warbow", "longbow"), ("", "")];
pub const METALS: [&str; 18] = ["steel", "iron", "silver", "gold", "golden", "bronze", "copper", "brass", "ceramic",
    "obsidian", "jade", "crystal", "bone", "blackiron", "ruby", "sapphire", "emerald", "amethyst"];
pub const FX_WORDS: [(&str, &[&str]); 8] = [
    ("fire", &["fire", "flaming", "burning", "flame", "blazing", "infernal"]),
    ("frost", &["frost", "ice", "frozen", "icy", "freezing"]),
    ("poison", &["poison", "poisoned", "venom", "venomous", "toxic"]),
    ("lightning", &["lightning", "thunder", "storm", "shock", "electric"]),
    ("shadow", &["shadow", "dark", "cursed", "void", "unholy"]),
    ("holy", &["holy", "sacred", "blessed", "radiant", "divine"]),
    ("blood", &["bloody", "blood", "bloodied", "gory"]),
    ("runes", &["runed", "runic", "rune", "enchanted", "inscribed"]),
];
pub fn fx_color(k: &str) -> &'static str {
    match k {
        "fire" => "#ff8a1e",
        "frost" => "#9fe8ff",
        "poison" => "#6fdc3c",
        "lightning" => "#fff27a",
        "shadow" => "#5a2a8a",
        "holy" => "#ffe89a",
        "blood" => "#b01020",
        _ => "#58d8ff",
    }
}

pub fn words(text: &str) -> Vec<String> {
    static RE: OnceLock<Regex> = OnceLock::new();
    RE.get_or_init(|| Regex::new("[a-z]+").unwrap()).find_iter(&text.to_lowercase()).map(|m| m.as_str().to_string()).collect()
}

/// The weapon family a word names (plurals and other names included), else None.
pub fn kind_of(w: &str) -> Option<&'static str> {
    let c1 = if w.ends_with('s') { &w[..w.len() - 1] } else { w };
    let c2 = if w.ends_with("es") { &w[..w.len() - 2] } else { w };
    for cand in [w, c1, c2] {
        let k = SYN.iter().find(|(a, _)| !a.is_empty() && *a == cand).map(|(_, b)| *b).unwrap_or(cand);
        if let Some(p) = PRESETS.iter().find(|p| **p == k) {
            return Some(p);
        }
    }
    None
}

/// Words -> a weapon spec + a report of what each word did and which words did nothing.
pub fn parse(text: &str) -> Spec {
    let words = words(text);
    let has = |x: &str| words.iter().any(|w| w == x);
    let mut used: BTreeSet<String> = BTreeSet::new();
    let mut kind: Option<&str> = None;
    for w in &words {
        if let Some(k) = kind_of(w) {
            kind = Some(k);
            used.insert(w.clone());
        }
    }
    let kind = kind.unwrap_or("sword");
    let colors: Vec<&String> = words.iter().filter(|w| named(w).is_some() || METALS.contains(&w.as_str())).collect();
    let mut mats: Vec<(String, String)> = vec![];
    let mut glow_color: Option<String> = None;
    let glows = ["glowing", "glow", "shining", "luminous"];
    for (i, w) in words.iter().enumerate() {
        if glows.contains(&w.as_str()) && i > 0 && named(&words[i - 1]).is_some() {
            glow_color = Some(named(&words[i - 1]).unwrap().into());
            used.insert(w.clone());
            used.insert(words[i - 1].clone());
        } else if glows.contains(&w.as_str()) {
            glow_color = Some(glow_color.unwrap_or_else(|| "#ffffff".into()));
            used.insert(w.clone());
        }
    }
    for w in colors {
        if used.contains(w) {
            continue;
        }
        used.insert(w.clone());
        let idx = words.iter().position(|x| x == w).unwrap();
        let nxt = words.get(idx + 1).map(|s| s.as_str()).unwrap_or("");
        let slot = match nxt {
            "hilt" | "guard" | "pommel" => Some("hilt"),
            "grip" => Some("wrap"),
            "handle" | "shaft" | "haft" => Some("wood"),
            "rim" | "trim" | "boss" => Some("rim"),
            "string" => Some("string"),
            _ => None,
        };
        if slot.is_some() {
            used.insert(nxt.to_string());
        }
        let s = slot.unwrap_or("main").to_string();
        mats.retain(|(a, _)| *a != s);
        mats.push((s, w.clone()));
    }
    let mat = |s: &str| mats.iter().find(|(a, _)| a == s).map(|(_, b)| b.clone());
    let mut m = M::default();
    let pick = |m: &mut M, pairs: &[(&str, &str)]| {
        for (k, s) in pairs {
            if let Some(v) = mat(s) {
                m.set(k, &v);
            }
        }
    };
    if kind == "shield" || kind == "buckler" {
        pick(&mut m, &[("face", "main"), ("rim", "rim")]);
        for w in &words {
            if SHIELDS.iter().any(|s| s.0 == w) && kind == "shield" {
                m.set("shape", w);
                used.insert(w.clone());
            }
            if ["cross", "stripe", "striped", "plain", "boss", "bossed"].contains(&w.as_str()) {
                m.set("emblem", &w.replace("striped", "stripe").replace("bossed", "boss"));
                used.insert(w.clone());
            }
        }
    } else if BOWS.contains(&kind) {
        pick(&mut m, &[("wood", "main"), ("string", "string")]);
        if kind != "crossbow" && (has("recurve") || has("recurved")) {
            m.recurve = true;
            for r in ["recurve", "recurved"] {
                if has(r) {
                    used.insert(r.into());
                }
            }
        }
    } else if HAFTED.contains(&kind) {
        pick(&mut m, &[("metal", "main"), ("wood", "wood")]);
    } else {
        pick(&mut m, &[("blade", "main"), ("hilt", "hilt"), ("wrap", "wrap")]);
    }
    let mut sp = preset(kind, &m);
    sp.kind = kind.into();
    let mut scale = 1.0;
    for (w, f) in [("long", 1.25), ("great", 1.35), ("huge", 1.5), ("giant", 1.6), ("massive", 1.5), ("short", 0.75),
                   ("small", 0.75), ("tiny", 0.6)] {
        if has(w) {
            scale *= f;
            used.insert(w.into());
        }
    }
    sp.scale = scale;
    let blade: Vec<usize> = (0..sp.shapes.len()).filter(|&i| sp.shapes[i].fx && sp.shapes[i].k == K::Seg).collect();
    let any_of = |ws: &[&str], used: &mut BTreeSet<String>| {
        let hit: Vec<&str> = ws.iter().copied().filter(|w| has(w)).collect();
        for w in &hit {
            used.insert(w.to_string());
        }
        !hit.is_empty()
    };
    if !words.is_empty() && any_of(&["broad", "wide", "thick", "heavy"], &mut used) {
        for &i in &blade {
            sp.shapes[i].w0 *= 1.5;
            sp.shapes[i].w1 *= 1.5;
        }
    }
    if any_of(&["thin", "slender", "narrow"], &mut used) {
        for &i in &blade {
            sp.shapes[i].w0 *= 0.6;
            sp.shapes[i].w1 *= 0.6;
        }
    }
    if has("curved") {
        sp.curve = (sp.curve * 1.8).max(0.14);
        used.insert("curved".into());
    }
    if has("straight") {
        sp.curve = 0.0;
        used.insert("straight".into());
    }
    if any_of(&["jagged", "serrated", "toothed"], &mut used) {
        for &i in &blade {
            sp.shapes[i].saw = true;
        }
    }
    let mut fx = vec![];
    for (name, ws) in FX_WORDS {
        if any_of(ws, &mut used) {
            fx.push(FxSpec { kind: name.into(), color: fx_color(name).into() });
        }
    }
    if let Some(g) = glow_color {
        fx.push(FxSpec { kind: "glow".into(), color: g });
    }
    sp.fx = fx;
    let stop = ["a", "an", "the", "with", "of", "and", "weapon", "wielding", "holding", "her", "his", "its", "that", "is"];
    sp.report = Report {
        kind: kind.into(),
        understood: used.iter().cloned().collect(),
        ignored: words.iter().filter(|w| !used.contains(*w) && !stop.contains(&w.as_str())).cloned().collect(),
    };
    sp
}

/// Words for everything a character holds -> (main hand, off hand, notes).
pub fn loadout(text: &str) -> (Option<Spec>, Option<Spec>, Vec<String>) {
    static RE: OnceLock<(Regex, Regex, Regex)> = OnceLock::new();
    let (twin_re, sub_re, split_re) = RE.get_or_init(|| {
        (Regex::new(r"\b(two|dual|twin|paired|pair of|a pair of)\b").unwrap(),
         Regex::new(r"\b(two|dual|twin|paired|a pair of|pair of)\b").unwrap(),
         Regex::new(r"\band\b|,|\+|&").unwrap())
    });
    let low = text.to_lowercase();
    let twin = twin_re.is_match(&low);
    let mut parts: Vec<String> = vec![];
    let subbed = sub_re.replace_all(&low, " ");
    for p in split_re.split(&subbed) {
        if words(p).iter().any(|w| kind_of(w).is_some()) || parts.is_empty() {
            parts.push(p.to_string());
        } else {
            let l = parts.len() - 1;
            parts[l] = format!("{} {}", parts[l], p);
        }
    }
    let mut specs: Vec<Spec> = parts.iter().map(|p| parse(p)).collect();
    if twin && specs.len() == 1 {
        specs.push(parse(&parts[0]));
    }
    let shields: Vec<&Spec> = specs.iter().filter(|s| s.shield.is_some()).collect();
    let held: Vec<&Spec> = specs.iter().filter(|s| s.shield.is_none()).collect();
    let main = held.first().map(|s| (*s).clone());
    let mut off = shields.first().map(|s| (*s).clone()).or_else(|| held.get(1).map(|s| (*s).clone()));
    let mut notes = vec![];
    if let (Some(mn), Some(of)) = (&main, &off) {
        if mn.set == "pole" || mn.set == "bow" {
            notes.push(format!("{} needs both hands: {} left out", mn.kind, of.kind));
            off = None;
        }
    }
    if specs.len() > 2 || shields.len() > 1 {
        notes.push("only two hands: the rest left out".into());
    }
    (main, off, notes)
}

// ---------------------------------------------------------------- drawing one frame

/// (pixels, blade, grip) of the weapon at this anchor on a size x size canvas (the 64 px body centred).
pub fn raster(sp: &Spec, an: &An, size: i32) -> Out {
    if sp.shield.is_some() {
        return shield_px(sp, an, size);
    }
    let mut extra = vec![];
    if let Some(b) = &sp.bow {
        let nock = b.u - an.pull * b.hh / 12.0;
        for sg in [-1.0, 1.0] {
            extra.push(line(b.u, sg * b.hh, nock, 0.0, 0.3, &b.string));
        }
        if b.arrow && an.arrow {
            let tip = nock + b.hh * 1.5;
            extra.push(seg(nock, tip, 0.4, 0.4, &b.wood));
            extra.push(seg(tip, tip + 2.5, 1.1, 0.2, "steel").ol(1));
        }
    }
    let shapes: Vec<&Shape> = sp.shapes.iter().chain(extra.iter()).collect();
    let off = (size - 64).div_euclid(2) as f64;
    let s = an.s * sp.scale;
    let a = radians(an.a);
    let (ca, sa) = (a.cos(), a.sin());
    let flip = if ca < -1e-6 { -1.0 } else { 1.0 };
    let hold = sp.hold;
    let reach = (sp.length + sp.back + 4.0) * s + 4.0;
    let (mut gx, mut gy) = (an.x + off, an.y + off);
    if an.butt {
        gx += ca * hold * s;
        gy += sa * hold * s;
    }
    let thin = 0.72 / s;
    let mut ramps: HashMap<&str, Vec<Rgb>> = HashMap::new();
    let n = size as usize;
    let mut fill: Vec<Option<(Rgb, Rgb)>> = vec![None; n * n];
    let mut order = vec![];
    let (mut blade, mut grip) = (HashSet::new(), HashSet::new());
    for py in 0.max((gy - reach) as i32)..size.min((gy + reach) as i32 + 1) {
        for px in 0.max((gx - reach) as i32)..size.min((gx + reach) as i32 + 1) {
            let (dx, dy) = (px as f64 + 0.5 - gx, py as f64 + 0.5 - gy);
            let u = (dx * ca + dy * sa) / s;
            let mut v = flip * (-dx * sa + dy * ca) / s;
            if u > 0.0 && sp.curve != 0.0 {
                v += sp.curve * u * u / sp.length * 2.0;
            }
            let mut got = None;
            for sh in &shapes {
                if let Some(t) = hit(sh, u, v, thin) {
                    got = Some((*sh, t));
                }
            }
            let Some((sh, t)) = got else { continue };
            if sh.grip {
                grip.insert((px, py));
            }
            let r = ramps.entry(sh.mat.as_str()).or_insert_with(|| ramp(&sh.mat));
            let i = py as usize * n + px as usize;
            if fill[i].is_none() {
                order.push((px, py));
            }
            fill[i] = Some((r[(2 + (t * 3.999) as usize).min(5)], r[sh.ol]));
            if sh.fx {
                blade.insert((px, py));
            }
        }
    }
    let mut out = PixMap::new();
    for &(x, y) in &order {
        let (c, _) = fill[y as usize * n + x as usize].unwrap();
        out.insert((x, y), [c[0], c[1], c[2], 255]);
    }
    for &(x, y) in &order {
        let (_, ol) = fill[y as usize * n + x as usize].unwrap();
        for (nx, ny) in [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)] {
            if 0 <= nx && nx < size && 0 <= ny && ny < size && fill[ny as usize * n + nx as usize].is_none() {
                out.entry((nx, ny)).or_insert([ol[0], ol[1], ol[2], 255]);
            }
        }
    }
    (out, blade, grip)
}

/// (under, over): effect pixels drawn below and above the weapon. t = frame number (animation).
pub fn effects(sp: &Spec, px: &PixMap, blade: &HashSet<(i32, i32)>, size: i32, t: i64, an: &An, prev: Option<&An>)
               -> (PixMap, PixMap) {
    let (mut under, mut over) = (PixMap::new(), PixMap::new());
    if blade.is_empty() {
        return (under, over);
    }
    let mut bl: Vec<(i32, i32)> = blade.iter().copied().collect();
    bl.sort();
    let n = bl.len();
    let put = |d: &mut PixMap, x: i32, y: i32, c: Rgb, a: u8| {
        if 0 <= x && x < size && 0 <= y && y < size {
            d.insert((x, y), [c[0], c[1], c[2], a]);
        }
    };
    let h = |xs: &[i64]| fnv(xs) as usize;
    for fx in &sp.fx {
        let col = hex_rgb(&fx.color);
        let kind = fx.kind.as_str();
        if ["glow", "holy", "shadow", "frost", "fire", "lightning", "poison", "runes"].contains(&kind) {
            let rad: i32 = if ["glow", "holy", "shadow"].contains(&kind) { 2 } else { 1 };
            let pulse = (t % 2) as i32;
            for &(x, y) in &bl {
                for dy in -rad..=rad {
                    for dx in -rad..=rad {
                        let d = dx.abs() + dy.abs();
                        if 0 < d && d <= rad + pulse && !px.contains_key(&(x + dx, y + dy)) {
                            let alpha = [150u8, 90, 45][(d - 1).min(2) as usize];
                            if under.get(&(x + dx, y + dy)).map(|c| c[3]).unwrap_or(0) < alpha {
                                put(&mut under, x + dx, y + dy, col, alpha);
                            }
                        }
                    }
                }
            }
        }
        match kind {
            "fire" => {
                let hot: [Rgb; 4] = [[255, 240, 150], [255, 170, 40], [226, 88, 20], [150, 40, 20]];
                for k in 0..(n / 2).max(10) as i64 {
                    let (x, y) = bl[h(&[k, t, 11]) % n];
                    let rise = (h(&[k, t, 12]) % 7) as i32;
                    let fxx = x + (h(&[k, t, 13]) % 3) as i32 - 1;
                    put(&mut over, fxx, y - rise, hot[(rise / 2).min(3) as usize], if rise < 4 { 255 } else { 170 });
                    if rise < 3 {
                        put(&mut over, fxx, y - rise - 1, hot[(rise / 2 + 1).min(3) as usize], 255);
                    }
                }
            }
            "frost" => {
                for k in 0..(n / 4).max(5) as i64 {
                    let (x, y) = bl[h(&[k, t.div_euclid(2), 21]) % n];
                    put(&mut over, x, y, [255, 255, 255], 255);
                    if h(&[k, 22]) % 2 != 0 {
                        put(&mut over, x, y + 1 + (h(&[k, 23]) % 2) as i32, [190, 235, 255], 220);
                    }
                }
            }
            "poison" => {
                for k in 0..(n / 7).max(3) as i64 {
                    let (x, y) = bl[h(&[k, 31]) % n];
                    let fall = ((t + h(&[k, 32]) as i64) % 5) as i32;
                    put(&mut over, x, y + 1 + fall, [111, 220, 60], (255 - fall * 40) as u8);
                }
            }
            "lightning" => {
                let (mut x, mut y) = bl[h(&[t, 41]) % n];
                for k in 0..6i64 {
                    put(&mut over, x, y, if k % 2 == 0 { [255, 255, 255] } else { [255, 242, 122] }, 255);
                    x += (h(&[k, t, 42]) % 3) as i32 - 1;
                    y += (h(&[k, t, 43]) % 3) as i32 - 1;
                }
            }
            "shadow" => {
                for k in 0..(n / 5).max(4) as i64 {
                    let (x, y) = bl[h(&[k, t, 51]) % n];
                    let rise = 1 + (h(&[k, t, 52]) % 4) as i32;
                    put(&mut over, x + (h(&[k, t, 53]) % 3) as i32 - 1, y - rise, [40, 16, 64], (230 - rise * 35) as u8);
                }
            }
            "holy" => {
                let key = |p: &(i32, i32)| (p.0 as f64 - an.x).powi(2) + (p.1 as f64 - an.y).powi(2);
                let mut best = bl[0];
                for p in &bl {
                    if key(p) > key(&best) {
                        best = *p;
                    }
                }
                let (x, y) = best;
                let arm = 1 + (t % 2) as i32;
                for k in -arm..=arm {
                    put(&mut over, x + k, y, [255, 255, 235], 255);
                    put(&mut over, x, y + k, [255, 255, 235], 255);
                }
            }
            "blood" => {
                for k in 0..(n / 4).max(4) as i64 {
                    let (x, y) = bl[h(&[k, 61]) % n];
                    put(&mut over, x, y, if h(&[k, 62]) % 3 != 0 { [176, 16, 32] } else { [112, 8, 24] }, 255);
                }
                let (x, y) = bl[h(&[7, 63]) % n];
                put(&mut over, x, y + 1 + (t % 3) as i32, [176, 16, 32], 255);
            }
            "runes" => {
                for (i, &(x, y)) in bl.iter().enumerate() {
                    if h(&[x.div_euclid(2) as i64, y.div_euclid(2) as i64, 71]) % 5 == 0 && (i as i64 + t) % 3 != 0 {
                        put(&mut over, x, y, col, 255);
                    }
                }
            }
            _ => {}
        }
    }
    if let Some(prev) = prev {
        let da = pymod(an.a - prev.a + 180.0, 360.0) - 180.0;
        if da.abs() > 18.0 {
            let tc = sp.fx.first().map(|f| hex_rgb(&f.color)).unwrap_or([236, 232, 220]);
            let off = (size - 64).div_euclid(2) as f64;
            let (gx, gy) = (an.x + off, an.y + off);
            let ln = sp.length * an.s * sp.scale;
            let sweep = da.abs().min(100.0);
            let sign = if da > 0.0 { 1.0 } else { -1.0 };
            for y in 0.max((gy - ln) as i32 - 1)..size.min((gy + ln) as i32 + 2) {
                for x in 0.max((gx - ln) as i32 - 1)..size.min((gx + ln) as i32 + 2) {
                    let (dx, dy) = (x as f64 + 0.5 - gx, y as f64 + 0.5 - gy);
                    let r = hypot(dx, dy);
                    let back = pymod((an.a - degrees(dy.atan2(dx))) * sign, 360.0);
                    if !(1.0 < back && back < sweep) || px.contains_key(&(x, y)) {
                        continue;
                    }
                    let f = 1.0 - back / sweep;
                    if ln * (1.0 - 0.42 * f) <= r && r <= ln {
                        put(&mut under, x, y, tc, [70u8, 120, 170, 215][((f * 4.0) as usize).min(3)]);
                    }
                }
            }
        }
    }
    (under, over)
}

// ---------------------------------------------------------------- anchors

pub fn anchors() -> &'static Value {
    static A: OnceLock<Value> = OnceLock::new();
    A.get_or_init(|| {
        let p = crate::here().join("anchors.json");
        serde_json::from_str(&std::fs::read_to_string(p).expect("anchors.json")).expect("anchors.json parse")
    })
}

fn nonempty(v: &Value) -> Option<&Vec<Value>> {
    v.as_array().filter(|a| !a.is_empty())
}

/// (this frame's anchor, the previous frame's) for a grip ("hand" | "pole" | "bow" | "off").
pub fn anchor(row: &str, direction: &str, col: usize, grip: &str) -> (Option<An>, Option<An>) {
    let sets = &anchors()["sets"];
    let mut col = col;
    let mut rows = nonempty(&sets[grip][row]);
    if rows.is_none() && (grip == "hand" || grip == "pole") {
        rows = nonempty(&sets["hand"][row]).or_else(|| nonempty(&sets["pole"][row]));
    }
    if rows.is_none() && grip == "off" && (row == "backslash" || row == "halfslash") {
        rows = nonempty(&sets["off"]["slash"]);
        col = col.min(5);
    }
    if rows.is_none() && (grip == "off" || grip == "bow") {
        rows = nonempty(&sets[grip]["walk"]);
        col = 0;
    }
    let Some(rows) = rows else { return (None, None) };
    let ln = if rows.len() == 1 { &rows[0] } else { &rows[lpc::DIRS.iter().position(|d| *d == direction).unwrap_or(2)] };
    let ln = ln.as_array().unwrap();
    let mut cur = ln.get(col).and_then(an_of);
    if let Some(c) = cur.as_mut() {
        if grip == "bow" && row == "shoot" {
            c.pull = [0., 0., 0., 1., 3., 5., 6., 6., 6., 0., 0., 0., 0.][col.min(12)];
            c.arrow = (2..=8).contains(&col);
        }
    }
    let prev = if col > 0 && ["slash", "backslash", "halfslash"].contains(&row) { ln.get(col - 1).and_then(an_of) } else { None };
    (cur, prev)
}

/// anchor() for the main hand's weapon: a staff or crook is carried upright while walking / standing, in the
/// swinging (sword) hand, the butt on the ground (weapon.held).
pub fn held(sp: &Spec, row: &str, direction: &str, col: usize) -> (Option<An>, Option<An>) {
    let (an, prev) = anchor(row, direction, col, &sp.set);
    if let Some(a) = &an {
        if (sp.kind == "staff" || sp.kind == "crook") && ["walk", "idle", "combat_idle"].contains(&row) {
            let rf = anchor("walk", direction, if row == "walk" { col } else { 0 }, "hand").0.unwrap_or_else(|| a.clone());
            let n = An { x: rf.x, y: 60.0, a: 270.0, butt: true, b: rf.b, ..a.clone() };
            return (Some(n), prev);
        }
    }
    (an, prev)
}

/// Where the off hand holds `spec`.
pub fn off_anchor(sp: &Spec, row: &str, direction: &str, col: usize) -> Option<An> {
    let (bx, _) = anchor(row, direction, col, "off");
    let bx = bx?;
    if sp.shield.is_some() {
        return Some(bx);
    }
    let rest = anchor("walk", direction, 0, "hand").0?;
    let a = if direction == "left" || direction == "right" { rest.a } else { pymod(180.0 - rest.a, 360.0) };
    Some(An { x: bx.x, y: bx.y + 3.0, a, s: rest.s, b: bx.b, r: true, ..Default::default() })
}

/// A composed character frame holding the generated weapon (and `off` in the other hand).
pub fn frame(body: &lpc::Spec, sp: Option<&Spec>, row: &str, direction: &str, col: usize, size: usize, off: Option<&Spec>)
             -> Grid {
    let base = Grid::from_frame(size, lpc::frame_sized(body, row, direction, col, size));
    compose(base, sp, row, direction, col, size, off)
}

/// frame() over an already composed base (character.py reuses it).
pub fn compose(base: Grid, sp: Option<&Spec>, row: &str, direction: &str, col: usize, size: usize, off: Option<&Spec>)
               -> Grid {
    compose_mapped(base, sp, row, direction, col, size, off, &|x, y| (x, y))
}

/// compose() with the hand anchors moved by `point` (character.py: the reshaped body).
#[allow(clippy::too_many_arguments)]
pub fn compose_mapped(base: Grid, sp: Option<&Spec>, row: &str, direction: &str, col: usize, size: usize,
                      off: Option<&Spec>, point: &dyn Fn(f64, f64) -> (f64, f64)) -> Grid {
    let mut hs: Vec<(&Spec, Option<An>, Option<An>)> = vec![];
    if let Some(sp) = sp {
        let (a, p) = held(sp, row, direction, col);
        hs.push((sp, a, p));
    }
    if let Some(o) = off {
        hs.insert(0, (o, off_anchor(o, row, direction, col), None));
    }
    let (mut behind, mut front): (Vec<PixMap>, Vec<PixMap>) = (vec![], vec![]);
    for (sp, an, prev) in hs {
        let Some(mut an) = an else { continue };
        (an.x, an.y) = point(an.x, an.y);
        let (mut px, blade, grip) = raster(sp, &an, size as i32);
        if !an.b {
            for &(x, y) in &grip {
                if base.get(x as usize, y as usize)[3] != 0 {
                    px.remove(&(x, y));
                }
            }
        }
        let (under, over) = effects(sp, &px, &blade, size as i32, col as i64, &an, prev.as_ref());
        if an.b {
            behind.push(under);
            behind.push(px);
        } else {
            front.push(px);
            behind.insert(0, under);
        }
        front.push(over);
    }
    let mut out = Grid::new(size, size);
    for d in &behind {
        out.over_map(d);
    }
    out.over(&base);
    for d in &front {
        out.over_map(d);
    }
    out
}
