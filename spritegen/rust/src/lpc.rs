//! Copied from rust/src/art/lpc.rs (the app's twin; keep in step). LPC character composer — twin of python/rpgtui/art/lpc.py (docs/features/lpc-art.md, rules: docs/features/lpc-format.md).
//! Reads the shipped, unencrypted art tree assets/lpc/ (index.json, palettes.json, spritesheets/).
//! frame(spec, row, direction, col) -> 64x64 RGBA (row-major): every layer recoloured (3.4: exact ±1 ramp match,
//! alpha kept), stacked by stable z order (2.2) with the same integer alpha-over as Python, magenta key-out last (2.5).
#![allow(dead_code)]

use serde::Deserialize;
use serde_json::Value;
use std::collections::HashMap;
use std::path::PathBuf;
use std::sync::{Arc, Mutex, OnceLock};

pub const FRAME: usize = 64;
pub const DIRS: [&str; 4] = ["up", "left", "down", "right"];
const ROW_Y: [(&str, usize); 15] = [
    ("spellcast", 0), ("thrust", 256), ("walk", 512), ("slash", 768), ("shoot", 1024), ("hurt", 1280),
    ("climb", 1344), ("idle", 1408), ("jump", 1664), ("sit", 1920), ("emote", 2176), ("run", 2432),
    ("combat_idle", 2688), ("backslash", 2944), ("halfslash", 3200),
];
const ONE_ROW: [&str; 2] = ["hurt", "climb"]; // single-row animations: no directions
pub const MAGENTA: [u8; 3] = [255, 44, 230];
/// lpc-look.md: oversize weapon layers (`anim` in index.json) -> (the standard row they belong to, frame size).
/// Their sheets are <base><variant>.png with 4 direction rows of size x size frames, the 64 px body centred in each.
pub const OVERSIZE: [(&str, &str, usize); 6] = [
    ("walk_128", "walk", 128), ("slash_128", "slash", 128), ("backslash_128", "backslash", 128),
    ("halfslash_128", "halfslash", 128), ("slash_oversize", "slash", 192), ("thrust_oversize", "thrust", 192),
];
fn oversize(anim: &str) -> Option<(&'static str, usize)> {
    OVERSIZE.iter().find(|o| o.0 == anim).map(|o| (o.1, o.2))
}

pub type Rgb = [u8; 3];
pub type Px = [u8; 4];
/// 64x64 RGBA, row-major.
pub type Frame = Vec<Px>;
pub type Pairs = Vec<(Rgb, Rgb)>;

#[derive(Debug, Clone, Default, Deserialize)]
pub struct Sel {
    pub item: String,
    #[serde(default)]
    pub color: Option<String>,
    #[serde(default)]
    pub variant: Option<String>,
    #[serde(default)]
    pub colors: HashMap<String, String>,
}

#[derive(Debug, Clone, Deserialize)]
pub struct Spec {
    #[serde(default = "male")]
    pub body_type: String,
    #[serde(default)]
    pub parts: Vec<Sel>,
}
fn male() -> String {
    "male".into()
}

/// assets/lpc next to the apps: RPGTUI_ART overrides; else <install root>/assets/lpc, or the repo's when run from source.
pub fn art_dir() -> PathBuf {
    if let Ok(p) = std::env::var("RPGTUI_ART") {
        return PathBuf::from(p);
    }
    let ed = std::env::current_exe().ok().and_then(|p| p.parent().map(|d| d.to_path_buf())).unwrap_or_default();
    // install root | rust/<dir> | rust/dist (release build.cmd) | rust/target/<profile>
    let mut cands = vec![ed.join("assets/lpc"), ed.join("../assets/lpc"), ed.join("../../assets/lpc"), ed.join("../../../assets/lpc")];
    cands.push(PathBuf::from(concat!(env!("CARGO_MANIFEST_DIR"), "/../../assets/lpc")));
    cands.iter().find(|c| c.join("index.json").is_file()).cloned().unwrap_or_else(|| cands[1].clone())
}

struct Data {
    by_item: HashMap<String, Value>,
    order: Vec<String>, // items in index.json order (first occurrence), as Python dict iteration
    pal: Value,
}

fn load() -> Option<&'static Data> {
    static D: OnceLock<Option<Data>> = OnceLock::new();
    D.get_or_init(|| {
        let d = art_dir();
        let idx: Value = serde_json::from_str(&std::fs::read_to_string(d.join("index.json")).ok()?).ok()?;
        let pal: Value = serde_json::from_str(&std::fs::read_to_string(d.join("palettes.json")).ok()?).ok()?;
        let (mut by_item, mut order) = (HashMap::new(), vec![]);
        for p in idx["parts"].as_array()? {
            if let Some(i) = p["item"].as_str() {
                if !by_item.contains_key(i) { order.push(i.to_string()); }
                by_item.entry(i.to_string()).or_insert_with(|| p.clone());
            }
        }
        Some(Data { by_item, order, pal })
    })
    .as_ref()
}


/// Every item in index.json order (Python's `for i in P`).
pub fn items() -> &'static [String] {
    load().map(|d| d.order.as_slice()).unwrap_or(&[])
}

pub fn available() -> bool {
    art_dir().join("index.json").is_file()
}

/// The index entry of an item (Null when unknown or the art is missing).
pub fn part(item: &str) -> &'static Value {
    static NULL: Value = Value::Null;
    load().and_then(|d| d.by_item.get(item)).unwrap_or(&NULL)
}

fn s(v: &Value) -> &str {
    v.as_str().unwrap_or("")
}

// ---------------------------------------------------------------- palettes (lpc-format.md 3)

pub fn rgb(h: &str) -> Rgb {
    let h = h.trim_start_matches('#');
    let b = |i: usize| h.get(i..i + 2).and_then(|x| u8::from_str_radix(x, 16).ok()).unwrap_or(0);
    [b(0), b(2), b(4)]
}

/// [material.][version.]ramp resolved against a channel's material (3.3).
pub fn ramp(material: &str, key: &str) -> Option<Vec<Rgb>> {
    let pal = &load()?.pal;
    let segs: Vec<&str> = key.split('.').collect();
    let (m, v, r): (&str, &str, &str) = match segs.len() {
        3 => (segs[0], segs[1], segs[2]),
        2 if pal.get(segs[0]).is_some() => (segs[0], s(&pal[segs[0]]["default"]), segs[1]),
        2 => (material, segs[0], segs[1]),
        _ => (material, pal.get(material)?["default"].as_str()?, key),
    };
    let hexes = pal.get(m)?.get("schemes")?.get(v)?.get(r)?.as_array()?;
    if hexes.is_empty() {
        return None;
    }
    Some(hexes.iter().map(|h| rgb(s(h))).collect())
}

/// The colours actually painted in a channel's sheets (3.2): inline source, else base / material base.
pub fn source_ramp(ch: &Value) -> Option<Vec<Rgb>> {
    if let Some(src) = ch["source"].as_array().filter(|a| !a.is_empty()) {
        return Some(src.iter().map(|h| rgb(s(h))).collect());
    }
    let material = s(&ch["material"]);
    let m = load()?.pal.get(material)?;
    let base = Some(s(&ch["base"])).filter(|b| !b.is_empty()).unwrap_or(s(&m["base"]));
    let key = if base.contains('.') { base.to_string() } else { format!("{}.{}", s(&m["default"]), base) };
    ramp(material, &key)
}

/// The ordered (source rgb -> target rgb) list for one selected part (3.4).
pub fn pairs(p: &Value, sel: &Sel, skin: Option<&str>) -> Pairs {
    let mut out = Pairs::new();
    let mbc = p["match_body_color"].as_bool().unwrap_or(false);
    for (i, ch) in p["recolor"].as_array().into_iter().flatten().enumerate() {
        let key = if i == 0 {
            if mbc && skin.is_some() { skin } else { sel.color.as_deref() }
        } else {
            sel.colors.get(s(&ch["type"])).map(|x| x.as_str())
        };
        let Some(key) = key.filter(|k| !k.is_empty() && *k != "source") else { continue };
        if let (Some(src), Some(dst)) = (source_ramp(ch), ramp(s(&ch["material"]), key)) {
            out.extend(src.into_iter().zip(dst));
        }
    }
    out
}

pub fn recolour(px: &mut [Px], prs: &Pairs) {
    for c in px.iter_mut() {
        if c[3] == 0 {
            continue;
        }
        if let Some((_, t)) = prs.iter().find(|(sc, _)| (0..3).all(|k| c[k].abs_diff(sc[k]) <= 1)) {
            c[..3].copy_from_slice(t);
        }
    }
}

// ---------------------------------------------------------------- sheets

pub type Sheet = Option<Arc<(usize, usize, Vec<Px>)>>;

/// A sheet file as RGBA, or None when it does not exist (a missing row = a transparent row, 1.3).
pub fn sheet(rel: &str) -> Sheet {
    static CACHE: OnceLock<Mutex<HashMap<String, Sheet>>> = OnceLock::new();
    let cache = CACHE.get_or_init(Default::default);
    if let Some(s) = cache.lock().unwrap().get(rel) {
        return s.clone();
    }
    // ponytail: unbounded cache (Python caps at 4096 sheets); add eviction if memory matters
    let sh = image::open(art_dir().join("spritesheets").join(rel)).ok().map(|im| {
        let im = im.to_rgba8();
        let (w, h) = (im.width() as usize, im.height() as usize);
        Arc::new((w, h, im.pixels().map(|p| p.0).collect()))
    });
    cache.lock().unwrap().insert(rel.to_string(), sh.clone());
    sh
}

pub fn crop(rel: &str, x: usize, y: usize, n: usize) -> Option<Frame> {
    let sh = sheet(rel)?;
    let (w, h, px) = &*sh;
    if x + n > *w || y + n > *h {
        return None;
    }
    Some((0..n).flat_map(|j| px[(y + j) * w + x..(y + j) * w + x + n].iter().copied()).collect())
}

/// The part draws on this row: a standard row, or an oversize layer that belongs to it (katana / bow walk).
pub fn has_row(p: &Value, row: &str) -> bool {
    p["rows"].as_array().is_some_and(|a| a.iter().any(|r| r.as_str() == Some(row)))
        || p["layers"].as_array().into_iter().flatten().any(|l| oversize(s(&l["anim"])).is_some_and(|o| o.0 == row))
}

/// ${type} templates (1.4): the selected part of that type, by its display name, through replace_in_path.
pub fn base(path: &str, p: &Value, sels: &[Sel]) -> String {
    let mut path = path.to_string();
    if !path.contains("${") {
        return path;
    }
    for (key, table) in p["replace_in_path"].as_object().into_iter().flatten() {
        let tok = format!("${{{key}}}");
        if path.contains(&tok) {
            let chosen = sels.iter().map(|x| part(&x.item)).find(|q| s(&q["type"]) == key);
            let name = chosen.map(|q| s(&q["name"]).replace(' ', "_")).unwrap_or_default();
            if let Some(v) = table.get(&name).and_then(|v| v.as_str()) {
                path = path.replace(&tok, v);
            }
        }
    }
    path
}

/// One selection per part type, insertion order kept, a later pick of a type replacing the earlier (2.1).
pub fn selections(spec: &Spec) -> Vec<Sel> {
    let mut order: Vec<String> = vec![];
    let mut by_type: HashMap<String, Sel> = HashMap::new();
    for sel in &spec.parts {
        let t = Some(s(&part(&sel.item)["type"])).filter(|t| !t.is_empty()).unwrap_or(&sel.item).to_string();
        if !by_type.contains_key(&t) {
            order.push(t.clone());
        }
        by_type.insert(t, sel.clone());
    }
    order.iter().map(|t| by_type[t].clone()).collect()
}

pub fn skin_key(sels: &[Sel]) -> Option<String> {
    sels.iter()
        .find(|x| part(&x.item)["match_body_color"].as_bool().unwrap_or(false) && x.color.as_deref().is_some_and(|c| !c.is_empty()))
        .and_then(|x| x.color.clone())
}

/// (z, sheet path, pairs, frame size) for every drawable layer of the spec on a standard row, in draw order (2.2).
/// Oversize layers (OVERSIZE) of the row come in with their own frame size (variant parts only).
pub fn layers(spec: &Spec, row: &str) -> Vec<(i64, String, Pairs, usize)> {
    let bt = spec.body_type.as_str();
    let sels = selections(spec);
    let skin = skin_key(&sels);
    let has = |v: &Value, x: &str| v.as_array().is_some_and(|a| a.iter().any(|e| e.as_str() == Some(x)));
    let mut queue = vec![];
    for sel in &sels {
        let p = part(&sel.item);
        let lays = p["layers"].as_array().map(|a| a.as_slice()).unwrap_or(&[]);
        if lays.is_empty() || lays[0]["paths"].get(bt).is_none() || has(&p["broken"], bt) || !has_row(p, row) {
            continue;
        }
        let recol = p["recolor"].as_array().is_some_and(|a| !a.is_empty());
        let prs = if recol { pairs(p, sel, skin.as_deref()) } else { vec![] };
        let item = s(&p["item"]);
        let v = sel.variant.clone().filter(|v| !v.is_empty())
            .unwrap_or_else(|| item.rsplit('_').next().unwrap_or(item).to_string()).replace(' ', "_");
        for lay in lays {
            if lay["paths"].get(bt).is_none() {
                continue;
            }
            let b = base(s(&lay["paths"][bt]), p, &sels);
            let (rel, n) = if !lay["anim"].is_null() {
                match oversize(s(&lay["anim"])) {
                    // ponytail: recoloured oversize sheets (tools) not drawn
                    Some((r, n)) if r == row && !recol => (format!("{b}{v}.png"), n),
                    _ => continue,
                }
            } else if recol {
                (format!("{b}{row}.png"), FRAME)
            } else {
                (format!("{b}{row}/{v}.png"), FRAME)
            };
            queue.push((lay["z"].as_i64().unwrap_or(100), rel, prs.clone(), n));
        }
    }
    queue.sort_by_key(|q| q.0); // stable: ties keep selection, then layer order
    queue
}

/// Integer alpha-over, in place (straight alpha). Both apps use exactly this formula.
pub fn over(dst: &mut [Px], src: &[Px]) {
    for (d, sp) in dst.iter_mut().zip(src) {
        over_px(d, sp);
    }
}

/// over() of an n x n src onto a dw-wide dst, src's (0, 0) at dst (off, off).
pub fn over_at(dst: &mut [Px], dw: usize, src: &[Px], n: usize, off: usize) {
    for j in 0..n {
        for i in 0..n {
            over_px(&mut dst[(j + off) * dw + i + off], &src[j * n + i]);
        }
    }
}

pub fn over_px(d: &mut Px, sp: &Px) {
    let [sr, sg, sb, sa] = sp.map(u32::from);
    if sa == 0 {
        return;
    }
    if sa == 255 {
        *d = [sp[0], sp[1], sp[2], 255];
        return;
    }
    let [dr, dg, db, da] = d.map(u32::from);
    let inv = da * (255 - sa);
    let oa = sa * 255 + inv; // out alpha x255
    let half = oa / 2;
    let c = |s: u32, d: u32| ((s * sa * 255 + d * inv + half) / oa) as u8;
    *d = [c(sr, dr), c(sg, dg), c(sb, db), ((oa + 127) / 255) as u8];
}

/// One composed 64x64 frame. Standing pose: frame(spec, "walk", "down", 0) (4.1).
pub fn frame(spec: &Spec, row: &str, direction: &str, col: usize) -> Frame {
    frame_sized(spec, row, direction, col, FRAME)
}

/// frame() on a size x size canvas (128 / 192 keep a swung oversize weapon whole), the 64 px body centred. A layer
/// bigger than the canvas is cut to its centre, a smaller one is centred.
pub fn frame_sized(spec: &Spec, row: &str, direction: &str, col: usize, size: usize) -> Frame {
    // ROW_Y (the row's y on a combined sheet) is unused: each animation is its own file, cropped at the direction's y
    // Python raises on an unknown direction; here it falls back to "down"
    let row = if ROW_Y.iter().any(|r| r.0 == row) { row } else { "walk" };
    let di = if ONE_ROW.contains(&row) { 0 } else { DIRS.iter().position(|d| *d == direction).unwrap_or(2) };
    let mut out = vec![[0u8; 4]; size * size];
    for (_, rel, prs, n) in layers(spec, row) {
        if let Some(mut px) = crop(&rel, col * n, di * n, n) {
            if n > size {
                let k = (n - size) / 2;
                px = (0..size).flat_map(|j| px[(j + k) * n + k..(j + k) * n + k + size].to_vec()).collect();
            }
            recolour(&mut px, &prs);
            over_at(&mut out, size, &px, n.min(size), size.saturating_sub(n) / 2);
        }
    }
    for c in out.iter_mut() {
        if c[3] != 0 && c[..3] == MAGENTA {
            *c = [0; 4]; // prosthesis masks: magenta keyed out (2.5)
        }
    }
    out
}

// ---------------------------------------------------------------- places (lpc-everywhere.md)
// assets/lpc/places/<name>.png: LPC tile maps without people (assets/pixel/lpc/bg_samples.py --places), 1x, opaque.

/// index.json of the shipped places: {name: {w, h, floor, cx}}; an empty object when not installed.
pub fn places() -> &'static serde_json::Map<String, Value> {
    static P: OnceLock<serde_json::Map<String, Value>> = OnceLock::new();
    P.get_or_init(|| {
        std::fs::read_to_string(art_dir().join("places").join("index.json")).ok()
            .and_then(|s| serde_json::from_str::<Value>(&s).ok())
            .and_then(|v| v.as_object().cloned()).unwrap_or_default()
    })
}

/// A shipped LPC place: the still picture (alpha dropped) + its stand point, `floor` (art row of the cast's feet)
/// and `cx` (centre column). Twin of python lpc.Place.
pub struct Place {
    pub name: String,
    pub floor: i32,
    pub cx: i32,
    pub px: Vec<Vec<(u8, u8, u8)>>,
}

pub fn place(name: &str) -> Option<Place> {
    let m = places().get(name)?;
    let sh = sheet(&format!("../places/{name}.png"))?;
    let (w, h, px) = &*sh;
    let rows = (0..*h).map(|y| px[y * w..(y + 1) * w].iter().map(|c| (c[0], c[1], c[2])).collect()).collect();
    Some(Place { name: name.into(), floor: m["floor"].as_i64()? as i32, cx: m["cx"].as_i64()? as i32, px: rows })
}

/// The credit entries of the parts this character uses: an entry counts when its `file` is a prefix of the walk
/// sheet the part draws (lpc-format.md 6). Unique, in draw order.
pub fn credits(spec: &Spec) -> Vec<Value> {
    let mut seen: Vec<(Value, Value)> = vec![];
    let mut out = vec![];
    for sel in selections(spec) {
        let p = part(&sel.item);
        let one = Spec { body_type: spec.body_type.clone(), parts: vec![sel.clone()] };
        let paths: Vec<String> = layers(&one, "walk").into_iter().map(|l| l.1).collect();
        for c in p["credits"].as_array().into_iter().flatten() {
            if paths.is_empty() || paths.iter().any(|r| r.starts_with(s(&c["file"]))) {
                let k = (c["file"].clone(), c.get("authors").cloned().unwrap_or(Value::Array(vec![])));
                if !seen.contains(&k) {
                    seen.push(k);
                    out.push(c.clone());
                }
            }
        }
    }
    out
}


/// `row in ROW_Y` (a standard row name).
pub fn has_row_name(row: &str) -> bool {
    ROW_Y.iter().any(|r| r.0 == row)
}
/// `row in ONE_ROW`.
pub fn one_row(row: &str) -> bool {
    ONE_ROW.contains(&row)
}
/// ROW_Y names in Python dict order.
pub fn row_names() -> impl Iterator<Item = &'static str> {
    ROW_Y.iter().map(|r| r.0)
}

/// palettes.json (Null when the art is missing).
pub fn palettes() -> &'static Value {
    static NULL: Value = Value::Null;
    load().map(|d| &d.pal).unwrap_or(&NULL)
}
