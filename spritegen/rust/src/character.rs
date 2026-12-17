//! Twin of spritegen/character.py: TAGS -> a whole LPC character on every frame (pixel-identical).
//! ponytail: words() / taxonomy() (text fallbacks, no pixels) not ported; add when the apps call them from Rust.
use crate::cloth as C;
use crate::face as F;
use crate::hair as H;
use crate::lpc;
use crate::util::*;
use crate::weapon as W;
use serde_json::Value;
use std::collections::{HashMap, HashSet};
use std::sync::{Mutex, OnceLock};

pub const BODIES: [&str; 6] = ["male", "female", "muscular", "teen", "pregnant", "child"];
pub const OPTION: [(&str, &[&str]); 4] = [("age", &["young", "adult", "old"]), ("build", &["thin", "normal", "heavy"]),
    ("height", &["short", "normal", "tall"]), ("posture", &["upright", "hunched"])];
pub const SPECIES: [(&str, &[(&str, &str)]); 30] = [
    ("human", &[]),
    ("elf", &[("ears", "elven"), ("build", "thin"), ("height", "tall")]),
    ("half-elf", &[("ears", "medium")]),
    ("dwarf", &[("build", "heavy"), ("height", "short"), ("beard", "beard")]),
    ("halfling", &[("height", "short"), ("build", "heavy")]),
    ("gnome", &[("height", "short"), ("ears", "big"), ("nose", "big")]),
    ("orc", &[("head", "orc"), ("skin", "green")]),
    ("goblin", &[("head", "goblin"), ("skin", "pale_green"), ("height", "short"), ("build", "thin")]),
    ("troll", &[("head", "troll"), ("skin", "dark_green"), ("height", "tall"), ("build", "heavy")]),
    ("lizardfolk", &[("head", "lizard"), ("skin", "bright_green"), ("tail", "lizard")]),
    ("dragonkin", &[("head", "lizard"), ("skin", "#b8382c"), ("tail", "lizard"), ("wings", "lizard"), ("horns", "backwards")]),
    ("werewolf", &[("head", "wolf"), ("skin", "fur_grey"), ("tail", "wolf")]),
    ("catfolk", &[("ears", "cat"), ("tail", "cat")]),
    ("minotaur", &[("head", "minotaur"), ("skin", "fur_brown"), ("build", "heavy"), ("height", "tall")]),
    ("boarfolk", &[("head", "boarman"), ("skin", "fur_brown")]),
    ("ratfolk", &[("head", "rat"), ("skin", "fur_grey"), ("tail", "lizard_alt")]),
    ("mousefolk", &[("head", "mouse"), ("skin", "fur_tan"), ("height", "short")]),
    ("rabbitfolk", &[("head", "rabbit"), ("skin", "fur_white")]),
    ("pigfolk", &[("head", "pig"), ("skin", "light")]),
    ("sheepfolk", &[("head", "sheep"), ("skin", "fur_white")]),
    ("demon", &[("horns", "curled"), ("skin", "#a82a2a"), ("tail", "lizard"), ("eyes", "yellow:glow")]),
    ("tiefling", &[("horns", "backwards"), ("skin", "lavender"), ("tail", "lizard")]),
    ("fairy", &[("wings", "pixie_transparent"), ("height", "short"), ("build", "thin"), ("ears", "elven")]),
    ("merfolk", &[("fins", "fin"), ("skin", "blue")]),
    ("vampire", &[("head", "vampire"), ("skin", "#e8e4ee"), ("eyes", "red"), ("hair", "long_straight:raven")]),
    ("skeleton", &[("head", "skeleton"), ("body_item", "body_skeleton"), ("hair", "bald")]),
    ("zombie", &[("head", "zombie"), ("body_item", "body_zombie"), ("skin", "zombie")]),
    ("frankenstein", &[("head", "frankenstein"), ("skin", "zombie_green"), ("height", "tall")]),
    ("alien", &[("head", "alien"), ("skin", "pale_green"), ("hair", "bald")]),
    ("pumpkinhead", &[("head", "jack")]),
];
pub const SLOTS: [(&str, &str); 6] = [("ears", "head_ears_"), ("tail", "tail_"), ("horns", "head_horns_"), ("wings", "wings_"),
    ("nose", "head_nose_"), ("fins", "head_fins_")];
pub const CLOTH_KEYS: [&str; 9] = ["top", "bottom", "armour", "armor", "feet", "belt", "sash", "hood", "trims"];
pub const DEFAULT_WEAR: [&str; 3] = ["top:longsleeve:white", "bottom:pants:brown", "feet:shoes:brown"];

fn species(sp: &str) -> Option<&'static [(&'static str, &'static str)]> {
    SPECIES.iter().find(|s| s.0 == sp).map(|s| s.1)
}
fn slot_pre(k: &str) -> Option<&'static str> {
    SLOTS.iter().find(|s| s.0 == k).map(|s| s.1)
}

/// Style names for a body slot (ears, tails ... from the LPC index).
pub fn styles(slot: &str) -> Vec<String> {
    static C: OnceLock<Mutex<HashMap<String, Vec<String>>>> = OnceLock::new();
    let c = C.get_or_init(Default::default);
    if let Some(v) = c.lock().unwrap().get(slot) {
        return v.clone();
    }
    let of = |t: &'static str| lpc::items().iter().filter(move |p| lpc::part(p)["type"].as_str() == Some(t));
    let mut v: Vec<String> = if slot == "ears" {
        of("ears").chain(of("furry_ears")).map(|i| i.get(10..).unwrap_or("").to_string()).collect()
    } else {
        let n = slot_pre(slot).map_or(0, str::len);
        let t: &'static str = SLOTS.iter().find(|s| s.0 == slot).map_or("", |s| s.0);
        of(t).map(|i| i.get(n..).unwrap_or("").to_string()).collect()
    };
    v.sort();
    c.lock().unwrap().insert(slot.to_string(), v.clone());
    v
}

/// Every colour key a tag may name (palette keys, colour words).
pub fn colours() -> &'static HashSet<String> {
    static C: OnceLock<HashSet<String>> = OnceLock::new();
    C.get_or_init(|| {
        let pal = lpc::palettes();
        let mut keys: HashSet<String> = HashSet::new();
        for m in ["body", "hair", "eye", "cloth"] {
            for s in pal[m]["schemes"].as_object().into_iter().flat_map(|o| o.values()) {
                keys.extend(s.as_object().into_iter().flat_map(|o| o.keys().cloned()));
            }
        }
        keys.extend(W::named_keys().map(String::from));
        keys.extend(["amber", "violet", "hazel", "silver", "gold"].map(String::from));
        keys
    })
}

pub fn colour_ok(c: &str) -> bool {
    (c.len() == 7 && c.starts_with('#') && c[1..].chars().all(|x| x.is_ascii_hexdigit())) || colours().contains(c)
}
pub fn norm(v: &str) -> String {
    v.trim().to_lowercase().replace([' ', '-'], "_")
}
fn partition(s: &str) -> (&str, &str) {
    s.split_once(':').unwrap_or((s, ""))
}

#[derive(Clone, Debug)]
pub struct Shape {
    pub build: String,
    pub height: String,
    pub posture: String,
}

#[derive(Clone, Debug)]
pub struct Character {
    pub lpc: lpc::Spec,
    pub face: F::FaceSpec,
    pub shape: Shape,
    pub weapon: Option<W::Spec>,
    pub off: Option<W::Spec>,
    pub species: String,
    pub hair: H::Parsed,
    pub cloth: Vec<String>,
    pub used: Vec<String>,
    pub ignored: Vec<String>,
}

fn put<V>(v: &mut Vec<(String, V)>, k: &str, x: V) {
    match v.iter_mut().find(|e| e.0 == k) {
        Some(e) => e.1 = x,
        None => v.push((k.to_string(), x)),
    }
}

/// Tags -> a character. Later tags win; species defaults come first.
pub fn build(tags: &[String]) -> Character {
    let (mut used, mut ignored) = (vec![], vec![]);
    let mut kv: Vec<(String, String)> = [("body", "male"), ("age", "adult"), ("build", "normal"), ("height", "normal"),
                                         ("posture", "upright")].map(|(a, b)| (a.to_string(), b.to_string())).into();
    let mut slots: Vec<(String, Option<(String, Option<String>)>)> = vec![];
    let open = || F::Eye { state: "open".into(), ..Default::default() };
    let mut face = F::FaceSpec { left: open(), right: open(), ..Default::default() };
    let (mut wear, mut weapon, mut off, mut cloth): (Vec<(String, Option<String>)>, _, _, Vec<String>) = (vec![], None, None, vec![]);
    let mut head_item: Option<String> = None;
    let pairs: Vec<(&str, &str)> = tags.iter().map(|t| partition(t)).collect();
    let sp = pairs.iter().map(|(k, v)| (norm(k), norm(v))).find(|(k, v)| k == "species" && species(&v.replace('_', "-")).is_some())
        .map(|(_, v)| v.replace('_', "-")).unwrap_or_else(|| "human".into());
    let spd = species(&sp).unwrap_or(&[]);
    let defaults: Vec<String> = spd.iter().filter(|(k, _)| *k != "head" && *k != "body_item").map(|(k, v)| format!("{k}:{v}")).collect();
    let fam = spd.iter().find(|x| x.0 == "head").map_or("human", |x| x.1);
    let fem = pairs.iter().any(|(k, v)| norm(k) == "body" && ["female", "pregnant"].contains(&norm(v).as_str()));
    let mut hair_tags: Vec<String> = if fam == "human" { vec![format!("hair:{}", if fem { "long" } else { "short" })] } else { vec![] };
    for tag in defaults.iter().chain(tags) {
        let (key, val) = partition(tag);
        let (key, val) = (norm(key), val.trim());
        let nv = norm(val);
        let from_species = defaults.contains(tag) && !tags.contains(tag);
        let mut ok = true;
        if key == "body" && BODIES.contains(&nv.as_str()) {
            put(&mut kv, &key, nv);
        } else if OPTION.iter().any(|o| o.0 == key && o.1.contains(&nv.as_str())) {
            put(&mut kv, &key, nv);
        } else if key == "species" {
            ok = species(&nv.replace('_', "-")).is_some();
        } else if key == "skin" && (colour_ok(if val.starts_with('#') { val } else { &nv }) || lpc::ramp("body", &nv).is_some()) {
            put(&mut kv, &key, if val.starts_with('#') { val.to_string() } else { nv });
        } else if ["hair", "beard", "mustache"].contains(&key.as_str()) {
            ok = H::parse(std::slice::from_ref(tag)).ignored.is_empty();
            if ok {
                hair_tags.push(tag.clone());
            }
        } else if CLOTH_KEYS.contains(&key.as_str()) {
            ok = C::parse(std::slice::from_ref(tag)).1.is_empty();
            if ok {
                cloth.push(tag.clone());
            }
        } else if let Some(pre) = slot_pre(&key) {
            let (style, col) = partition(val);
            let ns = norm(style);
            if ns == "none" {
                put(&mut slots, &key, None);
            } else if styles(&key).contains(&ns) {
                put(&mut slots, &key, Some((format!("{pre}{ns}"), (!col.is_empty()).then(|| norm(col)))));
            } else {
                ok = false;
            }
        } else if key == "eyes" {
            let (col, md) = partition(val);
            let col = if col.starts_with('#') { col.to_string() } else { norm(col) };
            if colour_ok(&col) && ["", "glow", "milky"].contains(&md) {
                for e in [&mut face.left, &mut face.right] {
                    if e.state == "open" {
                        e.color = Some(F::extra(&col).map_or(col.clone(), String::from));
                        e.glow = md == "glow";
                        e.milky = md == "milky";
                    }
                }
            } else {
                ok = false;
            }
        } else if key == "eye" {
            let (side, state) = partition(val);
            if (side == "left" || side == "right") && ["shut", "patch", "open"].contains(&state) {
                let e = F::Eye { state: state.into(), scar: state == "shut", ..Default::default() };
                if side == "left" { face.left = e } else { face.right = e }
            } else {
                ok = false;
            }
        } else if key == "scar" && (val == "left" || val == "right") {
            face.scar.push(val.into());
        } else if key == "wrinkles" {
            face.wrinkles = true;
        } else if (key == "weapon" || key == "offhand") && !val.is_empty() {
            let (main, extra, notes) = W::loadout(val);
            let got = if key == "weapon" { main.clone() } else { extra.clone().or(main.clone()) };
            ok = got.as_ref().is_some_and(|g| g.report.ignored.is_empty()) && notes.is_empty();
            if let Some(g) = got {
                if key == "weapon" {
                    weapon = main;
                    off = extra.or(off);
                } else {
                    off = Some(g.clone());
                }
                if !g.report.ignored.is_empty() {
                    ignored.push(format!("{tag} (words: {})", g.report.ignored.join(" ")));
                    ok = true;
                }
            }
        } else if key == "head" && val.starts_with("heads_") && !lpc::part(val).is_null() {
            head_item = Some(val.to_string());
        } else if key == "wear" {
            let (item, col) = partition(val);
            if !lpc::part(item).is_null() {
                wear.push((item.to_string(), (!col.is_empty()).then(|| col.to_string())));
            } else {
                ok = false;
            }
        } else {
            ok = false;
        }
        if !from_species {
            if ok { used.push(tag.clone()) } else { ignored.push(tag.clone()) }
        }
    }
    let g = |k: &str| kv.iter().find(|e| e.0 == k).map(|e| e.1.clone());
    let (body, old, build_) = (g("body").unwrap(), g("age").unwrap() == "old", g("build").unwrap());
    if old {
        face.wrinkles = true;
    }
    let fem = body == "female" || body == "pregnant";
    let sex = if fem { "female" } else { "male" };
    let exists = |h: &str| !lpc::part(h).is_null();
    let head = if body == "child" {
        let h = format!("heads_{fam}_child");
        if exists(&h) { h } else { "heads_human_child".into() }
    } else if fam == "human" {
        if old {
            if fem { "heads_human_female_elderly" } else { "heads_human_male_elderly" }.into()
        } else if build_ == "heavy" && !fem {
            "heads_human_male_plump".into()
        } else if build_ == "thin" && !fem {
            "heads_human_male_gaunt".into()
        } else {
            format!("heads_human_{sex}")
        }
    } else {
        [format!("heads_{fam}_{sex}"), format!("heads_{fam}"), format!("heads_{fam}_male")].into_iter().find(|h| exists(h))
            .unwrap_or_else(|| "heads_human_male".into())
    };
    let head = head_item.unwrap_or(head);
    let skin = g("skin").unwrap_or_else(|| "light".into());
    let sel = |item: &str, color: Option<String>| lpc::Sel { item: item.into(), color, ..Default::default() };
    let body_item = spd.iter().find(|x| x.0 == "body_item").map_or("body", |x| x.1);
    let mut parts = vec![sel(body_item, Some(skin.clone())), sel(&head, Some(skin.clone()))];
    if old && fam == "human" {
        parts.push(sel("head_wrinkles", Some(skin.clone())));
        parts.push(sel("head_nose_elderly", Some(skin.clone())));
    }
    for (item, col) in slots.iter().filter_map(|s| s.1.as_ref()) {
        parts.push(sel(item, Some(col.clone().unwrap_or(skin.clone()))));
    }
    for (item, col) in &wear {
        let p = lpc::part(item);
        let ne = |k: &str| p[k].as_array().is_some_and(|a| !a.is_empty());
        if ne("variants") && !ne("recolor") {
            parts.push(lpc::Sel { item: item.clone(), variant: col.clone(), ..Default::default() });
        } else {
            parts.push(sel(item, col.clone()));
        }
    }
    if cloth.is_empty() && wear.is_empty() {
        cloth = DEFAULT_WEAR.iter().map(|s| s.to_string()).collect();
    }
    let mut hair = H::parse(&hair_tags);
    hair.ignored.clear();
    let grey = if old { "gray" } else { "dark_brown" };
    if let Some(h) = &mut hair.hair {
        h.1.get_or_insert_with(|| grey.into());
    }
    let hc = hair.hair.as_ref().and_then(|h| h.1.clone()).unwrap_or_else(|| grey.into());
    for x in [&mut hair.beard, &mut hair.mustache].into_iter().flatten() {
        x.1.get_or_insert_with(|| hc.clone());
    }
    let posture = if g("posture").unwrap() == "hunched" || (old && !tags.iter().any(|t| t == "posture:upright")) { "hunched" } else { "upright" };
    Character {
        lpc: lpc::Spec { body_type: body, parts },
        face,
        shape: Shape { build: build_, height: g("height").unwrap(), posture: posture.into() },
        weapon,
        off,
        species: sp,
        hair,
        cloth,
        used,
        ignored,
    }
}

// ---------------------------------------------------------------- compose

fn ramp_any(material: &str, key: &str) -> Option<Vec<Rgb>> {
    if key.is_empty() {
        return None;
    }
    let known = lpc::palettes()[material]["schemes"].as_object().is_some_and(|o| o.values().any(|s| s.get(key).is_some()));
    if key.starts_with('#') || !known {
        return if key.starts_with('#') || W::named(key).is_some() || F::extra(key).is_some() {
            Some(W::ramp(F::extra(key).unwrap_or(key)))
        } else {
            lpc::ramp(material, key).or_else(|| Some(W::ramp(key)))
        };
    }
    lpc::ramp(material, key)
}

/// lpc.pairs, but any colour (hex / colour word) works, not only palette keys.
fn pairs(p: &Value, sel: &lpc::Sel, skin: Option<&str>) -> lpc::Pairs {
    let mut out = vec![];
    let mbc = p["match_body_color"].as_bool().unwrap_or(false);
    for (i, ch) in p["recolor"].as_array().into_iter().flatten().enumerate() {
        let key = if i == 0 {
            if mbc && skin.is_some() { skin } else { sel.color.as_deref() }
        } else {
            sel.colors.get(ch["type"].as_str().unwrap_or("")).map(String::as_str)
        };
        let Some(key) = key.filter(|k| !k.is_empty() && *k != "source") else { continue };
        if let (Some(src), Some(dst)) = (lpc::source_ramp(ch), ramp_any(ch["material"].as_str().unwrap_or(""), key)) {
            out.extend(src.into_iter().zip(dst));
        }
    }
    out
}

/// lpc.layers with any-colour pairs (64 px layers only: weapons are generated, never LPC's oversize sheets).
fn layers(spec: &lpc::Spec, row: &str) -> Vec<(i64, String, lpc::Pairs)> {
    let bt = spec.body_type.as_str();
    let sels = lpc::selections(spec);
    let skin = lpc::skin_key(&sels);
    let has = |v: &Value, x: &str| v.as_array().is_some_and(|a| a.iter().any(|e| e.as_str() == Some(x)));
    let mut q = vec![];
    for s in &sels {
        let p = lpc::part(&s.item);
        let lays = p["layers"].as_array().map(|a| a.as_slice()).unwrap_or(&[]);
        if lays.is_empty() || lays[0]["paths"].get(bt).is_none() || has(&p["broken"], bt) || !lpc::has_row(p, row) {
            continue;
        }
        let recol = p["recolor"].as_array().is_some_and(|a| !a.is_empty());
        let prs = if recol { pairs(p, s, skin.as_deref()) } else { vec![] };
        let item = p["item"].as_str().unwrap_or("");
        let v = s.variant.clone().filter(|v| !v.is_empty())
            .unwrap_or_else(|| item.rsplit('_').next().unwrap_or(item).to_string()).replace(' ', "_");
        for lay in lays {
            if lay["paths"].get(bt).is_none() || lay["anim"].as_str().is_some_and(|a| !a.is_empty()) {
                continue;
            }
            let b = lpc::base(lay["paths"][bt].as_str().unwrap_or(""), p, &sels);
            let rel = if recol { format!("{b}{row}.png") } else { format!("{b}{row}/{v}.png") };
            q.push((lay["z"].as_i64().unwrap_or(100), rel, prs.clone()));
        }
    }
    q.sort_by_key(|x| x.0);
    q
}

#[derive(Clone, Copy, Debug)]
pub struct Landmarks {
    pub top: i32,
    pub chin: i32,
    pub hip: i32,
    pub bot: i32,
    pub cx: i32,
}

/// Head top, chin, hip and feet rows + the body's centre column, from the bare body + head of this frame.
pub fn landmarks(spec: &lpc::Spec, row: &str, direction: &str, col: usize) -> Option<Landmarks> {
    let bare = lpc::Spec { body_type: spec.body_type.clone(), parts: spec.parts.iter().take(2).cloned().collect() };
    let f = lpc::frame(&bare, row, direction, col);
    let on = |x: usize, y: usize| f[y * 64 + x][3] != 0;
    let ys: Vec<usize> = (0..64).filter(|&y| (0..64).any(|x| on(x, y))).collect();
    let (&top, &bot) = (ys.first()?, ys.last()?);
    let xs: Vec<usize> = ys.iter().flat_map(|&y| (0..64).filter(move |&x| on(x, y))).collect();
    let h = (bot - top) as f64;
    let (top, bot) = (top as i32, bot as i32);
    Some(Landmarks { top, chin: top + pyround(h * 0.40) as i32, hip: top + pyround(h * 0.66) as i32, bot,
                     cx: ((xs.iter().min().unwrap() + xs.iter().max().unwrap() + 1) / 2) as i32 })
}

pub type Point = Box<dyn Fn(f64, f64) -> (f64, f64)>;

/// Build / height / posture as row + column remaps (pixels are copied, never blended). Returns the new frame and a
/// point map for anchors.
pub fn reshape(img: &Grid, shape: &Shape, lm: Option<Landmarks>, direction: &str) -> (Grid, Point) {
    let Some(lm) = lm else { return (Grid { w: img.w, h: img.h, px: img.px.clone() }, Box::new(|x, y| (x, y))) };
    let k: i32 = match shape.build.as_str() { "heavy" => 2, "thin" => -1, _ => 0 };
    let dh: i32 = match shape.height.as_str() { "tall" => 3, "short" => -3, _ => 0 };
    let fwd = match direction { "left" => -1, "right" => 1, _ => 0 };
    let (cx, chin, hip) = (lm.cx, lm.chin, lm.hip);
    let src_x = |x: i32, y: i32| -> i32 {
        if k == 0 || y < chin {
            return x;
        }
        let kk = if y >= chin + 3 { k } else { pyround(k as f64 * (y - chin + 1) as f64 / 4.0) as i32 }; // taper into the neck
        if x < cx {
            if kk > 0 { (cx - 1).min(x + kk) } else { x + kk }
        } else if kk > 0 { cx.max(x - kk) } else { x - kk }
    };
    let src_y = |y: i32| if dh > 0 && y < hip { hip.min(y + dh) } else if dh < 0 && y < hip { y + dh } else { y };
    let mut out = Grid::new(64, 64);
    for y in 0..64 {
        let sy = src_y(y);
        for x in 0..64 {
            let sx = src_x(x, sy);
            if (0..64).contains(&sy) && (0..64).contains(&sx) {
                out.set(x as usize, y as usize, img.get(sx as usize, sy as usize));
            }
        }
    }
    if shape.posture == "hunched" {                               // head + shoulders drop and lean forward
        let top_cut = (chin + 2 - dh.max(0)).clamp(0, 64) as usize;
        let lift: Vec<Px> = out.px[..top_cut * 64].to_vec();
        out.px[..top_cut * 64].fill([0; 4]);
        for y in 0..top_cut {
            for x in 0..64i32 {
                let p = lift[y * 64 + x as usize];
                let (tx, ty) = (x + fwd, y + 2);
                if p[3] != 0 && (0..64).contains(&tx) && ty < 64 {
                    out.set(tx as usize, ty, p);
                }
            }
        }
    }
    let point = move |x: f64, y: f64| {
        let nx = if k != 0 && y >= chin as f64 { if x < cx as f64 { x - k as f64 } else { x + k as f64 } } else { x };
        (nx, if dh != 0 && y < hip as f64 { y - dh as f64 } else { y })
    };
    (out, Box::new(point))
}

enum Lay {
    Sheet(String, lpc::Pairs),
    Img(Grid),
}

/// One composed frame of a built character (size >= 64: the 64 px body centred, room for swung weapons).
pub fn frame(ch: &Character, row: &str, direction: &str, col: usize, size: usize) -> Grid {
    let spec = &ch.lpc;
    let row = if lpc::has_row_name(row) { row } else { "walk" };
    let di = if lpc::one_row(row) { 0 } else { lpc::DIRS.iter().position(|d| *d == direction).unwrap_or(2) };
    let mut lays: Vec<(i64, Lay)> = layers(spec, row).into_iter().map(|(z, r, p)| (z, Lay::Sheet(r, p))).collect();
    let (outfit, _) = C::parse(&ch.cloth);
    lays.extend(C::layers(&outfit, spec, row, direction, col).into_iter().map(|(z, g)| (z, Lay::Img(g))));
    lays.extend(H::layers(&ch.hair, spec, row, direction, col).into_iter().map(|(z, g)| (z, Lay::Img(g))));
    lays.sort_by_key(|q| q.0);
    let draw = |img: &mut Grid, l: &Lay| match l {
        Lay::Img(g) => img.over(g),
        Lay::Sheet(rel, prs) => {
            if let Some(mut got) = lpc::crop(rel, col * 64, di * 64, 64) {
                if !prs.is_empty() {
                    lpc::recolour(&mut got, prs);
                }
                lpc::over(&mut img.px, &got);
            }
        }
    };
    let mut img = Grid::new(64, 64);
    for (_, l) in lays.iter().filter(|q| q.0 < F::FACE_Z) {
        draw(&mut img, l);
    }
    let skin = spec.parts[0].color.clone().unwrap_or_else(|| "light".into());
    let sk = ramp_any("body", &skin).or_else(|| lpc::ramp("body", "light")).unwrap_or_default();
    let (px, glow) = F::features(&ch.face, spec, &img, row, direction, col, Some(&sk));
    for (&(x, y), c) in &px {
        if img.inside(x, y) {
            img.set(x as usize, y as usize, *c);
        }
    }
    for (_, l) in lays.iter().filter(|q| q.0 >= F::FACE_Z) {
        draw(&mut img, l);
    }
    img.over_map(&glow);
    for c in img.px.iter_mut() {
        if c[3] != 0 && c[..3] == lpc::MAGENTA {
            *c = [0; 4];
        }
    }
    let (img, point) = reshape(&img, &ch.shape, landmarks(spec, row, direction, col), direction);
    let mut base = Grid::new(size, size);
    lpc::over_at(&mut base.px, size, &img.px, 64, (size - 64) / 2);
    W::compose_mapped(base, ch.weapon.as_ref(), row, direction, col, size, ch.off.as_ref(), &point)
}
