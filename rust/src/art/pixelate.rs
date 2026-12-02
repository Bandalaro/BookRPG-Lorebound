//! Player assets: any image -> house-style pixel art (docs/features/player-assets.md, "Conversion").
//! Twin of python/rpgtui/art/pixelate.py — the integer pipeline must give byte-identical Asset JSON on the PNG vectors
//! (python/rpgtui/data/pixelate_vectors.json). Pre-shrink of large images (> PRE_MAX) is an integer box here and
//! Pillow BOX in Python, and lossy decoders differ: the STORED asset is the truth, both apps only draw stored assets.
//!
//!   decode(bytes) | from_path | from_url | from_clipboard -> Picture;  convert(&Picture, target) -> Asset
//!   pick_file() -> native Windows Open-file dialog (comdlg32), blocking.
#![allow(dead_code)] // Phase 2 (UI) wires these in

use serde::{Deserialize, Serialize};
use std::collections::{BTreeMap, HashMap};
use std::io::{Cursor, Read};
use std::sync::OnceLock;

pub const ALPHA_CUT: u8 = 128;
pub const BG_TOL: i64 = 18000;
pub const BG_COLOURS: usize = 32;
pub const PRE_MAX: u32 = 512;
pub const MAX_BYTES: usize = 10 * 1024 * 1024;
pub const MAX_PIXELS: u64 = 40_000_000;
pub const URL_TIMEOUT_S: u64 = 20;
pub const IMAGE_EXTS: [&str; 5] = [".png", ".jpg", ".jpeg", ".webp", ".gif"];
pub const OUT: usize = 0; // "#1a1220", darkest art colour: outline + backdrop flatten key

#[derive(Serialize, Deserialize, Clone, Debug, PartialEq)]
pub struct Asset {
    pub w: u32,
    pub h: u32,
    pub kind: String,
    pub palette: Vec<String>,
    pub rows: Vec<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub alt: Option<Box<Asset>>,
}

#[derive(Clone, Debug)]
pub struct Picture {
    pub w: u32,
    pub h: u32,
    pub rgba: Vec<u8>,
}

type Rgb = [u8; 3];

/// The fixed art palette: loaderart corner-art palette + bagart inventory ramps (56 colours).
pub fn art() -> &'static [Rgb] {
    static A: OnceLock<Vec<Rgb>> = OnceLock::new();
    A.get_or_init(|| {
        crate::art::loaderart::PAL.iter().chain(crate::items::bagart::XPAL.iter()).map(|(_, h)| parse_hex(h)).collect()
    })
}

fn parse_hex(h: &str) -> Rgb {
    let v = u32::from_str_radix(&h[1..7], 16).unwrap();
    [(v >> 16) as u8, (v >> 8) as u8, v as u8]
}

/// target -> (w, h)
pub fn target_size(t: &str) -> Option<(u32, u32)> {
    Some(match t {
        "hero" => (128, 128),
        "rig" => (64, 96),
        "item" => (32, 32),
        "icon" => (16, 16),
        "background" => (384, 192),
        "half" => (96, 48),
        _ => return None,
    })
}

fn alt_of(t: &str) -> Option<&'static str> {
    match t {
        "item" => Some("icon"),
        "background" => Some("half"),
        _ => None,
    }
}

// ------------------------------------------------------------------------------------------- decode / inputs
fn pre_size(w: u32, h: u32) -> (u32, u32) {
    let m = w.max(h) as u64;
    (((w as u64 * PRE_MAX as u64 / m) as u32).max(1), ((h as u64 * PRE_MAX as u64 / m) as u32).max(1))
}

/// Integer alpha-weighted box shrink to fit PRE_MAX (no-op when already small).
pub fn pre_shrink(p: Picture) -> Picture {
    if p.w.max(p.h) <= PRE_MAX {
        return p;
    }
    let (nw, nh) = pre_size(p.w, p.h);
    let (w, h) = (p.w as usize, p.h as usize);
    let (nw_, nh_) = (nw as usize, nh as usize);
    let mut out = Vec::with_capacity(nw_ * nh_ * 4);
    for oy in 0..nh_ {
        let y0 = oy * h / nh_;
        let y1 = (y0 + 1).max((oy + 1) * h / nh_);
        for ox in 0..nw_ {
            let x0 = ox * w / nw_;
            let x1 = (x0 + 1).max((ox + 1) * w / nw_);
            let (mut sa, mut s) = (0u64, [0u64; 3]);
            for y in y0..y1 {
                for x in x0..x1 {
                    let i = (y * w + x) * 4;
                    let a = p.rgba[i + 3] as u64;
                    sa += a;
                    for c in 0..3 {
                        s[c] += p.rgba[i + c] as u64 * a;
                    }
                }
            }
            let n = ((y1 - y0) * (x1 - x0)) as u64;
            for c in s {
                out.push(if sa > 0 { ((c + sa / 2) / sa) as u8 } else { 0 });
            }
            out.push(((sa + n / 2) / n) as u8);
        }
    }
    Picture { w: nw, h: nh, rgba: out }
}

/// Encoded image -> Picture (EXIF orientation applied, RGBA, pre-shrunk).
pub fn decode(data: &[u8]) -> Result<Picture, String> {
    use image::ImageDecoder;
    if data.len() > MAX_BYTES {
        return Err("image over 10 MB".into());
    }
    let bad = |e: &dyn std::fmt::Display| format!("not a readable image ({e})");
    let r = image::ImageReader::new(Cursor::new(data)).with_guessed_format().map_err(|e| bad(&e))?;
    let mut dec = r.into_decoder().map_err(|e| bad(&e))?;
    let (w, h) = dec.dimensions();
    if w as u64 * h as u64 > MAX_PIXELS {
        return Err("image too large".into());
    }
    let o = dec.orientation().unwrap_or(image::metadata::Orientation::NoTransforms);
    let mut img = image::DynamicImage::from_decoder(dec).map_err(|e| bad(&e))?;
    img.apply_orientation(o);
    let rgba = img.to_rgba8();
    Ok(pre_shrink(Picture { w: rgba.width(), h: rgba.height(), rgba: rgba.into_raw() }))
}

pub fn from_path(path: &str) -> Result<Picture, String> {
    let p = std::path::Path::new(path.trim().trim_matches('"'));
    let n = std::fs::metadata(p).map_err(|e| e.to_string())?.len();
    if n > MAX_BYTES as u64 {
        return Err("image over 10 MB".into());
    }
    decode(&std::fs::read(p).map_err(|e| e.to_string())?)
}

/// -> lowercase host; Err unless an http(s) URL with a host.
pub fn check_url(url: &str) -> Result<String, String> {
    let bad = || "only http(s) image links".to_string();
    let u = reqwest::Url::parse(url.trim()).map_err(|_| bad())?;
    if !matches!(u.scheme(), "http" | "https") {
        return Err(bad());
    }
    match u.host_str() {
        Some(h) if !h.is_empty() => Ok(h.to_lowercase()),
        _ => Err(bad()),
    }
}

pub fn content_type_ok(ct: Option<&str>) -> bool {
    ct.unwrap_or("").split(';').next().unwrap_or("").trim().to_lowercase().starts_with("image/")
}

pub fn read_capped(r: impl Read, cap: usize) -> Result<Vec<u8>, String> {
    let mut buf = Vec::new();
    r.take(cap as u64 + 1).read_to_end(&mut buf).map_err(|e| e.to_string())?;
    if buf.len() > cap {
        return Err("image over 10 MB".into());
    }
    Ok(buf)
}

pub fn source_for_url(url: &str) -> Result<String, String> {
    Ok(format!("url:{}", check_url(url)?))
}

fn redirect_ok(url: &reqwest::Url, hops: usize) -> bool {
    hops < 5 && matches!(url.scheme(), "http" | "https")
}

/// Player-initiated download only: http(s), image/* content type, 10 MB cap, 20 s timeout, http(s)-only redirects.
pub fn from_url(url: &str) -> Result<Picture, String> {
    check_url(url)?;
    let client = reqwest::blocking::Client::builder()
        .timeout(std::time::Duration::from_secs(URL_TIMEOUT_S))
        .redirect(reqwest::redirect::Policy::custom(|a| {
            if redirect_ok(a.url(), a.previous().len()) {
                a.follow()
            } else {
                a.error("redirect to a non-http link")
            }
        }))
        .user_agent("Mozilla/5.0 (pixel importer)")
        .build()
        .map_err(|e| e.to_string())?;
    let resp = client.get(url.trim()).send().map_err(|e| e.to_string())?;
    if !resp.status().is_success() {
        return Err(format!("download failed ({})", resp.status()));
    }
    let ct = resp.headers().get(reqwest::header::CONTENT_TYPE).and_then(|v| v.to_str().ok()).map(str::to_string);
    if !content_type_ok(ct.as_deref()) {
        return Err("that link is not an image".into());
    }
    if resp.content_length().is_some_and(|n| n > MAX_BYTES as u64) {
        return Err("image over 10 MB".into());
    }
    decode(&read_capped(resp, MAX_BYTES)?)
}

fn u16_at(b: &[u8], i: usize) -> Option<u32> {
    Some(u16::from_le_bytes(b.get(i..i + 2)?.try_into().ok()?) as u32)
}
fn u32_at(b: &[u8], i: usize) -> Option<u32> {
    Some(u32::from_le_bytes(b.get(i..i + 4)?.try_into().ok()?))
}

/// Windows CF_DIB / CF_DIBV5 bytes (BITMAPINFOHEADER..V5 + pixels; 24/32 bpp, BI_RGB / BI_BITFIELDS) -> RGBA.
pub fn dib_to_rgba(b: &[u8]) -> Result<Picture, String> {
    let bad = || "unsupported clipboard image".to_string();
    let hs = u32_at(b, 0).ok_or_else(bad)? as usize;
    let w = u32_at(b, 4).ok_or_else(bad)? as i32;
    let h = u32_at(b, 8).ok_or_else(bad)? as i32;
    let bpp = u16_at(b, 14).ok_or_else(bad)?;
    let comp = u32_at(b, 16).ok_or_else(bad)?;
    let clr = u32_at(b, 32).ok_or_else(bad)? as usize;
    if hs < 40 || w <= 0 || h == 0 || !(bpp == 24 || bpp == 32) || !matches!(comp, 0 | 3 | 6) {
        return Err(bad());
    }
    let mut masks = [0xff_0000u32, 0xff00, 0xff, 0xff00_0000];
    let mut off = hs;
    if comp != 0 {
        let n = if comp == 6 { 4 } else { 3 };
        let at = if hs >= 52 { 40 } else { off += n * 4; hs };
        for (k, m) in masks.iter_mut().enumerate().take(n) {
            *m = u32_at(b, at + k * 4).ok_or_else(bad)?;
        }
        if comp == 3 {
            masks[3] = if hs >= 56 { u32_at(b, 52).ok_or_else(bad)? } else { 0 };
        }
    }
    off += clr * 4;
    let (w, top_down, h) = (w as usize, h < 0, h.unsigned_abs() as usize);
    if (w as u64) * (h as u64) > MAX_PIXELS {
        return Err("image too large".into());
    }
    let stride = (w * bpp as usize).div_ceil(32) * 4;
    if b.len() < off + stride * h {
        return Err(bad());
    }
    let ch = |v: u32, m: u32| -> u8 {
        if m == 0 {
            return 255;
        }
        let s = m.trailing_zeros();
        (((v & m) >> s) as u64 * 255 / (m >> s) as u64) as u8
    };
    let mut out = Vec::with_capacity(w * h * 4);
    for y in 0..h {
        let row = off + stride * if top_down { y } else { h - 1 - y };
        for x in 0..w {
            if bpp == 24 {
                let i = row + x * 3;
                out.extend_from_slice(&[b[i + 2], b[i + 1], b[i], 255]);
            } else {
                let v = u32_at(b, row + x * 4).ok_or_else(bad)?;
                out.extend_from_slice(&[ch(v, masks[0]), ch(v, masks[1]), ch(v, masks[2]), ch(v, masks[3])]);
            }
        }
    }
    if bpp == 32 && out.chunks(4).all(|p| p[3] == 0) {
        out.chunks_mut(4).for_each(|p| p[3] = 255); // BI_RGB "reserved" byte: no real alpha
    }
    Ok(pre_shrink(Picture { w: w as u32, h: h as u32, rgba: out }))
}

#[cfg(windows)]
mod win {
    use std::ffi::c_void;
    #[link(name = "user32")]
    extern "system" {
        pub fn OpenClipboard(owner: *mut c_void) -> i32;
        pub fn CloseClipboard() -> i32;
        pub fn GetClipboardData(fmt: u32) -> *mut c_void;
        pub fn IsClipboardFormatAvailable(fmt: u32) -> i32;
    }
    #[link(name = "kernel32")]
    extern "system" {
        pub fn GlobalLock(h: *mut c_void) -> *mut c_void;
        pub fn GlobalUnlock(h: *mut c_void) -> i32;
        pub fn GlobalSize(h: *mut c_void) -> usize;
    }
    #[repr(C)]
    pub struct OpenFileNameW {
        pub l_struct_size: u32,
        pub hwnd_owner: *mut c_void,
        pub h_instance: *mut c_void,
        pub lpstr_filter: *const u16,
        pub lpstr_custom_filter: *mut u16,
        pub n_max_cust_filter: u32,
        pub n_filter_index: u32,
        pub lpstr_file: *mut u16,
        pub n_max_file: u32,
        pub lpstr_file_title: *mut u16,
        pub n_max_file_title: u32,
        pub lpstr_initial_dir: *const u16,
        pub lpstr_title: *const u16,
        pub flags: u32,
        pub n_file_offset: u16,
        pub n_file_extension: u16,
        pub lpstr_def_ext: *const u16,
        pub l_cust_data: isize,
        pub lpfn_hook: *mut c_void,
        pub lp_template_name: *const u16,
        pub pv_reserved: *mut c_void,
        pub dw_reserved: u32,
        pub flags_ex: u32,
    }
    #[link(name = "comdlg32")]
    extern "system" {
        pub fn GetOpenFileNameW(ofn: *mut OpenFileNameW) -> i32;
    }
}

/// Clipboard image (CF_DIBV5, else CF_DIB) -> Picture; Ok(None) when the clipboard holds no image.
/// (Copied image FILES (CF_HDROP) are not read here — paste the path instead.)
#[cfg(windows)]
pub fn from_clipboard() -> Result<Option<Picture>, String> {
    unsafe {
        let fmt = [17u32, 8].into_iter().find(|f| win::IsClipboardFormatAvailable(*f) != 0);
        let Some(fmt) = fmt else { return Ok(None) };
        if win::OpenClipboard(std::ptr::null_mut()) == 0 {
            return Err("clipboard busy".into());
        }
        let h = win::GetClipboardData(fmt);
        let mut bytes = Vec::new();
        if !h.is_null() {
            let p = win::GlobalLock(h) as *const u8;
            if !p.is_null() {
                bytes = std::slice::from_raw_parts(p, win::GlobalSize(h)).to_vec();
                win::GlobalUnlock(h);
            }
        }
        win::CloseClipboard();
        if bytes.is_empty() {
            return Ok(None);
        }
        dib_to_rgba(&bytes).map(Some)
    }
}

#[cfg(not(windows))]
pub fn from_clipboard() -> Result<Option<Picture>, String> {
    Ok(None)
}

/// Native Windows Open-file dialog filtered to images. Blocks the calling thread; None if cancelled.
#[cfg(windows)]
pub fn pick_file() -> Option<String> {
    let pat = IMAGE_EXTS.iter().map(|e| format!("*{e}")).collect::<Vec<_>>().join(";");
    let filter: Vec<u16> = format!("Images\0{pat}\0All files\0*.*\0\0").encode_utf16().collect();
    let title: Vec<u16> = "Choose an image\0".encode_utf16().collect();
    let mut file = vec![0u16; 1024];
    let mut o = win::OpenFileNameW {
        l_struct_size: std::mem::size_of::<win::OpenFileNameW>() as u32,
        hwnd_owner: std::ptr::null_mut(),
        h_instance: std::ptr::null_mut(),
        lpstr_filter: filter.as_ptr(),
        lpstr_custom_filter: std::ptr::null_mut(),
        n_max_cust_filter: 0,
        n_filter_index: 1,
        lpstr_file: file.as_mut_ptr(),
        n_max_file: file.len() as u32,
        lpstr_file_title: std::ptr::null_mut(),
        n_max_file_title: 0,
        lpstr_initial_dir: std::ptr::null(),
        lpstr_title: title.as_ptr(),
        flags: 0x0008_0000 | 0x1000 | 0x800 | 0x8, // EXPLORER | FILEMUSTEXIST | PATHMUSTEXIST | NOCHANGEDIR
        n_file_offset: 0,
        n_file_extension: 0,
        lpstr_def_ext: std::ptr::null(),
        l_cust_data: 0,
        lpfn_hook: std::ptr::null_mut(),
        lp_template_name: std::ptr::null(),
        pv_reserved: std::ptr::null_mut(),
        dw_reserved: 0,
        flags_ex: 0,
    };
    if unsafe { win::GetOpenFileNameW(&mut o) } == 0 {
        return None;
    }
    let n = file.iter().position(|&c| c == 0).unwrap_or(file.len());
    (n > 0).then(|| String::from_utf16_lossy(&file[..n]))
}

#[cfg(not(windows))]
pub fn pick_file() -> Option<String> {
    None
}

// ------------------------------------------------------------------------------------------- pure pipeline
/// Redmean-weighted colour distance (squared), integers only.
pub fn dist(p: Rgb, q: Rgb) -> i64 {
    let rm = (p[0] as i64 + q[0] as i64) >> 1;
    let (dr, dg, db) = (p[0] as i64 - q[0] as i64, p[1] as i64 - q[1] as i64, p[2] as i64 - q[2] as i64);
    (((512 + rm) * dr * dr) >> 8) + 4 * dg * dg + (((767 - rm) * db * db) >> 8)
}

pub fn nearest(c: Rgb, pal: &[Rgb]) -> usize {
    let mut bi = 0;
    for i in 1..pal.len() {
        if dist(c, pal[i]) < dist(c, pal[bi]) {
            bi = i;
        }
    }
    bi
}

/// Clear the region joined to the border whose colour is near the dominant border colour.
pub fn remove_bg(w: usize, h: usize, px: &mut [Option<Rgb>]) {
    let border: Vec<usize> = (0..w * h)
        .filter(|&i| (i % w == 0 || i % w == w - 1 || i / w == 0 || i / w == h - 1) && px[i].is_some())
        .collect();
    if border.is_empty() {
        return;
    }
    let mut cnt: BTreeMap<u32, Vec<Rgb>> = BTreeMap::new();
    for &i in &border {
        let p = px[i].unwrap();
        cnt.entry((p[0] as u32 >> 3) << 10 | (p[1] as u32 >> 3) << 5 | p[2] as u32 >> 3).or_default().push(p);
    }
    let m = cnt.values().fold(&Vec::new(), |best, v| if v.len() > best.len() { v } else { best }).clone();
    let n = m.len() as u32;
    let mut key = [0u8; 3];
    for (j, k) in key.iter_mut().enumerate() {
        *k = ((m.iter().map(|c| c[j] as u32).sum::<u32>() + n / 2) / n) as u8;
    }
    let near: Vec<bool> = px.iter().map(|p| p.is_some_and(|p| dist(p, key) <= BG_TOL)).collect();
    let mut stack: Vec<usize> = border.into_iter().filter(|&i| near[i]).collect();
    let mut seen = vec![false; w * h];
    for &i in &stack {
        seen[i] = true;
    }
    while let Some(i) = stack.pop() {
        px[i] = None;
        let (x, y) = (i % w, i / w);
        for (j, ok) in [(i.wrapping_sub(1), x > 0), (i + 1, x < w - 1), (i.wrapping_sub(w), y > 0), (i + w, y < h - 1)] {
            if ok && !seen[j] && near[j] {
                seen[j] = true;
                stack.push(j);
            }
        }
    }
}

/// Integer box filter of region (sx, sy, sw, sh) to ow x oh; a cell is solid when >= half its box is (any, if !half).
#[allow(clippy::too_many_arguments)]
pub fn box_filter(w: usize, px: &[Option<Rgb>], sx: usize, sy: usize, sw: usize, sh: usize, ow: usize, oh: usize, half: bool) -> Vec<Option<Rgb>> {
    let mut out = Vec::with_capacity(ow * oh);
    for oy in 0..oh {
        let y0 = sy + oy * sh / oh;
        let y1 = (y0 + 1).max(sy + (oy + 1) * sh / oh);
        for ox in 0..ow {
            let x0 = sx + ox * sw / ow;
            let x1 = (x0 + 1).max(sx + (ox + 1) * sw / ow);
            let (mut n, mut s) = (0u32, [0u32; 3]);
            for y in y0..y1 {
                for p in px[y * w + x0..y * w + x1].iter().flatten() {
                    n += 1;
                    for c in 0..3 {
                        s[c] += p[c] as u32;
                    }
                }
            }
            let tot = ((y1 - y0) * (x1 - x0)) as u32;
            out.push((n > 0 && (2 * n >= tot || !half)).then(|| s.map(|v| ((v + n / 2) / n) as u8)));
        }
    }
    out
}

/// Largest cw:ch box inside bw x bh (rounded, >= 1).
pub fn fit(cw: usize, ch: usize, bw: usize, bh: usize) -> (usize, usize) {
    if cw * bh >= ch * bw {
        (bw, ((ch * bw + cw / 2) / cw).min(bh).max(1))
    } else {
        (((cw * bh + ch / 2) / ch).min(bw).max(1), bh)
    }
}

/// Deterministic median cut -> sorted unique palette.
pub fn median_cut(cols: &[Rgb], k: usize) -> Vec<Rgb> {
    let mut boxes: Vec<Vec<Rgb>> = vec![cols.to_vec()];
    while boxes.len() < k {
        let (mut best, mut bi, mut bc) = (0u8, usize::MAX, 0usize);
        for (i, b) in boxes.iter().enumerate() {
            if b.len() < 2 {
                continue;
            }
            for c in 0..3 {
                let rng = b.iter().map(|p| p[c]).max().unwrap() - b.iter().map(|p| p[c]).min().unwrap();
                if rng > best {
                    (best, bi, bc) = (rng, i, c);
                }
            }
        }
        if bi == usize::MAX {
            break;
        }
        let mut b = boxes.remove(bi);
        b.sort_by_key(|p| (p[bc], *p));
        let hi = b.split_off(b.len() / 2);
        boxes.insert(bi, hi);
        boxes.insert(bi, b);
    }
    let mut pal: Vec<Rgb> = boxes
        .iter()
        .map(|b| {
            let n = b.len() as u32;
            [0, 1, 2].map(|j| ((b.iter().map(|p| p[j] as u32).sum::<u32>() + n / 2) / n) as u8)
        })
        .collect();
    pal.sort();
    pal.dedup();
    pal
}

fn hex(c: Rgb) -> String {
    format!("#{:02x}{:02x}{:02x}", c[0], c[1], c[2])
}

fn pack(target: &str, tw: usize, th: usize, idx: &[Option<usize>], pal: &[Rgb]) -> Asset {
    let mut used: Vec<usize> = idx.iter().flatten().copied().collect();
    used.sort();
    used.dedup();
    let re: HashMap<usize, usize> = used.iter().enumerate().map(|(n, &u)| (u, n)).collect();
    let rows = (0..th)
        .map(|y| idx[y * tw..(y + 1) * tw].iter().map(|i| i.map_or("..".to_string(), |i| format!("{:02x}", re[&i]))).collect())
        .collect();
    Asset {
        w: tw as u32,
        h: th as u32,
        kind: target.to_string(),
        palette: used.iter().map(|&u| hex(pal[u])).collect(),
        rows,
        alt: None,
    }
}

pub fn convert_one(pic: &Picture, target: &str) -> Result<Asset, String> {
    let (tw, th) = target_size(target).ok_or_else(|| format!("unknown target {target:?}"))?;
    let (tw, th) = (tw as usize, th as usize);
    let (w, h, raw) = (pic.w as usize, pic.h as usize, &pic.rgba);
    if target == "background" || target == "half" {
        let k = art()[OUT];
        let px: Vec<Option<Rgb>> = raw
            .chunks(4)
            .map(|p| {
                let a = p[3] as u32;
                Some([0, 1, 2].map(|c| ((p[c] as u32 * a + k[c] as u32 * (255 - a)) / 255) as u8))
            })
            .collect();
        let (cw, ch) = if w * th > h * tw { ((h * tw / th).max(1), h) } else { (w, (w * th / tw).max(1)) };
        let cols: Vec<Rgb> = box_filter(w, &px, (w - cw) / 2, (h - ch) / 2, cw, ch, tw, th, true).into_iter().flatten().collect();
        let pal = median_cut(&cols, BG_COLOURS);
        let mut memo = HashMap::new();
        let idx: Vec<Option<usize>> = cols.iter().map(|&c| Some(*memo.entry(c).or_insert_with(|| nearest(c, &pal)))).collect();
        return Ok(pack(target, tw, th, &idx, &pal));
    }
    let alpha = raw.chunks(4).any(|p| p[3] < 255);
    let mut px: Vec<Option<Rgb>> = raw.chunks(4).map(|p| (p[3] >= ALPHA_CUT).then_some([p[0], p[1], p[2]])).collect();
    if !alpha {
        remove_bg(w, h, &mut px);
    }
    let solid: Vec<usize> = (0..w * h).filter(|&i| px[i].is_some()).collect();
    if solid.is_empty() {
        return Err("no picture left after removing the background".into());
    }
    let x0 = solid.iter().map(|i| i % w).min().unwrap();
    let x1 = solid.iter().map(|i| i % w).max().unwrap() + 1;
    let (y0, y1) = (solid[0] / w, solid[solid.len() - 1] / w + 1);
    let (ow, oh) = fit(x1 - x0, y1 - y0, tw - 2, th - 2);
    let mut cells = box_filter(w, &px, x0, y0, x1 - x0, y1 - y0, ow, oh, true);
    if cells.iter().all(Option::is_none) {
        cells = box_filter(w, &px, x0, y0, x1 - x0, y1 - y0, ow, oh, false);
    }
    let ox = 1 + (tw - 2 - ow) / 2;
    let oy = if target == "hero" || target == "rig" { th - 1 - oh } else { 1 + (th - 2 - oh) / 2 };
    // -1 = outline mark, -2 = empty
    let mut idx = vec![-2i32; tw * th];
    let mut memo = HashMap::new();
    for (j, c) in cells.iter().enumerate() {
        if let Some(c) = *c {
            idx[(oy + j / ow) * tw + ox + j % ow] = *memo.entry(c).or_insert_with(|| nearest(c, art())) as i32;
        }
    }
    for i in 0..tw * th {
        if idx[i] == -2 {
            let (x, y) = (i % tw, i / tw);
            let nb = [(i.wrapping_sub(1), x > 0), (i + 1, x < tw - 1), (i.wrapping_sub(tw), y > 0), (i + tw, y < th - 1)];
            if nb.iter().any(|&(j, ok)| ok && idx[j] >= 0) {
                idx[i] = -1;
            }
        }
    }
    let idx: Vec<Option<usize>> = idx.iter().map(|&i| if i == -1 { Some(OUT) } else { (i >= 0).then_some(i as usize) }).collect();
    Ok(pack(target, tw, th, &idx, art()))
}

/// Picture -> Asset; item also carries its 8x8 icon, background its 96x48 half, as `alt`.
pub fn convert(pic: &Picture, target: &str) -> Result<Asset, String> {
    let mut a = convert_one(pic, target)?;
    if let Some(t) = alt_of(target) {
        a.alt = Some(Box::new(convert_one(pic, t)?));
    }
    Ok(a)
}

/// Canonical JSON (same bytes as python pixelate.dumps).
pub fn dumps(a: &Asset) -> String {
    serde_json::to_string(a).unwrap()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn fixture(f: &str) -> Vec<u8> {
        std::fs::read(format!("{}/../python/rpgtui/data/pixelate_fixtures/{f}", env!("CARGO_MANIFEST_DIR"))).unwrap()
    }

    #[test]
    fn pixelate_matches_python_vectors() {
        let v: serde_json::Value =
            serde_json::from_str(include_str!("../../../python/rpgtui/data/pixelate_vectors.json")).unwrap();
        let cases = v["cases"].as_array().unwrap();
        assert_eq!(cases.len(), 13);
        for cs in cases {
            let (f, t) = (cs["file"].as_str().unwrap(), cs["target"].as_str().unwrap());
            let got = convert(&decode(&fixture(f)).unwrap(), t).unwrap();
            let want: Asset = serde_json::from_value(cs["asset"].clone()).unwrap();
            assert_eq!(got, want, "{f} {t}");
            use sha2::Digest;
            let sha = hex::encode(sha2::Sha256::digest(dumps(&got).as_bytes()));
            assert_eq!(sha, cs["sha256"].as_str().unwrap(), "{f} {t}: canonical JSON bytes");
        }
    }

    #[test]
    fn pixelate_palette_and_math() {
        assert_eq!(art().len(), 56);
        assert_eq!((0..56).min_by_key(|&i| art()[i].iter().map(|&c| c as u32).sum::<u32>()), Some(OUT));
        assert_eq!(nearest([26, 18, 32], art()), OUT);
        assert!(dist([0, 0, 0], [255, 255, 255]) > dist([0, 0, 0], [9, 9, 9]));
        assert_eq!(fit(40, 60, 62, 62), (41, 62));
        assert_eq!(fit(60, 40, 14, 14), (14, 9));
        assert_eq!(fit(1, 1000, 30, 46), (1, 46));
        let cols: Vec<Rgb> = (0..500u32).map(|i| [(i * 7 % 256) as u8, (i * 13 % 256) as u8, (i * 29 % 256) as u8]).collect();
        let mut rev = cols.clone();
        rev.reverse();
        assert_eq!(median_cut(&cols, 32), median_cut(&rev, 32));
        assert_eq!(median_cut(&cols, 32).len(), 32);
        assert_eq!(median_cut(&[[5, 5, 5]; 10], 32), vec![[5, 5, 5]]);
    }

    #[test]
    fn pixelate_bg_removal() {
        let wh = Some([255u8, 255, 255]);
        let mut px = vec![wh; 36];
        for i in [14, 15, 20, 21] {
            px[i] = Some([200, 0, 0]);
        }
        remove_bg(6, 6, &mut px);
        assert_eq!((0..36).filter(|&i| px[i].is_some()).collect::<Vec<_>>(), vec![14, 15, 20, 21]);
        let mut ring = vec![wh; 49];
        for y in 1..6 {
            for x in 1..6 {
                if x == 1 || x == 5 || y == 1 || y == 5 {
                    ring[y * 7 + x] = Some([0, 0, 200]);
                }
            }
        }
        remove_bg(7, 7, &mut ring);
        assert_eq!(ring[24], wh);
        assert_eq!(ring[0], None);
    }

    #[test]
    fn pixelate_outline_wraps_art() {
        let v: serde_json::Value =
            serde_json::from_str(include_str!("../../../python/rpgtui/data/pixelate_vectors.json")).unwrap();
        for cs in v["cases"].as_array().unwrap() {
            let a: Asset = serde_json::from_value(cs["asset"].clone()).unwrap();
            if a.kind == "background" {
                continue;
            }
            let o = a.palette.iter().position(|p| p == "#1a1220").unwrap();
            let g: Vec<Vec<Option<usize>>> = a
                .rows
                .iter()
                .map(|r| (0..r.len()).step_by(2).map(|i| usize::from_str_radix(&r[i..i + 2], 16).ok()).collect())
                .collect();
            let (w, h) = (a.w as i32, a.h as i32);
            for y in 0..h {
                for x in 0..w {
                    if g[y as usize][x as usize].is_some_and(|c| c != o) {
                        for (dx, dy) in [(1, 0), (-1, 0), (0, 1), (0, -1)] {
                            let (nx, ny) = (x + dx, y + dy);
                            assert!(nx >= 0 && ny >= 0 && nx < w && ny < h && g[ny as usize][nx as usize].is_some());
                        }
                    }
                }
            }
        }
    }

    #[test]
    fn pixelate_lossy_decode_smoke() {
        for f in ["figure.jpg", "figure.webp", "figure.gif"] {
            let p = decode(&fixture(f)).unwrap();
            assert_eq!((p.w, p.h), (40, 60), "{f}");
            assert_eq!(convert(&p, "rig").unwrap().h, 96);
        }
        assert!(decode(b"not an image").is_err());
        let big = Picture { w: 1030, h: 20, rgba: vec![200; 1030 * 20 * 4] };
        let s = pre_shrink(big);
        assert_eq!((s.w, s.h), (512, 9));
        assert!(s.rgba.iter().all(|&c| c == 200));
    }

    #[test]
    fn pixelate_dib_parsing() {
        // 2x2 bottom-up 24 bpp: rows padded to 8 bytes
        let mut d = vec![0u8; 40];
        d[0] = 40;
        d[4] = 2;
        d[8] = 2;
        d[12] = 1;
        d[14] = 24;
        d.extend_from_slice(&[0, 0, 255, 0, 255, 0, 0, 0]); // bottom row: red, green
        d.extend_from_slice(&[255, 0, 0, 255, 255, 255, 0, 0]); // top row: blue, white
        let p = dib_to_rgba(&d).unwrap();
        assert_eq!((p.w, p.h), (2, 2));
        assert_eq!(p.rgba, vec![0, 0, 255, 255, 255, 255, 255, 255, 255, 0, 0, 255, 0, 255, 0, 255]);
        // 1x2 top-down 32 bpp BI_BITFIELDS (masks after a 40-byte header), real alpha
        let mut d = vec![0u8; 40];
        d[0] = 40;
        d[4] = 1;
        d[8..12].copy_from_slice(&(-2i32).to_le_bytes());
        d[14] = 32;
        d[16] = 3;
        for m in [0x00ff_0000u32, 0xff00, 0xff] {
            d.extend_from_slice(&m.to_le_bytes());
        }
        d.extend_from_slice(&[10, 20, 30, 128, 1, 2, 3, 255]);
        let p = dib_to_rgba(&d).unwrap();
        assert_eq!(p.rgba, vec![30, 20, 10, 255, 3, 2, 1, 255]); // BI_BITFIELDS w/o alpha mask -> opaque
        // 32 bpp BI_RGB with all-zero reserved byte -> opaque
        let mut d = vec![0u8; 40];
        d[0] = 40;
        d[4] = 1;
        d[8] = 1;
        d[14] = 32;
        d.extend_from_slice(&[10, 20, 30, 0]);
        assert_eq!(dib_to_rgba(&d).unwrap().rgba, vec![30, 20, 10, 255]);
        // V5 header (124) with alpha mask inside the header
        let mut d = vec![0u8; 124];
        d[0] = 124;
        d[4] = 1;
        d[8] = 1;
        d[14] = 32;
        d[16] = 3;
        for (k, m) in [0x00ff_0000u32, 0xff00, 0xff, 0xff00_0000].iter().enumerate() {
            d[40 + k * 4..44 + k * 4].copy_from_slice(&m.to_le_bytes());
        }
        d.extend_from_slice(&[10, 20, 30, 77]);
        assert_eq!(dib_to_rgba(&d).unwrap().rgba, vec![30, 20, 10, 77]);
        assert!(dib_to_rgba(&[0u8; 10]).is_err());
        let mut short = vec![0u8; 40];
        short[0] = 40;
        short[4] = 4;
        short[8] = 4;
        short[14] = 24;
        assert!(dib_to_rgba(&short).is_err());
    }

    #[test]
    fn pixelate_url_guards() {
        assert_eq!(check_url("https://Example.com/a.png").unwrap(), "example.com");
        assert_eq!(source_for_url("http://x.org/i").unwrap(), "url:x.org");
        for bad in ["file:///c:/x.png", "ftp://h/x.png", "data:image/png;base64,AA", "javascript:alert(1)", "http://"] {
            assert!(check_url(bad).is_err(), "{bad}");
        }
        assert!(content_type_ok(Some("image/png; charset=x")) && content_type_ok(Some("IMAGE/JPEG")));
        assert!(!content_type_ok(Some("text/html")) && !content_type_ok(None));
        assert_eq!(read_capped(&[7u8; 100][..], 100).unwrap().len(), 100);
        assert!(read_capped(&[7u8; 101][..], 100).is_err());
        let u = |s: &str| reqwest::Url::parse(s).unwrap();
        assert!(redirect_ok(&u("https://cdn.x/a.png"), 0));
        assert!(!redirect_ok(&u("file:///etc/passwd"), 0));
        assert!(!redirect_ok(&u("https://cdn.x/a.png"), 5));
    }
}
