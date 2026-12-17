//! Pixel effects for the Rust TUI, drawn at run time by the sprite engine (spritegen effect.rs). No asset pack ships.
//! data/fx_tags.json maps each effect name to engine tags (kind, element or colour word, size). Its names are the GM's
//! whole {{fx:name}} vocabulary (available_effects -> the wrapper prompt's {fx_list}) and the ids the code plays
//! (skillview.json, ascend.json, hud::CRIT_FX). A Clip = the engine's frames cut to the box they share, shown as
//! half-block Unicode (▀) with truecolor fg/bg. Pixel art is never shrunk: a small effect grows by a whole number, a big
//! one is cut to the box. Twin: python/rpgtui/ui/fx.py (data/fx_vectors.json: the same frames). Self-check: --selftest
use image::RgbaImage;
use ratatui::style::{Color, Style};
use ratatui::text::{Line, Span};
use serde_json::Value;
use spritegen::effect;
use std::collections::{BTreeMap, HashMap};
use std::sync::{Arc, Mutex, OnceLock};

const ALPHA_CUT: u8 = 128;
const UPPER: &str = "▀";
const LOWER: &str = "▄";
pub const FPS: u32 = 10; // an engine effect is 6-14 frames; spritegen previews them at ~110 ms a frame
const SMALL: (u32, u32) = (32, 18); // px: an effect up to this size is shown doubled (whole-number upscale)
const LAUNCHED: [&str; 4] = ["beam", "arc", "bolt", "arrow"]; // cast from a hand (skilltree); orbs hover where drawn

/// fx_tags.json: name -> engine tags, sorted by name (available_effects).
fn tags() -> &'static BTreeMap<String, Vec<String>> {
    static T: OnceLock<BTreeMap<String, Vec<String>>> = OnceLock::new();
    T.get_or_init(|| {
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/fx_tags.json")).expect("fx_tags.json");
        serde_json::from_value(v["fx"].clone()).expect("fx_tags.json fx")
    })
}

#[derive(Clone)]
pub struct Clip {
    frames: Arc<Vec<RgbaImage>>, // RGBA, one per animation frame, all the same size
    pub fps: u32,
    pub looped: bool, // loops seamlessly (orbs, rain, status marks); else plays once
    pub launch: Option<(i64, i64)>, // px where a LAUNCHED kind leaves the hand (effect::launch); else None
}

/// The GM's fx vocabulary: every table name, sorted.
pub fn available_effects() -> Vec<String> {
    tags().keys().cloned().collect()
}

/// The engine's frames of a tag set (64 px canvas, facing right) + its loop flag.
fn render(tags: &[String]) -> Option<(Vec<RgbaImage>, bool)> {
    let fx = effect::build(tags);
    let frames = (0..fx.frames.max(0))
        .map(|t| {
            let g = effect::frame(&fx, t, 64, "right", None, None);
            RgbaImage::from_raw(g.w as u32, g.h as u32, g.px.concat())
        })
        .collect::<Option<Vec<_>>>()?;
    Some((frames, fx.looped))
}

/// Where a LAUNCHED kind leaves the hand on the 64 px canvas (effect::launch); None for the rest.
fn launch_of(tags: &[String]) -> Option<(f64, f64)> {
    let fx = effect::build(tags);
    if LAUNCHED.contains(&fx.kind.as_str()) { effect::launch(&fx, 64, "right") } else { None }
}

/// (x0, y0, x1, y1) around every pixel any frame shows (alpha > 0, as PIL getbbox); None = nothing shows.
fn shared_box(frames: &[RgbaImage]) -> Option<(u32, u32, u32, u32)> {
    let mut b: Option<(u32, u32, u32, u32)> = None;
    for f in frames {
        for (x, y, _) in f.enumerate_pixels().filter(|(_, _, p)| p.0[3] > 0) {
            b = Some(b.map_or((x, y, x + 1, y + 1), |(x0, y0, x1, y1)| (x0.min(x), y0.min(y), x1.max(x + 1), y1.max(y + 1))));
        }
    }
    b
}

/// One tag set's clip, drawn once and kept, all frames cut to the box they share (the effect never jumps).
fn clip_of(tags: &[String]) -> Option<Clip> {
    static CACHE: OnceLock<Mutex<HashMap<Vec<String>, Option<Clip>>>> = OnceLock::new();
    let cache = CACHE.get_or_init(Default::default);
    if let Some(c) = cache.lock().unwrap().get(tags) {
        return c.clone();
    }
    let clip = render(tags).and_then(|(raw, looped)| {
        let (x0, y0, x1, y1) = shared_box(&raw)?;
        let frames = raw.iter().map(|f| image::imageops::crop_imm(f, x0, y0, x1 - x0, y1 - y0).to_image()).collect();
        let launch = launch_of(tags).map(|(x, y)| (x.floor() as i64 - x0 as i64, y.floor() as i64 - y0 as i64));
        Some(Clip { frames: Arc::new(frames), fps: FPS, looped, launch })
    });
    cache.lock().unwrap().insert(tags.to_vec(), clip.clone());
    clip
}

/// The named effect (an fx_tags.json name; an old "category/name" marker plays its name). None = unknown name or
/// nothing drawn: no effect, never an error.
pub fn load_clip(effect_id: &str) -> Option<Clip> {
    clip_of(tags().get(effect_id.rsplit('/').next().unwrap_or(""))?)
}

impl Clip {
    pub fn frame_count(&self) -> usize {
        self.frames.len()
    }

    pub fn frame_img(&self, i: usize) -> &RgbaImage {
        &self.frames[i % self.frames.len()]
    }

    /// Frame `i` as half-block lines in a box of max_w px x max_rows rows (0 = the frame's own), never shrunk (fit).
    pub fn halfblock(&self, i: usize, max_w: u32, max_rows: u32) -> Vec<Line<'static>> {
        halfblock_image(&fit(self.frame_img(i), max_w, max_rows))
    }
}

/// Never shrinks (python _fit): a small frame (SMALL) is doubled when that fits the box (max_w px x max_rows half-block
/// rows); a frame bigger than the box is cut around its centre.
fn fit(img: &RgbaImage, max_w: u32, max_rows: u32) -> RgbaImage {
    let (w, h) = img.dimensions();
    let (bw, bh) = (if max_w > 0 { max_w } else { w }, if max_rows > 0 { 2 * max_rows } else { h });
    if w <= SMALL.0 && h <= SMALL.1 && 2 * w <= bw && 2 * h <= bh {
        return RgbaImage::from_fn(2 * w, 2 * h, |x, y| *img.get_pixel(x / 2, y / 2));
    }
    image::imageops::crop_imm(img, w.saturating_sub(bw) / 2, h.saturating_sub(bh) / 2, w.min(bw), h.min(bh)).to_image()
}

/// One RGBA image as half-block lines (2 pixel rows per character row).
fn halfblock_image(img: &RgbaImage) -> Vec<Line<'static>> {
    let (w, h) = img.dimensions();
    let mut lines = Vec::new();
    for y in (0..h).step_by(2) {
        let mut spans: Vec<Span<'static>> = Vec::new();
        for x in 0..w {
            let t = img.get_pixel(x, y).0;
            let b = if y + 1 < h { img.get_pixel(x, y + 1).0 } else { [0, 0, 0, 0] };
            let (top, bot) = (t[3] >= ALPHA_CUT, b[3] >= ALPHA_CUT);
            spans.push(if !top && !bot {
                Span::raw(" ")
            } else if top && bot {
                Span::styled(UPPER, Style::default().fg(Color::Rgb(t[0], t[1], t[2])).bg(Color::Rgb(b[0], b[1], b[2])))
            } else if top {
                Span::styled(UPPER, Style::default().fg(Color::Rgb(t[0], t[1], t[2])))
            } else {
                Span::styled(LOWER, Style::default().fg(Color::Rgb(b[0], b[1], b[2])))
            });
        }
        lines.push(Line::from(spans));
    }
    lines
}

/// After "{{": `\s*fx:\s*([a-z0-9][a-z0-9/_-]*)\s*}}`, any case (python _MARKER) -> (the id, bytes used).
fn marker(s: &str) -> Option<(&str, usize)> {
    let a = s.len() - s.trim_start().len();
    if !s[a..].get(..3).is_some_and(|p| p.eq_ignore_ascii_case("fx:")) {
        return None;
    }
    let t = &s[a + 3..];
    let b = t.len() - t.trim_start().len();
    let t = &t[b..];
    let n = t.find(|c: char| !(c.is_ascii_alphanumeric() || "/_-".contains(c))).unwrap_or(t.len());
    if !t.starts_with(|c: char| c.is_ascii_alphanumeric()) {
        return None;
    }
    let rest = &t[n..];
    let c = rest.len() - rest.trim_start().len();
    rest[c..].starts_with("}}").then_some((&t[..n], a + 3 + b + n + c + 2))
}

/// The text without its `{{fx:name}}` markers (3+ newlines left behind made 2, trimmed) + their ids, lower-case.
pub fn parse_markers(text: &str) -> (String, Vec<String>) {
    let (mut ids, mut out, mut rest) = (Vec::new(), String::with_capacity(text.len()), text);
    while let Some(i) = rest.find("{{") {
        out.push_str(&rest[..i]);
        match marker(&rest[i + 2..]) {
            Some((id, used)) => {
                ids.push(id.to_lowercase());
                rest = &rest[i + 2 + used..];
            }
            None => {
                out.push('{');
                rest = &rest[i + 1..];
            }
        }
    }
    out.push_str(rest);
    let (mut clean, mut nl) = (String::with_capacity(out.len()), 0);
    for ch in out.chars() {
        nl = if ch == '\n' { nl + 1 } else { 0 };
        if nl <= 2 {
            clean.push(ch);
        }
    }
    (clean.trim().to_string(), ids)
}

/// Twin of python -m rpgtui.ui.fx (demo): every table name renders; the ids the code plays are table names; markers map
/// to names; unknown names play nothing; never shrunk. (No asset pack: tests::no_asset_pack.)
pub fn selftest() {
    for (name, tg) in tags() {
        assert!(effect::build(tg).ignored.is_empty(), "{name}: {tg:?}"); // every tag is engine vocabulary
        let clip = load_clip(name).unwrap_or_else(|| panic!("{name}: no clip"));
        assert!(clip.frames.iter().any(|f| f.pixels().any(|p| p.0[3] > 0)), "{name}: nothing drawn");
        assert!(clip.frames.iter().all(|f| f.pixels().all(|p| p.0[3] == 0 || p.0[3] == 255)), "{name}: blended alpha");
        let art = clip.halfblock(clip.frame_count() / 2, 64, 32);
        assert!(!art.is_empty() && art.len() <= 32 && art.iter().any(|l| l.spans.iter().any(|s| s.content != " ")), "{name}");
    }
    assert_eq!(available_effects(), tags().keys().cloned().collect::<Vec<_>>());
    // every id the code plays is a table name
    let (sv, asc) = (crate::power::skillview::d(), crate::power::ascend::d());
    let s = |v: &Value| v.as_str().unwrap_or("").to_string();
    let mut used: Vec<String> = sv["rules"].as_array().into_iter().flatten().map(|r| s(&r["fx"])).collect();
    for m in [&sv["element_fx"], &sv["spell_fx"], &asc["fx"]] {
        used.extend(m.as_object().into_iter().flatten().map(|(_, v)| s(v)));
    }
    used.push(crate::ui::hud::CRIT_FX.to_string());
    let bad: Vec<&String> = used.iter().filter(|u| !u.is_empty() && !tags().contains_key(*u)).collect();
    assert!(bad.is_empty(), "played but not in fx_tags.json: {bad:?}");
    // markers -> names; an old "category/name" marker plays its name
    let (clean, ids) = parse_markers("The mage casts. {{fx:frost-nova}} Frost spreads.\n\n\n{{ fx:Holy/Sunburst }}");
    assert!(ids == ["frost-nova", "holy/sunburst"] && !clean.contains("{{") && clean.ends_with("Frost spreads."), "{ids:?} {clean:?}");
    let (a, b) = (load_clip("holy/sunburst").expect("holy/sunburst"), load_clip("sunburst").expect("sunburst"));
    assert!(load_clip("frost-nova").is_some() && Arc::ptr_eq(&a.frames, &b.frames), "one cached clip per name");
    // unknown names: nothing plays, nothing panics
    for bad in ["no-such-effect", "fire/", "x/../fireball/", "orb fire", "FIREBALL"] {
        assert!(load_clip(bad).is_none(), "{bad}");
    }
    // never shrunk: a small frame is doubled, a big one is cut, the rest is shown as drawn
    assert_eq!(fit(&RgbaImage::new(10, 8), 64, 32).dimensions(), (20, 16));
    assert_eq!(fit(&RgbaImage::new(64, 60), 44, 18).dimensions(), (44, 36));
    assert_eq!(fit(&RgbaImage::new(28, 25), 64, 32).dimensions(), (28, 25));
    // beams, arcs and bolts leave the hand at a point inside their frames; orbs and bursts have none
    for name in ["chain-lightning", "water-jet", "ice-lance"] {
        let c = load_clip(name).unwrap();
        let (w, h) = c.frame_img(0).dimensions();
        assert!(c.launch.is_some_and(|(x, y)| (0..w as i64).contains(&x) && (0..h as i64).contains(&y)), "{name}");
    }
    assert!(load_clip("fireball").unwrap().launch.is_none() && load_clip("frost-nova").unwrap().launch.is_none());
    println!("fx ok: {} effects drawn by the engine, markers + unknown names checked", tags().len());
}

#[cfg(test)]
mod tests {
    use super::*;
    use sha2::{Digest, Sha256};

    #[test]
    fn selftest_passes() {
        selftest();
    }

    /// Python == Rust: every effect has the frames python/make_fx_vectors.py recorded from ui/fx.py (count, loop, the
    /// box they share on the 64 px canvas, the launch point, every cropped frame's RGBA bytes).
    #[test]
    fn fx_vectors_match_python() {
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/fx_vectors.json")).unwrap();
        let cases = v["cases"].as_array().unwrap();
        assert_eq!((cases.len(), v["fps"].as_u64()), (tags().len(), Some(FPS as u64)));
        for c in cases {
            let name = c["name"].as_str().unwrap();
            let tg = &tags()[name];
            assert_eq!(serde_json::json!(tg), c["tags"], "{name}: tags");
            let (raw, looped) = render(tg).unwrap();
            assert_eq!((raw.len() as u64, looped), (c["frames"].as_u64().unwrap(), c["loop"].as_bool().unwrap()), "{name}");
            let (x0, y0, x1, y1) = shared_box(&raw).unwrap();
            assert_eq!(serde_json::json!([x0, y0, x1, y1]), c["box"], "{name}: box");
            let clip = load_clip(name).unwrap();
            assert_eq!(serde_json::json!(clip.launch.map(|(x, y)| [x, y])), c["launch"], "{name}: launch");
            let got: Vec<String> = (0..clip.frame_count()).map(|i| hex::encode(Sha256::digest(clip.frame_img(i).as_raw()))[..16].to_string()).collect();
            assert_eq!(serde_json::json!(got), c["digests"], "{name}: frames");
        }
    }

    /// python demo: no code path opens assets.blob (no app source names it in a string).
    #[test]
    fn no_asset_pack() {
        let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("..");
        let mut hits = Vec::new();
        let mut stack = vec![root.join("rust/src"), root.join("gui/rust/src")];
        while let Some(d) = stack.pop() {
            for e in std::fs::read_dir(&d).into_iter().flatten().flatten() {
                let p = e.path();
                if p.is_dir() {
                    stack.push(p);
                } else if p.extension().is_some_and(|x| x == "rs") {
                    let t = std::fs::read_to_string(&p).unwrap_or_default();
                    hits.extend(t.lines().enumerate().filter(|(_, l)| l.contains("assets.blob\"")).map(|(i, _)| format!("{}:{}", p.display(), i + 1)));
                }
            }
        }
        assert!(hits.is_empty(), "{hits:?}");
    }
}
