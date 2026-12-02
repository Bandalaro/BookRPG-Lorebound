//! Procedural NPC kit: "the world describes it, the kit draws it" — the runtime of
//! assets/pixel/src/npcgen.py (npc_spec, livery) + kit64.compose (the 64x96 kit: female / male bodies, armor
//! layer, genre fence), ported line for line from python/rpgtui/art/npckit.py. docs/features/npc-generator.md.
//! Integer-only; reads nothing but the embedded npc/atlas.json + npc/vocab.json.
//! lens  = CAMPAIGN.md `genre_lens:` (or None): the genre fence's ambiences (vocab.lens), with the world's words.
//! equip = the hero's STATE.md `equipped` row as {slot: item} ("" = empty slot), None for an NPC.
//! Priority per layer: equipment > npc words > faction livery > role words > world words > seed.
use crate::art::wordread::{self as wr, roll, seed_of};
use serde::Deserialize;
use serde_json::Value;
use std::collections::{BTreeMap, HashMap, HashSet};
use std::sync::OnceLock;

pub type Rgb = (u8, u8, u8);
pub const W: usize = 64;
pub const H: usize = 96;
type Tok = Option<(u8, u8)>; // slot letter (or b'x' = fixed colour) + shade digit (or hex digit)
type Grid = Vec<[Tok; W]>;
type Set = HashSet<String>;
type Cnt = HashMap<String, u32>;
/// The hero's equipped items: slot -> item name ("" = empty).
pub type Equip = BTreeMap<String, String>;

#[derive(Deserialize, Default)]
#[serde(default)]
struct Node { px: Option<[usize; 3]>, rows: Vec<String> }
const FIELDS: [&str; 9] = ["rows", "rows_f", "rows_m", "rows_back", "rows_back_f", "rows_back_m", "rows_locks", "rows_locks_f", "rows_locks_m"];

#[derive(Deserialize, Default)]
#[serde(default)]
struct RawPart {
    rows: Option<Node>, rows_f: Option<Node>, rows_m: Option<Node>, rows_back: Option<Node>, rows_back_f: Option<Node>,
    rows_back_m: Option<Node>, rows_locks: Option<Node>, rows_locks_f: Option<Node>, rows_locks_m: Option<Node>,
    tags: Vec<String>, roles: Vec<String>, at: Vec<String>,
    g: Option<String>, age: String, fits: Option<String>, kind: Option<String>, arms: Option<String>, pal: BTreeMap<String, String>,
    rare: Value, clip: Value, noface: Value, clipfoot: Value, onepiece: Value, livery: Value, hides: Vec<String>, front: Option<String>,
}
#[derive(Default)]
struct Part {
    grids: HashMap<&'static str, Grid>, tags: Set, roles: Set, at: Set,
    g: Option<String>, age: Vec<String>, fits: Option<Vec<String>>, kind: Option<String>, arms: Option<String>, pal: BTreeMap<String, String>,
    rare: bool, clip: usize, noface: bool, clipfoot: bool, onepiece: bool, livery: bool, hides: Vec<String>, front: Option<String>,
}
impl Part {
    /// python `p.get('g')` truthy: the presentation this part is drawn for, "" = any.
    fn gs(&self) -> &str { self.g.as_deref().unwrap_or("") }
}
#[derive(Deserialize, Default)]
#[serde(default)]
struct Build { del_cols: Vec<usize>, dup_cols: Vec<usize>, del_rows: Vec<usize>, dup_rows: Vec<usize>, col_rows: Option<(usize, usize)> }
#[derive(Deserialize)]
struct RawAtlas {
    body_top: usize, foot_top: usize, outline: Rgb, layers: Vec<(String, String)>, fixed: HashMap<String, Rgb>, builds: HashMap<String, Build>, rim: Vec<String>,
    categories: HashMap<String, Vec<String>>, parts: HashMap<String, RawPart>, tokens: Vec<String>,
    back_order: Vec<String>, locks_after: String, derived: BTreeMap<String, ((i32, i32, i32), i32)>,
}
#[derive(Deserialize)]
struct Vocab {
    stop: Set, colors: HashMap<String, String>, colors_by_slot: HashMap<String, HashMap<String, String>>, hair_colors: Set,
    person: HashMap<String, (String, String)>, gender: HashMap<String, String>, about: Set, base_weight: u32, rare_weight: u32, world_boost: u32,
    weight: HashMap<String, u32>, presence: HashMap<String, u32>, age_weights: Vec<(String, u32)>,
    build_weights: HashMap<String, Vec<(String, u32)>>, strong_roles: Set, strong_builds: Set, default_arms: Vec<String>,
    livery_hats: Vec<String>, livery_backs: Vec<String>, livery_no_foot: Set, livery_no_lower: Set, no_layer: HashMap<String, String>,
    optional: Set, emblem_for: HashMap<String, Vec<String>>, emblem_grim: Vec<String>, skin: Vec<String>, skin_occult: Vec<String>,
    hair_natural: Vec<String>, hair_fancy: Vec<String>, hair_old: Vec<String>, fancy_pct: HashMap<String, u32>, eye: Vec<String>,
    eye_glow: Vec<String>, metal: Vec<String>, wood: Vec<String>, prop: Vec<String>, neon: Vec<String>, mask: Vec<String>,
    flower: Vec<String>, second: Vec<String>, boots: Vec<String>, wardrobes: HashMap<String, (Vec<String>, Vec<String>, Vec<String>)>,
    livery_bottom: Vec<String>, ambience: Vec<String>, slot: HashMap<String, String>, tags: Set, syn: HashMap<String, String>,
    bound: HashMap<String, Vec<String>>, loose: Set,
    up: HashMap<String, String>, lens: HashMap<String, Vec<String>>, need: HashMap<String, Vec<String>>, modifiers: Set,
    pairs: HashMap<String, String>, equip_slots: Vec<(String, Vec<String>)>, equip_bare: Vec<String>, beard_heads_off: Set,
}

pub struct Kit {
    parts: HashMap<String, Part>,
    none: Part, // what a missing part reads as (python would raise; a figure must never panic)
    cats: HashMap<String, Vec<String>>,
    layers: Vec<(String, bool)>, // (layer, is body group)
    fixed: HashMap<u8, Rgb>,
    builds: HashMap<String, Build>,
    outline: Rgb,
    body_top: usize,
    foot_top: usize, // atlas: first row a clipped boot keeps
    back_order: Vec<String>,
    locks_after: String,
    derived: BTreeMap<String, ((i32, i32, i32), i32)>,
    v: Vocab,
    colour_set: Set,
    amb: Set,
    rim: Vec<String>, // layers that darken the body px they touch
    things: Set, // the tags with a colour slot
}

/// What to draw: `g`, `build`, `parts` (layer -> name), `pal` (slot letter -> '#rrggbb'); the rest is the why.
#[derive(Debug, Clone, PartialEq)]
pub struct Spec {
    pub seed: u32,
    /// tags read from the npc / removed / role / world / faction / equipment words
    pub words: [Vec<String>; 6],
    /// the campaign's ambiences (genre fence), sorted
    pub amb: Vec<String>,
    pub age: String,
    pub g: String,
    pub build: String,
    pub parts: BTreeMap<String, String>,
    pub why: BTreeMap<String, &'static str>,
    pub pal: BTreeMap<String, String>,
}

struct Livery { words: Vec<String>, parts: HashMap<&'static str, String>, pal: Vec<(&'static str, String)> }

fn truthy(v: &Value) -> bool {
    match v { Value::Null => false, Value::Bool(b) => *b, Value::Number(n) => n.as_f64() != Some(0.0), Value::String(s) => !s.is_empty(), _ => true }
}
fn split(s: &str) -> Vec<String> { s.split_whitespace().map(String::from).collect() }
/// Python truthiness of a words argument: an empty list is "no words" (pass &[] for '').
fn any_text(t: &[&str]) -> bool { !t.is_empty() }
fn count(tags: &[String]) -> Cnt {
    let mut c = HashMap::new();
    for t in tags { *c.entry(t.clone()).or_insert(0) += 1; }
    c
}
fn n_of(c: &Cnt, t: &str) -> u32 { c.get(t).copied().unwrap_or(0) }
fn pick<'a, T>(seed: u32, key: &str, items: &'a [T]) -> Option<&'a T> {
    if items.is_empty() { None } else { Some(&items[roll(seed, key) as usize % items.len()]) }
}
fn pick_w<'a>(seed: u32, key: &str, items: &[&'a str], weights: &[u32]) -> Option<&'a str> {
    let tot: u32 = weights.iter().sum();
    if items.is_empty() || tot == 0 { return None; }
    let mut r = (roll(seed, key) % tot) as i64;
    for (it, w) in items.iter().zip(weights) {
        r -= *w as i64;
        if r < 0 { return Some(it); }
    }
    None
}
fn chance(seed: u32, key: &str, pct: u32) -> bool { roll(seed, key) % 100 < pct }
/// `xs or ys`: python's list fallback.
fn or<T>(a: Vec<T>, b: Vec<T>) -> Vec<T> { if a.is_empty() { b } else { a } }
fn is_mine(src: &str) -> bool { src == "npc" || src == "equip" }

pub fn kit() -> &'static Kit {
    static K: OnceLock<Kit> = OnceLock::new();
    K.get_or_init(|| Kit::load(crate::art::artbin::art!("data/kits/npc/atlas"), include_str!("../../../python/rpgtui/data/kits/npc/vocab.json")))
}

impl Kit {
    /// `atlas` = pxb/1 token atlas: a part's byte indexes `tokens` ("p0", "x9", ...; 0 = ".." = clear).
    fn load((atlas, bin): crate::art::artbin::Packed, vocab: &str) -> Kit {
        let a: RawAtlas = serde_json::from_str(atlas).expect("npc/atlas.json");
        let raw = crate::art::artbin::inflate(bin).expect("npc/atlas.bin");
        let v: Vocab = serde_json::from_str(vocab).expect("npc/vocab.json");
        let tok: Vec<Tok> = a.tokens.iter().map(|t| match t.as_bytes() { [c0, c1] if t != ".." => Some((*c0, *c1)), _ => None }).collect();
        let grid = |n: &Node| -> Grid {
            let px = crate::art::artbin::image(n.px, &n.rows, &raw);
            let mut g: Grid = px.iter().map(|r| {
                let mut row = [None; W];
                for (t, &b) in row.iter_mut().zip(r) { *t = tok.get(b as usize).copied().flatten(); }
                row
            }).collect();
            g.resize(H, [None; W]);
            g
        };
        let parts = a.parts.into_iter().map(|(k, p)| {
            let mut grids = HashMap::new();
            for (f, n) in FIELDS.iter().zip([&p.rows, &p.rows_f, &p.rows_m, &p.rows_back, &p.rows_back_f, &p.rows_back_m, &p.rows_locks, &p.rows_locks_f, &p.rows_locks_m]) {
                if let Some(n) = n { grids.insert(*f, grid(n)); }
            }
            (k, Part {
                grids, tags: p.tags.into_iter().collect(), roles: p.roles.into_iter().collect(), at: p.at.into_iter().collect(),
                g: p.g, age: split(&p.age), fits: p.fits.as_deref().map(split), kind: p.kind, arms: p.arms, pal: p.pal,
                rare: truthy(&p.rare), clip: p.clip.as_u64().unwrap_or(0) as usize, noface: truthy(&p.noface),
                clipfoot: truthy(&p.clipfoot), onepiece: truthy(&p.onepiece), livery: truthy(&p.livery), hides: p.hides, front: p.front,
            })
        }).collect();
        Kit {
            parts, none: Part::default(), cats: a.categories, layers: a.layers.into_iter().map(|(l, g)| (l, g == "b")).collect(),
            fixed: a.fixed.into_iter().filter_map(|(k, c)| k.bytes().next().map(|b| (b, c))).collect(),
            builds: a.builds, outline: a.outline, body_top: a.body_top, foot_top: a.foot_top, back_order: a.back_order,
            locks_after: a.locks_after, derived: a.derived, rim: a.rim, things: v.slot.keys().cloned().collect(),
            colour_set: v.colors.keys().cloned().collect(), amb: v.ambience.iter().cloned().collect(), v,
        }
    }

    fn part(&self, layer: &str, name: &str) -> &Part { self.parts.get(&format!("{layer}/{name}")).unwrap_or(&self.none) }
    fn cat(&self, layer: &str) -> Vec<&str> { self.cats.get(layer).map_or(vec![], |v| v.iter().map(String::as_str).collect()) }
    fn pr(&self, k: &str) -> u32 { self.v.presence.get(k).copied().unwrap_or(0) }

    /// A tag in vocab.up ("katana", "samurai": words that name parts of their own) is followed by its wider tag.
    fn up(&self, (tags, no): (Vec<String>, Vec<String>)) -> (Vec<String>, Vec<String>) {
        let mut t2 = Vec::with_capacity(tags.len());
        for t in tags { let u = self.v.up.get(&t).cloned(); t2.push(t); t2.extend(u); }
        let mut n2 = Vec::with_capacity(no.len());
        for t in no { let u = self.v.up.get(&t).filter(|u| **u != t).cloned(); n2.push(t); n2.extend(u); }
        (t2, n2)
    }
    /// THE tokenizer with this kit's tables -> (tags in order, repeats kept; removed tags), vocab.up applied.
    pub fn read(&self, text: &[&str], world: bool) -> (Vec<String>, Vec<String>) {
        self.up(wr::read(text, &self.v.tags, &self.v.syn, &self.v.stop, &self.colour_set, world.then_some(&self.amb)))
    }

    /// read() for a person's own look and role words: possessives, bound and loose adjectives (wordread 6b, 6c).
    pub fn read_own(&self, text: &[&str]) -> (Vec<String>, Vec<String>) {
        let own = wr::Own { things: &self.things, bound: &self.v.bound, loose: &self.v.loose };
        self.up(wr::read_own(text, &self.v.tags, &self.v.syn, &self.v.stop, &self.colour_set, None, Some(&own)))
    }

    /// The campaign's ambiences: the world's words, plus the genre lens through vocab.lens (a lens that is no key
    /// there is read as world words). Empty = no fence.
    pub fn ambience(&self, world_words: &[&str], lens: Option<&str>) -> Set {
        let mut amb: Set = self.read(world_words, true).0.into_iter().filter(|t| self.amb.contains(t)).collect();
        if let Some(l) = lens.filter(|l| !l.is_empty()) {
            match self.v.lens.get(&wr::toks(l).join("-")) {
                Some(a) => amb.extend(a.iter().cloned()),
                None => amb.extend(self.read(&[l], true).0.into_iter().filter(|t| self.amb.contains(t))),
            }
        }
        amb
    }

    /// Colour words bind to the tag right after them: [(colour, slot | None)] in order.
    fn colours(&self, tags: &[String]) -> Vec<(String, Option<String>)> {
        let (c, mut out, mut i) = (&self.v.colors, vec![], 0);
        while i < tags.len() {
            if !c.contains_key(&tags[i]) { i += 1; continue; }
            let mut j = i;
            while j < tags.len() && c.contains_key(&tags[j]) { j += 1; }
            let slot = tags.get(j).and_then(|t| self.v.slot.get(t)).cloned();
            out.push((tags[i].clone(), slot.clone()));
            out.extend(tags[i + 1..j].iter().map(|x| (x.clone(), slot.as_ref().map(|_| "a".to_string()))));
            i = j;
        }
        out
    }
    fn hexof(&self, colour: &str, slot: &str) -> String {
        self.v.colors_by_slot.get(slot).and_then(|m| m.get(colour)).filter(|h| !h.is_empty()).unwrap_or(&self.v.colors[colour]).clone()
    }

    /// How readily the seed hands this part out in this world (the genre fence itself is home(), not this).
    fn weight(&self, layer: &str, name: &str, wset: &Set) -> u32 {
        let key = format!("{layer}/{name}");
        let p = self.part(layer, name);
        let mut w = self.v.weight.get(&key).copied().unwrap_or(if p.rare { self.v.rare_weight } else { self.v.base_weight });
        if wset.iter().any(|t| p.tags.contains(t) || p.roles.contains(t) || p.at.contains(t)) { w *= self.v.world_boost; }
        w
    }
    fn weights(&self, layer: &str, names: &[&str], wset: &Set) -> Vec<u32> { names.iter().map(|n| self.weight(layer, n, wset)).collect() }
    /// How often the words name this part (tags, or tags | roles).
    fn hits(&self, layer: &str, name: &str, cnt: &Cnt, roles: bool) -> u32 {
        let p = self.part(layer, name);
        p.tags.iter().map(|t| n_of(cnt, t)).sum::<u32>() + if roles { p.roles.iter().filter(|t| !p.tags.contains(*t)).map(|t| n_of(cnt, t)).sum() } else { 0 }
    }
    /// The parts at home in this world: no ambience of their own, or one the world names.
    fn home<'a>(&self, layer: &str, names: &[&'a str], amb: &Set) -> Vec<&'a str> {
        if amb.is_empty() { return names.to_vec(); }
        names.iter().copied().filter(|n| { let at = &self.part(layer, n).at; at.is_empty() || !at.is_disjoint(amb) }).collect()
    }

    /// Shared look of an organisation: uniform cut, colours, a uniform accessory, maybe armor. Its own words
    /// first, then the faction seed. Only parts at home in the campaign (genre fence).
    fn livery(&self, world_key: &str, faction_id: &str, faction_words: &[&str], world_words: &[&str], lens: Option<&str>) -> Livery {
        let v = &self.v;
        let f = self.read(faction_words, false).0;
        let wset: Set = self.read(world_words, true).0.into_iter().collect();
        let fcnt = count(&f);
        let amb = self.ambience(world_words, lens);
        let s = seed_of(world_key, faction_id);
        let best = |layer: &str, names: &[&str], key: &str, roles: bool| -> (Option<String>, bool) {
            let h = self.home(layer, names, &amb);
            let names: Vec<&str> = if !h.is_empty() { h } else if v.optional.contains(layer) { vec![] } else { names.to_vec() };
            let sc: Vec<u32> = names.iter().map(|n| {
                let t = self.hits(layer, n, &fcnt, false);
                3 * t + if roles {
                    2 * (self.hits(layer, n, &fcnt, true) - t) + self.part(layer, n).at.iter().map(|a| n_of(&fcnt, a)).sum::<u32>()
                } else { 0 }
            }).collect();
            let mx = sc.iter().copied().max().unwrap_or(0);
            let hit = !names.is_empty() && mx > 0;
            let top: Vec<&str> = if hit { names.iter().zip(&sc).filter(|(_, c)| **c == mx).map(|(n, _)| *n).collect() } else { names };
            (pick_w(s, key, &top, &self.weights(layer, &top, &wset)).map(String::from), hit)
        };
        let torsos: Vec<&str> = self.cat("torso").into_iter().filter(|n| { let p = self.part("torso", n); p.livery && p.gs().is_empty() }).collect();
        let torso = best("torso", &torsos, "torso", true).0.unwrap_or_else(|| "shirt".into());
        let tp = self.part("torso", &torso);
        let tkind = tp.kind.as_deref().unwrap_or("top");
        let tat = &tp.at;
        // the torso sets the dress code
        let dress = |layer: &str, names: Vec<&'static str>, skip: &Set| -> Vec<&'static str> {
            let ok: Vec<&str> = names.iter().copied().filter(|n| {
                let p = self.part(layer, n);
                self.hits(layer, n, &fcnt, false) > 0
                    || (!skip.contains(*n) && (p.roles.is_empty() || p.roles.iter().any(|r| fcnt.contains_key(r)))
                        && (tat.is_empty() || p.at.is_empty() || !p.at.is_disjoint(tat)))
            }).collect();
            or(ok, names)
        };
        let k: &'static Kit = kit(); // names borrowed for 'static (self is the one global kit)
        let lows: Vec<&'static str> = k.cat("lower").into_iter().filter(|n| {
            let p = k.part("lower", n);
            p.fits.as_ref().map_or(true, |f| f.iter().any(|x| x == tkind)) && p.gs().is_empty() && p.pal.is_empty()
        }).collect();
        let mut emb: Vec<&str> = self.cat("emblem").into_iter().filter(|n| { let p = self.part("emblem", n); p.kind.as_deref() != Some("straps") && p.gs().is_empty() }).collect();
        if !emb.iter().any(|n| self.hits("emblem", n, &fcnt, false) > 0) { // no accessory named: by what the faction is
            let pool: HashSet<&str> = fcnt.keys().filter_map(|t| v.emblem_for.get(t)).flatten().map(String::as_str).collect();
            emb.retain(|n| if pool.is_empty() { !v.emblem_grim.iter().any(|g| g == n) } else { pool.contains(n) });
        }
        let arms = or(split(tp.arms.as_deref().unwrap_or("sleeve")), vec!["sleeve".to_string()]);
        let arms: Vec<&str> = arms.iter().map(String::as_str).collect();
        let mut parts: HashMap<&'static str, String> = HashMap::new();
        parts.insert("lower", best("lower", &dress("lower", lows, &v.livery_no_lower), "lower", true).0.unwrap_or_else(|| "pants".into()));
        parts.insert("sleeves", best("sleeves", &arms, "arms", true).0.unwrap_or_else(|| "sleeve".into()));
        if let Some(n) = best("footwear", &dress("footwear", k.cat("footwear"), &v.livery_no_foot), "foot", true).0 { parts.insert("footwear", n); }
        if let Some(n) = best("emblem", &emb, "emblem", true).0 { parts.insert("emblem", n); }
        if tp.kind.as_deref() != Some("armor") { // armor over the uniform: named by the faction, or by what it is (guards)
            let arm: Vec<&str> = self.cat("armor").into_iter().filter(|n| self.part("armor", n).livery).collect();
            let (name, hit) = best("armor", &arm, "armor", true);
            let named = arm.iter().any(|n| self.hits("armor", n, &fcnt, false) > 0);
            if let Some(n) = name.filter(|_| hit && (named || chance(s, "armor?", self.pr("faction_armor")))) { parts.insert("armor", n); }
        }
        for (layer, shared, pct) in [("headwear", &v.livery_hats, "faction_hat"), ("back", &v.livery_backs, "faction_back")] {
            let ok: Vec<&str> = self.cat(layer).into_iter().filter(|n| { let p = self.part(layer, n); !p.noface && p.gs().is_empty() }).collect();
            let (mut name, mut hit) = best(layer, &ok, layer, false); // a hat / back the words NAME is always part of the uniform ...
            if let (true, Some(n), Some(e)) = (hit, &name, parts.get("emblem")) {
                let et = &self.part("emblem", e).tags; // ... unless that word already became the accessory
                if self.part(layer, n).tags.iter().any(|t| et.contains(t) && fcnt.contains_key(t)) { hit = false; }
            }
            if !hit { // otherwise only some factions share one (role words steer which)
                let sh: Vec<&str> = shared.iter().map(String::as_str).collect();
                name = if chance(s, &format!("{layer}?"), self.pr(pct)) { best(layer, &sh, layer, true).0 } else { None };
            }
            if let Some(n) = name { parts.insert(layer, n); }
        }
        parts.insert("torso", torso.clone());
        // colours: shared with the room composer (colour words in the faction's raw words win over the hash)
        let mut fw = wr::words(faction_words);
        if !any_text(faction_words) { fw.extend(wr::tokenize(faction_id)); }
        let [c1, c2, ca] = wr::colours(s, &fw).map(String::from);
        let mut bottoms = v.livery_bottom.clone();
        bottoms.push(c2.clone());
        let pal = vec![("t", c1.clone()), ("u", c2.clone()), ("a", ca.clone()), ("g", ca.clone()), ("y", ca), ("k", c2.clone()),
            ("c", if roll(s, "hatc") % 2 == 1 { c2 } else { c1.clone() }),
            ("b", if tp.onepiece { c1 } else { pick(s, "bottom", &bottoms).cloned().unwrap_or_default() }),
            ("o", pick(s, "boots", &v.boots[..v.boots.len().min(4)]).cloned().unwrap_or_default())];
        Livery { words: f, parts, pal }
    }

    /// The hero's equipped items -> ({layer: [tag counts of each item that dresses it], in slot order}, all their
    /// tags in slot order, layers whose slots are given and all empty).
    fn equipment(&self, equip: Option<&Equip>) -> (HashMap<String, Vec<Cnt>>, Vec<String>, Set) {
        let (mut e, mut tags, mut bare): (HashMap<String, Vec<Cnt>>, Vec<String>, Set) = Default::default();
        let Some(eq) = equip.filter(|q| !q.is_empty()) else { return (e, tags, bare) };
        for (slot, layers) in &self.v.equip_slots {
            let item = eq.get(slot).map_or("", String::as_str);
            let t = if item.is_empty() { vec![] } else { self.read_own(&[item]).0 };
            if !t.is_empty() {
                for layer in layers { e.entry(layer.clone()).or_default().push(count(&t)); }
            }
            tags.extend(t);
        }
        for layer in &self.v.equip_bare {
            let slots: Vec<&String> = self.v.equip_slots.iter().filter(|(_, ls)| ls.contains(layer)).map(|(sl, _)| sl).collect();
            if slots.iter().any(|sl| eq.contains_key(*sl)) && !slots.iter().any(|sl| eq.get(*sl).map_or(false, |v| !v.is_empty())) {
                bare.insert(layer.clone());
            }
        }
        (e, tags, bare)
    }

    /// The generator. Every `*_words` argument is raw text straight from the save (one or more strings).
    #[allow(clippy::too_many_arguments)]
    pub fn npc_spec(&self, world_key: &str, npc_id: &str, npc_words: &[&str], faction_id: Option<&str>, faction_words: &[&str],
                    world_words: &[&str], role_words: &[&str], lens: Option<&str>, equip: Option<&Equip>) -> Spec {
        let v = &self.v;
        let field = |x: &str| x.split_once(':').map_or(String::new(), |(k, _)| k.trim().to_lowercase());
        // `identity:` / `pronouns:` lines: who the person is, never drawn
        let look: Vec<&str> = npc_words.iter().copied().filter(|x| !v.about.contains(&field(x))).collect();
        let (n, no) = self.read_own(&look);
        let (r, wd) = (self.read_own(role_words).0, self.read(world_words, true).0);
        let (rset, wset): (Set, Set) = (r.iter().cloned().collect(), wd.iter().cloned().collect());
        let off: Set = no.iter().cloned().collect(); // "no hat", "clean-shaven": never drawn, whoever asks
        let off_layers: HashSet<&str> = no.iter().filter_map(|t| v.no_layer.get(t)).map(String::as_str).collect();
        let nr: Vec<String> = n.iter().chain(&r).cloned().collect();
        let (ncnt, rcnt) = (count(&n), count(&nr));
        let mods = &v.modifiers;
        let spoken: Set = n.iter().enumerate().filter(|(i, t)| !(*i > 0 && v.up.get(&n[i - 1]) == Some(*t))).map(|(_, t)| t.clone()).collect();
        let amb = self.ambience(world_words, lens); // the genre fence (empty: no fence)
        let (emap, eq_tags, bare) = self.equipment(equip);
        let s = seed_of(world_key, npc_id);
        // the first npc word, then role word, that names this trait
        let trait_ = |kind: &str| nr.iter().find_map(|t| v.person.get(t).filter(|p| p.0 == kind && !p.1.is_empty()).map(|p| p.1.clone()));
        // the pronouns and gendered nouns: the side named more often, else None
        let sex = |texts: &[&str]| -> Option<String> {
            let (mut f, mut m) = (0, 0);
            for t in texts.iter().flat_map(|x| wr::toks(x)) {
                match v.gender.get(&t).map(String::as_str) { Some("f") => f += 1, Some("m") => m += 1, _ => {} }
            }
            if f > m { Some("f".into()) } else if m > f { Some("m".into()) } else { None }
        };
        let said = npc_words.iter().filter(|x| matches!(field(x).as_str(), "pronouns" | "gender"))
            .flat_map(|x| wr::toks(x.split_once(':').unwrap().1)).find_map(|t| v.gender.get(&t).cloned());
        // a `pronouns:` line wins; then her / his own words, the role's, a female / male tag; else "x" = unknown:
        // the male body with no part that reads male or female (never a coin flip)
        let g = said.or_else(|| sex(npc_words)).or_else(|| sex(role_words)).or_else(|| trait_("g")).unwrap_or_else(|| "x".into());
        let age = trait_("age").unwrap_or_else(|| {
            let (a, w): (Vec<&str>, Vec<u32>) = v.age_weights.iter().map(|(a, w)| (a.as_str(), *w)).unzip();
            pick_w(s, "age", &a, &w).unwrap_or("adult").to_string()
        });
        let kid = age == "child";
        let banned = |layer: &str, name: &str| off_layers.contains(layer) || !self.part(layer, name).tags.is_disjoint(&off);
        let home = |layer: &str, nm: &str| { let at = &self.part(layer, nm).at; amb.is_empty() || at.is_empty() || !at.is_disjoint(&amb) };
        // how strongly the words name this part: a noun 2 per mention, a style word (vocab.modifiers) 1; gate (optional
        // layers): 0 unless a noun the person actually said hits it
        let named = |layer: &str, nm: &str, cnt: &Cnt, gate: bool| -> u32 {
            let tags = &self.part(layer, nm).tags;
            if gate && !tags.iter().any(|t| n_of(cnt, t) > 0 && !mods.contains(t) && spoken.contains(t)) { return 0; }
            tags.iter().map(|t| n_of(cnt, t) * if mods.contains(t) { 1 } else { 2 }).sum()
        };
        let top_of = |names: &[&str], sc: &[u32]| -> Vec<String> {
            let mx = sc.iter().copied().max().unwrap_or(0);
            names.iter().zip(sc).filter(|(_, c)| **c == mx).map(|(n, _)| n.to_string()).collect()
        };
        let r_cnt = count(&r);
        // -> (name, source): equipment words for this layer win; then npc words on the part's tags; then role words on
        // tags + roles; else the world-weighted seed. GENRE FENCE: role and seed pick only parts at home.
        let choose = |layer: &str, kind: Option<&str>, dress: Option<&Set>, cnt: Option<&Cnt>, skip: &[String]| -> (Option<String>, &'static str) {
            let cat = self.cat(layer);
            let pk = |top: &[&str]| pick_w(s, layer, top, &self.weights(layer, top, &wset)).map(String::from);
            for ec in emap.get(layer).map_or(&[][..], |x| &x[..]) {
                let sc: Vec<u32> = cat.iter().map(|nm| named(layer, nm, ec, false)).collect();
                if sc.iter().copied().max().unwrap_or(0) > 0 {
                    let top = top_of(&cat, &sc);
                    let top: Vec<&str> = top.iter().map(String::as_str).collect();
                    let top = or(top.iter().copied().filter(|nm| ec.contains_key(*nm)).collect(), or(top.iter().copied().filter(|nm| home(layer, nm)).collect(), top.clone()));
                    return (pk(&top), "equip");
                }
            }
            if off_layers.contains(layer) { return (None, "seed"); }
            let empty = Cnt::new();
            let mut nc: &Cnt = cnt.unwrap_or(&ncnt);
            if let Some(need) = v.need.get(layer) { if !need.iter().any(|t| nc.contains_key(t)) { nc = &empty; } }
            let names: Vec<&str> = cat.iter().copied().filter(|nm| {
                let p = self.part(layer, nm);
                if self.hits(layer, nm, nc, false) > 0 { return true; }
                if (!p.gs().is_empty() && p.gs() != g) || (!p.age.is_empty() && !p.age.contains(&age)) { return false; }
                !matches!((kind, &p.fits), (Some(k), Some(f)) if !f.iter().any(|x| x == k))
            }).collect();
            let names = or(names.iter().copied().filter(|nm| !banned(layer, nm)).collect(), names);
            let opt_layer = v.optional.contains(layer);
            let sc: Vec<u32> = names.iter().map(|nm| named(layer, nm, nc, opt_layer)).collect();
            if !names.is_empty() && sc.iter().copied().max().unwrap_or(0) > 0 {
                let top = top_of(&names, &sc);
                let top: Vec<&str> = top.iter().map(String::as_str).collect();
                let top = or(top.iter().copied().filter(|nm| spoken.contains(*nm)).collect(), or(top.iter().copied().filter(|nm| home(layer, nm)).collect(), top.clone()));
                return (pk(&top), "npc");
            }
            let mut fenced: Vec<&str> = names.iter().copied().filter(|nm| home(layer, nm) && !skip.iter().any(|x| x == nm)).collect();
            if fenced.is_empty() && !opt_layer { fenced = or(names.iter().copied().filter(|nm| !skip.iter().any(|x| x == nm)).collect(), names.clone()); }
            let rc_own;
            let rc: &Cnt = match cnt {
                None => &rcnt,
                Some(c) => { let mut m = c.clone(); for (t, k) in &r_cnt { *m.entry(t.clone()).or_insert(0) += k; } rc_own = m; &rc_own }
            };
            let sc: Vec<u32> = fenced.iter().map(|nm| self.hits(layer, nm, rc, true)).collect();
            if !fenced.is_empty() && sc.iter().copied().max().unwrap_or(0) > 0 {
                let top = top_of(&fenced, &sc);
                let top: Vec<&str> = top.iter().map(String::as_str).collect();
                return (pk(&top), "role");
            }
            if let Some(d) = dress.filter(|d| !d.is_empty()) { // seeded legs and shoes go with the torso's ambience
                fenced = or(fenced.iter().copied().filter(|nm| { let at = &self.part(layer, nm).at; at.is_empty() || !at.is_disjoint(d) }).collect(), fenced);
            }
            (pk(&fenced), "seed")
        };
        let (mut parts, mut why): (BTreeMap<String, String>, BTreeMap<String, &'static str>) = Default::default();
        macro_rules! put { ($layer:expr, $name:expr, $src:expr) => { if let Some(nm) = $name { parts.insert($layer.to_string(), nm.to_string()); why.insert($layer.to_string(), $src); } }; }
        let role_pct = |layer: &str, src: &str, base: &str| match src { "npc" | "equip" => 100, "role" => v.presence.get(&format!("{layer}_role")).copied().unwrap_or(self.pr(base)), _ => self.pr(base) };
        macro_rules! opt { ($layer:expr, $allow_role:expr, $skip:expr) => {{
            let (mut nm, mut src) = choose($layer, None, None, None, $skip);
            if src == "role" && !$allow_role { nm = None; src = "seed"; }
            if !((src == "seed" || src == "role") && bare.contains($layer)) // the hero's slot is empty: nothing seeded there
                && nm.is_some() && chance(s, &format!("{}?", $layer), role_pct($layer, src, $layer)) { put!($layer, nm, src); }
        }}; }
        let none: &[String] = &[];

        // ---- face + hair (always individual)
        for layer in ["head", "nose", "hair", "eyes", "mouth"] { let (nm, src) = choose(layer, None, None, None, none); put!(layer, nm, src); }
        opt!("brows", true, none);
        let (nm, src) = choose("facial", None, None, None, none);
        if nm.is_some() && src == "npc" { // facial hair only when the person's own words ask for it: never seeded
            put!("facial", nm, src);
            if why.get("head") == Some(&"seed") && parts.get("head").map_or(false, |h| v.beard_heads_off.contains(h)) {
                parts.insert("head".into(), "oval".into()); // beards are fitted to the common jaws
            }
        }
        let (nm, src) = choose("mark", None, None, None, none);
        if src == "seed" && age == "elder" && !banned("mark", "wrinkles") && roll(s, "wr") % 2 == 1 {
            put!("mark", Some("wrinkles"), "seed");
        } else if chance(s, "mark?", role_pct("mark", src, "mark")) {
            put!("mark", nm, src);
        }
        opt!("feature", true, none);
        opt!("ink", !kid, none);
        opt!("tattoo", !kid, none);
        if kid {
            for layer in ["ink", "tattoo"] { if why.get(layer) == Some(&"seed") { parts.remove(layer); why.remove(layer); } }
        }
        opt!("facewear", true, none);
        // ---- outfit: equipment, the NPC's own words, else the faction's livery, else role / world / seed
        let liv = faction_id.filter(|f| !f.is_empty()).map(|f| self.livery(world_key, f, faction_words, world_words, lens));
        let lp = |layer: &str| liv.as_ref().and_then(|l| l.parts.get(layer));
        let fac = |layer: &str| lp(layer).filter(|nm| !banned(layer, nm)).cloned(); // the livery has this layer and nobody said "no"
        // armor (worn OVER the outfit): equipment / own words; the livery's; a role's at the role chance; rarely the seed
        let (nm, src) = choose("armor", None, None, None, none);
        if is_mine(src) {
            put!("armor", nm, src);
        } else if let Some(a) = fac("armor").filter(|_| !bare.contains("armor")) {
            put!("armor", Some(a), "faction");
        } else if !kid && !bare.contains("armor") && chance(s, "armor?", if src == "role" { self.pr("armor_role") } else { self.pr("armor") }) {
            put!("armor", nm, src);
        }
        let took: Set = match (why.get("armor"), parts.get("armor")) { (Some(w), Some(a)) if is_mine(w) => self.part("armor", a).tags.clone(), _ => Set::new() };
        let no_armor: Vec<String> = if parts.contains_key("armor") {
            self.cat("torso").into_iter().filter(|nm| self.part("torso", nm).kind.as_deref() == Some("armor")).map(String::from).collect()
        } else { vec![] };
        let tcnt: Option<Cnt> = (!took.is_empty()).then(|| ncnt.iter().filter(|(t, _)| !took.contains(*t)).map(|(t, c)| (t.clone(), *c)).collect());
        let (nm, src) = choose("torso", None, None, tcnt.as_ref(), &no_armor);
        match fac("torso").filter(|_| !is_mine(src)) { Some(t) => put!("torso", Some(t), "faction"), None => put!("torso", nm, src) }
        let torso = parts.get("torso").cloned().unwrap_or_else(|| "shirt".into());
        parts.entry("torso".into()).or_insert_with(|| torso.clone());
        let tp = self.part("torso", &torso);
        let tat = &tp.at;
        let uniform = why.get("torso") == Some(&"faction");
        let (nm, src) = choose("sleeves", None, None, None, none);
        if is_mine(src) {
            put!("sleeves", nm, src);
        } else if let Some(a) = fac("sleeves").filter(|_| uniform) {
            put!("sleeves", Some(a), "faction");
        } else {
            let aa = parts.get("armor").and_then(|a| self.part("armor", a).arms.clone()).unwrap_or_default();
            let arms = or(or(split(&aa), split(tp.arms.as_deref().unwrap_or(""))), v.default_arms.clone());
            let arms: Vec<&str> = arms.iter().map(String::as_str).collect();
            let arms = or(arms.iter().copied().filter(|a| self.parts.contains_key(&format!("sleeves/{a}")) && !banned("sleeves", a)).collect(), arms);
            let dflt: Vec<&str> = v.default_arms.iter().map(String::as_str).filter(|a| home("sleeves", a)).collect();
            let arms = or(arms.iter().copied().filter(|a| home("sleeves", a)).collect(), or(dflt, arms));
            put!("sleeves", pick_w(s, "sleeves", &arms, &self.weights("sleeves", &arms, &wset)), "seed");
        }
        let (nm, src) = choose("lower", Some(tp.kind.as_deref().unwrap_or("top")), Some(tat), None, none);
        let pair = v.pairs.get(&torso);
        if is_mine(src) {
            put!("lower", nm, src);
        } else if let Some(l) = fac("lower").filter(|_| uniform) {
            put!("lower", Some(l), "faction");
        } else if let Some(pr) = pair.filter(|pr| !banned("lower", pr) && (why.get("torso").map_or(false, |w| is_mine(w))
                || home("lower", pr) && self.part("lower", pr).g.as_deref().unwrap_or(&g) == g)) {
            put!("lower", Some(pr), "pair"); // the skirt the dress / robe top is drawn to go with
        } else {
            put!("lower", Some(nm.unwrap_or_else(|| "pants".into())), src);
        }
        let (nm, src) = choose("footwear", None, Some(tat), None, none);
        match fac("footwear").filter(|_| !is_mine(src)) { Some(f) => put!("footwear", Some(f), "faction"), None => put!("footwear", nm, src) }
        for layer in ["headwear", "back"] {
            let (nm, src) = choose(layer, None, None, None, none);
            if (src == "seed" || src == "role") && bare.contains(layer) { continue; }
            let q = format!("{layer}?");
            if liv.is_some() && !is_mine(src) {
                if let Some(f) = fac(layer) {
                    put!(layer, Some(f), "faction");
                } else if lp(layer).is_none() && chance(s, &q, if src == "role" { self.pr(&format!("{layer}_role")) } else { self.pr(&format!("member_{layer}")) }) {
                    put!(layer, nm, src);
                }
            } else if chance(s, &q, role_pct(layer, src, layer)) {
                put!(layer, nm, src);
            }
        }
        if let Some(e) = fac("emblem") { put!("emblem", Some(e), "faction"); } else { opt!("emblem", true, &v.emblem_grim); }
        let front = parts.get("back").and_then(|b| self.part("back", b).front.clone());
        if let Some(fr) = front.as_deref().and_then(|f| f.split_once('/')).map(|(_, n)| n.to_string()) {
            if !why.get("emblem").map_or(false, |w| is_mine(w)) && !banned("emblem", &fr) {
                let w = why["back"];
                put!("emblem", Some(fr), w); // a pack's straps cross the chest
            }
        }
        opt!("neck", true, none);
        opt!("prop", !kid, none); // children carry no role weapons
        if age == "elder" && !parts.contains_key("prop") && !bare.contains("prop") && !banned("prop", "cane") && roll(s, "cane") % 3 == 0 { put!("prop", Some("cane"), "seed"); }
        if why.get("back") == Some(&"npc") && why.get("prop").map_or(false, |w| is_mine(w)) {
            let (bt, pt) = (&self.part("back", &parts["back"]).tags, &self.part("prop", &parts["prop"]).tags);
            if !bt.iter().any(|t| spoken.contains(t) && !pt.contains(t)) { // "a katana" is in the hand, not also on the back
                parts.remove("back");
                why.remove("back");
                if why.get("emblem") == Some(&"npc") && self.part("emblem", &parts["emblem"]).kind.as_deref() == Some("straps") {
                    parts.remove("emblem");
                    why.remove("emblem");
                }
            }
        }
        let hidden: Set = parts.iter().flat_map(|(l, nm)| self.part(l, nm).hides.iter().cloned()).filter(|h| h != "body" && h != "head").collect();
        for h in hidden { parts.remove(&h); why.remove(&h); } // full plate covers the arms, power armor the legs too
        // ---- build
        let build = trait_("build").unwrap_or_else(|| {
            let strong = !rset.is_disjoint(&v.strong_roles);
            let (b, w): (Vec<&str>, Vec<u32>) = v.build_weights.get(&age).map_or(vec![], |x| x.iter().map(|(b, w)| {
                let mut w = *w;
                if v.strong_builds.contains(b) && strong { w *= 3; }
                if ["broad", "brawny", "stout", "heavy", "squat"].contains(&b.as_str()) && g == "f" { w = (w / 3).max(1); }
                (b.as_str(), w)
            }).collect()).into_iter().unzip();
            pick_w(s, "build", &b, &w).unwrap_or("average").to_string()
        });
        // ---- colours: wardrobe -> livery -> the part's own fixed colours -> the NPC's colour words -> equipment's
        let sorted = |it: Vec<&String>| { let mut x: Vec<String> = it.into_iter().cloned().collect(); x.sort(); x };
        let mut wards = sorted(tat.intersection(&amb).collect());
        if wards.is_empty() { wards = sorted(amb.iter().collect()); }
        if wards.is_empty() { wards = sorted(tat.iter().collect()); }
        if wards.is_empty() { wards = v.ambience.clone(); }
        let ward = pick(s, "wardrobe", &wards).cloned().unwrap_or_default();
        let (tops, bottoms, accents) = &v.wardrobes[&ward];
        let mut skin = v.skin.clone();
        if amb.contains("occult") { skin.extend(v.skin_occult.iter().cloned()); }
        let hair = if age == "elder" && roll(s, "grey") % 100 < 85 { &v.hair_old }
            else if chance(s, "fancy?", v.fancy_pct.get(&ward).copied().unwrap_or(0)) { &v.hair_fancy } else { &v.hair_natural };
        let hatc: Vec<String> = bottoms.iter().chain(tops.iter().take(4)).cloned().collect();
        let p = |key: &str, items: &[String]| pick(s, key, items).cloned().unwrap_or_default();
        let mut pal: BTreeMap<String, String> = [
            ("s", p("skin", &skin)), ("h", p("hairc", hair)), ("e", p("eye", if parts.get("eyes").map(String::as_str) == Some("glow") { &v.eye_glow } else { &v.eye })),
            ("t", p("top", tops)), ("u", p("second", &v.second)), ("b", p("bottom", bottoms)), ("o", p("boots", &v.boots)),
            ("a", p("accent", accents)), ("m", p("metal", &v.metal)), ("c", p("hatc", &hatc)), ("k", p("cape", tops)),
            ("p", p("prop", &v.prop)), ("y", p("tie", accents)), ("n", p("neon", if ward == "neon" { accents } else { &v.neon })),
            ("q", p("mask", &v.mask)), ("l", p("flower", &v.flower)), ("w", p("wood", &v.wood)),
        ].into_iter().map(|(k, c)| (k.to_string(), c)).collect();
        pal.insert("g".into(), pal["a"].clone());
        if let Some(l) = &liv {
            for (k, c) in &l.pal { if uniform || *k == "g" { pal.insert(k.to_string(), c.clone()); } }
        }
        pal.extend(tp.pal.clone());
        if tp.onepiece {
            pal.insert("b".into(), pal["t"].clone());
        } else if let Some(l) = parts.get("lower") {
            pal.extend(self.part("lower", l).pal.clone());
        }
        for tags in [&n, &eq_tags] {
            let (mut own, mut loose): (BTreeMap<String, String>, Vec<String>) = Default::default();
            for (c, sl) in self.colours(tags) {
                if sl.is_some() || v.hair_colors.contains(&c) {
                    let sl = sl.unwrap_or_else(|| "h".into());
                    let hx = self.hexof(&c, &sl);
                    own.entry(sl).or_insert(hx);
                } else {
                    loose.push(c);
                }
            }
            for c in loose { // a colour with no noun: the top, then the accent
                if let Some(sl) = ["t", "a"].into_iter().find(|sl| !own.contains_key(*sl)) { own.insert(sl.into(), self.hexof(&c, sl)); }
            }
            if let (Some(t), true) = (own.get("t").cloned(), tp.onepiece) { own.entry("b".into()).or_insert(t); }
            pal.extend(own);
        }
        let mut amb_v: Vec<String> = amb.iter().cloned().collect();
        amb_v.sort();
        Spec { seed: s, words: [n.clone(), no.clone(), r.clone(), wd.clone(), liv.map_or(vec![], |l| l.words), eq_tags], amb: amb_v, age, g, build, parts, why, pal }
    }

    /// spec -> H rows of W pixels (None = clear), outlined. kit64.compose: body defaults to 'base', head to 'oval',
    /// nose to 'straight'; g 'x' draws the male body and every part's male / neutral drawing.
    pub fn compose(&self, spec: &Spec) -> Vec<Vec<Option<Rgb>>> {
        // 5-tone ramp by token digit: 0 dark, 1 base, 2 light, 3 deep, 4 highlight (shadows cool, lights warm)
        let shades = |c: Rgb| {
            let (r, g, b) = (c.0 as u32, c.1 as u32, c.2 as u32);
            [((r * 178 >> 8) as u8, (g * 170 >> 8) as u8, (b * 190 >> 8) as u8), c,
             ((r + ((255 - r) * 96 >> 8)) as u8, (g + ((255 - g) * 84 >> 8)) as u8, (b + ((255 - b) * 60 >> 8)) as u8),
             ((r * 112 >> 8) as u8, (g * 102 >> 8) as u8, (b * 138 >> 8) as u8),
             ((r + ((255 - r) * 176 >> 8)) as u8, (g + ((255 - g) * 160 >> 8)) as u8, (b + ((255 - b) * 118 >> 8)) as u8)]
        };
        let g = if spec.g.is_empty() { "x" } else { spec.g.as_str() };
        let mut pal: HashMap<u8, [Rgb; 5]> = spec.pal.iter().filter_map(|(k, h)| k.bytes().next().map(|b| (b, shades(wr::hex_rgb(h))))).collect();
        let skin = wr::hex_rgb(spec.pal.get("s").map_or("#d8a888", String::as_str));
        for (k, ((tr, tg, tb), num)) in &self.derived {
            let Some(b) = k.bytes().next() else { continue };
            let d = |s: u8, t: i32| (s as i32 + ((t - s as i32) * num >> 8)) as u8;
            pal.entry(b).or_insert_with(|| shades((d(skin.0, *tr), d(skin.1, *tg), d(skin.2, *tb))));
        }
        let mut parts: HashMap<&str, &str> = spec.parts.iter().map(|(k, n)| (k.as_str(), n.as_str())).collect();
        for (l, d) in [("body", "base"), ("head", "oval"), ("nose", "straight")] { parts.entry(l).or_insert(d); }
        let hw = parts.get("headwear").and_then(|n| self.parts.get(&format!("headwear/{n}")));
        let lw = parts.get("lower").and_then(|n| self.parts.get(&format!("lower/{n}")));
        let none = Build::default();
        let b = self.builds.get(if spec.build.is_empty() { "average" } else { spec.build.as_str() }).unwrap_or(&none);
        let dy = b.del_rows.len() as i32 - b.dup_rows.len() as i32;
        let body: HashMap<&str, bool> = self.layers.iter().map(|(l, b)| (l.as_str(), *b)).collect();
        // the draw list: back pass, then the layers (the hair's locks after `locks_after`)
        let mut todo: Vec<(&str, &str)> = self.back_order.iter().map(|l| (l.as_str(), "rows_back")).collect();
        for (l, _) in &self.layers {
            todo.push((l.as_str(), "rows"));
            if *l == self.locks_after { todo.push(("hair", "rows_locks")); }
        }
        let mut out: Vec<Vec<Option<Rgb>>> = vec![vec![None; W]; H];
        for (layer, f) in todo {
            let Some(name) = parts.get(layer) else { continue };
            if hw.map_or(false, |h| h.noface) && matches!(layer, "facial" | "facewear" | "ink") { continue; }
            let Some(p) = self.parts.get(&format!("{layer}/{name}")) else { continue };
            let gf = format!("{f}{}", if g == "f" { "_f" } else { "_m" });
            let Some(src) = p.grids.get(gf.as_str()).or_else(|| p.grids.get(f)) else { continue };
            let mut gr: Grid = src.clone();
            if layer == "hair" && f == "rows" { for row in gr.iter_mut().take(hw.map_or(0, |h| h.clip)) { *row = [None; W]; } }
            if layer == "footwear" && lw.map_or(false, |l| l.clipfoot) { for row in gr.iter_mut().take(self.foot_top) { *row = [None; W]; } }
            if body.get(layer).copied().unwrap_or(false) { build(&mut gr, b, self.body_top); }
            else if dy > 0 { gr.truncate(H - dy as usize); for _ in 0..dy { gr.insert(0, [None; W]); } }
            else { for _ in 0..-dy { gr.remove(0); gr.push([None; W]); } }
            if f == "rows" && self.rim.iter().any(|r| r == layer) { // darken the body px that touch this part, once each
                for y in 0..H {
                    for x in 0..W {
                        if gr[y][x].is_some() { continue; }
                        let touch = [(1i32, 0i32), (-1, 0), (0, 1), (0, -1)].iter().any(|(i, j)| {
                            let (u, w) = (x as i32 + i, y as i32 + j);
                            (0..W as i32).contains(&u) && (0..H as i32).contains(&w) && gr[w as usize][u as usize].is_some()
                        });
                        if let (true, Some(c)) = (touch, out[y][x]) {
                            let d = |v: u8| (v as u32 * 5 >> 3) as u8;
                            out[y][x] = Some((d(c.0), d(c.1), d(c.2)));
                        }
                    }
                }
            }
            for y in 0..H {
                for x in 0..W {
                    if let Some((sl, sh)) = gr[y][x] {
                        let c = if sl == b'x' { self.fixed.get(&sh).copied() } else { pal.get(&sl).and_then(|s| s.get(sh.wrapping_sub(b'0') as usize).copied()) };
                        if c.is_some() { out[y][x] = c; }
                    }
                }
            }
        }
        let mut res = out.clone();
        let o = [self.outline.0 as u32, self.outline.1 as u32, self.outline.2 as u32];
        for y in 0..H {
            for x in 0..W {
                if out[y][x].is_some() { continue; }
                let nb: Vec<Rgb> = [(1i32, 0i32), (-1, 0), (0, 1), (0, -1)].iter().filter_map(|(i, j)| {
                    let (u, w) = (x as i32 + i, y as i32 + j);
                    if (0..W as i32).contains(&u) && (0..H as i32).contains(&w) { out[w as usize][u as usize] } else { None }
                }).collect();
                if !nb.is_empty() {
                    let m = |k: usize, f: fn(&Rgb) -> u8| ((nb.iter().map(|n| f(n) as u32).sum::<u32>() / nb.len() as u32 * 69 + o[k] * 187) >> 8) as u8;
                    res[y][x] = Some((m(0, |n| n.0), m(1, |n| n.1), m(2, |n| n.2)));
                }
            }
        }
        res
    }
}

/// Column / row surgery of a build on a body layer (columns only from row `top` down).
fn build(g: &mut Grid, b: &Build, top: usize) {
    let (y0, y1) = b.col_rows.unwrap_or((top, H - 1));
    for y in top.max(y0)..=y1.min(H - 1) {
        let mut row: Vec<Tok> = g[y].to_vec();
        for &x in &b.del_cols {
            row.remove(x);
            if x < W / 2 { row.insert(0, None); } else { row.push(None); }
        }
        for &x in &b.dup_cols {
            if x < W / 2 { row.remove(0); row.insert(x, row[x - 1]); } else { row.pop(); row.insert(x, row[x]); }
        }
        g[y].copy_from_slice(&row);
    }
    for &r in &b.del_rows {
        g.remove(r);
        g.insert(0, [None; W]);
    }
    for &r in &b.dup_rows {
        g.insert(r, g[r]);
        g.remove(0);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use sha2::{Digest, Sha256};

    fn text(v: &Value) -> Vec<&str> { // '' = no words; a string; or a list of strings
        match v.as_array() { Some(a) => a.iter().filter_map(Value::as_str).collect(), None => v.as_str().filter(|s| !s.is_empty()).into_iter().collect() }
    }
    fn map(v: &Value) -> BTreeMap<String, String> { v.as_object().unwrap().iter().map(|(k, x)| (k.clone(), x.as_str().unwrap().to_string())).collect() }
    fn list(v: &Value) -> Vec<String> { v.as_array().unwrap().iter().map(|x| x.as_str().unwrap().to_string()).collect() }

    /// assets/pixel/npc/test_vectors.json: every case reproduces (tags, ambiences, person, parts, why, palette, pixels).
    #[test]
    fn npc_vectors() {
        let k = kit();
        let doc: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/kits/npc/test_vectors.json")).unwrap();
        let cases = doc.as_array().unwrap();
        assert!(cases.len() >= 47);
        let mut bad = vec![];
        for c in cases {
            let (i, note) = (&c["in"], c["note"].as_str().unwrap());
            let eq: Option<Equip> = i.get("equip").filter(|e| e.is_object()).map(map);
            let sp = k.npc_spec(i["world_key"].as_str().unwrap(), i["npc_id"].as_str().unwrap(), &text(&i["npc_words"]), i["faction_id"].as_str(),
                &text(&i["faction_words"]), &text(&i["world_words"]), &text(&i["role_words"]), i.get("lens").and_then(Value::as_str), eq.as_ref());
            let mut ok = sp.seed as u64 == c["seed"].as_u64().unwrap();
            for (j, key) in ["npc", "no", "role", "world", "faction", "equip"].iter().enumerate() { ok &= sp.words[j] == list(&c["tags"][key]); }
            ok &= sp.amb == list(&c["amb"]);
            ok &= (sp.age.as_str(), sp.g.as_str(), sp.build.as_str()) == (c["age"].as_str().unwrap(), c["g"].as_str().unwrap(), c["build"].as_str().unwrap());
            ok &= sp.parts == map(&c["parts"]);
            ok &= sp.why.iter().map(|(a, b)| (a.clone(), b.to_string())).collect::<BTreeMap<_, _>>() == map(&c["why"]);
            ok &= sp.pal == map(&c["pal"]);
            if !ok { bad.push(format!("{note}: spec {:?} / want parts {} why {}", sp, c["parts"], c["why"])); continue; }
            let raw: Vec<u8> = k.compose(&sp).iter().flatten().flat_map(|p| match p { Some((r, g, b)) => [*r, *g, *b, 255], None => [0; 4] }).collect();
            if hex::encode(Sha256::digest(&raw)) != c["rgba_sha256"].as_str().unwrap() { bad.push(format!("{note}: pixels")); }
            if let Some(fs) = c.get("faction_seed").and_then(Value::as_u64) { assert_eq!(seed_of(i["world_key"].as_str().unwrap(), i["faction_id"].as_str().unwrap()) as u64, fs); }
        }
        assert!(bad.is_empty(), "{} of {} npc vectors differ:\n{}", bad.len(), cases.len(), bad.join("\n"));
    }

    /// Who the person is: never a coin flip, never a seeded beard (npcgen.py demo, same cases).
    #[test]
    fn npc_gender() {
        let k = kit();
        let sp = |id: &str, w: &[&str]| k.npc_spec("w", id, w, None, &[], &[], &[], None, None);
        for i in 0..200 {
            let id = format!("npc:u{i}");
            let a = sp(&id, &[]);
            assert!(a.g == "x" && !a.parts.contains_key("facial") && a.parts.iter().all(|(l, n)| k.part(l, n).gs().is_empty()), "{i} {:?}", a.parts);
            let b = sp(&id, &["a red coat", "pronouns: she/her"]);
            assert!(b.g == "f" && !b.parts.contains_key("facial") && b.words[0].starts_with(&["red".to_string()]), "{i}");
            assert!(!k.npc_spec("w", &id, &["an old man"], None, &[], &[], &["wizard"], None, None).parts.contains_key("facial"));
        }
        assert!(sp("npc:he", &["grey beard", "pronouns: he/him"]).parts.contains_key("facial"));
        let q = sp("npc:q", &["the queen"]);
        assert!(q.g == "f" && q.words[0].contains(&"noble".to_string()));
        let b = sp("npc:b", &["a bearded woman"]);
        assert!(b.g == "f" && b.parts.contains_key("facial"));
        assert_eq!(sp("npc:t", &["her coat", "pronouns: they/them"]).g, "x");
        assert_eq!(sp("npc:t", &["a coat", "identity: Ann, his sister"]).g, "x");
        let fig = k.compose(&sp("npc:z", &["a red scarf"]));
        assert_eq!((fig.len(), fig[0].len()), (H, W));
    }
}
