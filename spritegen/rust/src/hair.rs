//! Twin of spritegen/hair.py: tags -> hair, beards and mustaches drawn in code on any LPC head frame (pixel-identical).
use crate::face as F;
use crate::lpc;
use crate::util::*;
use crate::weapon as W;
use std::collections::{HashMap, HashSet};
use std::sync::{Arc, Mutex, OnceLock};

pub const HAIR_Z: i64 = 120;
pub const BEARD_Z: i64 = 110;
pub const MUSTACHE_Z: i64 = 111;
pub const BACK_Z: i64 = 9;

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct St {
    pub fr: i32,
    pub vol: i32,
    pub hang: i32,
    pub tex: &'static str,
    pub sides: &'static str,
    pub crown: &'static str,
    pub tail: &'static str,
    pub knot: &'static str,
    pub top: i32,
    pub jag: i32,
    pub part: i32,
    pub flat: bool,
}
const D: St = St { fr: 2, vol: 1, hang: 0, tex: "strand", sides: "", crown: "", tail: "", knot: "", top: 0, jag: 0, part: 0, flat: false };

pub const STYLES: [(&str, St); 31] = [
    ("buzz", St { fr: 3, vol: 0, tex: "stubble", ..D }), ("short", St { fr: 3, ..D }), ("messy", St { fr: 2, vol: 2, jag: 2, ..D }),
    ("spiky", St { fr: 2, top: 4, tex: "spike", ..D }), ("mohawk", St { fr: 4, vol: 0, crown: "strip", top: 5, tex: "spike", ..D }),
    ("bob", St { fr: 1, hang: 7, vol: 1, ..D }), ("long", St { fr: 2, hang: 17, part: 1, ..D }),
    ("long_messy", St { fr: 1, vol: 2, hang: 16, jag: 2, ..D }), ("ponytail", St { fr: 3, tail: "pony", ..D }),
    ("braid", St { fr: 3, tail: "braid", ..D }), ("twin_tails", St { fr: 1, tail: "twin", ..D }), ("bun", St { fr: 3, knot: "bun", ..D }),
    ("topknot", St { fr: 3, knot: "top", ..D }), ("afro", St { fr: 3, vol: 4, tex: "curl", ..D }),
    ("curly", St { fr: 2, vol: 2, hang: 6, tex: "curl", ..D }), ("wavy", St { fr: 2, vol: 1, hang: 13, tex: "wave", ..D }),
    ("dreadlocks", St { fr: 3, vol: 1, hang: 13, tex: "dread", ..D }), ("shaved_sides", St { fr: 3, sides: "shaved", vol: 0, ..D }),
    ("undercut", St { fr: 1, sides: "shaved", top: 1, part: 1, tex: "spike", ..D }),
    ("receding", St { fr: 4, crown: "recede", vol: 0, ..D }), ("side_part", St { fr: 2, part: 1, ..D }),
    ("pixie", St { fr: 1, vol: 1, jag: 1, ..D }), ("mullet", St { fr: 3, hang: 8, tex: "strand", ..D }),
    ("pigtails", St { fr: 2, tail: "pig", ..D }), ("high_ponytail", St { fr: 3, tail: "high", ..D }),
    ("xlong", St { fr: 2, hang: 24, part: 1, ..D }), ("flattop", St { fr: 3, vol: 0, top: 3, flat: true, sides: "shaved", ..D }),
    ("shoulder", St { fr: 2, hang: 11, ..D }), ("elf_long", St { fr: 4, hang: 21, part: 1, ..D }),
    ("crown_braid", St { fr: 4, knot: "crown", vol: 0, ..D }), ("", D),
];
pub const MANE: St = St { fr: 6, vol: 1, crown: "strip", top: 2, tex: "spike", jag: 2, tail: "mane", ..D };
const ALIAS: [(&str, &str); 25] = [("plain", "short"), ("buzzcut", "buzz"), ("spiked", "spiky"), ("long_straight", "long"),
    ("long_messy2", "long_messy"), ("curly_long", "curly"), ("curly_short", "curly"), ("dreadlocks_long", "dreadlocks"),
    ("dreadlocks_short", "dreadlocks"), ("balding", "receding"), ("bunches", "pigtails"), ("xlong_wavy", "wavy"),
    ("messy1", "messy"), ("bedhead", "messy"), ("page", "bob"), ("longhawk", "mohawk"), ("shorthawk", "mohawk"),
    ("flat_top_straight", "flattop"), ("parted", "side_part"), ("princess", "long"), ("loose", "long"), ("straight", "long"),
    ("twintails", "twin_tails"), ("pony", "ponytail"), ("", "")];
pub const BEARDS: [&str; 6] = ["stubble", "short", "full", "long", "braided", "goatee"];
const BEARD_ALIAS: [(&str, &str); 6] = [("beard", "full"), ("basic", "full"), ("medium", "full"), ("trimmed", "short"), ("big", "long"), ("winter", "long")];
pub const MUSTACHES: [&str; 4] = ["thin", "full", "handlebar", "walrus"];
const MUSTACHE_ALIAS: [(&str, &str); 4] = [("mustache", "full"), ("basic", "full"), ("chevron", "full"), ("pencil", "thin")];
const MUZZLE: [&str; 9] = ["wolf", "minotaur", "wartotaur", "boarman", "rat", "mouse", "rabbit", "pig", "sheep"];

pub fn style(name: &str) -> Option<St> {
    STYLES.iter().find(|s| !s.0.is_empty() && s.0 == name).map(|s| s.1)
}
fn alias<'a>(t: &[(&'static str, &'static str)], k: &'a str) -> &'a str {
    t.iter().find(|a| !a.0.is_empty() && a.0 == k).map(|a| a.1).unwrap_or(k)
}

pub fn norm(v: &str) -> String {
    v.trim().to_lowercase().replace([' ', '-'], "_")
}

/// A 6-colour ramp (dark -> light) for an LPC hair key, a colour word or #hex; None when unknown.
pub fn ramp(key: &str) -> Option<Vec<Rgb>> {
    if key.starts_with('#') {
        let ok = key.len() == 7 && key[1..].chars().all(|c| c.is_ascii_hexdigit());
        return if ok { Some(W::ramp(key)) } else { None };
    }
    lpc::ramp("hair", key).or_else(|| {
        if W::named(key).is_some() || F::extra(key).is_some() { Some(W::ramp(F::extra(key).unwrap_or(key))) } else { None }
    })
}

#[derive(Clone, Debug, Default, PartialEq)]
pub struct Parsed {
    pub hair: Option<(String, Option<String>)>,
    pub beard: Option<(String, Option<String>)>,
    pub mustache: Option<(String, Option<String>)>,
    pub ignored: Vec<String>,
}

fn partition(s: &str) -> (&str, &str) {
    match s.find(':') {
        Some(i) => (&s[..i], &s[i + 1..]),
        None => (s, ""),
    }
}

/// Tags -> hair / beard / mustache (style, colour); a bad tag of those keys is reported.
pub fn parse(tags: &[String]) -> Parsed {
    let mut out = Parsed::default();
    for tag in tags {
        let (key, val) = partition(tag);
        let key = norm(key);
        if !["hair", "beard", "mustache"].contains(&key.as_str()) {
            continue;
        }
        let (st, col) = partition(val);
        let col = if col.trim().starts_with('#') { col.trim().to_string() } else { norm(col) };
        let st = norm(st);
        let st = match key.as_str() {
            "hair" => alias(&ALIAS, &st).to_string(),
            "beard" => alias(&BEARD_ALIAS, &st).to_string(),
            _ => alias(&MUSTACHE_ALIAS, &st).to_string(),
        };
        let known = match key.as_str() {
            "hair" => style(&st).is_some(),
            "beard" => BEARDS.contains(&st.as_str()),
            _ => MUSTACHES.contains(&st.as_str()),
        };
        let slot = match key.as_str() {
            "hair" => &mut out.hair,
            "beard" => &mut out.beard,
            _ => &mut out.mustache,
        };
        if key == "hair" && col.is_empty() && ramp(&st).is_some() {
            let s0 = slot.as_ref().map(|h| h.0.clone()).unwrap_or_else(|| "short".into());
            *slot = Some((s0, Some(st)));
        } else if st == "bald" || st == "none" {
            *slot = None;
        } else if known && (col.is_empty() || ramp(&col).is_some()) {
            *slot = Some((st, if col.is_empty() { None } else { Some(col) }));
        } else {
            out.ignored.push(tag.clone());
        }
    }
    out
}

// ---------------------------------------------------------------- the skull, per head drawing

type P = (i32, i32);

pub fn head_of(spec: &lpc::Spec) -> Option<String> {
    spec.parts.iter().find(|s| lpc::part(&s.item)["type"].as_str() == Some("head")).map(|s| s.item.clone())
}

/// The opaque pixels of a head sheet frame, row-major (Python's _pix order).
pub fn pix(base: &str, row: &str, di: usize, col: usize) -> Arc<Vec<(P, Rgb)>> {
    static C: OnceLock<Mutex<HashMap<(String, String, usize, usize), Arc<Vec<(P, Rgb)>>>>> = OnceLock::new();
    let c = C.get_or_init(Default::default);
    let k = (base.to_string(), row.to_string(), di, col);
    if let Some(v) = c.lock().unwrap().get(&k) {
        return v.clone();
    }
    let mut v = vec![];
    if let Some(f) = lpc::crop(&format!("{base}{row}.png"), col * 64, di * 64, 64) {
        for y in 0..64 {
            for x in 0..64 {
                let p = f[y * 64 + x];
                if p[3] != 0 {
                    v.push(((x as i32, y as i32), [p[0], p[1], p[2]]));
                }
            }
        }
    }
    let v = Arc::new(v);
    c.lock().unwrap().insert(k, v.clone());
    v
}

#[derive(Clone, Debug)]
pub struct Geom {
    pub px: HashSet<P>,
    pub t: i32,
    pub b: i32,
    pub e: i32,
    pub eb: i32,
    pub rows: HashMap<i32, (i32, i32)>,
    pub cx: i32,
    pub w: i32,
    pub f: i32,
    pub d: &'static str,
    pub ear: i32,
    pub chin: i32,
}

fn dir_static(d: &str) -> &'static str {
    lpc::DIRS.iter().find(|x| **x == d).copied().unwrap_or("down")
}
fn dir_i(d: &str) -> usize {
    lpc::DIRS.iter().position(|x| *x == d).unwrap_or(2)
}

/// The skin ramp painted in this head sheet (its part's main recolour channel).
fn skin_src(base: &str) -> Vec<Rgb> {
    let found = lpc::items().iter().map(|i| lpc::part(i)).find(|p| {
        p["type"].as_str() == Some("head") && p["recolor"].as_array().is_some_and(|a| !a.is_empty())
            && p["layers"].as_array().is_some_and(|a| !a.is_empty())
            && p["layers"][0]["paths"].as_object().is_some_and(|o| o.values().any(|v| v.as_str() == Some(base)))
    });
    let p = found.unwrap_or_else(|| lpc::part("heads_human_male"));
    lpc::source_ramp(&p["recolor"][0]).unwrap_or_default()
}

/// The skull of one head drawing (walk, frame 0) facing d.
pub fn geom(base: &str, d: &str) -> Option<Arc<Geom>> {
    static C: OnceLock<Mutex<HashMap<(String, String), Option<Arc<Geom>>>>> = OnceLock::new();
    let c = C.get_or_init(Default::default);
    let k = (base.to_string(), d.to_string());
    if let Some(v) = c.lock().unwrap().get(&k) {
        return v.clone();
    }
    let g = geom_uncached(base, d).map(Arc::new);
    c.lock().unwrap().insert(k, g.clone());
    g
}

fn geom_uncached(base: &str, d: &str) -> Option<Geom> {
    let px = pix(base, "walk", dir_i(d), 0);
    if px.is_empty() {
        return None;
    }
    let src = skin_src(base);
    let mut ys: Vec<i32> = px.iter().map(|((_, y), _)| *y).collect::<HashSet<_>>().into_iter().collect();
    ys.sort();
    let b = *ys.last().unwrap();
    let mut xs: Vec<i32> = px.iter().map(|((x, _), _)| *x).collect();
    xs.sort();
    let mx = xs[xs.len() / 2];
    let t = px.iter().filter(|((x, _), _)| (x - mx).abs() <= 2).map(|((_, y), _)| *y).min().unwrap();
    let face_px: Vec<P> = px.iter().filter(|((x, y), c)| {
        *y as f64 > t as f64 + (b - t) as f64 * 0.3 && ((x - mx).abs() as f64) <= (xs[xs.len() - 1] - xs[0]) as f64 / 3.0
            && !src.iter().any(|s| (0..3).map(|i| (c[i] as i32 - s[i] as i32).abs()).max().unwrap() <= 1)
    }).map(|(p, _)| *p).collect();
    let eye: Vec<i32> = if face_px.len() < px.len() / 4 {
        let mut e: Vec<i32> = face_px.iter().map(|p| p.1).collect();
        e.sort();
        e
    } else {
        vec![]
    };
    let mut rows: HashMap<i32, (i32, i32)> = HashMap::new();
    for ((x, y), _) in px.iter() {
        let r = rows.entry(*y).or_insert((*x, *x));
        r.0 = r.0.min(*x);
        r.1 = r.1.max(*x);
    }
    let mut wide = None;
    for y in &ys {
        if *y >= t {
            let s = rows[y];
            if wide.is_none_or(|w: (i32, i32)| s.1 - s.0 > w.1 - w.0) {
                wide = Some(s);
            }
        }
    }
    let wide = wide.unwrap();
    let (e, eb, chin);
    if d == "up" || eye.is_empty() {
        let dn = if d == "up" { geom(base, "down") } else { None };
        e = match &dn { Some(dn) => t + (dn.e - dn.t), None => t + pyround((b - t) as f64 * 0.55) as i32 };
        eb = e + 4;
        chin = match &dn { Some(dn) => t + (dn.b - dn.t), None => b };
    } else {
        e = eye[0] - 2;
        eb = eye[eye.len() - 1];
        chin = b;
    }
    let f = match d { "right" => 1, "left" => -1, _ => 0 };
    let cx = (wide.0 + wide.1).div_euclid(2);
    let w = wide.1 - wide.0 + 1;
    Some(Geom { px: px.iter().map(|(p, _)| *p).collect(), t, b, e, eb, rows, cx, w, f, d: dir_static(d),
                ear: cx - f * pyround(w as f64 * 0.22) as i32, chin })
}

/// (head drawing direction, dx, dy) that reproduces this frame's head layer best; None when it has no head.
pub fn match_(base: &str, row: &str, direction: &str, col: usize) -> Option<(&'static str, i32, i32)> {
    static C: OnceLock<Mutex<HashMap<(String, String, String, usize), Option<(&'static str, i32, i32)>>>> = OnceLock::new();
    let c = C.get_or_init(Default::default);
    let k = (base.to_string(), row.to_string(), direction.to_string(), col);
    if let Some(v) = c.lock().unwrap().get(&k) {
        return *v;
    }
    let r = match_uncached(base, row, direction, col);
    c.lock().unwrap().insert(k, r);
    r
}

fn match_uncached(base: &str, row: &str, direction: &str, col: usize) -> Option<(&'static str, i32, i32)> {
    let di = if lpc::one_row(row) { 0 } else { dir_i(direction) };
    let pl = pix(base, row, di, col);
    if pl.is_empty() {
        return None;
    }
    let px: HashMap<P, Rgb> = pl.iter().copied().collect();
    let (xmin, xmax) = (px.keys().map(|p| p.0).min().unwrap(), px.keys().map(|p| p.0).max().unwrap());
    let (ymin, ymax) = (px.keys().map(|p| p.1).min().unwrap(), px.keys().map(|p| p.1).max().unwrap());
    let mut best: Option<(i32, &'static str, i32, i32)> = None;
    let mut order = vec![dir_static(direction)];
    order.extend(lpc::DIRS.iter().copied().filter(|x| *x != direction));
    for d in order {
        let cl = pix(base, "walk", dir_i(d), 0);
        if cl.is_empty() {
            continue;
        }
        let can: HashMap<P, Rgb> = cl.iter().copied().collect();
        let (cxmin, cxmax) = (can.keys().map(|p| p.0).min().unwrap(), can.keys().map(|p| p.0).max().unwrap());
        let (cymin, cymax) = (can.keys().map(|p| p.1).min().unwrap(), can.keys().map(|p| p.1).max().unwrap());
        let dx0 = (xmin + xmax - cxmin - cxmax).div_euclid(2);
        let dy0 = if ymin == 0 { ymax - cymax } else { ymin - cymin };
        for dy in dy0 - 2..dy0 + 3 {
            for dx in dx0 - 2..dx0 + 3 {
                let mut err = can.iter().filter(|(&(x, y), c)| px.get(&(x + dx, y + dy)) != Some(c)).count() as i32;
                err += px.keys().filter(|&&(x, y)| !can.contains_key(&(x - dx, y - dy))).count() as i32;
                if best.is_none_or(|b| err < b.0 - if d != direction { 4 } else { 0 }) {
                    best = Some((err, d, dx, dy));
                }
            }
        }
    }
    best.map(|b| (b.1, b.2, b.3))
}

// ---------------------------------------------------------------- drawing

fn h(x: i32, y: i32, k: i32) -> i64 {
    ((x as i64 * 73856093) ^ (y as i64 * 19349663) ^ (k as i64 * 83492791)) & 0xFFFF
}

fn disc(cx: f64, cy: f64, rx: f64, ry: f64) -> HashSet<P> {
    let mut s = HashSet::new();
    for y in (cy - ry).floor() as i32..=(cy + ry).ceil() as i32 {
        for x in (cx - rx).floor() as i32..=(cx + rx).ceil() as i32 {
            let (a, b) = ((x as f64 - cx) / rx, (y as f64 - cy) / ry);
            if a * a + b * b <= 1.0 {
                s.insert((x, y));
            }
        }
    }
    s
}

fn grow(mut s: HashSet<P>, n: i32, ok: &dyn Fn(i32, i32) -> bool) -> HashSet<P> {
    for _ in 0..n {
        let mut add = vec![];
        for &(x, y) in &s {
            for (dx, dy) in [(1, 0), (-1, 0), (0, -1), (1, -1), (-1, -1)] {
                if ok(x + dx, y + dy) {
                    add.push((x + dx, y + dy));
                }
            }
        }
        s.extend(add);
    }
    s
}

fn tail(x0: f64, y0: i32, length: i32, w0: f64, w1: f64, lean: f64, swing: f64) -> HashSet<P> {
    let mut out = HashSet::new();
    for i in 0..length {
        let t = i as f64 / (length - 1).max(1) as f64;
        let x = x0 + lean * i as f64 + swing * t * t;
        let hw = (w0 + (w1 - w0) * t) / 2.0;
        for xx in (x - hw + 0.5).floor() as i32..=(x + hw + 0.5).floor() as i32 {
            out.insert((xx, y0 + i));
        }
    }
    out
}

fn tops_of(s: &HashSet<P>) -> HashMap<i32, i32> {
    let mut tops = HashMap::new();
    for &(x, y) in s {
        let t = tops.entry(x).or_insert(99);
        *t = y.min(*t);
    }
    tops
}

pub type Kinds = HashMap<P, char>;

/// -> (front {(x, y): kind}, back pixels, hanging pixels) for a style on a skull facing g.d.
pub fn hair_shape(st: &St, g: &Geom, phase: f64) -> (Kinds, HashSet<P>, HashSet<P>) {
    let (t, b, e, cx, w, f, d) = (g.t, g.b, g.e, g.cx, g.w, g.f, g.d);
    let (rows, skull) = (&g.rows, &g.px);
    let half = w as f64 / 2.0;
    let ear = g.ear;
    let sway = pyround(phase * if f == 0 { 1.5 } else { 1.0 }) as i32;
    let lag = -f * if phase != 0.0 { 1 } else { 0 };
    let mut face = HashSet::new();
    let hl = e - st.fr;
    let mut cap = HashSet::new();
    for &(x, y) in skull {
        if y < t {
            continue;
        }
        let (l, r) = rows[&y];
        if d == "down" {
            let mut line = hl + if st.part != 0 && x < cx - 2 { 1 } else { 0 } - if st.part != 0 && x > cx + 3 { 1 } else { 0 };
            if st.crown == "recede" {
                line = hl - if (x - cx).abs() > 2 { 2 } else { 0 };
            }
            let temple = (x <= l + 1 || x >= r - 1) && st.crown != "recede";
            if y < line || (temple && y < e + 2) { cap.insert((x, y)); } else { face.insert((x, y)); }
        } else if d == "up" {
            let edge = (x <= l + 1 || x >= r - 1) && e - 1 <= y && y <= e + 3;
            if (y < b - 2 && !edge) || (st.hang != 0 && !edge && y < b) {
                cap.insert((x, y));
            }
        } else {
            let front = (x - cx) * f > 0;
            let on_ear = (x - ear).abs() <= 1 && e - 1 <= y && y <= e + 4;
            if on_ear {
                face.insert((x, y));
            } else if (front && (y < hl - if st.crown == "recede" { 1 } else { 0 } || ((x - ear).abs() == 2 && y < e + 2)))
                || (!front && (x - ear) * f < 0 && y < b - 2) || (!front && y < e - 1) {
                cap.insert((x, y));
            } else {
                face.insert((x, y));
            }
        }
    }
    let mut kind: Kinds = cap.iter().map(|p| (*p, 'h')).collect();
    if !st.sides.is_empty() || st.crown == "strip" {
        let keep = if st.crown == "strip" { 3 } else { 3.max(pyround(half * 0.55) as i32) };
        for &(x, y) in &cap {
            let far = if d == "down" || d == "up" {
                (x - cx).abs() > keep || (d == "up" && !st.sides.is_empty() && y > if st.flat { t + 5 } else { e - 3 })
            } else {
                y > t + if st.crown == "strip" { 2 } else { 4 }
            };
            if far {
                kind.insert((x, y), 's');
            }
        }
    }
    let mut hair: HashSet<P> = kind.iter().filter(|(_, k)| **k == 'h').map(|(p, _)| *p).collect();
    let below = if st.hang == 0 { e - 1 } else { e + 1 };
    let ok = |x: i32, y: i32| !skull.contains(&(x, y)) && y < below && (0..64).contains(&x) && (0..64).contains(&y);
    if st.tex == "curl" && st.vol >= 4 {
        let cloud = disc(cx as f64 + 0.5 * f as f64, (t + e) as f64 / 2.0 - 1.0, half + st.vol as f64 - 0.5,
                         (e - t) as f64 / 2.0 + st.vol as f64 - 0.5);
        for p in cloud {
            if !face.contains(&p) && (!skull.contains(&p) || cap.contains(&p)) {
                hair.insert(p);
            }
        }
    } else {
        hair = grow(hair, st.vol, &ok);
    }
    if st.jag != 0 {
        let edge: Vec<P> = hair.iter().filter(|&&(x, y)| !hair.contains(&(x, y + 1)) && !face.contains(&(x, y + 1)) && h(x, y, 0) % 3 == 0)
            .map(|&(x, y)| (x, y + 1)).collect();
        if st.jag > 1 {
            for p in edge {
                if (0..64).contains(&p.1) {
                    hair.insert(p);
                }
            }
        }
        let rm: Vec<P> = hair.iter().filter(|&&(x, y)| !hair.contains(&(x, y - 1)) && h(x, y, 5) % 4 == 0).copied().collect();
        for p in rm {
            hair.remove(&p);
        }
    }
    if st.crown == "strip" {
        let tops = tops_of(&hair);
        for (&x, &y0) in &tops {
            let n;
            if d == "down" || d == "up" {
                if (x - cx).abs() > 3 {
                    continue;
                }
                n = st.top - ((x - cx).abs() == 3) as i32 - (x - cx).rem_euclid(2);
            } else {
                n = st.top - [0, 1, 2][(x - cx).rem_euclid(3) as usize] - if (x - cx) * f > 2 { 1 } else { 0 };
            }
            for i in 1..=n.max(1) {
                hair.insert((x - if i > 3 { f } else { 0 }, y0 - i));
            }
        }
        hair = grow(hair, 1, &|x, y| !skull.contains(&(x, y)) && (d == "left" || d == "right" || (x - cx).abs() <= 4));
    } else if st.flat {
        let tops = tops_of(&hair);
        let keep = 3.max(pyround(half * 0.6) as i32);
        for (&x, &y0) in &tops {
            if (x - cx).abs() <= keep || d == "left" || d == "right" {
                for y in t - st.top..y0 {
                    hair.insert((x, y));
                }
            }
        }
    } else if st.top != 0 {
        let tops = tops_of(&hair);
        for (&x, &y0) in &tops {
            if st.crown == "strip" && (d == "down" || d == "up") && (x - cx).abs() > 2 {
                continue;
            }
            let mut n;
            if st.tex == "spike" {
                let k = if d != "up" { (x - cx - f * 2).rem_euclid(4) } else { (x - cx).rem_euclid(4) };
                n = if st.crown != "strip" || !(d == "down" || d == "up") {
                    st.top - if k == 0 { 0 } else if k == 1 || k == 3 { 2 } else { 4 }
                } else {
                    st.top - (x - cx).abs().div_euclid(2)
                };
                n -= if d == "down" || d == "up" { 0 } else if (x - cx) * f > 0 { 1 } else { 0 };
            } else {
                n = if ((x - cx).abs() as f64) < half - 1.0 { st.top } else { st.top - 1 };
            }
            for i in 1..=n.max(0) {
                hair.insert((x - if st.tex == "spike" && i > 2 { f } else { 0 }, y0 - i));
            }
        }
    }
    let (mut back, mut hang) = (HashSet::new(), HashSet::new());
    if st.hang != 0 {
        let bot = e + st.hang;
        let width = half + st.vol as f64 + 0.5;
        let dflt = (cx - half as i32, cx + half as i32);
        let lock = bot.min(b + 3 + 0.max((st.hang - 11).div_euclid(2)));   // front locks: past the shoulder for long hair
        let bxm = if f > 0 { rows.values().map(|r| r.0).min().unwrap_or(cx) }   // the back-most skull column
                  else if f < 0 { rows.values().map(|r| r.1).max().unwrap_or(cx) } else { cx };
        for y in e - 2..=bot {
            let tt = (y - e) as f64 / st.hang.max(1) as f64;
            let dx = pyround(sway as f64 * tt.max(0.0)) as i32;
            let taper = if y >= bot - 1 { 1.5 } else { 0.0 };
            let fall = 0.max(y - b) as f64 / 1.max(bot - b) as f64;   // 0 at the jaw -> 1 at the tips: the mass narrows
            if d == "down" {
                for x in (cx as f64 - width + taper).floor() as i32..=(cx as f64 + width - taper).ceil() as i32 {
                    if !skull.contains(&(x, y)) {
                        back.insert((x + dx, y));
                    }
                }
                if e <= y && y <= lock {
                    for side in [-1, 1] {
                        let r = *rows.get(&y.min(b - 3)).unwrap_or(&dflt);
                        let edge_x = if side < 0 { r.0 } else { r.1 };
                        let n = 2 + st.vol - i32::from(y >= b + 2) - i32::from(lock > b + 3 && y >= lock - 1);
                        for k in 0..n {
                            hang.insert((edge_x + side * k + dx, y));
                        }
                    }
                }
            } else if d == "up" {
                let nw = width - 2.5 * fall - taper - if y == bot { 1.0 } else { 0.0 };
                for x in (cx as f64 - nw).floor() as i32..=(cx as f64 + nw).ceil() as i32 {
                    hang.insert((x + dx, y));
                }
            } else if y <= b {
                let bx = if y < e {
                    let r = *rows.get(&y.max(t).min(b)).unwrap_or(&dflt);
                    if f > 0 { r.0 } else { r.1 }
                } else { bxm };
                for x in bx.min(ear) - 1..bx.max(ear) + 2 {
                    let xx = x - f * pyround(tt.max(0.0) * 2.0) as i32 + pyround(lag as f64 * tt.max(0.0) * 2.0) as i32 + dx;
                    if (x - ear) * f <= 0 {
                        hang.insert((xx, y));
                    }
                }
            } else {
                let wv = 2.max(pyround(((ear - bxm).abs() + 3) as f64 * (1.0 - 0.45 * fall)) as i32 - i32::from(y >= bot - 1));
                let out = bxm - f * (2 + pyround(tt.max(0.0) * 2.0) as i32) + pyround(lag as f64 * tt.max(0.0) * 2.0) as i32 + dx;
                for k in 0..wv {
                    back.insert((out + f * k, y));
                }
            }
        }
        hang.retain(|p| !face.contains(p));
    }
    let tl = st.tail;
    if tl == "pony" || tl == "braid" || tl == "high" {
        let (y0, n) = if tl == "high" { (t + 3, 16) } else { (e + 2, if tl == "pony" { 14 } else { 17 }) };
        let wd = if tl != "braid" { (4.5, 2.5) } else { (4.0, 3.0) };
        if d == "up" {
            hang.extend(tail(cx as f64, y0, n, wd.0, wd.1, 0.0, sway as f64));
            hair.extend(disc(cx as f64, y0 as f64, 1.6, 1.2));
        } else if d == "down" {
            back.extend(tail(cx as f64, y0, n, wd.0, wd.1, 0.0, sway as f64));
            if tl == "high" {
                hair.extend(disc(cx as f64, (t - 1) as f64, 1.5, 1.1));
            }
        } else {
            let r = rows[&y0.max(t).min(b)];
            let bx = if f > 0 { r.0 } else { r.1 };
            let out = if tl != "high" { 2 } else { 3 };
            let knot = disc((bx - f) as f64, y0 as f64, 1.6, 1.6);
            let tl_ = tail((bx - f * out) as f64, y0 + 1, n - 2, wd.0, wd.1, -f as f64 * if tl == "high" { 0.15 } else { 0.05 },
                           (lag * 2 + sway) as f64);
            hair.extend(knot);
            hang.extend(tl_);
        }
    } else if tl == "twin" || tl == "pig" {
        let (n, y0) = if tl == "twin" { (15, e - 2) } else { (8, e) };
        for side in [-1i32, 1] {
            let mut x0 = cx as f64 + side as f64 * (half + 1.0);
            let sv = d == "left" || d == "right";
            if sv && side != -f {
                continue;
            }
            if sv {
                x0 = (g.ear - f * 2) as f64;
            }
            let tt = tail(x0, y0 + 1, n, 4.5, 3.0, if !sv { side as f64 * 0.08 } else { -f as f64 * 0.1 }, sway as f64);
            hair.extend(disc(x0, y0 as f64, 1.5, 1.5));
            hang.extend(tt);
        }
    }
    if st.knot == "bun" {
        if d == "up" {
            hair.extend(disc(cx as f64, (e - 3) as f64, 3.2, 2.8));
        } else if d == "down" {
            back.extend(disc(cx as f64, (t - 1) as f64, 3.5, 3.0));
        } else {
            let r = rows[&(e - 3)];
            hair.extend(disc((if f > 0 { r.0 } else { r.1 } - f) as f64, (e - 4) as f64, 3.0, 2.8));
        }
    } else if st.knot == "top" {
        hair.extend(disc((cx + if d == "down" || d == "up" { 0 } else { -f }) as f64, (t - 2) as f64, 2.6, 2.2));
        hair.extend(disc((cx - f) as f64, t as f64, 1.2, 1.0));
    } else if st.knot == "crown" {
        let all: Vec<P> = skull.union(&hair).copied().collect();
        for (x, y) in all {
            let mid = if d == "down" { hl - 3 } else if d == "up" { e - 2 } else { hl - 3 + pyround((x - cx) as f64 * -f as f64 * 0.35) as i32 };
            if (y - mid).abs() <= 1 {
                for xx in [x - 1, x, x + 1] {
                    if !face.contains(&(xx, y)) || d == "down" {
                        hair.insert((xx, y));
                        kind.insert((xx, y), 'c');
                    }
                }
            }
        }
    }
    if tl == "mane" {
        if d == "up" {
            hang.extend(tail(cx as f64, t + 1, b - t + 6, 8.0, 5.0, 0.0, sway as f64));
        } else if d == "left" || d == "right" {
            let e2 = (e + 2).min(b);
            for y in t + 1..b + 2 {
                let bx = if y <= e2 {
                    let r = rows[&y];
                    if f > 0 { r.0 } else { r.1 }
                } else {
                    let r = rows[&e2];
                    (if f > 0 { r.0 } else { r.1 }) + f * 2.min((y - e2).div_euclid(3))
                };
                let n = 3 + (h(0, y, 3) % 2) as i32;
                for k in -1..n - 1 {
                    hang.insert((bx + f * k, y));
                }
            }
        }
        hang.retain(|p| !face.contains(p));
        kind.retain(|_, k| *k != 's');
        hair.retain(|p| kind.get(p).copied().unwrap_or('h') != 's');
    }
    let mut front: Kinds = HashMap::new();
    for p in hair.union(&hang) {
        let k = kind.get(p).copied().unwrap_or('h');
        let k = if tl == "braid" && hang.contains(p) { 'b' } else if hang.contains(p) && !hair.contains(p) { 't' } else { k };
        front.insert(*p, k);
    }
    if st.tex == "stubble" {
        for v in front.values_mut() {
            *v = 's';
        }
    }
    back.retain(|p| !front.contains_key(p));
    (front, back, hang)
}

/// {(x, y): kind} for a beard ("beard") or mustache on a skull; nothing from behind.
pub fn beard_shape(style: &str, g: &Geom, kind_: &str) -> Kinds {
    let (t, b, e, eb, cx, w, f, d) = (g.t, g.b, g.e, g.eb, g.cx, g.w, g.f, g.d);
    let _ = t;
    let (rows, skull) = (&g.rows, &g.px);
    let mut out = Kinds::new();
    if d == "up" {
        if kind_ == "mustache" || !["full", "long", "braided"].contains(&style) {
            return out;
        }
        let flare = match style { "full" => 0.5, "long" => 1.5, _ => 1.0 };
        for i in -5..-1 {
            let hw = w as f64 / 2.0 + flare - if i == -2 { 1.0 } else { 0.0 };
            for x in (cx as f64 - hw).floor() as i32..=(cx as f64 + hw).ceil() as i32 {
                if !skull.contains(&(x, g.chin + i)) {
                    out.insert((x, g.chin + i), 'h');
                }
            }
        }
        return out;
    }
    if kind_ == "mustache" {
        let span = match style { "thin" => (3, 1), "full" => (3, 2), "handlebar" => (4, 1), _ => (4, 3) };
        let y0 = eb + 2;
        let xs: Vec<i32> = if d == "down" {
            (cx - span.0 + 1..cx + span.0 + 1).collect()
        } else if f > 0 {
            (rows[&y0].1 - 3..rows[&y0].1 + 1).collect()
        } else {
            (rows[&y0].0..rows[&y0].0 + 4).collect()
        };
        for &x in &xs {
            for y in y0..y0 + span.1 {
                out.insert((x, y), 'h');
            }
        }
        if style == "handlebar" || style == "walrus" {
            let (mn, mx) = (*xs.iter().min().unwrap(), *xs.iter().max().unwrap());
            let ends: Vec<i32> = if d == "down" { vec![mn, mx] } else if f > 0 { vec![mx] } else { vec![mn] };
            for x in ends {
                let sg = if x > cx { 1 } else { -1 };
                out.insert((x + sg * (style == "handlebar") as i32, y0 + span.1), 'h');
                if style == "handlebar" {
                    out.insert((x + sg, y0 - 1), 'h');
                }
            }
        }
        return out;
    }
    let fx = |x: i32| d == "down" || (x - g.ear) * f > 1;
    let top = if style != "goatee" { eb + 1 } else { eb + 3 };
    for &(x, y) in skull {
        if y >= top && fx(x) && (style != "goatee" || (x - cx).abs() <= 2) {
            out.insert((x, y), if style == "stubble" { 's' } else { 'h' });
        }
    }
    if d == "down" {
        for &(x, y) in skull {
            let (l, r) = rows[&y];
            if style != "goatee" && style != "stubble" && e + 1 <= y && y < top && (x <= l + 1 || x >= r - 1) {
                out.insert((x, y), 'h');
            }
        }
    }
    let length = match style { "stubble" => 0, "short" => 1, "full" => 3, "long" => 9, "braided" => 10, _ => 3 };
    let mut hw0 = if d == "down" { w as f64 / 2.0 - 2.0 } else { 3.0 };
    if style == "goatee" {
        hw0 = 1.6;
    }
    let fc = if d == "down" { cx } else {
        let r = rows[&(b - 1)];
        (if f > 0 { r.1 } else { r.0 }) - f * 3
    } as f64;
    for i in 1..=length {
        let tt = i as f64 / length.max(1) as f64;
        let hw = if style != "braided" { hw0 * (1.0 - 0.75 * tt) } else if i <= 2 { hw0 * (1.0 - tt) } else { 1.5 };
        for x in (fc - hw).floor() as i32..=(fc + hw).ceil() as i32 {
            out.insert((x, b - 1 + i), if style == "braided" && i > 2 { 'b' } else { 'h' });
        }
    }
    out
}

// ---------------------------------------------------------------- colour

/// {(x, y): kind} -> {(x, y): rgba}: outline, shade by depth, strands, a highlight band along the crown.
pub fn paint(px: &Kinds, r: &[Rgb], g: &Geom, back: bool, tex: &str) -> PixMap {
    let mut out = PixMap::new();
    let mut tops: HashMap<i32, i32> = HashMap::new();
    for &(x, y) in px.keys() {
        let t = tops.entry(x).or_insert(99);
        *t = y.min(*t);
    }
    let (cx, f, t) = (g.cx, g.f, g.t);
    let lit = |x: i32| if f != 0 { (x - cx) * f > -2 } else { x <= cx + 1 };
    for (&(x, y), &k) in px {
        if k == 's' {
            let c = if (x + y).rem_euclid(2) != 0 { [r[1][0], r[1][1], r[1][2], 150] } else { [r[2][0], r[2][1], r[2][2], 110] };
            out.insert((x, y), c);
            continue;
        }
        let mut i: usize;
        if [(1, 0), (-1, 0), (0, 1), (0, -1)].iter().any(|(dx, dy)| !px.contains_key(&(x + dx, y + dy))) {
            i = 0;
        } else {
            let dt = y - tops[&x];
            i = 3;
            if tex == "curl" {
                let (u, v) = ((x + y.div_euclid(3).rem_euclid(2) * 2).rem_euclid(3), y.rem_euclid(3));
                let tb = [[3, 4, 3], [4, 3, 2], [2, 2, 3]];
                i = (tb[v as usize][u as usize] - if lit(x) || v != 0 { 0 } else { 1 }) as usize;
            } else if tex == "dread" {
                i = if x.rem_euclid(3) == 2 { 1 } else if (y + x).rem_euclid(3) == 0 { 4 } else { 3 };
            } else if k == 'c' {
                i = [1, 3, 4, 5][(x + y).rem_euclid(4) as usize];
            } else if k == 'b' {
                let q = (y + (x - cx).abs()).rem_euclid(3);
                i = if q == 0 { 1 } else if q == 1 { 4 } else { 3 };
            } else {
                let sl = if k == 't' { 0.0 } else { (if x > cx { 0.45 } else { -0.45 }) * if tex == "spike" { 2.0 } else { 1.0 } };
                let wav = if tex == "wave" { pyround((y as f64 * 0.9).sin()) as i32 } else { 0 };
                if ((x as f64 * 1.0 + (y - t) as f64 * sl + wav as f64) as i64).rem_euclid(3) == 0 {
                    i = 2;
                }
                if k != 't' && (dt == 1 || dt == 2) && lit(x) {
                    i = if (x + y).rem_euclid(4) != 0 { 4 } else { 5 };
                } else if k == 't' && (x + wav).rem_euclid(4) == 1 && y.rem_euclid(7) < 4 {
                    i = 4;
                }
            }
            if !(px.contains_key(&(x, y + 1)) && px.contains_key(&(x, y + 2))) && i > 2 {
                i = 2;
            }
        }
        if back {
            i = i.saturating_sub(1);
        }
        out.insert((x, y), [r[i][0], r[i][1], r[i][2], 255]);
    }
    out
}

// ---------------------------------------------------------------- muzzle heads

pub fn muzzle(head: &str, base: &str) -> bool {
    if head.split('_').any(|t| MUZZLE.contains(&t)) {
        return true;
    }
    match (geom(base, "right"), geom(base, "down")) {
        (Some(side), Some(front)) => (side.px.iter().map(|p| p.0).max().unwrap() - side.cx) as f64 / front.w as f64 > 0.52,
        _ => false,
    }
}

// ---------------------------------------------------------------- the entry point

type Canon = Arc<(PixMap, PixMap)>;

fn canon(what: &str, style_: &str, colour: &str, base: &str, d: &str, phase: f64) -> Canon {
    static C: OnceLock<Mutex<HashMap<String, Canon>>> = OnceLock::new();
    let c = C.get_or_init(Default::default);
    let k = format!("{what}|{style_}|{colour}|{base}|{d}|{}", if phase == 0.0 { 0.0 } else { phase });
    if let Some(v) = c.lock().unwrap().get(&k) {
        return v.clone();
    }
    let v = Arc::new(canon_uncached(what, style_, colour, base, d, phase));
    c.lock().unwrap().insert(k, v.clone());
    v
}

fn canon_uncached(what: &str, style_: &str, colour: &str, base: &str, d: &str, phase: f64) -> (PixMap, PixMap) {
    let Some(g) = geom(base, d) else { return Default::default() };
    let r = ramp(colour).or_else(|| ramp("dark_brown")).unwrap();
    if what == "hair" {
        let st = style(style_).unwrap_or(MANE);
        let (front, back, _) = hair_shape(&st, &g, phase);
        let bk: Kinds = back.iter().map(|p| (*p, 't')).collect();
        return (paint(&front, &r, &g, false, st.tex), paint(&bk, &r, &g, true, st.tex));
    }
    (paint(&beard_shape(style_, &g, what), &r, &g, d == "up", "strand"), PixMap::new())
}

pub fn phase(row: &str, col: usize) -> f64 {
    if (row == "walk" || row == "run") && col != 0 {
        pyround_n((2.0 * std::f64::consts::PI * (col as f64 - 1.0) / 8.0).sin(), 2)
    } else {
        0.0
    }
}

/// [(z, {(x, y): rgba})] for this frame, in 64 px frame coordinates (may reach past the edges: clip).
pub fn pixels(p: &Parsed, spec: &lpc::Spec, row: &str, direction: &str, col: usize) -> Vec<(i64, PixMap)> {
    let Some(head) = head_of(spec) else { return vec![] };
    if !lpc::has_row_name(row) {
        return vec![];
    }
    let Some(base) = lpc::part(&head)["layers"][0]["paths"][&spec.body_type].as_str() else { return vec![] };
    let Some((d, dx, dy)) = match_(base, row, direction, col) else { return vec![] };
    let ph = phase(row, col);
    let hcol = p.hair.as_ref().and_then(|h| h.1.clone()).unwrap_or_else(|| "dark_brown".into());
    let mut p = p.clone();
    if muzzle(&head, base) {
        p.hair = p.hair.as_ref().map(|h| ("mane".to_string(), h.1.clone()));
        p.beard = None;
        p.mustache = None;
    }
    let mut out = vec![];
    for (what, z, v) in [("beard", BEARD_Z, &p.beard), ("mustache", MUSTACHE_Z, &p.mustache), ("hair", HAIR_Z, &p.hair)] {
        let Some((st, c)) = v else { continue };
        let cn = canon(what, st, c.as_deref().unwrap_or(&hcol), base, d, ph);
        for (zz, px) in [(z, &cn.0), (BACK_Z, &cn.1)] {
            if !px.is_empty() {
                out.push((zz, px.iter().map(|(&(x, y), c)| ((x + dx, y + dy), *c)).collect::<PixMap>()));
            }
        }
    }
    out.sort_by_key(|q| q.0);
    out
}

/// [(z, 64x64 RGBA)] to stack with the LPC layers by z.
pub fn layers(p: &Parsed, spec: &lpc::Spec, row: &str, direction: &str, col: usize) -> Vec<(i64, Grid)> {
    pixels(p, spec, row, direction, col).into_iter().map(|(z, px)| {
        let mut img = Grid::new(64, 64);
        for ((x, y), c) in px {
            if (0..64).contains(&x) && (0..64).contains(&y) {
                img.set(x as usize, y as usize, c);
            }
        }
        (z, img)
    }).collect()
}

/// hair.compose: the bare body + head with these tags (preview / parity).
pub fn compose(tags: &[String], spec: &lpc::Spec, row: &str, d: &str, col: usize) -> Grid {
    let di = if lpc::one_row(row) { 0 } else { dir_i(d) };
    let mut q: Vec<(i64, Grid)> = vec![];
    for (z, rel, prs, n) in lpc::layers(spec, row) {
        if n == 64 {
            if let Some(mut c) = lpc::crop(&rel, col * n, di * n, n) {
                lpc::recolour(&mut c, &prs);
                q.push((z, Grid::from_frame(64, c)));
            }
        }
    }
    q.extend(layers(&parse(tags), spec, row, d, col));
    q.sort_by_key(|t| t.0);
    let mut img = Grid::new(64, 64);
    for (_, lay) in &q {
        img.over(lay);
    }
    img
}
