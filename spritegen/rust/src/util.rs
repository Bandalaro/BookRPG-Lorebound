//! Python-exact numeric helpers: every float op the Python modules rely on, done the way CPython does it.
use std::collections::HashMap;

pub type Px = [u8; 4];
pub type Rgb = [u8; 3];
/// {(x, y): rgba}: a Python pixel dict (only the final content matters, never its iteration order).
pub type PixMap = HashMap<(i32, i32), Px>;

/// Python float `%` (sign of the divisor).
pub fn pymod(x: f64, y: f64) -> f64 {
    let m = x % y;
    if m != 0.0 {
        if (y < 0.0) != (m < 0.0) { m + y } else { m }
    } else {
        0.0f64.copysign(y)
    }
}

/// Python int `//` (floor).
pub fn ifloordiv(x: i64, y: i64) -> i64 {
    let q = x / y;
    if (x % y != 0) && ((x < 0) != (y < 0)) { q - 1 } else { q }
}
/// Python int `%` for any sign of y.
pub fn pyimod(x: i64, y: i64) -> i64 {
    let r = x % y;
    if r != 0 && ((r < 0) != (y < 0)) { r + y } else { r }
}

/// math.degrees / math.radians exactly as CPython (x / (pi/180), x * (pi/180)).
pub fn degrees(x: f64) -> f64 {
    x / (std::f64::consts::PI / 180.0)
}
pub fn radians(x: f64) -> f64 {
    x * (std::f64::consts::PI / 180.0)
}

/// Python round(x) -> int (ties to even).
pub fn pyround(x: f64) -> i64 {
    x.round_ties_even() as i64
}
pub fn pyroundf(x: f64) -> f64 {
    x.round_ties_even()
}

/// Python round(x, n) for small n: correctly rounded on the exact binary value, ties to even (CPython uses dtoa).
pub fn pyround_n(x: f64, n: usize) -> f64 {
    // Rust's `{:.n}` formatting rounds the exact binary value; exact decimal ties are resolved half-to-even.
    format!("{:.*}", n, x).parse().unwrap()
}

/// math.hypot(x, y), CPython 3.12's vector_norm (not the C library's hypot).
pub fn hypot(x: f64, y: f64) -> f64 {
    let (ax, ay) = (x.abs(), y.abs());
    let max = ax.max(ay);
    if max.is_infinite() {
        return max;
    }
    if x.is_nan() || y.is_nan() {
        return f64::NAN;
    }
    if max == 0.0 {
        return max;
    }
    vector_norm(&[ax, ay], max)
}

fn frexp_e(x: f64) -> i32 {
    // exponent e with x = m * 2^e, 0.5 <= m < 1 (x > 0, finite, normal or subnormal)
    let bits = x.to_bits();
    let exp = ((bits >> 52) & 0x7ff) as i32;
    if exp == 0 {
        let (m, e) = (x * 2f64.powi(54), -54);
        return frexp_e(m) + e;
    }
    exp - 1022
}

fn ldexp1(e: i32) -> f64 {
    2f64.powi(e)
}

fn dl_mul(x: f64, y: f64) -> (f64, f64) {
    let z = x * y;
    (z, x.mul_add(y, -z))
}
fn dl_fast_sum(a: f64, b: f64) -> (f64, f64) {
    let hi = a + b;
    (hi, (a - hi) + b)
}

fn vector_norm(vec: &[f64], max: f64) -> f64 {
    let max_e = frexp_e(max);
    if max_e < -1023 {
        let v: Vec<f64> = vec.iter().map(|x| x / f64::MIN_POSITIVE).collect();
        return f64::MIN_POSITIVE * vector_norm(&v, max / f64::MIN_POSITIVE);
    }
    let scale = ldexp1(-max_e);
    let (mut csum, mut frac1, mut frac2) = (1.0f64, 0.0f64, 0.0f64);
    for &x0 in vec {
        let x = x0 * scale;
        let pr = dl_mul(x, x);
        let sm = dl_fast_sum(csum, pr.0);
        csum = sm.0;
        frac1 += pr.1;
        frac2 += sm.1;
    }
    let mut h = (csum - 1.0 + (frac1 + frac2)).sqrt();
    let pr = dl_mul(-h, h);
    let sm = dl_fast_sum(csum, pr.0);
    csum = sm.0;
    frac1 += pr.1;
    frac2 += sm.1;
    let x = csum - 1.0 + (frac1 + frac2);
    h += x / (2.0 * h);
    h / scale
}

/// weapon._hash: FNV-1a over 32-bit words.
pub fn fnv(xs: &[i64]) -> u32 {
    let mut h: u64 = 2166136261;
    for &x in xs {
        h = ((h ^ (x as u64 & 0xFFFF_FFFF)) * 16777619) & 0xFFFF_FFFF;
    }
    h as u32
}

/// Python `#rrggbb` -> rgb.
pub fn hex_rgb(h: &str) -> Rgb {
    let b = |i: usize| h.get(i..i + 2).and_then(|x| u8::from_str_radix(x, 16).ok()).unwrap_or(0);
    [b(1), b(3), b(5)]
}

// ---------------------------------------------------------------- colorsys

pub fn rgb_to_hsv(r: f64, g: f64, b: f64) -> (f64, f64, f64) {
    let maxc = r.max(g).max(b);
    let minc = r.min(g).min(b);
    let rangec = maxc - minc;
    let v = maxc;
    if minc == maxc {
        return (0.0, 0.0, v);
    }
    let s = rangec / maxc;
    let rc = (maxc - r) / rangec;
    let gc = (maxc - g) / rangec;
    let bc = (maxc - b) / rangec;
    let h = if r == maxc { bc - gc } else if g == maxc { 2.0 + rc - bc } else { 4.0 + gc - rc };
    (pymod(h / 6.0, 1.0), s, v)
}

pub fn hsv_to_rgb(h: f64, s: f64, v: f64) -> (f64, f64, f64) {
    if s == 0.0 {
        return (v, v, v);
    }
    let i = (h * 6.0) as i64; // int() truncates
    let f = (h * 6.0) - i as f64;
    let p = v * (1.0 - s);
    let q = v * (1.0 - s * f);
    let t = v * (1.0 - s * (1.0 - f));
    match pyimod(i, 6) {
        0 => (v, t, p),
        1 => (q, v, p),
        2 => (p, v, t),
        3 => (p, q, v),
        4 => (t, p, v),
        _ => (v, p, q),
    }
}

const ONE_THIRD: f64 = 1.0 / 3.0;
const ONE_SIXTH: f64 = 1.0 / 6.0;
const TWO_THIRD: f64 = 2.0 / 3.0;

pub fn rgb_to_hls(r: f64, g: f64, b: f64) -> (f64, f64, f64) {
    let maxc = r.max(g).max(b);
    let minc = r.min(g).min(b);
    let sumc = maxc + minc;
    let rangec = maxc - minc;
    let l = sumc / 2.0;
    if minc == maxc {
        return (0.0, l, 0.0);
    }
    let s = if l <= 0.5 { rangec / sumc } else { rangec / (2.0 - maxc - minc) };
    let rc = (maxc - r) / rangec;
    let gc = (maxc - g) / rangec;
    let bc = (maxc - b) / rangec;
    let h = if r == maxc { bc - gc } else if g == maxc { 2.0 + rc - bc } else { 4.0 + gc - rc };
    (pymod(h / 6.0, 1.0), l, s)
}

pub fn hls_to_rgb(h: f64, l: f64, s: f64) -> (f64, f64, f64) {
    if s == 0.0 {
        return (l, l, l);
    }
    let m2 = if l <= 0.5 { l * (1.0 + s) } else { l + s - (l * s) };
    let m1 = 2.0 * l - m2;
    (hls_v(m1, m2, h + ONE_THIRD), hls_v(m1, m2, h), hls_v(m1, m2, h - ONE_THIRD))
}

fn hls_v(m1: f64, m2: f64, hue: f64) -> f64 {
    let hue = pymod(hue, 1.0);
    if hue < ONE_SIXTH {
        return m1 + (m2 - m1) * hue * 6.0;
    }
    if hue < 0.5 {
        return m2;
    }
    if hue < TWO_THIRD {
        return m1 + (m2 - m1) * (TWO_THIRD - hue) * 6.0;
    }
    m1
}

// ---------------------------------------------------------------- frames

/// size x size RGBA frame (row-major), a Python `[[(r, g, b, a)] * size for _ in range(size)]`.
#[derive(Clone, Debug, PartialEq)]
pub struct Grid {
    pub w: usize,
    pub h: usize,
    pub px: Vec<Px>,
}

impl Grid {
    pub fn new(w: usize, h: usize) -> Self {
        Grid { w, h, px: vec![[0; 4]; w * h] }
    }
    pub fn from_frame(size: usize, px: Vec<Px>) -> Self {
        Grid { w: size, h: size, px }
    }
    #[inline]
    pub fn get(&self, x: usize, y: usize) -> Px {
        self.px[y * self.w + x]
    }
    #[inline]
    pub fn set(&mut self, x: usize, y: usize, c: Px) {
        self.px[y * self.w + x] = c;
    }
    #[inline]
    pub fn inside(&self, x: i32, y: i32) -> bool {
        x >= 0 && y >= 0 && (x as usize) < self.w && (y as usize) < self.h
    }
    /// lpc.over of a same-sized grid.
    pub fn over(&mut self, src: &Grid) {
        crate::lpc::over(&mut self.px, &src.px);
    }
    /// lpc.over of a pixel dict (a grid holding those pixels), out-of-range keys dropped.
    pub fn over_map(&mut self, m: &PixMap) {
        for (&(x, y), c) in m {
            if self.inside(x, y) {
                crate::lpc::over_px(&mut self.px[y as usize * self.w + x as usize], c);
            }
        }
    }
    pub fn to_bytes(&self) -> Vec<u8> {
        self.px.iter().flat_map(|p| p.iter().copied()).collect()
    }
    pub fn save_png(&self, path: &std::path::Path) -> image::ImageResult<()> {
        image::save_buffer(path, &self.to_bytes(), self.w as u32, self.h as u32, image::ColorType::Rgba8)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn basics() {
        assert_eq!(pymod(-1.0, 360.0), 359.0);
        assert_eq!(pyimod(-1, 6), 5);
        assert_eq!(ifloordiv(-3, 2), -2);
        assert_eq!(pyround(2.5), 2);
        assert_eq!(hypot(3.0, 4.0), 5.0);
        assert_eq!(fnv(&[1, 2]), {
            let mut h: u64 = 2166136261;
            for x in [1u64, 2] { h = ((h ^ x) * 16777619) & 0xFFFF_FFFF; }
            h as u32
        });
    }
}

// ---------------------------------------------------------------- CPython hash + set iteration order

/// hash(int) (CPython: mod 2**61 - 1, -1 -> -2).
pub fn pyhash_int(v: i64) -> i64 {
    const M: i128 = (1i128 << 61) - 1;
    let a = (v as i128).abs() % M;
    let h = if v < 0 { -a } else { a } as i64;
    if h == -1 { -2 } else { h }
}

/// hash(float) (CPython _Py_HashDouble; integral floats hash as ints).
pub fn pyhash_float(v: f64) -> i64 {
    if v.is_nan() {
        return 0; // ponytail: CPython hashes NaN by identity; never used as a key here
    }
    if v.is_infinite() {
        return if v > 0.0 { 314159 } else { -314159 };
    }
    const BITS: i32 = 61;
    const M: u64 = (1u64 << 61) - 1;
    let (mut m, mut e) = frexp(v);
    let mut sign = 1i64;
    if m < 0.0 {
        sign = -1;
        m = -m;
    }
    let mut x: u64 = 0;
    while m != 0.0 {
        x = ((x << 28) & M) | x >> (BITS - 28);
        m *= 268435456.0;
        e -= 28;
        let y = m as u64;
        m -= y as f64;
        x += y;
        if x >= M {
            x -= M;
        }
    }
    let e = if e >= 0 { e % BITS } else { BITS - 1 - ((-1 - e) % BITS) };
    x = ((x << e) & M) | x >> (BITS - e);
    let h = x as i64 * sign;
    if h == -1 { -2 } else { h }
}

/// frexp: v = m * 2^e, 0.5 <= |m| < 1.
pub fn frexp(v: f64) -> (f64, i32) {
    if v == 0.0 || v.is_nan() || v.is_infinite() {
        return (v, 0);
    }
    let bits = v.to_bits();
    let exp = ((bits >> 52) & 0x7ff) as i32;
    if exp == 0 {
        let (m, e) = frexp(v * 2f64.powi(64));
        return (m, e - 64);
    }
    let m = f64::from_bits((bits & !(0x7ffu64 << 52)) | (1022u64 << 52));
    (m, exp - 1022)
}

/// hash(tuple) from its items' hashes (CPython 3.8+ xxHash scheme).
pub fn pyhash_tuple(items: &[i64]) -> i64 {
    const P1: u64 = 11400714785074694791;
    const P2: u64 = 14029467366897019727;
    const P5: u64 = 2870177450012600261;
    let mut acc = P5;
    for &h in items {
        acc = acc.wrapping_add((h as u64).wrapping_mul(P2));
        acc = acc.rotate_left(31);
        acc = acc.wrapping_mul(P1);
    }
    acc = acc.wrapping_add((items.len() as u64) ^ (P5 ^ 3527539));
    if acc == u64::MAX { 1546275796 } else { acc as i64 }
}

/// hash of a tuple of small ints, e.g. an (r, g, b) colour or an (x, y) point.
pub fn pyhash_ints(xs: &[i64]) -> i64 {
    let hs: Vec<i64> = xs.iter().map(|&x| pyhash_int(x)).collect();
    pyhash_tuple(&hs)
}

/// Iteration order of a CPython set built by adding `items` one by one (set comprehension / set(list)): the
/// distinct items in hash-table slot order. Needed wherever Python sorts a set with ties or iterates it in order.
pub fn py_set_order<T: Clone + PartialEq>(items: &[T], hash: impl Fn(&T) -> i64) -> Vec<T> {
    const LP: usize = 9;
    let mut table: Vec<Option<(i64, T)>> = vec![None; 8];
    let (mut fill, mut used) = (0usize, 0usize);
    fn insert_clean<T>(table: &mut [Option<(i64, T)>], h: i64, k: T) {
        let mask = table.len() - 1;
        let mut perturb = h as u64;
        let mut i = (h as u64 as usize) & mask;
        loop {
            if table[i].is_none() {
                table[i] = Some((h, k));
                return;
            }
            if i + LP <= mask {
                for j in 1..=LP {
                    if table[i + j].is_none() {
                        table[i + j] = Some((h, k));
                        return;
                    }
                }
            }
            perturb >>= 5;
            i = (i.wrapping_mul(5).wrapping_add(1).wrapping_add(perturb as usize)) & mask;
        }
    }
    for it in items {
        let h = hash(it);
        let mask = table.len() - 1;
        let mut perturb = h as u64;
        let mut i = (h as u64 as usize) & mask;
        let mut found = false;
        let slot = 'outer: loop {
            let probes = if i + LP <= mask { LP } else { 0 };
            for j in 0..=probes {
                match &table[i + j] {
                    None => break 'outer i + j,
                    Some((eh, ek)) if *eh == h && ek == it => {
                        found = true;
                        break 'outer i + j;
                    }
                    _ => {}
                }
            }
            perturb >>= 5;
            i = (i.wrapping_mul(5).wrapping_add(1).wrapping_add(perturb as usize)) & mask;
        };
        if found {
            continue;
        }
        table[slot] = Some((h, it.clone()));
        fill += 1;
        used += 1;
        if fill * 5 >= mask * 3 {
            let minused = if used > 50000 { used * 2 } else { used * 4 };
            let mut newsize = 8;
            while newsize <= minused {
                newsize <<= 1;
            }
            let old = std::mem::replace(&mut table, vec![None; newsize]);
            for (eh, ek) in old.into_iter().flatten() {
                insert_clean(&mut table, eh, ek);
            }
            fill = used;
        }
    }
    table.into_iter().flatten().map(|(_, k)| k).collect()
}
