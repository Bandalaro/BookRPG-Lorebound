//! Pixel-effect rendering for the Rust TUI. Reads the SAME sealed assets.blob as
//! the Python app (PNG sheet + JSON meta per effect), decrypted into memory; dev falls
//! back to the loose assets/fx folder. Renders half-block Unicode for ratatui.
use crate::core::config::exe_dir;
use image::{imageops::FilterType, RgbaImage};
use ratatui::style::{Color, Style};
use ratatui::text::{Line, Span};
use serde_json::Value;
use std::collections::HashMap;
use std::path::PathBuf;
use std::sync::OnceLock;

const ALPHA_CUT: u8 = 128;
const UPPER: &str = "▀";
const LOWER: &str = "▄";

pub struct Clip {
    sheet: RgbaImage,
    fw: u32,
    fh: u32,
    cols: u32,
    count: usize,
    pub fps: u32,
}

/// Where the effect folder lives: env override, next to the exe, or dev fallbacks.
pub fn assets_dir() -> PathBuf {
    if cfg!(debug_assertions) {   // dev override: debug builds only
        if let Ok(p) = std::env::var("RPGTUI_FX_DIR") {
            return PathBuf::from(p);
        }
    }
    let ed = exe_dir();
    for c in [
        ed.join("assets/fx"),
        ed.join("../assets/fx"),
        ed.join("../../../assets/fx"),
        PathBuf::from("../assets/fx"),
    ] {
        if c.is_dir() {
            return c;
        }
    }
    ed.join("assets/fx")
}

/// Where the sealed asset pack lives: next to the exe (installed), or the repo copy (dev).
fn blob_path() -> Option<PathBuf> {
    let ed = exe_dir();
    [ed.join("assets.blob"), ed.join("../../../python/rpgtui/assets.blob"), PathBuf::from("../python/rpgtui/assets.blob")]
        .into_iter()
        .find(|p| p.is_file())
}

/// All fx files as {"cat/name/sheet.png": bytes}, decrypted into memory once. Source: the
/// sealed assets.blob shared with the Python app (JSON {relpath: base64}, shared v2 cipher,
/// ship key; the Rust copy is never machine-bound). Dev fallback: the loose assets/fx folder
/// (also used when RPGTUI_FX_DIR points at one). A tampered blob yields no effects.
fn files() -> &'static HashMap<String, Vec<u8>> {
    static F: OnceLock<HashMap<String, Vec<u8>>> = OnceLock::new();
    F.get_or_init(|| {
        if !cfg!(debug_assertions) || std::env::var_os("RPGTUI_FX_DIR").is_none() {
            if let Some(p) = blob_path() {
                return std::fs::read(p)
                    .ok()
                    .and_then(|b| crate::pack::securepack::open(&b, &crate::pack::securepack::ship_key()))
                    .and_then(|j| serde_json::from_slice::<HashMap<String, String>>(&j).ok())
                    .map(|m| m.into_iter().filter_map(|(k, v)| Some((k, crate::pack::securepack::b64_decode(&v)?))).collect())
                    .unwrap_or_default();
            }
        }
        let root = assets_dir();
        let mut out = HashMap::new();
        let mut stack = vec![root.clone()];
        while let Some(d) = stack.pop() {
            for e in std::fs::read_dir(&d).into_iter().flatten().flatten() {
                let p = e.path();
                if p.is_dir() {
                    stack.push(p);
                } else if let (Ok(rel), Ok(bytes)) = (p.strip_prefix(&root), std::fs::read(&p)) {
                    out.insert(rel.to_string_lossy().replace('\\', "/"), bytes);
                }
            }
        }
        out
    })
}

pub fn available_effects() -> Vec<String> {
    let mut out: Vec<String> = files()
        .keys()
        .filter_map(|k| k.strip_suffix("/sheet.png"))
        .filter(|id| id.matches('/').count() == 1)
        .map(str::to_string)
        .collect();
    out.sort();
    out
}

pub fn load_clip(effect_id: &str) -> Option<Clip> {
    let f = files();
    let sheet = image::load_from_memory(f.get(&format!("{effect_id}/sheet.png"))?).ok()?.to_rgba8();
    let m: Value = serde_json::from_slice(f.get(&format!("{effect_id}/meta.json"))?).ok()?;
    let px = m.get("meta").and_then(|x| x.get("pixelfx")).or_else(|| m.get("pixelfx")).unwrap_or(&m);
    let fs = px.get("frameSize").and_then(|v| v.as_array());
    let fw = px.get("frameWidth").or_else(|| px.get("frame_w")).and_then(|v| v.as_u64())
        .or_else(|| fs.and_then(|a| a.first()).and_then(|v| v.as_u64()))? as u32;
    let fh = px.get("frameHeight").or_else(|| px.get("frame_h")).and_then(|v| v.as_u64())
        .or_else(|| fs.and_then(|a| a.get(1)).and_then(|v| v.as_u64()))? as u32;
    let cols = px.get("columns").or_else(|| px.get("cols")).and_then(|v| v.as_u64())
        .unwrap_or((sheet.width() / fw.max(1)) as u64) as u32;
    let count = px.get("frames").or_else(|| px.get("count")).and_then(|v| v.as_u64())
        .unwrap_or(((sheet.width() / fw.max(1)) * (sheet.height() / fh.max(1))) as u64) as usize;
    let fps = px.get("fps").and_then(|v| v.as_u64()).unwrap_or(12) as u32;
    Some(Clip { sheet, fw, fh, cols: cols.max(1), count: count.max(1), fps: fps.max(1) })
}

impl Clip {
    pub fn frame_count(&self) -> usize {
        self.count
    }

    pub fn frame_img(&self, i: usize) -> RgbaImage {
        let idx = i % self.count;
        let x = (idx as u32 % self.cols) * self.fw;
        let y = (idx as u32 / self.cols) * self.fh;
        image::imageops::crop_imm(&self.sheet, x, y, self.fw, self.fh).to_image()
    }

    /// Render frame `i` as half-block lines, downscaled to fit max_w cols / max_rows.
    pub fn halfblock(&self, i: usize, max_w: u32, max_rows: u32) -> Vec<Line<'static>> {
        halfblock_image(&fit(self.frame_img(i), max_w, max_rows), max_w, max_rows)
    }
}

/// Rasterize an RGBA image to half-block Unicode lines. Caller pre-fits; this does not resize
/// unless the image exceeds the bounds (so already-sized stages pass through untouched).
pub fn halfblock_image(img: &RgbaImage, max_w: u32, max_rows: u32) -> Vec<Line<'static>> {
    let (iw, ih) = img.dimensions();
    let fitted;
    let img: &RgbaImage = if iw > max_w || ih > max_rows * 2 {
        fitted = fit(img.clone(), max_w, max_rows);
        &fitted
    } else {
        img
    };
    let (w, h) = img.dimensions();
    let mut lines = Vec::new();
    let mut y = 0;
    while y < h {
        let mut spans: Vec<Span<'static>> = Vec::new();
        for x in 0..w {
            let t = img.get_pixel(x, y).0;
            let b = if y + 1 < h { img.get_pixel(x, y + 1).0 } else { [0, 0, 0, 0] };
            let (top, bot) = (t[3] >= ALPHA_CUT, b[3] >= ALPHA_CUT);
            if !top && !bot {
                spans.push(Span::raw(" "));
            } else if top && bot {
                spans.push(Span::styled(UPPER, Style::default()
                    .fg(Color::Rgb(t[0], t[1], t[2]))
                    .bg(Color::Rgb(b[0], b[1], b[2]))));
            } else if top {
                spans.push(Span::styled(UPPER, Style::default().fg(Color::Rgb(t[0], t[1], t[2]))));
            } else {
                spans.push(Span::styled(LOWER, Style::default().fg(Color::Rgb(b[0], b[1], b[2]))));
            }
        }
        lines.push(Line::from(spans));
        y += 2;
    }
    lines
}

fn fit(img: RgbaImage, max_w: u32, max_rows: u32) -> RgbaImage {
    let (w, h) = img.dimensions();
    let mut tw = w.min(max_w);
    let mut th = ((h as f32) * (tw as f32 / w as f32)).round() as u32;
    if th > max_rows * 2 {
        th = max_rows * 2;
        tw = ((w as f32) * (th as f32 / h as f32)).round() as u32;
    }
    image::imageops::resize(&img, tw.max(1), th.max(1), FilterType::Nearest)
}

/// Extract `{{fx:id}}` markers; return (text without them, ids).
pub fn parse_markers(text: &str) -> (String, Vec<String>) {
    let mut ids = Vec::new();
    let mut out = String::with_capacity(text.len());
    let mut i = 0;
    while i < text.len() {
        if text[i..].starts_with("{{fx:") {
            if let Some(end) = text[i..].find("}}") {
                let inner = &text[i + 5..i + end];
                let id: String = inner.trim().to_lowercase();
                if !id.is_empty()
                    && id.chars().all(|c| c.is_ascii_alphanumeric() || "/_-".contains(c))
                {
                    ids.push(id);
                    i += end + 2;
                    continue;
                }
            }
        }
        let ch = text[i..].chars().next().unwrap();
        out.push(ch);
        i += ch.len_utf8();
    }
    (out.trim().to_string(), ids)
}

pub fn selftest() {
    let (clean, ids) = parse_markers("Frost spreads. {{fx:ice/freeze}} done.");
    assert_eq!(ids, vec!["ice/freeze".to_string()]);
    assert!(!clean.contains("{{") && clean.contains("done"));
    let effs = available_effects();
    println!("fx: {} effects from {}", effs.len(), blob_path().map_or_else(|| assets_dir().display().to_string(), |p| p.display().to_string()));
    if let Some(first) = effs.first() {
        let clip = load_clip(first).expect("load");
        let mid = clip.frame_count() / 2;
        let lines = clip.halfblock(mid, 40, 16);
        assert!(!lines.is_empty() && lines.len() <= 16, "render rows {}", lines.len());
        println!("fx selftest ok ({}: {} frames, {} rows)", first, clip.frame_count(), lines.len());
    } else {
        println!("fx selftest ok (no assets at runtime dir — ship assets/fx next to exe)");
    }
}
