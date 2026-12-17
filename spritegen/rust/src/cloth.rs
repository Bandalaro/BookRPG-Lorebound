//! Twin of spritegen/cloth.py: TAGS -> clothes drawn in code onto any LPC body frame (pixel-identical).
use crate::face as F;
use crate::lpc;
use crate::util::*;
use crate::weapon as W;
use serde_json::Value;
use std::collections::{HashMap, HashSet};
use std::sync::{Arc, Mutex, OnceLock};

type P = (i32, i32);

fn waist_of(bt: &str) -> i32 {
    match bt {
        "male" | "muscular" => 9,
        "female" | "teen" | "pregnant" => 11,
        "child" => 10,
        _ => 9,
    }
}
/// top style -> (z, sleeve, hem, flare, open front)
pub fn top_def(s: &str) -> Option<(i64, i32, f64, i32, bool)> {
    Some(match s {
        "shirt" => (35, 6, 0.0, 0, false),
        "longsleeve" => (35, 99, 0.0, 0, false),
        "tunic" => (36, 99, 0.42, 5, false),
        "vest" => (45, 0, 0.0, 0, true),
        "robe" => (37, 99, 0.92, 4, false),
        "dress" => (33, 2, 0.9, 2, false),
        "coat" => (55, 99, 0.62, 5, true),
        "cloak" => (85, 0, 0.0, 0, false),
        _ => return None,
    })
}
pub fn bottom_def(s: &str) -> Option<(i64, f64, i32)> {
    Some(match s {
        "pants" => (20, 0.0, 0),
        "shorts" => (20, 0.4, 0),
        "skirt" => (20, 0.5, 3),
        "kilt" => (20, 0.5, 6),
        _ => return None,
    })
}
pub const ARMOUR: [&str; 3] = ["leather", "chain", "plate"];
pub fn feet_z(s: &str) -> Option<i64> {
    Some(match s {
        "boots" => 25,
        "shoes" => 15,
        "sandals" => 15,
        "bare" => 0,
        _ => return None,
    })
}
pub fn extra_z(s: &str) -> Option<i64> {
    Some(match s {
        "belt" => 48,
        "sash" => 49,
        "hood" => 125,
        "trims" => 0,
        _ => return None,
    })
}
const Z_CLOAK_BACK: i64 = 5;
const Z_CHAIN: i64 = 50;
const Z_CUIRASS: i64 = 60;
const Z_PAULDRONS: i64 = 62;
fn default(k: &str) -> Option<&'static str> {
    Some(match k {
        "top" => "#d8cfb4",
        "bottom" => "brown",
        "feet" => "#5a3a22",
        "leather" => "leather",
        "chain" => "iron",
        "plate" => "steel",
        "belt" => "#4a3020",
        "sash" => "crimson",
        "hood" => "#5a4a3a",
        "cloak" => "#4a3a5a",
        _ => return None,
    })
}

// ---------------------------------------------------------------- tags

/// A 6-colour ramp (dark -> light) for a colour word / #hex / LPC ramp key, or None when unknown.
pub fn ramp_of(key: &str) -> Option<Vec<Rgb>> {
    let key = key.trim().to_lowercase();
    let hex = key.len() == 7 && key.starts_with('#') && key[1..].chars().all(|c| c.is_ascii_digit() || ('a'..='f').contains(&c));
    let r = if hex || W::named(&key).is_some() || F::extra(&key).is_some() {
        Some(W::ramp(F::extra(&key).unwrap_or(&key)))
    } else {
        ["cloth", "metal", "wood"].iter().find_map(|m| lpc::ramp(m, &key))
    };
    let r = r?;
    if r.is_empty() {
        return None;
    }
    Some(if r.len() != 6 { (0..6).map(|i| r[(r.len() - 1).min(i * r.len() / 6)]).collect() } else { r })
}

#[derive(Clone, Debug, Default)]
pub struct Outfit {
    pub tops: Vec<(String, String)>, // insertion order kept, a later colour replacing in place
    pub bottom: Option<(String, String)>,
    pub armour: Option<(String, String)>,
    pub feet: Option<(String, String)>,
    pub belt: Option<String>,
    pub sash: Option<String>,
    pub hood: Option<String>,
    pub trims: Option<String>,
}

/// Tags -> (outfit, ignored tags). Later tags win.
pub fn parse(tags: &[String]) -> (Outfit, Vec<String>) {
    let mut o = Outfit::default();
    let mut ignored = vec![];
    for tag in tags {
        let (key, rest) = match tag.find(':') { Some(i) => (&tag[..i], &tag[i + 1..]), None => (tag.as_str(), "") };
        let key = key.trim().to_lowercase();
        let vals: Vec<String> = if rest.is_empty() { vec![] } else {
            rest.split(':').map(|v| v.trim().to_lowercase().replace(' ', "_")).collect()
        };
        let in_table = |v: &str| match key.as_str() {
            "top" => top_def(v).is_some(),
            "bottom" => bottom_def(v).is_some(),
            "armour" | "armor" => ARMOUR.contains(&v),
            "feet" => feet_z(v).is_some(),
            _ => false,
        };
        let is_table = ["top", "bottom", "armour", "armor", "feet"].contains(&key.as_str());
        if is_table && !vals.is_empty() && in_table(&vals[0]) && vals.len() <= 2 && (vals.len() == 1 || ramp_of(&vals[1]).is_some()) {
            let col = vals.get(1).cloned();
            if key == "top" {
                let c = col.unwrap_or_else(|| default(&vals[0]).unwrap_or(default("top").unwrap()).to_string());
                if let Some(e) = o.tops.iter_mut().find(|t| t.0 == vals[0]) {
                    e.1 = c;
                } else {
                    o.tops.push((vals[0].clone(), c));
                }
            } else {
                let k = if key == "armor" { "armour" } else { key.as_str() };
                let c = col.unwrap_or_else(|| default(&vals[0]).or_else(|| default(k)).unwrap_or("").to_string());
                let v = Some((vals[0].clone(), c));
                match k {
                    "bottom" => o.bottom = v,
                    "armour" => o.armour = v,
                    _ => o.feet = v,
                }
            }
        } else if extra_z(&key).is_some() && vals.len() <= 1 && (vals.is_empty() || ramp_of(&vals[0]).is_some())
            && (!vals.is_empty() || key != "trims") {
            let v = Some(vals.first().cloned().unwrap_or_else(|| default(&key).unwrap().to_string()));
            match key.as_str() {
                "belt" => o.belt = v,
                "sash" => o.sash = v,
                "hood" => o.hood = v,
                _ => o.trims = v,
            }
        } else {
            ignored.push(tag.clone());
        }
    }
    (o, ignored)
}

// ---------------------------------------------------------------- regions of the bare body, per frame

fn lum(c: [u8; 4]) -> i64 {
    c[0] as i64 * 3 + c[1] as i64 * 6 + c[2] as i64
}

fn src() -> &'static Vec<i64> {
    static S: OnceLock<Vec<i64>> = OnceLock::new();
    S.get_or_init(|| lpc::source_ramp(&lpc::part("body")["recolor"][0]).unwrap().iter().map(|c| lum([c[0], c[1], c[2], 0])).collect())
}

fn index(c: [u8; 4]) -> u8 {
    let lu = lum(c);
    let s = src();
    let mut best = 0;
    for i in 1..6 {
        if (s[i] - lu).abs() < (s[best] - lu).abs() {
            best = i;
        }
    }
    best as u8
}

fn n4(p: P) -> [P; 4] {
    [(p.0 + 1, p.1), (p.0 - 1, p.1), (p.0, p.1 + 1), (p.0, p.1 - 1)]
}

/// 4-connected pieces of a pixel set, in a fixed order.
fn parts(pts: &HashSet<P>) -> Vec<Vec<P>> {
    let mut sorted: Vec<P> = pts.iter().copied().collect();
    sorted.sort();
    let (mut out, mut seen) = (vec![], HashSet::new());
    for p0 in sorted {
        if seen.contains(&p0) {
            continue;
        }
        let (mut comp, mut stack) = (vec![], vec![p0]);
        seen.insert(p0);
        while let Some(p) = stack.pop() {
            comp.push(p);
            for q in n4(p) {
                if pts.contains(&q) && !seen.contains(&q) {
                    seen.insert(q);
                    stack.push(q);
                }
            }
        }
        out.push(comp);
    }
    out
}

/// A frame's shade indices, row-major order kept.
#[derive(Debug, Default)]
pub struct Idx {
    pub map: HashMap<P, u8>,
    pub keys: Vec<P>,
}

fn px_of(bt: &str, item: &str, row: &str, d: &str, col: usize) -> Arc<Idx> {
    static C: OnceLock<Mutex<HashMap<(String, String, String, String, usize), Arc<Idx>>>> = OnceLock::new();
    let c = C.get_or_init(Default::default);
    let k = (bt.to_string(), item.to_string(), row.to_string(), d.to_string(), col);
    if let Some(v) = c.lock().unwrap().get(&k) {
        return v.clone();
    }
    let spec = lpc::Spec { body_type: bt.into(), parts: vec![lpc::Sel { item: item.into(), ..Default::default() }] };
    let f = lpc::frame_sized(&spec, row, d, col, 64);
    let mut idx = Idx::default();
    for y in 0..64 {
        for x in 0..64 {
            let p = f[y * 64 + x];
            if p[3] != 0 {
                idx.map.insert((x as i32, y as i32), index(p));
                idx.keys.push((x as i32, y as i32));
            }
        }
    }
    let v = Arc::new(idx);
    c.lock().unwrap().insert(k, v.clone());
    v
}

fn ref_head(bt: &str) -> &'static str {
    if bt == "child" { "heads_human_child" } else { "heads_human_male" }
}

fn run(idx: &Idx, ty: i32, hx: i32) -> (i32, i32) {
    let inside = |x: i32| idx.map.get(&(x, ty)).copied().unwrap_or(0) > 0;
    let mut hx = hx;
    if !inside(hx) {
        let mut best: Option<i32> = None;
        for &(x, y) in &idx.keys {
            if y == ty && idx.map[&(x, y)] > 0 && best.is_none_or(|b| (x - hx).abs() < (b - hx).abs()) {
                best = Some(x);
            }
        }
        hx = best.unwrap_or(hx);
    }
    let (mut x0, mut x1) = (hx, hx);
    while inside(x0 - 1) {
        x0 -= 1;
    }
    while inside(x1 + 1) {
        x1 += 1;
    }
    (x0 - 1, x1 + 1)
}

pub fn cols(bt: &str, row: &str) -> usize {
    let spec = lpc::Spec { body_type: bt.into(), parts: vec![lpc::Sel { item: "body".into(), ..Default::default() }] };
    for (_, rel, _, n) in lpc::layers(&spec, row) {
        if let Some(s) = lpc::sheet(&rel) {
            return s.0 / n;
        }
    }
    0
}

struct Base {
    idx: Arc<Idx>,
    hb: i32,
    hcx: i32,
    waist: i32,
    run: (i32, i32),
    legs: HashSet<P>,
}

fn base(bt: &str, item: &str, row: &str, d: &str, col: usize) -> Option<Arc<Base>> {
    static C: OnceLock<Mutex<HashMap<(String, String, String, String, usize), Option<Arc<Base>>>>> = OnceLock::new();
    let c = C.get_or_init(Default::default);
    let k = (bt.to_string(), item.to_string(), row.to_string(), d.to_string(), col);
    if let Some(v) = c.lock().unwrap().get(&k) {
        return v.clone();
    }
    let v = base_uncached(bt, item, row, d, col).map(Arc::new);
    c.lock().unwrap().insert(k, v.clone());
    v
}

fn base_uncached(bt: &str, item: &str, row: &str, d: &str, col: usize) -> Option<Base> {
    let idx = px_of(bt, item, row, d, col);
    if idx.keys.is_empty() {
        return None;
    }
    let head = px_of(bt, ref_head(bt), row, d, col);
    let ys = || idx.keys.iter().map(|p| p.1);
    let hb = if !head.keys.is_empty() { head.keys.iter().map(|p| p.1).max().unwrap() } else { ys().min().unwrap() + 3 };
    let hcx = if !head.keys.is_empty() {
        (head.keys.iter().map(|p| p.0).min().unwrap() + head.keys.iter().map(|p| p.0).max().unwrap()).div_euclid(2)
    } else { 32 };
    let legs = legs_of(bt, row, d, col, &idx, "legs");
    let waist = if !legs.is_empty() { legs.iter().map(|p| p.1).min().unwrap() } else { (hb + waist_of(bt)).min(ys().max().unwrap() - 6) };
    let below: Vec<i32> = idx.keys.iter().filter(|&&(x, y)| waist + 2 <= y && y <= waist + 4 && (legs.is_empty() || legs.contains(&(x, y))))
        .map(|p| p.0).collect();
    let hx = if !below.is_empty() {
        pyround(below.iter().map(|&x| x as i64).sum::<i64>() as f64 / below.len() as f64)
    } else {
        pyround(idx.keys.iter().map(|p| p.0 as i64).sum::<i64>() as f64 / idx.keys.len() as f64)
    } as i32;
    let r = run(&idx, waist - 2, hx);
    Some(Base { idx, hb, hcx, waist, run: r, legs })
}

fn torso_ref(bt: &str, item: &str, row: &str, d: &str) -> Option<(i32, i32)> {
    let mut spans = vec![];
    for c in 0..cols(bt, row) {
        if let Some(b) = base(bt, item, row, d, c) {
            spans.push((b.run.1 - b.run.0, b.run.0 - b.hcx));
        }
    }
    if spans.is_empty() {
        return None;
    }
    let mut ws: Vec<i32> = spans.iter().map(|s| s.0).collect();
    ws.sort();
    let med = ws[spans.len() / 2];
    if (d == "left" || d == "right") && (spans[0].0 - med).abs() <= 2 {
        return Some(spans[0]);
    }
    let mut os: Vec<i32> = spans.iter().filter(|s| s.0 == med).map(|s| s.1).collect();
    os.sort();
    Some((med, os[0]))
}

fn leg_table() -> &'static Value {
    static T: OnceLock<Value> = OnceLock::new();
    T.get_or_init(|| {
        std::fs::read_to_string(crate::here().join("cloth_legs.json")).ok().and_then(|s| serde_json::from_str(&s).ok())
            .unwrap_or(Value::Object(Default::default()))
    })
}

fn legs_of(bt: &str, row: &str, d: &str, col: usize, idx: &Idx, key: &str) -> HashSet<P> {
    let mut out = HashSet::new();
    if row != "sit" && row != "hurt" {
        return out;
    }
    let Some(line) = leg_table().get(format!("{bt}/{row}/{key}")).and_then(|l| l.as_array()).filter(|l| !l.is_empty()) else { return out };
    let line = if lpc::one_row(row) { &line[0] } else { &line[lpc::DIRS.iter().position(|x| *x == d).unwrap_or(2)] };
    if let Some(runs) = line.as_array().and_then(|l| l.get(col)).and_then(|r| r.as_array()) {
        for r in runs {
            let r = r.as_array().unwrap();
            let (y, x0, x1) = (r[0].as_i64().unwrap() as i32, r[1].as_i64().unwrap() as i32, r[2].as_i64().unwrap() as i32);
            for x in x0..=x1 {
                if idx.map.contains_key(&(x, y)) {
                    out.insert((x, y));
                }
            }
        }
    }
    out
}

fn bfs(seeds: &[P], allowed: &HashSet<P>, limit: i32) -> HashMap<P, i32> {
    let mut dd: HashMap<P, i32> = seeds.iter().map(|p| (*p, 0)).collect();
    let mut front: Vec<P> = seeds.to_vec();
    while !front.is_empty() {
        let mut nxt = vec![];
        for p in front {
            if dd[&p] >= limit {
                continue;
            }
            for q in n4(p) {
                if allowed.contains(&q) && !dd.contains_key(&q) {
                    dd.insert(q, dd[&p] + 1);
                    nxt.push(q);
                }
            }
        }
        front = nxt;
    }
    dd
}

fn stand(bt: &str, item: &str) -> i32 {
    match regions(bt, item, "walk", "down", 0) {
        Some(r) => r.bot - r.waist,
        None => 99,
    }
}

#[derive(Debug, Clone)]
pub struct Regions {
    pub idx: Arc<Idx>,
    pub lab: HashMap<P, char>,
    pub dist: HashMap<P, (i32, i32)>,
    pub fd: HashMap<P, i32>,
    pub waist: i32,
    pub hb: i32,
    pub bot: i32,
    pub tx0: i32,
    pub tx1: i32,
    pub cx: i32,
    pub folded: bool,
}

pub fn regions(bt: &str, item: &str, row: &str, d: &str, col: usize) -> Option<Arc<Regions>> {
    static C: OnceLock<Mutex<HashMap<(String, String, String, String, usize), Option<Arc<Regions>>>>> = OnceLock::new();
    let c = C.get_or_init(Default::default);
    let k = (bt.to_string(), item.to_string(), row.to_string(), d.to_string(), col);
    if let Some(v) = c.lock().unwrap().get(&k) {
        return v.clone();
    }
    let v = regions_uncached(bt, item, row, d, col).map(Arc::new);
    c.lock().unwrap().insert(k, v.clone());
    v
}

fn regions_uncached(bt: &str, item: &str, row: &str, d: &str, col: usize) -> Option<Regions> {
    let b = base(bt, item, row, d, col)?;
    let (idx, hb, hcx, waist, legs) = (b.idx.clone(), b.hb, b.hcx, b.waist, &b.legs);
    let (mut tx0, mut tx1) = b.run;
    let bot = idx.keys.iter().map(|p| p.1).max().unwrap();
    let rref = torso_ref(bt, item, if !legs.is_empty() { "walk" } else { row }, if lpc::one_row(row) { "down" } else { d });
    if let Some(rf) = rref {
        if !legs.is_empty() || (tx1 - tx0 - rf.0).abs() > 2 {
            tx0 = hcx + rf.1;
            tx1 = tx0 + rf.0;
        }
    }
    let shoulder = hb - 3;
    let mut lab: HashMap<P, char> = HashMap::new();
    for &(x, y) in &idx.keys {
        let inside = tx0 <= x && x <= tx1;
        let v = if !legs.is_empty() {
            if legs.contains(&(x, y)) { 'L' } else if !inside || y < shoulder - 2 { 'A' } else { 'T' }
        } else if y <= waist + 9 && !inside && (y <= waist || !(tx0 - 2 <= x && x <= tx1 + 2)) {
            'A'
        } else if (y < shoulder && !inside) || y < shoulder - 2 {
            'A'
        } else if y <= waist { 'T' } else { 'L' };
        lab.insert((x, y), v);
    }
    let mut fd: HashMap<P, i32> = HashMap::new();
    if !legs.is_empty() {
        let feet: HashSet<P> = legs_of(bt, row, d, col, &idx, "feet").difference(legs).copied().collect();
        let legv: Vec<P> = legs.iter().copied().collect();
        let out = bfs(&legv, &feet.union(legs).copied().collect(), 99);
        let fv: Vec<P> = feet.iter().copied().collect();
        let up = if !feet.is_empty() { bfs(&fv, legs, 99) } else { HashMap::new() };
        for p in &feet {
            lab.insert(*p, 'L');
            fd.insert(*p, 0.max(5 - out.get(p).copied().unwrap_or(5)));
        }
        for p in legs {
            fd.insert(*p, up.get(p).map(|u| 4 + u).unwrap_or(20));
        }
    } else {
        let seeds: Vec<P> = lab.iter().filter(|(_, v)| **v == 'A').map(|(p, _)| *p).collect();
        let allowed: HashSet<P> = lab.iter().filter(|(p, v)| **v == 'L' && idx.map[p] != 0 && p.1 <= waist + 9).map(|(p, _)| *p).collect();
        for p in bfs(&seeds, &allowed, 5).into_keys() {
            lab.insert(p, 'A');
        }
        let mut fb: HashMap<P, i32> = HashMap::new();
        let lower: HashSet<P> = lab.iter().filter(|(p, v)| **v == 'L' && p.1 >= waist + 4 && idx.map[p] != 0).map(|(p, _)| *p).collect();
        for comp in parts(&lower) {
            let b = comp.iter().map(|p| p.1).max().unwrap();
            for p in comp {
                fb.insert(p, b);
            }
        }
        let mut items: Vec<(P, char)> = lab.iter().map(|(p, v)| (*p, *v)).collect();
        items.sort();
        for (p, v) in items {
            if v == 'L' && !fb.contains_key(&p) {
                let b = n4(p).iter().find_map(|q| fb.get(q).copied()).unwrap_or(bot);
                fb.insert(p, b);
            }
        }
        fd = fb.iter().map(|(p, b)| (*p, b - p.1)).collect();
    }
    let mut dist = HashMap::new();
    let arms: HashSet<P> = lab.iter().filter(|(_, v)| **v == 'A').map(|(p, _)| *p).collect();
    for comp in parts(&arms) {
        let mut seeds: Vec<P> = comp.iter().copied()
            .filter(|p| p.1 <= hb + 3 && n4(*p).iter().any(|q| lab.get(q) == Some(&'T'))).collect();
        if !seeds.is_empty() {
            let my = seeds.iter().map(|p| p.1).min().unwrap();
            seeds.retain(|p| p.1 <= my + 1);
        }
        if seeds.is_empty() {
            let mean = comp.iter().map(|p| p.0 as i64).sum::<i64>() as f64 / comp.len() as f64;
            let sx = if mean < (tx0 + tx1) as f64 / 2.0 { tx0 } else { tx1 };
            let key = |p: &P| (p.0 - sx).pow(2) + (p.1 - hb - 2).pow(2);
            let mut best = comp[0];
            for p in &comp {
                if key(p) < key(&best) {
                    best = *p;
                }
            }
            seeds = vec![best];
        }
        let set: HashSet<P> = comp.iter().copied().collect();
        let dd = bfs(&seeds, &set, 99);
        let m = *dd.values().max().unwrap();
        for p in comp {
            dist.insert(p, (dd.get(&p).copied().unwrap_or(m), m));
        }
    }
    let folded = !legs.is_empty() && (bot - waist - stand(bt, item)).abs() > 3;
    Some(Regions { idx, lab, dist, fd, waist, hb, bot, tx0, tx1, cx: (tx0 + tx1).div_euclid(2), folded })
}

// ---------------------------------------------------------------- garment masks

pub type Mask = HashMap<P, u8>;

fn sleeve(r: &Regions, reach: i32) -> Mask {
    r.dist.iter().filter(|(_, &(dd, m))| dd <= reach && (reach < 99 || dd < m - 2)).map(|(p, _)| (*p, r.idx.map[p])).collect()
}

fn flare(r: &Regions, y0: i32, y1: i32, step: i32, labs: &str, trail: i32) -> Mask {
    if r.folded {
        let fds: Vec<i32> = r.fd.values().copied().filter(|v| *v < 20).collect();
        let mfd = fds.iter().copied().max().unwrap_or(20);
        let cut = (1.0 - (y1 - r.waist) as f64 / (r.bot - r.waist).max(1) as f64) * mfd as f64;
        if labs.contains('A') {
            let core: Vec<P> = r.lab.iter().filter(|(_, v)| **v == 'T').map(|(p, _)| *p).collect();
            let mut out = Mask::new();
            for p in &core {
                for q in n4(*p) {
                    if !r.idx.map.contains_key(&q) {
                        out.insert(q, 2);
                    }
                }
            }
            for p in core {
                out.insert(p, 3);
            }
            return out;
        }
        return r.lab.iter().filter(|(p, v)| **v == 'L' && r.fd.get(p).copied().unwrap_or(20) as f64 >= cut)
            .map(|(p, _)| (*p, r.idx.map[p])).collect();
    }
    let mut out = Mask::new();
    let (mut l, mut rr): (Option<i32>, Option<i32>) = (None, None);
    let mut rows: HashMap<i32, (i32, i32)> = HashMap::new();
    for (&(x, y), v) in &r.lab {
        if labs.contains(*v) && y0 <= y && y <= y1 {
            let e = rows.entry(y).or_insert((x, x));
            e.0 = e.0.min(x);
            e.1 = e.1.max(x);
        }
    }
    for y in y0..=63.min(y1) {
        let f = if step != 0 { ifloordiv((y - y0) as i64, step as i64) as i32 } else { 0 };
        let (a, b) = match rows.get(&y) {
            Some(&(a, b)) => (a, b),
            None => match (l, rr) {
                (Some(a), Some(b)) => (a, b),
                _ => continue,
            },
        };
        let (a, b) = (a - f, b + f);
        let lv = l.map_or(a, |v| a.min(v));
        let rv = rr.map_or(b, |v| b.max(v));
        l = Some(lv);
        rr = Some(rv);
        let tr = ifloordiv((trail * (y - y0)) as i64, 6) as i32;
        let (lo, hi) = (lv - if trail < 0 { tr } else { 0 }, rv + if trail > 0 { tr } else { 0 });
        let w = 1.max(hi - lo);
        let nf = 2.max(w.div_euclid(5));
        let folds: HashSet<i32> = (1..nf).map(|k| lo + pyround((k * w) as f64 / nf as f64) as i32).collect();
        for x in 0.max(lo)..=63.min(hi) {
            let t = (x - lo) as f64 / w as f64;
            let mut i = if t < 0.3 { 4 } else if t < 0.72 { 3 } else { 2 };
            if folds.contains(&x) && y > y0 + ifloordiv((y1 - y0) as i64, 3) as i32 {
                i = 1;
            }
            out.insert((x, y), if y == y1 { 1 } else { i });
        }
    }
    out
}

fn hem(r: &Regions, frac: f64) -> i32 {
    r.waist + pyround(frac * (r.bot - r.waist) as f64) as i32
}

fn lab(r: &Regions, p: &P) -> Option<char> {
    r.lab.get(p).copied()
}

fn top(r: &Regions, style: &str, d: &str) -> Mask {
    let (_, slv, hm, fl, opened) = top_def(style).unwrap();
    let (hb, waist) = (r.hb, r.waist);
    let mut m: Mask = r.idx.map.iter().filter(|(p, _)| lab(r, p) == Some('T') && p.1 >= hb - 4 && (style != "vest" || p.1 >= hb - 2))
        .map(|(p, i)| (*p, *i)).collect();
    if style == "dress" {
        m.retain(|p, _| !(d == "down" && p.1 < hb + 1 && (p.0 - r.cx).abs() < 3));
    }
    m.extend(sleeve(r, slv));
    if hm != 0.0 {
        let sk = flare(r, waist, hem(r, hm), fl, "TL", 0);
        for (p, v) in sk {
            if lab(r, &p) != Some('A') {
                m.insert(p, v);
            }
        }
    }
    if opened && d == "down" {
        m.retain(|p, _| !(r.cx - 1 <= p.0 && p.0 <= r.cx && p.1 > hb - 2));
    } else if opened && (d == "left" || d == "right") {
        let sgn = if d == "right" { 1 } else { -1 };
        let mut edge: HashMap<i32, i32> = HashMap::new();
        for &(x, y) in m.keys() {
            if lab(r, &(x, y)) != Some('A') && y > hb {
                let cur = edge.get(&y).copied().unwrap_or(-99 * sgn);
                edge.insert(y, (cur * sgn).max(x * sgn) * sgn);
            }
        }
        m.retain(|p, _| !(edge.contains_key(&p.1) && (edge[&p.1] - p.0) * sgn < 2 && lab(r, p) != Some('A')));
    }
    m
}

fn bottom(r: &Regions, style: &str) -> Mask {
    let (_, length, fl) = bottom_def(style).unwrap();
    let waist = r.waist;
    if fl != 0 {
        let mut m = flare(r, waist - 1, hem(r, length), fl, "TL", 0);
        if style == "kilt" {
            for (p, i) in m.iter_mut() {
                *i = if (p.0 - r.cx).rem_euclid(3) == 0 && p.1 > waist + 1 { 1 } else { (*i).max(2) };
            }
        }
        m.retain(|p, _| lab(r, p) != Some('A'));
        return m;
    }
    let stop = if length != 0.0 { hem(r, length) } else { 99 };
    r.idx.map.iter().filter(|(p, _)| {
        let l = r.lab[p];
        l != 'A' && waist - 1 <= p.1 && p.1 <= stop && (l == 'T' || r.fd.get(p).copied().unwrap_or(20) >= 5)
    }).map(|(p, i)| (*p, *i)).collect()
}

fn feet(r: &Regions, style: &str) -> Mask {
    let up = match style { "boots" => 9, _ => 4 };
    let mut m: Mask = r.idx.map.iter().filter(|(p, _)| r.lab[p] == 'L' && r.fd.get(p).copied().unwrap_or(20) <= up)
        .map(|(p, i)| (*p, *i)).collect();
    if style == "sandals" {
        m = m.keys().filter(|p| [0, 1, 3].contains(&r.fd[p])).map(|p| (*p, if r.fd[p] == 0 { 0 } else { 2 })).collect();
    }
    if style == "boots" {
        for (p, i) in m.iter_mut() {
            if r.fd[p] == up && *i != 0 {
                *i = 4;
            }
        }
    }
    m
}

fn armour(r: &Regions, style: &str, d: &str) -> Vec<(i64, Mask)> {
    let (hb, waist, cx) = (r.hb, r.waist, r.cx);
    let torso: Mask = r.idx.map.iter().filter(|(p, _)| r.lab[p] == 'T' && hb - 2 <= p.1 && p.1 <= waist).map(|(p, i)| (*p, *i)).collect();
    if style == "chain" {
        let mut m = torso.clone();
        m.extend(sleeve(r, 4));
        m.extend(r.idx.map.iter().filter(|(p, _)| r.lab[p] == 'L' && p.1 <= waist + 5).map(|(p, i)| (*p, *i)));
        let m = m.into_iter().map(|(p, i)| (p, if i == 0 || (p.0 + p.1).rem_euclid(2) != 0 { i } else { 1.max(i.saturating_sub(2)) })).collect();
        return vec![(Z_CHAIN, m)];
    }
    let (mut m, reach, grow);
    if style == "plate" {
        m = torso.iter().map(|(p, &i)| (*p, if p.1 != hb + 6 || i == 0 { [0, 1, 2, 3, 3, 4][i as usize] } else { 1 })).collect::<Mask>();
        if d == "down" || d == "up" {
            let a: Vec<P> = m.iter().filter(|(p, v)| p.0 == cx && **v != 0).map(|(p, _)| *p).collect();
            for p in a {
                m.insert(p, 5);
            }
            let b: Vec<P> = m.iter().filter(|(p, v)| p.0 == cx + 1 && **v != 0).map(|(p, _)| *p).collect();
            for p in b {
                m.insert(p, 2);
            }
        }
        for (p, &i) in r.idx.map.iter() {
            if r.lab[p] == 'L' && waist < p.1 && p.1 <= waist + 4 && i != 0 {
                m.insert(*p, if p.1 == waist + 2 || p.1 == waist + 4 { 1 } else { i.min(3) });
            }
        }
        reach = 3;
        grow = 1;
    } else {
        m = torso.clone();
        let a: Vec<P> = m.iter().filter(|(p, v)| p.1.rem_euclid(2) == 0 && (p.0 == r.tx0 + 2 || p.0 == r.tx1 - 2) && **v != 0)
            .map(|(p, _)| *p).collect();
        for p in a {
            m.insert(p, 4);
        }
        reach = 2;
        grow = 0;
    }
    let mut pa: Mask = sleeve(r, reach).into_iter().map(|(p, i)| (p, if i != 0 { 2.max(i) } else { 0 })).collect();
    for _ in 0..grow {
        let keys: Vec<P> = pa.keys().copied().collect();
        for (x, y) in keys {
            for q in [(x - 1, y), (x + 1, y), (x, y - 1)] {
                if !r.idx.map.contains_key(&q) && !pa.contains_key(&q) {
                    pa.insert(q, 3);
                }
            }
        }
    }
    if !pa.is_empty() {
        let my = pa.keys().map(|p| p.1).min().unwrap();
        for (p, i) in pa.iter_mut() {
            *i = if p.1 == my { 5 } else if (p.1 - hb).rem_euclid(3) == 2 { 1 } else { *i };
        }
    }
    vec![(Z_CUIRASS, m), (Z_PAULDRONS, pa)]
}

fn cloak(r: &Regions, d: &str) -> (Mask, Mask) {
    let hb = r.hb;
    let trail = match d { "right" => -1, "left" => 1, _ => 0 };
    let back = flare(r, hb - 1, r.bot - 2, 4, "TLA", trail);
    if d == "up" {
        return (back.clone(), back);
    }
    let front = r.idx.map.iter().filter(|(p, _)| hb - 2 <= p.1 && p.1 <= hb + 1 && matches!(r.lab[p], 'T' | 'A'))
        .map(|(p, &i)| (*p, if i != 0 { 2.max(i) } else { 0 })).collect();
    (back, front)
}

fn eyes(spec: &lpc::Spec, bt: &str, hitem: &str, row: &str, d: &str, col: usize, head: &Idx) -> Vec<(&'static str, [i32; 4])> {
    let group = F::group_of(spec);
    if !group.starts_with(&format!("{hitem}/")) {
        return vec![];
    }
    let mut cs: Vec<usize> = (0..cols(bt, row)).collect();
    cs.sort_by_key(|c| (*c as i64 - col as i64).abs());
    let mut cands: Vec<(&str, usize)> = cs.into_iter().map(|c| (row, c)).collect();
    cands.push(("walk", 0));
    for (rw, c) in cands {
        let got = F::eyes(&group, rw, d, c);
        if !got.is_empty() {
            if rw == row && c == col {
                return got;
            }
            let other = px_of(bt, hitem, rw, d, c);
            if other.keys.is_empty() {
                continue;
            }
            let dx = head.keys.iter().map(|p| p.0).min().unwrap() - other.keys.iter().map(|p| p.0).min().unwrap();
            let dy = head.keys.iter().map(|p| p.1).min().unwrap() - other.keys.iter().map(|p| p.1).min().unwrap();
            return got.into_iter().map(|(k, b)| (k, [b[0] + dx, b[1] + dy, b[2] + dx, b[3] + dy])).collect();
        }
    }
    vec![]
}

fn hood(spec: &lpc::Spec, r: &Regions, row: &str, d: &str, col: usize) -> Mask {
    let bt = spec.body_type.clone();
    let mut spec = spec.clone();
    let mut hitem = if spec.parts.len() > 1 { spec.parts[1].item.clone() } else { "heads_human_male".into() };
    if !F::HEADS.contains(&hitem.as_str()) {
        hitem = ref_head(&bt).into();
        spec = lpc::Spec { body_type: bt.clone(), parts: vec![lpc::Sel { item: "body".into(), ..Default::default() },
                                                              lpc::Sel { item: hitem.clone(), ..Default::default() }] };
    }
    let head = px_of(&bt, &hitem, row, d, col);
    if head.keys.is_empty() {
        return Mask::new();
    }
    let hy0 = head.keys.iter().map(|p| p.1).min().unwrap();
    let hy1 = head.keys.iter().map(|p| p.1).max().unwrap();
    let mut m: Mask = head.map.iter().filter(|(p, _)| p.1 <= hy1 - 1).map(|(p, &i)| (*p, if i != 0 { 1.max(i - 1) } else { 0 })).collect();
    let keys: Vec<P> = m.keys().copied().collect();
    for (x, y) in keys {
        for q in [(x - 1, y), (x + 1, y), (x, y - 1), (x - 1, y - 1), (x + 1, y - 1)] {
            if !m.contains_key(&q) && (0..64).contains(&q.0) && (0..64).contains(&q.1) && q.1 < hy1 - 3 {
                m.insert(q, 2);
            }
        }
    }
    let ey = if d != "up" { eyes(&spec, &bt, &hitem, row, d, col, &head) } else { vec![] };
    let hx_min = head.keys.iter().map(|p| p.0).min().unwrap();
    let hx_max = head.keys.iter().map(|p| p.0).max().unwrap();
    let in_head = |p: &P| head.map.contains_key(p);
    let ey_row = hy0 + ((hy1 - hy0) * 12).div_euclid(20);
    if d == "down" {
        let bx: Vec<[i32; 4]> = if ey.is_empty() { vec![[hx_min + 4, ey_row, hx_max - 4, ey_row + 1]] } else { ey.iter().map(|e| e.1).collect() };
        let x0 = bx.iter().map(|b| b[0]).min().unwrap() - 2;
        let x1 = bx.iter().map(|b| b[2]).max().unwrap() + 2;
        let y0 = bx.iter().map(|b| b[1]).min().unwrap() - 3;
        let rc = |p: &P| 0.max(2 - (p.1 - y0));                 // rounded top corners of the opening
        m.retain(|p, _| !(x0 + rc(p) <= p.0 && p.0 <= x1 - rc(p) && p.1 >= y0 && in_head(p)));
    } else if d == "left" || d == "right" {
        let mid = (hx_min + hx_max).div_euclid(2);
        let ex = match ey.first() {
            Some((_, b)) => (b[0], b[1]),
            None => if d == "right" { (mid + 1, ey_row) } else { (mid - 4, ey_row) },
        };
        let rc = |p: &P| 0.max(2 - (p.1 - ex.1 + 3));           // the back edge rounds off at the top
        m.retain(|p, _| !(p.1 >= ex.1 - 3 && if d == "right" {   // the profile stays out of the hood
            (ex.0 - 2).max(hx_max - 7) + rc(p) <= p.0
        } else {
            p.0 <= (ex.0 + 3).min(hx_min + 7) - rc(p)
        }));
    }
    for (p, &i) in r.idx.map.iter() {
        if r.hb - 2 <= p.1 && p.1 <= r.hb + 1 && r.lab[p] == 'T' {
            m.insert(*p, if i != 0 { 1.max(i - 1) } else { 0 });
        }
    }
    m
}

fn belt(r: &Regions, under: &[HashSet<P>], sash: bool, d: &str) -> Mask {
    let (w, cx) = (r.waist, r.cx);
    let mut cover: HashSet<P> = r.lab.iter().filter(|(_, v)| **v != 'A').map(|(p, _)| *p).collect();
    for m in under {
        cover.extend(m.iter().copied());
    }
    cover.retain(|p| r.lab.get(p) != Some(&'A'));
    if !sash {
        return cover.iter().filter(|p| p.1 == w - 1 || p.1 == w).map(|p| (*p, if p.1 == w { 2 } else { 3 })).collect();
    }
    if d == "down" || d == "up" {
        let (x0, x1, y0) = (r.tx0 + 1, r.tx1 - 1, r.hb);
        let k = (x1 - x0) as f64 / 1.max(w - y0) as f64;
        return cover.iter().filter(|p| y0 <= p.1 && p.1 <= w && (p.0 as f64 - (x0 as f64 + (p.1 - y0) as f64 * k)).abs() < 2.0)
            .map(|p| (*p, if (p.0 as f64 - (x0 as f64 + (p.1 - y0) as f64 * k)).abs() < 1.0 { 4 } else { 2 })).collect();
    }
    let mut m: Mask = cover.iter().filter(|p| p.1 == w - 2 || p.1 == w - 1).map(|p| (*p, 3)).collect();
    let tip = if d == "right" && !m.is_empty() { m.keys().map(|p| p.0).max().unwrap() }
              else if !m.is_empty() { m.keys().map(|p| p.0).min().unwrap() } else { cx };
    for j in 0..2 {
        for k in 0..4 {
            m.insert((tip - (if d == "right" { 1 } else { -1 }) * j, w + k), 2);
        }
    }
    m
}

// ---------------------------------------------------------------- render

fn paint(m: &Mask, rp: &[Rgb], r: &Regions, no_idx: bool, trim: Option<&[Rgb]>, solid: Option<(u8, Rgb)>) -> Grid {
    let mut img = Grid::new(64, 64);
    let in_idx = |p: &P| !no_idx && r.idx.map.contains_key(p);
    for (&(x, y), &i0) in m {
        if !((0..64).contains(&x) && (0..64).contains(&y)) {
            continue;
        }
        let mut i = i0;
        let arm = r.lab.get(&(x, y)) == Some(&'A');
        let edge: Vec<P> = n4((x, y)).into_iter().filter(|q| !m.contains_key(q) && (arm || r.lab.get(q) != Some(&'A'))).collect();
        if !edge.is_empty() && edge.iter().any(|q| !in_idx(q)) && !in_idx(&(x, y)) {
            i = 0;
        } else if !edge.is_empty() && i != 0 {
            if let Some(t) = trim {
                img.set(x as usize, y as usize, [t[3][0], t[3][1], t[3][2], 255]);
                continue;
            }
            i = i.min(1);
        }
        let c = match solid { Some((k, c)) if k == i => c, _ => rp[i as usize] };
        img.set(x as usize, y as usize, [c[0], c[1], c[2], 255]);
    }
    img
}

/// Clothes for one 64 px frame: [(z, 64x64 RGBA)] in z order.
pub fn layers(o: &Outfit, spec: &lpc::Spec, row: &str, direction: &str, col: usize) -> Vec<(i64, Grid)> {
    let row = if lpc::has_row_name(row) { row } else { "walk" };
    let d = if lpc::one_row(row) { "down" } else { direction };
    let bt = spec.body_type.as_str();
    let Some(r) = regions(bt, "body", row, d, col) else { return vec![] };
    let trim = o.trims.as_ref().and_then(|t| ramp_of(t));
    let tr = trim.as_deref();
    let mut out: Vec<(i64, Grid)> = vec![];
    for (style, colr) in &o.tops {
        let rp = ramp_of(colr).unwrap();
        if style == "cloak" {
            let (back, front) = cloak(&r, d);
            out.push((Z_CLOAK_BACK, paint(&back, &rp, &r, true, tr, None)));
            out.push((top_def("cloak").unwrap().0, paint(&front, &rp, &r, false, None, None)));
        } else {
            out.push((top_def(style).unwrap().0, paint(&top(&r, style, d), &rp, &r, false, tr, None)));
        }
    }
    if let Some((s, c)) = &o.bottom {
        out.push((bottom_def(s).unwrap().0, paint(&bottom(&r, s), &ramp_of(c).unwrap(), &r, false, None, None)));
    }
    if let Some((s, c)) = &o.feet {
        if s != "bare" {
            out.push((feet_z(s).unwrap(), paint(&feet(&r, s), &ramp_of(c).unwrap(), &r, false, None, None)));
        }
    }
    if let Some((s, c)) = &o.armour {
        let rp = ramp_of(c).unwrap();
        for (z, m) in armour(&r, s, d) {
            if !m.is_empty() {
                out.push((z, paint(&m, &rp, &r, false, None, None)));
            }
        }
    }
    let masks: Vec<HashSet<P>> = if o.belt.is_some() || o.sash.is_some() {
        out.iter().filter(|(z, _)| *z != Z_CLOAK_BACK).map(|(_, im)| {
            let mut s = HashSet::new();
            for y in 0..64 {
                for x in 0..64 {
                    if im.get(x, y)[3] != 0 {
                        s.insert((x as i32, y as i32));
                    }
                }
            }
            s
        }).collect()
    } else { vec![] };
    for (key, val) in [("belt", &o.belt), ("sash", &o.sash)] {
        let Some(val) = val else { continue };
        let gold = ramp_of("gold").unwrap();
        let mut m = belt(&r, &masks, key == "sash", d);
        if key == "belt" && d != "up" {
            let bx = if d == "down" { r.cx } else if d == "right" && !m.is_empty() { m.keys().map(|p| p.0).max().unwrap() - 1 }
                     else if !m.is_empty() { m.keys().map(|p| p.0).min().unwrap() + 1 } else { r.cx };
            for j in 0..2 {
                for k in 0..2 {
                    let p = (bx + j, r.waist - k);
                    if m.contains_key(&p) {
                        m.insert(p, 9);
                    }
                }
            }
        }
        out.push((extra_z(key).unwrap(), paint(&m, &ramp_of(val).unwrap(), &r, false, None, Some((9, gold[4])))));
    }
    if let Some(h) = &o.hood {
        out.push((extra_z("hood").unwrap(), paint(&hood(spec, &r, row, d, col), &ramp_of(h).unwrap(), &r, false, tr, None)));
    }
    out.sort_by_key(|q| q.0);
    out
}

/// cloth.compose: LPC body + head and the generated clothes, stacked by z (preview / parity).
pub fn compose(tags: &[String], spec: &lpc::Spec, row: &str, direction: &str, col: usize) -> Grid {
    let (o, _) = parse(tags);
    let di = if lpc::one_row(row) { 0 } else { lpc::DIRS.iter().position(|x| *x == direction).unwrap_or(2) };
    let mut q: Vec<(i64, Grid)> = vec![];
    for (z, rel, prs, n) in lpc::layers(spec, row) {
        if let Some(mut c) = lpc::crop(&rel, col * n, di * n, n) {
            if !prs.is_empty() {
                lpc::recolour(&mut c, &prs);
            }
            q.push((z, Grid::from_frame(n, c)));
        } else {
            q.push((z, Grid::new(0, 0)));
        }
    }
    q.extend(layers(&o, spec, row, direction, col));
    q.sort_by_key(|t| t.0);
    let mut img = Grid::new(64, 64);
    for (_, g) in &q {
        if g.w == 64 {
            img.over(g);
        }
    }
    img
}
