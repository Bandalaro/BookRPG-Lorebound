//! Location backdrop composer — the runtime section of assets/pixel/src/rooms.py, ported line for
//! line (docs/features/room-composer.md). No genre input: the look comes from the place's kind and
//! words, the world's words and the owning faction. Integer-only; reads nothing but the embedded
//! rooms/atlas.json + rooms/vocab.json. Three phases: kind -> recipe, layout by seed, slots by words.
use crate::art::wordread::{self as wr, fmix32, fnv1a32, seed_of};
use serde::Deserialize;
use std::collections::{HashMap, HashSet};
use std::sync::OnceLock;

pub type Rgb = (u8, u8, u8);
pub const BW: usize = 384;
pub const BH: usize = 192;
pub const FLOOR_Y: i32 = 180;
type Set = HashSet<String>;
/// [part id, flip (0 as drawn, 1 mirrored, 2 both), dx, dy]
type Opt = (String, u8, i32, i32);

#[derive(Deserialize)]
struct Slot {
    name: String,
    pick: Vec<Option<Opt>>,
    by: Option<String>,
    #[serde(default)] optional: bool,
    #[serde(default)] owned: bool,
    needs: Option<String>,
    distinct: Option<String>,
}
#[derive(Deserialize)]
struct Recipe {
    ms: Vec<u32>,
    #[serde(default)] style: Vec<String>,
    #[serde(default)] about: Vec<String>,
    #[serde(default)] special: bool,
    layouts: Vec<Vec<Slot>>,
}
#[derive(Deserialize)]
struct View { kinds: Vec<String>, max: usize, pull: Vec<String>, slots: Vec<String> }
#[derive(Deserialize)]
struct Weights { place: u32, place_broad: u32, world: u32, world_broad: u32, faction_part: u32 }
#[derive(Deserialize)]
struct Vocab {
    stop: Set, tags: Set, syn: HashMap<String, String>, broad: HashMap<String, Vec<String>>, ambience: Set,
    amb_near: HashMap<String, Vec<String>>, view: View, emblem_plain: Set, pull: Set, weights: Weights,
    kinds: HashMap<String, Vec<String>>, kind_spread: Set, kind_syn: HashMap<String, String>, kind_weak: Set,
    kind_default: String, recipes: HashMap<String, Recipe>,
}
#[derive(Deserialize)]
struct Part {
    x: i32, y: i32, w: i32, h: i32, n: usize, pal: Vec<String>, d: String, kind: String, tags: Vec<String>, obj: Vec<String>,
    /// where the part is at home: its tags, each followed by its `broad` entries, that are ambiences
    #[serde(skip)] amb: Set,
    /// palette (index 0 = clear; Err(k) = faction colour K1..K3) + n*w*h palette indices, decoded on first use
    #[serde(skip)] dec: OnceLock<(Vec<Result<[u8; 4], usize>>, Vec<u8>)>,
}
#[derive(Deserialize)]
struct Atlas { parts: HashMap<String, Part> }

pub struct Kit { parts: HashMap<String, Part>, by_kind: HashMap<String, Vec<String>>, v: Vocab, view: HashMap<String, Set>, none: Set }

/// Everything about a place's backdrop except the pixels. Same inputs -> same plan, forever.
#[derive(Debug, Clone, PartialEq)]
pub struct Plan {
    pub kind: String,
    pub recipe: String,
    pub seed: u32,
    pub faction_seed: Option<u32>,
    /// primary, secondary, accent
    pub colours: [&'static str; 3],
    pub tags: Vec<String>,
    pub no: Vec<String>,
    pub view: bool,
    pub world_tags: Vec<String>,
    /// (slot, part id, flip, dx, dy)
    pub parts: Vec<(String, String, u8, i32, i32)>,
}

/// place tags, their broad tags, world tags, their broad tags
struct Sets { p: Set, pb: Set, w: Set, wb: Set }

fn pick(seed: u32, key: &str, n: usize) -> usize { fmix32(seed ^ fnv1a32(key)) as usize % n }
fn any_text(t: &[&str]) -> bool { !t.is_empty() }
fn dedup(ts: Vec<String>) -> Vec<String> {
    let mut out: Vec<String> = vec![];
    for t in ts { if !out.contains(&t) { out.push(t); } }
    out
}

/// c < 128: c + 1 literal bytes follow. c >= 128: copy (c & 127) + 3 bytes from `offset` back (2 bytes, LE).
fn unlz(b: &[u8]) -> Vec<u8> {
    let (mut out, mut i) = (vec![], 0);
    while i < b.len() {
        let c = b[i] as usize;
        if c < 128 {
            out.extend_from_slice(&b[(i + 1).min(b.len())..(i + 2 + c).min(b.len())]);
            i += 2 + c;
        } else {
            if i + 2 >= b.len() { break; }
            let off = b[i + 1] as usize | (b[i + 2] as usize) << 8;
            if off == 0 || off > out.len() { break; }
            for _ in 0..(c & 127) + 3 { out.push(out[out.len() - off]); }
            i += 3;
        }
    }
    out
}

pub fn kit() -> &'static Kit {
    static K: OnceLock<Kit> = OnceLock::new();
    K.get_or_init(|| Kit::load(include_str!("../../../python/rpgtui/data/kits/rooms/atlas.json"), include_str!("../../../python/rpgtui/data/kits/rooms/vocab.json")))
}

impl Kit {
    fn load(atlas: &str, vocab: &str) -> Kit {
        let a: Atlas = serde_json::from_str(atlas).expect("rooms/atlas.json");
        let v: Vocab = serde_json::from_str(vocab).expect("rooms/vocab.json");
        let mut parts = a.parts;
        let mut ids: Vec<String> = parts.keys().cloned().collect();
        ids.sort();
        let mut by_kind: HashMap<String, Vec<String>> = HashMap::new();
        for id in ids {
            let p = parts.get_mut(&id).unwrap();
            p.amb = p.tags.iter().flat_map(|t| std::iter::once(t).chain(v.broad.get(t).into_iter().flatten())).filter(|t| v.ambience.contains(*t)).cloned().collect();
            by_kind.entry(p.kind.clone()).or_default().push(id);
        }
        let far: Set = v.view.pull.iter().filter_map(|k| by_kind.get(k)).flatten().flat_map(|id| parts[id].obj.iter().cloned()).collect();
        let view = v.view.kinds.iter().map(|k| {
            let mut s = far.clone();
            for r in v.kinds.get(k).into_iter().flatten().filter_map(|r| v.recipes.get(r)) { s.extend(r.style.iter().chain(&r.about).cloned()); }
            (k.clone(), s)
        }).collect();
        Kit { parts, by_kind, v, view, none: Set::new() }
    }

    /// THE tokenizer with this kit's tables -> (tags in order, repeats kept; removed tags).
    pub fn read(&self, text: &[&str], world: bool) -> (Vec<String>, Vec<String>) {
        wr::read(text, &self.v.tags, &self.v.syn, &self.v.stop, &self.none, world.then_some(&self.v.ambience))
    }
    /// read() without the repeats.
    pub fn tags(&self, text: &[&str], world: bool) -> Vec<String> { dedup(self.read(text, world).0) }

    /// A country or a city is one calm view: its few dominant view-shaping tags, most named first.
    fn dominant(&self, kind: &str, ts: &[String]) -> Vec<String> {
        let ok = &self.view[kind];
        let mut seen: Vec<(&String, usize, usize)> = vec![]; // tag, count, first index
        for (i, t) in ts.iter().enumerate() {
            match seen.iter_mut().find(|s| s.0 == t) { Some(s) => s.1 += 1, None => seen.push((t, 1, i)) }
        }
        seen.retain(|s| ok.contains(s.0));
        seen.sort_by_key(|s| (std::cmp::Reverse(s.1), s.2));
        seen.into_iter().take(self.v.view.max).map(|s| s.0.clone()).collect()
    }
    fn broaden(&self, ts: &[String]) -> Vec<String> {
        let mut out: Vec<String> = vec![];
        for b in ts.iter().filter_map(|t| self.v.broad.get(t)).flatten() {
            if !ts.contains(b) && !out.contains(b) { out.push(b.clone()); }
        }
        out
    }
    fn kind_word(&self, w: &str) -> Option<String> { wr::lookup(w, &|c| self.v.kinds.contains_key(c), &self.v.kind_syn) }

    /// Phase 1a: the given kind (default: the place id's prefix), else the place id read backwards,
    /// then the words in order; weak kind words only when nothing strong turns up.
    fn resolve_kind(&self, kind: Option<&str>, place_id: &str, place_words: &[&str]) -> String {
        let (mut kind, mut place_id) = (kind.unwrap_or(""), place_id);
        if kind.is_empty() {
            if let Some((a, b)) = place_id.split_once(':') { (kind, place_id) = (a, b); }
        }
        let k: String = kind.to_lowercase().chars().map(|c| if c.is_ascii_lowercase() || c.is_ascii_digit() { c } else { '_' }).collect();
        let k = k.split('_').filter(|s| !s.is_empty()).collect::<Vec<_>>().join("_");
        if self.v.kinds.contains_key(&k) { return k; }
        if let Some(k) = wr::plain(&[kind]).iter().find_map(|w| self.kind_word(w)) { return k; }
        let mut weak = None;
        let mut back = wr::plain(&[place_id]);
        back.reverse();
        for ws in [back, wr::plain(place_words)] {
            for w in ws {
                let k = if self.v.stop.contains(&w) { None } else { self.kind_word(&w) };
                if k.is_some() && !self.v.kind_weak.contains(&w) { return k.unwrap(); }
                weak = weak.or(k);
            }
        }
        weak.unwrap_or_else(|| self.v.kind_default.clone())
    }

    fn score(&self, ptags: &[String], s: &Sets) -> u32 {
        let w = &self.v.weights;
        ptags.iter().map(|t| if s.p.contains(t) { w.place } else if s.pb.contains(t) { w.place_broad } else if s.w.contains(t) { w.world } else if s.wb.contains(t) { w.world_broad } else { 0 }).sum()
    }

    /// Phase 1b: style tags hit + 2 x subject tags hit (see rooms.py choose_recipe).
    fn choose_recipe(&self, kind: &str, sets: &Sets, seed: u32) -> String {
        let (group, wide) = (&self.v.kinds[kind], self.v.kind_spread.contains(kind));
        let sc: Vec<u32> = group.iter().enumerate().map(|(i, r)| {
            let rec = &self.v.recipes[r];
            let st = self.score(&rec.style, sets);
            // the subject of one place comes from its own words; only a wide kind also asks the world's
            let about = if wide { self.score(&rec.about, sets) } else {
                rec.about.iter().map(|t| if sets.p.contains(t) { self.v.weights.place } else if sets.pb.contains(t) { self.v.weights.place_broad } else { 0 }).sum()
            };
            st + if st > 0 || i == 0 || (wide && !rec.special) { 2 * about } else { 0 }
        }).collect();
        let mx = sc.iter().copied().max().unwrap_or(0);
        let best: Vec<&String> = group.iter().zip(&sc).filter(|(_, s)| **s == mx).map(|(r, _)| r).collect();
        if wide { best[pick(seed, "recipe", best.len())].clone() } else { best[0].clone() }
    }

    /// Phase 3 for one slot -> (the options still in the running, best score).
    fn pool(&self, slot: &Slot, sets: &Sets, owned: bool, no: &Set, view: bool, home: &Set) -> (Vec<Option<Opt>>, u32) {
        let mut opts = slot.pick.clone();
        let Some(first) = opts.iter().flatten().next().cloned() else { return (opts, 0) };
        let kind = &self.parts[&first.0].kind;
        let pulls = if view { self.v.view.pull.contains(kind) } else { self.v.pull.contains(kind) };
        if !sets.p.is_empty() && pulls && slot.by.as_deref() != Some("faction") { // parts the words name, from the whole kit
            let have: HashSet<&String> = slot.pick.iter().flatten().map(|o| &o.0).collect();
            for pid in self.by_kind.get(kind).into_iter().flatten() {
                if !have.contains(pid) && self.parts[pid].obj.iter().any(|t| sets.p.contains(t)) { opts.push(Some((pid.clone(), first.1, first.2, first.3))); }
            }
        }
        let named = |p: &Part| p.obj.iter().any(|t| sets.p.contains(t));
        let bads: [Option<&dyn Fn(&Part) -> bool>; 2] = [
            if no.is_empty() { None } else { Some(&|p: &Part| p.obj.iter().any(|t| no.contains(t))) },
            if home.is_empty() { None } else { Some(&|p: &Part| !p.amb.is_empty() && p.amb.is_disjoint(home) && !named(p)) }];
        for bad in bads.into_iter().flatten() {
            let ok: Vec<Option<Opt>> = opts.iter().filter(|o| o.as_ref().map_or(true, |o| !bad(&self.parts[&o.0]))).cloned().collect();
            if ok.iter().any(Option::is_some) { opts = ok; }
        }
        let sc: Vec<u32> = opts.iter().map(|o| o.as_ref().map_or(0, |o| {
            let ts = &self.parts[&o.0].tags;
            self.score(ts, sets) + if owned && ts.iter().any(|t| t == "faction") { self.v.weights.faction_part } else { 0 }
        })).collect();
        let mx = sc.iter().copied().max().unwrap_or(0);
        if mx == 0 { return (opts, 0); }
        let vague = mx < self.v.weights.place && opts.iter().any(Option::is_none); // only a vague match: 'nothing' stays possible
        let mut keep: Vec<Option<Opt>> = opts.into_iter().zip(&sc).filter(|(_, s)| **s == mx).map(|(o, _)| o).collect();
        if vague { keep.push(None); }
        (keep, mx)
    }

    /// Phases 2 + 3 -> [(slot name, option | None)].
    #[allow(clippy::too_many_arguments)]
    fn picks(&self, rid: &str, seed: u32, sets: &Sets, fseed: Option<u32>, ftags: &Set, no: &Set, view: bool, home: &Set) -> Vec<(String, Option<Opt>)> {
        let (rec, owned) = (&self.v.recipes[rid], fseed.is_some());
        let lays: Vec<Vec<(&Slot, (Vec<Option<Opt>>, u32))>> = rec.layouts.iter().map(|lay| lay.iter().map(|s| (s, self.pool(s, sets, owned, no, view, home))).collect()).collect();
        let hit: Vec<usize> = lays.iter().map(|lay| lay.iter().filter(|(_, (_, mx))| *mx >= self.v.weights.place).count()).collect();
        let mx = hit.iter().copied().max().unwrap_or(0);
        let mut lays: Vec<_> = lays.into_iter().zip(&hit).filter(|(_, h)| **h == mx).map(|(l, _)| l).collect(); // BUILD: the layout with room for the words
        let lay = lays.swap_remove(pick(seed, &format!("{rid}/layout"), lays.len()));
        let (mut out, mut by_name): (Vec<(String, Option<Opt>)>, HashMap<&str, Option<Opt>>) = (vec![], HashMap::new());
        for (s, (keep, _)) in lay {
            let mut o: Option<Opt>;
            if s.by.as_deref() == Some("faction") { // same faction -> same banner + emblem in every place it owns
                let mut opts: Vec<&Option<Opt>> = s.pick.iter().collect();
                if s.name == "emblem" && !ftags.is_empty() { // an emblem the faction's words name
                    let named: Vec<&Option<Opt>> = opts.iter().copied().filter(|o| o.as_ref().map_or(false, |o| self.parts[&o.0].tags.iter().any(|t| ftags.contains(t)))).collect();
                    if !named.is_empty() { opts = named; }
                }
                if s.name == "emblem" && opts.len() == s.pick.len() { // none named: a plain one (claws and eyes are asked for)
                    let plain: Vec<&Option<Opt>> = opts.iter().copied().filter(|o| o.as_ref().map_or(false, |o| self.v.emblem_plain.contains(&o.0))).collect();
                    if !plain.is_empty() { opts = plain; }
                }
                let n = opts.len() + (!owned && s.optional) as usize;
                let i = pick(fseed.unwrap_or(seed), &format!("faction/{}", s.name), n);
                o = opts.get(i).and_then(|o| (*o).clone());
                if s.owned && !owned { o = None; }
            } else {
                let i = pick(seed, &format!("{rid}/{}", s.name), keep.len());
                o = keep[i].clone();
                let d = s.distinct.as_deref().and_then(|d| by_name.get(d)).and_then(|d| d.as_ref());
                if let (Some(x), Some(d)) = (&o, d) { // e.g. right big piece must differ from the left one
                    if x.0 == d.0 {
                        o = keep[(i + 1) % keep.len()].clone();
                        if o.as_ref().map_or(false, |x| x.0 == d.0) { o = None; }
                    }
                }
            }
            if let Some(n) = &s.needs { if !by_name.get(n.as_str()).map_or(false, Option::is_some) { o = None; } } // emblem only on a banner
            if view && !self.v.view.slots.contains(&s.name) { o = None; } // establishing view: no street furniture
            by_name.insert(&s.name, o.clone());
            out.push((s.name.clone(), o));
        }
        out
    }

    /// The plan for a place. Every `*_words` argument is raw text straight from the save (one or more strings).
    #[allow(clippy::too_many_arguments)]
    pub fn plan(&self, world_key: &str, place_id: &str, kind: Option<&str>, place_words: &[&str], world_words: &[&str],
                faction_id: Option<&str>, faction_words: &[&str]) -> Plan {
        let faction_id = faction_id.filter(|f| !f.is_empty());
        let seed = seed_of(world_key, place_id);
        let fseed = faction_id.map(|f| seed_of(world_key, f));
        let (p, no) = self.read(place_words, false);
        let w = self.tags(world_words, true);
        let kid = self.resolve_kind(kind, place_id, place_words);
        let view = self.v.view.kinds.contains(&kid);
        let p = if view { self.dominant(&kid, &p) } else { dedup(p) };
        let mut home: Set = w.iter().chain(&p).filter(|t| self.v.ambience.contains(*t)).cloned().collect();
        let near: Vec<String> = home.iter().filter_map(|a| self.v.amb_near.get(a)).flatten().cloned().collect();
        home.extend(near);
        let w: Vec<String> = w.into_iter().filter(|t| !p.contains(t)).collect();
        let pset: Set = p.iter().cloned().collect();
        let sets = Sets { pb: self.broaden(&p).into_iter().collect(), wb: self.broaden(&w).into_iter().filter(|t| !pset.contains(t)).collect(), w: w.iter().cloned().collect(), p: pset };
        let rid = self.choose_recipe(&kid, &sets, seed);
        let mut fw = wr::words(faction_words);
        if !any_text(faction_words) { fw.extend(wr::tokenize(faction_id.unwrap_or(""))); }
        let colours = wr::colours(fseed.unwrap_or(seed), &fw);
        let fid = [faction_id.unwrap_or("")];
        let ftags: Set = self.tags(if any_text(faction_words) { faction_words } else { &fid }, false).into_iter().collect();
        let parts = self.picks(&rid, seed, &sets, fseed, &ftags, &no.iter().cloned().collect(), view, &home).into_iter()
            .filter_map(|(n, o)| o.map(|o| (n, o.0, o.1, o.2, o.3))).collect();
        Plan { kind: kid, recipe: rid, seed, faction_seed: fseed, colours, tags: p, no, view, world_tags: w, parts }
    }

    /// Per-frame milliseconds of a recipe's loop.
    pub fn ms(&self, recipe: &str) -> Vec<u32> { self.v.recipes.get(recipe).map_or(vec![], |r| r.ms.clone()) }
    /// An exterior recipe has a slot named `sky` (game-ui-v2 §4.z: the cast stands on art row stage::EXT_FEET, not FLOOR_Y).
    pub fn exterior(&self, recipe: &str) -> bool {
        self.v.recipes.get(recipe).map_or(false, |r| r.layouts.iter().flatten().any(|s| s.name == "sky"))
    }

    fn decode<'a>(&self, p: &'a Part) -> &'a (Vec<Result<[u8; 4], usize>>, Vec<u8>) {
        p.dec.get_or_init(|| {
            let pal = p.pal.iter().enumerate().map(|(i, e)| {
                let b = e.as_bytes();
                if i == 0 || b.len() < 2 { return Ok([0; 4]); }
                if b[0] == b'K' { return Err((b[1] - b'1') as usize % 3); }
                let c = |i: usize| e.get(i..i + 2).and_then(|s| u8::from_str_radix(s, 16).ok()).unwrap_or(0);
                Ok([c(0), c(2), c(4), c(6)])
            }).collect();
            (pal, unlz(&crate::pack::securepack::b64_decode(&p.d).unwrap_or_default()))
        })
    }

    fn blit(&self, px: &mut [Vec<Rgb>], p: &Part, t: usize, flip: bool, dx: i32, dy: i32, kc: &[Rgb; 3]) {
        let (pal, raw) = self.decode(p);
        let n = (p.w * p.h) as usize;
        if n == 0 || p.n == 0 { return; }
        let Some(fr) = raw.get((t % p.n) * n..(t % p.n + 1) * n) else { return };
        for j in 0..p.h {
            let y = p.y + j + dy;
            if !(0..BH as i32).contains(&y) { continue; }
            for i in 0..p.w {
                let v = fr[(j * p.w + i) as usize] as usize;
                if v == 0 { continue; }
                let x = if flip { BW as i32 - 1 - (p.x + i) } else { p.x + i } + dx;
                if !(0..BW as i32).contains(&x) { continue; }
                let [r, g, b, a] = match pal.get(v) { Some(Ok(c)) => *c, Some(Err(k)) => [kc[*k].0, kc[*k].1, kc[*k].2, 255], None => continue };
                let d = &mut px[y as usize][x as usize];
                if a == 255 {
                    *d = (r, g, b);
                } else {
                    let m = |d: u8, s: u8| ((d as u32 * (255 - a as u32) + s as u32 * a as u32 + 127) / 255) as u8;
                    *d = (m(d.0, r), m(d.1, g), m(d.2, b));
                }
            }
        }
    }

    /// plan -> BH rows of BW pixels for loop frame t. K1 = primary, K2 = accent, K3 = primary * 5 / 8.
    pub fn render(&self, pl: &Plan, t: usize) -> Vec<Vec<Rgb>> {
        let mut px = vec![vec![(0, 0, 0); BW]; BH];
        let k1 = wr::hex_rgb(pl.colours[0]);
        let sh = |c: u8| (c as u32 * 5 / 8) as u8;
        let kc = [k1, wr::hex_rgb(pl.colours[2]), (sh(k1.0), sh(k1.1), sh(k1.2))];
        for (_, pid, flip, dx, dy) in &pl.parts {
            let Some(p) = self.parts.get(pid) else { continue };
            if *flip != 1 { self.blit(&mut px, p, t, false, *dx, *dy, &kc); }
            if *flip != 0 { self.blit(&mut px, p, t, true, -*dx, *dy, &kc); }
        }
        px
    }
}

#[cfg(test)]
pub(crate) mod tests {
    use super::*;
    use serde_json::Value;
    use sha2::{Digest, Sha256};

    fn text(v: &Value) -> Vec<&str> { v.as_str().filter(|s| !s.is_empty()).into_iter().collect() }
    fn list(v: &Value) -> Vec<String> { v.as_array().unwrap().iter().map(|x| x.as_str().unwrap().to_string()).collect() }
    pub(crate) fn sha(px: &[Vec<Rgb>]) -> String {
        hex::encode(Sha256::digest(px.iter().flatten().flat_map(|p| [p.0, p.1, p.2]).collect::<Vec<u8>>()))
    }

    /// assets/pixel/rooms/test_vectors.json: the tokenizer lines and every case (plan + frame-0 pixels).
    #[test]
    fn room_vectors() {
        let k = kit();
        let doc: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/kits/rooms/test_vectors.json")).unwrap();
        let toks = doc["tokenizer"].as_array().unwrap();
        assert!(toks.len() >= 6);
        for t in toks {
            let s = t["text"].as_str().unwrap();
            assert_eq!(k.tags(&[s], false), list(&t["tags"]), "tags {s}");
            assert_eq!(k.read(&[s], false).1, list(&t["no"]), "no {s}");
            assert_eq!(k.tags(&[s], true), list(&t["as_world"]), "as_world {s}");
        }
        let cases = doc["cases"].as_array().unwrap();
        assert!(cases.len() >= 30);
        for c in cases {
            let i = &c["in"];
            let id = i["place_id"].as_str().unwrap();
            let pl = k.plan(i["world_key"].as_str().unwrap(), id, i["kind"].as_str(), &text(&i["place_words"]), &text(&i["world_words"]),
                i["faction_id"].as_str(), &text(&i["faction_words"]));
            assert_eq!((&pl.tags, &pl.no, pl.view, &pl.world_tags), (&list(&c["tags"]), &list(&c["no"]), c["view"].as_bool().unwrap(), &list(&c["world_tags"])), "words: {id}");
            assert_eq!((pl.kind.as_str(), pl.recipe.as_str()), (c["kind"].as_str().unwrap(), c["recipe"].as_str().unwrap()), "recipe: {id}");
            assert_eq!((pl.seed as u64, pl.faction_seed.map(u64::from)), (c["seed"].as_u64().unwrap(), c["faction_seed"].as_u64()), "seeds: {id}");
            assert_eq!(pl.colours.to_vec(), ["primary", "secondary", "accent"].map(|n| c["colours"][n].as_str().unwrap()).to_vec(), "colours: {id}");
            let want: Vec<(String, String, u8, i32, i32)> = c["parts"].as_array().unwrap().iter().map(|p| (p[0].as_str().unwrap().into(), p[1].as_str().unwrap().into(),
                p[2].as_u64().unwrap() as u8, p[3].as_i64().unwrap() as i32, p[4].as_i64().unwrap() as i32)).collect();
            assert_eq!(pl.parts, want, "parts: {id}");
            assert_eq!(sha(&k.render(&pl, 0)), c["sha256"].as_str().unwrap(), "pixels: {id}");
        }
        assert_eq!(k.v.recipes.keys().filter(|r| k.exterior(r)).count(), 44, "§4.z: 44 exterior recipes");
    }
}
