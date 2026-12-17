//! Twin of spritegen/props.py: TAGS -> furniture, lights, outdoor props, traits and building exteriors (pixel-identical).
//! Entry points: prop(tags, revealed, scene), building(tags, revealed, scene), parse_prop, parse_building, parse_trait,
//! age. Same placement contract as props.py (footprint, tile_origin, anchor, layer, frames, attach, light, door, entry).
//! ponytail: no memo / disk cache (callers cache), no previews / taxonomy / check (props.py keeps those); prop frames are
//! always drawn in full (props.py's replay cache is asserted equal to that by its own check), buildings keep props.py's
//! partial re-finish of later frames because that one is not always equal to a full finish.
use crate::effect as E;
use crate::lpc;
use crate::util::*;
use crate::weapon as W;
use serde_json::{json, Value};
use std::cell::{Cell, RefCell};
use std::collections::{HashMap, HashSet};
use std::f64::consts::PI;
use std::hash::{BuildHasherDefault, Hasher};
use std::rc::Rc;

pub const TILE: i64 = 32;
pub const PAD: i64 = 4;
pub const N_ANIM: i64 = 8;
pub const N_INTERACT: i64 = 5;
const TAU: f64 = 2.0 * PI;
const SHADOW: Px = [18, 12, 30, 80];
const SHADOW_CORE: Px = [18, 12, 30, 140];
const SNOW: &str = "snow";
const MOSS: &str = "moss";
const BLOOD: &str = "#a01828";
const CHAR: &str = "ash";

// ---------------------------------------------------------------- fast hashing for pixel keys

#[derive(Default, Clone, Copy)]
pub struct FxH(u64);
impl Hasher for FxH {
    fn finish(&self) -> u64 {
        self.0
    }
    fn write(&mut self, b: &[u8]) {
        for &x in b {
            self.0 = (self.0.rotate_left(5) ^ x as u64).wrapping_mul(0x517c_c1b7_2722_0a95);
        }
    }
    fn write_i32(&mut self, i: i32) {
        self.0 = (self.0.rotate_left(5) ^ (i as u32 as u64)).wrapping_mul(0x517c_c1b7_2722_0a95);
    }
}
type BH = BuildHasherDefault<FxH>;
pub type Map<K, V> = HashMap<K, V, BH>;
pub type Set<K> = HashSet<K, BH>;
pub type Key = (i32, i32);

// ---------------------------------------------------------------- python-exact scalar helpers

fn pmax(a: f64, b: f64) -> f64 {
    if b > a { b } else { a }
}
fn pmin(a: f64, b: f64) -> f64 {
    if b < a { b } else { a }
}
fn rnd(x: f64) -> f64 {
    x.round_ties_even()
}
fn b2f(b: bool) -> f64 {
    if b { 1.0 } else { 0.0 }
}
/// CPython float `//`.
fn fdiv(vx: f64, wx: f64) -> f64 {
    let mut m = vx % wx;
    let mut div = (vx - m) / wx;
    if m != 0.0 {
        if (wx < 0.0) != (m < 0.0) {
            m += wx;
            div -= 1.0;
        }
    }
    let _ = m;
    if div != 0.0 {
        let mut f = div.floor();
        if div - f > 0.5 {
            f += 1.0;
        }
        f
    } else {
        0.0f64.copysign(vx / wx)
    }
}
fn fmod(a: f64, b: f64) -> f64 {
    pymod(a, b)
}
fn pw(a: f64, b: f64) -> f64 {
    a.powf(b)
}

fn hf(v: f64) -> i64 {
    if v.fract() == 0.0 && v.abs() < 9.0e15 { pyhash_int(v as i64) } else { pyhash_float(v) }
}
/// props._h: seeded 0..1 from hash((seed, *k)) + a splitmix finaliser (ints and floats only: unsalted in CPython).
pub fn hh(seed: i64, k: &[f64]) -> f64 {
    let mut a = [0i64; 10];
    a[0] = pyhash_int(seed);
    for (j, &v) in k.iter().enumerate() {
        a[j + 1] = hf(v);
    }
    let h = pyhash_tuple(&a[..k.len() + 1]) as u64;
    let h = (h ^ (h >> 31)).wrapping_mul(0xBF58476D1CE4E5B9);
    ((h ^ (h >> 29)) & 0xFFFF_FFFF) as f64 / 4294967296.0
}
macro_rules! hk {
    ($seed:expr; $($k:expr),*) => { hh($seed as i64, &[$(($k) as f64),*]) };
}
macro_rules! pr {
    ($p:expr; $($k:expr),*) => { hh($p.seed, &[$(($k) as f64),*]) };
}

// ---------------------------------------------------------------- ramps (interned: value-equal ramps share one id)

thread_local! {
    static RT: RefCell<(Vec<Rc<Vec<Rgb>>>, HashMap<Vec<Rgb>, u32>)> = RefCell::new((vec![], HashMap::new()));
    static MATC: RefCell<HashMap<String, u32>> = RefCell::new(HashMap::new());
    static LX: Cell<f64> = const { Cell::new(1.0) };
}
pub fn rid(r: &[Rgb]) -> u32 {
    RT.with(|t| {
        let mut t = t.borrow_mut();
        if let Some(&i) = t.1.get(r) {
            return i;
        }
        let i = t.0.len() as u32;
        t.0.push(Rc::new(r.to_vec()));
        t.1.insert(r.to_vec(), i);
        i
    })
}
pub fn rget(id: u32) -> Rc<Vec<Rgb>> {
    RT.with(|t| t.borrow().0[id as usize].clone())
}
fn rall() -> Vec<Rc<Vec<Rgb>>> {
    RT.with(|t| t.borrow().0.clone())
}
fn rlen(id: u32) -> i32 {
    RT.with(|t| t.borrow().0[id as usize].len() as i32)
}

const MATS: [(&str, &str); 50] = [("stone", "#9a968c"), ("marble", "#e2ded4"), ("granite", "#7a7474"),
    ("sandstone", "#d8bc88"), ("brick", "#b05e42"), ("plaster", "#eadcbc"), ("mortar", "#c8bca4"), ("thatch", "#d4aa52"),
    ("tile", "#c0603a"), ("slate", "#66708a"), ("shingle", "#9a6a42"), ("straw", "#dcc070"), ("leaf", "#5c9c40"),
    ("pine", "#3a7a50"), ("moss", "#6a9a38"), ("snow", "#eef4ff"), ("ice", "#bfe6ff"), ("dirt", "#8a6440"),
    ("canvas", "#dcceaa"), ("burlap", "#c4aa7a"), ("clay", "#c06a40"), ("glass", "#8ab8d8"), ("bark", "#7a5a3c"),
    ("deadwood", "#8a7c6c"), ("ash", "#4a4448"), ("water", "#3a5a8a"), ("wax", "#f2ead2"), ("brew", "#7ad04a"),
    ("grass", "#6aa84a"), ("coal", "#3a3436"), ("rope", "#c8a868"), ("rot", "#7a6a34"), ("rust", "#b0582c"),
    ("dried", "#6a3024"), ("parchment", "#efe2bc"), ("pewter", "#a8aab4"), ("bread", "#d8a05a"), ("roast", "#a8582c"),
    ("apple", "#d83a2a"), ("cabbage", "#8ac850"), ("orange_fruit", "#f08c28"), ("grape", "#7a3a9a"),
    ("pumpkin", "#e07a20"), ("flesh", "#e88a9a"), ("wood.tan", "wood.lpcr.tan"), ("wood.brown", "wood.lpcr.brown"),
    ("wood.umber", "wood.lpcr.umber"), ("wood.coffee", "wood.lpcr.coffee"), ("", ""), ("", "")];
const METALS: [&str; 10] = ["steel", "iron", "silver", "gold", "golden", "bronze", "copper", "brass", "blackiron", "pewter"];
const STONES: [&str; 7] = ["stone", "marble", "granite", "sandstone", "brick", "slate", "mortar"];

fn mats_get(k: &str) -> Option<&'static str> {
    MATS.iter().find(|m| !m.0.is_empty() && m.0 == k).map(|m| m.1)
}
pub fn mats_keys() -> Vec<&'static str> {
    MATS.iter().filter(|m| !m.0.is_empty()).map(|m| m.0).collect()
}
fn hex_ok(v: &str) -> bool {
    v.len() == 7 && v.starts_with('#') && v[1..].chars().all(|c| c.is_ascii_digit() || ('a'..='f').contains(&c))
}
/// A material / colour word: MATS, weapon.NAMED colours, an LPC metal/wood/cloth ramp, or #rrggbb.
pub fn mat_ok(v: &str) -> bool {
    if mats_get(v).is_some() || W::named(v).is_some() || hex_ok(v) {
        return true;
    }
    if let Some((m, k)) = v.split_once('.') {
        return ["metal", "wood", "cloth"].contains(&m) && lpc::ramp(m, k).is_some();
    }
    ["metal", "wood", "cloth"].iter().any(|m| lpc::ramp(m, v).is_some())
}
pub fn mat(key: &str) -> u32 {
    if let Some(i) = MATC.with(|c| c.borrow().get(key).copied()) {
        return i;
    }
    let i = rid(&W::ramp(mats_get(key).unwrap_or(key)));
    MATC.with(|c| c.borrow_mut().insert(key.to_string(), i));
    i
}
fn matc(key: &str, i: usize) -> Rgb {
    rget(mat(key))[i]
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Fam {
    Wood,
    Metal,
    Cloth,
    Stone,
    Glass,
}
pub fn fam(key: &str) -> Option<Fam> {
    if key.starts_with("wood") || ["bark", "shingle", "deadwood", "oak", "walnut", "maple", "mahogany"].contains(&key) {
        return Some(Fam::Wood);
    }
    if METALS.contains(&key) || key.starts_with("metal.") {
        return Some(Fam::Metal);
    }
    if key.starts_with("cloth.") || ["canvas", "burlap", "leather", "rope"].contains(&key) {
        return Some(Fam::Cloth);
    }
    if STONES.contains(&key) {
        return Some(Fam::Stone);
    }
    if key == "glass" { Some(Fam::Glass) } else { None }
}
fn hexof(key: &str) -> String {
    let c = matc(key, 4);
    format!("#{:02x}{:02x}{:02x}", c[0], c[1], c[2])
}
fn dark(c: Rgb) -> Rgb {
    [(c[0] as f64 * 0.62) as u8, (c[1] as f64 * 0.62) as u8, (c[2] as f64 * 0.62) as u8]
}
fn tinted(r: u32, rgb: Rgb, amt: f64) -> u32 {
    let ramp = rget(r);
    let v: Vec<Rgb> = ramp.iter().map(|c| {
        let f = |j: usize| rnd(c[j] as f64 + (rgb[j] as f64 - c[j] as f64) * amt) as u8;
        [f(0), f(1), f(2)]
    }).collect();
    rid(&v)
}
fn faded(r: u32, amt: f64) -> u32 {
    let ramp = rget(r);
    let v: Vec<Rgb> = ramp.iter().map(|c| {
        let g = (c[0] as i64 + c[1] as i64 + c[2] as i64) as f64 / 3.0;
        let f = |j: usize| rnd(c[j] as f64 + (g * 0.95 + 8.0 - c[j] as f64) * amt) as u8;
        [f(0), f(1), f(2)]
    }).collect();
    rid(&v)
}
fn el_rgb5(el: &str) -> Option<[Rgb; 5]> {
    E::ramp_of(el)
}
fn fire() -> u32 {
    rid(&E::ramp_of("fire").unwrap())
}
fn eramp(el: &str) -> u32 {
    rid(&E::ramp_of(el).unwrap())
}
fn web() -> u32 {
    rid(&[[236, 236, 244]; 6])
}
fn void() -> u32 {
    rid(&[[6, 2, 14]; 6])
}
fn grey6(c: Rgb) -> u32 {
    rid(&[c; 6])
}

/// A material argument: a material word (MATS, colour, LPC ramp) or an interned ramp.
#[derive(Clone, Copy)]
pub enum M<'a> {
    K(&'a str),
    R(u32),
}
impl<'a> From<&'a str> for M<'a> {
    fn from(k: &'a str) -> Self {
        M::K(k)
    }
}
impl<'a> From<&'a String> for M<'a> {
    fn from(k: &'a String) -> Self {
        M::K(k.as_str())
    }
}
impl From<u32> for M<'static> {
    fn from(r: u32) -> Self {
        M::R(r)
    }
}
impl M<'_> {
    fn rid(&self) -> u32 {
        match self {
            M::K(k) => mat(k),
            M::R(r) => *r,
        }
    }
    fn fam(&self) -> Option<Fam> {
        match self {
            M::K(k) => fam(k),
            M::R(_) => None,
        }
    }
}

// ---------------------------------------------------------------- shapes

type SF = Rc<dyn Fn(f64, f64) -> Option<f64>>;
#[derive(Clone)]
pub struct Shape {
    x0: f64,
    y0: f64,
    x1: f64,
    y1: f64,
    f: SF,
    shift: Option<(Rc<Shape>, Rc<dyn Fn(f64) -> i64>)>,
}
fn sh(x0: f64, y0: f64, x1: f64, y1: f64, f: impl Fn(f64, f64) -> Option<f64> + 'static) -> Shape {
    Shape { x0, y0, x1, y1, f: Rc::new(f), shift: None }
}
fn lx() -> f64 {
    LX.with(|c| c.get())
}

/// A 3/4-view block: top face (lit, bright front rim), front face, darker right edge and foot.
fn bx(x0: f64, y0: f64, w: f64, h: f64, top: f64) -> Shape {
    let lx = lx();
    sh(x0, y0, x0 + w, y0 + h, move |x, y| {
        if !(x0 <= x && x < x0 + w && y0 <= y && y < y0 + h) {
            return None;
        }
        if y < y0 + top {
            return Some(if y >= y0 + top - 1.0 { 5.0 } else { 4.0 });
        }
        let (lit, dk) = if lx > 0.0 { (x < x0 + 1.5, x >= x0 + w - 1.5) } else { (x >= x0 + w - 1.5, x < x0 + 1.5) };
        if y >= y0 + h - 1.5 || dk {
            return Some(2.0);
        }
        Some(if lit { 3.6 } else { 3.0 })
    })
}
fn bx4(x0: f64, y0: f64, w: f64, h: f64) -> Shape {
    bx(x0, y0, w, h, 0.0)
}
type Bump = Option<Rc<dyn Fn(f64) -> f64>>;
/// A lit blob; bump(angle) scales the radius (rocks, foliage).
fn ballb(cx: f64, cy: f64, rx: f64, ry: f64, lo: f64, hi: f64, bump: Bump) -> Shape {
    let lx = lx();
    let m = if bump.is_some() { 1.4 } else { 1.0 };
    sh(cx - rx * m, cy - ry * m, cx + rx * m, cy + ry * m, move |x, y| {
        let (nx, ny) = ((x - cx) / rx, (y - cy) / ry);
        let mut d = nx * nx + ny * ny;
        if let Some(b) = &bump {
            d /= pw(b(ny.atan2(nx)), 2.0);
        }
        if d > 1.0 {
            return None;
        }
        let nz = pmax(0.0, 1.0 - pmin(1.0, nx * nx + ny * ny)).sqrt();
        let light = -0.5 * nx * lx - 0.62 * ny + 0.6 * nz;
        Some(lo + (hi - lo) * pmin(1.0, pmax(0.0, (light + 0.25) / 1.15)))
    })
}
fn ball(cx: f64, cy: f64, rx: f64, ry: f64, lo: f64, hi: f64) -> Shape {
    ballb(cx, cy, rx, ry, lo, hi, None)
}
fn ball1(cx: f64, cy: f64, rx: f64, ry: f64) -> Shape {
    ball(cx, cy, rx, ry, 1.0, 5.0)
}
/// Upright cylinder, base centre (cx, yb): lit left side, bright cap.
fn cylf(cx: f64, yb: f64, rx: f64, h: f64, ry: Option<f64>, cap: bool) -> Shape {
    let ry = ry.unwrap_or(rx * 0.42);
    let yt = yb - h;
    let lx = lx();
    sh(cx - rx, yt - ry, cx + rx, yb + ry, move |x, y| {
        let nx = (x - cx) / rx;
        if nx.abs() > 1.0 {
            return None;
        }
        let e = (1.0 - nx * nx).sqrt() * ry;
        if cap && yt - e <= y && y <= yt + e {
            return Some(if y > yt + e - 1.0 { 5.0 } else { 4.0 });
        }
        if yt <= y && y <= yb + e {
            let v = 3.4 - 1.7 * nx * lx;
            return Some(pmin(4.4, pmax(1.0, v - (if y > yb + e - 2.0 { 1.0 } else { 0.0 }))));
        }
        None
    })
}
fn cyl(cx: f64, yb: f64, rx: f64, h: f64) -> Shape {
    cylf(cx, yb, rx, h, None, true)
}
fn cylr(cx: f64, yb: f64, rx: f64, h: f64, ry: f64) -> Shape {
    cylf(cx, yb, rx, h, Some(ry), true)
}
fn cyln(cx: f64, yb: f64, rx: f64, h: f64) -> Shape {
    cylf(cx, yb, rx, h, None, false)
}
/// Lying cylinder (logs, kegs, cannon barrels): lit top, dark underside.
fn hcyl(x0: f64, x1: f64, cy: f64, ry: f64) -> Shape {
    sh(x0, cy - ry, x1, cy + ry, move |x, y| {
        if !(x0 <= x && x < x1) || (y - cy).abs() > ry {
            return None;
        }
        Some(pmin(4.6, pmax(1.0, 3.3 - 1.9 * (y - cy) / ry)))
    })
}
/// Filled polygon; shade = f(x, y) (k(v) for a constant).
fn poly(pts: Vec<(f64, f64)>, shade: impl Fn(f64, f64) -> f64 + 'static) -> Shape {
    let (mut x0, mut y0, mut x1, mut y1) = (pts[0].0, pts[0].1, pts[0].0, pts[0].1);
    for &(x, y) in &pts[1..] {
        x0 = pmin(x0, x);
        y0 = pmin(y0, y);
        x1 = pmax(x1, x);
        y1 = pmax(y1, y);
    }
    sh(x0, y0, x1, y1, move |x, y| {
        let mut inside = false;
        let n = pts.len();
        for j in 0..n {
            let ((xa, ya), (xb, yb)) = (pts[j], pts[(j + 1) % n]);
            if (ya > y) != (yb > y) && x < xa + (y - ya) * (xb - xa) / (yb - ya) {
                inside = !inside;
            }
        }
        if inside { Some(shade(x, y)) } else { None }
    })
}
fn k(v: f64) -> impl Fn(f64, f64) -> f64 + Copy + 'static {
    move |_, _| v
}
fn line(x0: f64, y0: f64, x1: f64, y1: f64, w: f64, shade: f64) -> Shape {
    let (dx, dy) = (x1 - x0, y1 - y0);
    let l2 = dx * dx + dy * dy;
    let l2 = if l2 == 0.0 { 1e-9 } else { l2 };
    sh(pmin(x0, x1) - w, pmin(y0, y1) - w, pmax(x0, x1) + w, pmax(y0, y1) + w, move |x, y| {
        let u = pmax(0.0, pmin(1.0, ((x - x0) * dx + (y - y0) * dy) / l2));
        if hypot(x - x0 - u * dx, y - y0 - u * dy) <= w / 2.0 + 0.01 { Some(shade) } else { None }
    })
}
fn ring(cx: f64, cy: f64, rx: f64, ry: f64, w: f64, shade: f64) -> Shape {
    sh(cx - rx - w, cy - ry - w, cx + rx + w, cy + ry + w, move |x, y| {
        let d = hypot((x - cx) / rx, (y - cy) / ry);
        if (d - 1.0).abs() * pmin(rx, ry) <= w / 2.0 { Some(shade) } else { None }
    })
}
/// Sway / wave: row y of the shape slides by dx(y) whole pixels (crisp, no resampling).
fn shift(s: Shape, dx: impl Fn(f64) -> i64 + 'static) -> Shape {
    let (x0, y0, x1, y1) = (s.x0 - 3.0, s.y0, s.x1 + 3.0, s.y1);
    Shape { x0, y0, x1, y1, f: s.f.clone(), shift: Some((Rc::new(s), Rc::new(dx))) }
}

// ---------------------------------------------------------------- painter

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct Pv {
    pub r: u32,
    pub i: i32,
}

/// A Python dict {(x, y): (ramp, index)}: insertion-ordered (deletes leave the order of the rest).
#[derive(Clone, Default)]
pub struct OMap {
    idx: Map<Key, usize>,
    ent: Vec<(Key, Pv, bool)>,
}
impl OMap {
    pub fn get(&self, k: &Key) -> Option<Pv> {
        self.idx.get(k).map(|&i| self.ent[i].1)
    }
    pub fn contains(&self, k: &Key) -> bool {
        self.idx.contains_key(k)
    }
    pub fn insert(&mut self, k: Key, v: Pv) {
        if let Some(&i) = self.idx.get(&k) {
            self.ent[i].1 = v;
        } else {
            self.idx.insert(k, self.ent.len());
            self.ent.push((k, v, true));
        }
    }
    pub fn remove(&mut self, k: &Key) {
        if let Some(i) = self.idx.remove(k) {
            self.ent[i].2 = false;
            if self.ent.len() > 4096 && self.ent.len() > 3 * self.idx.len() {
                let ent: Vec<_> = self.ent.drain(..).filter(|e| e.2).collect();
                self.ent = ent;
                for (j, e) in self.ent.iter().enumerate() {
                    self.idx.insert(e.0, j);
                }
            }
        }
    }
    pub fn iter(&self) -> impl Iterator<Item = (Key, Pv)> + '_ {
        self.ent.iter().filter(|e| e.2).map(|e| (e.0, e.1))
    }
    pub fn keys(&self) -> Vec<Key> {
        self.iter().map(|e| e.0).collect()
    }
    pub fn len(&self) -> usize {
        self.idx.len()
    }
    pub fn is_empty(&self) -> bool {
        self.idx.is_empty()
    }
    fn set_i(&mut self, k: Key, i: i32) {
        if let Some(&j) = self.idx.get(&k) {
            self.ent[j].1.i = i;
        }
    }
    fn set(&mut self, k: Key, r: u32, i: i32) {
        self.insert(k, Pv { r, i });
    }
    fn at(&self, k: Key) -> Pv {
        self.get(&k).expect("pixel")
    }
}

/// tex(x, y, i) -> a new index, or a pixel of another material (then drawn via put).
pub enum Tx {
    V(f64),
    M(&'static str, f64),
}
type TexF = Rc<dyn Fn(f64, f64, f64) -> Tx>;
type ClipF = Rc<dyn Fn(f64, f64, &OMap) -> bool>;
#[derive(Clone, Default)]
pub struct Dr {
    tex: Option<TexF>,
    i: Option<f64>,
    add: f64,
    glow: bool,
    clip: Option<ClipF>,
    plain: bool,
}
fn dr() -> Dr {
    Dr::default()
}
impl Dr {
    fn i(mut self, v: f64) -> Self {
        self.i = Some(v);
        self
    }
    fn add(mut self, v: f64) -> Self {
        self.add = v;
        self
    }
    fn glow(mut self) -> Self {
        self.glow = true;
        self
    }
    fn glowb(mut self, b: bool) -> Self {
        self.glow = b;
        self
    }
    fn plain(mut self) -> Self {
        self.plain = true;
        self
    }
    fn tex(mut self, f: impl Fn(f64, f64, f64) -> f64 + 'static) -> Self {
        self.tex = Some(Rc::new(move |x, y, i| Tx::V(f(x, y, i))));
        self
    }
    fn texm(mut self, f: impl Fn(f64, f64, f64) -> Tx + 'static) -> Self {
        self.tex = Some(Rc::new(f));
        self
    }
    fn texf(mut self, t: TexF) -> Self {
        self.tex = Some(t);
        self
    }
    fn texo(mut self, t: Option<TexF>) -> Self {
        self.tex = t;
        self
    }
    fn clip(mut self, f: impl Fn(f64, f64) -> bool + 'static) -> Self {
        self.clip = Some(Rc::new(move |x, y, _: &OMap| f(x, y)));
        self
    }
    fn clippx(mut self, f: impl Fn(f64, f64, &OMap) -> bool + 'static) -> Self {
        self.clip = Some(Rc::new(f));
        self
    }
}

/// Per-family surface: wood grain + knots, stone speckle, cloth twill.
fn micro(f: Fam, seed: i64, x: f64, y: f64, v: f64) -> f64 {
    match f {
        Fam::Wood => {
            if hk!(seed; fdiv(x, 4.0), fdiv(y, 4.0), 41) < 0.03 && fmod(x + y, 2.0) == 0.0 {
                return v - 1.3;
            }
            if hk!(seed; x, fdiv(y, 3.0), 42) < 0.06 { v - 0.8 } else { v }
        }
        Fam::Stone => {
            if hk!(seed; x, y, 43) < 0.09 {
                v - 0.8
            } else if hk!(seed; x, y, 44) < 0.04 {
                v + 0.6
            } else {
                v
            }
        }
        Fam::Cloth => {
            if fmod(x + y, 4.0) == 0.0 && fmod(fdiv(x, 2.0) + y, 2.0) == 0.0 { v - 0.7 } else { v }
        }
        _ => v,
    }
}

pub type A4 = (f64, f64, f64, f64);

#[derive(Clone, Default, Debug)]
pub struct Geo {
    pub x0: f64,
    pub x1: f64,
    pub wall_h: f64,
    pub door: Option<(f64, f64, f64)>,
    pub windows: Vec<A4>,
    pub ye: f64,
    pub yr: f64,
    pub dcx: f64,
    pub forge: Option<(f64, f64)>,
    pub chimney: Option<(f64, f64)>,
    pub flames: Option<Vec<(i32, i32)>>,
    pub embers: Option<Vec<(i32, i32)>>,
}

/// Pixels (x, y) -> (ramp, index) in local space: (0, 0) = feet point, y up is negative.
#[derive(Clone)]
pub struct P {
    pub seed: i64,
    pub t: i64,
    pub n: i64,
    pub px: OMap,
    pub glow: Set<Key>,
    pub fam: Map<Key, Fam>,
    pub shadows: Vec<A4>,
    pub decal: Map<Key, Rgb>,
    pub lights: Vec<(f64, f64, f64)>,
    pub ox: f64,
    pub oy: f64,
    pub attach: HashMap<&'static str, A4>,
    pub seam: Option<(i32, i32)>,
    pub geo: Option<Geo>,
    ops: Option<Vec<Key>>,
}

impl P {
    pub fn new(seed: i64, t: i64, n: i64) -> P {
        P { seed, t, n, px: OMap::default(), glow: Set::default(), fam: Map::default(), shadows: vec![], decal: Map::default(),
            lights: vec![], ox: 0.0, oy: 0.0, attach: HashMap::new(), seam: None, geo: None, ops: None }
    }
    fn ph(&self) -> f64 {
        TAU * self.t as f64 / N_ANIM as f64
    }
    fn r(&self, k: &[f64]) -> f64 {
        hh(self.seed, k)
    }
    fn g(&self) -> &Geo {
        self.geo.as_ref().unwrap()
    }
    fn gm(&mut self) -> &mut Geo {
        self.geo.as_mut().unwrap()
    }
    fn put<'a>(&mut self, x: f64, y: f64, m: impl Into<M<'a>>, i: f64, glow: bool) {
        self.put_f(x, y, m.into(), i, glow, None)
    }
    fn put_f(&mut self, x: f64, y: f64, m: M, i: f64, glow: bool, f: Option<Fam>) {
        let (r, f) = match m {
            M::K(k) => (mat(k), f.or(fam(k))),
            M::R(r) => (r, f),
        };
        let k = ((x + self.ox).floor() as i32, (y + self.oy).floor() as i32);
        let i = (i + 0.5).floor();
        let top = rlen(r) - 1;
        let i = if i < 0.0 { 0 } else if i > top as f64 { top } else { i as i32 };
        self.px.insert(k, Pv { r, i });
        if glow {
            self.glow.insert(k);
        } else {
            self.glow.remove(&k);
        }
        match f {
            Some(f) => {
                self.fam.insert(k, f);
            }
            None => {
                self.fam.remove(&k);
            }
        }
        if let Some(o) = &mut self.ops {
            o.push(k);
        }
    }
    fn remove(&mut self, k: Key) {
        self.px.remove(&k);
        self.glow.remove(&k);
        self.fam.remove(&k);
    }
    fn draw<'a>(&mut self, s: Shape, m: impl Into<M<'a>>) {
        self.dw(s, m, dr())
    }
    fn dw<'a>(&mut self, s: Shape, m: impl Into<M<'a>>, o: Dr) {
        let m = m.into();
        if let Some((inner, dx)) = &s.shift {
            let kp = (std::mem::take(&mut self.px), std::mem::take(&mut self.glow), std::mem::take(&mut self.fam));
            self.dw((**inner).clone(), m, o);
            let got = (std::mem::replace(&mut self.px, kp.0), std::mem::replace(&mut self.glow, kp.1),
                       std::mem::replace(&mut self.fam, kp.2));
            for ((x, y), v) in got.0.iter() {
                let nk = (x + dx(y as f64 - self.oy) as i32, y);
                self.px.insert(nk, v);
                if got.1.contains(&(x, y)) {
                    self.glow.insert(nk);
                } else {
                    self.glow.remove(&nk);
                }
                match got.2.get(&(x, y)) {
                    Some(&f) => {
                        self.fam.insert(nk, f);
                    }
                    None => {
                        self.fam.remove(&nk);
                    }
                }
            }
            return;
        }
        let fm = if o.plain { None } else { m.fam() };
        let r = m.rid();
        let top = rlen(r) - 1;
        let (seed, ox, oy) = (self.seed, self.ox, self.oy);
        for y in (s.y0.floor() as i64 - 1)..(s.y1.ceil() as i64 + 1) {
            for x in (s.x0.floor() as i64 - 1)..(s.x1.ceil() as i64 + 1) {
                let (xf, yf) = (x as f64, y as f64);
                if let Some(c) = &o.clip {
                    if !c(xf, yf, &self.px) {
                        continue;
                    }
                }
                let Some(v) = (s.f)(xf + 0.5, yf + 0.5) else { continue };
                let mut v = o.i.unwrap_or(v) + o.add;
                if let Some(t) = &o.tex {
                    match t(xf, yf, v) {
                        Tx::M(km, i) => {
                            self.put_f(xf, yf, M::K(km), i, o.glow, None);
                            continue;
                        }
                        Tx::V(nv) => v = nv,
                    }
                }
                if let Some(f) = fm {
                    v = micro(f, seed, xf, yf, v);
                }
                let kk = ((xf + ox).floor() as i32, (yf + oy).floor() as i32);
                let vi = (v + 0.5).floor();
                let vi = if vi < 0.0 { 0 } else if vi > top as f64 { top } else { vi as i32 };
                self.px.insert(kk, Pv { r, i: vi });
                if o.glow {
                    self.glow.insert(kk);
                } else {
                    self.glow.remove(&kk);
                }
                match fm {
                    Some(f) => {
                        self.fam.insert(kk, f);
                    }
                    None => {
                        self.fam.remove(&kk);
                    }
                }
                if let Some(ops) = &mut self.ops {
                    ops.push(kk);
                }
            }
        }
    }
    fn shadow(&mut self, cx: f64, cy: f64, rx: f64, ry: f64) {
        self.shadows.push((cx + 2.0 + self.ox, cy + self.oy, rx, ry));
    }
    /// Animated flame tongue (glows: no outline) + an ember. Loops over N_ANIM frames.
    fn flame(&mut self, cx: f64, by: f64, w: f64, h: f64, k: f64, light: bool) {
        let ph = self.ph();
        if light {
            self.lights.push((cx + self.ox, by - h * 0.5 + self.oy, pmax(1.5, h / 5.0)));
        }
        let h = h * (1.0 + 0.14 * (ph * 2.0 + k).sin());
        let fr = fire();
        for y in ((by - h - 1.0).floor() as i64)..((by.ceil()) as i64 + 1) {
            let yf = y as f64;
            let u = (by - yf - 0.5) / h;
            if !(0.0 <= u && u <= 1.0) {
                continue;
            }
            let sway = (ph + k * 1.7 + u * 2.6).sin() * u * w * 0.3;
            let hw = w / 2.0 * pw(1.0 - u, 0.7) * pmin(1.0, 0.6 + u * 2.4) * (1.0 + 0.1 * (ph * 2.0 + k + u * 5.0).sin());
            for x in ((cx - w).floor() as i64)..((cx + w).ceil() as i64 + 1) {
                let d = (x as f64 + 0.5 - cx - sway).abs() / pmax(hw, 0.01);
                if d <= 1.0 {
                    let q = pmax(d, u);
                    let i = if q < 0.35 { 0.0 } else if q < 0.62 { 1.0 } else if q < 0.85 { 2.0 } else { 3.0 };
                    self.put(x as f64, yf, fr, i, true);
                }
            }
        }
        let e = fmod(self.t as f64 + k * 3.0, N_ANIM as f64);
        self.put(cx + (k * 3.0 + e).sin() * w * 0.4, by - h - 1.0 - e * 1.2, fr, 1.0 + fdiv(e, 3.0), true);
    }
    fn rivets(&mut self, pts: &[(f64, f64)], m: &str) {
        for &(x, y) in pts {
            self.put(x, y, m, 5.0, false);
            self.put(x, y + 1.0, m, 1.0, false);
        }
    }
    fn att(&mut self, kv: &[(&'static str, A4)]) {
        for &(k, v) in kv {
            self.attach.insert(k, v);
        }
    }
    fn pxi(&self, k: Key) -> i32 {
        self.px.at(k).i
    }
    fn solid_k(&self, k: &Key) -> bool {
        self.px.contains(k) && !self.glow.contains(k)
    }
}

// ---------------------------------------------------------------- textures

fn t_speckle(seed: i64, amt: f64) -> TexF {
    Rc::new(move |x, y, i| {
        Tx::V(if hk!(seed; x, y) < amt { i - 1.0 } else if hk!(seed; y, x) < amt * 0.5 { i + 1.0 } else { i })
    })
}
/// Plank seams every `every` px (vertical if ax is set, horizontal if ay is set) with a lit edge after each seam.
fn t_planks(ax: Option<f64>, ay: Option<f64>, every: f64, shift: f64) -> TexF {
    Rc::new(move |x, y, i| {
        let kk = (match ax {
            Some(a) => x - a,
            None => y - ay.unwrap(),
        }) + shift;
        let m = fmod(kk, every);
        Tx::V(if m == 0.0 { i - 1.4 } else if m == 1.0 { i + 0.6 } else { i })
    })
}
fn planks_x(ax: f64, every: f64) -> TexF {
    t_planks(Some(ax), None, every, 0.0)
}
fn planks_y(ay: f64, every: f64) -> TexF {
    t_planks(None, Some(ay), every, 0.0)
}
/// Courses of blocks: dark mortar, lit block tops, varied faces.
fn t_stone(seed: i64, x0: f64, y0: f64, rh: f64, bl: f64) -> TexF {
    Rc::new(move |x, y, i| {
        let (lx, ly) = (x - x0, y - y0);
        let row = fdiv(ly, rh);
        let off = (hk!(seed; row, 7) * bl).trunc();
        let col = fdiv(lx + off, bl);
        if fmod(ly, rh) == 0.0 || fmod(lx + off, bl) == 0.0 {
            return Tx::V(i - 1.6);
        }
        let v = hk!(seed; row, col);
        Tx::V(i + (if fmod(ly, rh) == 1.0 { 1.0 } else { 0.0 }) + (if v < 0.22 { -1.0 } else if v > 0.86 { 0.6 } else { 0.0 }))
    })
}
fn t_brick(seed: i64, x0: f64, y0: f64) -> TexF {
    Rc::new(move |x, y, i| {
        let (lx, ly) = (x - x0, y - y0);
        let off = if fmod(fdiv(ly, 4.0), 2.0) != 0.0 { 4.0 } else { 0.0 };
        if fmod(ly, 4.0) == 0.0 || fmod(lx + off, 9.0) == 0.0 {
            return Tx::M("mortar", i - 0.6);
        }
        Tx::V(i + if hk!(seed; fdiv(ly, 4.0), fdiv(lx + off, 9.0)) < 0.25 { -1.0 } else { 0.0 })
    })
}
fn t_log(y0: f64, rh: f64) -> TexF {
    Rc::new(move |_x, y, i| {
        let kk = fmod(y - y0, rh);
        Tx::V(i + if kk == 0.0 { -2.0 } else if kk == 1.0 { 1.0 } else if kk == rh - 1.0 { -1.0 } else { 0.0 })
    })
}
/// Hanging cloth: soft vertical folds.
fn t_folds(x0: f64, every: f64) -> TexF {
    Rc::new(move |x, _y, i| {
        let m = fmod(x - x0, every);
        Tx::V(i + if m == 1.0 { 0.7 } else if m == every - 1.0 { -0.8 } else { 0.0 })
    })
}
fn t_roof(kind: &str, seed: i64, y0: f64) -> TexF {
    match kind {
        "thatch" => Rc::new(move |x, y, i| {
            let kk = fmod(y - y0, 9.0);
            Tx::V(i + if kk == 8.0 { -1.5 } else if hk!(seed; x, fdiv(y - y0, 3.0)) < 0.25 { -0.8 } else if kk < 2.0 { 0.6 } else { 0.0 })
        }),
        "tile" => Rc::new(move |x, y, i| {
            let kk = fmod(y - y0, 5.0);
            let off = if fmod(fdiv(y - y0, 5.0), 2.0) != 0.0 { 3.0 } else { 0.0 };
            Tx::V(i + if kk == 4.0 { -1.6 } else if fmod(x + off, 6.0) == 0.0 { -1.0 } else if kk == 0.0 { 0.8 } else { 0.0 })
        }),
        "slate" => Rc::new(move |x, y, i| {
            let (kk, row) = (fmod(y - y0, 4.0), fdiv(y - y0, 4.0));
            let off = (hk!(seed; row) * 8.0).trunc();
            Tx::V(i + if kk == 3.0 {
                -1.5
            } else if fmod(x + off, 8.0) == 0.0 {
                -1.0
            } else if hk!(seed; row, fdiv(x + off, 8.0)) < 0.2 {
                -0.6
            } else {
                0.0
            })
        }),
        _ => Rc::new(move |x, y, i| {
            let (kk, row) = (fmod(y - y0, 6.0), fdiv(y - y0, 6.0));
            let off = (hk!(seed; row) * 7.0).trunc();
            Tx::V(i + if kk == 5.0 { -1.6 } else if fmod(x + off, 7.0) == 0.0 { -1.2 } else if kk == 0.0 { 0.7 } else { 0.0 })
        }),
    }
}

// ---------------------------------------------------------------- pixel-set helpers (states + traits)

fn bounds(px: &OMap) -> (i32, i32, i32, i32) {
    let (mut x0, mut y0, mut x1, mut y1) = (i32::MAX, i32::MAX, i32::MIN, i32::MIN);
    for ((x, y), _) in px.iter() {
        x0 = x0.min(x);
        y0 = y0.min(y);
        x1 = x1.max(x);
        y1 = y1.max(y);
    }
    (x0, y0, x1, y1)
}
fn bb(p: &P) -> (f64, f64, f64, f64) {
    if p.px.is_empty() {
        return (0.0, 0.0, 0.0, 0.0);
    }
    let (a, b, c, d) = bounds(&p.px);
    (a as f64, b as f64, c as f64, d as f64)
}
fn solid(p: &P) -> Vec<Key> {
    let mut v: Vec<Key> = p.px.iter().map(|e| e.0).filter(|k| !p.glow.contains(k)).collect();
    v.sort();
    v
}
fn top_edges(p: &P) -> Vec<Key> {
    let mut v: Vec<Key> =
        p.px.iter().map(|e| e.0).filter(|&(x, y)| !p.px.contains(&(x, y - 1)) && !p.glow.contains(&(x, y))).collect();
    v.sort();
    v
}
fn bottom_edges(p: &P, above: i32) -> Vec<Key> {
    let mut v: Vec<Key> = p.px.iter().map(|e| e.0)
        .filter(|&(x, y)| !p.px.contains(&(x, y + 1)) && !p.glow.contains(&(x, y)) && y < above).collect();
    v.sort();
    v
}
/// Smooth value noise 0..1 (patches of moss, rust, rot).
fn vn(seed: i64, x: f64, y: f64, sc: f64) -> f64 {
    let (gx, gy) = (x / sc, y / sc);
    let (ix, iy) = (gx.floor(), gy.floor());
    let (fx, fy) = (gx - ix, gy - iy);
    let a = hk!(seed; ix, iy, 99);
    let b = hk!(seed; ix + 1.0, iy, 99);
    let c = hk!(seed; ix, iy + 1.0, 99);
    let d = hk!(seed; ix + 1.0, iy + 1.0, 99);
    (a * (1.0 - fx) + b * fx) * (1.0 - fy) + (c * (1.0 - fx) + d * fx) * fy
}
fn patch(p: &mut P, m: &str, amt: f64, sc: f64, salt: i64, only: Option<&Set<Key>>, add: f64) {
    for (x, y) in solid(p) {
        if only.is_none_or(|o| o.contains(&(x, y))) && vn(p.seed + salt, x as f64, y as f64, sc) < amt {
            let i = p.pxi((x, y));
            p.put(x as f64, y as f64, m, i as f64 + add, false);
        }
    }
}
fn darken(p: &mut P, d: i32) {
    for k in solid(p) {
        let v = p.px.at(k);
        p.px.set_i(k, 0.max(v.i - d));
    }
}

pub const ATTACH: [&str; 7] = ["front", "top", "lock", "eyes", "mouth", "seal", "base"];

/// Attach point (cx, cy, half w, half h) in local px where traits land.
fn at(p: &P, key: &str) -> A4 {
    if let Some(&v) = p.attach.get(key) {
        return v;
    }
    if key == "seal" {
        return at(p, "front");
    }
    let (x0, y0, x1, y1) = bb(p);
    let (hw, hh_, cx) = ((x1 - x0) / 2.0, (y1 - y0) / 2.0, (x0 + x1) / 2.0);
    match key {
        "front" => (cx, y0 + (y1 - y0) * 0.55, hw, hh_),
        "top" => (cx, y0, hw, 2.0),
        "lock" => (cx, y0 + (y1 - y0) * 0.6, hw, hh_),
        "eyes" => (cx, y0 + (y1 - y0) * 0.3, hw, hh_),
        "mouth" => (cx, y0 + (y1 - y0) * 0.4, hw, hh_),
        _ => (0.0, 0.0, hw, 2.0),
    }
}

#[allow(clippy::too_many_arguments)]
fn crack(p: &mut P, n: i64, m: M, i: f64, glow: bool, salt: i64, length: i64) {
    let pts = solid(p);
    if pts.is_empty() {
        return;
    }
    let (_, y0, _, y1) = bb(p);
    for kk in 0..n {
        let (mut x, mut y) = pts[(pr!(p; kk, salt, 1) * pts.len() as f64) as usize];
        y = y.min((y0 + fdiv(y1 - y0, 2.0)) as i32);
        for j in 0..length {
            if p.px.contains(&(x, y)) {
                p.put_f(x as f64, y as f64, m, i, glow, None);
                if !glow && p.px.contains(&(x + 1, y)) && !p.glow.contains(&(x + 1, y)) {
                    let v = p.px.at((x + 1, y));
                    p.px.set_i((x + 1, y), (rlen(v.r) - 1).min(v.i + 1));
                }
            }
            let r = pr!(p; kk, j, salt, 2);
            x += if r < 0.3 { -1 } else if r > 0.7 { 1 } else { 0 };
            y += 1;
        }
    }
}

const RUNES: [[&str; 5]; 6] = [["010", "111", "010", "010", "010"], ["101", "101", "010", "101", "101"],
    ["110", "101", "110", "101", "110"], ["111", "100", "111", "001", "111"], ["010", "101", "111", "101", "101"],
    ["100", "110", "101", "110", "100"]];

fn glyphs(p: &mut P, ramp: u32, n: i64, salt: i64) {
    let (cx, cy, _, _) = at(p, "front");
    for kk in 0..n {
        let gx = rnd(cx - (n - 1) as f64 * 3.0 + kk as f64 * 6.0 - 1.0) as i32;
        let gy = rnd(cy - 3.0 + (kk % 2) as f64 * 2.0) as i32;
        let g = RUNES[(pr!(p; kk, salt, 3) * RUNES.len() as f64) as usize];
        let mut on = vec![];
        for (j, row) in g.iter().enumerate() {
            for (i, c) in row.chars().enumerate() {
                if c == '1' {
                    on.push((gx + i as i32, gy + j as i32));
                }
            }
        }
        if on.iter().all(|q| p.px.contains(q)) {
            for q in on {
                let v = 4.0 + b2f((p.t + kk).rem_euclid(4) < 2);
                p.put(q.0 as f64, q.1 as f64, ramp, v, true);
            }
        }
    }
}

#[allow(clippy::too_many_arguments)]
fn motes(p: &mut P, ramp: u32, n: i64, rise: f64, spread: f64, idx: &[f64], salt: i64, period: i64) {
    let (x0, y0, x1, y1) = bb(p);
    let w = (x1 - x0) * spread;
    for kk in 0..n {
        let ph = (p.t + kk * 3 + (pr!(p; kk, salt) * period as f64) as i64).rem_euclid(period);
        let x = (x0 + x1) / 2.0 - w / 2.0 + pr!(p; kk, salt, 5) * w + (ph as f64 + kk as f64).sin() * 0.8;
        let y = y0 + (y1 - y0) * (0.2 + 0.6 * pr!(p; kk, salt, 6)) - ph as f64 * rise * 2.0;
        let j = ((idx.len() - 1) as i64).min(ph * idx.len() as i64 / period);
        p.put(x, y, ramp, idx[j as usize], true);
    }
}

fn webs(p: &mut P, n: usize) {
    let (x0, _, x1, _) = bb(p);
    let w = web();
    for &(c, sx) in [(x0, 1.0), (x1, -1.0)].iter().take(n) {
        let col: Vec<i32> = p.px.iter().map(|e| e.0).filter(|&(x, y)| x as f64 == c + sx && !p.glow.contains(&(x, y))).map(|k| k.1).collect();
        if col.is_empty() {
            continue;
        }
        let (cy, rr) = (*col.iter().min().unwrap() as f64, 6 + n as i64);
        for a in [0.0f64, 0.5, 1.0, 1.45] {
            for j in 0..rr {
                let q = (rnd(c + sx * (1.0 + j as f64 * a.cos())) as i32, rnd(cy + j as f64 * a.sin()) as i32);
                if p.px.contains(&q) {
                    p.put(q.0 as f64, q.1 as f64, w, 0.0, true);
                }
            }
        }
        for r2 in [3.0f64, 6.0] {
            for kk in 0..8 {
                let a = kk as f64 / 7.0 * 1.45;
                let q = (rnd(c + sx * (1.0 + r2 * a.cos())) as i32, rnd(cy + r2 * a.sin()) as i32);
                if p.px.contains(&q) && (q.0 + q.1).rem_euclid(2) == 0 {
                    p.put(q.0 as f64, q.1 as f64, w, 0.0, true);
                }
            }
        }
    }
}

#[allow(clippy::too_many_arguments)]
fn eyes(p: &mut P, cx: f64, cy: f64, blink: bool, look: f64, gap: f64, m: u32, pupil: u32) {
    let vd = void();
    for ex in [cx - gap, cx + gap - 2.0] {
        let ex = rnd(ex);
        if blink {
            for dx in 0..3 {
                p.put(ex + dx as f64, cy, vd, 0.0, true);
            }
            continue;
        }
        for dx in 0..3 {
            p.put(ex + dx as f64, cy - 1.0, vd, 0.0, true);
            for dy in [0.0, 1.0] {
                p.put(ex + dx as f64, cy + dy, m, 0.0, true);
            }
        }
        p.put(ex + 1.0 + look, cy, pupil, 0.0, true);
        p.put(ex + 1.0 + look, cy + 1.0, pupil, 0.0, true);
    }
}

fn drips(p: &mut P, m: M, n: i64, salt: i64, fall: bool) {
    let edges = bottom_edges(p, -3);
    for kk in 0..n.min(edges.len() as i64) {
        let (x, y) = edges[(pr!(p; kk, salt, 7) * edges.len() as f64) as usize];
        p.put_f(x as f64, (y + 1) as f64, m, 3.0, true, None);
        if fall {
            let d = (p.t + kk * 3).rem_euclid(N_ANIM);
            if y as i64 + 2 + d * 2 < 0 {
                p.put_f(x as f64, (y as i64 + 2 + d * 2) as f64, m, 4.0, true, None);
            }
        }
    }
}

// ---------------------------------------------------------------- states

/// pyhash of a ramp (a tuple of rgb tuples): for CPython set order of ramps.
fn ramp_hash(r: &u32) -> i64 {
    let v: Vec<i64> = rget(*r).iter().map(|c| pyhash_ints(&[c[0] as i64, c[1] as i64, c[2] as i64])).collect();
    pyhash_tuple(&v)
}
/// max(set(rub), key=rub.count): the first most common in CPython set order.
fn most_common(rub: &[u32]) -> u32 {
    let order = py_set_order(rub, ramp_hash);
    let mut cnt: HashMap<u32, usize> = HashMap::new();
    for r in rub {
        *cnt.entry(*r).or_default() += 1;
    }
    let mut best = order[0];
    for r in &order[1..] {
        if cnt[r] > cnt[&best] {
            best = *r;
        }
    }
    best
}

fn broken(p: &mut P, keep: f64) {
    if p.px.is_empty() {
        return;
    }
    let (x0, y0, x1, y1) = bounds(&p.px);
    let (h, cx) = ((y1 - y0 + 1) as f64, (x0 + x1) as f64 / 2.0);
    let base = y0 as f64 + h * (1.0 - keep);
    let mut rub: Vec<u32> = p.px.iter().filter(|e| !p.glow.contains(&e.0)).map(|e| e.1.r).collect();
    if rub.is_empty() {
        rub.push(mat("stone"));
    }
    let m = most_common(&rub);
    for (x, y) in p.px.keys() {
        let u = x as f64 / 7.0;
        let n = pr!(p; u.floor(), 3) * (1.0 - fmod(u, 1.0)) + pr!(p; u.floor() + 1.0, 3) * fmod(u, 1.0);
        if (y as f64) < base + (n - 0.5) * h * 0.3 + b2f(pr!(p; x, 4) < 0.3) * 2.0 + (x as f64 - cx) * 0.35 {
            p.remove((x, y));
        }
    }
    for kk in 0..(3 + (pr!(p; 9) * 3.0) as i64) {
        let side = if kk % 2 != 0 { -1.0 } else { 1.0 };
        let bxx = cx + side * ((x1 - x0) as f64 / 2.0 + 1.0 + pr!(p; kk, 1) * 6.0);
        let s = ball1(bxx, -2.0, 2.0 + pr!(p; kk, 2) * 2.0, 1.5 + pr!(p; kk, 3));
        p.draw(s, m);
    }
}

fn snowy(p: &mut P, amt: f64) {
    for (x, y) in top_edges(p) {
        if pr!(p; x, y, 0) > amt {
            continue;
        }
        p.put(x as f64, y as f64, SNOW, 5.0, false);
        if p.px.contains(&(x, y + 1)) && !p.glow.contains(&(x, y + 1)) && pr!(p; x, y, 1) < 0.6 {
            p.put(x as f64, (y + 1) as f64, SNOW, 4.0, false);
        }
        if pr!(p; x, y, 2) < 0.3 {
            p.put(x as f64, (y - 1) as f64, SNOW, 5.0, false);
        }
    }
}

fn mossy(p: &mut P, l: i64) {
    if p.px.is_empty() {
        return;
    }
    let y1 = bounds(&p.px).3;
    let lf = l as f64;
    for (x, y) in top_edges(p) {
        if pr!(p; x, y, 4) < 0.35 + 0.15 * lf {
            p.put(x as f64, y as f64, MOSS, 3.0 + b2f(pr!(p; x, y, 5) < 0.4), false);
            if p.px.contains(&(x, y + 1)) && pr!(p; x, y, 6) < 0.2 + 0.12 * lf {
                p.put(x as f64, (y + 1) as f64, MOSS, 2.0, false);
            }
        }
    }
    for (x, y) in p.px.keys() {
        if (y as i64) > y1 as i64 - 3 - 2 * l && !p.glow.contains(&(x, y)) && pr!(p; x, y, 7) < 0.1 * lf {
            p.put(x as f64, y as f64, MOSS, 2.0 + b2f(pr!(p; x, y, 8) < 0.5), false);
        }
    }
}

fn bloody(p: &mut P, n: i64, m: &str, pool: bool) {
    let pts = solid(p);
    if pts.is_empty() {
        return;
    }
    for kk in 0..n {
        let (cx, cy) = pts[(pr!(p; kk, 11) * pts.len() as f64) as usize];
        let rr = 1.2 + pr!(p; kk, 12) * 1.6;
        for y in (cy - 3)..(cy + 7) {
            for x in (cx - 3)..(cx + 4) {
                let hit = hypot((x - cx) as f64, (y - cy) as f64) <= rr || (x == cx && cy < y && y as i64 <= cy as i64 + 2 + kk);
                if p.px.contains(&(x, y)) && !p.glow.contains(&(x, y)) && hit && pr!(p; x, y, 13) < 0.85 {
                    p.put(x as f64, y as f64, m, 1.0 + b2f(pr!(p; x, y, 14) < 0.4), false);
                }
            }
        }
    }
    if pool {
        let r = rget(mat(m));
        for y in -2..4 {
            for x in -8..12 {
                if pw((x as f64 - 2.0) / (6 + n) as f64, 2.0) + pw((y as f64 - 0.5) / 2.4, 2.0) <= 1.0 {
                    p.decal.insert((x, y), r[(1 + (x + y).rem_euclid(2)) as usize]);
                }
            }
        }
    }
}

fn burning(p: &mut P, l: i64) {
    if p.px.is_empty() {
        return;
    }
    let lf = l as f64;
    for (x, y) in solid(p) {
        let v = p.px.at((x, y));
        if hk!(p.seed; fdiv(x as f64, 3.0), fdiv(y as f64, 3.0), 21) < 0.04 * lf {
            p.put(x as f64, y as f64, CHAR, 1.0, false);
        } else {
            let f = p.fam.get(&(x, y)).copied();
            p.put_f(x as f64, y as f64, M::R(v.r), v.i as f64 - 1.0, false, f);
        }
    }
    let mut tops: std::collections::BTreeMap<i32, i32> = Default::default();
    for (x, y) in top_edges(p) {
        let e = tops.entry(x).or_insert(y);
        *e = (*e).min(y);
    }
    let xs: Vec<i32> = tops.keys().copied().collect();
    let start = (pr!(p; 22) * 4.0) as usize;
    let step = 3.max(10 - 2 * l) as usize;
    for (kk, &x) in xs.iter().skip(start).step_by(step).enumerate() {
        let kf = kk as f64;
        p.flame(x as f64 + 0.5, (tops[&x] + 3) as f64, 4.0 + pr!(p; kk, 23) * 2.0 + lf, (5.0 + pr!(p; kk, 24) * 5.0) * (0.6 + 0.3 * lf),
                kf, kk % 3 == 0);
    }
}

const STATE_ORDER: [&str; 3] = ["broken", "mossy", "snowy"];
fn run_state(p: &mut P, st: &str) {
    match st {
        "broken" => broken(p, 0.55),
        "mossy" => mossy(p, 2),
        _ => snowy(p, 1.0),
    }
}

// ---------------------------------------------------------------- finishing + assembly

const N4: [(i32, i32); 4] = [(1, 0), (-1, 0), (0, 1), (0, -1)];
pub type Lay = Map<Key, Px>;

struct Fin<'a> {
    p: &'a P,
    wear: f64,
    sh: Map<Key, Px>,
    ramps: Vec<Rc<Vec<Rgb>>>,
}
impl Fin<'_> {
    fn chipped(&self, kk: Key) -> bool {
        let (x, y) = kk;
        let px = &self.p.px;
        self.wear != 0.0 && y < -2 && matches!(self.p.fam.get(&kk), Some(Fam::Wood) | Some(Fam::Stone))
            && (!px.contains(&(x + 1, y)) as i32 + !px.contains(&(x - 1, y)) as i32 + !px.contains(&(x, y + 1)) as i32
                + !px.contains(&(x, y - 1)) as i32) >= 2
            && hk!(self.p.seed; x, y, 77) < self.wear * 6.0
    }
    fn solid(&self, kk: Key) -> bool {
        self.p.px.contains(&kk) && !self.chipped(kk)
    }
    fn cell(&self, q: Key) -> Option<Px> {
        let (x, y) = q;
        let p = self.p;
        if self.solid(q) {
            let v = p.px.at(q);
            let m = &self.ramps[v.r as usize];
            let mut i = v.i;
            if p.glow.contains(&q) {
                let c = m[i as usize];
                return Some([c[0], c[1], c[2], 255]);
            }
            if y >= -2 && !self.solid((x, y + 1)) {
                i = 0.max(i - 1);
            }
            if matches!(p.fam.get(&q), Some(Fam::Metal) | Some(Fam::Glass))
                && (i >= 3 && !self.solid((x - 1, y)) && !self.solid((x, y - 1)) || i == 5 && hk!(p.seed; x, y, 78) < 0.35) {
                let c = m[5.min(m.len() - 1)];
                let f = |v: u8| rnd(v as f64 + (255.0 - v as f64) * 0.7) as u8;
                return Some([f(c[0]), f(c[1]), f(c[2]), 255]);
            }
            let c = m[i as usize];
            return Some([c[0], c[1], c[2], 255]);
        }
        if let Some((a, b)) = p.seam {
            if !(a <= x && x <= b) {
                return match p.decal.get(&q) {
                    Some(c) => Some([c[0], c[1], c[2], 255]),
                    None => self.sh.get(&q).copied(),
                };
            }
        }
        for (dx, dy) in N4 {
            let n = (x - dx, y - dy);
            if !p.glow.contains(&n) && self.solid(n) {
                let c = dark(self.ramps[p.px.at(n).r as usize][0]);
                return Some([c[0], c[1], c[2], 255]);
            }
        }
        if let Some(c) = p.decal.get(&q) {
            return Some([c[0], c[1], c[2], 255]);
        }
        self.sh.get(&q).copied()
    }
}

/// Frame 0 of a building, kept to re-finish only the pixels near what later frames change.
struct Fin0 {
    sh: Map<Key, Px>,
    dec: Map<Key, Rgb>,
    wear: f64,
    out: Lay,
}

fn shadows_of(p: &P) -> Map<Key, Px> {
    let mut sh: Map<Key, Px> = Map::default();
    for &(cx, cy, rx, ry) in &p.shadows {
        for y in ((cy - ry).floor() as i32)..((cy + ry).ceil() as i32 + 1) {
            for x in ((cx - rx).floor() as i32)..((cx + rx).ceil() as i32 + 1) {
                let d = pw((x as f64 + 0.5 - cx) / rx, 2.0) + pw((y as f64 + 0.5 - cy) / ry, 2.0);
                if d <= 1.0 && sh.get(&(x, y)) != Some(&SHADOW_CORE) {
                    sh.insert((x, y), if d < 0.4 { SHADOW_CORE } else { SHADOW });
                }
            }
        }
    }
    sh
}

/// Corner chips, contact darkening, speculars, outer outline, two-tone shadow -> {(x, y): rgba}.
fn finish(p: &P, wear: f64) -> Lay {
    let f = Fin { p, wear, sh: shadows_of(p), ramps: rall() };
    let mut cand: Set<Key> = f.sh.keys().copied().collect();
    cand.extend(p.decal.keys().copied());
    for ((x, y), _) in p.px.iter() {
        cand.extend([(x, y), (x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]);
    }
    let mut out = Lay::default();
    for q in cand {
        if let Some(c) = f.cell(q) {
            out.insert(q, c);
        }
    }
    out
}

/// A later building frame: frame 0's finish with only the pixels within 2 px of `changed` (+ decal changes) redone,
/// exactly as props.py does it (a full finish when the shadows or wear differ).
fn refinish(p: &P, wear: f64, b: &Fin0, changed: &Set<Key>) -> Lay {
    let f = Fin { p, wear, sh: shadows_of(p), ramps: rall() };
    if !(b.sh == f.sh && b.wear == wear) {
        return finish(p, wear);
    }
    let mut out = b.out.clone();
    let mut ch: Set<Key> = changed.clone();
    for (k, v) in &p.decal {
        if b.dec.get(k) != Some(v) {
            ch.insert(*k);
        }
    }
    for k in b.dec.keys() {
        if !p.decal.contains_key(k) {
            ch.insert(*k);
        }
    }
    let mut region: Set<Key> = Set::default();
    for &(x, y) in &ch {
        for dy in -2i32..=2 {
            for dx in (-2 + dy.abs())..(3 - dy.abs()) {
                region.insert((x + dx, y + dy));
            }
        }
    }
    for q in region {
        match f.cell(q) {
            Some(c) => {
                out.insert(q, c);
            }
            None => {
                out.remove(&q);
            }
        }
    }
    out
}

/// Placed frames: every frame is the same size; anchor = the feet point.
#[derive(Clone, Debug)]
pub struct Sprite {
    pub images: Vec<Grid>,
    pub frames: usize,
    pub footprint: (i64, i64),
    pub anchor: (i64, i64),
    pub tile_origin: (i64, i64),
}

fn assemble(layers: &[Lay], fw: i64, fh: i64) -> Sprite {
    let (mut minx, mut maxx, mut miny, mut maxy) = (i32::MAX, i32::MIN, i32::MAX, i32::MIN);
    let mut any = false;
    for lay in layers.iter().filter(|l| !l.is_empty()) {
        any = true;
        for &(x, y) in lay.keys() {
            minx = minx.min(x);
            maxx = maxx.max(x);
            miny = miny.min(y);
            maxy = maxy.max(y);
        }
    }
    if !any {
        (minx, maxx, miny, maxy) = (0, 0, 0, 0);
    }
    let half = (-minx as i64).max(maxx as i64 + 1).max(fw * TILE / 2);
    let (top, bot) = ((-miny as i64).max(fh * TILE - PAD), (maxy as i64 + 1).max(PAD));
    let (w, h) = (2 * half, top + bot);
    let images: Vec<Grid> = layers.iter().map(|lay| {
        let mut g = Grid::new(w as usize, h as usize);
        for (&(x, y), c) in lay {
            g.set((x as i64 + half) as usize, (y as i64 + top) as usize, *c);
        }
        g
    }).collect();
    Sprite { frames: images.len(), images, footprint: (fw, fh), anchor: (half, top), tile_origin: (half - fw * TILE / 2, top - fh * TILE + PAD) }
}

/// Hug the prop's mask with an effect.py aura (glow, smoke, sparks, bubbles ...): called, not copied.
fn apply_fx(lay: &mut Lay, body: &[Key], tags: &[String], t: i64, n: i64, seed: i64) {
    if body.is_empty() {
        return;
    }
    let (mut x0, mut y0, mut xm, mut ym) = (i32::MAX, i32::MAX, i32::MIN, i32::MIN);
    for &(x, y) in lay.keys() {
        x0 = x0.min(x);
        y0 = y0.min(y);
        xm = xm.max(x);
        ym = ym.max(y);
    }
    let m = 12;
    let s = (xm - x0).max(ym - y0) + 2 * m + 1;
    let (x0, y0) = (x0 - m, y0 - m);
    let mut img = Grid::new(s as usize, s as usize);
    for (&(x, y), c) in lay.iter() {
        img.set((x - x0) as usize, (y - y0) as usize, if c[3] == 255 { *c } else { [0; 4] });
    }
    let mut tg: Vec<String> = tags.to_vec();
    tg.push(format!("seed:{}", seed.rem_euclid(997)));
    let sp = E::build(&tg);
    let mask: E::Mask = body.iter().map(|&(x, y)| (x - x0, y - y0)).collect();
    let out = E::on_character(&sp, &img, t * sp.frames / n, "down", Some(&mask), None, None);
    for y in 0..s as usize {
        for x in 0..s as usize {
            let o = out.get(x, y);
            if o != img.get(x, y) && o[3] != 0 {
                lay.insert((x as i32 + x0, y as i32 + y0), o);
            }
        }
    }
}

// ---------------------------------------------------------------- props: furniture

/// Draw options of one prop (props.py's O).
#[derive(Clone, Debug, Default)]
pub struct O {
    pub s: f64,
    pub mat: Option<String>,
    pub variant: Option<String>,
    pub open: f64,
    pub facing: String,
}
impl O {
    fn m<'a>(&'a self, d: &'a str) -> &'a str {
        self.mat.as_deref().unwrap_or(d)
    }
    fn v(&self) -> Option<&str> {
        self.variant.as_deref()
    }
}

fn barrel(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("wood.oak"));
    let (r, h) = (9.0 * s, 20.0 * s);
    let e = r * 0.42;
    p.shadow(0.0, 0.0, r + 2.0, 3.0);
    let c = cyl(0.0, -e, r, h);
    p.dw(c.clone(), m, dr().tex(move |x, y, i| {
        if fmod(x, 4.0) == 0.0 && y > -h { i - 1.2 } else if fmod(x, 4.0) == 1.0 && y > -h { i + 0.5 } else { i }
    }));
    let hoops: &[f64] = if o.v() == Some("banded") { &[0.15, 0.5, 0.85] } else { &[0.2, 0.8] };
    for &yy in hoops {
        p.dw(c.clone(), "iron", dr().clip(move |_x, y| -h * yy - e - 1.0 <= y && y < -h * yy - e + 1.0).add(-0.3));
    }
    p.rivets(&[(-r + 2.0, rnd(-h * hoops[0] - e)), (r - 3.0, rnd(-h * hoops[hoops.len() - 1] - e))], "iron");
    if o.open > 0.5 {
        let liq = if pr!(p; 3) < 0.4 { "brew" } else { "water" };
        p.draw(ball(0.0, -h - e, r * 0.8, e * 0.8, 1.0, 3.0), liq);
        p.put(-2.0, -h - e - 1.0, web(), 0.0, true);
    } else {
        p.dw(ball1(0.0, -h - e, r * 0.75, e * 0.75), m, dr().i(3.0).texf(planks_x(0.0, 3.0)));
    }
    p.att(&[("front", (0.0, -h / 2.0 - e, r - 2.0, h / 2.0 - 2.0)), ("lock", (0.0, -h * 0.5 - e, r - 2.0, 3.0)),
            ("eyes", (0.0, -h * 0.72 - e, r - 2.0, 3.0)), ("mouth", (0.0, -h * 0.85 - e, r, 2.0)), ("top", (0.0, -h - e, r, 2.0))]);
}

fn crate_(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("wood.tan"));
    let (w, h, top) = (22.0 * s, 22.0 * s, 7.0 * s);
    p.shadow(0.0, 0.0, w / 2.0 + 2.0, 3.0);
    p.dw(bx(-w / 2.0, -h, w, h, top), m, dr().texf(planks_y(rnd(-h + top), 5.0)));
    let v = o.v().unwrap_or("x");
    if v == "x" || v == "brace" {
        p.draw(line(-w / 2.0 + 2.0, -2.0, w / 2.0 - 2.0, -h + top + 2.0, 2.0, 4.0), m);
    }
    if v == "x" {
        p.draw(line(-w / 2.0 + 2.0, -h + top + 2.0, w / 2.0 - 2.0, -2.0, 2.0, 3.4), m);
    }
    for yy in [-h + top, -2.0] {
        p.dw(bx4(-w / 2.0, yy, w, 2.0), m, dr().i(4.0));
    }
    p.dw(bx(-w / 2.0, -h, w, top, 0.0), m, dr().texf(planks_x(rnd(-w / 2.0), 5.0)));
    p.rivets(&[(-w / 2.0 + 1.0, -h + top + 1.0), (w / 2.0 - 2.0, -h + top + 1.0), (-w / 2.0 + 1.0, -3.0), (w / 2.0 - 2.0, -3.0)], "iron");
    if v == "stencil" {
        for (dx, dy) in [(0.0, 0.0), (1.0, 0.0), (0.0, 1.0), (2.0, 1.0), (1.0, 2.0)] {
            p.put(-2.0 + dx, -h / 2.0 + dy, "coal", 1.0, false);
        }
    }
    p.att(&[("front", (0.0, -(h - top) / 2.0 - 1.0, w / 2.0 - 3.0, (h - top) / 2.0 - 1.0)), ("mouth", (0.0, -h + top, w / 2.0, 2.0)),
            ("eyes", (0.0, -h + top + 4.0, w / 2.0 - 3.0, 3.0)), ("top", (0.0, -h, w / 2.0, 2.0))]);
}

fn chest(p: &mut P, o: &O) {
    let (s, m, op) = (o.s, o.m("wood.oak"), o.open);
    let band = if m == "gold" || m == "golden" { "steel" } else { "gold" };
    let (w, h) = (24.0 * s, 12.0 * s);
    p.shadow(0.0, 0.0, w / 2.0 + 2.0, 3.0);
    let flat = pr!(p; 5) < 0.35;
    if op > 0.05 {
        let lh = 13.0 * s * op;
        p.dw(bx4(-w / 2.0 + 1.0, -h - lh - 2.0, w - 2.0, lh + 2.0), m, dr().i(2.0).texf(planks_y(0.0, 4.0)));
        p.dw(bx4(-w / 2.0 + 1.0, -h - lh - 3.0, w - 2.0, 2.0), band, dr().i(4.0));
    }
    p.dw(bx4(-w / 2.0, -h, w, h), m, dr().texf(planks_y(0.0, 4.0)));
    if op > 0.05 {
        p.dw(bx4(-w / 2.0 + 2.0, -h - 1.0, w - 4.0, 4.0), "coal", dr().i(1.0).plain());
        if op > 0.5 {
            for kk in 0..9 {
                p.draw(ball1(-w / 2.0 + 5.0 + pr!(p; kk) * (w - 10.0), -h + 1.0 - pr!(p; kk, 1) * 3.0 * op, 2.2, 1.6), "gold");
            }
            p.put(-3.0, -h - 2.0, "ruby", 5.0, false);
        }
    } else if flat {
        p.dw(bx(-w / 2.0, -h - 6.0 * s, w, 6.0 * s, 4.0 * s), m, dr().texf(planks_x(0.0, 5.0)));
    } else {
        p.dw(ball(0.0, -h, w / 2.0, 7.0 * s, 2.0, 5.0), m, dr().clip(move |_x, y| y < -h).texf(planks_x(0.0, 5.0)));
    }
    for bxx in [-w / 2.0 + 3.0, w / 2.0 - 5.0] {
        p.dw(bx4(bxx, -h - 8.0 * s, 2.0, h + 8.0 * s), band,
             dr().clippx(move |x, y, px| px.contains(&(x as i32, y as i32)) && y > -h - 8.0 * s));
        p.rivets(&[(bxx, -h + 2.0), (bxx, -3.0)], band);
    }
    for cx in [-w / 2.0, w / 2.0 - 2.0] {
        p.dw(bx4(cx, -4.0, 2.0, 4.0), band, dr().i(3.0));
    }
    if op <= 0.05 {
        p.dw(bx4(-2.0, -h - 1.0, 4.0, 5.0), band, dr().i(4.0));
        p.put(0.0, -h + 2.0, "coal", 0.0, false);
    }
    p.att(&[("front", (0.0, -h / 2.0, w / 2.0 - 4.0, h / 2.0)), ("lock", (0.0, -h + 3.0, 4.0, 3.0)), ("mouth", (0.0, -h, w / 2.0, 3.0)),
            ("eyes", (0.0, -h - 4.0 * s, w / 2.0, 3.0)), ("top", (0.0, -h - 7.0 * s, w / 2.0, 2.0))]);
}

fn table(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("wood.oak"));
    if o.v() == Some("round") {
        p.shadow(0.0, 0.0, 18.0 * s, 4.0);
        p.dw(bx4(-3.0, -14.0 * s, 6.0, 14.0 * s), m, dr().i(2.0));
        p.dw(bx4(-8.0, -2.0, 16.0, 2.0), m, dr().i(2.0));
        p.dw(cylr(0.0, -14.0 * s, 18.0 * s, 3.0, 8.0 * s), m, dr().texf(planks_x(0.0, 6.0)));
        return;
    }
    let (w, d) = (52.0 * s, 16.0 * s);
    p.shadow(0.0, 0.0, w / 2.0 + 2.0, 4.0);
    for lxx in [-w / 2.0 + 3.0, w / 2.0 - 6.0] {
        p.dw(bx4(lxx, -14.0 * s, 3.0, 14.0 * s), m, dr().i(2.0));
    }
    p.dw(bx(-w / 2.0, -14.0 * s - d - 4.0, w, d + 4.0, d), m, dr().texf(t_planks(None, Some(0.0), 5.0, 1.0)));
    if o.v() == Some("cloth") || (o.v().is_none() && pr!(p; 6) < 0.3) {
        p.dw(bx(-w / 2.0 + 6.0, -14.0 * s - d - 4.0, 14.0, d + 7.0, d), "cloth.white", dr().texf(t_folds(0.0, 4.0)));
    }
}

fn chair(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("wood.oak"));
    p.shadow(0.0, 0.0, 9.0, 3.0);
    let cush = if pr!(p; 8) < 0.5 { Some(["cloth.red", "cloth.green", "cloth.navy"][(pr!(p; 9) * 3.0) as usize]) } else { None };
    if o.facing == "north" {
        for lxx in [-7.0, 4.0] {
            p.dw(bx4(lxx * s, -12.0 * s, 3.0, 12.0 * s), m, dr().i(2.0));
        }
        p.draw(bx(-8.0 * s, -15.0 * s, 16.0 * s, 4.0, 3.0), m);
        p.dw(bx(-8.0 * s, -30.0 * s, 16.0 * s, 20.0 * s, 2.0), m, dr().texf(planks_x(rnd(-8.0 * s), 4.0)));
        p.dw(bx4(-8.0 * s, -31.0 * s, 16.0 * s, 2.0), m, dr().i(4.0));
        return;
    }
    if o.facing == "east" {
        for lxx in [-6.0, 3.0] {
            p.dw(bx4(lxx * s, -10.0 * s, 2.5, 10.0 * s), m, dr().i(2.0 + b2f(lxx > 0.0)));
        }
        p.draw(bx(-7.0 * s, -13.0 * s, 13.0 * s, 4.0, 2.0), m);
        if let Some(c) = cush {
            p.draw(bx(-5.0 * s, -14.0 * s, 10.0 * s, 2.0, 1.0), c);
        }
        p.dw(bx4(-7.0 * s, -30.0 * s, 3.0, 18.0 * s), m, dr().i(3.4));
        for kk in 0..2 {
            p.dw(bx4(-7.0 * s, -27.0 * s + kk as f64 * 6.0, 3.0, 2.0), m, dr().i(4.4));
        }
        return;
    }
    for lxx in [-7.0, 4.0] {
        p.dw(bx4(lxx * s, -10.0 * s, 3.0, 10.0 * s), m, dr().i(2.0));
    }
    p.draw(bx4(-8.0 * s, -28.0 * s, 16.0 * s, 3.0), m);
    for lxx in [-7.0, 4.0] {
        p.dw(bx4(lxx * s, -28.0 * s, 3.0, 15.0 * s), m, dr().i(3.0));
    }
    for kk in 0..(1 + (pr!(p; 7) * 2.0) as i64) {
        p.dw(bx4(-5.0 * s, -24.0 * s + kk as f64 * 4.0, 10.0 * s, 2.0), m, dr().i(3.0));
    }
    p.draw(bx(-8.0 * s, -13.0 * s, 16.0 * s, 4.0, 2.0), m);
    if let Some(c) = cush {
        p.draw(bx(-7.0 * s, -14.0 * s, 14.0 * s, 3.0, 2.0), c);
    }
}

fn stool(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("wood.oak"));
    p.shadow(0.0, 0.0, 8.0, 3.0);
    for lxx in [-6.0, 0.0, 5.0] {
        p.draw(line(lxx * 0.4 * s, -10.0 * s, lxx * s, 0.0, 2.0, if lxx > 0.0 { 2.0 } else { 3.0 }), m);
    }
    p.draw(cyl(0.0, -10.0 * s, 8.0 * s, 3.0), m);
}

fn bed(p: &mut P, o: &O) {
    let (s, m, cl) = (o.s, "wood.oak", o.m("cloth.red"));
    let w = 28.0 * s;
    if o.facing == "east" {
        let l = 60.0 * s;
        p.shadow(0.0, 0.0, l / 2.0 + 2.0, 5.0);
        p.draw(bx(-l / 2.0, -26.0 * s, l, 26.0 * s, 20.0 * s), m);
        p.dw(bx(-l / 2.0 + 6.0, -25.0 * s, l - 8.0, 20.0 * s, 18.0 * s), "plaster", dr().i(4.0));
        p.draw(ball(-l / 2.0 + 13.0 * s, -16.0 * s, 6.0 * s, 7.0 * s, 3.0, 5.0), "plaster");
        p.dw(bx(-l / 2.0 + 22.0 * s, -26.0 * s, l - 24.0 * s, 22.0 * s, 18.0 * s), cl,
             dr().tex(|x, _y, i| if fmod(x, 6.0) == 0.0 { i - 1.0 } else { i }));
        p.dw(bx(-l / 2.0 + 21.0 * s, -26.0 * s, 3.0, 22.0 * s, 18.0 * s), cl, dr().i(5.0));
        p.dw(bx(-l / 2.0, -40.0 * s, 5.0, 40.0 * s, 3.0), m, dr().texf(planks_y(0.0, 4.0)));
        p.draw(bx(l / 2.0 - 4.0, -30.0 * s, 4.0, 30.0 * s, 3.0), m);
        return;
    }
    p.shadow(0.0, 0.0, w / 2.0 + 2.0, 4.0);
    let ytex = |x: f64, y: f64, i: f64| {
        let _ = x;
        if fmod(y, 6.0) == 0.0 { i - 1.0 } else { i }
    };
    if o.facing == "north" {
        p.draw(bx(-w / 2.0, -58.0 * s, w, 16.0 * s, 3.0), m);
        p.draw(bx(-w / 2.0, -48.0 * s, w, 48.0 * s, 42.0 * s), m);
        p.dw(bx(-w / 2.0 + 1.0, -46.0 * s, w - 2.0, 30.0 * s, 30.0 * s), cl, dr().tex(ytex));
        p.dw(bx(-w / 2.0 + 2.0, -18.0 * s, w - 4.0, 10.0 * s, 10.0 * s), "plaster", dr().i(4.0));
        p.dw(bx(-w / 2.0, -22.0 * s, w, 22.0 * s, 3.0), m, dr().texf(planks_x(0.0, 4.0)));
        return;
    }
    p.dw(bx(-w / 2.0, -58.0 * s, w, 16.0 * s, 3.0), m, dr().texf(planks_x(0.0, 4.0)));
    p.draw(bx(-w / 2.0, -48.0 * s, w, 48.0 * s, 42.0 * s), m);
    p.dw(bx(-w / 2.0 + 2.0, -46.0 * s, w - 4.0, 40.0 * s, 40.0 * s), "plaster", dr().i(4.0));
    p.draw(ball(0.0, -40.0 * s, w / 2.0 - 4.0, 4.0 * s, 3.0, 5.0), "plaster");
    p.dw(bx(-w / 2.0 + 1.0, -32.0 * s, w - 2.0, 30.0 * s, 26.0 * s), cl, dr().tex(ytex));
    p.dw(bx4(-w / 2.0 + 1.0, -33.0 * s, w - 2.0, 3.0), cl, dr().i(5.0));
}

fn fourposter(p: &mut P, o: &O) {
    let (s, m, cl) = (o.s, o.m("wood.walnut"), "cloth.maroon");
    let w = 56.0 * s;
    p.shadow(0.0, 0.0, w / 2.0 + 3.0, 5.0);
    for pxx in [-w / 2.0, w / 2.0 - 4.0] {
        p.draw(bx4(pxx, -96.0 * s, 4.0, 44.0 * s), m);
    }
    p.dw(bx(-w / 2.0 + 2.0, -80.0 * s, w - 4.0, 34.0 * s, 3.0), m, dr().texf(planks_x(0.0, 7.0)));
    p.dw(ball(0.0, -70.0 * s, 9.0 * s, 6.0 * s, 2.0, 4.0), m, dr().add(0.6));
    p.draw(ring(0.0, -70.0 * s, 6.0 * s, 4.0 * s, 1.0, 1.5), m);
    p.draw(bx(-w / 2.0, -50.0 * s, w, 50.0 * s, 44.0 * s), m);
    p.dw(bx(-w / 2.0 + 2.0, -48.0 * s, w - 4.0, 42.0 * s, 42.0 * s), "plaster", dr().i(4.0));
    for cx in [-w / 4.0, w / 4.0] {
        p.draw(ball(cx, -42.0 * s, w / 4.0 - 3.0, 4.0 * s, 3.0, 5.0), "plaster");
    }
    p.dw(bx(-w / 2.0 + 1.0, -34.0 * s, w - 2.0, 32.0 * s, 28.0 * s), cl, dr().texf(t_folds(0.0, 7.0)));
    p.dw(bx4(-w / 2.0 + 1.0, -35.0 * s, w - 2.0, 3.0), "gold", dr().i(4.0));
    for pxx in [-w / 2.0, w / 2.0 - 4.0] {
        p.draw(bx4(pxx, -96.0 * s, 4.0, 96.0 * s), m);
        p.draw(ball1(pxx + 2.0, -97.0 * s, 2.5, 2.5), "gold");
    }
    p.dw(bx(-w / 2.0 - 2.0, -100.0 * s, w + 4.0, 10.0 * s, 4.0), cl, dr().texf(t_folds(0.0, 6.0)));
    for (kk, cx) in [-w / 2.0 + 2.0, w / 2.0 - 8.0].into_iter().enumerate() {
        let pts = vec![(cx, -90.0 * s), (cx + 6.0, -90.0 * s), (cx + 6.0 - 0.0, -40.0 * s), (cx + if kk == 0 { 3.0 } else { 0.0 }, -36.0 * s)];
        p.dw(poly(pts, k(3.0)), cl, dr().texf(t_folds(rnd(cx), 3.0)));
    }
}

fn bookshelf(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("wood.oak"));
    let (w, h) = (30.0 * s, 44.0 * s);
    p.shadow(0.0, 0.0, w / 2.0 + 2.0, 3.0);
    if o.facing == "north" {
        p.dw(bx(-w / 2.0, -h, w, h, 5.0), m, dr().texf(planks_x(rnd(-w / 2.0), 5.0)));
        return;
    }
    if o.facing == "east" {
        p.dw(bx(-6.0 * s, -h, 10.0 * s, h, 5.0), m, dr().texf(planks_y(0.0, 9.0)));
        let cols = ["cloth.red", "cloth.blue", "cloth.green", "leather", "cloth.navy"];
        for row in 0..3 {
            let y1 = -h + 6.0 + (row + 1) as f64 * (h - 8.0) / 3.0 - 2.0;
            for kk in 0..(rnd((h - 8.0) / 3.0) as i64 - 3) {
                if pr!(p; row, kk, 7) < 0.85 {
                    let c = cols[(pr!(p; row, kk.div_euclid(3), 8) * cols.len() as f64) as usize];
                    p.put(4.0 * s, y1 - 1.0 - kk as f64, c, 3.0 + b2f(kk % 3 == 0), false);
                }
            }
            p.dw(bx4(4.0 * s, y1, 2.0, 2.0), m, dr().i(4.0));
        }
        return;
    }
    p.draw(bx(-w / 2.0, -h, w, h, 5.0), m);
    let cols = ["cloth.red", "cloth.blue", "cloth.green", "cloth.maroon", "cloth.navy", "cloth.yellow", "leather", "cloth.purple"];
    for row in 0..3 {
        let y1 = -h + 6.0 + (row + 1) as f64 * (h - 8.0) / 3.0 - 2.0;
        p.dw(bx4(-w / 2.0 + 3.0, y1 - (h - 8.0) / 3.0 + 3.0, w - 6.0, (h - 8.0) / 3.0 - 3.0), "coal", dr().i(0.0).plain());
        let mut x = -w / 2.0 + 3.0;
        while x < w / 2.0 - 4.0 {
            let bw = 2.0 + (pr!(p; row, x, 1) * 2.0).trunc();
            let bh = (h - 8.0) / 3.0 - 4.0 - (pr!(p; row, x, 2) * 4.0).trunc();
            if pr!(p; row, x, 3) < 0.86 {
                let lean = b2f(pr!(p; row, x, 5) < 0.08);
                let c = cols[(pr!(p; row, x, 4) * cols.len() as f64) as usize];
                let xx0 = x;
                p.dw(bx4(x, y1 - bh + lean, pmin(bw, w / 2.0 - 3.0 - x), bh - lean), c,
                     dr().tex(move |xx, yy, i| if xx == xx0 { i + 1.0 } else if yy == rnd(y1 - bh * 0.7) { 5.0 } else { i }));
            } else if pr!(p; row, x, 6) < 0.5 {
                p.draw(ball1(x + 1.0, y1 - 2.0, 2.0, 2.0), "parchment");
            }
            x += bw;
        }
        p.dw(bx4(-w / 2.0 + 2.0, y1, w - 4.0, 2.0), m, dr().i(4.0));
    }
    p.att(&[("front", (0.0, -h / 2.0, w / 2.0 - 4.0, h / 2.0 - 4.0)), ("eyes", (0.0, -h + 11.0 * s, w / 2.0 - 3.0, 3.0)),
            ("mouth", (0.0, -h * 0.52, w / 2.0, 2.0)), ("lock", (0.0, -h * 0.5, w / 2.0 - 3.0, 3.0)), ("top", (0.0, -h, w / 2.0, 2.0))]);
}

fn bookwall(p: &mut P, o: &O) {
    for kk in [-1.0, 0.0, 1.0] {
        p.ox = kk * 30.0 * o.s;
        p.seed += 7;
        bookshelf(p, o);
    }
    p.ox = 0.0;
}

fn cupboard(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("wood.walnut"));
    let (w, h) = (26.0 * s, 40.0 * s);
    p.shadow(0.0, 0.0, w / 2.0 + 2.0, 3.0);
    p.draw(bx(-w / 2.0, -h, w, h, 5.0), m);
    let glass = pr!(p; 10) < 0.45;
    for dx in [-w / 2.0 + 3.0, 1.0] {
        p.dw(bx4(dx, -h + 8.0, w / 2.0 - 4.0, h - 12.0), m, dr().i(2.0));
        if glass {
            p.dw(bx4(dx + 1.0, -h + 9.0, w / 2.0 - 6.0, h / 2.0 - 6.0), "glass", dr().i(2.0));
            for kk in 0..2 {
                p.draw(ball1(dx + 3.0 + kk as f64 * 4.0, -h + 14.0, 1.8, 1.8), "pewter");
            }
            p.dw(bx4(dx + 1.0, -h / 2.0 + 3.0, w / 2.0 - 6.0, h / 2.0 - 8.0), m, dr().i(3.0));
        } else {
            p.dw(bx4(dx + 1.0, -h + 9.0, w / 2.0 - 6.0, h - 14.0), m, dr().i(3.0).texf(planks_x(0.0, 3.0)));
        }
    }
    p.put(-2.0, -h / 2.0, "gold", 5.0, false);
    p.put(2.0, -h / 2.0, "gold", 5.0, false);
    p.att(&[("front", (0.0, -h / 2.0 + 2.0, w / 2.0 - 4.0, h / 2.0 - 6.0)), ("lock", (0.0, -h / 2.0 + 2.0, 4.0, 3.0)),
            ("eyes", (0.0, -h + 13.0 * s, w / 2.0 - 3.0, 3.0)), ("mouth", (0.0, -h * 0.5, w / 2.0 - 2.0, 2.0)), ("top", (0.0, -h, w / 2.0, 2.0))]);
}

fn anvil(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("iron"));
    p.shadow(0.0, 0.0, 13.0, 3.0);
    p.dw(cyl(0.0, -1.0, 10.0 * s, 15.0 * s), "wood.brown", dr().tex(|x, _y, i| if fmod(x, 3.0) == 0.0 { i - 1.0 } else { i }));
    p.dw(bx4(-6.0 * s, -24.0 * s, 12.0 * s, 5.0), m, dr().i(2.0));
    p.dw(bx4(-4.0 * s, -29.0 * s, 8.0 * s, 6.0), m, dr().i(2.0));
    p.draw(bx(-10.0 * s, -35.0 * s, 20.0 * s, 7.0, 3.0), m);
    p.draw(poly(vec![(-10.0 * s, -35.0 * s), (-17.0 * s, -32.0 * s), (-10.0 * s, -29.0 * s)], k(4.0)), m);
    p.draw(line(-6.0, -36.0 * s, 5.0, -36.0 * s, 1.0, 5.0), m);
    p.draw(line(4.0 * s, -38.0 * s, 12.0 * s, -44.0 * s, 2.0, 3.0), "wood.brown");
    p.draw(bx4(10.0 * s, -47.0 * s, 5.0, 4.0), m);
}

fn cauldron(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("iron"));
    p.shadow(0.0, 0.0, 13.0, 3.0);
    for lxx in [-8.0, 7.0] {
        p.dw(bx4(lxx * s, -5.0, 2.0, 5.0), m, dr().i(1.0));
    }
    p.dw(ball(0.0, -11.0 * s, 13.0 * s, 10.0 * s, 1.0, 4.0), m, dr().clip(move |_x, y| y >= -17.0 * s));
    p.draw(cylr(0.0, -17.0 * s, 13.0 * s, 2.0, 4.0 * s), m);
    p.dw(ball(0.0, -19.0 * s, 10.0 * s, 2.6 * s, 2.0, 5.0), "brew", dr().glow());
    for kk in 0..4 {
        let ph = (p.t + kk * 2).rem_euclid(N_ANIM) as f64;
        let x = -6.0 + kk as f64 * 4.0 + (pr!(p; kk, 1) - 0.5) * 3.0;
        if ph < 3.0 {
            p.dw(ring(x, -19.0 * s - ph * 0.5, 1.0 + ph * 0.5, 0.8 + ph * 0.4, 1.0, 5.0), "brew", dr().glow());
        } else {
            p.put(x, -21.0 * s - (ph - 3.0) * 2.0, "brew", 4.0 + fmod(ph, 2.0), true);
        }
    }
    p.lights.push((0.0, -20.0 * s, 1.5));
}

fn throne(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("gold"));
    let w = 30.0 * s;
    p.shadow(0.0, 0.0, w / 2.0 + 2.0, 4.0);
    if o.facing == "north" {
        for axx in [-w / 2.0, w / 2.0 - 5.0] {
            p.draw(bx(axx, -30.0 * s, 5.0, 30.0 * s, 3.0), m);
            p.draw(ball1(axx + 2.5, -31.0 * s, 3.0, 3.0), m);
        }
        p.dw(bx(-w / 2.0 + 4.0, -56.0 * s, w - 8.0, 56.0 * s, 3.0), m, dr().tex(|x, y, i| if fmod(x + y, 7.0) == 0.0 { i - 1.0 } else { i }));
        p.draw(ball(0.0, -56.0 * s, w / 2.0 - 4.0, 7.0 * s, 2.0, 5.0), m);
        p.put(0.0, -60.0 * s, "ruby", 5.0, false);
        return;
    }
    if o.facing == "east" {
        p.draw(bx(-10.0 * s, -22.0 * s, 20.0 * s, 22.0 * s, 6.0 * s), m);
        p.dw(bx4(-8.0 * s, -22.0 * s, 17.0 * s, 5.0 * s), "cloth.red", dr().i(4.0));
        p.draw(bx(-12.0 * s, -60.0 * s, 6.0 * s, 60.0 * s, 3.0), m);
        p.draw(ball(-9.0 * s, -60.0 * s, 3.5 * s, 4.0 * s, 2.0, 5.0), m);
        p.draw(bx(-6.0 * s, -30.0 * s, 16.0 * s, 4.0, 2.0), m);
        p.draw(ball1(10.0 * s, -30.0 * s, 3.0, 3.0), m);
        p.put(-9.0 * s, -63.0 * s, "ruby", 5.0, false);
        return;
    }
    p.draw(bx4(-w / 2.0 + 4.0, -56.0 * s, w - 8.0, 40.0 * s), m);
    p.draw(ball(0.0, -56.0 * s, w / 2.0 - 4.0, 7.0 * s, 2.0, 5.0), m);
    p.dw(bx4(-w / 2.0 + 7.0, -50.0 * s, w - 14.0, 32.0 * s), "cloth.red", dr().tex(|x, y, i| if fmod(x + y, 5.0) == 0.0 { i - 1.0 } else { i }));
    p.draw(bx(-w / 2.0, -22.0 * s, w, 22.0 * s, 8.0 * s), m);
    p.dw(bx4(-w / 2.0 + 3.0, -22.0 * s, w - 6.0, 6.0 * s), "cloth.red", dr().i(4.0));
    for axx in [-w / 2.0, w / 2.0 - 5.0] {
        p.draw(bx(axx, -30.0 * s, 5.0, 22.0 * s, 3.0), m);
        p.draw(ball1(axx + 2.5, -31.0 * s, 3.0, 3.0), m);
    }
    p.put(0.0, -60.0 * s, "ruby", 5.0, false);
    p.put(0.0, -59.0 * s, "ruby", 2.0, false);
    p.att(&[("front", (0.0, -38.0 * s, w / 2.0 - 8.0, 10.0 * s)), ("eyes", (0.0, -46.0 * s, w / 2.0 - 8.0, 3.0)),
            ("mouth", (0.0, -34.0 * s, w / 2.0 - 8.0, 2.0)), ("lock", (0.0, -9.0 * s, w / 2.0 - 4.0, 4.0)), ("top", (0.0, -62.0 * s, w / 2.0 - 4.0, 2.0))]);
}

fn altar(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("marble"));
    let w = 40.0 * s;
    p.shadow(0.0, 0.0, w / 2.0 + 2.0, 4.0);
    p.dw(bx(-w / 2.0, -20.0 * s, w, 20.0 * s, 9.0 * s), m, dr().texf(t_stone(p.seed, -w / 2.0, 0.0, 6.0, 10.0)));
    p.dw(bx(-6.0 * s, -20.0 * s, 12.0 * s, 20.0 * s - 2.0, 9.0 * s), "cloth.red", dr().tex(|x, _y, i| if fmod(x, 4.0) == 0.0 { i + 1.0 } else { i }));
    p.dw(bx4(-6.0 * s, -4.0, 12.0 * s, 2.0), "gold", dr().i(4.0));
    for (kk, cx) in [-w / 2.0 + 5.0, w / 2.0 - 5.0].into_iter().enumerate() {
        p.draw(cylr(cx, -14.0 * s, 1.6, 7.0, 1.6 * 0.42), "wax");
        p.flame(cx, -21.0 * s, 3.0, 5.0, kk as f64, true);
    }
}

fn statue(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("marble"));
    p.shadow(0.0, 0.0, 14.0, 4.0);
    let side = move |a: f64, b: f64, c: f64| move |x: f64, _y: f64| if x < -2.5 * s { a } else if x < 2.5 * s { b } else { c };
    p.dw(bx(-13.0 * s, -6.0 * s, 26.0 * s, 6.0 * s, 3.0), m, dr().texf(t_stone(p.seed, rnd(-13.0 * s), 0.0, 6.0, 13.0)));
    p.draw(bx(-10.0 * s, -15.0 * s, 20.0 * s, 10.0 * s, 3.0), m);
    p.dw(bx(-11.0 * s, -16.0 * s, 22.0 * s, 2.0, 1.0), m, dr().add(0.6));
    p.dw(bx4(-7.0 * s, -11.0 * s, 14.0 * s, 4.0 * s), m, dr().i(2.2));
    p.dw(poly(vec![(-5.5 * s, -32.0 * s), (5.5 * s, -32.0 * s), (8.0 * s, -16.0 * s), (-8.0 * s, -16.0 * s)], side(4.2, 3.2, 2.2)), m,
         dr().texf(t_folds(0.0, 3.0)));
    p.dw(bx4(-8.5 * s, -18.0 * s, 17.0 * s, 2.0), m, dr().i(2.6));
    p.draw(poly(vec![(-6.5 * s, -43.0 * s), (6.5 * s, -43.0 * s), (5.0 * s, -31.0 * s), (-5.0 * s, -31.0 * s)], side(4.0, 3.2, 2.4)), m);
    p.dw(bx4(-5.5 * s, -33.0 * s, 11.0 * s, 2.0), m, dr().i(1.8));
    p.dw(bx4(-1.5 * s, -46.0 * s, 3.0 * s, 4.0 * s), m, dr().i(2.4));
    let pose = o.v().unwrap_or("sword");
    let arms: [[f64; 6]; 2] = match pose {
        "orb" => [[-7.0, -41.0, -4.0, -34.0, -2.5, -34.0], [7.0, -41.0, 4.0, -34.0, 2.5, -34.0]],
        "praying" => [[-7.0, -41.0, -3.0, -36.0, -1.0, -38.0], [7.0, -41.0, 3.0, -36.0, 1.0, -38.0]],
        _ => [[-7.0, -41.0, -8.0, -30.0, -7.5, -28.0], [7.0, -41.0, 10.0, -48.0, 10.0, -50.0]],
    };
    for (kk, a) in arms.iter().enumerate() {
        let [sx, sy, ex, ey, hx, hy] = *a;
        let shd = if kk == 0 { 4.6 } else { 2.2 };
        p.draw(ball(sx * s, sy * s, 2.6 * s, 2.4 * s, shd - 1.4, shd + 0.4), m);
        p.draw(line(sx * s, sy * s, ex * s, ey * s, 3.0 * s, shd), m);
        if pose != "sword" || kk == 0 {
            p.draw(line(ex * s, ey * s + 1.5, hx * s, hy * s + 1.5, 2.4 * s, 1.2), m);
        }
        p.draw(line(ex * s, ey * s, hx * s, hy * s, 2.6 * s, shd - 0.3), m);
    }
    if pose == "sword" {
        p.draw(line(10.0 * s, -51.0 * s, 10.0 * s, -67.0 * s, 2.0, 4.6), m);
        p.draw(line(7.0 * s, -51.0 * s, 13.0 * s, -51.0 * s, 1.5, 3.6), m);
    } else if pose == "orb" {
        p.dw(ball(0.0, -34.0 * s, 3.6 * s, 3.6 * s, 2.5, 5.0), m, dr().add(0.3));
    }
    p.draw(ball(0.0, -49.0 * s, 4.2 * s, 4.6 * s, 2.2, 5.0), m);
    if pose == "praying" {
        p.draw(ball(0.0, -50.0 * s, 5.6 * s, 5.4 * s, 1.6, 4.6), m);
        p.draw(poly(vec![(-5.4 * s, -50.0 * s), (5.4 * s, -50.0 * s), (7.0 * s, -42.0 * s), (-7.0 * s, -42.0 * s)], side(4.2, 3.4, 2.2)), m);
        p.draw(ball(0.0, -48.0 * s, 3.0 * s, 3.4 * s, 1.4, 2.6), m);
    } else {
        p.dw(ball(0.0, -51.0 * s, 4.4 * s, 3.0 * s, 2.0, 4.4), m, dr().clip(move |_x, y| y + 0.5 < -50.0 * s));
    }
    for ex in [-1.5 * s, 1.5 * s] {
        p.put(ex, -48.5 * s, m, 1.6, false);
    }
    p.att(&[("front", (0.0, -24.0 * s, 6.0 * s, 8.0 * s)), ("eyes", (0.0, -48.0 * s, 4.0 * s, 2.0)), ("mouth", (0.0, -40.0 * s, 3.0 * s, 2.0)),
            ("lock", (0.0, -10.0 * s, 9.0 * s, 4.0 * s)), ("seal", (0.0, -10.0 * s, 9.0 * s, 5.0 * s)), ("top", (0.0, -54.0 * s, 5.0 * s, 2.0))]);
}

fn sarcophagus(p: &mut P, o: &O) {
    let (s, m, op) = (o.s, o.m("sandstone"), o.open);
    let w = 28.0 * s;
    p.shadow(0.0, 0.0, w / 2.0 + 2.0, 4.0);
    p.dw(bx(-w / 2.0, -52.0 * s, w, 52.0 * s, 38.0 * s), m, dr().texf(t_stone(p.seed, 0.0, 0.0, 7.0, 14.0)));
    p.dw(bx4(-w / 2.0 + 3.0, -50.0 * s, w - 6.0, 34.0 * s), "coal", dr().i(0.0).plain());
    for kk in 0..4 {
        p.draw(ball1(-6.0 + pr!(p; kk) * 12.0, -44.0 * s + kk as f64 * 7.0, 2.2, 1.6), "bone");
    }
    p.draw(ball1(0.0, -46.0 * s, 3.5, 3.0), "bone");
    let lxx = op * 16.0 * s;
    p.ox = lxx;
    p.dw(bx(-w / 2.0 - 1.0, -54.0 * s, w + 2.0, 40.0 * s, 36.0 * s), m, dr().add(0.3));
    p.draw(poly(vec![(-5.0 * s, -50.0 * s), (5.0 * s, -50.0 * s), (7.0 * s, -24.0 * s), (-7.0 * s, -24.0 * s)], k(4.6)), m);
    p.draw(ball(0.0, -48.0 * s, 4.0 * s, 3.5 * s, 3.0, 5.0), m);
    p.draw(line(-4.0 * s, -38.0 * s, 4.0 * s, -38.0 * s, 1.5, 2.6), m);
    p.ox = 0.0;
    p.att(&[("front", (lxx, -30.0 * s, w / 2.0 - 4.0, 8.0 * s)), ("eyes", (lxx, -47.0 * s, 4.0 * s, 2.0)), ("mouth", (lxx, -42.0 * s, 4.0 * s, 2.0)),
            ("lock", (0.0, -8.0 * s, w / 2.0 - 3.0, 3.0)), ("top", (lxx, -56.0 * s, w / 2.0, 2.0))]);
}

fn rug(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("cloth.red"));
    let (w, h) = (56.0 * s, 30.0 * s);
    let v = o.v().unwrap_or("diamond").to_string();
    let f = move |x: f64, y: f64, _i: f64| -> f64 {
        let (bxx, byy) = (pmin(x + w / 2.0, w / 2.0 - 1.0 - x), pmin(y + h, -1.0 - y));
        let b = pmin(bxx, byy);
        if b == 2.0 || b == 3.0 {
            return 5.0;
        }
        if b < 2.0 || b == 4.0 {
            return 1.0;
        }
        if v == "stripes" {
            return if fmod(fdiv(y, 3.0), 3.0) == 0.0 { 4.0 } else { 3.0 };
        }
        if v == "medallion" {
            let d = hypot(x, (y + h / 2.0) * 1.8);
            return if 6.0 < d && d < 9.0 { 4.0 } else if d <= 4.0 { 2.0 } else { 3.0 };
        }
        if fmod(x.abs() + (y + h / 2.0).abs() * 2.0, 10.0) < 2.0 { 4.0 } else { 3.0 }
    };
    p.dw(bx4(-w / 2.0, -h, w, h), m, dr().tex(f));
    let mut x = (-w / 2.0).trunc() as i64;
    while x < (w / 2.0).trunc() as i64 {
        p.put(x as f64, -h - 1.0, "plaster", 4.0, false);
        p.put(x as f64, 0.0, "plaster", 4.0, false);
        x += 2;
    }
}

fn bedroll(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("cloth.green"));
    let (w, h) = (20.0 * s, 44.0 * s);
    p.dw(bx4(-w / 2.0, -h, w, h), m, dr().tex(|x, y, i| if fmod(y + fdiv(x, 6.0), 7.0) == 0.0 { i - 1.0 } else { i }));
    p.dw(bx4(-w / 2.0, -h * 0.55, w, 3.0), m, dr().i(5.0));
    p.dw(hcyl(-w / 2.0 - 1.0, w / 2.0 + 1.0, -h + 3.0, 3.5), "burlap", dr().tex(|x, _y, i| if fmod(x, 5.0) == 0.0 { i - 1.0 } else { i }));
    for x in [-w / 2.0 + 3.0, w / 2.0 - 4.0] {
        p.dw(bx4(x, -h + 1.0, 1.0, 5.0), "leather", dr().i(2.0));
    }
}

fn banner(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("cloth.red"));
    p.shadow(0.0, 0.0, 6.0, 2.0);
    p.draw(bx4(-1.0, -58.0 * s, 3.0, 58.0 * s), "wood.brown");
    p.dw(bx4(-12.0 * s, -56.0 * s, 24.0 * s, 2.0), "wood.brown", dr().i(4.0));
    p.put(0.0, -59.0 * s, "gold", 5.0, false);
    let ph = p.ph();
    let wave = move |y: f64| rnd((ph + y * 0.25).sin() * 1.5 * pmin(1.0, (y + 54.0 * s) / (30.0 * s))) as i64;
    let cloth = poly(vec![(-10.0 * s, -54.0 * s), (10.0 * s, -54.0 * s), (10.0 * s, -22.0 * s), (0.0, -27.0 * s), (-10.0 * s, -22.0 * s)],
                     move |x, _y| if x < -6.0 * s { 4.0 } else if x > 6.0 * s { 2.0 } else { 3.0 });
    p.dw(shift(cloth, wave), m, dr().texf(t_folds(0.0, 5.0)));
    let (ex, ey) = (wave(rnd(-42.0 * s)) as f64, -42.0 * s);
    let v = o.v().unwrap_or("circle");
    match v {
        "circle" => p.draw(ball(ex, ey, 4.0 * s, 4.0 * s, 3.0, 5.0), "gold"),
        "cross" => {
            p.draw(line(ex, ey - 6.0, ex, ey + 6.0, 2.0, 4.0), "gold");
            p.draw(line(ex - 5.0, ey - 1.0, ex + 5.0, ey - 1.0, 2.0, 4.0), "gold");
        }
        "chevron" => {
            p.draw(line(ex - 6.0, ey - 4.0, ex, ey + 2.0, 2.0, 4.0), "gold");
            p.draw(line(ex + 6.0, ey - 4.0, ex, ey + 2.0, 2.0, 4.0), "gold");
        }
        _ => {
            for kk in 0..5 {
                let a = -PI / 2.0 + kk as f64 * TAU * 2.0 / 5.0;
                let b = -PI / 2.0 + (kk + 1) as f64 * TAU * 2.0 / 5.0;
                p.draw(line(ex + a.cos() * 5.0, ey + a.sin() * 5.0, ex + b.cos() * 5.0, ey + b.sin() * 5.0, 1.2, 4.0), "gold");
            }
        }
    }
}

fn door(p: &mut P, o: &O) {
    let (s, m, op) = (o.s, o.m("wood.oak"), o.open);
    let (w, h) = (26.0 * s, 46.0 * s);
    p.shadow(0.0, 0.0, w / 2.0 + 6.0, 3.0);
    let arch = move |x: f64, y: f64, pad: f64| {
        x.abs() < w / 2.0 + pad && (y > -h + w / 2.0 || x * x + pw(y + h - w / 2.0, 2.0) < pw(w / 2.0 + pad, 2.0))
    };
    p.dw(sh(-w / 2.0 - 6.0, -h - 6.0, w / 2.0 + 6.0, 0.0, move |x, y| if arch(x, y, 5.0) { Some(3.0) } else { None }), "stone",
         dr().texf(t_stone(p.seed, 0.0, 0.0, 6.0, 7.0)));
    p.dw(sh(-w / 2.0, -h, w / 2.0, 0.0, move |x, y| if arch(x, y, 0.0) { Some(0.0) } else { None }), "coal", dr().plain());
    let pww = w * (1.0 - 0.78 * op);
    p.dw(sh(-w / 2.0, -h, -w / 2.0 + pww, 0.0, move |x, y| {
        if arch(x, y, 0.0) { Some(if x < -w / 2.0 + pww - 1.5 { 3.2 - op * 1.2 } else { 2.0 }) } else { None }
    }), m, dr().texf(planks_x(rnd(-w / 2.0), pmax(2.0, rnd(5.0 * (1.0 - 0.6 * op))))));
    for hy in [-h * 0.25, -h * 0.65] {
        p.dw(bx4(-w / 2.0, hy, pmax(2.0, pww * 0.6), 2.0), "iron", dr().i(2.0));
    }
    p.draw(ring(-w / 2.0 + pww - 4.0, -h * 0.45, 1.6, 1.6, 1.0, 4.0), "brass");
    p.draw(bx(-w / 2.0 - 4.0, -1.0, w + 8.0, 3.0, 2.0), "stone");
    p.att(&[("front", (-w / 2.0 + pww / 2.0, -h * 0.5, pww / 2.0 - 2.0, h / 2.0 - 6.0)), ("lock", (-w / 2.0 + pww - 5.0, -h * 0.45 + 3.0, 3.0, 3.0)),
            ("eyes", (-w / 2.0 + pww / 2.0, -h * 0.72, pww / 2.0 - 2.0, 3.0)), ("mouth", (-w / 2.0 + pww / 2.0, -h * 0.55, pww / 2.0 - 2.0, 2.0)),
            ("top", (0.0, -h - 6.0, w / 2.0, 2.0))]);
}

fn lever(p: &mut P, o: &O) {
    let (s, op) = (o.s, o.open);
    p.shadow(0.0, 0.0, 8.0, 2.0);
    p.dw(bx(-8.0 * s, -8.0 * s, 16.0 * s, 8.0 * s, 4.0), o.m("stone"), dr().texf(t_stone(p.seed, 0.0, 0.0, 4.0, 8.0)));
    p.dw(bx4(-1.5, -7.0 * s, 3.0, 2.0), "coal", dr().i(0.0).plain());
    let a = radians(-55.0 + 110.0 * op);
    let tip = (a.sin() * 14.0 * s, -6.0 * s - a.cos() * 14.0 * s);
    p.draw(line(0.0, -6.0 * s, tip.0, tip.1, 2.0, 3.0), "iron");
    p.draw(ball1(tip.0, tip.1, 2.6, 2.6), "red");
    p.rivets(&[(-6.0 * s, -5.0 * s), (5.0 * s, -5.0 * s)], "iron");
}

fn lectern(p: &mut P, o: &O) {
    let (s, m, op) = (o.s, o.m("wood.walnut"), o.open);
    p.shadow(0.0, 0.0, 10.0, 3.0);
    p.draw(bx(-8.0 * s, -3.0, 16.0 * s, 3.0, 2.0), m);
    p.draw(bx4(-2.0, -26.0 * s, 4.0, 24.0 * s), m);
    p.draw(poly(vec![(-11.0 * s, -26.0 * s), (11.0 * s, -26.0 * s), (9.0 * s, -34.0 * s), (-9.0 * s, -34.0 * s)], k(3.6)), m);
    if op < 0.5 {
        p.draw(bx(-7.0 * s, -35.0 * s, 14.0 * s, 6.0 * s, 3.0), "cloth.maroon");
        p.dw(bx4(-7.0 * s, -31.0 * s, 14.0 * s, 2.0), "parchment", dr().i(4.0));
        p.put(-6.0 * s, -35.0 * s, "gold", 5.0, false);
        p.put(6.0 * s, -35.0 * s, "gold", 5.0, false);
    } else {
        for side in [-1.0, 1.0] {
            p.dw(poly(vec![(0.0, -34.0 * s), (side * 10.0 * s, -35.0 * s), (side * 10.0 * s, -28.0 * s), (0.0, -28.0 * s)],
                      move |x, _y| if x.abs() < 8.0 * s { 5.0 } else { 4.0 }), "parchment",
                 dr().tex(move |x, y, i| if fmod(y, 2.0) == 0.0 && 1.5 < x.abs() && x.abs() < 8.0 * s && fmod(x * 7.0 + y, 5.0) != 0.0 { 2.5 } else { i }));
        }
        p.dw(bx4(-0.5, -35.0 * s, 1.0, 7.0), "parchment", dr().i(2.0));
        p.draw(line(2.0, -28.0 * s, 2.0, -24.0 * s, 1.0, 4.0), "cloth.red");
    }
}

fn scroll_rack(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("wood.oak"));
    let (w, h) = (30.0 * s, 36.0 * s);
    p.shadow(0.0, 0.0, w / 2.0 + 2.0, 3.0);
    p.draw(bx(-w / 2.0, -h, w, h, 4.0), m);
    for r_ in 0..4 {
        for c in 0..4 {
            let (x, y) = (-w / 2.0 + 3.0 + c as f64 * (w - 6.0) / 4.0, -h + 6.0 + r_ as f64 * (h - 9.0) / 4.0);
            p.dw(bx4(x, y, (w - 6.0) / 4.0 - 1.0, (h - 9.0) / 4.0 - 1.0), "coal", dr().i(0.0).plain());
            for kk in 0..((pr!(p; r_, c) * 3.0) as i64) {
                p.draw(ball(x + 2.0 + kk as f64 * 2.0, y + 4.0 - (kk % 2) as f64, 1.7, 1.7, 3.0, 5.0), "parchment");
            }
        }
    }
}

// ---------------------------------------------------------------- props: lights

fn torch(p: &mut P, o: &O) {
    let s = o.s;
    p.shadow(0.0, 0.0, 4.0, 2.0);
    p.draw(bx4(-1.0, -26.0 * s, 3.0, 26.0 * s), o.m("wood.brown"));
    p.draw(bx(-2.0, -30.0 * s, 5.0, 5.0, 2.0), "cloth.brown");
    p.dw(bx4(-2.0, -27.0 * s, 5.0, 1.0), "iron", dr().i(2.0));
    p.flame(0.5, -29.0 * s, 7.0 * s, 13.0 * s, 0.0, true);
}

fn brazier(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("iron"));
    p.shadow(0.0, 0.0, 10.0, 3.0);
    for lxx in [-7.0, 0.0, 7.0] {
        p.draw(line(lxx * 0.5 * s, -12.0 * s, lxx * s, 0.0, 2.0, if lxx > 0.0 { 2.0 } else { 3.0 }), m);
    }
    p.dw(ball(0.0, -16.0 * s, 11.0 * s, 6.0 * s, 1.0, 4.0), m, dr().clip(move |_x, y| y >= -18.0 * s));
    p.draw(cylr(0.0, -18.0 * s, 11.0 * s, 1.0, 3.5 * s), m);
    p.draw(ball(0.0, -19.0 * s, 8.0 * s, 2.4 * s, 1.0, 3.0), "coal");
    for (kk, dx) in [-4.0, 3.0, 0.0].into_iter().enumerate() {
        p.flame(dx * s, -18.0 * s, 7.0 * s, (10.0 + 4.0 * b2f(kk == 2)) * s, kk as f64, kk == 2);
    }
}

fn candle(p: &mut P, o: &O) {
    let s = o.s;
    let n = 1 + (pr!(p; 31) * 3.0) as i64;
    p.shadow(0.0, 0.0, 6.0, 2.0);
    p.draw(cylr(0.0, -1.0, 6.0 * s, 1.0, 2.0), o.m("brass"));
    for kk in 0..n {
        let (cx, h) = ((kk as f64 - (n - 1) as f64 / 2.0) * 4.0, (9 - 3 * (kk % 2)) as f64 * s);
        p.draw(cylr(cx, -2.0, 1.5, h, 0.8), "wax");
        p.put(cx + 1.0, -2.0 - h * 0.5, "wax", 5.0, false);
        p.flame(cx, -3.0 - h, 3.0, 5.0, kk as f64, kk == 0);
    }
}

fn lantern(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("iron"));
    p.shadow(0.0, 0.0, 6.0, 2.0);
    p.draw(bx(-6.0 * s, -4.0, 12.0 * s, 4.0, 1.0), m);
    let flick = b2f((p.t * 5 / 3).rem_euclid(3) == 0);
    p.dw(bx4(-5.0 * s, -18.0 * s, 10.0 * s, 14.0 * s), fire(),
         dr().i(2.0 - flick).glow().tex(move |x, y, i| if x.abs() < 2.0 && y > -14.0 * s { i - 1.0 } else { i }));
    p.flame(0.5, -7.0 * s, 3.0, 6.0, 0.0, false);
    for bxx in [-6.0 * s, 5.0 * s, -0.5] {
        p.dw(bx4(bxx, -18.0 * s, if bxx == -0.5 { 1.0 } else { 1.5 }, 14.0 * s), m, dr().i(2.0));
    }
    p.draw(poly(vec![(-7.0 * s, -18.0 * s), (7.0 * s, -18.0 * s), (3.0 * s, -24.0 * s), (-3.0 * s, -24.0 * s)], k(3.0)), m);
    p.draw(ring(0.0, -27.0 * s, 2.5, 2.5, 1.0, 3.0), m);
    p.lights.push((0.0, -11.0 * s, 2.5));
}

fn campfire(p: &mut P, o: &O) {
    let s = o.s;
    for kk in 0..9 {
        let a = TAU * kk as f64 / 9.0;
        let kf = kk as f64;
        p.draw(ballb(a.cos() * 12.0 * s, -5.0 + a.sin() * 5.0 * s, 3.0, 2.4, 1.0, 5.0,
                     Some(Rc::new(move |t: f64| 1.0 + 0.15 * (3.0 * t + kf).sin()))), o.m("stone"));
    }
    for (a, b) in [(-9.0, 7.0), (9.0, -7.0)] {
        p.draw(line(a * s, -3.0, b * s, -9.0, 3.0, 3.0), "wood.brown");
    }
    p.draw(ball(0.0, -6.0, 6.0 * s, 2.5, 1.0, 3.0), "coal");
    for (kk, dx) in [-4.0, 4.0, 0.0].into_iter().enumerate() {
        p.flame(dx * s, -5.0, 8.0 * s, (12.0 + 6.0 * b2f(kk == 2)) * s, kk as f64, kk == 2);
    }
}

fn hearth(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("stone"));
    let w = 58.0 * s;
    p.shadow(0.0, 0.0, w / 2.0 + 3.0, 4.0);
    p.dw(bx(-w / 2.0, -64.0 * s, w, 64.0 * s, 6.0), m, dr().texf(t_stone(p.seed, 0.0, 0.0, 6.0, 10.0)));
    p.dw(bx(-w / 2.0 + 10.0, -92.0 * s, w - 20.0, 30.0 * s, 4.0), m, dr().texf(t_stone(p.seed, 0.0, 0.0, 6.0, 10.0)));
    let arch = move |x: f64, y: f64| x.abs() < 16.0 * s && (y > -22.0 * s || x * x + pw(y + 22.0 * s, 2.0) < pw(16.0 * s, 2.0));
    p.dw(sh(-17.0 * s, -40.0 * s, 17.0 * s, 0.0, move |x, y| if arch(x, y) { Some(0.0) } else { None }), "coal",
         dr().plain().tex(|_x, y, _i| if y > -6.0 { 1.0 } else { 0.0 }));
    p.draw(bx(-w / 2.0 - 2.0, -46.0 * s, w + 4.0, 5.0, 2.0), "wood.walnut");
    for a in [(-9.0, 7.0), (9.0, -7.0)] {
        p.draw(line(a.0 * s, -2.0, a.1 * s, -7.0, 3.0, 3.0), "wood.brown");
    }
    for (kk, dx) in [-6.0, 5.0, 0.0].into_iter().enumerate() {
        p.flame(dx * s, -4.0, 8.0 * s, (12.0 + 7.0 * b2f(kk == 2)) * s, kk as f64, kk == 2);
    }
    p.draw(line(10.0 * s, -38.0 * s, 10.0 * s, -22.0 * s, 1.0, 2.0), "iron");
    p.dw(ball(10.0 * s, -19.0 * s, 5.0, 4.0, 1.0, 4.0), "iron", dr().clip(move |_x, y| y > -21.0 * s));
    for kk in 0..3 {
        p.draw(cylr(-w / 2.0 + 6.0 + kk as f64 * 6.0, -46.0 * s, 2.0, 5.0, 1.0), ["clay", "pewter", "clay"][kk]);
    }
}

fn cookpot(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("iron"));
    for kk in 0..7 {
        let a = TAU * kk as f64 / 7.0;
        p.draw(ball1(a.cos() * 10.0 * s, -4.0 + a.sin() * 4.0 * s, 2.4, 2.0), "stone");
    }
    for (a, b) in [(-8.0, 6.0), (8.0, -6.0)] {
        p.draw(line(a * s, -2.0, b * s, -6.0, 2.4, 3.0), "wood.brown");
    }
    for (kk, dx) in [-3.0, 3.0].into_iter().enumerate() {
        p.flame(dx * s, -4.0, 6.0 * s, 8.0 * s, kk as f64, kk == 0);
    }
    for (x0, x1) in [(-13.0, -1.0), (13.0, 1.0), (0.0, 0.0)] {
        p.draw(line(x0 * s, if x1 != 0.0 { 0.0 } else { -2.0 }, x1 * s, -38.0 * s, 2.0, if x0 <= 0.0 { 3.0 } else { 2.0 }), "wood.brown");
    }
    p.draw(line(0.0, -38.0 * s, 0.0, -24.0 * s, 1.0, 2.0), m);
    p.dw(ball(0.0, -16.0 * s, 8.0 * s, 7.0 * s, 1.0, 4.0), m, dr().clip(move |_x, y| y > -20.0 * s));
    p.draw(cylr(0.0, -20.0 * s, 8.0 * s, 1.0, 2.5 * s), m);
    p.draw(ball(0.0, -21.0 * s, 6.0 * s, 1.6 * s, 2.0, 4.0), "roast");
    for kk in 0..3 {
        let ph = (p.t + kk * 3).rem_euclid(N_ANIM) as f64;
        if ph < 5.0 {
            p.put(-3.0 + kk as f64 * 3.0, -25.0 * s - ph * 1.5, grey6([200, 200, 208]), 0.0, true);
        }
    }
}

// ---------------------------------------------------------------- props: outdoors

fn tree(p: &mut P, o: &O) {
    let (s, v) = (o.s, o.v().unwrap_or("oak"));
    let trunk = if v != "dead" { "bark" } else { o.m("deadwood") };
    let leaf = o.mat.as_deref().unwrap_or(if v == "pine" { "pine" } else { "leaf" });
    let lt = t_speckle(p.seed, 0.16);
    let ph = p.ph();
    p.att(&[("front", (0.0, -10.0 * s, 3.0 * s, 6.0 * s)), ("lock", (0.0, -6.0 * s, 3.0 * s, 3.0)), ("eyes", (0.0, -14.0 * s, 3.0 * s, 3.0)),
            ("mouth", (0.0, -9.0 * s, 3.0 * s, 2.0))]);
    let xtex = |x: f64, _y: f64, i: f64| if fmod(x, 3.0) == 0.0 { i - 1.0 } else { i };
    if v == "pine" {
        p.shadow(2.0, -1.0, 16.0 * s, 5.0 * s);
        p.dw(cyln(0.0, -1.0, 3.5 * s, 12.0 * s), trunk, dr().tex(xtex));
        let top = -9.0 * s - 3.0 * 13.0 * s - 22.0 * s;
        let sway = move |y: f64| rnd(ph.sin() * pmax(0.0, (-9.0 * s - y) / (-top)) * 1.4) as i64;
        for j in 0..4 {
            let (yb, w, h) = (-9.0 * s - j as f64 * 13.0 * s, (24 - 5 * j) as f64 * s, 22.0 * s);
            let mut pts = vec![(0.0, yb - h)];
            for kk in 0..7 {
                pts.push((-w + 2.0 * w * kk as f64 / 6.0, yb + (if kk % 2 != 0 { 2.5 } else { -1.0 }) * s));
            }
            let shp = poly(pts, move |x, y| (if x < -w * 0.35 { 4.6 } else if x < w * 0.2 { 3.4 } else { 2.3 }) - (if y > yb - 2.0 { 0.8 } else { 0.0 }));
            p.dw(shift(shp, sway), leaf, dr().texf(lt.clone()));
        }
    } else if v == "palm" {
        p.shadow(8.0, -1.0, 16.0 * s, 4.0 * s);
        let lean = (pr!(p; 41) - 0.3) * 16.0 * s;
        let top = (lean, -52.0 * s);
        for kk in 0..16 {
            let u = kk as f64 / 15.0;
            p.dw(ball(lean * u * u, -u * 52.0 * s, 3.4 * s, 2.6 * s, 2.0, 4.0), trunk, dr().add(if kk % 2 != 0 { -0.8 } else { 0.0 }));
        }
        for kk in 0..7 {
            let a = PI * (kk as f64 / 6.0) * 1.1 - 0.05 + pr!(p; kk, 42) * 0.2;
            let l = (20.0 + pr!(p; kk, 43) * 8.0) * s;
            let mut prev = top;
            for j in 1..9 {
                let u = j as f64 / 8.0;
                let droop = l * 0.7 * u * u + (ph + kk as f64).sin() * u * 1.6;
                let q = (top.0 - a.cos() * l * u, top.1 - a.sin() * l * 0.6 * u + droop);
                p.dw(line(prev.0, prev.1, q.0, q.1, 5.0 * (1.0 - u * 0.6) * s, if a.cos() > 0.0 { 4.0 } else { 3.0 }), leaf,
                     dr().tex(|x, y, i| if fmod(x + y, 3.0) == 0.0 { i - 1.0 } else { i }));
                prev = q;
            }
        }
        for kk in 0..3 {
            p.draw(ball1(top.0 - 3.0 + kk as f64 * 3.0, top.1 + 4.0, 2.0, 2.0), "wood.brown");
        }
    } else if v == "dead" {
        p.shadow(2.0, -1.0, 10.0 * s, 3.0 * s);
        #[allow(clippy::too_many_arguments)]
        fn branch(p: &mut P, trunk: &str, x: f64, y: f64, a: f64, l: f64, w: f64, d: i64) {
            let (x2, y2) = (x + a.cos() * l, y - a.sin() * l);
            p.draw(line(x, y, x2, y2, w, if a.cos() < 0.2 { 3.0 } else { 2.0 }), trunk);
            if d != 0 {
                for (kk, da) in [-0.55, 0.5].into_iter().enumerate() {
                    let na = a + da + (pr!(p; d, kk, x2) - 0.5) * 0.5;
                    let nl = l * (0.62 + pr!(p; d, kk) * 0.15);
                    branch(p, trunk, x2, y2, na, nl, pmax(1.0, w - 1.2), d - 1);
                }
            }
        }
        let a0 = PI / 2.0 + (pr!(p; 44) - 0.5) * 0.3;
        branch(p, trunk, 0.0, 0.0, a0, 24.0 * s, 5.0 * s, 3);
    } else {
        p.shadow(3.0, -1.0, 20.0 * s, 6.0 * s);
        p.dw(cyln(0.0, -1.0, 4.0 * s, 26.0 * s), trunk, dr().tex(xtex));
        for dx in [-5.0, 4.0] {
            p.draw(ball(dx * s, -2.0, 3.0 * s, 2.0 * s, 1.0, 3.0), trunk);
        }
        let mut blobs = vec![(0.0, -42.0 * s, 17.0 * s)];
        for kk in 0..7 {
            let a = TAU * kk as f64 / 7.0 + pr!(p; 45) * TAU;
            let d = (11.0 + pr!(p; kk, 46) * 5.0) * s;
            blobs.push((a.cos() * d * 1.1, -40.0 * s + a.sin() * d * 0.8, (9.0 + pr!(p; kk, 47) * 4.0) * s));
        }
        let sway = move |y: f64| rnd(ph.sin() * pmax(0.0, (-30.0 * s - y) / (30.0 * s)) * 1.2) as i64;
        let mut sb = blobs.clone();
        sb.sort_by(|a, b| a.1.partial_cmp(&b.1).unwrap());
        for &(bxx, byy, br) in &sb {
            let shp = ballb(bxx, byy, br, br * 0.9, 1.3, 5.0, Some(Rc::new(move |t: f64| 1.0 + 0.08 * (5.0 * t + bxx).sin())));
            p.dw(shift(shp, sway), leaf, dr().texf(lt.clone()));
        }
        if pr!(p; 48) < 0.35 {
            for kk in 0..8 {
                let (bxx, byy, br) = blobs[kk % blobs.len()];
                let c = if pr!(p; 51) < 0.6 { "red" } else { "pink" };
                p.put(bxx + (pr!(p; kk, 49) - 0.5) * br + sway(rnd(byy)) as f64, byy + (pr!(p; kk, 50) - 0.3) * br, c, 4.0, false);
            }
        }
    }
}

fn bush(p: &mut P, o: &O) {
    let (s, leaf) = (o.s, o.m("leaf"));
    p.shadow(1.0, 0.0, 14.0 * s, 3.0);
    for kk in 0..5 {
        p.dw(ball((kk as f64 - 2.0) * 5.0 * s + (pr!(p; kk, 51) - 0.5) * 4.0, -8.0 * s - (kk % 2) as f64 * 3.0 * s,
                  (6.0 + pr!(p; kk, 52) * 3.0) * s, 6.0 * s, 1.3, 5.0), leaf, dr().texf(t_speckle(p.seed, 0.18)));
    }
    if pr!(p; 53) < 0.5 {
        for kk in 0..6 {
            let c = if pr!(p; 56) < 0.5 { "red" } else { "blue" };
            p.put((pr!(p; kk, 54) - 0.5) * 20.0 * s, -4.0 - pr!(p; kk, 55) * 10.0 * s, c, 4.0, false);
        }
    }
}

fn rock_big(p: &mut P, o: &O, big: f64) {
    let (s, m) = (o.s * big, o.m("stone"));
    let (rx, ry) = (10.0 * s, 7.0 * s);
    p.shadow(1.0, 0.0, rx + 2.0, 3.0 * big);
    let ph = [pr!(p; 61) * TAU, pr!(p; 62) * TAU];
    let bump: Rc<dyn Fn(f64) -> f64> = Rc::new(move |t: f64| 1.0 + 0.16 * (3.0 * t + ph[0]).sin() + 0.08 * (5.0 * t + ph[1]).sin());
    let seed = p.seed;
    p.dw(ballb(0.0, -ry + 1.0, rx, ry, 1.0, 5.0, Some(bump.clone())), m,
         dr().tex(move |x, y, i| i.floor() + if hk!(seed; fdiv(x, 3.0), fdiv(y, 3.0)) > 0.8 { 0.6 } else { 0.0 }));
    if big > 1.0 {
        p.draw(ballb(rx * 0.95, -3.0, rx * 0.35, ry * 0.35, 1.0, 5.0, Some(bump)), m);
        p.draw(line(-rx * 0.2, -ry * 1.4, rx * 0.1, -ry * 0.7, 1.0, 1.0), m);
    }
}
fn rock(p: &mut P, o: &O) {
    rock_big(p, o, 1.0)
}
fn boulder(p: &mut P, o: &O) {
    rock_big(p, o, 2.0)
}

fn log(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("bark"));
    let (x0, x1, ry) = (-24.0 * s, 22.0 * s, 6.0 * s);
    p.shadow(0.0, 0.0, 26.0 * s, 3.0);
    let seed = p.seed;
    p.dw(hcyl(x0, x1, -ry, ry), m, dr().tex(move |x, y, i| if hk!(seed; fdiv(x, 4.0), y) < 0.15 { i - 1.0 } else { i }));
    p.dw(ball1(x0, -ry, ry * 0.55, ry), "wood.tan",
         dr().tex(move |x, y, _i| if fmod(rnd(hypot((x - x0) * 1.8, y + ry)), 3.0) == 0.0 { 2.0 } else { 4.0 }));
    if pr!(p; 63) < 0.5 {
        p.draw(line(4.0, -2.0 * ry, 8.0, -2.0 * ry - 5.0, 1.4, 3.0), "leaf");
    }
}

fn stump(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("bark"));
    p.shadow(1.0, 0.0, 11.0 * s, 3.0);
    for dx in [-8.0, 7.0] {
        p.draw(ball(dx * s, -2.0, 3.5 * s, 2.2, 1.0, 3.0), m);
    }
    p.dw(cyl(0.0, -1.0, 8.0 * s, 9.0 * s), m, dr().tex(|x, _y, i| if fmod(x, 3.0) == 0.0 { i - 1.0 } else { i }));
    p.dw(ball1(0.0, -1.0 - 9.0 * s, 7.0 * s, 3.0 * s), "wood.tan",
         dr().tex(move |x, y, _i| if fmod(rnd(hypot(x, (y + 1.0 + 9.0 * s) * 2.3)), 3.0) == 0.0 { 2.0 } else { 4.0 }));
    if pr!(p; 64) < 0.4 {
        p.draw(line(3.0, -9.0 * s - 2.0, -2.0, -9.0 * s - 6.0, 1.5, 4.0), "iron");
        p.draw(bx4(-5.0, -9.0 * s - 9.0, 5.0, 4.0), "steel");
    }
}

fn flowers(p: &mut P, o: &O) {
    let s = o.s;
    let cols = ["red", "yellow", "purple", "white", "pink", "blue"];
    for kk in 0..(6 + (pr!(p; 71) * 4.0) as i64) {
        let (x, y) = ((pr!(p; kk, 72) - 0.5) * 24.0 * s, -1.0 - pr!(p; kk, 73) * 8.0 * s);
        let h = 3.0 + (pr!(p; kk, 74) * 4.0).trunc();
        let sw = rnd((p.ph() + kk as f64).sin() * 0.6);
        p.draw(line(x, y, x + sw, y - h, 1.0, 2.0), "grass");
        p.put(x - 1.0, y - 2.0, "leaf", 4.0, false);
        let c: &str = match &o.mat {
            Some(m) => m.as_str(),
            None => cols[(pr!(p; kk, 75) * cols.len() as f64) as usize],
        };
        for (dx, dy) in [(0.0, -1.0), (-1.0, 0.0), (1.0, 0.0), (0.0, 1.0)] {
            p.put(x + sw + dx, y - h + dy, c, 4.0, false);
        }
        p.put(x + sw, y - h, if c != "yellow" { "yellow" } else { "orange" }, 5.0, false);
    }
}

fn mushrooms(p: &mut P, o: &O) {
    let s = o.s;
    let m: String = o.mat.clone().unwrap_or_else(|| ["red", "brown", "purple", "orange"][(pr!(p; 80) * 4.0) as usize].to_string());
    for kk in 0..(2 + (pr!(p; 81) * 3.0) as i64) {
        let (x, h, r) = ((kk as f64 - 1.0) * 7.0 * s + (pr!(p; kk, 82) - 0.5) * 4.0, (4.0 + pr!(p; kk, 83) * 4.0) * s, (3.5 + pr!(p; kk, 84) * 2.5) * s);
        p.shadow(x, 0.0, r, 1.5);
        p.draw(cylr(x, -1.0, 1.5 * s, h, 0.7), "wax");
        p.dw(ball(x, -1.0 - h, r, r * 0.8, 2.0, 5.0), &m, dr().clip(move |_x, yy| yy < -h + 1.0));
        for j in 0..3 {
            p.put(x + (pr!(p; kk, j, 85) - 0.5) * r * 1.2, -1.0 - h - pr!(p; kk, j, 86) * r * 0.6, "white", 5.0, false);
        }
    }
}

fn fence(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("wood.tan"));
    p.seam = Some((-16, 15));
    for y in [-18.0 * s, -10.0 * s] {
        p.dw(sh(-16.0, y, 16.0, y + 3.0, move |_x, yy| Some(if yy < y + 1.0 { 4.4 } else if yy >= y + 2.0 { 2.0 } else { 3.2 })), m,
             dr().tex(|x, _yy, i| if fmod(x, 7.0) == 0.0 && i < 4.0 { i - 1.0 } else { i }));
    }
    for x in [-12.0, 4.0] {
        p.draw(poly(vec![(x, -2.0), (x + 4.0, -2.0), (x + 4.0, -24.0 * s), (x + 2.0, -27.0 * s), (x, -24.0 * s)],
                    move |xx, _yy| if xx < x + 2.0 { 4.0 } else { 2.0 }), m);
        p.shadow(x + 2.0, 0.0, 3.0, 1.5);
        p.rivets(&[(x + 1.0, rnd(-17.0 * s)), (x + 1.0, rnd(-9.0 * s))], "iron");
    }
}

fn signpost(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("wood.tan"));
    p.shadow(0.0, 0.0, 4.0, 2.0);
    p.draw(bx4(-1.5, -34.0 * s, 4.0, 34.0 * s), "wood.brown");
    let all = [(-31.0 * s, 1.0), (-22.0 * s, -1.0), (-14.0 * s, 1.0)];
    let nb = 1 + (pr!(p; 65) * 3.0) as usize;
    for &(y, d) in &all[..nb] {
        let x0 = if d > 0.0 { 0.0 } else { 2.0 };
        let pts = vec![(x0 - d * 3.0, y), (x0 + d * 15.0, y), (x0 + d * 19.0, y + 3.0), (x0 + d * 15.0, y + 6.0), (x0 - d * 3.0, y + 6.0)];
        p.dw(poly(pts, k(3.5)), m, dr().tex(move |x, yy, i| if yy == (y + 3.0).floor() && fmod(x, 2.0) != 0.0 { 2.0 } else { i }));
    }
}

fn well(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("stone"));
    p.shadow(1.0, 0.0, 17.0 * s, 4.0);
    p.dw(cylr(0.0, -6.0, 15.0 * s, 12.0 * s, 6.0 * s), m, dr().texf(t_stone(p.seed, 0.0, 0.0, 5.0, 8.0)));
    p.draw(ball(0.0, -6.0 - 12.0 * s, 11.0 * s, 3.6 * s, 1.0, 2.4), "water");
    let gx = -6.0 + ((p.t * 3).rem_euclid(12)) as f64;
    p.put(gx, -6.0 - 12.0 * s, "water", 5.0, true);
    p.put(gx + 1.0, -6.0 - 12.0 * s, "water", 5.0, true);
    for x in [-14.0 * s, 12.0 * s] {
        p.draw(bx4(x, -44.0 * s, 3.0, 30.0 * s), "wood.brown");
    }
    p.dw(bx4(-14.0 * s, -37.0 * s, 28.0 * s, 2.0), "wood.brown", dr().i(4.0));
    p.draw(line(0.0, -35.0 * s, 0.0, -26.0 * s, 1.0, 1.0), "rope");
    p.draw(bx(-3.0, -27.0 * s, 6.0, 5.0, 1.0), "wood.oak");
    p.dw(bx4(-3.0, -25.0 * s, 6.0, 1.0), "iron", dr().i(2.0));
    p.dw(poly(vec![(-19.0 * s, -42.0 * s), (19.0 * s, -42.0 * s), (12.0 * s, -54.0 * s), (-12.0 * s, -54.0 * s)], k(3.0)), "shingle",
         dr().texf(t_roof("wood", p.seed, -54.0)));
}

fn edge_wheel(p: &mut P, cx: f64, cy: f64, r: f64, m: &str) {
    p.dw(bx(cx - 2.0, cy - r, 4.0, 2.0 * r, 0.0), m, dr().i(if cx < 0.0 { 3.0 } else { 2.0 }));
    p.dw(bx4(cx - 2.0, cy + r - 2.0, 4.0, 2.0), "iron", dr().i(2.0));
    p.dw(bx4(cx - 2.0, cy - r, 4.0, 1.0), "iron", dr().i(4.0));
    p.draw(ball1(cx + if cx < 0.0 { 2.0 } else { -2.0 }, cy, 1.8, 2.2), "iron");
}

#[allow(clippy::too_many_arguments)]
fn front_body(p: &mut P, _s: f64, w: f64, yb: f64, h: f64, top: f64, m: &str, back: bool) {
    p.dw(bx(-w / 2.0, yb - h, w, h, top), m, dr().texf(planks_y(rnd(yb - h + top), 5.0)));
    if back {
        for kk in 0..2 {
            p.dw(bx4(-w / 2.0 + 3.0 + kk as f64 * (w - 9.0), yb - h + top + 2.0, 3.0, 2.0), "iron", dr().i(2.0));
        }
    }
}

fn wheel(p: &mut P, cx: f64, cy: f64, r: f64, m: &str) {
    p.dw(ball(cx, cy, r, r, 2.0, 4.0), m, dr().clip(move |x, y| hypot(x + 0.5 - cx, y + 0.5 - cy) > r - 2.5));
    p.draw(ring(cx, cy, r - 0.5, r - 0.5, 1.0, 1.5), "iron");
    for kk in 0..4 {
        let a = TAU * kk as f64 / 8.0;
        p.draw(line(cx - a.cos() * r, cy - a.sin() * r, cx + a.cos() * r, cy + a.sin() * r, 1.2, 2.0), m);
    }
    p.draw(ball1(cx, cy, 2.2, 2.2), "iron");
}

fn cart(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("wood.oak"));
    if o.facing == "south" || o.facing == "north" {
        p.shadow(2.0, -10.0, 18.0 * s, 12.0);
        for cx in [-15.0 * s, 15.0 * s] {
            edge_wheel(p, cx, -18.0 * s, 10.0 * s, "wood.brown");
        }
        front_body(p, s, 26.0 * s, -12.0 * s, 26.0 * s, 16.0 * s, m, o.facing == "north");
        for kk in 0..2 {
            p.draw(ball1(-6.0 * s + kk as f64 * 10.0, -34.0 * s, 5.0, 4.0), "burlap");
        }
        if o.facing == "south" {
            for x in [-6.0 * s, 6.0 * s] {
                p.draw(line(x, -14.0 * s, x * 1.15, -1.0, 2.0, if x < 0.0 { 3.6 } else { 2.6 }), m);
            }
        }
        return;
    }
    p.shadow(4.0, 0.0, 28.0 * s, 4.0);
    p.draw(line(12.0 * s, -14.0 * s, 34.0 * s, -6.0 * s, 2.0, 3.0), m);
    p.dw(bx(-24.0 * s, -26.0 * s, 40.0 * s, 12.0 * s, 4.0), m, dr().texf(planks_x(0.0, 6.0)));
    for kk in 0..2 {
        p.draw(ball1(-14.0 * s + kk as f64 * 9.0, -30.0 * s, 6.0, 5.0), "burlap");
    }
    wheel(p, -4.0 * s, -10.0 * s, 10.0 * s, "wood.brown");
}

fn wagon(p: &mut P, o: &O) {
    let (s, m, cl) = (o.s, "wood.oak", o.m("canvas"));
    if o.facing == "south" || o.facing == "north" {
        let w = 46.0 * s;
        p.shadow(3.0, -18.0, w / 2.0 + 6.0, 20.0);
        for cx in [-w / 2.0 - 2.0, w / 2.0 + 2.0] {
            edge_wheel(p, cx, -28.0 * s, 14.0 * s, "wood.brown");
        }
        front_body(p, s, w, -20.0 * s, 18.0 * s, 6.0 * s, m, o.facing == "north");
        p.dw(ball(0.0, -38.0 * s, w / 2.0 + 2.0, 30.0 * s, 2.4, 5.0), cl,
             dr().clip(move |_x, y| y < -38.0 * s).tex(|_x, y, i| if fmod(y, 9.0) == 0.0 { i - 1.2 } else { i }));
        p.dw(ball(0.0, -38.0 * s, w / 2.0 - 6.0, 22.0 * s, 0.0, 1.0), "coal", dr().clip(move |_x, y| y < -38.0 * s).plain());
        p.dw(ring(0.0, -38.0 * s, w / 2.0 - 4.0, 24.0 * s, 1.6, 2.0), "wood.brown", dr().clip(move |_x, y| y < -38.0 * s));
        if o.facing == "south" {
            p.draw(bx(-10.0 * s, -22.0 * s, 20.0 * s, 4.0, 2.0), m);
            for x in [-7.0 * s, 7.0 * s] {
                p.draw(line(x, -20.0 * s, x * 1.3, -1.0, 2.4, if x < 0.0 { 3.6 } else { 2.6 }), m);
            }
        }
        return;
    }
    p.shadow(4.0, 0.0, 46.0 * s, 6.0);
    wheel(p, 26.0 * s, -14.0 * s, 12.0 * s, "wood.brown");
    p.dw(bx(-40.0 * s, -34.0 * s, 76.0 * s, 16.0 * s, 5.0), m, dr().texf(planks_y(0.0, 4.0)));
    p.draw(line(36.0 * s, -22.0 * s, 60.0 * s, -10.0 * s, 2.5, 3.0), m);
    p.dw(ball(-2.0 * s, -34.0 * s, 38.0 * s, 26.0 * s, 2.4, 5.0), cl, dr().clip(move |_x, y| y < -34.0 * s).tex(|x, _y, i| {
        if fmod(x + 40.0, 14.0) == 0.0 { i - 1.3 } else if fmod(x + 40.0, 14.0) == 1.0 { i + 0.5 } else { i }
    }));
    p.dw(ball(-40.0 * s, -42.0 * s, 4.0, 9.0, 0.0, 1.0), "coal", dr().clip(move |x, _y| x > -40.0 * s).plain());
    for cx in [-28.0 * s, 20.0 * s] {
        wheel(p, cx, -13.0 * s, 13.0 * s, "wood.brown");
    }
}

fn tent(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("canvas"));
    p.shadow(6.0, 0.0, 30.0 * s, 5.0);
    let (axx, ayy) = (0.0, -40.0 * s);
    p.dw(poly(vec![(axx, ayy), (axx + 12.0 * s, ayy - 8.0 * s), (36.0 * s, -8.0 * s), (26.0 * s, 0.0)], k(2.4)), m,
         dr().tex(|x, y, i| if fmod(x - y, 7.0) == 0.0 { i - 0.6 } else { i }));
    let stripes = pr!(p; 66) < 0.4;
    p.dw(poly(vec![(axx, ayy), (26.0 * s, 0.0), (-26.0 * s, 0.0)], move |x, _y| if x < -8.0 * s { 4.4 } else if x < 8.0 * s { 3.6 } else { 3.0 }), m,
         dr().texm(move |x, _y, i| if fmod(fdiv(x, 4.0), 2.0) != 0.0 && stripes { Tx::M("cloth.red", i) } else { Tx::V(i) }));
    p.dw(poly(vec![(0.0, -26.0 * s), (8.0 * s, 0.0), (-8.0 * s, 0.0)], |x, _y| if x > -2.0 { 0.0 } else { 1.0 }), m, dr().plain());
    p.draw(line(0.0, -26.0 * s, -7.0 * s, -1.0, 1.0, 5.0), m);
    p.draw(line(0.0, ayy, 0.0, ayy - 5.0, 1.5, 3.0), "wood.brown");
    for x in [-26.0 * s, 26.0 * s] {
        p.draw(line(x * 0.9, -2.0, x * 1.25, 0.0, 1.0, 2.0), "rope");
    }
}

fn gravestone(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("granite"));
    p.shadow(2.0, 0.0, 10.0 * s, 3.0);
    p.draw(ball(0.0, 1.0, 10.0 * s, 3.0, 1.0, 3.0), "dirt");
    let v = o.v().unwrap_or("round");
    if v == "cross" {
        p.draw(bx4(-2.5 * s, -28.0 * s, 5.0 * s, 28.0 * s), m);
        p.draw(bx(-9.0 * s, -22.0 * s, 18.0 * s, 5.0 * s, 2.0), m);
    } else if v == "obelisk" {
        p.draw(poly(vec![(-6.0 * s, 0.0), (6.0 * s, 0.0), (3.0 * s, -30.0 * s), (0.0, -34.0 * s), (-3.0 * s, -30.0 * s)],
                    |x, _y| if x < 0.0 { 4.0 } else { 2.6 }), m);
    } else {
        p.draw(bx4(-8.0 * s, -18.0 * s, 16.0 * s, 18.0 * s), m);
        if v == "round" {
            p.dw(ball(0.0, -18.0 * s, 8.0 * s, 6.0 * s, 2.5, 5.0), m, dr().clip(move |_x, y| y < -18.0 * s));
        } else {
            p.draw(bx(-9.0 * s, -21.0 * s, 18.0 * s, 4.0, 2.0), m);
        }
        p.draw(line(0.0, -21.0 * s, 0.0, -9.0 * s, 1.0, 1.0), m);
        p.draw(line(-3.0 * s, -17.0 * s, 3.0 * s, -17.0 * s, 1.0, 1.0), m);
    }
    p.att(&[("front", (0.0, -10.0 * s, 5.0 * s, 7.0 * s)), ("eyes", (0.0, -16.0 * s, 5.0 * s, 2.0)), ("mouth", (0.0, -10.0 * s, 4.0 * s, 2.0)),
            ("lock", (0.0, -5.0 * s, 4.0 * s, 3.0)), ("top", (0.0, -26.0 * s, 6.0 * s, 2.0))]);
}

fn pillar(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("marble"));
    p.shadow(2.0, 0.0, 12.0 * s, 3.0);
    p.draw(bx(-10.0 * s, -7.0 * s, 20.0 * s, 7.0 * s, 3.0), m);
    p.dw(cyln(0.0, -7.0 * s, 7.0 * s, 46.0 * s), m, dr().tex(|x, _y, i| if fmod(x, 3.0) == 0.0 { i - 1.0 } else { i }));
    p.draw(bx(-10.0 * s, -60.0 * s, 20.0 * s, 7.0 * s, 3.0), m);
    p.dw(bx4(-8.0 * s, -62.0 * s, 16.0 * s, 2.0), m, dr().i(4.0));
    p.att(&[("front", (0.0, -30.0 * s, 6.0 * s, 16.0 * s)), ("eyes", (0.0, -48.0 * s, 6.0 * s, 3.0)), ("mouth", (0.0, -40.0 * s, 6.0 * s, 3.0)),
            ("lock", (0.0, -4.0 * s, 9.0 * s, 3.0)), ("top", (0.0, -62.0 * s, 8.0 * s, 2.0))]);
}

fn crystals(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("amethyst"));
    p.shadow(1.0, 0.0, 13.0 * s, 3.0);
    let n = 3 + (pr!(p; 91) * 3.0) as i64;
    let pulse = rnd(p.ph().sin() * 0.8);
    let mut cs: Vec<(f64, f64, f64, f64)> = (0..n).map(|kk| {
        let kf = kk as f64 - (n - 1) as f64 / 2.0;
        (kf * 6.0 * s, (14.0 + pr!(p; kk, 92) * 16.0) * s * (if kk == n / 2 { 1.3 } else { 1.0 }),
         kf * 0.28 + (pr!(p; kk, 93) - 0.5) * 0.2, (3.0 + pr!(p; kk, 94) * 2.0) * s)
    }).collect();
    cs.sort_by(|a, b| a.partial_cmp(b).unwrap());
    cs.sort_by(|a, b| (-a.1).partial_cmp(&(-b.1)).unwrap());
    for (bxx, h, a, w) in cs {
        let (dx, dy) = (a.sin(), -a.cos());
        let tip = (bxx + dx * h, dy * h);
        let pts = vec![(bxx - w, 0.0), (bxx - w + dx * h * 0.8, dy * h * 0.8), tip, (bxx + w + dx * h * 0.8, dy * h * 0.8), (bxx + w, 0.0)];
        let axis = move |x: f64, y: f64| x + 0.5 - (bxx + dx * -(y + 0.5));
        p.dw(poly(pts, k(3.0)), m, dr().tex(move |x, y, _i| {
            (if axis(x, y) < -0.5 { 4.6 } else if axis(x, y) < 1.0 { 3.2 } else { 2.2 }) + pulse
        }));
        p.put(tip.0 - dx, tip.1 + 2.0, m, 5.0, true);
    }
    p.lights.push((0.0, -12.0 * s, 1.5));
}

fn bones(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("bone"));
    p.shadow(0.0, 0.0, 12.0, 2.0);
    for kk in 0..(2 + (pr!(p; 101) * 2.0) as i64) {
        let (x, y, a) = ((pr!(p; kk, 102) - 0.5) * 18.0, -1.0 - pr!(p; kk, 103) * 6.0, pr!(p; kk, 104) * PI);
        let (dx, dy) = (a.cos() * 5.0 * s, a.sin() * 2.0 * s);
        p.draw(line(x - dx, y - dy, x + dx, y + dy, 1.6, 4.0), m);
        for e in [-1.0, 1.0] {
            p.draw(ball(x + e * dx * 1.1, y + e * dy * 1.1, 1.6, 1.4, 3.0, 5.0), m);
        }
    }
    p.draw(ball(4.0, -5.0 * s, 4.5 * s, 4.0 * s, 2.0, 5.0), m);
    p.dw(bx4(1.5, -2.0 * s, 5.0 * s, 2.0), m, dr().i(3.0));
    for ex in [2.5, 5.5] {
        p.put(ex, -5.0 * s, "coal", 0.0, false);
    }
}

fn pots(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("clay"));
    let n = 1 + (pr!(p; 111) * 3.0) as i64;
    for kk in 0..n {
        let (x, r) = ((kk as f64 - (n - 1) as f64 / 2.0) * 11.0 * s, (5.0 + pr!(p; kk, 112) * 2.0) * s);
        let tall = pr!(p; kk, 113) < 0.4;
        p.shadow(x, 0.0, r, 2.0);
        let f = if tall { 1.3 } else { 1.0 };
        p.dw(ball(x, -r * f, r, r * f, 1.0, 5.0), m, dr().tex(move |_xx, yy, i| if yy == (-r * 1.3).floor() { i - 1.5 } else { i }));
        p.draw(cylr(x, -r * (if tall { 2.6 } else { 2.0 }) + 1.0, r * 0.45, 3.0, 1.2), m);
        if tall {
            for e in [-1.0, 1.0] {
                p.draw(ring(x + e * r * 0.75, -r * 2.2, 1.4, 2.0, 1.0, 3.0), m);
            }
        }
    }
}

fn sacks(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("burlap"));
    let n = 1 + (pr!(p; 121) * 3.0) as i64;
    for kk in 0..n {
        let x = (kk as f64 - (n - 1) as f64 / 2.0) * 12.0 * s;
        p.shadow(x, 0.0, 8.0 * s, 2.0);
        p.dw(ball(x, -8.0 * s, 7.5 * s, 8.5 * s, 1.5, 5.0), m, dr().clip(|_xx, yy| yy < 0.0).texf(t_speckle(p.seed, 0.1)));
        p.draw(ball(x, -17.0 * s, 3.0 * s, 2.5 * s, 2.0, 4.0), m);
        p.dw(bx4(x - 3.0 * s, -16.0 * s, 6.0 * s, 1.0), "rope", dr().i(2.0));
    }
    if pr!(p; 122) < 0.4 {
        for kk in 0..10 {
            p.put((pr!(p; kk, 123) - 0.3) * 14.0, -1.0 + pr!(p; kk, 124) * 2.0, "straw", 4.0, false);
        }
    }
}

fn keg(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("wood.oak"));
    p.shadow(0.0, 0.0, 14.0, 3.0);
    for x in [-9.0, 7.0] {
        p.draw(poly(vec![(x * s, 0.0), (x * s + 3.0, 0.0), (x * s + 3.0, -8.0 * s), (x * s, -8.0 * s)], k(2.6)), "wood.brown");
    }
    p.dw(hcyl(-12.0 * s, 12.0 * s, -14.0 * s, 8.0 * s), m, dr().tex(|_x, y, i| if fmod(y, 4.0) == 0.0 { i - 1.2 } else { i }));
    for x in [-8.0 * s, 7.0 * s] {
        p.dw(bx4(x, -22.0 * s, 2.0, 16.0 * s), "iron", dr().i(2.5));
    }
    p.dw(ball(-12.0 * s, -14.0 * s, 3.5 * s, 8.0 * s, 2.0, 5.0), m,
         dr().tex(move |x, y, i| if fmod(rnd(hypot((x + 12.0 * s) * 2.3, y + 14.0 * s)), 3.0) == 0.0 { 2.5 } else { i }));
    p.dw(bx4(-16.0 * s, -12.0 * s, 4.0, 2.0), "brass", dr().i(4.0));
    p.dw(bx4(-16.0 * s, -10.0 * s, 2.0, 3.0), "brass", dr().i(3.0));
}

fn tankards(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("pewter"));
    let n = 2 + (pr!(p; 131) * 2.0) as i64;
    for kk in 0..n {
        let x = (kk as f64 - (n - 1) as f64 / 2.0) * 8.0 * s + (pr!(p; kk, 132) - 0.5) * 2.0;
        let y = -((kk % 2) as f64) * 3.0;
        p.shadow(x, y, 4.0, 1.5);
        p.draw(ring(x + 3.5 * s, y - 5.0 * s, 1.6, 2.2, 1.0, 3.0), m);
        p.dw(cylr(x, y, 3.0 * s, 7.0 * s, 1.2), m, dr().tex(|_xx, yy, i| if fmod(yy, 3.0) == 0.0 { i - 1.0 } else { i }));
        p.draw(ball(x, y - 7.0 * s - 0.5, 3.0 * s, 1.4, 4.0, 5.0), "wax");
    }
}

fn platter(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("silver"));
    p.shadow(0.0, 0.0, 15.0, 3.0);
    p.draw(ball(0.0, -4.0, 15.0 * s, 6.0 * s, 2.0, 5.0), m);
    p.draw(ball(0.0, -4.0, 12.0 * s, 4.5 * s, 3.0, 4.0), m);
    if pr!(p; 141) < 0.6 {
        p.draw(ball(-2.0, -8.0, 6.0 * s, 4.5 * s, 1.5, 5.0), "roast");
        for e in [-1.0, 1.0] {
            p.draw(line(-2.0 + e * 5.0, -7.0, -2.0 + e * 8.0, -11.0, 1.6, 4.0), "roast");
            p.put(-2.0 + e * 8.0, -12.0, "bone", 5.0, false);
        }
    } else {
        p.dw(ball(-3.0, -7.0, 7.0 * s, 3.5 * s, 2.0, 5.0), "bread", dr().tex(|x, y, i| if fmod(x, 4.0) == 0.0 && y < -7.0 { i - 1.0 } else { i }));
    }
    for kk in 0..6 {
        p.draw(ball(7.0 + (kk % 3) as f64 * 2.0, -6.0 - (kk / 3) as f64 * 2.0, 1.4, 1.4, 2.0, 5.0), "grape");
    }
    p.draw(ball(-10.0, -5.0, 2.4, 2.2, 2.0, 5.0), "apple");
}

fn alembic(p: &mut P, o: &O) {
    let (s, liq) = (o.s, o.m("brew"));
    p.shadow(0.0, 0.0, 13.0, 3.0);
    p.draw(bx(-14.0 * s, -3.0, 28.0 * s, 3.0, 1.0), "wood.walnut");
    p.draw(cylr(-6.0 * s, -3.0, 4.0 * s, 4.0, 1.5), "iron");
    p.flame(-6.0 * s, -6.0, 3.0, 5.0, 0.0, false);
    p.dw(ball(-6.0 * s, -15.0 * s, 7.0 * s, 7.0 * s, 3.0, 5.0), "glass", dr().clip(move |_x, y| y < -15.0 * s + 1.0));
    p.dw(ball(-6.0 * s, -15.0 * s, 7.0 * s, 7.0 * s, 1.0, 4.0), liq, dr().clip(move |_x, y| y >= -15.0 * s + 1.0).glow());
    p.dw(bx4(-7.5 * s, -28.0 * s, 3.0, 8.0 * s), "glass", dr().i(3.0));
    p.draw(line(-6.0 * s, -28.0 * s, 8.0 * s, -18.0 * s, 1.4, 4.0), "copper");
    p.dw(ball(9.0 * s, -8.0 * s, 4.0 * s, 5.0 * s, 3.0, 5.0), "glass", dr().clip(move |_x, y| y < -6.0 * s));
    p.dw(ball(9.0 * s, -8.0 * s, 4.0 * s, 5.0 * s, 1.0, 4.0), liq, dr().clip(move |_x, y| y >= -6.0 * s).glow());
    let ph = p.t.rem_euclid(N_ANIM);
    p.put(-7.0 * s + (ph % 3) as f64, -14.0 * s - (ph / 2) as f64, liq, 5.0, true);
    p.put(9.0 * s, -6.0 * s - (ph % 4) as f64, liq, 5.0, true);
    p.lights.push((0.0, -12.0 * s, 1.2));
}

fn potion_shelf(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("wood.walnut"));
    let (w, h) = (30.0 * s, 40.0 * s);
    p.shadow(0.0, 0.0, w / 2.0 + 2.0, 3.0);
    p.draw(bx(-w / 2.0, -h, w, h, 4.0), m);
    let cols = ["red", "blue", "green", "purple", "orange", "cyan", "pink", "yellow"];
    for r_ in 0..3 {
        let y1 = -h + 4.0 + (r_ + 1) as f64 * (h - 6.0) / 3.0 - 2.0;
        p.dw(bx4(-w / 2.0 + 3.0, y1 - (h - 6.0) / 3.0 + 3.0, w - 6.0, (h - 6.0) / 3.0 - 3.0), "coal", dr().i(0.0).plain());
        let mut x = -w / 2.0 + 5.0;
        while x < w / 2.0 - 4.0 {
            let (c, tall) = (cols[(pr!(p; r_, x, 1) * cols.len() as f64) as usize], b2f(pr!(p; r_, x, 2) < 0.5));
            p.draw(ball(x, y1 - 3.0, 2.2, 2.6, 2.0, 5.0), c);
            p.dw(bx4(x - 0.5, y1 - 6.0 - tall * 2.0, 1.5, 2.0 + tall * 2.0), "glass", dr().i(4.0));
            p.put(x, y1 - 7.0 - tall * 2.0, "wood.tan", 3.0, false);
            if (p.t + x.trunc() as i64).rem_euclid(N_ANIM) == 0 {
                p.put(x - 1.0, y1 - 4.0, web(), 0.0, true);
            }
            x += 5.0;
        }
        p.dw(bx4(-w / 2.0 + 2.0, y1, w - 4.0, 2.0), m, dr().i(4.0));
    }
}

fn herbs(p: &mut P, o: &O) {
    let s = o.s;
    p.shadow(0.0, 0.0, 18.0, 2.0);
    for x in [-16.0 * s, 15.0 * s] {
        p.draw(bx4(x, -38.0 * s, 3.0, 38.0 * s), "wood.brown");
    }
    p.draw(line(-15.0 * s, -35.0 * s, 16.0 * s, -35.0 * s, 1.0, 2.0), "rope");
    let cols = ["leaf", "pine", "moss", "purple", "straw"];
    for kk in 0..5 {
        let x = -11.0 * s + kk as f64 * 6.0 * s;
        let sw = rnd((p.ph() + kk as f64).sin() * 1.0) as i64;
        let c: &str = match &o.mat {
            Some(m) => m.as_str(),
            None => cols[(pr!(p; kk, 151) * cols.len() as f64) as usize],
        };
        p.draw(line(x, -35.0 * s, x, -31.0 * s, 1.0, 2.0), "rope");
        let shp = poly(vec![(x - 3.0, -31.0 * s), (x + 3.0, -31.0 * s), (x + 1.0, -20.0 * s), (x - 1.0, -20.0 * s)],
                       move |xx, _yy| if xx < x { 4.0 } else { 2.6 });
        p.dw(shift(shp, move |y| if y > -26.0 * s { sw } else { 0 }), c, dr().texf(t_speckle(p.seed, 0.25)));
    }
}

fn cage(p: &mut P, o: &O) {
    let (s, m, op) = (o.s, o.m("iron"), o.open);
    let (r, h) = (13.0 * s, 34.0 * s);
    p.shadow(0.0, 0.0, r + 2.0, 4.0);
    p.draw(cylr(0.0, -2.0, r, 4.0, 4.0 * s), m);
    if pr!(p; 161) < 0.5 {
        p.draw(ball(-3.0, -8.0, 4.0, 3.0, 2.0, 5.0), "bone");
        p.draw(line(0.0, -5.0, 7.0, -4.0, 1.6, 4.0), "bone");
    }
    for back in [true, false] {
        let nb = if back { 5 } else { 7 };
        for kk in 0..nb {
            let a = PI * (kk as f64 + 0.5) / nb as f64;
            let x = -a.cos() * r * (if back { 0.85 } else { 1.0 });
            if !back && x.abs() < 7.0 && op > 0.5 {
                continue;
            }
            let shd = if back { 1.5 } else { 4.6 - 2.2 * (x / r + 1.0) / 2.0 };
            p.draw(line(x, -4.0 + if back { 0.0 } else { 1.0 }, x, -h, 1.0, shd), m);
            p.draw(line(x, -h, x * 0.25, -h - 9.0 * s, 1.0, shd), m);
        }
    }
    p.draw(ring(0.0, -h, r, 3.5 * s, 1.0, 3.6), m);
    p.draw(ball(0.0, -h - 10.0 * s, 3.0, 2.0, 2.0, 5.0), m);
    p.draw(ring(0.0, -h - 14.0 * s, 2.0, 2.0, 1.0, 4.0), m);
    if op > 0.5 {
        let (dx, dy) = (18.0 * s, 7.0);
        p.draw(line(6.0, -4.0, 6.0 + dx, -4.0 + dy, 1.2, 4.0), m);
        p.draw(line(6.0, -h + 2.0, 6.0 + dx, -h + 2.0 + dy, 1.2, 4.0), m);
        for kk in 0..4 {
            let u = (kk + 1) as f64 / 4.0;
            p.draw(line(6.0 + dx * u, -4.0 + dy * u, 6.0 + dx * u, -h + 2.0 + dy * u, 1.0, 4.6 - kk as f64 * 0.5), m);
        }
    }
}

fn shackles(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("stone"));
    p.shadow(0.0, 0.0, 12.0, 3.0);
    p.dw(bx(-10.0 * s, -36.0 * s, 20.0 * s, 36.0 * s, 4.0), m, dr().texf(t_stone(p.seed, 0.0, 0.0, 6.0, 8.0)));
    for e in [-1.0, 1.0] {
        let x = e * 5.0 * s;
        p.draw(ring(x, -30.0 * s, 2.2, 2.2, 1.0, 4.0), "steel");
        for j in 0..10 {
            let jf = j as f64;
            p.draw(ring(x + e * jf * 0.5, -26.0 * s + jf * 2.4, 1.0, if j % 2 != 0 { 1.4 } else { 0.8 }, 0.9, 4.0 - (j % 2) as f64), "steel");
        }
        p.draw(ring(x + e * 5.0, -2.0, 3.0, 1.6, 1.2, 4.0), "steel");
    }
}

fn rack(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("wood.brown"));
    let w = 56.0 * s;
    p.shadow(0.0, 0.0, w / 2.0 + 2.0, 4.0);
    for x in [-w / 2.0, w / 2.0 - 4.0] {
        p.dw(bx4(x, -16.0 * s, 4.0, 16.0 * s), m, dr().i(2.0));
    }
    p.dw(bx(-w / 2.0, -22.0 * s, w, 8.0 * s, 10.0 * s), m, dr().texf(planks_x(0.0, 5.0)));
    for x in [-w / 2.0 + 3.0, w / 2.0 - 3.0] {
        p.draw(hcyl(x - 4.0, x + 4.0, -24.0 * s, 3.0), m);
        p.draw(line(x, -24.0 * s, x + if x < 0.0 { 6.0 } else { -6.0 }, -31.0 * s, 1.6, 4.0), m);
    }
    for y in [-19.0 * s, -16.0 * s] {
        p.draw(line(-w / 2.0 + 6.0, y, w / 2.0 - 6.0, y, 1.0, 4.0), "rope");
    }
}

fn iron_maiden(p: &mut P, o: &O) {
    let (s, m, op) = (o.s, o.m("steel"), o.open);
    p.shadow(1.0, 0.0, 12.0, 3.0);
    let body = move |x: f64, y: f64| x.abs() < 10.0 * s - pmax(0.0, -y - 30.0 * s) * 0.3 + pmax(0.0, y + 8.0 * s) * -0.1;
    p.draw(sh(-11.0 * s, -46.0 * s, 11.0 * s, 0.0, move |x, y| {
        if body(x, y) && y > -44.0 * s { Some(if x < -4.0 { 4.0 } else if x < 4.0 { 3.0 } else { 2.0 }) } else { None }
    }), m);
    p.draw(ball1(0.0, -42.0 * s, 7.0 * s, 6.0 * s), m);
    if op > 0.5 {
        p.dw(sh(-9.0 * s, -46.0 * s, 9.0 * s, -2.0, move |x, y| {
            if (body(x, y) && x.abs() < 8.0 * s && y > -40.0 * s) || (x * x / 30.0 + pw(y + 42.0 * s, 2.0) / 20.0 < 1.0) { Some(0.0) } else { None }
        }), "coal", dr().plain());
        for row in 0..5 {
            for c in 0..4 {
                let (x, y) = (-5.0 * s + c as f64 * 3.4 * s + (row % 2) as f64 * 1.6, -36.0 * s + row as f64 * 7.0 * s);
                p.put(x, y, "steel", 5.0, true);
                p.put(x, y + 1.0, "steel", 2.0, true);
            }
        }
        p.draw(poly(vec![(9.0 * s, -46.0 * s), (19.0 * s, -41.0 * s), (19.0 * s, -3.0), (9.0 * s, -1.0)], k(1.8)), m);
        for row in 0..5 {
            for c in 0..2 {
                p.put(11.0 * s + c as f64 * 4.0, -36.0 * s + row as f64 * 7.0 * s + c as f64, "steel", 5.0, false);
            }
        }
        p.att(&[("front", (0.0, -24.0 * s, 7.0 * s, 14.0 * s))]);
    } else {
        let cx = 0.0;
        p.draw(line(cx - 4.0, -45.0 * s, cx - 1.0, -44.0 * s, 1.0, 1.0), m);
        p.draw(line(cx + 1.0, -44.0 * s, cx + 4.0, -45.0 * s, 1.0, 1.0), m);
        for ex in [cx - 3.0, cx + 2.0] {
            p.put(ex, -43.0 * s, "coal", 0.0, false);
            p.put(ex + 1.0, -43.0 * s, "coal", 0.0, false);
        }
        p.draw(line(cx, -43.0 * s, cx, -40.0 * s, 1.0, 4.6), m);
        p.draw(line(cx - 2.0, -38.0 * s, cx + 2.0, -38.0 * s, 1.0, 0.0), m);
        p.draw(line(0.0, -36.0 * s, 0.0, -3.0, 1.0, 0.6), m);
        for yb in [-30.0 * s, -14.0 * s] {
            p.dw(bx4(-10.0 * s, yb, 20.0 * s, 2.0), m, dr().i(1.6).clip(move |x, y| body(x + 0.5, y + 0.5)));
        }
        p.rivets(&[(-7.0 * s, -27.0 * s), (6.0 * s, -27.0 * s), (-7.0 * s, -11.0 * s), (6.0 * s, -11.0 * s)], "iron");
        p.att(&[("front", (0.0, -22.0 * s, 8.0 * s, 12.0 * s)), ("eyes", (0.0, -43.0 * s, 5.0 * s, 2.0)), ("mouth", (0.0, -38.0 * s, 4.0 * s, 2.0)),
                ("lock", (0.0, -21.0 * s, 6.0 * s, 3.0)), ("top", (0.0, -48.0 * s, 7.0 * s, 2.0))]);
    }
}

fn spikes(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("steel"));
    p.draw(bx(-14.0 * s, -10.0 * s, 28.0 * s, 10.0 * s, 7.0 * s), "iron");
    for r_ in 0..3 {
        for c in 0..5 {
            let (x, y) = (-11.0 * s + c as f64 * 5.5 * s + (r_ % 2) as f64 * 2.5, -8.0 * s + r_ as f64 * 3.0 * s);
            p.draw(poly(vec![(x - 1.5, y + 1.0), (x + 1.5, y + 1.0), (x, y - 8.0 * s)], move |xx, _yy| if xx < x { 5.0 } else { 2.6 }), m);
        }
    }
}

const AWN_COLS: [&str; 12] = ["cloth.red", "cloth.blue", "cloth.green", "cloth.yellow", "cloth.purple", "cloth.orange", "cloth.teal",
                              "cloth.maroon", "cloth.navy", "cloth.forest", "cloth.pink", "cloth.sky"];
const AWN_TRIM: [&str; 5] = ["plaster", "cloth.white", "cloth.yellow", "cloth.navy", "cloth.maroon"];

/// Seeded market cloth: colour, trim colour and pattern (stripes, wide stripes, plain with a band, checks).
fn awn_look(p: &P, m: Option<&str>) -> (String, &'static str, TexF) {
    let m = m.map(|v| v.to_string()).unwrap_or_else(|| AWN_COLS[(pr!(p; 301) * AWN_COLS.len() as f64) as usize].to_string());
    let st = (pr!(p; 302) * AWN_TRIM.len() as f64) as usize;
    let m2 = AWN_TRIM[st..].iter().chain(AWN_TRIM.iter()).find(|c| **c != m).copied().unwrap();
    let pat = (pr!(p; 303) * 4.0) as i64;
    let on = move |x: f64, y: f64| match pat {
        0 => fmod(fdiv(x, 5.0), 2.0) != 0.0,
        1 => fmod(fdiv(x, 9.0), 2.0) == 0.0,
        2 => false,
        _ => fmod(fdiv(x, 5.0) + fdiv(y, 4.0), 2.0) != 0.0,
    };
    (m, m2, Rc::new(move |x, y, i| if on(x, y) { Tx::M(m2, i) } else { Tx::V(i) }))
}

fn awning_w(p: &mut P, o: &O, w: Option<f64>) -> (String, &'static str, TexF) {
    let s = o.s;
    let (m, m2, tex) = awn_look(p, o.mat.as_deref());
    let w = w.unwrap_or(56.0 * s);
    p.shadow(0.0, 0.0, w / 2.0 + 2.0, 3.0);
    for x in [-w / 2.0 + 2.0, w / 2.0 - 4.0] {
        p.draw(bx4(x, -44.0 * s, 2.5, 44.0 * s), "wood.brown");
    }
    let cloth = poly(vec![(-w / 2.0 - 3.0, -52.0 * s), (w / 2.0 + 3.0, -52.0 * s), (w / 2.0 + 6.0, -38.0 * s), (-w / 2.0 - 6.0, -38.0 * s)],
                     move |_x, y| if y < -48.0 * s { 4.4 } else { 3.4 });
    p.dw(cloth, &m, dr().texf(tex.clone()));
    let scal = (pr!(p; 304) * 2.0) as i64;
    let mut x = rnd(-w / 2.0 - 6.0) as i64;
    while x < rnd(w / 2.0 + 6.0) as i64 {
        let xf = x as f64;
        if scal != 0 {
            let c: &str = if x.div_euclid(5).rem_euclid(2) == 0 { &m } else { m2 };
            p.dw(ball(xf + 2.5, -38.0 * s, 2.5, 2.0, 2.0, 4.0), c, dr().clip(move |_xx, yy| yy >= -38.0 * s));
        } else {
            p.dw(bx4(xf, -38.0 * s, 5.0, 3.0), m2, dr().i(2.0 + x.div_euclid(5).rem_euclid(2) as f64));
        }
        x += 5;
    }
    (m, m2, tex)
}
fn awning(p: &mut P, o: &O) {
    awning_w(p, o, None);
}

fn fruit(p: &mut P, x: f64, y: f64, r: f64, kind: &str) {
    p.draw(ball(x, y, r, r * 0.92, 1.2, 4.6), kind);
    p.put(x - r * 0.45, y - r * 0.5, kind, 5.0, false);
    if matches!(kind, "apple" | "pumpkin" | "orange_fruit") {
        p.put(x, y - r, "wood.brown", 2.0, false);
        p.put(x + 1.0, y - r, "leaf", 4.0, false);
    }
}

fn produce(p: &mut P, o: &O) {
    let s = o.s;
    let kind: String = o.variant.clone().unwrap_or_else(|| ["apple", "orange_fruit", "cabbage", "pumpkin"][(pr!(p; 171) * 4.0) as usize].to_string());
    let r = (if kind == "cabbage" || kind == "pumpkin" { 4.2 } else { 2.8 }) * s;
    for kk in 0..2 {
        let x = (kk as f64 - 0.5) * 16.0 * s;
        p.shadow(x, 0.0, 9.0, 2.0);
        p.dw(ball(x, -5.0 * s, 8.0 * s, 6.0 * s, 1.5, 4.0), "burlap", dr().clip(move |_xx, yy| yy > -8.0 * s).tex(|xx, yy, i| {
            if fmod(xx + yy, 3.0) == 0.0 { i - 1.0 } else if fmod(xx - yy, 3.0) == 0.0 { i + 0.4 } else { i }
        }));
        let n = if r > 3.5 { 2 } else { 3 };
        let nf = n as f64;
        for j in 0..n {
            fruit(p, x - (nf - 1.0) * r + j as f64 * 2.0 * r, -8.0 * s - r * 0.6, r, &kind);
        }
        for j in 0..(n - 1) {
            fruit(p, x - (nf - 2.0) * r + j as f64 * 2.0 * r, -8.0 * s - r * 1.8, r, &kind);
        }
    }
}

fn stall(p: &mut P, o: &O) {
    let s = o.s;
    let w = 58.0 * s;
    let (cl, _m2, tex) = awning_w(p, &O { s, mat: o.mat.clone(), ..Default::default() }, Some(w));
    p.dw(bx(-w / 2.0, -20.0 * s, w, 20.0 * s, 9.0 * s), "wood.oak", dr().texf(planks_y(0.0, 5.0)));
    p.dw(bx4(-w / 2.0 + 2.0, -11.0 * s, w - 4.0, 10.0 * s), &cl, dr().texf(tex));
    let goods = ["apple", "cabbage", "orange_fruit", "bread", "grape"];
    for kk in 0..9 {
        let g = goods[(pr!(p; kk, 181) * goods.len() as f64) as usize];
        p.draw(ball(-w / 2.0 + 6.0 + kk as f64 * (w - 12.0) / 8.0, -21.0 * s - (kk % 2) as f64, 2.8, 2.4, 1.6, 5.0), g);
    }
}

fn helm(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("wood.walnut"));
    p.shadow(0.0, 0.0, 9.0, 3.0);
    p.draw(bx(-4.0 * s, -20.0 * s, 8.0 * s, 20.0 * s, 3.0), m);
    let (cx, cy, r) = (0.0, -30.0 * s, 12.0 * s);
    for kk in 0..8 {
        let a = TAU * kk as f64 / 8.0 + 0.2;
        p.draw(line(cx, cy, cx + a.cos() * (r + 4.0), cy + a.sin() * (r + 4.0), 1.5, 3.0), m);
        p.draw(ball(cx + a.cos() * (r + 4.0), cy + a.sin() * (r + 4.0), 1.6, 1.6, 2.0, 5.0), m);
    }
    p.draw(ring(cx, cy, r, r, 2.4, 3.4), m);
    p.draw(ring(cx, cy, r, r, 0.8, 4.6), "brass");
    p.draw(ball1(cx, cy, 3.0, 3.0), "brass");
}

fn rope_coil(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("rope"));
    let (rr, h) = (12.0 * s, 5.0 * s);
    p.shadow(1.0, 0.0, rr + 2.0, 3.0);
    p.dw(cylf(0.0, -1.0, rr, h, Some(rr * 0.42), false), m, dr().tex(|x, y, i| if fmod(x + y, 3.0) == 0.0 { i - 1.4 } else { i }));
    let yt = -1.0 - h;
    for kk in 0..4 {
        let rx = rr - kk as f64 * 2.8 * s;
        p.dw(ball(0.0, yt, rx, rx * 0.42, 2.4, 4.8), m, dr().tex(|x, y, i| if fmod(x - y, 3.0) == 0.0 { i - 1.0 } else { i }));
        if kk != 0 {
            p.draw(ring(0.0, yt, rx + 0.4, rx * 0.42 + 0.4, 0.9, 1.0), m);
        }
    }
    p.dw(ball(0.0, yt, 2.4 * s, 1.1, 0.0, 0.6), "coal", dr().plain());
    p.draw(line(rr - 1.0, -3.0, rr + 5.0 * s, 0.0, 2.0, 3.0), m);
}

fn cannon(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("iron"));
    if o.facing == "south" || o.facing == "north" {
        p.shadow(2.0, -6.0, 16.0 * s, 8.0);
        p.dw(bx(-10.0 * s, -16.0 * s, 20.0 * s, 14.0 * s, 6.0 * s), "wood.brown", dr().texf(planks_x(0.0, 4.0)));
        for cx in [-12.0 * s, 12.0 * s] {
            edge_wheel(p, cx, -8.0 * s, 7.0 * s, "wood.brown");
        }
        p.draw(ball1(0.0, -22.0 * s, 7.0 * s, 7.0 * s), m);
        if o.facing == "south" {
            p.draw(ring(0.0, -22.0 * s, 6.0 * s, 6.0 * s, 1.5, 4.6), m);
            p.dw(ball(0.0, -22.0 * s, 4.0 * s, 4.0 * s, 0.0, 0.5), "coal", dr().plain());
        } else {
            p.draw(ball(0.0, -22.0 * s, 2.5 * s, 2.5 * s, 2.0, 5.0), m);
        }
        return;
    }
    p.shadow(2.0, 0.0, 26.0 * s, 4.0);
    p.dw(bx(-16.0 * s, -14.0 * s, 26.0 * s, 10.0 * s, 3.0), "wood.brown", dr().texf(planks_y(0.0, 4.0)));
    p.draw(sh(-24.0 * s, -28.0 * s, 26.0 * s, -12.0 * s, move |x, y| {
        if (y + 20.0 * s).abs() < 6.5 * s - (x + 24.0 * s) * 0.05 {
            Some(pmin(4.6, pmax(1.0, 3.3 - 1.9 * (y + 20.0 * s) / (6.5 * s - x * 0.05))))
        } else {
            None
        }
    }), m);
    for x in [-18.0 * s, 0.0, 18.0 * s] {
        p.dw(bx4(x, -27.0 * s, 2.0, 14.0 * s), m, dr().add(0.8));
    }
    p.dw(ball(26.0 * s, -20.0 * s, 2.0, 5.0 * s, 0.0, 1.0), "coal", dr().plain());
    wheel(p, -6.0 * s, -6.0 * s, 6.0 * s, "wood.brown");
    for (bxx, byy) in [(16.0, -3.0), (21.0, -3.0), (18.5, -7.0)] {
        p.draw(ball(bxx * s, byy * s, 2.6, 2.6, 1.0, 4.0), m);
    }
}

fn icon(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("gold"));
    p.shadow(0.0, 0.0, 12.0, 3.0);
    p.dw(bx(-10.0 * s, -14.0 * s, 20.0 * s, 14.0 * s, 5.0), "marble", dr().texf(t_stone(p.seed, 0.0, 0.0, 7.0, 10.0)));
    p.draw(bx4(-9.0 * s, -40.0 * s, 18.0 * s, 26.0 * s), m);
    p.dw(bx4(-7.0 * s, -38.0 * s, 14.0 * s, 22.0 * s), "cloth.navy", dr().i(2.0));
    p.draw(poly(vec![(-4.0 * s, -17.0 * s), (4.0 * s, -17.0 * s), (2.0 * s, -30.0 * s), (-2.0 * s, -30.0 * s)], k(3.6)), "cloth.red");
    p.draw(ball(0.0, -32.0 * s, 2.4 * s, 2.6 * s, 3.0, 5.0), "#e8c8a0");
    p.dw(ring(0.0, -32.0 * s, 4.5 * s, 4.5 * s, 1.0, 5.0), "gold", dr().glow());
    for (kk, cx) in [-8.0 * s, 8.0 * s].into_iter().enumerate() {
        p.draw(cylr(cx, -14.0 * s, 1.4, 5.0, 0.7), "wax");
        p.flame(cx, -20.0 * s, 3.0, 4.0, kk as f64, kk == 0);
    }
}

fn offering_bowl(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("bronze"));
    p.shadow(0.0, 0.0, 9.0, 3.0);
    p.dw(cylr(0.0, -1.0, 7.0 * s, 14.0 * s, 3.0), "marble", dr().tex(|_x, y, i| if fmod(y, 5.0) == 0.0 { i - 1.0 } else { i }));
    p.dw(ball(0.0, -16.0 * s, 11.0 * s, 6.0 * s, 1.5, 5.0), m, dr().clip(move |_x, y| y >= -17.0 * s));
    p.draw(cylr(0.0, -17.0 * s, 11.0 * s, 1.0, 3.2 * s), m);
    p.dw(ball(0.0, -18.0 * s, 8.0 * s, 2.0 * s, 1.0, 2.0), "coal", dr().plain());
    for kk in 0..5 {
        p.draw(ball1(-6.0 + kk as f64 * 3.0, -19.0 * s - (kk % 2) as f64, 1.6, 1.3), if kk % 2 != 0 { "gold" } else { "apple" });
    }
    for kk in 0..4 {
        let ph = (p.t + kk * 2).rem_euclid(N_ANIM);
        let x = rnd((ph as f64 * 0.9 + kk as f64).sin() * 1.5);
        if ph < 6 && (ph + kk) % 2 == 0 {
            p.put(x, -22.0 * s - ph as f64 * 2.2 - kk as f64, grey6([196, 192, 206]), 0.0, true);
        }
    }
}

/// Wall torch: iron plate + arm + cup at head height; stands on the wall face of its tile (layer "wall").
fn sconce(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("iron"));
    p.draw(bx(-3.0, -46.0 * s, 6.0, 10.0 * s, 1.0), m);
    p.rivets(&[(-2.0, -44.0 * s), (1.0, -40.0 * s)], m);
    p.draw(line(0.0, -40.0 * s, 0.0, -46.0 * s, 2.0, 3.0), m);
    p.draw(bx4(-1.0, -56.0 * s, 3.0, 12.0 * s), "wood.brown");
    p.draw(bx(-3.0, -58.0 * s, 7.0, 4.0, 2.0), m);
    p.flame(0.5, -58.0 * s, 6.0 * s, 11.0 * s, 0.0, true);
    p.att(&[("front", (0.0, -44.0 * s, 3.0, 4.0)), ("top", (0.0, -70.0 * s, 3.0, 2.0))]);
}

pub const PAINT_SCENES: [&str; 4] = ["landscape", "portrait", "seascape", "still_life"];

fn painting(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("gold"));
    let v: String = o.variant.clone().unwrap_or_else(|| PAINT_SCENES[(pr!(p; 311) * 4.0) as usize].to_string());
    let (mut w, mut h, yb) = (24.0 * s, 18.0 * s, -30.0 * s);
    if v == "portrait" {
        w = 16.0 * s;
        h = 22.0 * s;
    }
    let (x0, y0) = (-w / 2.0, yb - h);
    p.dw(bx(x0 - 2.0, y0 - 2.0, w + 4.0, h + 4.0, 0.0), m, dr().tex(|x, y, i| if fmod(x + y, 4.0) == 0.0 { i + 1.0 } else { i }));
    let hz = y0 + h * 0.55;
    let sky: &'static str = if mat_ok("sky") { "sky" } else { "#8ab8e8" };
    let vv = v.clone();
    let scene = move |x: f64, y: f64, _i: f64| -> Tx {
        if vv == "portrait" {
            let d = pw((x + 0.5) / (w * 0.22), 2.0) + pw((y - y0 - h * 0.38) / (h * 0.2), 2.0);
            if d < 1.0 {
                return Tx::M("#e8c09a", 4.0 - b2f(x > 0.0));
            }
            if y > y0 + h * 0.6 && (x + 0.5).abs() < w * 0.38 - (y0 + h - y) * 0.1 {
                return Tx::M("cloth.maroon", 3.0);
            }
            return Tx::M("#4a3a5a", 2.0 + b2f(y < y0 + h / 2.0));
        }
        if vv == "still_life" {
            if pw((x - x0 - w * 0.4) / 4.0, 2.0) + pw((y - y0 - h * 0.62) / 3.5, 2.0) < 1.0 {
                return Tx::M("apple", 4.0);
            }
            if pw((x - x0 - w * 0.62) / 3.0, 2.0) + pw((y - y0 - h * 0.6) / 3.0, 2.0) < 1.0 {
                return Tx::M("grape", 3.0);
            }
            return if y > y0 + h * 0.72 { Tx::M("wood.brown", 2.0) } else { Tx::M("#5a4a3a", 2.0) };
        }
        if y < hz {
            if pw(x - x0 - w * 0.7, 2.0) + pw(y - y0 - h * 0.25, 2.0) < 7.0 {
                return Tx::M("yellow", 5.0);
            }
            return Tx::M(sky, 3.0 + b2f(y < y0 + h * 0.25));
        }
        if vv == "seascape" {
            return Tx::M("water", 2.0 + b2f(fmod(x + y, 5.0) == 0.0) * 2.0);
        }
        if y < hz + 3.0 {
            Tx::M("grass", 2.0 + b2f((x * 0.5).sin() * 1.5 + hz + 2.0 > y))
        } else {
            Tx::M("grass", 3.0 - b2f(fmod(x, 4.0) == 0.0))
        }
    };
    p.dw(bx(x0, y0, w, h, 0.0), "#5a4a3a", dr().texm(scene).plain());
    p.att(&[("front", (0.0, yb - h / 2.0, w / 2.0, h / 2.0)), ("top", (0.0, y0 - 2.0, w / 2.0, 2.0)), ("eyes", (0.0, y0 + h * 0.35, w / 3.0, 2.0)),
            ("lock", (0.0, yb + 1.0, 3.0, 2.0))]);
}

type F1 = Rc<dyn Fn(f64) -> f64>;
/// A clinker-built hull side-on, bow to the right, at waterline yw.
fn hull(p: &mut P, s: f64, l: f64, d: f64, m: &str, yw: f64) -> (F1, F1) {
    let hl = l / 2.0;
    let sheer: F1 = Rc::new(move |x: f64| yw - d - pw(x.abs() / hl, 3.0) * 4.0 * s);
    let keel: F1 = Rc::new(move |x: f64| yw + 3.0 * s - pw(x.abs() / hl, if x > 0.0 { 2.6 } else { 3.4 }) * (d + 6.0 * s));
    let sh2 = sheer.clone();
    let far: F1 = Rc::new(move |x: f64| sh2(x) - 9.0 * s * pw(pmax(0.0, 1.0 - pw(x / hl, 2.0)), 0.6));
    let (sa, fa) = (sheer.clone(), far.clone());
    p.dw(sh(-hl, yw - d - 14.0 * s, hl, yw, move |x, y| {
        if x.abs() < hl - 1.0 && fa(x) <= y && y < sa(x) { Some(1.2 + (y - fa(x)) / (sa(x) - fa(x) + 0.1) * 1.4) } else { None }
    }), m, dr().tex(|x, _y, i| if fmod(x, 6.0) == 0.0 { i - 0.8 } else { i }));
    let fa = far.clone();
    p.draw(sh(-hl, yw - d - 15.0 * s, hl, yw, move |x, y| if x.abs() < hl - 1.0 && (y - fa(x) + 0.5).abs() < 1.0 { Some(4.2) } else { None }), m);
    let (sa, ka, sb) = (sheer.clone(), keel.clone(), sheer.clone());
    p.dw(sh(-hl - 2.0, yw - d - 6.0 * s, hl + 3.0, yw + 4.0 * s, move |x, y| {
        if x.abs() < hl && sa(x) <= y && y <= ka(x) { Some(3.6 - (y - sa(x)) / (ka(x) - sa(x) + 0.1) * 1.8) } else { None }
    }), m, dr().tex(move |x, y, i| if fmod(rnd(y - sb(x)), 3.0) == 0.0 { i - 1.3 } else { i }));
    let sa = sheer.clone();
    p.draw(sh(-hl, yw - d - 7.0 * s, hl + 1.0, yw - d + 1.0, move |x, y| if x.abs() < hl && (y - sa(x) + 0.5).abs() < 1.0 { Some(4.8) } else { None }), m);
    let water = rget(mat("water"));
    for kk in 0..3i64 {
        let mut x = rnd(-hl - 4.0 + kk as f64 * 5.0) as i64;
        let end = rnd(hl + 4.0 - kk as f64 * 3.0) as i64;
        while x < end {
            p.decal.insert((x as i32, rnd(yw + 3.0 * s + 1.0 + kk as f64) as i32), water[(4 - kk) as usize]);
            x += 3 + kk;
        }
    }
    (sheer, far)
}

fn rowboat(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("wood.oak"));
    let l = 50.0 * s;
    p.shadow(2.0, 2.0, l / 2.0, 4.0);
    let (sheer, far) = hull(p, s, l, 8.0 * s, m, -6.0 * s);
    for x in [-9.0 * s, 7.0 * s] {
        p.dw(bx4(x - 2.0, far(x) + 1.0, 4.0, sheer(x) - far(x) - 1.0), m, dr().i(4.0));
    }
    p.draw(line(-18.0 * s, sheer(-18.0 * s) - 3.0 * s, 16.0 * s, sheer(16.0 * s) - 4.0 * s, 1.4, 4.4), "wood.tan");
    p.draw(bx(14.0 * s, sheer(16.0 * s) - 5.5 * s, 6.0 * s, 3.0, 1.0), "wood.tan");
    p.att(&[("front", (0.0, -8.0 * s, l / 3.0, 3.0 * s)), ("top", (0.0, -20.0 * s, l / 3.0, 2.0))]);
}

fn sailboat(p: &mut P, o: &O) {
    let (s, m, cl) = (o.s, "wood.oak", o.m("canvas"));
    let l = 76.0 * s;
    p.shadow(3.0, 2.0, l / 2.0, 5.0);
    hull(p, s, l, 10.0 * s, m, -6.0 * s);
    p.draw(bx4(-1.0, -74.0 * s, 3.0, 56.0 * s), "wood.brown");
    p.draw(line(-24.0 * s, -22.0 * s, 2.0, -22.0 * s, 2.0, 3.0), "wood.brown");
    p.dw(poly(vec![(-1.0, -72.0 * s), (-1.0, -24.0 * s), (-24.0 * s, -24.0 * s)],
              move |x, _y| if x > -6.0 { 4.6 } else if x > -14.0 * s { 3.6 } else { 2.8 }), cl,
         dr().tex(|_x, y, i| if fmod(y, 8.0) == 0.0 { i - 1.0 } else { i }));
    p.draw(poly(vec![(3.0, -70.0 * s), (3.0, -26.0 * s), (26.0 * s, -26.0 * s)], |x, _y| if x < 10.0 { 4.2 } else { 3.2 }), cl);
    p.draw(line(2.0, -74.0 * s, 30.0 * s, -16.0 * s, 0.8, 1.0), "rope");
    p.draw(poly(vec![(2.0, -78.0 * s), (10.0 * s, -76.0 * s), (2.0, -74.0 * s)], k(4.0)), "cloth.red");
    p.att(&[("front", (0.0, -10.0 * s, l / 3.0, 3.0 * s)), ("top", (0.0, -78.0 * s, 3.0, 2.0))]);
}

fn feast_table(p: &mut P, o: &O) {
    let (s, m) = (o.s, o.m("wood.walnut"));
    let (w, d) = (88.0 * s, 22.0 * s);
    p.shadow(0.0, 0.0, w / 2.0 + 3.0, 5.0);
    for lxx in [-w / 2.0 + 3.0, -2.0, w / 2.0 - 6.0] {
        p.dw(bx4(lxx, -14.0 * s, 4.0, 14.0 * s), m, dr().i(2.0));
    }
    p.dw(bx(-w / 2.0, -14.0 * s - d - 4.0, w, d + 4.0, d), m, dr().texf(t_planks(None, Some(0.0), 6.0, 2.0)));
    p.dw(bx4(-w / 2.0 + 4.0, -14.0 * s - d + 4.0, w - 8.0, 6.0), "cloth.red", dr().texf(t_folds(0.0, 6.0)));
    for kk in 0..6 {
        let x = -w / 2.0 + 10.0 + kk as f64 * (w - 20.0) / 5.0;
        p.draw(ball(x, -14.0 * s - d + 2.0 + (kk % 2) as f64 * 12.0, 4.0, 2.0, 3.0, 5.0), "pewter");
        if kk % 2 != 0 {
            p.draw(cylr(x + 5.0, -14.0 * s - d + 5.0, 2.0, 5.0, 1.0), "pewter");
        }
    }
    p.ox = -6.0;
    p.oy = -14.0 * s - d + 10.0;
    platter(p, &O { s: 0.8 * s, ..Default::default() });
    p.ox = 0.0;
    p.oy = 0.0;
    for (kk, x) in [-w / 4.0, w / 4.0].into_iter().enumerate() {
        p.draw(cylr(x, -14.0 * s - d + 8.0, 1.6, 8.0, 0.8), "wax");
        p.flame(x, -14.0 * s - d - 1.0, 3.0, 5.0, kk as f64, true);
    }
}

pub struct PropDef {
    pub draw: fn(&mut P, &O),
    pub fp: (i64, i64),
    pub anim: bool,
    pub layer: &'static str,
    pub variants: &'static [&'static str],
}
macro_rules! pd {
    ($n:expr, $f:expr, $w:expr, $h:expr, $a:expr, $l:expr, [$($v:expr),*]) => {
        ($n, PropDef { draw: $f, fp: ($w, $h), anim: $a, layer: $l, variants: &[$($v),*] })
    };
}
/// name -> (draw, footprint, animated, layer, variants), in props.py's PROPS order.
pub static PROPS: &[(&str, PropDef)] = &[
    pd!("barrel", barrel, 1, 1, false, "object", ["closed", "open", "banded"]),
    pd!("crate", crate_, 1, 1, false, "object", ["x", "brace", "plain", "stencil"]),
    pd!("chest", chest, 1, 1, false, "object", ["closed", "open"]),
    pd!("table", table, 2, 1, false, "object", ["rect", "round", "cloth"]),
    pd!("feast_table", feast_table, 3, 1, true, "object", []),
    pd!("chair", chair, 1, 1, false, "object", []), pd!("stool", stool, 1, 1, false, "object", []),
    pd!("bed", bed, 1, 2, false, "object", []), pd!("fourposter", fourposter, 2, 2, false, "object", []),
    pd!("bookshelf", bookshelf, 1, 1, false, "object", []), pd!("bookwall", bookwall, 3, 1, false, "object", []),
    pd!("cupboard", cupboard, 1, 1, false, "object", []), pd!("anvil", anvil, 1, 1, false, "object", []),
    pd!("cauldron", cauldron, 1, 1, true, "object", []), pd!("throne", throne, 1, 1, false, "object", []),
    pd!("altar", altar, 2, 1, true, "object", []), pd!("statue", statue, 1, 1, false, "object", ["sword", "orb", "praying"]),
    pd!("sarcophagus", sarcophagus, 1, 2, false, "object", ["closed", "open"]),
    pd!("rug", rug, 2, 1, false, "ground", ["diamond", "stripes", "medallion"]),
    pd!("bedroll", bedroll, 1, 2, false, "ground", []),
    pd!("banner", banner, 1, 1, true, "object", ["circle", "cross", "chevron", "star"]),
    pd!("door", door, 1, 1, false, "object", ["closed", "open"]), pd!("lever", lever, 1, 1, false, "object", ["up", "down"]),
    pd!("lectern", lectern, 1, 1, false, "object", ["closed", "open"]), pd!("scroll_rack", scroll_rack, 1, 1, false, "object", []),
    pd!("torch", torch, 1, 1, true, "object", []), pd!("brazier", brazier, 1, 1, true, "object", []),
    pd!("candle", candle, 1, 1, true, "object", []), pd!("lantern", lantern, 1, 1, true, "object", []),
    pd!("campfire", campfire, 1, 1, true, "object", []), pd!("hearth", hearth, 2, 1, true, "object", []),
    pd!("cookpot", cookpot, 1, 1, true, "object", []),
    pd!("tree", tree, 1, 1, true, "object", ["oak", "pine", "dead", "palm"]), pd!("bush", bush, 1, 1, false, "object", []),
    pd!("rock", rock, 1, 1, false, "object", []), pd!("boulder", boulder, 2, 1, false, "object", []),
    pd!("log", log, 2, 1, false, "object", []), pd!("stump", stump, 1, 1, false, "object", []),
    pd!("flowers", flowers, 1, 1, true, "object", []), pd!("mushrooms", mushrooms, 1, 1, false, "object", []),
    pd!("fence", fence, 1, 1, false, "object", []), pd!("signpost", signpost, 1, 1, false, "object", []),
    pd!("well", well, 1, 1, true, "object", []), pd!("cart", cart, 2, 1, false, "object", []),
    pd!("wagon", wagon, 3, 2, false, "object", []), pd!("tent", tent, 2, 2, false, "object", []),
    pd!("gravestone", gravestone, 1, 1, false, "object", ["round", "square", "cross", "obelisk"]),
    pd!("pillar", pillar, 1, 1, false, "object", ["whole", "broken"]), pd!("crystals", crystals, 1, 1, true, "object", []),
    pd!("bones", bones, 1, 1, false, "object", []), pd!("pots", pots, 1, 1, false, "object", []),
    pd!("sacks", sacks, 1, 1, false, "object", []),
    pd!("keg", keg, 1, 1, false, "object", []), pd!("tankards", tankards, 1, 1, false, "object", []),
    pd!("platter", platter, 1, 1, false, "object", []),
    pd!("alembic", alembic, 1, 1, true, "object", []), pd!("potion_shelf", potion_shelf, 1, 1, true, "object", []),
    pd!("herbs", herbs, 1, 1, true, "object", []),
    pd!("cage", cage, 1, 1, false, "object", ["closed", "open"]), pd!("shackles", shackles, 1, 1, false, "object", []),
    pd!("rack", rack, 2, 1, false, "object", []), pd!("iron_maiden", iron_maiden, 1, 1, false, "object", ["closed", "open"]),
    pd!("spikes", spikes, 1, 1, false, "object", []),
    pd!("stall", stall, 2, 1, false, "object", []), pd!("awning", awning, 2, 1, false, "object", []),
    pd!("produce", produce, 1, 1, false, "object", ["apple", "orange_fruit", "cabbage", "pumpkin"]),
    pd!("helm", helm, 1, 1, false, "object", []), pd!("rope_coil", rope_coil, 1, 1, false, "object", []),
    pd!("cannon", cannon, 2, 1, false, "object", []),
    pd!("sconce", sconce, 1, 1, true, "wall", []),
    pd!("painting", painting, 1, 1, false, "wall", ["landscape", "portrait", "seascape", "still_life"]),
    pd!("rowboat", rowboat, 2, 1, false, "object", []), pd!("sailboat", sailboat, 3, 1, false, "object", []),
    pd!("icon", icon, 1, 1, true, "object", []), pd!("offering_bowl", offering_bowl, 1, 1, true, "object", []),
];
pub fn prop_def(name: &str) -> Option<&'static PropDef> {
    PROPS.iter().find(|(n, _)| *n == name).map(|(_, d)| d)
}

// ---------------------------------------------------------------- traits

pub const DICE: [&str; 3] = ["1d4", "1d6", "2d6"];
const FX_LVL: [&str; 3] = ["normal", "high", "high"];
pub const CREATURES: [&str; 3] = ["rats", "spiders", "maggots"];
pub const VIS: [&str; 3] = ["obvious", "subtle", "hidden"];

/// 6 tones dark -> light for an effect element (its ramp is hot -> cool) or any colour.
fn el_ramp(el: &str) -> u32 {
    match E::ramp_of(el) {
        Some(r) => {
            let mut v: Vec<Rgb> = r.iter().rev().copied().collect();
            v.push(r[0]);
            rid(&v)
        }
        None => mat(el),
    }
}
fn el_rgb(el: &str) -> Rgb {
    match E::ramp_of(el) {
        Some(r) => r[2],
        None => rget(mat(el))[4],
    }
}
fn el_fx(el: &str) -> String {
    if E::ramp_of(el).is_some() { el.to_string() } else { hexof(el) }
}

fn tr_enchanted(p: &mut P, l: i64, el: &str, _full: bool) -> bool {
    motes(p, el_ramp(el), 2 + 2 * l, 0.6, 1.0, &[5.0, 4.0, 3.0], 1, N_ANIM);
    if l >= 2 {
        glyphs(p, el_ramp(el), l - 1, 1);
    }
    true
}
fn tr_cursed(p: &mut P, l: i64, _e: &str, full: bool) -> bool {
    if !full {
        crack(p, 1, M::K("#4a1a5a"), 2.0, false, 2, 5);
        return true;
    }
    crack(p, 1 + l, M::K("#3a1046"), 1.0, false, 2, 7 + 2 * l);
    motes(p, mat("#3a1046"), 2 * l, 0.5, 1.0, &[1.0, 2.0], 2, N_ANIM);
    true
}
fn tr_haunted(p: &mut P, l: i64, _e: &str, full: bool) -> bool {
    let lf = l as f64;
    if p.t % 4 == 0 || full {
        for (x, y) in top_edges(p) {
            if pr!(p; x, 3) < 0.2 + 0.1 * lf {
                p.put(x as f64, y as f64, "#c8dcff", 4.0, false);
            }
        }
    }
    if full {
        let (tx, ty, _, _) = at(p, "top");
        let bob = rnd(p.ph().sin() * 2.0);
        let (cx, cy) = (tx + 6.0, ty - 8.0 - bob);
        for y in (rnd(cy - 5.0) as i64)..(rnd(cy + 7.0) as i64) {
            for x in (rnd(cx - 4.0) as i64)..(rnd(cx + 5.0) as i64) {
                let (xf, yf) = (x as f64, y as f64);
                let d = pw((xf - cx) / 4.5, 2.0) + pw((yf - cy) / 6.0, 2.0);
                if d < 1.0 && E::keep(x, y, 0.5 + 0.15 * lf - pmax(0.0, yf - cy) * 0.1) {
                    p.put(xf, yf, "#d8e8ff", if d < 0.5 { 5.0 } else { 4.0 }, true);
                }
            }
        }
        for ex in [-2.0, 1.0] {
            p.put(cx + ex, cy - 1.0, void(), 0.0, true);
        }
        p.put(cx, cy + 2.0, void(), 0.0, true);
    }
    true
}
fn tr_sacred(p: &mut P, l: i64, _e: &str, _full: bool) -> bool {
    let (cx, y0, hw, _) = at(p, "top");
    let rx = pmin(9.0, hw * 2.0 / 3.0 + 2.0);
    let nk = (TAU * rx * 1.4) as i64;
    for kk in 0..nk {
        let a = TAU * kk as f64 / nk as f64;
        p.put(cx + a.cos() * rx, y0 - 6.0 + a.sin() * 2.2, "gold", if (kk + p.t).rem_euclid(6) < 3 { 5.0 } else { 4.0 }, true);
    }
    motes(p, eramp("holy"), 1 + 2 * l, 0.7, 1.0, &[0.0, 1.0, 2.0], 4, N_ANIM);
    true
}
fn tr_burning(p: &mut P, l: i64, _e: &str, _full: bool) -> bool {
    burning(p, l);
    true
}
fn tr_smouldering(p: &mut P, l: i64, _e: &str, _full: bool) -> bool {
    darken(p, 1);
    let mut pts = top_edges(p);
    pts.extend(solid(p).into_iter().step_by(7));
    for (x, y) in pts {
        if pr!(p; x, y, 31) < 0.07 * l as f64 {
            p.put(x as f64, y as f64, fire(), 1.0 + (p.t + x as i64).rem_euclid(3) as f64, true);
        }
    }
    true
}
fn tr_charred(p: &mut P, l: i64, _e: &str, _full: bool) -> bool {
    for (x, y) in solid(p) {
        let v = p.px.at((x, y));
        if vn(p.seed, x as f64, y as f64, 3.0) < 0.35 + 0.2 * l as f64 {
            p.put(x as f64, y as f64, CHAR, 0.max(v.i - 1) as f64, false);
        } else {
            p.put(x as f64, y as f64, v.r, 0.max(v.i - 2) as f64, false);
        }
    }
    crack(p, l, M::K("coal"), 0.0, false, 5, 9);
    true
}
fn tr_frozen(p: &mut P, l: i64, _e: &str, _full: bool) -> bool {
    let lf = l as f64;
    for kk in solid(p) {
        let v = p.px.at(kk);
        p.px.set(kk, tinted(v.r, [200, 228, 255], pyround_n(0.22 + 0.14 * lf, 2)), v.i);
        if pr!(p; kk.0, kk.1, 6) < 0.03 * lf {
            p.put(kk.0 as f64, kk.1 as f64, "ice", 5.0, false);
        }
    }
    for (x, y) in top_edges(p) {
        p.put(x as f64, y as f64, "ice", if pr!(p; x, 7) < 0.5 { 5.0 } else { 4.0 }, false);
    }
    for (x, y) in bottom_edges(p, -3) {
        if pr!(p; x, y, 32) < 0.1 * lf {
            for j in 0..(1 + (pr!(p; x, 33) * (lf + 1.0)) as i64) {
                p.put(x as f64, (y as i64 + 1 + j) as f64, "ice", (5 - j) as f64, false);
            }
        }
    }
    if l >= 2 {
        snowy(p, 0.35 * lf);
    }
    true
}
fn tr_wet(p: &mut P, l: i64, _e: &str, _full: bool) -> bool {
    darken(p, 1);
    for (x, y) in solid(p) {
        if (x as i64 * 5 + p.seed).rem_euclid(7 - l) == 0 && vn(p.seed + 21, x as f64, y as f64, 3.0) < 0.6 {
            let v = p.px.at((x, y));
            p.px.set_i((x, y), (rlen(v.r) - 1).min(v.i + 2));
        }
    }
    for (x, y) in top_edges(p) {
        if pr!(p; x, y, 34) < 0.35 + 0.15 * l as f64 {
            let (r, f) = (p.px.at((x, y)).r, p.fam.get(&(x, y)).copied());
            p.put_f(x as f64, y as f64, M::R(r), 5.0, false, f);
        }
    }
    drips(p, M::K("water"), l + 2, 7, true);
    let (rx, w) = (7 + 2 * l, rget(mat("water")));
    for y in -1..3i64 {
        for x in (-rx - 1)..(rx + 3) {
            let d = pw((x - 1) as f64 / rx as f64, 2.0) + pw((y - 1) as f64 / 2.0, 2.0);
            if d <= 1.0 {
                p.decal.insert((x as i32, y as i32), if d > 0.6 { w[1] } else { w[if (x + y).rem_euclid(4) != 0 { 3 } else { 4 }] });
            }
        }
    }
    for gx in [(-rx).div_euclid(2), 2, (p.t * 2).rem_euclid(2 * rx) - rx + 1] {
        p.decal.insert((gx as i32, 0), w[5]);
    }
    true
}
fn tr_steaming(p: &mut P, _l: i64, e: &str, full: bool) -> bool {
    tr_wet(p, 1, e, full)
}
fn tr_overgrown(p: &mut P, l: i64, _e: &str, _full: bool) -> bool {
    mossy(p, l);
    let mut pts = bottom_edges(p, 1);
    if pts.is_empty() {
        pts = solid(p);
    }
    for kk in 0..(l + 1) {
        if pts.is_empty() {
            break;
        }
        let (mut x, mut y) = pts[(pr!(p; kk, 35) * pts.len() as f64) as usize];
        for j in 0..(5 + 5 * l) {
            if p.px.contains(&(x, y)) {
                p.put(x as f64, y as f64, "moss", (2 + j % 2) as f64, false);
                if j % 2 != 0 {
                    p.put((x + if j % 4 == 1 { 1 } else { -1 }) as f64, y as f64, "leaf", 4.0, false);
                }
                if l >= 3 && j % 5 == 4 {
                    p.put(x as f64, (y - 1) as f64, if kk % 2 != 0 { "pink" } else { "yellow" }, 5.0, true);
                }
            }
            let r = pr!(p; kk, j, 36);
            x += if r < 0.3 { -1 } else if r > 0.7 { 1 } else { 0 };
            y -= 1;
        }
    }
    true
}
fn tr_rotting(p: &mut P, l: i64, paused: bool) -> bool {
    let lf = l as f64;
    patch(p, "rot", 0.18 + 0.14 * lf, 3.0, 8, None, 0.0);
    for (x, y) in solid(p) {
        if vn(p.seed + 9, x as f64, y as f64, 2.0) < 0.05 * lf {
            p.put(x as f64, y as f64, "coal", 0.0, false);
        }
    }
    if !paused {
        let (x0, y0, x1, _) = bb(p);
        for kk in 0..(l + 1) {
            let a = TAU * (p.t as f64 / N_ANIM as f64) * (if kk % 2 != 0 { 1.0 } else { -1.0 }) + kk as f64 * 2.0;
            p.put((x0 + x1) / 2.0 + a.cos() * (5.0 + kk as f64 * 2.0), y0 - 3.0 + a.sin() * 2.5, void(), 0.0, true);
        }
    }
    true
}
fn tr_infested(p: &mut P, l: i64, crit: &str, _full: bool) -> bool {
    let (x0, y0, x1, _) = bb(p);
    let (x0i, y0i, x1i) = (x0 as i64, y0 as i64, x1 as i64);
    if crit == "spiders" {
        webs(p, 1 + (l > 1) as usize);
        for kk in 0..l {
            let x = x0i + 3 + kk * 6;
            let d = 3 + rnd(((p.ph() + kk as f64 * 2.0).sin() + 1.0) * 3.0) as i64;
            let yt = p.px.iter().filter(|e| e.0 .0 as i64 == x).map(|e| e.0 .1 as i64).min().unwrap_or(y0i);
            let xf = x as f64;
            for j in 0..d {
                p.put(xf, (yt + j) as f64, web(), 0.0, true);
            }
            p.put(xf, (yt + d) as f64, void(), 0.0, true);
            p.put(xf + 1.0, (yt + d) as f64, void(), 0.0, true);
            for dx in [-1.0, 2.0] {
                p.put(xf + dx, (yt + d - 1 + p.t.rem_euclid(2)) as f64, void(), 0.0, true);
            }
        }
    } else if crit == "maggots" {
        let mut tops = top_edges(p);
        if tops.is_empty() {
            tops = solid(p);
        }
        for kk in 0..(3 * l) {
            let (x, y) = tops[(pr!(p; kk, 37) * tops.len() as f64) as usize];
            let o = (p.t + kk).rem_euclid(2) as i32;
            p.put((x + o) as f64, y as f64, web(), 0.0, true);
            p.put((x + o + 1) as f64, (y + (o == 0) as i32) as f64, web(), 0.0, true);
        }
    } else {
        let span = (x1i - x0i) + 12;
        for kk in 0..l {
            let u = (p.t * 3 + kk * 11).rem_euclid(2 * span) as f64 / span as f64;
            rat(p, x0 - 6.0 + (if u < 1.0 { u } else { 2.0 - u }) * span as f64, (-1 - kk * 2) as f64, if u < 1.0 { 1.0 } else { -1.0 }, kk);
        }
    }
    true
}
/// A side-on rat facing d (+1 right): hunched body, pointed head, round ears, wavy pink tail, feet.
fn rat(p: &mut P, x: f64, y: f64, d: f64, k: i64) {
    let (fur, x, y) = ("#6e6470", rnd(x), rnd(y));
    p.draw(ball(x, y - 2.5, 3.4, 2.4, 1.6, 4.4), fur);
    p.draw(ball(x + d * 3.5, y - 2.5, 2.0, 1.6, 2.0, 4.6), fur);
    p.put(x + d * 5.5, y - 2.0, fur, 3.0, false);
    p.put(x + d * 6.0, y - 2.0, "flesh", 3.0, false);
    p.put(x + d * 2.5, y - 5.0, fur, 4.0, false);
    p.put(x + d * 2.5, y - 4.0, "flesh", 2.0, false);
    p.put(x + d * 4.0, y - 3.0, void(), 0.0, true);
    for j in 0..7i64 {
        let jf = j as f64;
        p.put(x - d * (4.0 + jf), y - 1.0 - rnd((jf * 0.9 + (p.t + k) as f64).sin() * 1.2) * b2f(j > 1), "flesh", 3.0 - b2f(j > 4), false);
    }
    for fx in [-1.0, 2.0] {
        p.put(x + d * fx, y, "coal", 1.0, false);
    }
}
fn tr_bloodstained(p: &mut P, l: i64, _e: &str, _full: bool) -> bool {
    bloody(p, l + 1, BLOOD, true);
    true
}
fn tr_dried_blood(p: &mut P, l: i64, _e: &str, _full: bool) -> bool {
    bloody(p, l + 1, "dried", true);
    true
}
fn tr_ancient(p: &mut P, l: i64, _e: &str, _full: bool) -> bool {
    let lf = l as f64;
    for kk in solid(p) {
        let v = p.px.at(kk);
        p.px.set(kk, faded(v.r, 0.2 * lf), v.i);
    }
    for (x, y) in p.px.keys() {
        if !p.glow.contains(&(x, y)) && y < -3 && [(x + 1, y), (x - 1, y), (x, y - 1)].iter().filter(|q| !p.px.contains(q)).count() >= 1
            && pr!(p; x, y, 38) < 0.05 * lf
        {
            p.remove((x, y));
        }
    }
    crack(p, l, M::K("coal"), 1.0, false, 10, 6 + 2 * l);
    true
}
fn tr_gilded(p: &mut P, l: i64, _e: &str, _full: bool) -> bool {
    let edges: Vec<Key> = solid(p).into_iter().filter(|k| !p.px.contains(&(k.0, k.1 - 1)) || !p.px.contains(&(k.0 - 1, k.1))).collect();
    for &(x, y) in &edges {
        if pr!(p; x, y, 39) < 0.3 + 0.25 * l as f64 {
            p.put(x as f64, y as f64, "gold", 4.0 + b2f((x - y).rem_euclid(3) == 0), false);
        }
    }
    if !edges.is_empty() {
        let (x, y) = edges[(p.t * 5).rem_euclid(edges.len() as i64) as usize];
        for (dx, dy) in [(0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)] {
            p.put((x + dx) as f64, (y + dy) as f64, web(), 0.0, true);
        }
    }
    true
}
fn tr_runed(p: &mut P, l: i64, col: &str, _full: bool) -> bool {
    let r = mat(col);
    let rr = if p.t % 4 < 2 {
        let c = rget(r)[5];
        rid(&[[c[0].saturating_add(60), c[1].saturating_add(60), c[2].saturating_add(60)]; 6])
    } else {
        r
    };
    glyphs(p, rr, 1 + l, 11);
    true
}
fn tr_trapped(p: &mut P, l: i64, _e: &str, full: bool) -> bool {
    let (x0, _, x1, _) = bb(p);
    let (x0i, x1i) = (x0 as i64, x1 as i64);
    if !full {
        for x in (x1i + 1)..(x1i + 10) {
            if x % 2 == 0 || l > 1 {
                p.put(x as f64, -1.0, "steel", 3.0, true);
            }
        }
        return true;
    }
    for x in (x0i - 10)..(x1i + 12) {
        p.put(x as f64, -1.0, "#ff5050", 4.0 + x.rem_euclid(2) as f64, true);
    }
    let (cx, cy, hw, _) = at(p, "lock");
    p.dw(line(cx + hw - 2.0, cy, cx + hw + 4.0, cy - 2.0, 1.0, 5.0), "steel", dr().glow());
    if p.t % 2 == 0 {
        p.put(cx + hw + 5.0, cy - 3.0, "#ff3030", 5.0, true);
    }
    p.dw(bx4(x0 - 8.0, -2.0, 6.0, 2.0), "iron", dr().i(3.0));
    true
}
fn tr_locked(p: &mut P, l: i64, _e: &str, _full: bool) -> bool {
    let (cx, cy, _, _) = at(p, "lock");
    let hw = at(p, "front").2;
    let (cx, cy) = (rnd(cx), rnd(cy));
    let (cxi, cyi) = (cx as i32, cy as i32);
    if l >= 2 {
        for x in (rnd(cx - hw) as i32)..(rnd(cx + hw) as i32 + 1) {
            if p.px.contains(&(x, cyi + 1)) {
                p.put(x as f64, cy + 1.0, "iron", 3.0 + x.rem_euclid(2) as f64, false);
                p.put(x as f64, cy + 2.0, "iron", 1.0 + x.rem_euclid(2) as f64, false);
            }
        }
    }
    if l >= 3 {
        for j in -6..7i32 {
            for e in [-1i32, 1] {
                let q = (cxi + j, cyi + (e * j).div_euclid(2) - 2);
                if p.px.contains(&q) {
                    p.put(q.0 as f64, q.1 as f64, "iron", 2.0 + (j.rem_euclid(2) * 2) as f64, false);
                }
            }
        }
    }
    p.draw(ring(cx, cy - 2.0, 2.2, 2.4, 1.0, 4.0), "steel");
    p.draw(bx(cx - 3.0, cy - 1.0, 6.0, 5.0, 1.0), "brass");
    p.put(cx, cy + 1.0, "coal", 0.0, false);
    p.put(cx, cy + 2.0, "coal", 0.0, false);
    true
}
fn tr_sealed(p: &mut P, l: i64, col: &str, _full: bool) -> bool {
    let (cx, cy, hw, hh_) = at(p, "seal");
    let rad = pmin(pmin(7.0, hw - 1.0), hh_);
    let r = mat(col);
    let i = if p.t % 4 < 2 { 5.0 } else { 4.0 };
    let inpx = |x: f64, y: f64, px: &OMap| px.contains(&(x as i32, y as i32));
    p.dw(ring(cx, cy, rad, rad, 1.0, i), r, dr().glow().clippx(inpx));
    if l >= 2 {
        p.dw(ring(cx, cy, rad + 2.5, rad + 2.5, 1.0, i - 1.0), r, dr().glow().clippx(inpx));
    }
    for kk in 0..3 {
        let (a, b) = (-PI / 2.0 + kk as f64 * TAU / 3.0, -PI / 2.0 + (kk + 1) as f64 * TAU / 3.0);
        p.dw(line(cx + a.cos() * rad, cy + a.sin() * rad, cx + b.cos() * rad, cy + b.sin() * rad, 1.0, i), r, dr().glow().clippx(inpx));
    }
    true
}
fn tr_hidden_compartment(p: &mut P, _l: i64, _e: &str, full: bool) -> bool {
    let (_, _, x1, _) = bb(p);
    let (cx, cy, _, hh_) = at(p, "front");
    if !full {
        for j in 0..5i64 {
            let x = x1 + 1.0 + j as f64 + p.t.rem_euclid(3) as f64;
            let y = rnd(cy + 2.0 + (j as f64 * 1.3 + p.ph() * 2.0).sin());
            if (j + p.t) % 2 == 0 {
                p.put(x, y, grey6([214, 224, 236]), 0.0, true);
            }
        }
        return true;
    }
    let (bxx, byy) = (rnd(cx - 4.0), rnd(cy + hh_ * 0.35));
    p.dw(bx4(bxx, byy, 8.0, 5.0), "coal", dr().i(0.0).plain());
    p.dw(bx4(bxx - 1.0, byy - 1.0, 10.0, 1.0), "wood.tan", dr().i(5.0));
    p.put(bxx + 3.0, byy + 3.0, "gold", 5.0, true);
    p.put(bxx + 5.0, byy + 2.0, "gold", 4.0, true);
    true
}
fn tr_mimic(p: &mut P, l: i64, _e: &str, full: bool) -> bool {
    if !full {
        return true;
    }
    let (x0, _, x1, _) = bb(p);
    let (mx, ty, _, _) = at(p, "mouth");
    let ty = rnd(ty) as i32;
    let tf = ty as f64;
    for x in (x0 as i32 + 1)..(x1 as i32) {
        if p.px.contains(&(x, ty)) {
            let xf = x as f64;
            p.put(xf, tf, "flesh", 0.0, false);
            p.put(xf, tf + 1.0, void(), 0.0, true);
            if x.rem_euclid(3) != 0 {
                p.put(xf, tf - b2f(x.rem_euclid(3) == 1), web(), 0.0, true);
            }
            if (x + 1).rem_euclid(3) != 0 {
                p.put(xf, tf + 2.0 + b2f((x + 1).rem_euclid(3) == 1), web(), 0.0, true);
            }
        }
    }
    let cx = rnd(mx);
    for j in 0..(3 + l + p.t.rem_euclid(2)) {
        p.put(cx + b2f(j > 2) * (if p.t % 4 < 2 { 1.0 } else { -1.0 }), tf + 2.0 + j as f64, "flesh", 4.0 - b2f(j > 3), true);
    }
    let (ex, ey, ehw, _) = at(p, "eyes");
    let gap = pmax(2.0, pmin(4.0, rnd(ehw) - 1.0));
    eyes(p, rnd(ex), rnd(ey), p.t % N_ANIM == 6, (p.t.div_euclid(2).rem_euclid(3) - 1) as f64, gap, web(), mat("#d01010"));
    true
}
fn tr_sentient(p: &mut P, l: i64, _e: &str, _full: bool) -> bool {
    let (cx, cy, hw, _) = at(p, "eyes");
    let gap = pmax(2.0, pmin(2.0 + l as f64, rnd(hw) - 1.0));
    eyes(p, rnd(cx), rnd(cy), p.t % N_ANIM == 5, (p.t.div_euclid(3).rem_euclid(3) - 1) as f64, gap, web(), void());
    true
}
fn tr_whispering(p: &mut P, l: i64, _e: &str, full: bool) -> bool {
    let (_, y0, x1, _) = bb(p);
    for kk in 0..(l + full as i64) {
        let ph = (p.t + kk * 3).rem_euclid(N_ANIM);
        if (ph + kk) % 3 == 2 && !full {
            continue;
        }
        let (x, y) = (x1 + 2.0 + ph as f64, y0 + 4.0 + (kk * 6) as f64 - (ph / 2) as f64);
        for (dx, dy) in [(0.0, -1.0), (1.0, 0.0), (0.0, 1.0)] {
            p.put(x + dx, y + dy, "#c8b4f0", 4.0 + b2f(full), true);
        }
    }
    true
}
fn tr_unstable(p: &mut P, l: i64, _e: &str, _full: bool) -> bool {
    crack(p, 1 + l, M::R(eramp("lightning")), ((p.t + 1).rem_euclid(3)) as f64, true, 12, 6 + l * 2);
    true
}
fn tr_poisoned(p: &mut P, l: i64, _e: &str, full: bool) -> bool {
    let pz = eramp("poison");
    for (x, y) in top_edges(p) {
        if pr!(p; x, y, 40) < (if !full { 0.12 } else { 0.25 + 0.12 * l as f64 }) {
            p.put(x as f64, y as f64, pz, if full { 2.0 } else { 3.0 }, false);
        }
    }
    if full {
        drips(p, M::R(pz), l + 1, 13, true);
    }
    true
}
fn tr_radiant(p: &mut P, l: i64, _e: &str, _full: bool) -> bool {
    let (cx, y0, _, _) = at(p, "top");
    let holy = eramp("holy");
    for kk in 0..(3 + 2 * l) {
        let a = -PI / 2.0 + (kk - (2 + l)) as f64 * 0.32;
        for j in 4..(9 + 3 * l) {
            let (x, y) = (cx + a.cos() * j as f64 * 1.2, y0 + 4.0 + a.sin() * j as f64 * 1.2);
            let (rx, ry) = (rnd(x), rnd(y));
            if (rx as i64 + ry as i64 + p.t).rem_euclid(2) == 0 && !p.px.contains(&(rx as i32, ry as i32)) {
                p.put(x, y, holy, 1.0 + b2f(j > 6 + 2 * l), true);
            }
        }
    }
    true
}
fn tr_voidtouched(p: &mut P, l: i64, _e: &str, _full: bool) -> bool {
    crack(p, 1 + l, M::R(void()), 0.0, true, 14, 6 + 2 * l);
    for (x, y) in solid(p) {
        if vn(p.seed + 15, x as f64, y as f64, 3.0) < 0.06 * l as f64 {
            p.put(x as f64, y as f64, "#3a1460", 2.0, false);
        }
    }
    motes(p, void(), 2 * l + 1, 0.6, 1.0, &[0.0], 15, N_ANIM);
    true
}
fn tr_fey(p: &mut P, l: i64, _e: &str, _full: bool) -> bool {
    let (x0, _, x1, _) = bb(p);
    let rx = (x1 - x0) / 2.0 + 5.0;
    let nk = 5 + 3 * l;
    for kk in 0..nk {
        let a = TAU * kk as f64 / nk as f64 + 0.3;
        let (x, y) = ((x0 + x1) / 2.0 + a.cos() * rx, 1.0 + a.sin() * 3.0);
        if a.sin() < -0.2 {
            continue;
        }
        if kk % 2 != 0 {
            p.put(x, y - 1.0, "red", 4.0, false);
            p.put(x, y, "wax", 4.0, false);
        } else {
            p.put(x, y - 1.0, ["pink", "cyan", "yellow"][(kk % 3) as usize], 5.0, true);
        }
    }
    motes(p, mat("pink"), 2 + 2 * l, 0.5, 1.4, &[5.0, 4.0], 16, N_ANIM);
    true
}
/// Rust only grows on iron and steel; a prop with none reports the trait as ignored (returns false = "n/a").
fn tr_rusted(p: &mut P, l: i64, _e: &str, _full: bool) -> bool {
    let iron = [mat("iron"), mat("steel"), mat("blackiron")];
    let metal: Vec<Key> = solid(p).into_iter().filter(|k| iron.contains(&p.px.at(*k).r)).collect();
    if metal.is_empty() {
        return false;
    }
    let ok: Set<Key> = metal.iter().copied().collect();
    patch(p, "rust", 0.25 + 0.15 * l as f64, 3.0, 17, Some(&ok), 0.0);
    for &(x, y) in metal.iter().step_by(7).take((3 * l) as usize) {
        for j in 1..(2 + l as i32) {
            let q = (x, y + j);
            if p.px.contains(&q) && !p.glow.contains(&q) {
                let f = p.fam.get(&q).copied();
                p.put_f(x as f64, (y + j) as f64, M::K("rust"), 2.0, false, f);
            }
        }
    }
    true
}
/// Tint the silhouette edge toward an aura colour: presence in a still frame, before the particles.
fn rim(p: &mut P, rgb: Rgb, amt: f64) {
    for (x, y) in solid(p) {
        let px = &p.px;
        if !px.contains(&(x + 1, y)) || !px.contains(&(x - 1, y)) || !px.contains(&(x, y - 1)) || !px.contains(&(x, y + 1)) {
            let v = p.px.at((x, y));
            p.px.set((x, y), tinted(v.r, rgb, amt), v.i);
        }
    }
}
fn tr_cobwebbed(p: &mut P, l: i64, _e: &str, _full: bool) -> bool {
    webs(p, l.min(2) as usize);
    if l >= 3 {
        patch(p, "#b8b4ac", 0.15, 3.0, 18, None, 0.0);
    }
    true
}
fn tr_carved(p: &mut P, l: i64, _e: &str, _full: bool) -> bool {
    let (x0, y0, x1, y1) = bb(p);
    let lf = l as f64;
    let band = (y0 + (y1 - y0) * (0.5 - 0.12 * lf), y0 + (y1 - y0) * (0.62 + 0.1 * lf));
    for (x, y) in solid(p) {
        let (xf, yf) = (x as f64, y as f64);
        if band.0 <= yf && yf <= band.1 && x0 + 2.0 < xf && xf < x1 - 2.0 && ((x + y).rem_euclid(6) == 0 || (x - y).rem_euclid(6) == 0) {
            let v = p.px.at((x, y));
            p.px.set_i((x, y), 0.max(v.i - 2));
            let q = (x, y + 1);
            if p.px.contains(&q) && !p.glow.contains(&q) {
                let v2 = p.px.at(q);
                p.px.set_i(q, (rlen(v2.r) - 1).min(v2.i + 1));
            }
        }
    }
    true
}
fn tr_cracked(p: &mut P, l: i64, _e: &str, _full: bool) -> bool {
    crack(p, 2 * l, M::K("coal"), 0.0, false, 19, 7 + 2 * l);
    true
}
fn tr_ashen(p: &mut P, l: i64, _e: &str, _full: bool) -> bool {
    patch(p, "#8a8688", 0.2 + 0.15 * l as f64, 3.0, 20, None, 0.0);
    motes(p, mat("#8a8688"), 2 * l, -0.6, 1.0, &[3.0, 4.0], 20, N_ANIM);
    true
}
fn tr_ruined(p: &mut P, l: i64, _e: &str, _full: bool) -> bool {
    broken(p, [0.85, 0.6, 0.4][(l - 1) as usize]);
    true
}
fn tr_snowy(p: &mut P, l: i64, _e: &str, _full: bool) -> bool {
    snowy(p, 0.35 + 0.3 * l as f64);
    true
}
fn tr_rotting_d(p: &mut P, l: i64, _e: &str, _full: bool) -> bool {
    tr_rotting(p, l, false)
}

type TrDraw = fn(&mut P, i64, &str, bool) -> bool;
type FxF = fn(i64, &str) -> Option<Vec<String>>;
type LightF = fn(i64, &str) -> (Rgb, f64, f64);
pub struct TraitDef {
    pub draw: TrDraw,
    pub vis: &'static str,
    pub param: Option<&'static str>,
    pub default: Option<&'static str>,
    pub anim: bool,
    pub fx: Option<FxF>,
    pub light: Option<LightF>,
    pub dc: &'static [(&'static str, i64)],
    pub dmg: Option<&'static str>,
    pub hint: &'static str,
    pub act: &'static [&'static str],
    pub where_: &'static str,
}
fn sv(v: &[&str]) -> Option<Vec<String>> {
    Some(v.iter().map(|s| s.to_string()).collect())
}
fn lvl(l: i64) -> &'static str {
    FX_LVL[(l - 1) as usize]
}
const TD: TraitDef = TraitDef { draw: tr_snowy, vis: "obvious", param: None, default: None, anim: true, fx: None, light: None, dc: &[],
                                dmg: None, hint: "", act: &[], where_: "any" };
fn bdraw_none(_p: &mut P, _l: i64, _e: &str, _f: bool) -> bool {
    true
}
pub static TRAITS: &[(&str, TraitDef)] = &[
    ("enchanted", TraitDef { draw: tr_enchanted, param: Some("element"), default: Some("arcane"),
        fx: Some(|l, e| Some(vec!["glow".into(), el_fx(e), lvl(l).into()])), light: Some(|l, e| (el_rgb(e), 1.0 + l as f64, 0.2)),
        dc: &[("arcana", 11)], hint: "It hums with {p} magic.", act: &["dispel", "attune"], ..TD }),
    ("cursed", TraitDef { draw: tr_cursed, vis: "subtle", fx: Some(|l, _| sv(&["smoke", "#4a2060", lvl(l)])), dc: &[("arcana", 13), ("will", 12)],
        dmg: Some("necrotic"), hint: "A cold dread clings to it.", act: &["dispel", "destroy"], ..TD }),
    ("haunted", TraitDef { draw: tr_haunted, vis: "subtle", fx: Some(|_, _| sv(&["smoke", "#c8dcff", "low"])),
        light: Some(|_, _| ([170, 200, 255], 1.0, 0.6)), dc: &[("will", 12)], dmg: Some("psychic"), hint: "Something unseen lingers here.",
        act: &["listen", "exorcise"], ..TD }),
    ("sacred", TraitDef { draw: tr_sacred, fx: Some(|l, _| sv(&["glow", "holy", if l < 3 { "low" } else { "normal" }])),
        light: Some(|l, _| ([255, 236, 170], 1.0 + l as f64, 0.1)), dc: &[("religion", 10)], hint: "It is holy; the faithful find comfort here.",
        act: &["pray", "consecrate"], ..TD }),
    ("burning", TraitDef { draw: tr_burning, light: Some(|l, _| ([255, 150, 60], 2.0 + l as f64, 0.5)), dc: &[("dex", 12)], dmg: Some("fire"),
        hint: "It is on fire.", act: &["douse"], ..TD }),
    ("smouldering", TraitDef { draw: tr_smouldering, fx: Some(|_, _| sv(&["smoke", "#8a8a92", "low"])), light: Some(|_, _| ([230, 90, 40], 1.0, 0.5)),
        dmg: Some("fire"), hint: "Embers still glow in it.", act: &["douse", "stoke"], ..TD }),
    ("charred", TraitDef { draw: tr_charred, anim: false, dc: &[("strength", 8)], hint: "Blackened and brittle from fire.", act: &["break"], ..TD }),
    ("frozen", TraitDef { draw: tr_frozen, anim: false, fx: Some(|l, _| if l >= 3 { sv(&["sparks", "frost", "low"]) } else { None }),
        dc: &[("strength", 13)], dmg: Some("cold"), hint: "Rimed in ice.", act: &["thaw", "break"], ..TD }),
    ("wet", TraitDef { draw: tr_wet, hint: "Soaked through.", act: &["dry"], ..TD }),
    ("steaming", TraitDef { draw: tr_steaming, fx: Some(|_, _| sv(&["smoke", "white", "low"])), dmg: Some("fire"), hint: "Steam hisses off it.", ..TD }),
    ("overgrown", TraitDef { draw: tr_overgrown, anim: false, dc: &[("strength", 11)], hint: "Plants have claimed it.", act: &["clear", "harvest"], ..TD }),
    ("rotting", TraitDef { draw: tr_rotting_d, dc: &[("strength", 7)], hint: "It is rotting and weak.", act: &["break"], ..TD }),
    ("infested", TraitDef { draw: tr_infested, param: Some("creature"), default: Some("rats"), dc: &[("dex", 10)], dmg: Some("piercing"),
        hint: "Something lives in it ({p}).", act: &["clear", "flush"], ..TD }),
    ("bloodstained", TraitDef { draw: tr_bloodstained, anim: false, dc: &[("investigation", 10)], hint: "Fresh blood: something happened here.",
        act: &["investigate", "clean"], ..TD }),
    ("dried_blood", TraitDef { draw: tr_dried_blood, anim: false, dc: &[("investigation", 12)], hint: "Old dried blood.", act: &["investigate"], ..TD }),
    ("ancient", TraitDef { draw: tr_ancient, anim: false, dc: &[("history", 13)], hint: "Older than the place around it.", act: &["study"], ..TD }),
    ("gilded", TraitDef { draw: tr_gilded, dc: &[("appraise", 10)], hint: "Trimmed in gold leaf.", act: &["appraise", "scrape"], ..TD }),
    ("runed", TraitDef { draw: tr_runed, param: Some("colour"), default: Some("cyan"), light: Some(|l, c| (rget(mat(c))[5], l as f64, 0.3)),
        dc: &[("arcana", 12)], hint: "Runes glow on it in {p}.", act: &["read", "dispel"], ..TD }),
    ("trapped", TraitDef { draw: tr_trapped, vis: "hidden", dc: &[("perception", 15), ("disarm", 13)], dmg: Some("piercing"), hint: "A trap is set on it.",
        act: &["disarm", "trigger"], ..TD }),
    ("locked", TraitDef { draw: tr_locked, anim: false, dc: &[("lockpick", 12), ("strength", 15)], hint: "It is locked.", act: &["unlock", "pick", "force"], ..TD }),
    ("sealed", TraitDef { draw: tr_sealed, param: Some("colour"), default: Some("purple"),
        fx: Some(|l, c| if l >= 3 { Some(vec!["shield".into(), hexof(c), "low".into()]) } else { None }),
        light: Some(|l, c| (rget(mat(c))[5], 1.0 + l as f64, 0.2)), dc: &[("arcana", 14)], hint: "Sealed by a {p} ward.",
        act: &["dispel", "break_seal"], ..TD }),
    ("hidden_compartment", TraitDef { draw: tr_hidden_compartment, vis: "hidden", dc: &[("investigation", 14)], hint: "It has a hidden compartment.",
        act: &["search", "open_compartment"], ..TD }),
    ("mimic", TraitDef { draw: tr_mimic, vis: "hidden", dc: &[("perception", 16)], dmg: Some("piercing"), hint: "It is a mimic.",
        act: &["attack", "feed", "flee"], where_: "prop", ..TD }),
    ("sentient", TraitDef { draw: tr_sentient, dc: &[("persuasion", 12)], hint: "It watches you.", act: &["talk"], ..TD }),
    ("whispering", TraitDef { draw: tr_whispering, vis: "subtle", dc: &[("will", 11)], dmg: Some("psychic"), hint: "Faint whispers come from it.",
        act: &["listen"], ..TD }),
    ("unstable", TraitDef { draw: tr_unstable, fx: Some(|l, _| sv(&["sparks", "lightning", lvl(l)])), light: Some(|l, _| ([160, 200, 255], 1.0 + l as f64, 0.9)),
        dc: &[("arcana", 13)], dmg: Some("lightning"), hint: "It crackles, ready to burst.", act: &["stabilise", "flee"], ..TD }),
    ("poisoned", TraitDef { draw: tr_poisoned, vis: "subtle", fx: Some(|l, _| if l >= 3 { sv(&["bubbles", "poison", "low"]) } else { None }),
        dc: &[("medicine", 12)], dmg: Some("poison"), hint: "A toxic film coats it.", act: &["clean", "harvest"], ..TD }),
    ("radiant", TraitDef { draw: tr_radiant, fx: Some(|l, _| sv(&["glow", "holy", lvl(l)])), light: Some(|l, _| ([255, 250, 210], 2.0 + l as f64, 0.05)),
        dmg: Some("radiant"), hint: "It shines with pure light.", act: &["bask", "pray"], ..TD }),
    ("voidtouched", TraitDef { draw: tr_voidtouched, fx: Some(|l, _| sv(&["smoke", "shadow", lvl(l)])), light: Some(|l, _| ([60, 20, 90], 1.0 + l as f64, 0.2)),
        dc: &[("will", 14)], dmg: Some("necrotic"), hint: "The void has touched it; light dies near it.", act: &["seal", "study"], ..TD }),
    ("fey", TraitDef { draw: tr_fey, fx: Some(|_, _| sv(&["sparks", "pink", "low"])), light: Some(|l, _| ([255, 170, 220], l as f64, 0.4)),
        dc: &[("arcana", 12)], hint: "Fey magic: the rules bend here.", act: &["bargain", "dance"], ..TD }),
    ("rusted", TraitDef { draw: tr_rusted, anim: false, dc: &[("strength", 9)], hint: "Rusted and weak.", act: &["break", "scrape"], ..TD }),
    ("cobwebbed", TraitDef { draw: tr_cobwebbed, anim: false, hint: "Thick with cobwebs: untouched for a long time.", act: &["clear"], ..TD }),
    ("carved", TraitDef { draw: tr_carved, anim: false, dc: &[("history", 11)], hint: "Carved with old patterns.", act: &["study"], ..TD }),
    ("cracked", TraitDef { draw: tr_cracked, anim: false, dc: &[("strength", 8)], hint: "Cracked; one blow could break it.", act: &["break"], ..TD }),
    ("ashen", TraitDef { draw: tr_ashen, hint: "Covered in ash.", act: &["brush"], ..TD }),
    ("ruined", TraitDef { draw: tr_ruined, anim: false, dc: &[("athletics", 11)], hint: "Fallen to ruin.", act: &["search", "climb"], ..TD }),
    ("snowy", TraitDef { draw: tr_snowy, anim: false, dc: &[("dex", 10)], hint: "Deep in snow.", act: &["clear"], ..TD }),
    ("abandoned", TraitDef { draw: bdraw_none, anim: false, dc: &[("investigation", 10)], hint: "Nobody has lived here for a long time.",
        act: &["break_in", "search"], where_: "building", ..TD }),
    ("fortified", TraitDef { draw: bdraw_none, anim: false, dc: &[("strength", 16), ("athletics", 14)], hint: "Built to keep people out.",
        act: &["climb", "breach"], where_: "building", ..TD }),
    ("festive", TraitDef { draw: bdraw_none, anim: false, light: Some(|l, _| ([255, 190, 110], 1.0 + l as f64, 0.4)), dc: &[("persuasion", 9)],
        hint: "Decked out for a celebration.", act: &["join", "dance"], where_: "building", ..TD }),
    ("plague", TraitDef { draw: bdraw_none, dc: &[("constitution", 12), ("medicine", 13)], dmg: Some("disease"), hint: "Marked by plague: stay away.",
        act: &["burn", "quarantine"], where_: "building", ..TD }),
    ("wealthy", TraitDef { draw: bdraw_none, anim: false, dc: &[("appraise", 10), ("persuasion", 13)], hint: "Money lives here.",
        act: &["rob", "trade"], where_: "building", ..TD }),
];
pub fn trait_def(name: &str) -> Option<&'static TraitDef> {
    TRAITS.iter().find(|(n, _)| *n == name).map(|(_, d)| d)
}
fn td(name: &str) -> &'static TraitDef {
    trait_def(name).unwrap()
}
const TRAIT_SYN: [(&str, &str); 47] = [("blessed", "sacred"), ("holy", "sacred"), ("consecrated", "sacred"), ("icy", "frozen"), ("ice", "frozen"),
    ("on_fire", "burning"), ("aflame", "burning"), ("bloody", "bloodstained"), ("blood", "bloodstained"),
    ("rusty", "rusted"), ("webbed", "cobwebbed"), ("cobwebs", "cobwebbed"), ("glowing_runes", "runed"), ("runes", "runed"),
    ("warded", "sealed"), ("booby_trapped", "trapped"), ("trap", "trapped"), ("secret", "hidden_compartment"),
    ("secret_compartment", "hidden_compartment"), ("alive", "sentient"), ("watching", "sentient"), ("void", "voidtouched"),
    ("fae", "fey"), ("faerie", "fey"), ("electric", "unstable"), ("volatile", "unstable"), ("venomous", "poisoned"),
    ("toxic", "poisoned"), ("shining", "radiant"), ("glowing", "radiant"), ("rotten", "rotting"), ("vines", "overgrown"),
    ("old", "ancient"), ("golden", "gilded"), ("gilt", "gilded"), ("burnt", "charred"), ("scorched", "charred"),
    ("smoking", "smouldering"), ("smoldering", "smouldering"), ("soaked", "wet"), ("damp", "wet"), ("ash", "ashen"),
    ("magic", "enchanted"), ("magical", "enchanted"), ("ghostly", "haunted"), ("dried", "dried_blood"), ("steamy", "steaming")];
fn trait_syn(v: &str) -> Option<&'static str> {
    TRAIT_SYN.iter().find(|(k, _)| *k == v).map(|(_, n)| *n)
}
pub const ORDER: [&str; 42] = ["ruined", "ancient", "abandoned", "carved", "cracked", "fortified", "rusted", "rotting", "charred", "ashen",
    "overgrown", "frozen", "snowy", "wet", "gilded", "wealthy", "plague", "bloodstained", "dried_blood", "cobwebbed", "poisoned", "cursed",
    "voidtouched", "runed", "sealed", "locked", "hidden_compartment", "trapped", "mimic", "sentient", "infested", "whispering", "unstable",
    "haunted", "enchanted", "sacred", "radiant", "fey", "festive", "smouldering", "steaming", "burning"];

/// One parsed trait (props.py's trait dict).
#[derive(Clone, Debug, PartialEq)]
pub struct Tr {
    pub name: String,
    pub level: i64,
    pub param: Option<String>,
    pub vis: String,
    pub fed: bool,
    pub deepened: bool,
    pub paused: bool,
    pub flicker: Option<i64>,
    pub scene: bool,
}
impl Tr {
    fn new(name: &str, level: i64) -> Tr {
        Tr { name: name.into(), level, param: None, vis: "obvious".into(), fed: false, deepened: false, paused: false, flicker: None, scene: false }
    }
}

fn param_ok(kind: &str, v: &str) -> bool {
    match kind {
        "element" => E::ramp_of(v).is_some() || mat_ok(v),
        "colour" => mat_ok(v),
        "creature" => CREATURES.contains(&v),
        _ => false,
    }
}
fn isdigit(s: &str) -> bool {
    !s.is_empty() && s.bytes().all(|b| b.is_ascii_digit())
}
/// `trait:<name>[:<param>][:<level>][:<visibility>]` or a bare name -> trait | None.
pub fn parse_trait(tag: &str) -> Option<Tr> {
    let mut parts: Vec<String> = tag.split(':').map(|x| x.trim().to_lowercase().replace(' ', "_").replace('-', "_")).collect();
    if parts[0] == "trait" {
        parts.remove(0);
    }
    if parts.is_empty() {
        return None;
    }
    let name = trait_syn(&parts[0]).map(|s| s.to_string()).unwrap_or_else(|| parts[0].clone());
    let d = trait_def(&name)?;
    let mut tr = Tr { vis: d.vis.into(), param: d.default.map(|s| s.into()), ..Tr::new(&name, 2) };
    for x in &parts[1..] {
        if isdigit(x) && x.parse::<i64>().is_ok_and(|v| (1..=3).contains(&v)) {
            tr.level = x.parse().unwrap();
        } else if VIS.contains(&x.as_str()) {
            tr.vis = x.clone();
        } else if d.param.is_some_and(|k| param_ok(k, x)) {
            tr.param = Some(x.clone());
        } else {
            return None;
        }
    }
    Some(tr)
}

/// Trait interactions, applied in order until nothing changes; notes go to data["interactions"].
pub fn resolve(trs: Vec<Tr>) -> (Vec<Tr>, Vec<String>) {
    // an insertion-ordered dict keyed by name (later duplicates overwrite in place, like a Python dict)
    let mut by: Vec<Tr> = vec![];
    for t in trs {
        match by.iter_mut().find(|b| b.name == t.name) {
            Some(b) => *b = t,
            None => by.push(t),
        }
    }
    fn has(by: &[Tr], n: &str) -> bool {
        by.iter().any(|t| t.name == n)
    }
    fn get<'a>(by: &'a mut [Tr], n: &str) -> &'a mut Tr {
        by.iter_mut().find(|t| t.name == n).unwrap()
    }
    fn lv(by: &[Tr], n: &str) -> i64 {
        by.iter().find(|t| t.name == n).unwrap().level
    }
    fn del(by: &mut Vec<Tr>, n: &str) {
        by.retain(|t| t.name != n);
    }
    fn set(by: &mut Vec<Tr>, t: Tr) {
        match by.iter_mut().find(|b| b.name == t.name) {
            Some(b) => *b = t,
            None => by.push(t),
        }
    }
    let mut notes = vec![];
    let mut changed = true;
    while changed {
        changed = false;
        if has(&by, "frozen") && has(&by, "burning") {
            let (l, m) = (lv(&by, "frozen").max(lv(&by, "burning")), lv(&by, "frozen").min(lv(&by, "burning")));
            del(&mut by, "frozen");
            del(&mut by, "burning");
            set(&mut by, Tr::new("wet", l));
            set(&mut by, Tr::new("steaming", m));
            notes.push("frozen + burning -> wet + steaming (the ice melts, the fire hisses out)".to_string());
            changed = true;
        }
        for cold in ["frozen", "snowy"] {
            if has(&by, cold) && has(&by, "burning") {
                let (l, m) = (lv(&by, cold).max(lv(&by, "burning")), lv(&by, cold).min(lv(&by, "burning")));
                del(&mut by, cold);
                del(&mut by, "burning");
                set(&mut by, Tr::new("wet", l));
                set(&mut by, Tr::new("steaming", m));
                notes.push(format!("{cold} + burning -> wet + steaming (the ice melts, the fire hisses out)"));
                changed = true;
            }
        }
        if has(&by, "wet") && has(&by, "burning") {
            let l = lv(&by, "burning");
            del(&mut by, "burning");
            set(&mut by, Tr::new("smouldering", 1.max(l - 1)));
            notes.push("wet + burning -> smouldering (doused)".to_string());
            changed = true;
        }
        if has(&by, "overgrown") && has(&by, "burning") && !get(&mut by, "burning").fed {
            let b = get(&mut by, "burning");
            b.level = 3.min(b.level + 1);
            b.fed = true;
            del(&mut by, "overgrown");
            set(&mut by, Tr::new("ashen", 1));
            notes.push("overgrown + burning -> the plants feed the fire (burning +1, ashen)".to_string());
            changed = true;
        }
    }
    for bad in ["plague", "abandoned"] {
        if has(&by, bad) && has(&by, "festive") {
            del(&mut by, "festive");
            notes.push(format!("{bad} + festive -> no one celebrates here (festive dropped)"));
        }
    }
    if has(&by, "overgrown") && has(&by, "ancient") {
        for n in ["overgrown", "ancient"] {
            let t = get(&mut by, n);
            t.level = 3.min(t.level + 1);
            t.deepened = true;
        }
        notes.push("overgrown + ancient -> each deepens the other (+1 level)".to_string());
    }
    if has(&by, "rotting") && has(&by, "frozen") {
        get(&mut by, "rotting").paused = true;
        notes.push("rotting + frozen -> the cold pauses the rot".to_string());
    }
    for (a, b) in [("sacred", "cursed"), ("radiant", "voidtouched")] {
        if has(&by, a) && has(&by, b) {
            let t = get(&mut by, a);
            t.flicker = Some(0);
            t.vis = "obvious".into();
            let t = get(&mut by, b);
            t.flicker = Some(1);
            t.vis = "obvious".into();
            notes.push(format!("{a} + {b} -> they fight: the two flicker in turn"));
        }
    }
    by.sort_by_key(|t| ORDER.iter().position(|o| *o == t.name).unwrap());
    (by, notes)
}

fn age_rule(name: &str, l: i64) -> Option<Vec<(&'static str, i64)>> {
    Some(match name {
        "burning" => if l > 1 { vec![("burning", l - 1)] } else { vec![("smouldering", 2)] },
        "smouldering" => if l > 1 { vec![("smouldering", l - 1)] } else { vec![("charred", 1)] },
        "steaming" => vec![],
        "wet" => if l > 1 { vec![("wet", l - 1)] } else { vec![] },
        "frozen" => if l > 1 { vec![("frozen", l - 1)] } else { vec![("wet", 1)] },
        "bloodstained" => vec![("dried_blood", l)],
        "rotting" => vec![("rotting", 3.min(l + 1))],
        "overgrown" => vec![("overgrown", 3.min(l + 1))],
        "unstable" => vec![("unstable", 3.min(l + 1))],
        "ashen" => if l > 1 { vec![("ashen", l - 1)] } else { vec![] },
        "festive" => if l > 1 { vec![("festive", l - 1)] } else { vec![] },
        "abandoned" => vec![("abandoned", 3.min(l + 1))],
        "snowy" => if l > 1 { vec![("snowy", l - 1)] } else { vec![("wet", 1)] },
        _ => return None,
    })
}
fn trait_tag(t: &Tr) -> String {
    let d = td(&t.name);
    let mut bits = vec!["trait".to_string(), t.name.clone()];
    if d.param.is_some() {
        if let Some(pm) = &t.param {
            bits.push(pm.clone());
        }
    }
    bits.push(t.level.to_string());
    if t.vis != d.vis {
        bits.push(t.vis.clone());
    }
    bits.join(":")
}
/// Move traits along over `steps` turns (burning -> smouldering -> charred, wet -> dry, ...): tags in, new tags out.
pub fn age(tags: &[String], steps: usize) -> Vec<String> {
    let keep: Vec<String> = tags.iter().filter(|t| parse_trait(t).is_none()).cloned().collect();
    let (mut trs, _) = resolve(tags.iter().filter_map(|t| parse_trait(t)).collect());
    for _ in 0..steps {
        let mut nxt = vec![];
        for t in &trs {
            if t.name == "rotting" && t.paused {
                nxt.push(t.clone());
                continue;
            }
            let rule: Vec<(String, i64)> = match age_rule(&t.name, t.level) {
                Some(r) => r.into_iter().map(|(n, l)| (n.to_string(), l)).collect(),
                None => vec![(t.name.clone(), t.level)],
            };
            for (n, l) in rule {
                if l >= 1 {
                    let param = if n == t.name { t.param.clone() } else { td(&n).default.map(|s| s.to_string()) };
                    nxt.push(Tr { param, vis: t.vis.clone(), ..Tr::new(&n, l) });
                }
            }
        }
        trs = resolve(nxt).0;
    }
    keep.into_iter().chain(trs.iter().map(trait_tag)).collect()
}

// ---------------------------------------------------------------- tags -> prop

fn kv(tag: &str) -> (String, String) {
    let t = tag.trim().to_lowercase();
    let fix = |s: &str| s.trim().replace(' ', "_").replace('-', "_");
    match t.split_once(':') {
        Some((k, v)) => (k.to_string(), fix(v)),
        None => (String::new(), fix(&t)),
    }
}

pub const FACES: [&str; 4] = ["south", "north", "east", "west"];
fn face_syn(v: &str) -> &str {
    match v {
        "s" | "front" | "down" => "south",
        "n" | "back" | "up" => "north",
        "e" | "right" => "east",
        "w" | "left" => "west",
        _ => v,
    }
}
fn facing_default(name: &str) -> Option<&'static str> {
    Some(match name {
        "rowboat" | "sailboat" | "cart" | "wagon" | "cannon" => "east",
        "chair" | "bed" | "bookshelf" | "throne" => "south",
        _ => return None,
    })
}
fn face_fp(name: &str, ns: bool) -> Option<(i64, i64)> {
    match (name, ns) {
        ("cart", true) => Some((1, 2)),
        ("wagon", true) => Some((2, 3)),
        ("cannon", true) => Some((1, 2)),
        ("bed", false) => Some((2, 1)),
        _ => None,
    }
}
const INTERACTIVE: [(&str, &str, &str); 8] = [("chest", "closed", "open"), ("door", "closed", "open"), ("lever", "up", "down"),
    ("lectern", "closed", "open"), ("sarcophagus", "closed", "open"), ("iron_maiden", "closed", "open"), ("cage", "closed", "open"),
    ("barrel", "closed", "open")];
fn interactive(name: &str) -> Option<(&'static str, &'static str)> {
    INTERACTIVE.iter().find(|e| e.0 == name).map(|e| (e.1, e.2))
}
const SEED_VARIANTS: [&str; 8] = ["crate", "table", "statue", "rug", "banner", "gravestone", "produce", "painting"];
const PROP_SYN: [(&str, &str); 83] = [("keg_stand", "keg"), ("box", "crate"), ("coffer", "chest"), ("treasure", "chest"), ("desk", "table"),
    ("seat", "chair"), ("bench", "stool"), ("cot", "bed"), ("bookcase", "bookshelf"), ("books", "bookshelf"), ("library", "bookwall"),
    ("wardrobe", "cupboard"), ("cabinet", "cupboard"), ("pot", "pots"), ("kettle", "cauldron"), ("shrine", "altar"),
    ("idol", "statue"), ("carpet", "rug"), ("flag", "banner"), ("standard", "banner"), ("lamp", "lantern"), ("fire", "campfire"),
    ("bonfire", "campfire"), ("firepit", "campfire"), ("shrub", "bush"), ("stone", "rock"), ("stones", "rock"),
    ("trunk", "log"), ("flower", "flowers"), ("mushroom", "mushrooms"), ("toadstools", "mushrooms"), ("sign", "signpost"),
    ("grave", "gravestone"), ("tombstone", "gravestone"), ("headstone", "gravestone"), ("column", "pillar"),
    ("crystal", "crystals"), ("skull", "bones"), ("bone", "bones"), ("vase", "pots"), ("urn", "pots"), ("jar", "pots"),
    ("sack", "sacks"), ("bag", "sacks"), ("oak", "tree"), ("pine", "tree"), ("palm", "tree"), ("banquet_table", "feast_table"),
    ("big_table", "feast_table"), ("long_table", "feast_table"), ("canopy_bed", "fourposter"), ("four_poster", "fourposter"),
    ("coffin", "sarcophagus"), ("tomb", "sarcophagus"), ("gate", "door"), ("switch", "lever"), ("book", "lectern"),
    ("scrolls", "scroll_rack"), ("fireplace", "hearth"), ("oven", "hearth"), ("mug", "tankards"), ("mugs", "tankards"),
    ("tankard", "tankards"), ("food", "platter"), ("plate", "platter"), ("flask", "alembic"), ("still", "alembic"),
    ("potions", "potion_shelf"), ("herb_rack", "herbs"), ("drying_rack", "herbs"), ("manacles", "shackles"),
    ("chains", "shackles"), ("maiden", "iron_maiden"), ("spike_trap", "spikes"), ("market_stall", "stall"),
    ("fruit", "produce"), ("vegetables", "produce"), ("basket", "produce"), ("wheel", "helm"), ("ships_wheel", "helm"),
    ("rope", "rope_coil"), ("shrine_icon", "icon"), ("offering", "offering_bowl")];
const PROP_SYN2: [(&str, &str); 10] = [("sleeping_bag", "bedroll"), ("covered_wagon", "wagon"), ("caravan", "wagon"), ("wall_torch", "sconce"),
    ("wall_sconce", "sconce"), ("picture", "painting"), ("boat", "rowboat"), ("skiff", "rowboat"),
    ("dinghy", "rowboat"), ("sailing_boat", "sailboat")];
fn prop_syn(v: &str) -> Option<&'static str> {
    PROP_SYN.iter().chain(PROP_SYN2.iter()).chain([("sloop", "sailboat")].iter()).find(|(k, _)| *k == v).map(|(_, n)| *n)
}
fn var_syn(v: &str) -> &str {
    match v {
        "opened" => "open",
        "shut" => "closed",
        "fir" | "spruce" | "conifer" => "pine",
        "bare" | "withered" => "dead",
        "intact" => "whole",
        "ruined" | "cracked" => "broken",
        "pulled" => "down",
        "raised" => "up",
        "apples" => "apple",
        "oranges" => "orange_fruit",
        "cabbages" => "cabbage",
        "pumpkins" => "pumpkin",
        _ => v,
    }
}
fn size_of(v: &str) -> Option<f64> {
    Some(match v {
        "tiny" => 0.6,
        "small" => 0.78,
        "medium" => 1.0,
        "large" | "big" => 1.3,
        "huge" => 1.6,
        _ => return None,
    })
}
fn state_syn(v: &str) -> &str {
    match v {
        "ruined" | "smashed" => "broken",
        "overgrown_moss" | "moss" => "mossy",
        "snow" => "snowy",
        _ => v,
    }
}
fn is_state(v: &str) -> bool {
    STATE_ORDER.contains(&v)
}
fn prop_act(name: &str) -> &'static [&'static str] {
    let cat = match name {
        "chest" | "barrel" | "crate" | "cupboard" | "sarcophagus" | "sacks" | "pots" | "keg" | "cage" | "iron_maiden" | "potion_shelf"
        | "wagon" | "cart" => "container",
        "torch" | "brazier" | "candle" | "lantern" | "campfire" | "hearth" | "cookpot" | "sconce" => "light",
        "rowboat" | "sailboat" => "boat",
        "chair" | "stool" | "throne" => "seat",
        "bed" | "fourposter" | "bedroll" | "tent" => "bed",
        "altar" | "icon" | "offering_bowl" | "statue" => "holy",
        "painting" | "lectern" | "bookshelf" | "bookwall" | "scroll_rack" | "signpost" | "gravestone" => "read",
        "lever" => "lever",
        "door" => "door",
        _ => "",
    };
    match cat {
        "container" => &["open", "search"],
        "light" => &["light", "extinguish"],
        "seat" => &["sit"],
        "bed" => &["rest"],
        "holy" => &["pray"],
        "read" => &["read"],
        "lever" => &["pull"],
        "door" => &["open", "close", "knock"],
        "boat" => &["board", "row", "sail"],
        _ => &[],
    }
}

/// Parsed prop tags (props.py's parse_prop dict).
#[derive(Clone, Debug)]
pub struct PropSpec {
    pub name: String,
    pub variant: Option<String>,
    pub mat: Option<String>,
    pub size: f64,
    pub states: Vec<String>,
    pub traits: Vec<Tr>,
    pub interact: bool,
    pub seed: i64,
    pub tags: Vec<String>,
    pub facing: String,
    pub used: Vec<String>,
    pub ignored: Vec<String>,
    pub why: Vec<(String, String)>,
}

/// Tags -> prop spec (name, variant, mat, size, states, traits, interact, seed, facing, report).
pub fn parse_prop(tags: &[String]) -> PropSpec {
    let (mut name, mut mat_, mut size): (Option<String>, Option<String>, f64) = (None, None, 1.0);
    let (mut states, mut traits, mut seed): (Vec<String>, Vec<Tr>, Option<i64>) = (vec![], vec![], None);
    let (mut used, mut ignored, mut pend, mut interact): (Vec<String>, Vec<String>, Vec<(String, String)>, bool) = (vec![], vec![], vec![], false);
    let (mut facing, mut why): (Option<(String, String)>, Vec<(String, String)>) = (None, vec![]);
    for tag in tags {
        let (key, val) = kv(tag);
        let tag = tag.clone();
        if ["facing", "face", "direction", "dir"].contains(&key.as_str()) {
            let v = face_syn(&val);
            if FACES.contains(&v) {
                facing = Some((v.to_string(), tag));
            } else {
                ignored.push(tag);
            }
            continue;
        }
        let v0 = val.split(':').next().unwrap_or("");
        if key == "prop" || (key.is_empty() && (prop_def(v0).is_some() || prop_syn(v0).is_some())) {
            let body = if key == "prop" { tag.split_once(':').unwrap().1.to_string() } else { tag.clone() };
            let parts: Vec<String> = body.trim().to_lowercase().split(':').map(|s| s.to_string()).collect();
            let n = prop_syn(&parts[0]).map(|s| s.to_string()).unwrap_or_else(|| parts[0].clone());
            if prop_def(&n).is_none() || (parts.len() > 1 && !mat_ok(&parts[1])) || parts.len() > 2 {
                ignored.push(tag);
                continue;
            }
            name = Some(n);
            if ["oak", "pine", "palm"].contains(&parts[0].as_str()) {
                pend.push((parts[0].clone(), tag.clone()));
            }
            if parts.len() > 1 {
                mat_ = Some(parts[1].clone());
            }
            used.push(tag);
        } else if key == "seed" && isdigit(&val) {
            seed = val.parse().ok();
            used.push(tag);
        } else if key == "trait" || (key.is_empty() && (trait_def(&val).is_some() || trait_syn(&val).is_some())) {
            let mut tr = parse_trait(&tag);
            if let Some(t) = &tr {
                if td(&t.name).where_ == "building" {
                    why.push((tag.clone(), format!("{}: buildings only", t.name)));
                    tr = None;
                }
            }
            match tr {
                Some(t) => {
                    traits.retain(|x| x.name != t.name);
                    traits.push(t);
                    used.push(tag);
                }
                None => ignored.push(tag),
            }
        } else if key.is_empty() && val == "interact" {
            interact = true;
            used.push(tag);
        } else if ["material", "colour", "color"].contains(&key.as_str()) || (key.is_empty() && mat_ok(&val) && size_of(&val).is_none()) {
            let ok = mat_ok(&val);
            if ok {
                mat_ = Some(val.clone());
                used.push(tag);
            } else {
                ignored.push(tag);
            }
        } else if key == "size" || (key.is_empty() && size_of(&val).is_some()) {
            match size_of(&val) {
                Some(s) => {
                    size = s;
                    used.push(tag);
                }
                None => ignored.push(tag),
            }
        } else if key == "state" && (trait_def(&val).is_some() || trait_syn(&val).is_some()) {
            if let Some(t) = parse_trait(&val) {
                traits.push(t);
            }
            used.push(tag);
        } else if key == "state" || (key.is_empty() && (is_state(&val) || ["ruined", "smashed", "overgrown_moss", "moss", "snow"].contains(&val.as_str()))) {
            let st = state_syn(&val).to_string();
            if is_state(&st) {
                states.push(st);
                used.push(tag);
            } else {
                ignored.push(tag);
            }
        } else if ["variant", "kind", "type", ""].contains(&key.as_str()) {
            pend.push((val.clone(), tag));
        } else {
            ignored.push(tag);
        }
    }
    let name = name.unwrap_or_else(|| "crate".to_string());
    let def = prop_def(&name).unwrap();
    let mut variant: Option<String> = None;
    for (val, tag) in &pend {
        let v = var_syn(val);
        if name == "pillar" && v == "broken" {
            states.push("broken".into());
        }
        if def.variants.contains(&v) {
            variant = Some(v.to_string());
            if !used.contains(tag) {
                used.push(tag.clone());
            }
        } else if !used.contains(tag) {
            ignored.push(tag.clone());
        }
    }
    if let Some(m) = &mat_ {
        if def.variants.contains(&m.as_str()) && variant.is_none() {
            variant = Some(m.clone());
            mat_ = None;
        }
    }
    if let Some((f, ftag)) = &facing {
        let ok: Vec<&str> = match facing_default(&name) {
            Some(_) if name == "rowboat" || name == "sailboat" => vec!["east", "west"],
            Some(_) => FACES.to_vec(),
            None => vec!["south"],
        };
        if ok.contains(&f.as_str()) {
            used.push(ftag.clone());
        } else {
            ignored.push(ftag.clone());
            why.push((ftag.clone(), format!("facing: a {} has views {}", name, ok.join(", "))));
        }
    }
    let face = match &facing {
        Some((f, ftag)) if used.contains(ftag) => f.clone(),
        _ => facing_default(&name).unwrap_or("south").to_string(),
    };
    let sd = seed.unwrap_or_else(|| E::crc32(name.as_bytes()) as i64);
    if variant.is_none() && SEED_VARIANTS.contains(&name.as_str()) {
        variant = Some(def.variants[(hk!(sd; 1) * def.variants.len() as f64) as usize].to_string());
    }
    let mut st2: Vec<String> = vec![];
    for s in states {
        if !st2.contains(&s) {
            st2.push(s);
        }
    }
    let interact = interact && interactive(&name).is_some();
    PropSpec { name, variant, mat: mat_, size, states: st2, traits, interact, seed: sd, tags: tags.to_vec(), facing: face, used, ignored, why }
}

/// West = the east view (drawn with the light flipped) mirrored (pixel x -> -x - 1).
fn mirror(p: &mut P) {
    let mut px = OMap::default();
    for ((x, y), v) in p.px.iter() {
        px.insert((-x - 1, y), v);
    }
    p.px = px;
    p.glow = p.glow.iter().map(|&(x, y)| (-x - 1, y)).collect();
    p.fam = p.fam.iter().map(|(&(x, y), &v)| ((-x - 1, y), v)).collect();
    p.decal = p.decal.iter().map(|(&(x, y), &v)| ((-x - 1, y), v)).collect();
    p.shadows = p.shadows.iter().map(|&(cx, cy, rx, ry)| (4.0 - cx, cy, rx, ry)).collect();
    p.lights = p.lights.iter().map(|&(x, y, r)| (-x, y, r)).collect();
    for v in p.attach.values_mut() {
        v.0 = -v.0;
    }
}
fn bob(p: &mut P) {
    let mut px = OMap::default();
    for ((x, y), v) in p.px.iter() {
        px.insert((x, y - 1), v);
    }
    p.px = px;
    p.glow = p.glow.iter().map(|&(x, y)| (x, y - 1)).collect();
    p.fam = p.fam.iter().map(|(&(x, y), &v)| ((x, y - 1), v)).collect();
}

/// Scene: time of day and weather (from env.py).
#[derive(Clone, Debug, Default)]
pub struct Scene {
    pub time: Option<String>,
    pub weather: Option<String>,
}

/// A finished prop or building: placed frames + the gameplay / placement metadata as JSON.
pub struct PropOut {
    pub sprite: Sprite,
    pub layer: String,
    pub meta: Value,
}

/// Tags -> frames + metadata. revealed draws hidden traits; scene time/weather darkens, wets or snows it.
pub fn prop(tags: &[String], revealed: bool, scene: &Scene) -> PropOut {
    let sp = parse_prop(tags);
    let mut raw = sp.traits.clone();
    if scene.weather.as_deref() == Some("rain") && !raw.iter().any(|t| t.name == "wet") {
        raw.push(Tr { scene: true, ..Tr::new("wet", 1) });
    }
    let mut states = sp.states.clone();
    if scene.weather.as_deref() == Some("snow") && !states.iter().any(|s| s == "snowy") {
        states.push("snowy".into());
    }
    let (trs, notes) = resolve(raw);
    let night = scene.time.as_deref() == Some("night");
    let full: Vec<bool> = trs.iter().map(|t| t.vis == "obvious" || revealed).collect();
    let shown: Vec<bool> = trs.iter().zip(&full).map(|(t, &f)| f || t.vis == "subtle").collect();
    let def = prop_def(&sp.name).unwrap();
    let mut fp = face_fp(&sp.name, sp.facing == "south" || sp.facing == "north").unwrap_or(def.fp);
    let anim = def.anim || trs.iter().zip(&shown).any(|(t, &s)| s && td(&t.name).anim);
    if sp.name == "tree" && sp.size >= 1.6 {
        fp = (2, 2);
    } else if (sp.name == "tree" || sp.name == "rock") && sp.size >= 1.3 {
        fp = (2, 1);
    }
    let mimic = trs.iter().zip(&shown).any(|(t, &s)| t.name == "mimic" && s);
    let n = if sp.interact { N_INTERACT } else if anim || mimic { N_ANIM } else { 1 };
    let pair = interactive(&sp.name);
    let mut lays = vec![];
    let mut na: Vec<String> = vec![];
    let mut p0: Option<P> = None;
    let ancient = trs.iter().any(|t| t.name == "ancient");
    for t in 0..n {
        let mut p = P::new(sp.seed, t, n);
        let op = if sp.interact { t as f64 / (n - 1) as f64 }
            else if pair.is_some_and(|pr| sp.variant.as_deref() == Some(pr.1)) { 1.0 } else { 0.0 };
        LX.with(|c| c.set(if sp.facing == "west" { -1.0 } else { 1.0 }));
        let o = O { s: sp.size, mat: sp.mat.clone(), variant: sp.variant.clone(), open: op,
                    facing: if sp.facing == "west" { "east".into() } else { sp.facing.clone() } };
        (def.draw)(&mut p, &o);
        LX.with(|c| c.set(1.0));
        if sp.facing == "west" {
            mirror(&mut p);
        }
        for st in STATE_ORDER {
            if states.iter().any(|s| s == st) {
                run_state(&mut p, st);
            }
        }
        let mut fx: Vec<Vec<String>> = vec![];
        for (j, tr) in trs.iter().enumerate() {
            if !shown[j] || tr.flicker.is_some_and(|f| t % 2 != f) {
                continue;
            }
            let d = td(&tr.name);
            let prm = tr.param.clone().unwrap_or_default();
            let ok = if tr.name == "rotting" { tr_rotting(&mut p, tr.level, tr.paused) } else { (d.draw)(&mut p, tr.level, &prm, full[j]) };
            if !ok {
                if !na.contains(&tr.name) {
                    na.push(tr.name.clone());
                }
                continue;
            }
            if full[j] {
                if let Some(f) = d.fx.and_then(|f| f(tr.level, &prm)) {
                    fx.push(f);
                    if let Some(lf) = d.light {
                        rim(&mut p, lf(tr.level, &prm).0, 0.18 + 0.08 * tr.level as f64);
                    }
                }
            }
        }
        if mimic && (t % 4 == 1 || t % 4 == 2) {
            bob(&mut p);
        }
        if night {
            darken(&mut p, 1);
        }
        let body = solid(&p);
        let mut lay = finish(&p, if ancient { 0.08 } else { 0.035 });
        for (kk, f) in fx.iter().enumerate() {
            apply_fx(&mut lay, &body, f, t, n, sp.seed + kk as i64);
        }
        lays.push(lay);
        if t == 0 {
            p0 = Some(p);
        }
    }
    let p0 = p0.unwrap();
    let trs: Vec<(Tr, bool, bool)> = trs.into_iter().zip(full).zip(shown).map(|((t, f), s)| (t, f, s)).filter(|(t, _, _)| !na.contains(&t.name)).collect();
    let out = assemble(&lays, fp.0, fp.1);
    let (ax, ay) = (out.anchor.0 as f64, out.anchor.1 as f64);
    let attach: serde_json::Map<String, Value> = ATTACH.iter().map(|k| {
        let a = at(&p0, k);
        (k.to_string(), json!([rnd(ax + a.0) as i64, rnd(ay + a.1) as i64]))
    }).collect();
    let img_h = out.images[0].h as i64;
    let mut light: Vec<Value> = p0.lights.iter().map(|&(x, y, r)| json!({"pos": [rnd(ax + x) as i64, rnd(ay + y) as i64],
        "colour": [255, 170, 80], "radius": pyround_n(r, 1), "flicker": 0.35})).collect();
    for (tr, f, _) in &trs {
        if let (true, Some(lf)) = (*f, td(&tr.name).light) {
            let (rgb, rad, fl) = lf(tr.level, tr.param.as_deref().unwrap_or(""));
            let mut li = json!({"pos": [ax as i64, ay as i64 - img_h.div_euclid(3)], "colour": rgb, "radius": rad, "flicker": fl, "trait": tr.name});
            if tr.name == "voidtouched" {
                li["dark"] = json!(true);
            }
            light.push(li);
        }
    }
    for li in light.iter_mut() {
        li["strength"] = json!(if night { 1.0 } else if scene.time.as_deref() == Some("dusk") { 0.75 } else { 0.5 });
        if night {
            li["radius"] = json!(pyround_n(li["radius"].as_f64().unwrap() * 1.5, 1));
        }
    }
    let bad: Vec<String> = sp.tags.iter().filter(|t| parse_trait(t).is_some_and(|x| na.contains(&x.name))).cloned().collect();
    let mut why: serde_json::Map<String, Value> = sp.why.iter().map(|(k, v)| (k.clone(), json!(v))).collect();
    for t in &bad {
        why.insert(t.clone(), json!(format!("{}: nothing it can apply to on a {} (material)", parse_trait(t).unwrap().name, sp.name)));
    }
    let mut report = json!({"used": sp.used.iter().filter(|t| !bad.contains(t)).collect::<Vec<_>>(),
                            "ignored": sp.ignored.iter().chain(bad.iter()).collect::<Vec<_>>()});
    if !why.is_empty() {
        report["why"] = Value::Object(why);
    }
    let traits: Vec<Value> = trs.iter().map(|(t, f, s)| json!({"name": t.name, "level": t.level, "param": t.param, "vis": t.vis,
        "drawn": f, "tell": *s && !*f})).collect();
    let only: Vec<Tr> = trs.iter().map(|x| x.0.clone()).collect();
    let meta = json!({"frames": out.frames, "loop": !sp.interact, "footprint": [out.footprint.0, out.footprint.1],
        "anchor": [out.anchor.0, out.anchor.1], "tile_origin": [out.tile_origin.0, out.tile_origin.1], "layer": def.layer,
        "attach": attach, "light": light, "traits": traits, "report": report,
        "spec": {"name": sp.name, "variant": sp.variant, "mat": sp.mat, "size": sp.size, "states": sp.states, "interact": sp.interact,
                 "seed": sp.seed, "tags": sp.tags, "facing": sp.facing},
        "data": data(&sp.name, &only, &notes, revealed, None)});
    PropOut { sprite: out, layer: def.layer.into(), meta }
}

/// Gameplay block: code-owned numbers (DC = base + 2 per level above 1; damage dice by level) for the game to apply.
fn data(name: &str, trs: &[Tr], notes: &[String], revealed: bool, act: Option<&[&str]>) -> Value {
    let mut acts: Vec<String> = act.unwrap_or(prop_act(name)).iter().map(|s| s.to_string()).collect();
    acts.push("inspect".into());
    let (mut dcs, mut dmg, mut hints, mut hidden) = (serde_json::Map::new(), vec![], vec![], vec![]);
    let mut tmap = serde_json::Map::new();
    for t in trs {
        let (d, l) = (td(&t.name), t.level);
        let dc: serde_json::Map<String, Value> = d.dc.iter().map(|(k, v)| (k.to_string(), json!(v + 2 * (l - 1)))).collect();
        let damage = d.dmg.map(|x| format!("{} {}", x, DICE[(l - 1) as usize]));
        let hint = d.hint.replace("{p}", &t.param.clone().map(|s| s).unwrap_or_else(|| "None".into()));
        let mut e = json!({"level": l, "param": t.param, "visibility": t.vis, "dc": dc, "damage": damage, "lore_hint": hint,
                           "interact": d.act});
        if t.paused {
            e["paused"] = json!(true);
        }
        if t.vis != "obvious" && !revealed {
            e["perception_dc"] = json!((if t.vis == "hidden" { 16 } else { 11 }) + 2 * (l - 1));
            hidden.push(t.name.clone());
        } else {
            hints.push(hint.clone());
            for a in d.act {
                if !acts.iter().any(|x| x == a) {
                    acts.push(a.to_string());
                }
            }
            for (k, v) in &dc {
                let cur = dcs.get(k).and_then(|x| x.as_i64()).unwrap_or(0);
                dcs.insert(k.clone(), json!(cur.max(v.as_i64().unwrap())));
            }
            if let Some(dm) = &damage {
                if t.name != "trapped" && t.name != "mimic" {
                    dmg.push(dm.clone());
                }
            }
        }
        tmap.insert(t.name.clone(), e);
    }
    json!({"interact": acts, "dc": dcs, "damage": dmg, "lore_hint": hints, "hidden": hidden, "interactions": notes, "traits": tmap})
}

/// CLI job: {"mod": "props", "kind": "prop"|"building", "tags": [...], "revealed": bool, "time", "weather", "frame": n}.
pub fn job(j: &Value) -> Grid {
    let tags: Vec<String> = j["tags"].as_array().map(|a| a.iter().filter_map(|v| v.as_str().map(String::from)).collect()).unwrap_or_default();
    let scene = Scene { time: j["time"].as_str().map(String::from), weather: j["weather"].as_str().map(String::from) };
    let rev = j["revealed"].as_bool().unwrap_or(false);
    let out = if j["kind"].as_str() == Some("building") { building(&tags, rev, &scene) } else { prop(&tags, rev, &scene) };
    let f = j["frame"].as_u64().unwrap_or(0) as usize;
    out.sprite.images[f.min(out.sprite.images.len() - 1)].clone()
}

// ---------------------------------------------------------------- buildings

/// One building kind's defaults + any tag overrides (props.py's KINDS dict entry, after parse_building).
#[derive(Clone, Debug, Default)]
pub struct Bld {
    pub kind: String,
    pub w: i64,
    pub d: i64,
    pub floors: i64,
    pub walls: String,
    pub roof: String,
    pub door: String,
    pub door_mat: Option<String>,
    pub chimney: bool,
    pub sign: Option<String>,
    pub windows: i64,
    pub awning: bool,
    pub forge: bool,
    pub round: bool,
    pub temple: bool,
    pub castle: bool,
    pub long: bool,
    pub ruin: bool,
    pub maus: bool,
    pub lit: bool,
    pub states: Vec<String>,
    pub traits: Vec<Tr>,
    pub tags: Vec<String>,
    pub seed: i64,
    pub used: Vec<String>,
    pub ignored: Vec<String>,
    pub why: Vec<(String, String)>,
}

pub const KINDS: [&str; 11] = ["cottage", "tavern", "shop", "smithy", "tower", "temple", "castle", "hut", "longhouse", "ruin", "mausoleum"];
fn kind_def(k: &str) -> Option<Bld> {
    let b = |w, d, floors, walls: &str, roof: &str, door: &str, windows| Bld {
        kind: k.into(), w, d, floors, walls: walls.into(), roof: roof.into(), door: door.into(), windows, ..Default::default()
    };
    Some(match k {
        "cottage" => Bld { chimney: true, ..b(4, 3, 1, "plaster", "thatch", "wood", 2) },
        "tavern" => Bld { chimney: true, sign: Some("red".into()), ..b(6, 4, 2, "timber", "tile", "double", 3) },
        "shop" => Bld { awning: true, sign: Some("blue".into()), ..b(4, 3, 1, "plaster", "slate", "wood", 1) },
        "smithy" => Bld { forge: true, chimney: true, ..b(5, 3, 1, "stone", "wood", "wood", 0) },
        "tower" => Bld { round: true, ..b(3, 3, 3, "stone", "slate", "arch", 1) },
        "temple" => Bld { temple: true, ..b(6, 5, 1, "marble", "tile", "arch", 0) },
        "castle" => Bld { castle: true, ..b(8, 2, 1, "stone", "none", "gate", 0) },
        "hut" => Bld { round: true, ..b(3, 3, 1, "log", "thatch", "wood", 0) },
        "longhouse" => Bld { long: true, ..b(7, 4, 1, "log", "wood", "double", 2) },
        "ruin" => Bld { ruin: true, ..b(5, 3, 1, "stone", "none", "arch", 2) },
        "mausoleum" => Bld { maus: true, ..b(4, 4, 1, "marble", "slate", "iron", 0) },
        _ => return None,
    })
}
fn kind_syn(v: &str) -> &str {
    match v {
        "house" | "home" => "cottage",
        "inn" | "pub" => "tavern",
        "store" | "market" => "shop",
        "forge" | "blacksmith" => "smithy",
        "keep" | "watchtower" => "tower",
        "church" | "shrine" | "chapel" => "temple",
        "castle_wall" | "gate" | "wall" | "gatehouse" => "castle",
        "shack" | "hovel" => "hut",
        "hall" | "mead_hall" => "longhouse",
        "ruins" => "ruin",
        "crypt" | "tomb" | "sepulchre" => "mausoleum",
        _ => v,
    }
}
fn walls_mat(w: &str) -> Option<&'static str> {
    Some(match w {
        "stone" => "stone",
        "brick" => "brick",
        "timber" | "plaster" => "plaster",
        "log" => "bark",
        "marble" => "marble",
        "sandstone" => "sandstone",
        _ => return None,
    })
}
/// ROOFS: kind -> material (None = no roof); Err = not a roof word.
fn roofs(r: &str) -> Result<Option<&'static str>, ()> {
    Ok(Some(match r {
        "thatch" => "thatch",
        "tile" => "tile",
        "slate" => "slate",
        "wood" => "shingle",
        "none" => return Ok(None),
        _ => return Err(()),
    }))
}
const ROOF_MATS: [&str; 4] = ["thatch", "tile", "slate", "shingle"];
pub const DOORS: [&str; 6] = ["wood", "double", "arch", "iron", "gate", "none"];
pub const B_STATES: [&str; 4] = ["ruined", "burning", "snowy", "mossy"];
fn b_state_syn(v: &str) -> &str {
    match v {
        "broken" | "smashed" => "ruined",
        "on_fire" | "aflame" => "burning",
        "snow" => "snowy",
        "moss" => "mossy",
        _ => v,
    }
}
fn b_state_trait(st: &str) -> (&'static str, i64) {
    match st {
        "ruined" => ("ruined", 2),
        "burning" => ("burning", 2),
        "snowy" => ("snowy", 2),
        _ => ("overgrown", 1),
    }
}
const FLOOR0: f64 = 60.0;
const FLOOR: f64 = 46.0;

/// Tags -> building spec. Old states (ruined, burning, snowy, mossy) become traits; any `trait:` tag works as on props.
pub fn parse_building(tags: &[String]) -> Bld {
    #[derive(Default)]
    struct Sp {
        walls: Option<String>,
        roof: Option<String>,
        floors: Option<i64>,
        w: Option<i64>,
        door: Option<String>,
        door_mat: Option<String>,
        windows: Option<i64>,
        sign: Option<Option<String>>,
    }
    let mut sp = Sp::default();
    let (mut used, mut ignored, mut states, mut traits): (Vec<String>, Vec<String>, Vec<String>, Vec<Tr>) = (vec![], vec![], vec![], vec![]);
    let (mut seed, mut kind, mut why): (Option<i64>, Option<String>, Vec<(String, String)>) = (None, None, vec![]);
    for tag in tags {
        let (key, val) = kv(tag);
        let (k, st) = (kind_syn(&val).to_string(), b_state_syn(&val).to_string());
        let num: i64 = if isdigit(&val) { val.parse().unwrap_or(i64::MAX) } else { -1 };
        let ok;
        if ["building", "kind", "type"].contains(&key.as_str()) || (key.is_empty() && kind_def(&k).is_some()) {
            ok = kind_def(&k).is_some();
            if ok {
                kind = Some(k);
            }
        } else if ["walls", "roof", "floors", "width", "door", "windows", "sign"].contains(&key.as_str()) {
            match key.as_str() {
                "walls" => {
                    ok = walls_mat(&val).is_some();
                    if ok {
                        sp.walls = Some(val.clone());
                    }
                }
                "roof" => {
                    ok = roofs(&val).is_ok();
                    if ok {
                        sp.roof = Some(val.clone());
                    }
                }
                "floors" => {
                    ok = (1..=3).contains(&num);
                    if ok {
                        sp.floors = Some(num);
                    }
                }
                "width" => {
                    ok = (2..=12).contains(&num);
                    if ok {
                        sp.w = Some(num);
                    }
                }
                "door" => {
                    ok = DOORS.contains(&val.as_str()) || mat_ok(&val);
                    if ok {
                        if DOORS.contains(&val.as_str()) { sp.door = Some(val.clone()) } else { sp.door_mat = Some(val.clone()) }
                    }
                }
                "windows" => {
                    ok = (0..=8).contains(&num) || val == "none";
                    if ok {
                        sp.windows = Some(num.max(0));
                    }
                }
                _ => {
                    ok = mat_ok(&val) || val == "none";
                    if ok {
                        sp.sign = Some(if val == "none" { None } else { Some(val.clone()) });
                    }
                }
            }
        } else if (key == "state" || key.is_empty()) && B_STATES.contains(&st.as_str()) {
            ok = true;
            states.push(st.clone());
            let (n, l) = b_state_trait(&st);
            traits.retain(|t| t.name != n);
            traits.push(Tr::new(n, l));
        } else if key == "trait" || key == "state" || (key.is_empty() && (trait_def(&val).is_some() || trait_syn(&val).is_some())) {
            let tr = parse_trait(if key == "trait" { tag } else { &val });
            ok = tr.as_ref().is_some_and(|t| td(&t.name).where_ != "prop");
            if let Some(t) = &tr {
                if !ok {
                    why.push((tag.clone(), format!("{}: props only", t.name)));
                }
            }
            if ok {
                let t = tr.unwrap();
                traits.retain(|x| x.name != t.name);
                traits.push(t);
            }
        } else if key == "seed" && num >= 0 {
            ok = true;
            seed = Some(num);
        } else {
            ok = false;
        }
        if ok { used.push(tag.clone()) } else { ignored.push(tag.clone()) }
    }
    let kind = kind.unwrap_or_else(|| "cottage".into());
    let mut b = kind_def(&kind).unwrap();
    if let Some(v) = sp.walls { b.walls = v }
    if let Some(v) = sp.roof { b.roof = v }
    if let Some(v) = sp.floors { b.floors = v }
    if let Some(v) = sp.w { b.w = v }
    if let Some(v) = sp.door { b.door = v }
    if sp.door_mat.is_some() { b.door_mat = sp.door_mat }
    if let Some(v) = sp.windows { b.windows = v }
    if let Some(v) = sp.sign { b.sign = v }
    if b.ruin {
        let have: Vec<String> = traits.iter().map(|t| t.name.clone()).collect();
        let mut pre: Vec<Tr> = [("ruined", 1), ("overgrown", 1)].iter().filter(|(n, _)| !have.iter().any(|h| h == n)).map(|&(n, l)| Tr::new(n, l)).collect();
        pre.extend(traits);
        traits = pre;
    }
    let mut st2: Vec<String> = vec![];
    for s in states {
        if !st2.contains(&s) {
            st2.push(s);
        }
    }
    b.states = st2;
    b.traits = traits;
    b.tags = tags.to_vec();
    b.seed = seed.unwrap_or_else(|| E::crc32(kind.as_bytes()) as i64);
    b.used = used;
    b.ignored = ignored;
    b.why = why;
    b
}

fn wall_tex(walls: &str, seed: i64, x0: f64, y0: f64) -> TexF {
    match walls {
        "stone" => t_stone(seed, x0, y0, 7.0, 11.0),
        "marble" => t_stone(seed, x0, y0, 8.0, 16.0),
        "sandstone" => t_stone(seed, x0, y0, 8.0, 14.0),
        "brick" => t_brick(seed, x0, y0),
        "log" => t_log(y0, 6.0),
        _ => t_speckle(seed, 0.05),
    }
}

fn window(p: &mut P, cx: f64, yb: f64, lit: bool, shutter: Option<&str>) {
    let (w, h) = (12.0, 16.0);
    p.dw(bx4(cx - w / 2.0 - 2.0, yb - h - 2.0, w + 4.0, h + 3.0), "wood.brown", dr().i(2.0));
    if lit {
        p.dw(bx4(cx - w / 2.0, yb - h, w, h), fire(), dr().i(2.0).glow());
    } else {
        p.dw(bx4(cx - w / 2.0, yb - h, w, h), "glass", dr().i(2.0).plain().tex(|x, y, _i| {
            let k = fmod(x - y, 9.0);
            if k == 0.0 || k == 1.0 { 4.0 } else { 1.6 }
        }));
    }
    p.dw(bx4(cx - 0.5, yb - h, 1.0, h), "wood.brown", dr().i(3.0));
    p.dw(bx4(cx - w / 2.0, yb - h / 2.0 - 1.0, w, 1.0), "wood.brown", dr().i(3.0));
    p.draw(bx(cx - w / 2.0 - 3.0, yb + 1.0, w + 6.0, 3.0, 1.0), "wood.brown");
    if let Some(sm) = shutter {
        for sx in [cx - w / 2.0 - 7.0, cx + w / 2.0 + 2.0] {
            p.dw(bx4(sx, yb - h - 1.0, 5.0, h + 2.0), sm, dr().texf(planks_y(0.0, 3.0)));
        }
    }
}

fn bdoor(p: &mut P, cx: f64, style: &str, m: &str, h: f64, w: f64) {
    if style == "none" {
        return;
    }
    let (w, h) = if style == "gate" { (44.0, 56.0) } else { (w, h) };
    p.gm().door = Some((cx, w, h));
    let arch = style == "arch" || style == "gate";
    let shape = move |x: f64, y: f64| {
        if arch { (x - cx).abs() < w / 2.0 && (y > -h + w / 2.0 || pw(x - cx, 2.0) + pw(y + h - w / 2.0, 2.0) < pw(w / 2.0, 2.0)) }
        else { (x - cx).abs() < w / 2.0 && y > -h }
    };
    let frame = sh(cx - w / 2.0 - 3.0, -h - 3.0, cx + w / 2.0 + 3.0, 0.0, move |x, y| {
        let a = (x - cx).abs() < w / 2.0 + 2.5 && y > -h - 2.5 && !arch;
        let b = arch && (x - cx).abs() < w / 2.0 + 3.0 && (y > -h + w / 2.0 || pw(x - cx, 2.0) + pw(y + h - w / 2.0, 2.0) < pw(w / 2.0 + 3.0, 2.0));
        if a || b { Some(4.0) } else { None }
    });
    let seed = p.seed;
    p.dw(frame, if arch { "stone" } else { "wood.brown" }, dr().texo(if arch { Some(t_stone(seed, 0.0, 0.0, 6.0, 5.0)) } else { None }).add(-1.0));
    if style == "gate" {
        p.dw(sh(cx - w / 2.0, -h, cx + w / 2.0, 0.0, move |x, y| if shape(x, y) { Some(0.0) } else { None }), "coal", dr().plain());
        p.draw(sh(cx - w / 2.0, -h, cx + w / 2.0, -14.0, move |x, y| {
            if shape(x, y) && (fmod(x - cx, 6.0) < 1.2 || fmod(y, 6.0) < 1.2) { Some(3.0) } else { None }
        }), "iron");
        return;
    }
    let dbl = style == "double";
    p.dw(sh(cx - w / 2.0, -h, cx + w / 2.0, 0.0, move |x, y| if shape(x, y) { Some(if x - cx < w / 4.0 { 3.4 } else { 2.8 }) } else { None }), m,
         dr().tex(move |x, _y, i| if fmod(x - rnd(cx - w / 2.0), 5.0) == 0.0 || (dbl && x == rnd(cx)) { i - 1.4 } else { i }));
    if style == "iron" {
        p.draw(sh(cx - w / 2.0, -h, cx + w / 2.0, 0.0, move |x, y| {
            if shape(x, y) && (fmod(x, 6.0) == 0.0 || fmod(y, 6.0) == 0.0) { Some(3.0) } else { None }
        }), "iron");
    }
    for hy in [-h * 0.25, -h * 0.7] {
        p.dw(bx4(cx - w / 2.0, hy, w * if dbl { 1.0 } else { 0.55 }, 2.0), "iron", dr().i(2.0));
    }
    p.put(cx + if dbl { 2.0 } else { w / 2.0 - 5.0 }, -h * 0.45, "gold", 5.0, false);
    p.draw(bx(cx - w / 2.0 - 4.0, -1.0, w + 8.0, 4.0, 2.0), "stone");
}

#[allow(clippy::too_many_arguments)]
fn roof(p: &mut P, x0: f64, x1: f64, ye: f64, rise: f64, kind: &str, inset: f64, ov: f64) -> f64 {
    let m = roofs(kind).unwrap().unwrap();
    let tex = t_roof(kind, p.seed, rnd(ye - rise));
    let yr = ye - rise;
    p.dw(poly(vec![(x0 - ov + inset, yr - 5.0), (x1 + ov - inset, yr - 5.0), (x1 + ov - inset, yr), (x0 - ov + inset, yr)], k(2.0)), m,
         dr().texf(tex.clone()).plain());
    p.dw(poly(vec![(x0 - ov, ye), (x1 + ov, ye), (x1 + ov - inset, yr), (x0 - ov + inset, yr)],
              move |_x, y| if y < yr + 1.5 { 4.5 } else if y > ye - 2.0 { 2.0 } else { 3.3 }), m, dr().texf(tex).plain());
    yr
}

fn sign(p: &mut P, x: f64, y: f64, col: &str) {
    p.draw(line(x - 2.0, y, x + 12.0, y, 1.5, 2.0), "iron");
    p.dw(bx(x + 1.0, y + 2.0, 14.0, 11.0, 0.0), col, dr().tex(move |xx, yy, i| {
        if xx == rnd(x + 1.0) || xx == rnd(x + 14.0) || yy == rnd(y + 2.0) || yy == rnd(y + 12.0) { 1.0 } else { i }
    }));
    p.draw(ball(x + 8.0, y + 7.5, 3.0, 3.0, 3.0, 5.0), "gold");
    for kk in [3.0, 12.0] {
        p.put(x + kk, y + 1.0, "iron", 2.0, false);
    }
}

fn building_draw(p: &mut P, b: &Bld) -> i64 {
    let w_ = (b.w * TILE) as f64;
    let seed = p.seed;
    let (x0, x1) = (-w_ / 2.0 + 2.0, w_ / 2.0 - 2.0);
    let (walls, wm) = (b.walls.as_str(), walls_mat(&b.walls).unwrap());
    let mut wall_h = FLOOR0 + FLOOR * (b.floors - 1) as f64;
    if b.long {
        wall_h = 40.0;
    }
    if b.round && b.kind == "hut" {
        wall_h = 52.0;
    }
    if b.maus {
        wall_h = 40.0;
    }
    let lit = b.lit;
    p.shadow(4.0, 0.0, w_ / 2.0 + 4.0, 5.0);
    let door_col = if b.forge { 1 } else { (b.w - 1).div_euclid(2) };
    let tl = TILE as f64;
    let dcx = -w_ / 2.0 + door_col as f64 * tl + tl / 2.0;
    let tex = wall_tex(walls, seed, rnd(x0), 0.0);
    p.geo = Some(Geo { x0, x1, wall_h, door: None, windows: vec![], ye: -wall_h + 4.0, yr: -wall_h, dcx, ..Default::default() });

    if b.round {
        let r = w_ / 2.0 - 3.0;
        p.dw(cylf(0.0, 0.0, r, wall_h, Some(r * 0.3), false), wm, dr().texf(tex.clone()).plain());
    } else if b.castle {
        p.dw(bx(x0, -wall_h - 12.0, x1 - x0, wall_h + 12.0, 6.0), wm, dr().texf(tex.clone()).plain());
        for kk in 0..(fdiv(x1 - x0, 12.0) as i64) {
            p.dw(bx(x0 + kk as f64 * 12.0 + 2.0, -wall_h - 19.0, 8.0, 7.0, 3.0), wm, dr().texf(tex.clone()).plain());
        }
        for tx in [x0 - 4.0, x1 - 36.0] {
            p.dw(bx(tx, -wall_h - 34.0, 40.0, wall_h + 34.0, 7.0), wm, dr().texf(tex.clone()).plain());
            for kk in 0..3 {
                p.dw(bx(tx + 1.0 + kk as f64 * 14.0, -wall_h - 41.0, 10.0, 7.0, 3.0), wm, dr().texf(tex.clone()).plain());
            }
            p.dw(bx4(tx + 18.0, -wall_h + 4.0, 3.0, 12.0), "coal", dr().i(0.0).plain());
        }
    } else if b.maus {
        mausoleum(p, b, x0, x1, wall_h, wm, tex.clone(), dcx);
    } else {
        if b.temple {
            for kk in 0..3 {
                let kf = kk as f64;
                p.dw(bx(x0 - 8.0 + kf * 4.0, -6.0 + kf * 2.0 - 6.0, x1 - x0 + 16.0 - kf * 8.0, 6.0, 2.0), wm, dr().add(-0.3 * kf).plain());
            }
        }
        p.dw(bx4(x0, -wall_h, x1 - x0, wall_h), wm, dr().texf(tex.clone()).plain());
        if walls == "timber" {
            let mut beams: Vec<f64> = vec![rnd(x0) + 1.0];
            for kk in 1..b.w {
                beams.push(rnd(x0 + kk as f64 * (x1 - x0) / (b.w as f64 * 1.0)));
            }
            beams.push(rnd(x1) - 3.0);
            for &bxx in &beams {
                p.draw(bx4(bxx, -wall_h, 3.0, wall_h), "wood.umber");
            }
            for f in 0..b.floors {
                p.draw(bx4(x0, -FLOOR0 - FLOOR * f as f64 + if f != 0 { 2.0 } else { 0.0 }, x1 - x0, 3.0), "wood.umber");
            }
            for kk in 0..(beams.len() - 1) {
                if kk % 2 != 0 && b.floors > 1 {
                    p.draw(line(beams[kk] + 2.0, -FLOOR0, beams[kk + 1], -FLOOR0 - FLOOR + 4.0, 2.5, 3.0), "wood.umber");
                }
            }
        }
        if walls == "log" {
            for ex in [x0 - 2.0, x1 - 2.0] {
                for kk in 0..(fdiv(wall_h, 6.0) as i64) {
                    p.dw(ball1(ex + 2.0, -3.0 - kk as f64 * 6.0, 3.0, 3.0), "wood.tan",
                         dr().tex(|x, y, i| if fmod(x + y, 3.0) == 0.0 { i - 1.5 } else { i }).plain());
                }
            }
        }
        p.dw(bx4(x0, -wall_h, x1 - x0, 5.0), wm, dr().add(-1.2).texf(tex.clone()).plain());
        p.dw(bx4(x0, -3.0, x1 - x0, 3.0), wm, dr().add(-0.8).texf(tex.clone()).plain());
    }

    let nw = b.windows;
    for f in 0..b.floors {
        let mut slots: Vec<i64> = (0..b.w).filter(|&c| !(f == 0 && ((c - door_col).abs() < 1 || (b.forge && c >= b.w - 2)))).collect();
        if b.round || b.castle {
            slots = if f != 0 { vec![door_col] } else { vec![] };
        }
        let ns = slots.len() as i64;
        let pick: Vec<i64> = if nw > 1 {
            (0..nw.min(ns)).map(|kk| slots[rnd(kk as f64 * (ns - 1) as f64 / 1.max(nw - 1) as f64) as usize]).collect()
        } else if nw == 1 && !slots.is_empty() {
            vec![slots[(ns / 2) as usize]]
        } else {
            vec![]
        };
        let yb = -18.0 - (if f != 0 { FLOOR0 + FLOOR * (f - 1) as f64 } else { 0.0 }) - if f != 0 { 10.0 } else { 0.0 };
        let mut seen: Vec<i64> = vec![];
        for c in pick {
            if seen.contains(&c) {
                continue;
            }
            seen.push(c);
            let cx = -w_ / 2.0 + c as f64 * tl + tl / 2.0;
            if b.ruin {
                p.dw(bx4(cx - 6.0, yb - 16.0, 12.0, 16.0), "coal", dr().i(0.0).plain());
                p.gm().windows.push((cx, yb, 12.0, 16.0));
            } else if b.round {
                if lit {
                    p.dw(bx4(cx - 3.0, yb - 18.0, 6.0, 14.0), fire(), dr().i(2.0).plain().glow());
                } else {
                    p.dw(bx4(cx - 3.0, yb - 18.0, 6.0, 14.0), "coal", dr().i(0.0).plain());
                }
                p.gm().windows.push((cx, yb - 4.0, 6.0, 14.0));
            } else {
                window(p, cx, yb, lit, if b.kind == "cottage" { Some("cloth.green") } else { None });
                p.gm().windows.push((cx, yb, 12.0, 16.0));
            }
        }
    }

    if b.temple {
        for kk in 0..4 {
            let cx = x0 + 10.0 + kk as f64 * (x1 - x0 - 20.0) / 3.0;
            if (cx - dcx).abs() > 20.0 {
                p.draw(bx(cx - 8.0, -wall_h, 16.0, 5.0, 2.0), wm);
                p.dw(cylf(cx, -3.0, 6.0, wall_h - 8.0, None, false), wm, dr().tex(|x, _y, i| if fmod(x, 3.0) == 0.0 { i - 1.0 } else { i }));
                p.draw(bx(cx - 8.0, -wall_h - 2.0, 16.0, 6.0, 3.0), wm);
            }
        }
    }
    if b.forge {
        let fx0 = -w_ / 2.0 + (b.w - 2) as f64 * tl + 4.0;
        p.dw(bx4(fx0, -44.0, 2.0 * tl - 12.0, 44.0), "coal", dr().i(0.0).plain());
        p.draw(bx4(fx0 - 2.0, -48.0, 2.0 * tl - 8.0, 4.0), "wood.umber");
        p.draw(ball(fx0 + 34.0, -8.0, 10.0, 5.0, 1.0, 3.0), "stone");
        p.dw(ball(fx0 + 34.0, -11.0, 6.0, 3.0, 0.0, 2.0), fire(), dr().glow());
        p.gm().forge = Some((fx0 + 34.0, -11.0));
        p.draw(bx(fx0 + 6.0, -14.0, 12.0, 4.0, 2.0), "iron");
        p.dw(bx4(fx0 + 9.0, -10.0, 6.0, 10.0), "wood.brown", dr().i(2.0));
    }
    if !b.maus {
        bdoor(p, dcx, &b.door, b.door_mat.as_deref().unwrap_or("wood.oak"), 46.0, 26.0);
    }

    let kind = b.roof.as_str();
    if b.maus {
    } else if let Ok(Some(m)) = roofs(kind) {
        let rise = (b.d * 20) as f64 + if b.long { 16.0 } else { 0.0 };
        if b.round {
            let r = w_ / 2.0 + 4.0;
            let (ye, apex) = (-wall_h + 4.0, -wall_h - rise - 8.0);
            let rt = t_roof(kind, seed, apex);
            p.dw(sh(-r, apex, r, ye + r * 0.3, move |x, y| {
                let a = y >= apex && x.abs() <= r * (y - apex) / (ye - apex) && y <= ye;
                let b = y > ye && pw(x / r, 2.0) + pw((y - ye) / (r * 0.3), 2.0) <= 1.0;
                if a || b {
                    let dk = if y > ye + r * 0.3 * pmax(0.0, 1.0 - pw(x / r, 2.0)).sqrt() - 2.0 { 1.5 } else { 0.0 };
                    Some(pmin(4.6, pmax(1.6, 3.4 - 1.8 * x / r - dk)))
                } else {
                    None
                }
            }), m, dr().texf(rt).plain());
            let g = p.gm();
            g.ye = ye;
            g.yr = apex;
        } else if b.temple {
            let yr = roof(p, x0 + 6.0, x1 - 6.0, -wall_h - 8.0, (b.d * 12) as f64, kind, 0.0, 8.0);
            p.gm().yr = yr;
            pediment(p, x0, x1, -wall_h, 30.0, wm, Some("sun"));
            p.gm().ye = -wall_h - 8.0;
        } else if b.long {
            let yr = longroof(p, x0, x1, -wall_h + 4.0, rise, kind);
            p.gm().yr = yr;
        } else {
            let inset = if kind == "thatch" { rise * 0.45 } else { 0.0 };
            let yr = roof(p, x0, x1, -wall_h + 4.0, rise, kind, inset, 5.0);
            p.gm().yr = yr;
            if b.chimney {
                let cx = if !b.forge { x1 - 24.0 } else { x1 - 30.0 };
                let ch_m = if walls == "brick" { "brick" } else { "stone" };
                p.dw(bx(cx, yr - 14.0, 12.0, -yr + 14.0 - wall_h - 4.0 + (yr + wall_h) * 0.5 + 6.0, 4.0), ch_m,
                     dr().texf(t_stone(seed, rnd(cx), 0.0, 5.0, 6.0)).plain());
                p.draw(bx(cx - 1.0, yr - 16.0, 14.0, 4.0, 2.0), ch_m);
                p.gm().chimney = Some((cx, yr));
            }
        }
    }
    if b.awning {
        let wx = -w_ / 2.0 + (door_col as f64 + 1.5) * tl;
        let sc = b.sign.clone().unwrap_or_else(|| "red".into());
        p.dw(poly(vec![(wx - 16.0, -FLOOR0 + 16.0), (wx + 16.0, -FLOOR0 + 16.0), (wx + 20.0, -FLOOR0 + 28.0), (wx - 20.0, -FLOOR0 + 28.0)],
                  |_x, y| if y < -FLOOR0 + 20.0 { 4.0 } else { 3.0 }), &sc,
             dr().texm(move |x, _y, i| if fmod(x - rnd(wx), 8.0) < 4.0 { Tx::M("plaster", i) } else { Tx::V(i) }));
    }
    if let Some(sg) = &b.sign {
        if !b.awning {
            sign(p, dcx + 15.0, -50.0, sg);
        } else {
            sign(p, dcx - 30.0, -50.0, sg);
        }
    }
    let g = p.g().clone();
    let wins = &g.windows;
    let eyes = if wins.is_empty() { (0.0, -wall_h * 0.7, 8.0, 3.0) }
        else { ((wins[0].0 + wins[wins.len() - 1].0) / 2.0, wins[0].1 - 8.0, 6.0, 3.0) };
    let (mouth, lock, seal) = match g.door {
        Some(d) => ((d.0, -d.2 * 0.5, d.1 / 2.0, 3.0), (d.0 + d.1 / 2.0 - 5.0, -d.2 * 0.45 + 3.0, 3.0, 3.0), (d.0, -d.2 * 0.55, d.1 / 2.0, d.2 / 2.0)),
        None => ((0.0, -wall_h * 0.4, 8.0, 3.0), (dcx, -20.0, 3.0, 3.0), (dcx, -24.0, 10.0, 10.0)),
    };
    p.att(&[("front", (0.0, -wall_h / 2.0, (x1 - x0) / 2.0 - 4.0, wall_h / 2.0)), ("top", (0.0, g.yr, 8.0, 2.0)), ("eyes", eyes),
            ("mouth", mouth), ("lock", lock), ("seal", seal)]);
    door_col
}

/// Classical front: entablature with dentils, a lit cornice, the shadowed tympanum with a relief, acroteria.
#[allow(clippy::too_many_arguments)]
fn pediment(p: &mut P, x0: f64, x1: f64, yb: f64, rise: f64, m: &str, relief: Option<&str>) {
    p.dw(bx(x0 - 4.0, yb - 10.0, x1 - x0 + 8.0, 10.0, 3.0), m,
         dr().tex(move |x, y, i| if y == rnd(yb - 4.0) && fmod(x, 4.0) < 2.0 { i - 1.6 } else { i }));
    let ya = yb - 10.0;
    p.draw(poly(vec![(x0 - 8.0, ya), (x1 + 8.0, ya), (0.0, ya - rise - 4.0)], k(4.6)), m);
    p.draw(poly(vec![(x0 + 2.0, ya - 2.0), (x1 - 2.0, ya - 2.0), (0.0, ya - rise + 2.0)], |x, _y| 2.2 + b2f(x < 0.0) * 0.5), m);
    p.dw(bx4(x0 - 8.0, ya - 1.0, x1 - x0 + 16.0, 2.0), m, dr().i(1.4));
    let cy = ya - rise * 0.38;
    if relief == Some("sun") {
        p.draw(ball(0.0, cy, 4.5, 4.5, 3.0, 5.0), "gold");
        for kk in 0..8 {
            let a = TAU * kk as f64 / 8.0;
            p.draw(line(a.cos() * 6.0, cy + a.sin() * 6.0, a.cos() * 8.5, cy + a.sin() * 8.5, 1.0, 4.0), "gold");
        }
    } else if relief == Some("skull") {
        p.draw(ball(0.0, cy, 4.5, 4.0, 3.0, 5.0), "bone");
        p.dw(bx4(-3.0, cy + 3.0, 6.0, 3.0), "bone", dr().i(4.0));
        for ex in [-2.0, 1.0] {
            p.dw(bx4(ex, cy - 1.0, 2.0, 2.0), "coal", dr().i(0.0).plain());
        }
        for d in [-1.0, 1.0] {
            p.draw(line(d * 4.0, cy + 7.0, -d * 8.0, cy + 9.0, 1.4, 4.0), "bone");
        }
    }
    for (axx, ayy) in [(x0 - 6.0, ya - 1.0), (x1 + 6.0, ya - 1.0), (0.0, ya - rise - 4.0)] {
        p.draw(poly(vec![(axx - 3.0, ayy), (axx + 3.0, ayy), (axx, ayy - 7.0)], move |x, _y| if x < axx { 4.6 } else { 3.0 }), m);
    }
}

/// Mead-hall roof: a ridge that sags towards the middle, hipped ends, ridge beam, crossed carved gable beams, a smoke hole.
fn longroof(p: &mut P, x0: f64, x1: f64, ye: f64, rise: f64, kind: &str) -> f64 {
    let (m, ov) = (roofs(kind).unwrap().unwrap(), 6.0);
    let tex = t_roof(kind, p.seed, rnd(ye - rise));
    let (hw, inset) = ((x1 - x0) / 2.0 + ov, rise * 0.4);
    let ridge = move |x: f64| ye - rise + 7.0 * (1.0 - pw(x / (hw - inset), 2.0));
    let rf = move |x: f64, y: f64| -> Option<f64> {
        if y > ye || y < ridge(pmax(-hw + inset, pmin(hw - inset, x))) || x.abs() > hw - inset * (ye - y) / rise {
            return None;
        }
        if x < -hw + inset * (ye - y) / rise + inset * 0.6 {
            return Some(4.4);
        }
        if x > hw - inset * (ye - y) / rise - inset * 0.6 {
            return Some(2.0);
        }
        Some(if y < ridge(x) + 1.5 { 4.4 } else if y > ye - 2.0 { 2.0 } else { 3.3 })
    };
    p.dw(sh(-hw, ye - rise - 2.0, hw, ye, rf), m, dr().texf(tex).plain());
    let lim = (hw - inset) as i64;
    let mut kk = -lim;
    while kk < lim {
        let kf = kk as f64;
        p.draw(bx(kf, ridge(kf) - 3.0, 3.0, 3.0, 1.0), "wood.umber");
        kk += 3;
    }
    p.dw(bx4(-5.0, ridge(0.0) - 1.0, 10.0, 3.0), "coal", dr().i(0.0).plain());
    for ex in [-hw + inset, hw - inset] {
        let d = if ex < 0.0 { -1.0 } else { 1.0 };
        let yr = ridge(ex);
        let shd = if d < 0.0 { 3.6 } else { 2.6 };
        p.draw(line(ex - d * 5.0, yr + 6.0, ex + d * 5.0, yr - 10.0, 2.5, shd), "wood.umber");
        p.draw(line(ex + d * 5.0, yr + 6.0, ex - d * 5.0, yr - 10.0, 2.5, shd), "wood.umber");
        for hx in [ex + d * 5.0, ex - d * 5.0] {
            p.draw(ring(hx + if hx > ex { 1.0 } else { -1.0 } * 2.0, yr - 12.0, 2.2, 2.2, 1.2, 4.0), "wood.umber");
        }
    }
    ridge(0.0) - 3.0
}

/// Stepped plinth, heavy walls, columns at the door, pediment with a skull relief, slab roof, bronze plate, urns.
#[allow(clippy::too_many_arguments)]
fn mausoleum(p: &mut P, b: &Bld, x0: f64, x1: f64, wall_h: f64, wm: &str, tex: TexF, dcx: f64) {
    for kk in 0..2 {
        let kf = kk as f64;
        p.dw(bx(x0 - 8.0 + kf * 4.0, -8.0 + kf * 4.0, x1 - x0 + 16.0 - kf * 8.0, 4.0, 2.0), wm, dr().add(-0.4 * kf).plain());
    }
    let rise = (b.d * 9) as f64;
    let yr = roof(p, x0 + 6.0, x1 - 6.0, -wall_h - 14.0, rise, "slate", 0.0, 4.0);
    p.gm().yr = yr;
    p.dw(bx4(x0 + 2.0, -wall_h, x1 - x0 - 4.0, wall_h - 8.0), wm, dr().texf(tex.clone()).plain());
    p.dw(bx4(x0 + 2.0, -wall_h, x1 - x0 - 4.0, 5.0), wm, dr().add(-1.2).texf(tex).plain());
    for cx in [dcx - 22.0, dcx + 22.0, x0 + 8.0, x1 - 8.0] {
        p.dw(cylf(cx, -9.0, 4.5, wall_h - 10.0, None, false), wm, dr().tex(|x, _y, i| if fmod(x, 3.0) == 0.0 { i - 1.0 } else { i }));
        p.draw(bx(cx - 6.0, -wall_h - 1.0, 12.0, 4.0, 2.0), wm);
        p.draw(bx(cx - 6.0, -11.0, 12.0, 3.0, 1.0), wm);
    }
    pediment(p, x0 + 2.0, x1 - 2.0, -wall_h, 18.0, wm, Some("skull"));
    p.gm().ye = -wall_h - 10.0;
    bdoor(p, dcx, "iron", "blackiron", 34.0, 20.0);
    p.dw(bx(dcx - 9.0, -wall_h + 4.0, 18.0, 4.0, 0.0), "bronze", dr().i(3.0));
    for kk in 0..4 {
        p.put(dcx - 6.0 + kk as f64 * 4.0, -wall_h + 6.0, "bronze", 1.0, false);
    }
    for ux in [x0 - 4.0, x1 + 2.0] {
        p.draw(ball(ux, -12.0, 3.5, 4.5, 2.0, 5.0), "bronze");
        p.dw(bx4(ux - 2.0, -8.0, 4.0, 3.0), "bronze", dr().i(2.0));
        p.dw(bx4(ux - 3.0, -17.0, 6.0, 2.0), "bronze", dr().i(4.0));
    }
}

/// Snow settles from the ridge down: full cover up top, ragged towards the eave as amt drops.
fn roof_snow(p: &mut P, amt: f64) {
    let rm: Vec<u32> = ROOF_MATS.iter().map(|r| mat(r)).collect();
    let (ye, yr) = p.geo.as_ref().map(|g| (g.ye, g.yr)).unwrap_or((0.0, -1.0));
    let span = pmax(1.0, ye - yr);
    for ((x, y), v) in p.px.iter().collect::<Vec<_>>() {
        if rm.contains(&v.r) && (amt >= 1.0 || vn(p.seed + 81, x as f64, y as f64, 4.0) * 0.5 + (y as f64 - yr) / span < amt + 0.25) {
            p.put(x as f64, y as f64, SNOW, if v.i >= 3 { 5.0 } else { 4.0 }, false);
        }
    }
}

// ---------------------------------------------------------------- building traits (p.geo = walls, door, windows, roof)

#[allow(clippy::too_many_arguments)]
fn boards(p: &mut P, x0: f64, y0: f64, x1: f64, y1: f64, n: i64, m: &str) {
    for kk in 0..n {
        let y = y0 + (kk as f64 + 0.5) * (y1 - y0) / n as f64;
        let t = if kk % 2 != 0 { 1.5 } else { -1.5 };
        p.draw(line(x0 - 2.0, y + t, x1 + 2.0, y - t, 2.6, if kk % 2 != 0 { 3.6 } else { 3.0 }), m);
        for x in [x0, x1 - 1.0] {
            p.put(x, y + if x == x0 { t } else { -t }, "iron", 5.0, false);
        }
    }
}

fn in_px(x: f64, y: f64, px: &OMap) -> bool {
    px.contains(&(x as i32, y as i32))
}

fn bt_abandoned(p: &mut P, l: i64) {
    let g = p.g().clone();
    for kk in solid(p) {
        let v = p.px.at(kk);
        p.px.set(kk, faded(v.r, pyround_n(0.12 * l as f64, 2)), v.i);
    }
    for &(cx, yb, w, h) in &g.windows {
        p.dw(bx4(cx - w / 2.0, yb - h, w, h), "coal", dr().i(0.0).plain());
        boards(p, cx - w / 2.0, yb - h, cx + w / 2.0, yb, 2 + (h > 12.0) as i64, "deadwood");
    }
    if let (true, Some((cx, w, h))) = (l >= 2, g.door) {
        boards(p, cx - w / 2.0, -h * 0.85, cx + w / 2.0, -h * 0.15, 3, "wood.tan");
    }
    if l >= 3 {
        webs(p, 2);
        for kk in 0..3 {
            let x = g.x0 + (kk + 1) as f64 * (g.x1 - g.x0) / 4.0;
            let y = g.ye - (g.ye - g.yr) * (0.35 + 0.2 * (kk % 2) as f64);
            p.dw(ball(x, y, 5.0, 3.5, 0.0, 0.6), "coal", dr().plain().clippx(in_px));
            p.dw(line(x - 5.0, y, x + 5.0, y - 1.0, 1.2, 3.0), "wood.umber", dr().clippx(in_px));
        }
    }
}

fn bt_fortified(p: &mut P, l: i64) {
    let g = p.g().clone();
    let d = g.door.unwrap_or((g.dcx, 0.0, 0.0));
    let mut x = rnd(g.x0) as i64 - 6;
    while x < rnd(g.x1) as i64 + 6 {
        let xf = x as f64;
        if (xf + 2.0 - d.0).abs() < d.1 / 2.0 + 6.0 {
            x += 6;
            continue;
        }
        p.draw(poly(vec![(xf, 2.0), (xf + 4.0, 2.0), (xf + 4.0, -12.0), (xf + 2.0, -17.0), (xf, -12.0)], move |xx, _yy| if xx < xf + 2.0 { 4.0 } else { 2.4 }),
               "wood.brown");
        p.dw(bx4(xf, -6.0, 4.0, 1.0), "rope", dr().i(3.0));
        x += 6;
    }
    if l >= 2 {
        let wh = g.wall_h;
        let mut busy: Vec<(f64, f64)> = g.windows.iter().map(|&(cx, _, w, _)| (cx - w / 2.0 - 4.0, cx + w / 2.0 + 4.0)).collect();
        busy.push((d.0 - d.1 / 2.0 - 6.0, d.0 + d.1 / 2.0 + 6.0));
        let mut x = g.x0 + 2.0;
        while x + 20.0 < g.x1 {
            if !busy.iter().any(|&(a, b_)| a < x + 20.0 && x < b_) {
                p.draw(line(x, -6.0, x + 20.0, -wh + 10.0, 2.4, 3.0), "wood.umber");
                p.draw(line(x + 20.0, -6.0, x, -wh + 10.0, 2.4, 2.4), "wood.umber");
            }
            x += 24.0;
        }
        if let Some((cx, w, h)) = g.door {
            for hy in [-h * 0.3, -h * 0.75] {
                p.dw(bx4(cx - w / 2.0, hy, w, 3.0), "iron", dr().i(2.4));
                p.rivets(&[(cx - w / 2.0 + 2.0, hy), (cx + w / 2.0 - 3.0, hy)], "iron");
            }
        }
    }
    if l >= 3 {
        let mut x = rnd(g.x0) as i64 - 2;
        while x < rnd(g.x1) as i64 + 3 {
            let xf = x as f64;
            p.draw(line(xf, g.ye, xf, g.ye - 7.0, 1.4, 3.6), "iron");
            p.put(xf, g.ye - 8.0, "steel", 5.0, false);
            x += 7;
        }
    }
}

const FESTIVE: [&str; 6] = ["cloth.red", "cloth.yellow", "cloth.blue", "cloth.green", "cloth.white", "cloth.pink"];

fn bunting(p: &mut P, xa: f64, xb: f64, y: f64, sag: f64, k0: i64) {
    let ra = rnd(xa) as i64;
    for x in ra..(rnd(xb) as i64 + 1) {
        let xf = x as f64;
        let u = (xf - xa) / pmax(1.0, xb - xa) * 2.0 - 1.0;
        let yy = y + sag * (1.0 - u * u);
        p.put(xf, yy, "rope", 2.0, false);
        if (x - ra).rem_euclid(6) == 1 {
            let c = FESTIVE[((x - ra).div_euclid(6) + k0).rem_euclid(6) as usize];
            for j in 0..4i64 {
                for dx in (-2 + j / 2)..(3 - (j + 1) / 2) {
                    p.put(xf + dx as f64, yy + 1.0 + j as f64, c, 4.0 - b2f(dx > 0), false);
                }
            }
        }
    }
}

fn bt_festive(p: &mut P, l: i64) {
    let g = p.g().clone();
    let (x0, x1, y) = (g.x0 - 2.0, g.x1 + 2.0, g.ye + 6.0);
    bunting(p, x0, x1, y, 7.0, 0);
    if l >= 2 {
        for kk in 0..3 {
            let x = x0 + (kk as f64 + 0.5) * (x1 - x0) / 3.0;
            let u = (x - x0) / (x1 - x0) * 2.0 - 1.0;
            let yy = y + 7.0 * (1.0 - u * u) + 6.0;
            p.draw(line(x, yy - 6.0, x, yy - 3.0, 1.0, 2.0), "rope");
            p.dw(ball(x, yy, 3.0, 3.5, 2.0, 5.0), "#ff9a4a", dr().glow());
            p.dw(bx4(x - 2.0, yy - 4.0, 4.0, 1.0), "cloth.red", dr().i(2.0));
            p.lights.push((x, yy, 1.5));
        }
    }
    if l >= 3 {
        bunting(p, x0 + 6.0, x1 - 6.0, y + 16.0, 5.0, 2);
        if let Some((cx, w, h)) = g.door {
            for kk in 0..(rnd(w) as i64 + 8) {
                let a = PI * kk as f64 / (w + 8.0);
                let (x, yy) = (cx - w / 2.0 - 4.0 + kk as f64, -h - 2.0 - a.sin() * 6.0);
                p.put(x, yy, "leaf", 3.0 + (kk % 2) as f64, false);
                if kk % 5 == 2 {
                    p.put(x, yy - 1.0, ["red", "yellow", "pink"][(kk % 3) as usize], 5.0, false);
                }
            }
        }
    }
}

fn bt_plague(p: &mut P, l: i64) {
    let g = p.g().clone();
    let (cx, w, h) = g.door.unwrap_or((g.dcx, 20.0, 30.0));
    p.draw(line(cx - w * 0.3, -h * 0.75, cx + w * 0.3, -h * 0.2, 2.2, 3.0), "#b01818");
    p.draw(line(cx + w * 0.3, -h * 0.75, cx - w * 0.3, -h * 0.2, 2.2, 3.0), "#b01818");
    let tx = cx + w / 2.0 + 4.0;
    for kk in 0..4 {
        p.dw(line(tx + kk as f64 * 2.0, -h * 0.6, tx + kk as f64 * 2.0, -h * 0.6 + 6.0, 1.0, 5.0), "plaster", dr().plain());
    }
    p.dw(line(tx - 1.0, -h * 0.6 + 5.0, tx + 8.0, -h * 0.6 + 1.0, 1.0, 5.0), "plaster", dr().plain());
    if l >= 2 {
        for &(wx, yb, ww, wh) in &g.windows {
            p.dw(bx4(wx - ww / 2.0 - 1.0, yb - wh - 1.0, ww + 2.0, wh + 2.0), "wood.brown", dr().texf(planks_x(rnd(wx), 3.0)));
            p.draw(bx4(wx - ww / 2.0 - 2.0, yb - wh / 2.0 - 1.0, ww + 4.0, 2.0), "wood.umber");
        }
    }
    if l >= 3 {
        let wg = w_ground(p, 0.35);
        bpatch(p, "rot", 0.5, &wg, 6.0, 31, 0.0, -1.0);
    }
}

fn plague_flies(p: &mut P, l: i64) {
    let g = p.g().clone();
    let (cx, _w, h) = g.door.unwrap_or((g.dcx, 20.0, 30.0));
    for kk in 0..(3 + 2 * l) {
        let a = TAU * (p.t as f64 / N_ANIM as f64) + kk as f64 * 1.9;
        p.put(cx + (a * (1 + kk % 2) as f64).cos() * (6 + kk) as f64, -h * 0.55 + (a * 2.0).sin() * 5.0, void(), 0.0, true);
    }
}

fn bt_wealthy(p: &mut P, l: i64) {
    let g = p.g().clone();
    for &(cx, yb, w, h) in &g.windows {
        p.draw(ring(cx, yb - h / 2.0, w / 2.0 + 2.5, h / 2.0 + 2.5, 1.0, 4.6), "gold");
        if l >= 2 {
            p.draw(bx(cx - w / 2.0 - 2.0, yb + 2.0, w + 4.0, 4.0, 1.0), "wood.walnut");
            for kk in 0..(rnd(w) as i64 + 2) {
                if kk % 2 == 0 {
                    p.put(cx - w / 2.0 - 1.0 + kk as f64, yb + 1.0, ["red", "yellow", "pink", "white"][((kk / 2) % 4) as usize], 5.0, false);
                    p.put(cx - w / 2.0 - 1.0 + kk as f64, yb + 2.0, "leaf", 3.0, false);
                }
            }
        }
    }
    p.dw(bx4(g.x0 - 2.0, g.ye - 1.0, g.x1 - g.x0 + 4.0, 2.0), "gold", dr().i(4.0));
    if let Some((cx, w, h)) = g.door {
        p.draw(ring(cx, -h * 0.5, 2.5, 2.5, 1.0, 5.0), "gold");
        p.dw(bx4(cx - w / 2.0 - 3.0, -h - 4.0, w + 6.0, 2.0), "gold", dr().i(4.0));
    }
    if l >= 3 {
        p.draw(line(0.0, g.yr, 0.0, g.yr - 10.0, 1.5, 4.0), "gold");
        p.draw(ball(0.0, g.yr - 11.0, 2.5, 2.5, 3.0, 5.0), "gold");
    }
}

fn bt_snowy(p: &mut P, l: i64, _e: &str, _full: bool) {
    roof_snow(p, [0.4, 0.62, 1.0][(l - 1) as usize]);
    snowy(p, 0.35 + 0.3 * l as f64);
    let g = p.g().clone();
    let mut x = rnd(g.x0) as i64 - 4;
    while x < rnd(g.x1) as i64 + 5 {
        let n = (pr!(p; x, 82) * (l + 2) as f64) as i64;
        for j in 0..n {
            p.put(x as f64, g.ye + 1.0 + j as f64, "ice", (5 - j) as f64, false);
        }
        x += 3;
    }
}

fn bt_haunted(p: &mut P, l: i64, e: &str, full: bool) {
    tr_haunted(p, l, e, false);
    let wins = p.g().windows.clone();
    if full && !wins.is_empty() {
        let (cx, yb, w, h) = wins[wins.len() / 2];
        let bob = rnd(p.ph().sin());
        for y in (rnd(yb - h + 2.0) as i64)..(rnd(yb - 1.0) as i64) {
            for x in (rnd(cx - w / 2.0 + 2.0) as i64)..(rnd(cx + w / 2.0 - 1.0) as i64) {
                let (xf, yf) = (x as f64, y as f64);
                let d = pw((xf - cx) / (w * 0.32), 2.0) + pw((yf - (yb - h * 0.55) - bob) / (h * 0.35), 2.0);
                if d < 1.0 {
                    p.put(xf, yf, "#d8e8ff", if d < 0.5 { 5.0 } else { 4.0 }, true);
                }
            }
        }
        for ex in [-2.0, 1.0] {
            p.put(cx + ex, yb - h * 0.6 + bob, void(), 0.0, true);
        }
        p.put(cx, yb - h * 0.4 + bob, void(), 0.0, true);
    }
}

fn bt_sentient(p: &mut P, l: i64, e: &str, full: bool) {
    let wins = p.g().windows.clone();
    if wins.len() < 2 {
        tr_sentient(p, l, e, full);
        return;
    }
    let blink = p.t % N_ANIM == 5;
    for &(cx, yb, w, h) in [wins[0], wins[wins.len() - 1]].iter() {
        p.dw(bx4(cx - w / 2.0, yb - h, w, h), if !blink { web() } else { void() }, dr().i(0.0).glow());
        if !blink {
            let look = (p.t.div_euclid(3).rem_euclid(3) - 1) as f64;
            let lf = l as f64;
            p.dw(ball(cx + look * 2.0, yb - h / 2.0, 2.5 + lf * 0.5, 3.0 + lf * 0.5, 0.0, 1.0), mat("#d01010"), dr().glow());
            p.dw(ball(cx + look * 2.0, yb - h / 2.0, 1.2, 1.6, 0.0, 0.0), void(), dr().glow());
        }
    }
}

fn bt_overgrown(p: &mut P, l: i64, _e: &str, _full: bool) {
    mossy(p, l);
    let g = p.g().clone();
    for kk in 0..(2 + 2 * l) {
        let mut x = rnd(g.x0 + pr!(p; kk, 83) * (g.x1 - g.x0)) as i32;
        let mut y = -1i32;
        for j in 0..((g.wall_h * (0.25 + 0.2 * l as f64)) as i64) {
            if p.px.contains(&(x, y)) && !p.glow.contains(&(x, y)) {
                p.put(x as f64, y as f64, "moss", (2 + j % 2) as f64, false);
                if j % 2 != 0 {
                    p.put((x + if j % 4 == 1 { 1 } else { -1 }) as f64, y as f64, "leaf", 4.0 - b2f(j % 3 == 0), false);
                }
            }
            let r = pr!(p; kk, j, 84);
            x += if r < 0.25 { -1 } else if r > 0.75 { 1 } else { 0 };
            y -= 1;
        }
    }
}

/// What moves on a building, drawn on top of the walls + still traits each frame: chimney smoke, forge flame, lit windows.
fn building_live(p: &mut P, b: &Bld) {
    let g = p.g().clone();
    let fr = fire();
    if b.lit && p.t % 2 != 0 {
        for &(cx, yb, w, h) in &g.windows {
            for y in ((yb - h).floor() as i32)..(yb.ceil() as i32) {
                for x in ((cx - w / 2.0).floor() as i32)..((cx + w / 2.0).ceil() as i32) {
                    if let Some(v) = p.px.get(&(x, y)) {
                        if v.r == fr && v.i == 2 {
                            p.put(x as f64, y as f64, fr, 1.0, true);
                        }
                    }
                }
            }
        }
    }
    if let Some((fx, fy)) = g.forge {
        p.flame(fx, fy, 8.0, 9.0, 0.0, true);
    }
    if let Some((cx, yr)) = g.chimney {
        if p.px.contains(&(rnd(cx) as i32 + 6, rnd(yr) as i32 - 14)) {
            for kk in 0..3 {
                let ph = (p.t + kk * 3).rem_euclid(N_ANIM) as f64;
                let kf = kk as f64;
                p.draw(ball(cx + 6.0 + kf * 3.0 + ph * 0.5, yr - 21.0 - kf * 7.0 - ph, 2.5 + kf, 2.0 + kf * 0.8, 3.0, 5.0), "#b8b4bc");
            }
        }
    }
}

// whole-building traits: placed where the story puts them, in big two-tone clusters, never an all-over speckle.

type WF = Box<dyn Fn(f64, f64) -> f64>;
#[allow(clippy::too_many_arguments)]
fn bpatch<'a>(p: &mut P, m: impl Into<M<'a>> + Copy, amt: f64, weight: &dyn Fn(f64, f64) -> f64, sc: f64, salt: i64, add: f64, core: f64) {
    for (x, y) in solid(p) {
        let w = weight(x as f64, y as f64);
        if w <= 0.0 {
            continue;
        }
        let v = vn(p.seed + salt, x as f64, y as f64, sc);
        if v < amt * w {
            let i = p.pxi((x, y)) as f64;
            p.put(x as f64, y as f64, m, i + add + if v < amt * w * 0.45 { core } else { 0.0 }, false);
        }
    }
}
fn clamp01(v: f64) -> f64 {
    if v < 0.0 { 0.0 } else if v > 1.0 { 1.0 } else { v }
}
fn w_ground(p: &P, frac: f64) -> WF {
    let wh = p.g().wall_h;
    Box::new(move |_x, y| clamp01((y + wh * frac) / (wh * frac)))
}
fn w_eave(p: &P, band: f64) -> WF {
    let ye = p.g().ye;
    Box::new(move |_x, y| if y <= ye { clamp01(1.0 - (ye - y) / band) } else { 0.0 })
}
fn w_roof_top(p: &P, frac: f64) -> WF {
    let (ye, yr) = (p.g().ye, p.g().yr);
    let span = pmax(4.0, (ye - yr) * frac);
    Box::new(move |_x, y| if y < ye { clamp01(1.0 - (y - yr) / span) } else { 0.0 })
}
/// Soot plumes fanning up from the windows and the door (fire came out of them).
fn w_soot(p: &P) -> WF {
    let g = p.g();
    let mut ops: Vec<(f64, f64, f64)> = g.windows.iter().map(|&(cx, yb, w, h)| (cx, yb - h, w)).collect();
    if let Some((cx, w, h)) = g.door {
        ops.push((cx, -h, w));
    }
    Box::new(move |x, y| {
        let mut best = 0.0;
        for &(cx, ty, w) in &ops {
            let dy = ty - y;
            if (-3.0..=40.0).contains(&dy) {
                best = pmax(best, 1.0 - (x - cx).abs() / (w / 2.0 + 2.0 + pmax(0.0, dy) * 0.35) - pmax(0.0, dy) / 44.0);
            }
        }
        best
    })
}

fn bs_rotting(p: &mut P, l: i64) {
    let (gr, ev) = (w_ground(p, 0.45), w_eave(p, 9.0));
    bpatch(p, "rot", 0.34 + 0.12 * l as f64, &|x, y| pmax(gr(x, y), ev(x, y)), 6.0, 8, 0.0, -1.0);
}
fn bl_rotting(p: &mut P, l: i64) {
    let g = p.g().clone();
    for kk in 0..(l + 1) {
        let a = TAU * (p.t as f64 / N_ANIM as f64) * (if kk % 2 != 0 { 1.0 } else { -1.0 }) + kk as f64 * 2.0;
        let cx = g.door.map(|d| d.0).unwrap_or(g.dcx);
        p.put(cx + a.cos() * (5.0 + kk as f64 * 2.0), -30.0 + a.sin() * 2.5, void(), 0.0, true);
    }
}
fn bs_ashen(p: &mut P, l: i64) {
    let (rt, gr) = (w_roof_top(p, 0.55), w_ground(p, 0.18));
    bpatch(p, "#8a8688", 0.3 + 0.14 * l as f64, &|x, y| pmax(rt(x, y), gr(x, y)), 6.0, 20, 0.0, 1.0);
}
fn bl_ashen(p: &mut P, l: i64) {
    motes(p, mat("#8a8688"), 2 * l, -0.6, 1.0, &[3.0, 4.0], 20, N_ANIM);
}
fn bs_voidtouched(p: &mut P, l: i64) {
    let g = p.g().clone();
    let (cx, h) = g.door.map(|d| (d.0, d.2)).unwrap_or((g.dcx, 30.0));
    let rr = (18 + 12 * l) as f64;
    bpatch(p, "#3a1460", 0.95, &|x, y| 1.0 - hypot(x - cx, (y + h * 0.5) * 1.3) / rr, 5.0, 15, -1.0, -1.0);
    crack(p, 1 + l, M::R(void()), 0.0, true, 14, 6 + 2 * l);
}
fn bl_voidtouched(p: &mut P, l: i64) {
    motes(p, void(), 2 * l + 1, 0.6, 1.0, &[0.0], 15, N_ANIM);
}
fn bs_charred(p: &mut P, l: i64) {
    darken(p, 1 + (l >= 3) as i32);
    let rt = w_roof_top(p, 1.0);
    let soot = w_soot(p);
    bpatch(p, CHAR, 1.05, &soot, 4.0, 77, 0.0, -1.0);
    bpatch(p, CHAR, 0.18 + 0.12 * l as f64, &|x, y| if rt(x, y) > 0.0 { 1.0 } else { 0.0 }, 8.0, 78, 0.0, -1.0);
    crack(p, l, M::K("coal"), 0.0, false, 5, 9);
}
fn bs_burning(p: &mut P, l: i64) {
    darken(p, 1);
    let soot = w_soot(p);
    bpatch(p, CHAR, 0.55 + 0.15 * l as f64, &soot, 4.0, 77, 0.0, -1.0);
    let mut tops: std::collections::BTreeMap<i32, i32> = std::collections::BTreeMap::new();
    for (x, y) in top_edges(p) {
        let e = tops.entry(x).or_insert(y);
        *e = (*e).min(y);
    }
    let xs: Vec<i32> = tops.keys().copied().collect();
    let start = (pr!(p; 22) * 4.0) as usize;
    let step = 3.max(10 - 2 * l) as usize;
    p.gm().flames = Some(xs.iter().skip(start).step_by(step).map(|&x| (x, tops[&x])).collect());
}
fn bl_burning(p: &mut P, l: i64) {
    let fl = p.g().flames.clone().unwrap_or_default();
    for (kk, &(x, ty)) in fl.iter().enumerate() {
        let kf = kk as f64;
        p.flame(x as f64 + 0.5, ty as f64 + 3.0, 4.0 + pr!(p; kf, 23) * 2.0 + l as f64, (5.0 + pr!(p; kf, 24) * 5.0) * (0.6 + 0.3 * l as f64), kf, kk % 3 == 0);
    }
}
/// A carved frieze under the eave and a carved lintel over the door, not the whole wall.
fn bs_carved(p: &mut P, l: i64, _e: &str, _full: bool) {
    let g = p.g().clone();
    let lf = l as f64;
    let fr = (g.ye + 1.0, g.ye + 2.0 + 2.0 * lf);
    for (x, y) in solid(p) {
        let (xf, yf) = (x as f64, y as f64);
        let mut inband = fr.0 <= yf && yf <= fr.1 && g.x0 + 2.0 < xf && xf < g.x1 - 2.0;
        if let (Some(d), false) = (g.door, inband) {
            inband = -d.2 - 3.0 - 2.0 * lf <= yf && yf <= -d.2 - 2.0 && (xf - d.0).abs() < d.1 / 2.0 + 4.0;
        }
        if inband && ((x + y).rem_euclid(4) == 0 || (x - y).rem_euclid(4) == 0) {
            let v = p.px.at((x, y));
            p.px.set_i((x, y), 0.max(v.i - 2));
            let q = (x, y + 1);
            if p.px.contains(&q) && !p.glow.contains(&q) {
                let v2 = p.px.at(q);
                p.px.set_i(q, (rlen(v2.r) - 1).min(v2.i + 1));
            }
        }
    }
}
fn bs_wet(p: &mut P, l: i64) {
    let g = p.g().clone();
    darken(p, 1);
    for (x, y) in top_edges(p) {
        if pr!(p; x, y, 34) < 0.35 + 0.15 * l as f64 {
            let (r, f) = (p.px.at((x, y)).r, p.fam.get(&(x, y)).copied());
            p.put_f(x as f64, y as f64, M::R(r), 5.0, false, f);
        }
    }
    for x in (rnd(g.x0) as i32)..(rnd(g.x1) as i32 + 1) {
        if (x as i64 * 5 + p.seed).rem_euclid(9) == 0 {
            for y in (rnd(g.ye) as i32 + 1)..(rnd(g.ye) as i32 + 3 + 3 * l as i32) {
                if p.px.contains(&(x, y)) && !p.glow.contains(&(x, y)) {
                    let v = p.px.at((x, y));
                    p.px.set_i((x, y), (rlen(v.r) - 1).min(v.i + 2));
                }
            }
        }
    }
    let w = rget(mat("water"));
    for kk in 0..(l + 1) {
        let x0 = rnd(g.x0 + (kk as f64 + 0.5) * (g.x1 - g.x0) / (l + 1) as f64) as i32;
        for x in (x0 - 6)..(x0 + 7) {
            for y in [2, 3] {
                if (x - x0).abs() < 6 - (y == 3) as i32 * 2 {
                    p.decal.insert((x, y), w[if (x - x0).abs() > 4 { 1 } else { 3 }]);
                }
            }
        }
    }
}
fn bl_wet(p: &mut P, l: i64) {
    drips(p, M::K("water"), l + 2, 7, true);
}
fn bs_smouldering(p: &mut P, l: i64) {
    darken(p, 1);
    let em: Vec<(i32, i32)> = top_edges(p).into_iter().filter(|&(x, y)| pr!(p; x, y, 31) < 0.07 * l as f64).collect();
    p.gm().embers = Some(em);
}
fn bl_smouldering(p: &mut P, _l: i64) {
    let em = p.g().embers.clone().unwrap_or_default();
    for (x, y) in em {
        p.put(x as f64, y as f64, fire(), 1.0 + (p.t + x as i64).rem_euclid(3) as f64, true);
    }
}

/// The roof caves in, wall tops crumble in stone-course steps, rubble blocks at the foot.
fn bt_ruined(p: &mut P, l: i64, _e: &str, _full: bool) {
    let g = p.g().clone();
    let seed = p.seed;
    let lf = l as f64;
    let pts: Vec<Key> = p.px.keys().into_iter().filter(|k| !p.glow.contains(k)).collect();
    if pts.is_empty() {
        return;
    }
    let mut rub: Vec<u32> = pts.iter().filter(|k| k.1 as f64 > g.ye).map(|k| p.px.at(*k).r).collect();
    if rub.is_empty() {
        rub = vec![mat("stone")];
    }
    let wm = most_common(&rub);
    let x0 = pts.iter().map(|k| k.0).min().unwrap();
    let x1 = pts.iter().map(|k| k.0).max().unwrap();
    let span = (x1 - x0 + 1) as f64;
    let roofm: Vec<u32> = ROOF_MATS.iter().map(|r| mat(r)).collect();
    let roofed = g.ye - g.yr > 8.0;
    if roofed {
        let c = x0 as f64 + span * (0.32 + 0.36 * hk!(seed; 91));
        let hw = span * (0.2 + 0.1 * lf);
        let depth = (g.ye - g.yr) * [0.35, 0.62, 0.9][(l - 1) as usize];
        let mut cut: Vec<(i32, f64)> = vec![];
        for x in x0..=x1 {
            let bump = 1.0 - pw((x as f64 - c) / hw, 2.0);
            if bump > 0.0 {
                let jag = (vn(seed + 92, x.div_euclid(3) as f64, 0.0, 2.0) - 0.5) * 6.0;
                cut.push((x, g.yr + (depth + jag) * pw(bump, 0.5)));
            }
        }
        let cutm: HashMap<i32, f64> = cut.iter().copied().collect();
        for &(x, y) in &pts {
            if let Some(&cy) = cutm.get(&x) {
                if (y as f64) < pmin(cy, g.ye - 2.0) {
                    p.remove((x, y));
                }
            }
        }
        for &(x, yc) in &cut {
            let hd = (2.0 + 2.5 * lf) * pw(1.0 - pw((x as f64 - c) / hw, 2.0), 0.5);
            for y in (yc.ceil() as i32)..((yc + hd).ceil() as i32) {
                if let Some(v) = p.px.get(&(x, y)) {
                    if roofm.contains(&v.r) && (y as f64) < g.ye - 1.0 {
                        p.put_f(x as f64, y as f64, M::K("coal"), if y as f64 > yc + 1.0 { 0.0 } else { 1.0 }, false, Some(Fam::Wood));
                    }
                }
            }
        }
        for kk in 0..(1 + l) {
            let rx = rnd(c + (kk as f64 - lf / 2.0) * hw * 0.45);
            if let Some(&cy) = cutm.get(&(rx as i32)) {
                let yb = cy + (2.0 + 2.5 * lf) * 0.8;
                p.draw(line(rx, yb, rx + if kk % 2 != 0 { 2.0 } else { -2.0 }, cy - 2.0, 2.0, 3.2), "wood.umber");
            }
        }
    }
    if !roofed || l >= 3 {
        let mut tops: HashMap<i32, i32> = HashMap::new();
        for ((x, y), _) in p.px.iter() {
            if !p.glow.contains(&(x, y)) {
                let e = tops.entry(x).or_insert(y);
                *e = (*e).min(y);
            }
        }
        let left = hk!(seed; 94) < 0.5;
        let cw = span * (0.2 + 0.08 * lf);
        let dmax = g.wall_h * (0.18 + 0.1 * lf);
        for (x, y) in p.px.keys() {
            let d = if left { x - x0 } else { x1 - x };
            if (d as f64) < cw && !p.glow.contains(&(x, y)) {
                if let Some(&tp) = tops.get(&x) {
                    let drop = rnd((1.0 - (d.div_euclid(6) * 6) as f64 / cw) * dmax / 5.0) * 5.0;
                    if (y as f64) < tp as f64 + drop {
                        p.remove((x, y));
                    }
                }
            }
        }
    }
    for kk in 0..(2 + l) {
        let side = if kk % 2 != 0 { -1.0 } else { 1.0 };
        let bxx = (x0 + x1) as f64 / 2.0 + side * (span / 2.0 - 4.0 - hk!(seed; kk, 95) * 10.0);
        let (w_, h_) = (3.0 + rnd(hk!(seed; kk, 96) * 3.0), 2.0 + rnd(hk!(seed; kk, 97) * 2.0));
        p.dw(bx(bxx, 2.0 - h_, w_, h_, 1.0), wm, dr().plain());
    }
    if l >= 2 {
        for &(cx, yb, w, h) in &g.windows {
            p.dw(bx4(cx - w / 2.0 + 1.0, yb - h + 1.0, w - 2.0, h - 2.0), "coal", dr().i(0.0).plain().clippx(in_px));
        }
    }
}

const B_SPLIT: [&str; 8] = ["rotting", "ashen", "voidtouched", "burning", "wet", "steaming", "smouldering", "plague"];

/// Apply one trait to a building: part "static" (drawn once), "live" (every frame) or "all".
fn bt(p: &mut P, tr: &Tr, full: bool, part: &str) {
    let (n, l) = (tr.name.as_str(), tr.level);
    let prm = tr.param.clone().unwrap_or_default();
    let d = td(n);
    if B_SPLIT.contains(&n) {
        if part != "live" {
            match n {
                "rotting" => bs_rotting(p, l),
                "ashen" => bs_ashen(p, l),
                "voidtouched" => bs_voidtouched(p, l),
                "burning" => bs_burning(p, l),
                "wet" => bs_wet(p, l),
                "steaming" => bs_wet(p, 1),
                "smouldering" => bs_smouldering(p, l),
                _ => bt_plague(p, l),
            }
        }
        if part != "static" {
            match n {
                "rotting" => bl_rotting(p, l),
                "ashen" => bl_ashen(p, l),
                "voidtouched" => bl_voidtouched(p, l),
                "burning" => bl_burning(p, l),
                "wet" => bl_wet(p, l),
                "steaming" => bl_wet(p, 1),
                "smouldering" => bl_smouldering(p, l),
                _ => plague_flies(p, l),
            }
        }
    } else if part != "live" {
        match n {
            "snowy" => bt_snowy(p, l, &prm, full),
            "haunted" => bt_haunted(p, l, &prm, full),
            "sentient" => bt_sentient(p, l, &prm, full),
            "overgrown" => bt_overgrown(p, l, &prm, full),
            "ruined" => bt_ruined(p, l, &prm, full),
            "carved" => bs_carved(p, l, &prm, full),
            "charred" => bs_charred(p, l),
            "abandoned" => bt_abandoned(p, l),
            "fortified" => bt_fortified(p, l),
            "festive" => bt_festive(p, l),
            "wealthy" => bt_wealthy(p, l),
            _ => {
                (d.draw)(p, l, &prm, full);
            }
        }
    }
    if part != "live" && full && d.fx.is_some() {
        if let Some(lf) = d.light {
            rim(p, lf(l, &prm).0, 0.18 + 0.08 * l as f64);
        }
    }
}

/// Tags -> building frames + metadata (door, entry, light, traits, data, attach, spec, report).
pub fn building(tags: &[String], revealed: bool, scene: &Scene) -> PropOut {
    let mut b = parse_building(tags);
    let mut raw = b.traits.clone();
    for (w, n) in [("rain", "wet"), ("snow", "snowy")] {
        if scene.weather.as_deref() == Some(w) && !raw.iter().any(|t| t.name == n) {
            raw.push(Tr { scene: true, ..Tr::new(n, 1) });
        }
    }
    let (trs, notes) = resolve(raw);
    let night = scene.time.as_deref() == Some("night");
    let full: Vec<bool> = trs.iter().map(|t| t.vis == "obvious" || revealed).collect();
    let shown_f: Vec<bool> = trs.iter().zip(&full).map(|(t, &f)| f || t.vis == "subtle").collect();
    let has = |n: &str| trs.iter().zip(&full).any(|(t, &f)| f && t.name == n);
    b.lit = has("burning") || (night && !has("abandoned") && !has("plague"));
    let anim = b.chimney || b.forge || b.lit || trs.iter().zip(&shown_f).any(|(t, &s)| s && td(&t.name).anim);
    let shown: Vec<(Tr, bool)> = trs.iter().zip(&full).zip(&shown_f).filter(|(_, &s)| s).map(|((t, &f), _)| (t.clone(), f)).collect();
    let mut kk = 0;
    while kk < shown.len() && shown[kk].0.flicker.is_none() && (B_SPLIT.contains(&shown[kk].0.name.as_str()) || !td(&shown[kk].0.name).anim) {
        kk += 1;
    }
    let mut lays: Vec<Lay> = vec![];
    let mut door_col = 0;
    let mut base: Option<P> = None;
    let mut p0: Option<P> = None;
    let mut fin0: Option<Fin0> = None;
    let mut touched0: Set<Key> = Set::default();
    for t in 0..(if anim { N_ANIM } else { 1 }) {
        let mut p = match &base {
            None => {
                let mut p = P::new(b.seed, t, N_ANIM);
                door_col = building_draw(&mut p, &b);
                for (tr, f) in &shown[..kk] {
                    bt(&mut p, tr, *f, "static");
                }
                if night {
                    darken(&mut p, 1);
                }
                base = Some(p.clone());
                p
            }
            Some(bp) => {
                let mut p = bp.clone();
                p.t = t;
                p
            }
        };
        p.ops = Some(vec![]);
        for (tr, f) in &shown[..kk] {
            bt(&mut p, tr, *f, "live");
        }
        for (tr, f) in &shown[kk..] {
            if tr.flicker.is_none_or(|fl| t % 2 == fl) {
                bt(&mut p, tr, *f, "all");
            }
        }
        building_live(&mut p, &b);
        let touched: Set<Key> = p.ops.take().unwrap().into_iter().collect();
        if night {
            for q in &touched {
                if p.px.contains(q) && !p.glow.contains(q) {
                    let v = p.px.at(*q);
                    p.px.set_i(*q, 0.max(v.i - 1));
                }
            }
        }
        let lay = if t == 0 {
            touched0 = touched;
            let lay = finish(&p, 0.0);
            fin0 = Some(Fin0 { sh: shadows_of(&p), dec: p.decal.clone(), wear: 0.0, out: lay.clone() });
            lay
        } else {
            let ch: Set<Key> = touched.union(&touched0).copied().collect();
            refinish(&p, 0.0, fin0.as_ref().unwrap(), &ch)
        };
        lays.push(lay);
        if p0.is_none() {
            p0 = Some(p);
        }
    }
    let p0 = p0.unwrap();
    let g0 = p0.g().clone();
    let out = assemble(&lays, b.w, b.d);
    let (ax, ay) = (out.anchor.0 as f64, out.anchor.1 as f64);
    let mut light: Vec<Value> = p0.lights.iter().map(|&(x, y, r)| json!({"pos": [rnd(ax + x) as i64, rnd(ay + y) as i64],
        "colour": [255, 170, 80], "radius": pyround_n(r, 1), "flicker": 0.35})).collect();
    if b.lit {
        for &(cx, yb, _w, h) in &g0.windows {
            light.push(json!({"pos": [rnd(ax + cx) as i64, rnd(ay + yb - h / 2.0) as i64], "colour": [255, 190, 110], "radius": 1.5,
                              "flicker": 0.15, "window": true}));
        }
    }
    for (t, f) in trs.iter().zip(&full) {
        if let (true, Some(lf)) = (*f && t.name != "festive", td(&t.name).light) {
            let (rgb, rad, fl) = lf(t.level, t.param.as_deref().unwrap_or(""));
            let mut li = json!({"pos": [ax as i64, rnd(ay + g0.yr / 2.0) as i64], "colour": rgb, "radius": rad + 1.0, "flicker": fl, "trait": t.name});
            if t.name == "voidtouched" {
                li["dark"] = json!(true);
            }
            light.push(li);
        }
    }
    for li in light.iter_mut() {
        li["strength"] = json!(if night { 1.0 } else if scene.time.as_deref() == Some("dusk") { 0.75 } else { 0.5 });
        if night {
            li["radius"] = json!(pyround_n(li["radius"].as_f64().unwrap() * 1.5, 1));
        }
    }
    let attach: serde_json::Map<String, Value> = ATTACH.iter().map(|k| {
        let a = at(&p0, k);
        (k.to_string(), json!([rnd(ax + a.0) as i64, rnd(ay + a.1) as i64]))
    }).collect();
    let traits: Vec<Value> = trs.iter().zip(&full).zip(&shown_f).map(|((t, f), s)| json!({"name": t.name, "level": t.level, "param": t.param,
        "vis": t.vis, "drawn": f, "tell": *s && !*f})).collect();
    let mut report = json!({"used": b.used, "ignored": b.ignored});
    if !b.why.is_empty() {
        report["why"] = Value::Object(b.why.iter().map(|(k, v)| (k.clone(), json!(v))).collect());
    }
    let meta = json!({"frames": out.frames, "loop": true, "footprint": [out.footprint.0, out.footprint.1],
        "anchor": [out.anchor.0, out.anchor.1], "tile_origin": [out.tile_origin.0, out.tile_origin.1], "layer": "object",
        "door": [door_col, b.d - 1], "entry": [door_col, b.d], "attach": attach, "light": light, "traits": traits, "report": report,
        "spec": {"kind": b.kind, "w": b.w, "d": b.d, "floors": b.floors, "walls": b.walls, "roof": b.roof, "door": b.door,
                 "seed": b.seed, "tags": b.tags, "states": b.states, "lit": b.lit},
        "data": data(&b.kind, &trs, &notes, revealed, Some(&["enter", "knock"]))});
    PropOut { sprite: out, layer: "object".into(), meta }
}
