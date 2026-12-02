//! Pixel-art upscalers for the "Pixel detail" setting — twin of python/rpgtui/art/pixelup.py (docs/features/lpc-art.md,
//! "HD pixel pass"). Pure functions on grids; a pixel is only ever compared for equality, so both apps agree byte for byte.
//! DETAIL is the live setting (config `pixel_detail`, env RPGTUI_PIXEL_DETAIL); only the Sixel / HD band uses it.
use std::sync::atomic::{AtomicUsize, Ordering};

// Default = whole-number nearest neighbour (never smoothed, test-issues round 1); EPX only with "smooth2" / "smooth4".
use std::sync::atomic::AtomicBool;

pub const CHOICES: [(&str, &str); 5] = [("Native (1x)", "native"), ("HD 2x (crisp)", "hd2"), ("HD 4x (crisp)", "hd4"),
    ("Smooth 2x (Scale2x)", "smooth2"), ("Smooth 4x (Scale4x)", "smooth4")];
static DETAIL: AtomicUsize = AtomicUsize::new(1);
static SMOOTH: AtomicBool = AtomicBool::new(false);

pub fn factor(setting: &str) -> usize {
    match setting.trim().to_lowercase().as_str() { "hd2" | "smooth2" => 2, "hd4" | "smooth4" => 4, _ => 1 }
}

pub fn smooth(setting: &str) -> bool { setting.trim().to_lowercase().starts_with("smooth") }

/// The CHOICES index a config setting shows as (blank / unknown = native).
pub fn choice(setting: &str) -> usize {
    let s = setting.trim().to_lowercase();
    CHOICES.iter().position(|(_, v)| *v == s).unwrap_or(0)
}

pub fn setup(setting: &str) {
    DETAIL.store(factor(setting), Ordering::Relaxed);
    SMOOTH.store(smooth(setting), Ordering::Relaxed);
}
pub fn detail() -> usize { DETAIL.load(Ordering::Relaxed) }
#[cfg(test)]
pub fn set_detail(d: usize) { DETAIL.store(d, Ordering::Relaxed); }

/// Each pixel -> a d x d block of itself (whole-number nearest neighbour).
pub fn nearest<T: Copy>(g: &[Vec<T>], d: usize) -> Vec<Vec<T>> {
    g.iter().flat_map(|r| {
        let row: Vec<T> = r.iter().flat_map(|p| std::iter::repeat(*p).take(d)).collect();
        std::iter::repeat(row).take(d)
    }).collect()
}

/// EPX: each pixel P -> 2x2. With A up, B right, C left, D down (an edge repeats P):
/// top-left = A if C==A, C!=D, A!=B; top-right = B if A==B, A!=C, B!=D;
/// bottom-left = C if D==C, D!=B, C!=A; bottom-right = D if B==D, B!=A, D!=C; else P.
pub fn scale2x<T: PartialEq + Copy>(g: &[Vec<T>]) -> Vec<Vec<T>> {
    let h = g.len();
    let mut out = Vec::with_capacity(2 * h);
    for y in 0..h {
        let (row, up, dn) = (&g[y], &g[y.saturating_sub(1)], &g[if y + 1 < h { y + 1 } else { y }]);
        let w = row.len();
        let (mut r0, mut r1) = (Vec::with_capacity(2 * w), Vec::with_capacity(2 * w));
        for x in 0..w {
            let (p, a, d) = (row[x], up[x], dn[x]);
            let c = if x > 0 { row[x - 1] } else { p };
            let b = if x + 1 < w { row[x + 1] } else { p };
            r0.push(if c == a && c != d && a != b { a } else { p });
            r0.push(if a == b && a != c && b != d { b } else { p });
            r1.push(if d == c && d != b && c != a { c } else { p });
            r1.push(if b == d && b != a && d != c { d } else { p });
        }
        out.push(r0);
        out.push(r1);
    }
    out
}

pub fn epx<T: PartialEq + Copy>(g: &[Vec<T>], d: usize) -> Vec<Vec<T>> {
    match d { 4 => scale2x(&scale2x(g)), 2 => scale2x(g), _ => g.to_vec() }
}

pub fn upscale<T: PartialEq + Copy>(g: &[Vec<T>], d: usize) -> Vec<Vec<T>> {
    if SMOOTH.load(Ordering::Relaxed) { epx(g, d) } else if d > 1 { nearest(g, d) } else { g.to_vec() }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::Value;
    use sha2::{Digest, Sha256};

    #[test]
    fn pixelup_vectors_match_python() {
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/pixelup_vectors.json")).unwrap();
        let rows = |x: &Value| -> Vec<String> { x.as_array().unwrap().iter().map(|r| r.as_str().unwrap().to_string()).collect() };
        for c in v["cases"].as_array().unwrap() {
            let g: Vec<Vec<Option<char>>> = rows(&c["in"]).iter().map(|r| r.chars().map(|ch| (ch != '.').then_some(ch)).collect()).collect();
            for (d, key) in [(2, "x2"), (4, "x4")] {
                let got: Vec<String> = epx(&g, d).iter().map(|r| r.iter().map(|p| p.unwrap_or('.')).collect()).collect();
                assert_eq!(got, rows(&c[key]), "{} x{d}", c["note"]);
            }
        }
        assert_eq!((factor("hd2"), factor("HD4"), factor(""), factor("native"), factor("x"), factor("smooth4")), (2, 4, 1, 1, 1, 4));
        assert_eq!(nearest(&[vec![Some('a'), None]], 2), vec![vec![Some('a'), Some('a'), None, None]; 2]);
        assert_eq!((smooth("hd2"), smooth("Smooth2"), choice(""), choice("hd4"), choice("x")), (false, true, 0, 2, 0));
        if crate::art::lpc::available() {
            let spec: crate::art::lpc::Spec = serde_json::from_str(r#"{"body_type": "male", "parts": [{"item": "body", "color": "light"}, {"item": "heads_human_male"},
                {"item": "feet_shoes_basic", "color": "black"}, {"item": "legs_pants", "color": "brown"},
                {"item": "torso_clothes_longsleeve", "color": "blue"}, {"item": "hair_bob", "color": "blonde"},
                {"item": "weapon_sword_arming", "variant": "iron"}]}"#).unwrap();
            let px = crate::art::lpc::frame(&spec, "walk", "down", 0);
            let g: Vec<Vec<[u8; 4]>> = px.chunks(64).map(|r| r.to_vec()).collect();
            for d in [2, 4] {
                let up = epx(&g, d);
                assert!(up.len() == 64 * d && up[0].len() == 64 * d);
                let bytes: Vec<u8> = up.iter().flatten().flatten().copied().collect();
                let h: String = Sha256::digest(&bytes).iter().map(|b| format!("{b:02x}")).collect();
                assert_eq!(h, v[format!("recipe_A_x{d}_sha256")].as_str().unwrap(), "x{d}");
            }
        }
    }
}
