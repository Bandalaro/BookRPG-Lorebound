//! LPC word mapper: save text in, lpc spec out — twin of python/rpgtui/art/lpc_words.py (docs/features/lpc-art.md,
//! "the save dresses everyone"). Data: python/rpgtui/data/lpc_vocab.json (embedded); vectors: lpc_words_vectors.json.
//!   spec(..) -> the same JSON object Python returns ({"lpc": false, ..} when LPC cannot draw that species)
//!   figure(spec, row, direction) -> a 64x96 band figure (feet on row 94) + its bob pose + hi(d) (Scale2x / Scale4x)
//!   scene_row(text) -> "combat_idle" | "sit" | "walk"
//! Priority per slot: equipment > npc words > faction livery > role words > world words > seed.
//! Seed = fnv1a32("world_key|npc_id"), wordread::roll per key: the same NPC always gets the same look.
use crate::art::pixel_scene::Px;
use crate::{art::engine, art::lpc, art::pixelup, art::wordread as wr};
use serde_json::{json, Map, Value};
use std::collections::{BTreeMap, HashMap, HashSet};
use std::sync::{Arc, Mutex, OnceLock};

/// Figure row of LPC frame row 0: the frame's feet (row 61) land on the kit's feet row 94.
pub const PAD: usize = 33;

/// A JSON object's entries in file order (serde_json's Map is sorted; Python iterates dicts in file order).
pub(crate) struct Ordered(pub Vec<(String, Value)>);
impl<'de> serde::Deserialize<'de> for Ordered {
    fn deserialize<D: serde::Deserializer<'de>>(d: D) -> Result<Self, D::Error> {
        struct Vis;
        impl<'de> serde::de::Visitor<'de> for Vis {
            type Value = Ordered;
            fn expecting(&self, f: &mut std::fmt::Formatter) -> std::fmt::Result { f.write_str("an object") }
            fn visit_map<A: serde::de::MapAccess<'de>>(self, mut m: A) -> Result<Ordered, A::Error> {
                let mut v = vec![];
                while let Some(e) = m.next_entry::<String, Value>()? { v.push(e); }
                Ok(Ordered(v))
            }
        }
        d.deserialize_map(Vis)
    }
}
#[derive(serde::Deserialize)]
struct VocabOrder { parts: Ordered, rows: Ordered, equip: Ordered }
#[derive(serde::Deserialize)]
struct PalCloth { cloth: PalSchemes }
#[derive(serde::Deserialize)]
struct PalSchemes { schemes: PalUlpc }
#[derive(serde::Deserialize)]
struct PalUlpc { ulpc: Ordered }

struct Data {
    v: Value,
    slot: HashMap<String, Option<String>>,
    wi: HashMap<String, Vec<String>>,
    noun: HashMap<String, Option<String>>,
    role: HashMap<String, Value>,
    exact: HashSet<String>,
    syn: HashMap<String, String>,
    colours: HashSet<String>,
    cloth_mid: Vec<(String, lpc::Rgb)>,
    rows: Vec<(String, Value)>,
    equip: Vec<(String, Value)>,
    parts: Vec<String>, // vocab `parts` in file order
}

fn strs(v: &Value) -> Vec<String> {
    v.as_array().map_or(vec![], |a| a.iter().filter_map(|x| x.as_str().map(String::from)).collect())
}
fn set(v: &Value) -> HashSet<String> { strs(v).into_iter().collect() }
fn truthy(v: &Value) -> bool {
    match v { Value::Null => false, Value::Bool(b) => *b, Value::Array(a) => !a.is_empty(), Value::Object(o) => !o.is_empty(),
              Value::String(s) => !s.is_empty(), Value::Number(n) => n.as_f64() != Some(0.0) }
}

fn data() -> Option<&'static Data> {
    static D: OnceLock<Option<Data>> = OnceLock::new();
    D.get_or_init(|| {
        if !lpc::available() { return None; }
        const SRC: &str = include_str!("../../../python/rpgtui/data/lpc_vocab.json");
        let v: Value = serde_json::from_str(SRC).ok()?;
        let vo: VocabOrder = serde_json::from_str(SRC).ok()?;
        let st = &v["slot_of_type"];
        let slot: HashMap<String, Option<String>> = lpc::items().iter().map(|i| {
            let t = lpc::part(i)["type"].as_str().unwrap_or("");
            (i.clone(), if t == "body" { Some("body".into()) } else { st[t].as_str().map(String::from) })
        }).collect();
        let mut wi: HashMap<String, Vec<String>> = HashMap::new();
        for (item, words) in &vo.parts.0 {
            for w in strs(words) { wi.entry(w).or_default().push(item.clone()); }
        }
        for (w, items) in v["items"].as_object()? { // hand items replace the tag matches in the slots they cover
            let mut l = strs(items);
            let ss: HashSet<Option<String>> = l.iter().map(|i| slot.get(i).cloned().flatten()).collect();
            l.extend(wi.get(w).into_iter().flatten().filter(|i| !ss.contains(&slot.get(*i).cloned().flatten())).cloned());
            let mut seen = HashSet::new();
            l.retain(|x| seen.insert(x.clone()));
            wi.insert(w.clone(), l);
        }
        let mut noun: HashMap<String, Option<String>> =
            v["nouns"].as_object()?.iter().map(|(k, s)| (k.clone(), s.as_str().map(String::from))).collect();
        for (w, items) in &wi { // a word whose parts all sit in one slot names that slot
            let ss: HashSet<Option<String>> = items.iter().map(|i| slot.get(i).cloned().flatten()).collect();
            if ss.len() == 1 && !noun.contains_key(w) { noun.insert(w.clone(), ss.into_iter().next().unwrap()); }
        }
        let mut role = HashMap::new();
        for (w, r) in v["roles"].as_object()? { // "paladin": "knight" -> the knight entry
            let mut r = r;
            while let Some(s) = r.as_str() { r = &v["roles"][s]; }
            role.insert(w.clone(), r.clone());
        }
        let syn: HashMap<String, String> = v["syn"].as_object()?.iter().map(|(k, s)| (k.clone(), s.as_str().unwrap_or("").to_string())).collect();
        let colours: HashSet<String> = v["colors"].as_object()?.keys().cloned().collect();
        let mut exact: HashSet<String> = wi.keys().chain(noun.keys()).chain(colours.iter()).cloned().collect();
        exact.extend(syn.values().cloned());
        let pal: PalCloth = serde_json::from_str(&std::fs::read_to_string(lpc::art_dir().join("palettes.json")).ok()?).ok()?;
        let cloth_mid = pal.cloth.schemes.ulpc.0.iter()
            .map(|(r, h)| (r.clone(), lpc::rgb(h[3].as_str().unwrap_or("")))).collect();
        Some(Data { v, slot, wi, noun, role, exact, syn, colours, cloth_mid, rows: vo.rows.0, equip: vo.equip.0,
                   parts: vo.parts.0.iter().map(|p| p.0.clone()).collect() })
    }).as_ref()
}

// ---------------------------------------------------------------- reading
fn pick(seed: u32, key: &str, items: &[String]) -> Option<String> {
    if items.is_empty() { None } else { Some(items[wr::roll(seed, key) as usize % items.len()].clone()) }
}
fn chance(seed: u32, key: &str, pct: i64) -> bool { (wr::roll(seed, key) as i64) % 100 < pct }

impl Data {
    fn slot_of(&self, i: &str) -> Option<&str> { self.slot.get(i).and_then(|s| s.as_deref()) }
    /// The parts a word names in a slot, None when it names the slot but no part ("hair", "shirt").
    fn items(&self, word: &str, slot: &str) -> Option<Vec<String>> {
        let its: Vec<String> = self.wi.get(word).into_iter().flatten().filter(|i| self.slot_of(i) == Some(slot)).cloned().collect();
        (!its.is_empty()).then_some(its)
    }
}

pub type Named = HashMap<String, Option<Vec<String>>>;

/// Text -> ({slot: items | None}, {slot: colour word}, [loose colour words], {negated tags}). Per segment (split on
/// , ; . ( ) newlines): nouns name slots, words that span slots narrow the named slots' parts; a colour word binds
/// to the next noun, else the previous one, else it is loose. The first segment that names a slot's parts wins.
fn parse(d: &Data, lines: &[String]) -> (Named, HashMap<String, String>, Vec<String>, HashSet<String>) {
    let (mut named, mut col, mut loose, mut neg): (Named, HashMap<String, String>, Vec<String>, HashSet<String>) = Default::default();
    let isect = |a: &[String], b: &[String]| -> Vec<String> { a.iter().filter(|i| b.contains(i)).cloned().collect() };
    for line in lines {
        for seg in line.split([',', ';', '.', '(', ')', '\n']) {
            let (tags, no) = wr::read(&[seg], &d.exact, &d.syn, &HashSet::new(), &d.colours, None);
            neg.extend(no);
            let mut local: Named = HashMap::new();
            for t in &tags {
                if let Some(Some(s)) = d.noun.get(t) {
                    let its = d.items(t, s);
                    match local.get(s) {
                        None | Some(None) => { local.insert(s.clone(), its); }
                        Some(Some(cur)) => if let Some(its) = its {
                            let x = isect(cur, &its);
                            if !x.is_empty() { local.insert(s.clone(), Some(x)); }
                        },
                    }
                }
            }
            for t in &tags {
                if matches!(d.noun.get(t), Some(Some(_))) || !d.wi.contains_key(t) { continue; }
                let keys: Vec<String> = local.keys().cloned().collect();
                for s in keys {
                    if let Some(sub) = d.items(t, &s) {
                        let nv = match &local[&s] { None => sub, Some(cur) => { let x = isect(cur, &sub); if x.is_empty() { cur.clone() } else { x } } };
                        local.insert(s, Some(nv));
                    }
                }
            }
            for (s, its) in local {
                if named.get(&s).map_or(true, |x| x.is_none()) { named.insert(s, its); }
            }
            let at: Vec<(usize, Option<&String>)> = tags.iter().enumerate().filter_map(|(i, t)| d.noun.get(t).map(|s| (i, s.as_ref()))).collect();
            for (i, t) in tags.iter().enumerate() {
                if !d.colours.contains(t) { continue; }
                // python: next(...) yields the first entry's slot even when it is None, then `or` the other side
                let s = at.iter().find(|(j, _)| *j > i).and_then(|x| x.1).or_else(|| at.iter().rev().find(|(j, _)| *j < i).and_then(|x| x.1));
                match s { Some(s) => { col.entry(s.clone()).or_insert_with(|| t.clone()); } None => loose.push(t.clone()) }
            }
        }
    }
    (named, col, loose, neg)
}

/// For lpc_look: parse() on lines (None without assets/lpc).
pub fn parse_lines(lines: &[String]) -> Option<(Named, HashMap<String, String>, Vec<String>, HashSet<String>)> {
    data().map(|d| parse(d, lines))
}
/// The vocab (lpc_vocab.json) as JSON.
pub fn vocab() -> &'static Value {
    static NULL: Value = Value::Null;
    data().map_or(&NULL, |d| &d.v)
}
/// The lpc_words slot of an item (body = "body"); None for a type with no slot.
pub fn slot_of(item: &str) -> Option<&'static str> {
    data()?.slot_of(item)
}
/// The vocab's parts in file order.
pub fn vocab_parts() -> &'static [String] {
    data().map_or(&[], |d| d.parts.as_slice())
}

fn field(x: &str) -> String {
    x.split_once(':').map_or(String::new(), |(a, _)| a.trim().to_lowercase())
}

/// The scene's action -> animation row.
pub fn scene_row(text: &str) -> &'static str {
    let ws: HashSet<String> = wr::toks(text).into_iter().collect();
    let Some(d) = data() else { return "walk" };
    for (r, words) in &d.rows {
        if strs(words).iter().any(|w| ws.contains(w)) {
            return match r.as_str() { "combat_idle" => "combat_idle", "sit" => "sit", _ => "walk" };
        }
    }
    "walk"
}

/// python AGE: `\bage[ds]?\s*:?\s*(\d{1,3})\b|(?:^|[,;]\s*)(\d{1,3})\s*(?=[,;]|\s*(?:years?|yo)\b)`, search -> the number.
fn age_search(x: &str) -> Option<u64> {
    let c: Vec<char> = x.chars().collect();
    let w = |i: usize| c.get(i).is_some_and(|ch| ch.is_alphanumeric() || *ch == '_');
    let ws = |mut i: usize| { while c.get(i).is_some_and(|ch| ch.is_whitespace()) { i += 1 } i };
    let run = |i: usize| { let mut j = i; while c.get(j).is_some_and(|ch| ch.is_ascii_digit()) { j += 1 } j };
    let num = |i: usize, j: usize| c[i..j].iter().collect::<String>().parse::<u64>().ok();
    let word = |i: usize, s: &str| { let n = s.chars().count(); c.get(i..i + n).is_some_and(|x| x.iter().copied().eq(s.chars())) && !w(i + n) };
    for i in 0..c.len() {
        if !(i > 0 && w(i - 1)) && c.get(i..i + 3).is_some_and(|x| x == ['a', 'g', 'e']) {
            let mut j = i + 3;
            if matches!(c.get(j), Some('d' | 's')) { j += 1 }
            j = ws(j);
            if c.get(j) == Some(&':') { j = ws(j + 1) }
            let e = run(j);
            if (1..=3).contains(&(e - j)) && !w(e) { return num(j, e); }
        }
        for j in [(i == 0).then_some(0), matches!(c[i], ',' | ';').then(|| ws(i + 1))].into_iter().flatten() {
            let e = run(j);
            if (1..=3).contains(&(e - j)) {
                let k = ws(e);
                if matches!(c.get(k), Some(',' | ';')) || word(k, "years") || word(k, "year") || word(k, "yo") { return num(j, e); }
            }
        }
    }
    None
}

/// The spec cache key and result: one compose per distinct input (Python: lru_cache 256).
type SpecCache = Mutex<HashMap<String, Arc<Value>>>;

/// Same inputs as npckit (+ rating = validate::rating_art: modest | teen | mature). None when assets/lpc is missing.
#[allow(clippy::too_many_arguments)]
pub fn spec(world_key: &str, npc_id: &str, npc_text: &[String], faction_id: Option<&str>, faction_text: &[String],
            world_text: &[String], lens: Option<&str>, equip: Option<&BTreeMap<String, String>>, rating: &str) -> Option<Arc<Value>> {
    static C: OnceLock<SpecCache> = OnceLock::new();
    let d = data()?;
    let faction_id = faction_id.filter(|f| !f.is_empty());
    let lens = lens.filter(|l| !l.is_empty());
    let rating = if rating.is_empty() { "teen" } else { rating };
    let key = format!("{world_key}|{npc_id}|{npc_text:?}{faction_id:?}{faction_text:?}{world_text:?}{lens:?}{equip:?}{rating}");
    let c = C.get_or_init(Default::default);
    if let Some(v) = c.lock().unwrap_or_else(|e| e.into_inner()).get(&key) { return Some(v.clone()); }
    let v = Arc::new(compute(d, world_key, npc_id, npc_text, faction_id, faction_text, world_text, lens, equip, rating));
    let mut g = c.lock().unwrap_or_else(|e| e.into_inner());
    if g.len() >= 256 { g.clear(); } // ponytail: dropped whole at 256 (python LRU); same specs either way
    g.insert(key, v.clone());
    Some(v)
}

struct Ctx<'a> {
    d: &'a Data,
    seed: u32,
    bt: String,
    gk: &'static str,
    rating: &'a str,
    ban: HashSet<String>,
    off: HashSet<String>,
    offi: HashSet<String>,
    n: Named,
    f: Named,
    e: Named,
    bare: HashSet<String>,
    roles: Vec<&'a Value>,
    parts: HashMap<String, String>,
    why: HashMap<String, String>,
    done: HashSet<String>,
    moved: Vec<(String, String)>,
}

impl Ctx<'_> {
    fn ok(&self, i: &str) -> bool {
        let p = lpc::part(i);
        let has = |v: &Value, x: &str| v.as_array().is_some_and(|a| a.iter().any(|e| e.as_str() == Some(x)));
        truthy(p) && truthy(&p["layers"]) && p["layers"][0]["paths"].get(&self.bt).is_some() && !has(&p["broken"], &self.bt)
            && lpc::has_row(p, "walk") && !self.ban.contains(i)
    }

    /// The eligible parts of a list (else their fallbacks), one picked by the seed; None if none fits.
    fn choose(&self, items: &[String], key: &str) -> Option<String> {
        if items.is_empty() { return None; }
        let mut live: Vec<String> = items.iter().filter(|i| self.ok(i) && !self.offi.contains(*i)).cloned().collect();
        if live.is_empty() {
            live = items.iter().flat_map(|i| strs(&self.d.v["fallback"][i])).filter(|f| self.ok(f) && !self.offi.contains(f)).collect();
        }
        let mut seen = HashSet::new();
        live.retain(|x| seen.insert(x.clone()));
        pick(self.seed, key, &live)
    }

    fn role_hint(&self, slot: &str) -> (Vec<String>, i64) {
        for r in &self.roles {
            let Some(mut h) = r.get(slot).filter(|h| !h.is_null()) else { continue };
            let mut pct = 100;
            if h.get("items").is_some() && h.is_object() {
                pct = h.get("pct").and_then(Value::as_i64).unwrap_or(100);
                h = &h["items"];
            }
            let h = if h.is_object() { strs(&h[self.gk]) } else { strs(h) };
            if !h.is_empty() { return (h, pct); }
        }
        (vec![], 0)
    }

    fn put(&mut self, slot: &str, item: Option<String>, src: &str) {
        let Some(item) = item else { return };
        let s = self.d.slot_of(&item).unwrap_or("").to_string(); // a fallback may land in another slot (coat -> shirt)
        if !self.parts.contains_key(&s) || matches!(self.why.get(&s).map(String::as_str), Some("seed" | "role")) {
            self.parts.insert(s.clone(), item);
            self.why.insert(s.clone(), src.into());
            self.done.insert(slot.into());
            if s != slot { // ... and takes that slot's colour words
                match self.moved.iter_mut().find(|m| m.0 == s) { Some(m) => m.1 = slot.into(), None => self.moved.push((s, slot.into())) }
            }
        }
    }

    fn fill(&mut self, slot: &str, must: bool, seeds: &[String], pct: i64, kid_ok: bool) {
        if self.off.contains(slot) && !(slot == "legs" || (slot == "torso" && (self.gk == "f" || self.rating == "modest"))) {
            return; // "no hat"; "shirtless" only for a man, and never all-ages
        }
        if let Some(e) = self.e.get(slot).cloned() {
            if !self.parts.contains_key(slot) { let c = self.choose(&e.unwrap_or_default(), slot); self.put(slot, c, "equip"); }
        }
        if self.parts.contains_key(slot) || self.done.contains(slot) { return; }
        if let Some(Some(n)) = self.n.get(slot).cloned() {
            let c = self.choose(&n, slot);
            self.put(slot, c, "npc");
            if self.parts.contains_key(slot) || self.done.contains(slot) { return; }
        }
        let named = self.n.contains_key(slot);
        if let Some(Some(f)) = self.f.get(slot).cloned() {
            let c = self.choose(&f, slot);
            self.put(slot, c, "faction");
            if self.parts.contains_key(slot) { return; }
        }
        if self.bare.contains(slot) || (!kid_ok && self.bt == "child") { return; }
        let (h, p) = self.role_hint(slot);
        if !h.is_empty() && (named || must || chance(self.seed, &format!("{slot}?r"), p)) {
            let c = self.choose(&h, slot);
            self.put(slot, c, "role");
            if self.parts.contains_key(slot) { return; }
        }
        if !seeds.is_empty() && (named || must || chance(self.seed, &format!("{slot}?"), pct)) {
            let c = self.choose(seeds, slot);
            self.put(slot, c, "seed");
        }
        if (named || must) && !self.parts.contains_key(slot) { // asked for, no pool fits: any part of the slot this body wears
            let any: Vec<String> = lpc::items().iter().filter(|i| self.d.slot_of(i) == Some(slot) && self.d.v["parts"].get(i.as_str()).is_some()).cloned().collect();
            let c = self.choose(&any, &format!("{slot}!"));
            self.put(slot, c, if named { "npc" } else { "seed" });
        }
    }
}

const NO_FILL: [&str; 9] = ["body", "head", "ears", "horns", "tail", "wings", "beard", "mustache", "hair"];

fn any_in_harmony(v: &Value, lw: &HashSet<String>) -> bool {
    strs(&v["harmony"]["robe_words"]).iter().any(|w| lw.contains(w))
}

/// lpc-look.md "Harmonised fill": every worn slot the words left uncoloured gets {cloth, metal} from the anchor colour
/// (data: vocab `harmony`): accents repeat it, the rest take an equally good neutral companion (seed pick).
fn harmonise(d: &Data, cw: &mut HashMap<String, Value>, parts: &HashMap<String, String>, seed: u32, robe: bool) {
    let h = &d.v["harmony"];
    let wc = |cw: &HashMap<String, Value>, s: &str, m: &str| -> Option<String> {
        let k = parts.contains_key(s).then(|| cw.get(s).and_then(|x| x.get(m)).and_then(Value::as_str)).flatten()?;
        (!k.is_empty() && lpc::ramp(m, k).is_some()).then(|| k.to_string())
    };
    let ao = strs(&h["anchor_order"]);
    let mut anchor = ao.iter().find_map(|s| wc(cw, s, "cloth"))
        .or_else(|| ao.iter().find_map(|s| wc(cw, s, "metal").and_then(|m| h["metal_cloth"][m.as_str()].as_str().map(String::from))));
    let metal = strs(&d.v["order"]).iter().find_map(|s| wc(cw, s, "metal")).or_else(|| pick(seed, "metal~", &strs(&h["metal"])));
    let anchor = match anchor.take() {
        Some(a) => a,
        None => { // no colour worded at all: the anchor dresses the main top
            let a = pick(seed, "anchor", &strs(&h["base"])).unwrap_or_default();
            cw.insert(if parts.contains_key("outer") { "outer" } else { "torso" }.into(), json!({"cloth": a, "metal": metal}));
            a
        }
    };
    let comp = { let c = strs(&h["companion"][anchor.as_str()]); if c.is_empty() { strs(&h["companion"]["gray"]) } else { c } };
    let mut slots: Vec<&String> = parts.keys().filter(|s| !s.is_empty()).collect();
    slots.sort_by_key(|s| *s != "torso"); // the torso first: a robe's legs copy it (the rest are order-free seed picks)
    for s in slots {
        if cw.contains_key(s) || NO_FILL.contains(&s.as_str()) { continue; }
        let c = match wc(cw, "torso", "cloth") {
            Some(t) if robe && s == "legs" => Some(t),
            _ if h["role"][s.as_str()] == "accent" => Some(anchor.clone()),
            _ => pick(seed, &format!("{s}~"), &comp),
        };
        cw.insert(s.clone(), json!({"cloth": c, "metal": metal}));
    }
}

/// A livery hex -> the nearest cloth ramp (by its index-3 shade; ties: palette order).
fn ramp_of(d: &Data, hexc: &str) -> String {
    let c = lpc::rgb(hexc);
    let dist = |r: &lpc::Rgb| (0..3).map(|k| (r[k] as i64 - c[k] as i64).pow(2)).sum::<i64>();
    let mut best: Option<(&String, i64)> = None;
    for (name, r) in &d.cloth_mid {
        let x = dist(r);
        if best.is_none_or(|b| x < b.1) { best = Some((name, x)); }
    }
    best.map(|b| b.0.clone()).unwrap_or_default()
}

#[allow(clippy::too_many_arguments)]
/// The first species word of the look lines. A species word is only a modifier (no species) when it is the first
/// part of a hyphenated word ("ghost-thread"; "half-elf" = elf) or the next word in the same phrase is a
/// `species_mod` noun ("wolf pelt", "fox mask", "dragon slayer"). Twin: python _species_word.
fn species_word(v: &Value, look: &[String]) -> Option<String> {
    let m = strs(&v["species_mod"]);
    for x in look {
        for ph in x.split(|c: char| ",.;:!?()".contains(c)) {
            let ws = wr::toks(&ph.split_whitespace().map(|p| p.rsplit('-').next().unwrap_or("")).collect::<Vec<_>>().join(" "));
            for (i, w) in ws.iter().enumerate() {
                if v["species"].get(w.as_str()).is_some() && !ws.get(i + 1).is_some_and(|n| m.contains(n)) {
                    return Some(w.clone());
                }
            }
        }
    }
    None
}

fn compute(d: &Data, world_key: &str, npc_id: &str, lines: &[String], faction_id: Option<&str>, faction_text: &[String],
           world_text: &[String], lens: Option<&str>, equip: Option<&BTreeMap<String, String>>, rating: &str) -> Value {
    let v = &d.v;
    let seed = wr::fnv1a32(&format!("{world_key}|{npc_id}"));
    let about = strs(&v["about"]);
    let look: Vec<String> = lines.iter().filter(|x| !about.contains(&field(x))).cloned().collect();
    let who: Vec<&String> = lines.iter().filter(|x| field(x) != "expression").collect();
    let lt: Vec<Vec<String>> = look.iter().map(|x| wr::toks(x)).collect();
    let wt: Vec<String> = who.iter().flat_map(|x| wr::toks(x)).collect();
    let lw: HashSet<String> = lt.iter().flatten().cloned().collect();
    let any_in = |k: &str| strs(&v[k]).iter().any(|w| lw.contains(w));
    // ---- who: species, gender, age, build
    let sp_word = species_word(v, &look);
    let sp = &v["species"][sp_word.as_deref().unwrap_or("human")];
    if sp == &Value::Bool(false) {
        return json!({"lpc": false, "species": sp_word, "seed": seed});
    }
    let gender = |w: &str| v["gender"][w].as_str().map(String::from);
    let said: Vec<String> = lines.iter().filter(|x| matches!(field(x).as_str(), "pronouns" | "gender"))
        .flat_map(|x| wr::toks(x.split_once(':').map_or("", |p| p.1))).filter_map(|w| gender(&w)).collect();
    let (mut nf, mut nm) = (0, 0);
    for w in lines.iter().flat_map(|x| wr::toks(x)) {
        match gender(&w).as_deref() { Some("f") => nf += 1, Some("m") => nm += 1, _ => {} }
    }
    let mut g = said.first().filter(|s| !s.is_empty()).cloned()
        .unwrap_or_else(|| if nf > nm { "f" } else if nm > nf { "m" } else { "x" }.into());
    let mut guess = false;
    if g == "x" && !said.is_empty() { // an explicit they/them line: the body by the stable seed, never by the name
        g = pick(seed, "gender", &["f".into(), "m".into()]).unwrap();
    } else if g == "x" { // ponytail: last resort, a first name's ending (identity line, else the id); misses Ruth / Iris
        guess = true;
        let idl = lines.iter().find(|x| field(x) == "identity").map(|x| x.split_once(':').unwrap().1.to_string()).unwrap_or_default();
        let idl = if idl.is_empty() { npc_id.rsplit(':').next().unwrap_or("").to_string() } else { idl };
        let first = wr::toks(&idl).into_iter().next().unwrap_or_default();
        g = if first.len() > 2 && strs(&v["name_f"]).iter().any(|e| first.ends_with(e.as_str())) { "f" } else { "m" }.into();
    }
    let mut yrs = who.iter().find_map(|x| age_search(x));
    for i in 0..wt.len() { // "a nineteen-year-old", "73 years old"
        if (wt[i] == "year" || wt[i] == "years") && i + 1 < wt.len() && wt[i + 1] == "old" && yrs.is_none() {
            let s: u64 = wt[i.saturating_sub(2)..i].iter()
                .map(|x| if !x.is_empty() && x.bytes().all(|b| b.is_ascii_digit()) { x.parse().unwrap_or(0) } else { v["numbers"][x.as_str()].as_u64().unwrap_or(0) }).sum();
            yrs = (s != 0).then_some(s);
        }
    }
    let age: String = if let Some(y) = yrs {
        v["age_years"].as_array().unwrap().iter().find(|a| y < a[0].as_u64().unwrap_or(0)).map(|a| a[1].as_str().unwrap().to_string()).unwrap()
    } else {
        let aw = wt.iter().enumerate().find(|(i, w)| v["age_words"].get(w.as_str()).is_some()
            && !(w.as_str() == "old" && *i > 0 && (wt[i - 1] == "year" || wt[i - 1] == "years")))
            .and_then(|(_, w)| v["age_words"][w.as_str()].as_str()).filter(|s| !s.is_empty()).map(String::from);
        aw.unwrap_or_else(|| {
            let pool: Vec<String> = v["age_seed"].as_array().unwrap().iter()
                .flat_map(|a| std::iter::repeat(a[0].as_str().unwrap().to_string()).take(a[1].as_u64().unwrap() as usize)).collect();
            pick(seed, "age", &pool).unwrap()
        })
    };
    let build = if any_in("muscular") { "muscular" } else if any_in("plump") { "plump" } else if any_in("gaunt") { "gaunt" } else { "" };
    let bt = if age == "child" { "child" } else if age == "teen" { "teen" }
        else if build == "muscular" && g == "m" && rating != "modest" { "muscular" } else if g == "f" { "female" } else { "male" };
    let mut ban = set(&v["rating_ban"][rating]);
    ban.extend(strs(&v["skip_items"]));
    // ---- words: equipment, the npc's own, the faction's, roles, world
    let (n, nc, loose, neg) = parse(d, &look);
    let (f, fc) = if faction_id.is_some() { let p = parse(d, faction_text); (p.0, p.1) } else { Default::default() };
    let (mut e, mut ec): (Named, HashMap<String, String>) = Default::default();
    let empty = BTreeMap::new();
    let eq = equip.unwrap_or(&empty);
    for (key, slots) in &d.equip { // STATE `equipped`: each item only dresses its own slots
        if let Some(t) = eq.get(key).filter(|t| !t.is_empty()) {
            let (pe, pec, _, _) = parse(d, std::slice::from_ref(t));
            for s in strs(slots) {
                if let Some(x) = pe.get(&s) { e.entry(s.clone()).or_insert_with(|| x.clone()); }
                if let Some(x) = pec.get(&s) { ec.entry(s.clone()).or_insert_with(|| x.clone()); }
            }
        }
    }
    let bare: HashSet<String> = v["equip_bare"].as_object().unwrap().iter() // given and all empty: nothing seeded there
        .filter(|(_, keys)| { let k = strs(keys); k.iter().any(|k| eq.contains_key(k)) && !k.iter().any(|k| eq.get(k).is_some_and(|t| !t.is_empty())) })
        .map(|(s, _)| s.clone()).collect();
    let off: HashSet<String> = neg.iter().filter_map(|t| d.noun.get(t).cloned().flatten()).collect(); // "no hat"
    let offi: HashSet<String> = neg.iter().flat_map(|t| d.wi.get(t).cloned().unwrap_or_default()).collect();
    let roles: Vec<&Value> = wt.iter().cloned().chain(wt.iter().filter_map(|w| w.strip_suffix('s').map(String::from)))
        .filter_map(|w| d.role.get(&w)).collect();
    let mut wtoks: HashSet<String> = world_text.iter().flat_map(|x| wr::toks(x)).collect();
    wtoks.extend(wr::toks(lens.unwrap_or("")));
    let era: String = roles.iter().find_map(|r| r.get("era").and_then(Value::as_str)).filter(|s| !s.is_empty()).map(String::from)
        .unwrap_or_else(|| if strs(&v["modern"]).iter().any(|w| wtoks.contains(w)) { "modern" } else { "period" }.into());
    let era = era.as_str();
    let s_ = &v["seed"];
    let gk: &'static str = if g == "f" { "f" } else { "m" };
    let mut cx = Ctx { d, seed, bt: bt.into(), gk, rating, ban, off, offi, n, f, e, bare, roles, parts: HashMap::new(),
                       why: HashMap::new(), done: HashSet::new(), moved: vec![] };
    let pct = |k: &str| s_["pct"][k][era].as_i64().unwrap_or(0);
    // ---- body + head
    match sp.get("body").filter(|b| truthy(b)).and_then(Value::as_str) {
        Some(b) => { cx.parts.insert("body".into(), b.into()); cx.why.insert("body".into(), "npc".into()); }
        None => { cx.parts.insert("body".into(), "body".into()); cx.why.insert("body".into(), "seed".into()); }
    }
    let want: Vec<String> = [(bt == "child").then(|| "child".to_string()), (age == "elder").then(|| format!("elder_{gk}")),
        (bt == "teen").then(|| format!("teen_{gk}")), (!build.is_empty()).then(|| format!("{build}_{gk}")), Some(gk.to_string())]
        .into_iter().flatten().collect();
    let head_in = |h: &Value| want.iter().filter_map(|k| h[k.as_str()].as_str()).find(|i| cx.ok(i)).map(String::from);
    if let Some(head) = head_in(&v["heads"][sp["head"].as_str().unwrap_or("")]).or_else(|| head_in(&v["heads"]["human"])) {
        cx.parts.insert("head".into(), head);
        cx.why.insert("head".into(), if sp_word.is_some() { "npc" } else { "seed" }.into());
    }
    for s in ["ears", "horns", "tail", "wings"] {
        if truthy(&sp[s]) { let c = cx.choose(&strs(&sp[s]), s); cx.put(s, c, "npc"); }
        else if let Some(Some(n)) = cx.n.get(s).cloned().filter(|n| n.as_ref().is_some_and(|v| !v.is_empty())) {
            let c = cx.choose(&n, s);   // body-mutations.md: a grown part the look words name (horns, wings, a lizard tail)
            cx.put(s, c, "npc");
        }
    }
    // ---- hair
    if sp.get("hair") != Some(&Value::Bool(false)) && !any_in("bald") {
        let hk = if bt == "child" { "child".to_string() } else if age == "elder" { format!("elder_{gk}") } else { gk.to_string() };
        cx.fill("hair", true, &strs(&s_["hair"][hk.as_str()]), 0, true);
    }
    if gk == "m" && bt != "child" { // facial hair: only when the person's own words ask for it
        for s in ["beard", "mustache"] {
            if matches!(cx.n.get(s), Some(Some(_))) || matches!(cx.e.get(s), Some(Some(_))) { cx.fill(s, false, &[], 0, true); }
        }
    }
    // ---- outfit
    let gpool = |table: &Value| -> Vec<String> {
        let t = if table.is_object() { table.get(era).unwrap_or(table) } else { table };
        if t.is_object() { strs(&t[gk]) } else { strs(t) }
    };
    if bt == "child" {
        cx.fill("torso", true, &strs(&s_["torso"]["child"]), 0, true);
        cx.fill("legs", true, &strs(&s_["legs"]["child"]), 0, true);
    } else {
        cx.fill("outer", false, &gpool(&s_["outer"]), pct("outer"), true);
        cx.fill("torso", true, &gpool(&s_["torso"]), 0, true);
        let must = cx.parts.get("torso").is_none_or(|t| lpc::part(t)["type"].as_str() != Some("dress"));
        cx.fill("legs", must, &gpool(&s_["legs"]), 0, true);
    }
    cx.fill("feet", bt != "child", &strs(&s_["feet"][era]), 0, true);
    cx.fill("belt", false, &strs(&s_["belt"]), pct("belt"), true);
    cx.fill("cape", false, &[], 0, true);
    cx.fill("neck", false, &[], 0, true);
    cx.fill("hat", false, &strs(&s_["hat"][era]), pct("hat"), true);
    cx.fill("back", false, &[], 0, false);
    cx.fill("shield", false, &[], 0, false);
    cx.fill("weapon", false, &[], 0, false);
    if age == "elder" && !cx.parts.contains_key("weapon") && !cx.bare.contains("weapon") && era == "period"
        && chance(seed, "cane", s_["pct"]["cane"].as_i64().unwrap_or(0)) && cx.ok("weapon_polearm_cane") {
        cx.put("weapon", Some("weapon_polearm_cane".into()), "seed");
    }
    // ---- colours: equipment > npc (bound, then loose) > faction livery > role > seed
    let colors = &v["colors"];
    let mut cw: HashMap<String, Value> = HashMap::new(); // slot -> {material: key}
    for src in [&ec, &nc] {
        for (s, c) in src { cw.entry(s.clone()).or_insert_with(|| colors[c.as_str()].clone()); }
    }
    for (s, frm) in &cx.moved {
        if let Some(x) = cw.get(frm).cloned() { cw.insert(s.clone(), x); }
    }
    let (hair_words, skin_words) = (strs(&v["hair_words"]), strs(&v["skin_words"]));
    for c in &loose {
        if hair_words.contains(c) {
            cw.entry("hair".into()).or_insert_with(|| colors[c.as_str()].clone());
        } else if skin_words.contains(c) {
            cw.entry("skin".into()).or_insert_with(|| colors[c.as_str()].clone());
        } else if let Some(s) = ["outer", "torso", "legs"].into_iter().find(|s| cx.parts.contains_key(*s) && !cw.contains_key(*s)) {
            cw.insert(s.into(), colors[c.as_str()].clone());
        }
    }
    if let Some(fid) = faction_id {
        let fs = wr::fnv1a32(&format!("{world_key}|{fid}"));
        let fw: Vec<&str> = faction_text.iter().map(String::as_str).collect();
        let mut ws = wr::words(&fw);
        if !fw.iter().any(|x| !x.is_empty()) { ws.extend(wr::words(&[fid])); }
        let r: Vec<String> = wr::colours(fs, &ws).iter().map(|h| ramp_of(d, h)).collect();
        for (s, c) in &fc { cw.entry(s.clone()).or_insert_with(|| colors[c.as_str()].clone()); }
        cw.entry(if cx.parts.contains_key("outer") { "outer" } else { "torso" }.into()).or_insert_with(|| json!({"cloth": r[0]}));
        cw.entry("legs".into()).or_insert_with(|| json!({"cloth": r[1]}));
        for s in ["cape", "hat", "belt", "neck"] { cw.entry(s.into()).or_insert_with(|| json!({"cloth": r[2]})); }
    }
    for r in &cx.roles {
        for (s, pool) in r.get("colors").and_then(Value::as_object).into_iter().flatten() {
            if !cw.contains_key(s) {
                let c = pick(seed, &format!("{s}#r"), &strs(pool));
                cw.insert(s.clone(), json!({"cloth": c.clone(), "metal": c}));
            }
        }
    }
    harmonise(d, &mut cw, &cx.parts, seed, any_in_harmony(v, &lw));
    let cwk =|s: &str, m: &str| cw.get(s).and_then(|x| x.get(m)).and_then(Value::as_str).filter(|x| !x.is_empty()).map(String::from);
    let skin = cwk("skin", "body").or_else(|| {
        let p = strs(&sp["skin"]);
        let p = if p.is_empty() { strs(&s_["skin"]) } else { p };
        pick(seed, "skin", &p)
    });
    let own_hair = ec.contains_key("hair") || nc.contains_key("hair") || loose.iter().any(|c| hair_words.contains(c));
    let hair = if age == "elder" && chance(seed, "grey", s_["pct"]["grey"].as_i64().unwrap_or(0)) && !own_hair {
        pick(seed, "hairc", &strs(&s_["hair_old"]))
    } else {
        cwk("hair", "hair").or_else(|| pick(seed, "hairc", &strs(&s_["hair_color"])))
    };
    let eye = cwk("eyes", "eye").or_else(|| pick(seed, "eye", &strs(&s_["eye"])));
    let top = &s_["top"][era];
    let seedc = |s: &str| -> Option<&Value> {
        Some(match s { "torso" | "outer" | "hat" => top, "cape" | "neck" => &s_["accent"], "legs" | "back" => &s_["bottom"],
                       "feet" | "belt" => &s_["shoe"], _ => return None })
    };
    let mut out = vec![];
    for s in strs(&v["order"]) {
        let Some(item) = cx.parts.get(&s) else { continue };
        if item.is_empty() { continue; }
        let p = lpc::part(item);
        let mut sel = Map::new();
        sel.insert("item".into(), json!(item));
        if truthy(&p["recolor"]) {
            let mat = p["recolor"][0]["material"].as_str().unwrap_or("");
            let own_hair = if s == "beard" || s == "mustache" { cwk(&s, "hair") } else { None }; // "a white beard"
            let mut want = own_hair.or_else(|| match mat { "body" => skin.clone(), "hair" => hair.clone(), "eye" => eye.clone(), _ => None })
                .or_else(|| cwk(&s, mat));
            if want.is_none() {
                want = match mat {
                    "cloth" => pick(seed, &format!("{s}#"), &strs(seedc(&s).unwrap_or(top))),
                    "metal" => pick(seed, &format!("{s}#"), &strs(&s_["metal"])),
                    "wood" => pick(seed, &format!("{s}#"), &strs(&s_["wood"])),
                    _ => None,
                };
            }
            if let Some(w) = want.filter(|w| lpc::ramp(mat, w).is_some()) { sel.insert("color".into(), json!(w)); }
            if s == "head" && p["recolor"].as_array().is_some_and(|a| a.len() > 1) { sel.insert("colors".into(), json!({"eyes": eye})); }
        } else if truthy(&p["variants"]) {
            let vs = strs(&p["variants"]);
            let has = |k: &Option<String>| k.as_ref().filter(|k| vs.contains(*k)).cloned();
            let (cl, me) = (cwk(&s, "cloth"), cwk(&s, "metal"));
            let alias = v["variant_alias"][cl.as_deref().unwrap_or("")].as_str().map(String::from);
            let cand = [cl, me, alias];
            let own = ec.contains_key(&s) || nc.contains_key(&s); // the person's own colour word beats a crown's own gold
            let pool: Vec<String> = { let sc = seedc(&s).map(strs).unwrap_or_default(); vs.iter().filter(|x| sc.contains(x)).cloned().collect() };
            let var = cand.iter().find_map(|k| has(k).filter(|_| own))
                .or_else(|| strs(&v["variant_first"][item.as_str()]).into_iter().find(|k| vs.contains(k)))
                .or_else(|| cand.iter().find_map(has))
                .or_else(|| pick(seed, &format!("{s}#v"), if pool.is_empty() { &vs } else { &pool }));
            sel.insert("variant".into(), json!(var));
        }
        out.push(Value::Object(sel));
    }
    let mut why = Map::new();
    for s in strs(&v["order"]) {
        if let Some(w) = cx.why.get(&s) { why.insert(s, json!(w)); }
    }
    let mut o =     json!({"lpc": true, "body_type": bt, "parts": out, "why": why, "g": g, "age": age,
           "species": sp_word.unwrap_or_else(|| "human".into()), "seed": seed,
           "engine": crate::art::engine::npc_tags(&look, seed, build)});
    if guess { o["g_guess"] = json!("name"); } // debug only: g came from the first name
    o
}

// ---------------------------------------------------------------- the band figure
pub type Rows = Vec<Vec<Px>>;

/// A 64x96 band figure: `stand` (feet on row 94), `down` (the bob pose), hi(d) = both at d x (Scale2x / Scale4x).
pub struct Fig {
    pub stand: Rows,
    pub down: Rows,
    pub spec: Value,
    /// the LPC row this figure stands in (walk, or the scene's slash / spellcast / sit ...)
    pub row: String,
    #[allow(dead_code)] // hi(): twin of python Fig.hi; since lpc-everywhere.md the HD band upscales the whole 1x band
    rgba: (lpc::Frame, lpc::Frame),
    #[allow(dead_code)]
    hi: Mutex<HashMap<usize, Arc<(Rows, Rows)>>>,
}

impl Fig {
    #[allow(dead_code)]
    pub fn hi(&self, d: usize) -> Arc<(Rows, Rows)> {
        let mut g = self.hi.lock().unwrap_or_else(|e| e.into_inner());
        g.entry(d).or_insert_with(|| {
            let up = |f: &lpc::Frame| rows(&pixelup::upscale(&f.chunks(lpc::FRAME).map(|r| r.to_vec()).collect::<Vec<_>>(), d), d);
            Arc::new((up(&self.rgba.0), up(&self.rgba.1)))
        }).clone()
    }
}

/// PAD*d transparent rows, then the frame cut to 96*d rows; a pixel is opaque when alpha >= 128.
fn rows(px: &[Vec<lpc::Px>], d: usize) -> Rows {
    let (pad, h) = (PAD * d, 96 * d);
    let w = px.first().map_or(0, |r| r.len());
    let mut out = vec![vec![None; w]; pad];
    out.extend(px.iter().take(h - pad).map(|r| r.iter().map(|c| (c[3] >= 128).then_some((c[0], c[1], c[2]))).collect()));
    out
}

/// What a figure is drawn from (its cache key): the LPC parts + the engine's own tags (python _drawn).
pub fn drawn(spec: &Value) -> Value {
    let mut m = Map::new();
    for k in ["body_type", "parts", "engine"] {
        if let Some(v) = spec.get(k).filter(|v| !v.is_null()) { m.insert(k.into(), v.clone()); }
    }
    Value::Object(m)
}

pub fn drawable(sp: &lpc::Spec, row: &str) -> bool {
    sp.parts.iter().all(|s| lpc::has_row(lpc::part(&s.item), row))
}

/// The band figure of a spec (walk frame 0 facing down, or the scene's combat / sit row). Cached.
pub fn figure(spec: &Value, row: &str, direction: &str) -> Arc<Fig> {
    static C: OnceLock<Mutex<HashMap<String, Arc<Fig>>>> = OnceLock::new();
    let sub = crate::art::lpc_words::drawn(spec);
    let key = format!("{sub}|{row}|{direction}");
    let c = C.get_or_init(Default::default);
    if let Some(f) = c.lock().unwrap_or_else(|e| e.into_inner()).get(&key) { return f.clone(); }
    let sp: lpc::Spec = serde_json::from_value(sub.clone()).unwrap_or(lpc::Spec { body_type: "male".into(), parts: vec![] });
    let row = if drawable(&sp, row) { row } else { "walk" };
    let stand = engine::frame(&sub, row, direction, 0);
    let down = if row == "walk" { // breathing: idle frame 1 when every part has an idle row
        if drawable(&sp, "idle") { engine::frame(&sub, "idle", direction, 1) } else { stand.clone() }
    } else if row == "combat_idle" { engine::frame(&sub, row, direction, 1) } else { stand.clone() };
    let grid = |f: &lpc::Frame| rows(&f.chunks(lpc::FRAME).map(|r| r.to_vec()).collect::<Vec<_>>(), 1);
    let fig = Arc::new(Fig { stand: grid(&stand), down: grid(&down), spec: sub, row: row.to_string(), rgba: (stand, down), hi: Default::default() });
    let mut g = c.lock().unwrap_or_else(|e| e.into_inner());
    if g.len() >= 128 { g.clear(); }
    g.insert(key, fig.clone());
    fig
}

/// Frames per LPC row (the universal sheet); the scene view acts a figure's row out (lpc-ui.md §5).
pub fn row_frames(row: &str) -> usize {
    match row {
        "spellcast" => 7, "thrust" => 8, "walk" => 9, "slash" => 6, "shoot" => 13, "hurt" => 6, "climb" => 6, "idle" => 2,
        "jump" => 5, "sit" => 3, "emote" => 3, "run" => 8, "combat_idle" => 2, "backslash" => 13, "halfslash" => 6, _ => 1,
    }
}

/// Every frame of the figure's own row, facing down, as 64x96 rows (twin of python lpc_words.action). Cached.
pub fn action(fig: &Fig) -> Arc<Vec<Rows>> {
    static C: OnceLock<Mutex<HashMap<String, Arc<Vec<Rows>>>>> = OnceLock::new();
    let key = format!("{}|{}", fig.spec, fig.row);
    let c = C.get_or_init(Default::default);
    if let Some(f) = c.lock().unwrap_or_else(|e| e.into_inner()).get(&key) { return f.clone(); }
    let out = Arc::new((0..row_frames(&fig.row)).map(|col| {
        let f = engine::frame(&fig.spec, &fig.row, "down", col);
        rows(&f.chunks(lpc::FRAME).map(|r| r.to_vec()).collect::<Vec<_>>(), 1)
    }).collect::<Vec<_>>());
    let mut g = c.lock().unwrap_or_else(|e| e.into_inner());
    if g.len() >= 64 { g.clear(); }
    g.insert(key, out.clone());
    out
}

// ---------------------------------------------------------------- the worlds' own heroes (lpc-everywhere.md)

/// {world: {"spec": LPC spec, "place"?: shipped LPC place}} — the title heroes, also the band's stand-in hero.
/// python/rpgtui/data/lpc_heroes.json (embedded), twin of python lpc_words.heroes.
pub fn heroes() -> &'static Map<String, Value> {
    static H: OnceLock<Map<String, Value>> = OnceLock::new();
    H.get_or_init(|| {
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/lpc_heroes.json")).unwrap_or_default();
        v["worlds"].as_object().cloned().unwrap_or_default()
    })
}

/// A world hero's spec as lpc::Spec (None for an unknown world).
/// The world hero's spec as JSON (what engine::frame takes).
pub fn hero_spec_value(world: &str) -> Option<Value> {
    heroes().get(world).map(|w| w["spec"].clone())
}

pub fn hero_spec(world: &str) -> Option<lpc::Spec> {
    serde_json::from_value(heroes().get(world)?["spec"].clone()).ok()
}

/// The world's LPC hero as a 64x96 band figure; None without assets/lpc or for an unknown world.
pub fn world_hero(world: Option<&str>, row: &str) -> Option<Arc<Fig>> {
    let w = heroes().get(world.unwrap_or(""))?;
    lpc::available().then(|| figure(&w["spec"], row, "down"))
}

// ---------------------------------------------------------------- every genre lens's hero (genre-hero-reps.md)

/// {lens: {"accent", "spec" | "world", "words"?}} — python/rpgtui/data/lpc_lens_heroes.json (embedded), twin of
/// python lpc_words.lens_heroes: one LPC hero per genre lens (New Game YOUR HERO panel).
pub fn lens_heroes() -> &'static Map<String, Value> {
    static H: OnceLock<Map<String, Value>> = OnceLock::new();
    H.get_or_init(|| {
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/lpc_lens_heroes.json")).unwrap_or_default();
        v["lenses"].as_object().cloned().unwrap_or_default()
    })
}

/// (spec, accent) of a lens (a `world` lens borrows that title world's hero); None for an unknown lens.
pub fn lens_hero(lens: &str) -> Option<(Value, crate::ui::pixfont::Rgb)> {
    let e = lens_heroes().get(lens)?;
    let sp = match e["world"].as_str() { Some(w) => heroes().get(w)?["spec"].clone(), None => e["spec"].clone() };
    let [r, g, b] = lpc::rgb(e["accent"].as_str().unwrap_or("#ffb347"));
    Some((sp, (r, g, b)))
}

fn norm(s: &str) -> String {
    let t: String = s.to_lowercase().chars().map(|c| if c.is_ascii_lowercase() || c.is_ascii_digit() { c } else { ' ' }).collect();
    format!(" {} ", t.split_whitespace().collect::<Vec<_>>().join(" "))
}

/// The genre lens a typed genre names: its slug (dashes = spaces) or one of its `words`, as whole words; the longest
/// phrase wins, ties -> the first lens by name (twin of python lpc_words.lens_of). None when nothing matches.
pub fn lens_of(text: &str) -> Option<String> {
    let t = norm(text);
    let (mut best, mut n) = (None, 0);
    let mut keys: Vec<&String> = lens_heroes().keys().collect();
    keys.sort();
    for k in keys {
        let words = strs(&lens_heroes()[k]["words"]);
        for ph in std::iter::once(k.replace('-', " ")).chain(words) {
            let p = norm(&ph);
            if p.len() > n && t.contains(&p) { best = Some(k.clone()); n = p.len(); }
        }
    }
    best
}

/// Strict catalogue check of a hand-authored spec (twin of python lpc_words.problems): every item exists and fits the
/// body type, a recolour part's colour resolves, a variant part's variant is listed, every part paints a walk sheet.
pub fn problems(sp: &Value) -> Vec<String> {
    let mut out = vec![];
    let bt = sp["body_type"].as_str().unwrap_or("male");
    let parts = sp["parts"].as_array().cloned().unwrap_or_default();
    for s in &parts {
        let item = s["item"].as_str().unwrap_or("");
        let p = lpc::part(item);
        if p.is_null() { out.push(format!("{item}: no such item")); continue; }
        let broken = p["broken"].as_array().is_some_and(|b| b.iter().any(|x| x == bt));
        if p["layers"][0]["paths"].get(bt).is_none() || broken { out.push(format!("{item}: no {bt} body")); }
        if p["recolor"].as_array().is_some_and(|r| !r.is_empty()) {
            match s["color"].as_str() {
                Some(c) if s.get("variant").is_none() => {
                    if lpc::ramp(p["recolor"][0]["material"].as_str().unwrap_or(""), c).is_none() { out.push(format!("{item}: no colour {c}")); }
                }
                _ => out.push(format!("{item}: a recolour part takes a color")),
            }
        } else if !p["variants"].as_array().is_some_and(|v| v.iter().any(|x| Some(x) == s.get("variant"))) {
            out.push(format!("{item}: no variant {}", s["variant"]));
        }
    }
    if !out.is_empty() { return out; }
    let rels = |ps: Vec<Value>| -> HashSet<String> {
        let spec: lpc::Spec = serde_json::from_value(json!({"body_type": bt, "parts": ps})).unwrap();
        lpc::layers(&spec, "walk").into_iter().map(|l| l.1).collect()
    };
    for (i, s) in parts.iter().enumerate() {
        let ctx: Vec<Value> = parts.iter().take(2).enumerate().filter(|(j, _)| *j != i).map(|(_, q)| q.clone()).collect();
        let mut with = ctx.clone();
        with.push(s.clone());
        let new = &rels(with) - &rels(ctx);
        if !new.iter().any(|r| lpc::art_dir().join("spritesheets").join(r).is_file()) {
            out.push(format!("{}: draws nothing standing", s["item"]));
        }
    }
    out
}

/// The LPC credits of these characters: [(authors, licences, file)], unique by file, in first-use order.
pub fn credit_lines(specs: &[Value]) -> Vec<(String, String, String)> {
    let (mut seen, mut out) = (HashSet::new(), vec![]);
    let join = |v: &Value| strs(v).join(", ");
    for sp in specs {
        let Ok(sp) = serde_json::from_value::<lpc::Spec>(sp.clone()) else { continue };
        for c in lpc::credits(&sp) {
            let file = c["file"].as_str().unwrap_or("").to_string();
            if seen.insert(file.clone()) { out.push((join(&c["authors"]), join(&c["licenses"]), file)); }
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    fn lines(v: &Value) -> Vec<String> {
        match v { Value::Null => vec![], Value::String(s) => vec![s.clone()], _ => strs(v) }
    }

    #[test]
    fn lpc_words_vectors_match_python() {
        if !lpc::available() { eprintln!("lpc_words: assets/lpc not installed — skipped"); return; }
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/lpc_words_vectors.json")).unwrap();
        let cases = v["cases"].as_array().unwrap();
        assert!(cases.len() >= 20);
        let mut bad = vec![];
        for c in cases {
            let i = &c["in"];
            let eq: Option<BTreeMap<String, String>> = i["equip"].as_object()
                .map(|o| o.iter().map(|(k, x)| (k.clone(), x.as_str().unwrap_or("").to_string())).collect());
            let got = spec(i["world_key"].as_str().unwrap(), i["npc_id"].as_str().unwrap(), &lines(&i["npc_text"]),
                           i["faction_id"].as_str(), &lines(&i["faction_text"]), &lines(&i["world_text"]), i["lens"].as_str(),
                           eq.as_ref(), i["rating"].as_str().unwrap_or("teen")).unwrap();
            if *got != c["out"] { bad.push(format!("{}\n got  {}\n want {}", c["note"], got, c["out"])); }
            if got["lpc"] == json!(true) {
                let bt = got["body_type"].as_str().unwrap();
                for s in got["parts"].as_array().unwrap() {
                    let p = lpc::part(s["item"].as_str().unwrap());
                    assert!(p["layers"][0]["paths"].get(bt).is_some(), "{s}");
                }
            }
        }
        assert!(bad.is_empty(), "{}", bad.join("\n"));
    }

    #[test]
    fn lens_heroes_valid() {
        // genre-hero-reps.md: every lens file has a hero, every authored hero is clean, typed genres resolve
        let dir = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../skills/rpg-engine/references/genre-lenses");
        let mut lenses: Vec<String> = std::fs::read_dir(&dir).unwrap().filter_map(|e| e.ok()).map(|e| e.path())
            .filter(|p| p.extension().is_some_and(|x| x == "md")).map(|p| p.file_stem().unwrap().to_string_lossy().into_owned())
            .filter(|s| s != "README").collect();
        lenses.sort();
        let mut keys: Vec<String> = lens_heroes().keys().cloned().collect();
        keys.sort();
        assert_eq!(keys, lenses);
        for (k, e) in lens_heroes() {
            let a = e["accent"].as_str().unwrap();
            assert!(a.starts_with('#') && a.len() == 7 && strs(&e["words"]).iter().all(|w| w.len() > 2), "{k}");
            assert!(e.get("spec").is_some() != e.get("world").is_some(), "{k}");
            let (sp, _) = lens_hero(k).expect(k);
            if lpc::available() && e.get("spec").is_some() { assert!(problems(&sp).is_empty(), "{k}: {:?}", problems(&sp)); }
        }
        // parity: the same cases as python lpc_words.LENS_CASES
        for (text, want) in [("Space Opera", Some("space-opera")), ("steampunk heist", Some("steampunk")), ("a cozy village", Some("cozy")),
            ("murder mystery", Some("mystery")), ("sci-fi colony", Some("science-fiction")), ("wild west", Some("western")),
            ("Educational (kids)", Some("educational")), ("post-apocalyptic wasteland", Some("post-apocalyptic")),
            ("gothic horror", Some("gothic")), ("star wars", Some("space-opera")), ("the villainess route", Some("villainess")),
            ("heist", Some("crime-heist")), ("a quiet sea", None), ("", None)] {
            assert_eq!(lens_of(text).as_deref(), want, "{text}");
        }
        assert_eq!(lens_hero("horror").unwrap().0, heroes()["horror"]["spec"]);
    }

    #[test]
    fn lpc_words_self_check() {
        if !lpc::available() { return; }
        let t = |s: &str| vec![s.to_string()];
        let a = spec("w", "npc:x", &t("a tall woman in a red cloak"), None, &[], &[], None, None, "teen").unwrap();
        assert!(Arc::ptr_eq(&a, &spec("w", "npc:x", &t("a tall woman in a red cloak"), None, &[], &[], None, None, "teen").unwrap()));
        assert_eq!(a["body_type"], "female");
        let f = figure(&a, "walk", "down");
        assert!(Arc::ptr_eq(&f, &figure(&a, "walk", "down")));
        assert!(f.stand.len() == 96 && f.stand[0].len() == 64 && f.stand[94].iter().any(|p| p.is_some()) && f.stand[95].iter().all(|p| p.is_none()));
        let h = f.hi(2);
        assert!(h.0.len() == 192 && h.0[0].len() == 128);
        assert_eq!(spec("w", "npc:d", &t("a green dragon"), None, &[], &[], None, None, "teen").unwrap()["lpc"], false);
        assert_eq!((scene_row("A duel breaks out"), scene_row("sitting by the fire"), scene_row("")), ("combat_idle", "sit", "walk"));
        let m = spec("w", "npc:m", &t("a woman in a slit skirt"), None, &[], &[], None, None, "modest").unwrap();
        assert!(!m["parts"].as_array().unwrap().iter().any(|s| s["item"] == "legs_skirts_slit"));
        assert_eq!(age_search("tall, 34, scarred"), Some(34));
        assert_eq!(age_search("aged 7"), Some(7));
        assert_eq!(age_search("born 1234, x"), None);
        assert!(!credit_lines(&[(*a).clone()]).is_empty());
    }
}
