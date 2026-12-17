//! Twin of spritegen/face.py: words -> face spec -> pixels on any LPC head frame (pixel-identical).
use crate::lpc;
use crate::util::*;
use crate::weapon as W;
use regex::Regex;
use serde_json::Value;
use std::collections::HashMap;
use std::sync::OnceLock;

pub const HEADS: [&str; 9] = ["heads_human_male", "heads_human_male_small", "heads_human_male_plump", "heads_human_male_gaunt",
    "heads_human_female", "heads_human_female_small", "heads_human_male_elderly", "heads_human_female_elderly",
    "heads_human_elderly_small"];
pub const FACE_Z: i64 = 104;
const WHITE_MIN: i64 = 700;

pub fn anchors() -> &'static Value {
    static A: OnceLock<Value> = OnceLock::new();
    A.get_or_init(|| serde_json::from_str(&std::fs::read_to_string(crate::here().join("face_anchors.json")).unwrap()).unwrap())
}

/// "head/body_type" for the spec's head on its body; other species fall back to the human male head.
pub fn group_of(body: &lpc::Spec) -> String {
    let g = body.parts.iter().map(|s| s.item.as_str()).find(|i| HEADS.contains(i)).unwrap_or(HEADS[0]);
    let key = format!("{g}/{}", body.body_type);
    if anchors().get(&key).is_some() { key } else { format!("{g}/male") }
}

pub type Box4 = [i32; 4];

/// [(side, box)] for the character's own eyes visible in this frame, in Python's dict order.
pub fn eyes(group: &str, row: &str, direction: &str, col: usize) -> Vec<(&'static str, Box4)> {
    let Some(rows) = anchors()[group].get(row).and_then(|r| r.as_array()).filter(|r| !r.is_empty()) else { return vec![] };
    let line = if rows.len() == 1 { &rows[0] } else { &rows[lpc::DIRS.iter().position(|d| *d == direction).unwrap_or(2)] };
    let bx: Vec<Box4> = line.as_array().and_then(|l| l.get(col)).and_then(|b| b.as_array()).map(|bs| {
        bs.iter().map(|b| {
            let a = b.as_array().unwrap();
            [0, 1, 2, 3].map(|i| a[i].as_i64().unwrap() as i32)
        }).collect()
    }).unwrap_or_default();
    if direction == "down" && bx.len() == 2 {
        return vec![("right", bx[0]), ("left", bx[1])];
    }
    if bx.len() == 1 && (direction == "left" || direction == "right") {
        return vec![(if direction == "left" { "left" } else { "right" }, bx[0])];
    }
    vec![]
}

// ---------------------------------------------------------------- words -> spec

#[derive(Clone, Debug, Default, PartialEq)]
pub struct Eye {
    pub state: String, // open | shut | patch
    pub color: Option<String>,
    pub glow: bool,
    pub milky: bool,
    pub scar: bool,
}

#[derive(Clone, Debug, Default)]
pub struct FaceSpec {
    pub left: Eye,
    pub right: Eye,
    pub scar: Vec<String>,
    pub wrinkles: bool,
    pub report: Vec<String>,
}

impl FaceSpec {
    pub fn eye(&self, s: &str) -> &Eye {
        if s == "left" { &self.left } else { &self.right }
    }
    fn eye_mut(&mut self, s: &str) -> &mut Eye {
        if s == "left" { &mut self.left } else { &mut self.right }
    }
}

pub fn colours() -> Vec<&'static str> {
    let mut v: Vec<&str> = W::named_keys().collect();
    v.extend(["gold", "silver", "amber", "violet", "hazel"]);
    v
}
pub fn extra(k: &str) -> Option<&'static str> {
    match k {
        "amber" => Some("#e0a030"),
        "violet" => Some("#9a5ad8"),
        "hazel" => Some("#8a6a3a"),
        "silver" => Some("#c8ccd4"),
        "gold" => Some("#e6b832"),
        _ => None,
    }
}

fn re(p: &str) -> Regex {
    Regex::new(p).unwrap()
}

/// Face words -> spec (eye states, colours, glow, scar sides, wrinkles, report).
pub fn parse(text: &str) -> FaceSpec {
    let t = format!(" {} ", text.to_lowercase().replace('-', " "));
    let mut sp = FaceSpec { left: Eye { state: "open".into(), ..Default::default() },
                            right: Eye { state: "open".into(), ..Default::default() }, ..Default::default() };
    let side = |near: &str| -> Vec<String> {
        let r = re(&format!(r"\b(?P<a>left|right)\b[^,.;]{{0,24}}(?:{near})|(?:{near})[^,.;]{{0,24}}\b(?P<b>left|right)\b"));
        r.captures(&t).map(|c| vec![c.name("a").or(c.name("b")).unwrap().as_str().to_string()]).unwrap_or_default()
    };
    if re(r"\beye ?patch|\bpatch over\b").is_match(&t) {
        let mut ss = side(r"eye ?patch|patch");
        if ss.is_empty() {
            ss = vec!["left".into()];
        }
        for s in ss {
            sp.eye_mut(&s).state = "patch".into();
        }
        sp.report.push("eyepatch".into());
    }
    if re(r"\b(one eyed|one eye|missing (an |one |the |left |right )?eye|lost (an |one |his |her |their )?eye)").is_match(&t) {
        let s = side("eye").into_iter().next().unwrap_or_else(|| "left".into());
        if sp.eye(&s).state == "open" && sp.left.state == "open" && sp.right.state == "open" {
            let e = sp.eye_mut(&s);
            e.state = "shut".into();
            e.scar = true;
        }
        sp.report.push("one-eyed".into());
    }
    if re(r"\bblind\b").is_match(&t) {
        for s in ["left", "right"] {
            let e = sp.eye_mut(s);
            if e.state == "open" {
                e.color = Some("#d8dce0".into());
                e.milky = true;
            }
        }
        sp.report.push("blind".into());
    }
    let mut cs = colours();
    cs.sort_by_key(|c| std::cmp::Reverse(c.len())); // stable, as Python's sorted(reverse=True) on len
    let m = re(&format!(r"\b(glowing |burning |shining )?({})(?: glowing| burning)? eyes?\b", cs.join("|"))).captures(&t);
    if let Some(m) = m {
        let name = m.get(2).unwrap().as_str().to_string();
        let key = extra(&name).map(|x| x.to_string()).unwrap_or(name.clone());
        let glow = m.get(1).is_some() || re(r"\b(glowing|burning|shining)\b").is_match(&t);
        for s in ["left", "right"] {
            let e = sp.eye_mut(s);
            if e.state == "open" {
                e.color = Some(key.clone());
                e.glow = glow;
            }
        }
        sp.report.push(format!("{}{} eyes", if glow { "glowing " } else { "" }, name));
    } else if re(r"\bglowing eyes?\b").is_match(&t) {
        for s in ["left", "right"] {
            let e = sp.eye_mut(s);
            if e.state == "open" {
                e.color = Some("#ffe066".into());
                e.glow = true;
            }
        }
        sp.report.push("glowing eyes".into());
    }
    if re(r"\bscar(red|s)?\b").is_match(&t) && !(sp.left.scar || sp.right.scar) {
        let s = side(r"scar\w*");
        sp.scar = if s.is_empty() { vec!["right".into()] } else { s };
        sp.report.push("scar".into());
    }
    if re(r"\b(old|elderly|aged|wrinkled|wrinkly|haggy|hag|crone|ancient|grizzled)\b").is_match(&t) {
        sp.wrinkles = true;
        sp.report.push("wrinkles".into());
    }
    sp
}

// ---------------------------------------------------------------- drawing

pub fn skin(body: &lpc::Spec) -> Vec<Rgb> {
    let k = lpc::skin_key(&lpc::selections(body)).unwrap_or_else(|| "light".into());
    lpc::ramp("body", &k).or_else(|| lpc::ramp("body", "light")).unwrap()
}

pub fn line(px: &mut PixMap, x0: i32, y0: i32, x1: i32, y1: i32, c: Px, mask: &dyn Fn(i32, i32, &PixMap) -> bool) {
    let n = (x1 - x0).abs().max((y1 - y0).abs()).max(1);
    for i in 0..=n {
        let x = pyround(x0 as f64 + ((x1 - x0) * i) as f64 / n as f64) as i32;
        let y = pyround(y0 as f64 + ((y1 - y0) * i) as f64 / n as f64) as i32;
        if mask(x, y, px) {
            px.insert((x, y), c);
        }
    }
}

fn rgba(c: Rgb, a: u8) -> Px {
    [c[0], c[1], c[2], a]
}

/// (face pixels drawn under the hair, glow pixels drawn over everything) for one 64 px frame.
/// base = the frame's head layers only; sk = the skin ramp (default: the body's LPC key).
pub fn features(sp: &FaceSpec, body: &lpc::Spec, base: &Grid, row: &str, direction: &str, col: usize, sk: Option<&[Rgb]>)
                -> (PixMap, PixMap) {
    let bx = eyes(&group_of(body), row, direction, col);
    let own;
    let sk: &[Rgb] = match sk {
        Some(s) => s,
        None => {
            own = skin(body);
            &own
        }
    };
    let on = |x: i32, y: i32| (0..64).contains(&x) && (0..64).contains(&y) && base.get(x as usize, y as usize)[3] != 0;
    let (mut px, mut glow) = (PixMap::new(), PixMap::new());
    let rgb3 = |x: i32, y: i32| {
        let p = base.get(x as usize, y as usize);
        [p[0], p[1], p[2]]
    };
    for (s, b) in bx {
        let e = sp.eye(s);
        let [x0, y0, x1, y1] = b;
        let mut cells = vec![];
        for y in y0..=y1 {
            for x in x0..=x1 {
                if base.get(x as usize, y as usize)[3] != 0 {
                    cells.push((x, y));
                }
            }
        }
        let eye_px: Vec<(i32, i32)> = cells.iter().copied().filter(|&(x, y)| !sk.contains(&rgb3(x, y))).collect();
        if e.state == "shut" {
            for &(x, y) in &cells {
                if y > y0 {
                    px.insert((x, y), rgba(sk[3], 255));
                }
            }
            let mid = (y0 + y1 + 1).div_euclid(2);
            line(&mut px, x0, mid, x1, mid + 1, rgba(sk[2], 255), &|x, y, _| on(x, y));
        } else if e.state == "patch" {
            let lea = W::ramp("leather");
            let (cx, cy) = ((x0 + x1) as f64 / 2.0, (y0 + y1) as f64 / 2.0);
            let (rx, ry) = ((x1 - x0) as f64 / 2.0 + 0.9, (y1 - y0) as f64 / 2.0 + 0.6);
            for y in y0 - 1..y1 + 2 {
                for x in x0 - 1..x1 + 2 {
                    let (a, bb) = ((x as f64 - cx) / rx, (y as f64 - cy) / ry);
                    let d = a * a + bb * bb;
                    if d <= 1.0 && on(x, y) {
                        let c = if d > 0.6 { lea[0] } else if y as f64 > cy { lea[1] } else { lea[2] };
                        px.insert((x, y), rgba(c, 255));
                    }
                }
            }
            let out = if (s == "left") == (direction != "right") { 1 } else { -1 };
            let ex = if out > 0 { x1 + 1 } else { x0 - 1 };
            if direction == "down" {
                line(&mut px, ex, y0 + 1, ex + 4 * out, y0 - 5, rgba(lea[0], 255), &|x, y, _| on(x, y));
            } else {
                let back = if direction == "left" { 1 } else { -1 };
                line(&mut px, if back > 0 { ex } else { x0 - 1 }, y0, (if back > 0 { x1 } else { x0 }) + 9 * back, y0 - 3,
                     rgba(lea[0], 255), &|x, y, _| on(x, y));
            }
        } else if let Some(color) = &e.color {
            let r = W::ramp(color);
            let cand: Vec<Rgb> = eye_px.iter().map(|&(x, y)| rgb3(x, y))
                .filter(|c| c.iter().map(|&v| v as i64).sum::<i64>() < WHITE_MIN).collect();
            let mut iris = py_set_order(&cand, |c| pyhash_ints(&[c[0] as i64, c[1] as i64, c[2] as i64]));
            iris.sort_by_key(|c| c.iter().map(|&v| v as i64).sum::<i64>());
            let to: HashMap<Rgb, Rgb> = iris.iter().enumerate()
                .map(|(i, c)| (*c, r[if e.glow { (3 + i).min(5) } else { (1 + i * 2).min(5) }])).collect();
            for &(x, y) in &eye_px {
                let c = rgb3(x, y);
                if let Some(t) = to.get(&c) {
                    px.insert((x, y), rgba(*t, 255));
                } else if e.milky || e.glow {
                    px.insert((x, y), rgba(if e.glow { r[5] } else { r[4] }, 255));
                }
            }
            if e.glow {
                let a = [60u8, 95, 130, 95][col % 4];
                for &(x, y) in &eye_px {
                    for (dx, dy) in [(1, 0), (-1, 0)] {
                        let q = (x + dx, y + dy);
                        if !eye_px.contains(&q) && !glow.contains_key(&q) {
                            glow.insert(q, rgba(r[4], a));
                        }
                    }
                }
            }
        }
        if e.scar || sp.scar.iter().any(|x| x == s) {
            let c = if e.state == "shut" { rgba(sk[1], 255) } else { rgba(sk[2], 255) };
            line(&mut px, x0 + 1, y0 - 3, x1 - 1, y1 + 3, c, &|x, y, _| on(x, y));
        }
        if sp.wrinkles && e.state != "patch" {
            let mut out = if (s == "left") == (direction != "right") { 1 } else { -1 };
            if direction != "down" {
                out = if direction == "right" { 1 } else { -1 };
            }
            let ex = if out > 0 { x1 + 1 } else { x0 - 1 };
            for dy in [-1, 1] {
                if on(ex, y0 + 2 + dy) && !px.contains_key(&(ex, y0 + 2 + dy)) {
                    px.insert((ex, y0 + 2 + dy), rgba(sk[2], 255));
                }
            }
            line(&mut px, x0 + 1, y1 + 1, x1 - 1, y1 + 1, rgba(sk[2], 255), &|x, y, p| on(x, y) && !p.contains_key(&(x, y)));
        }
    }
    (px, glow)
}

fn key_magenta(out: &mut Grid) {
    for c in out.px.iter_mut() {
        if c[3] != 0 && c[..3] == lpc::MAGENTA {
            *c = [0; 4];
        }
    }
}

/// A 64 px LPC frame with the generated face: layers up to the head, the face, then the rest.
pub fn frame(body: &lpc::Spec, sp: &FaceSpec, row: &str, direction: &str, col: usize) -> Grid {
    let row = if lpc::has_row_name(row) { row } else { "walk" };
    let di = if lpc::one_row(row) { 0 } else { lpc::DIRS.iter().position(|d| *d == direction).unwrap_or(2) };
    let mut under = Grid::new(64, 64);
    let lays: Vec<_> = lpc::layers(body, row).into_iter().filter(|l| l.3 == 64).collect();
    for (z, rel, prs, _) in &lays {
        if *z < FACE_Z {
            if let Some(mut got) = lpc::crop(rel, col * 64, di * 64, 64) {
                lpc::recolour(&mut got, prs);
                lpc::over(&mut under.px, &got);
            }
        }
    }
    let (px, glow) = features(sp, body, &under, row, direction, col, None);
    let mut out = under.clone();
    for (&(x, y), c) in &px {
        out.set(x as usize, y as usize, *c);
    }
    for (z, rel, prs, _) in &lays {
        if *z >= FACE_Z {
            if let Some(mut got) = lpc::crop(rel, col * 64, di * 64, 64) {
                lpc::recolour(&mut got, prs);
                lpc::over(&mut out.px, &got);
            }
        }
    }
    out.over_map(&glow);
    key_magenta(&mut out);
    out
}
