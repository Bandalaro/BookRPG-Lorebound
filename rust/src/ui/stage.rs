//! Theatre stage band over STORY (game-ui-v2 stage 4 + §4.x) — twin of python/rpgtui/ui/stage.py.
//! Numbers are §4.y of docs/features/game-ui-v2.md. backdrop_for() picks a location backdrop
//! (STATE `backdrop` -> keyword table -> world background); Stage paints W cols x R rows: the
//! backdrop at native 1:1 with a time-of-day shift, the hero + up to 2 NPCs with name tags on the
//! rail row, weather, velvet curtains and a gold rail.
//! §4.z: when STATE `position` resolves to a place in index.db the backdrop is composed by roomkit
//! from the place's own words, and the hero and every present NPC are npckit figures - one parts
//! kit, one size (resolve(), once per HUD refresh; figures and backdrop frames are composed once
//! and kept, never per render). Until that lands: the world's LPC hero stands in.
//! The band is the scene view's camera framed so every figure shows whole, head to feet (sceneview::compose_fit:
//! 1 art px per half-block px on 28 rows, every 2nd / 3rd px picked on 14 / 10, never averaged; test-issues
//! round 1); a shipped LPC place when one fits.
use crate::art::artbin::{art, Packed};
use crate::memory::ftsindex;
use crate::ui::hud::{fnv1a32, name_colour, strip_tags, Hud, WORLDS};
use crate::art::pixel_scene::{render_grid, Background, Px};
use crate::{art::npckit, art::roomkit, ui::sceneview};
use ratatui::prelude::*;
use std::collections::HashMap;
use std::path::Path;
use std::sync::{Arc, Mutex};

type Rgb = (u8, u8, u8);

/// The 24 location backdrops (pixel-bg/1, 96x48, `floor_y`), baked into the exe.
pub const BACKDROPS: [(&str, Packed); 24] = [
    ("alley", art!("backgrounds/stage/alley")),
    ("apartment", art!("backgrounds/stage/apartment")),
    ("castle_hall", art!("backgrounds/stage/castle_hall")),
    ("cave", art!("backgrounds/stage/cave")),
    ("city_street", art!("backgrounds/stage/city_street")),
    ("desert", art!("backgrounds/stage/desert")),
    ("docks", art!("backgrounds/stage/docks")),
    ("forest", art!("backgrounds/stage/forest")),
    ("hospital", art!("backgrounds/stage/hospital")),
    ("library", art!("backgrounds/stage/library")),
    ("mountain_pass", art!("backgrounds/stage/mountain_pass")),
    ("nightclub", art!("backgrounds/stage/nightclub")),
    ("office", art!("backgrounds/stage/office")),
    ("police_station", art!("backgrounds/stage/police_station")),
    ("rooftop", art!("backgrounds/stage/rooftop")),
    ("sect_courtyard", art!("backgrounds/stage/sect_courtyard")),
    ("ship_deck", art!("backgrounds/stage/ship_deck")),
    ("snowfield", art!("backgrounds/stage/snowfield")),
    ("tavern", art!("backgrounds/stage/tavern")),
    ("temple", art!("backgrounds/stage/temple")),
    ("throne_room", art!("backgrounds/stage/throne_room")),
    ("train_station", art!("backgrounds/stage/train_station")),
    ("village", art!("backgrounds/stage/village")),
    ("watchtower", art!("backgrounds/stage/watchtower")),
];

pub const MIN_H: u16 = 34; // auto band: 10 rows when H >= 34
pub const TALL_H: u16 = 36; // 14 rows when H >= 36
pub const FULL_H: u16 = 58; // 28 rows when H >= 58
// whole figures (test-issues round 1): 1 art px per band px at 28 rows, every 2nd px at 14, every 3rd at 10
// (sceneview::zoom; picked, never averaged)
const TALL_ROWS: u16 = 14;
const SHORT_ROWS: u16 = 10;
const FULL_ROWS: u16 = 28;
/// band px below the feet (was 2: with FIG_H 55 the zooms stay 1 / 2 / 3; owner OK 2026-12-01)
pub const BAND_MARGIN: i64 = 1;
const CAST_MAX: usize = 3; // hero + 2 (the rest stay in the HUD list)
/// backdrop id -> shipped LPC place (assets/lpc/places)
const LPC_PLACE: [(&str, &str); 6] = [("castle_hall", "castle_hall"), ("throne_room", "castle_hall"), ("tavern", "tavern"),
    ("forest", "forest"), ("village", "village"), ("cave", "dungeon")];
const LPC_INDOOR: [&str; 3] = ["castle_hall", "tavern", "dungeon"];
const LIGHT_MAX: usize = 64; // night, per band px: a warm bright blob of 2..64 px is a light ...
const HALO: i32 = 3; // ... and it warms the px within 3 of it (lights() scales both to the art: 384x192 = 16x the area, 4x the reach)
const EXT_FEET: i32 = 144; // kit exterior: the art row the cast stands on (384x192 kit: shows rows 52..155)
const NIGHT_HALO: (f64, Rgb, f64) = (1.0, (255, 160, 80), 0.14);
const NIGHT_IN: (f64, Rgb, f64) = (0.76, (255, 150, 70), 0.15); // night indoors is lamp light, not moonlight
/// The hand-made backdrops that are rooms (a kit backdrop knows itself).
const INDOOR: [&str; 11] = ["apartment", "castle_hall", "cave", "hospital", "library", "nightclub", "office", "police_station", "tavern", "temple", "throne_room"];
/// round(1000 sin(2 pi i / 64)): weather reads this table, never libm, so both apps give the same pixels.
const SIN64: [i64; 64] = [0, 98, 195, 290, 383, 471, 556, 634, 707, 773, 831, 882, 924, 957, 981, 995,
    1000, 995, 981, 957, 924, 882, 831, 773, 707, 634, 556, 471, 383, 290, 195, 98,
    0, -98, -195, -290, -383, -471, -556, -634, -707, -773, -831, -882, -924, -957, -981, -995,
    -1000, -995, -981, -957, -924, -882, -831, -773, -707, -634, -556, -471, -383, -290, -195, -98];
fn sin64(i: i64) -> i64 { SIN64[i.rem_euclid(64) as usize] }
const INK: Color = Color::Rgb(0x0b, 0x0d, 0x1c);
const CURTAIN: [Rgb; 3] = [(0x5a, 0x0f, 0x1a), (0x7a, 0x14, 0x24), (0x8e, 0x1a, 0x2c)];
const RAIL: Rgb = (0xc9, 0xa2, 0x27);
pub const STRIP_BG: Color = Color::Rgb(0x1a, 0x14, 0x26);
pub const STRIP_FG: Color = Color::Rgb(0xc9, 0xbf, 0xda);

/// First id whose words occur wins; each word matches whole, optionally + s/es.
const KEYWORDS: [(&str, &str); 24] = [
    ("throne_room", "throne|throne room|audience chamber"),
    ("watchtower", "watchtower|tower|battlement|rampart|lookout|parapet"),
    ("sect_courtyard", "sect|courtyard|dojo|monastery|pavilion|training ground"),
    ("temple", "temple|shrine|church|cathedral|chapel|sanctum|altar|abbey"),
    ("castle_hall", "castle|keep|palace|fortress|citadel|great hall|hall|court|manor"),
    ("nightclub", "nightclub|night club|club|disco|rave|dance floor|casino"),
    ("tavern", "inn|tavern|bar|pub|saloon|alehouse|taproom|canteen|teahouse"),
    ("ship_deck", "ship|deck|aboard|boat|galleon|vessel|ferry"),
    ("docks", "dock|pier|harbor|harbour|port|wharf|quay|marina|jetty|warehouse"),
    ("police_station", "police|precinct|interrogation|jail|lockup|holding cell|sheriff|cell block"),
    ("train_station", "train|station|platform|railway|subway|metro"),
    ("hospital", "hospital|clinic|infirmary|ward|medical|morgue|surgery"),
    ("library", "library|archive|bookshop|bookstore|scriptorium|study"),
    ("office", "office|bureau|headquarters|agency|boardroom|registry|annex"),
    ("apartment", "apartment|flat|bedroom|home|house|loft|condo|dorm|safehouse"),
    ("rooftop", "roof|rooftop|skyline"),
    ("alley", "alley|alleyway|backstreet|slum|gutter|sewer"),
    ("village", "village|hamlet|town|farm|cottage|mill|settlement"),
    ("city_street", "street|road|avenue|boulevard|plaza|square|market|downtown|city|intersection"),
    ("forest", "forest|wood|woods|grove|jungle|glade|thicket|bamboo"),
    ("mountain_pass", "mountain|pass|cliff|peak|ridge|canyon|valley|gorge|summit"),
    ("desert", "desert|dune|sand|wasteland|badlands|oasis"),
    ("snowfield", "snowfield|tundra|glacier|ice field|arctic"),
    ("cave", "cave|cavern|grotto|mine|tunnel|dungeon|crypt|catacomb|lair"),
];

/// Whole-word form: tags stripped, lower, split on non-word chars, padded with spaces, so
/// `" key "` substring tests are `\bkey\b` (multi-word keys included).
fn words(text: &str) -> String {
    let t = strip_tags(text).to_lowercase();
    let toks: Vec<&str> = t.split(|c: char| !c.is_alphanumeric()).filter(|w| !w.is_empty()).collect();
    format!(" {} ", toks.join(" "))
}
fn has_word(w: &str, keys: &str, suffixes: &[&str]) -> bool {
    keys.split('|').any(|k| suffixes.iter().any(|s| w.contains(&format!(" {k}{s} "))))
}

pub fn keyword_backdrop(text: &str) -> Option<&'static str> {
    let w = words(text);
    KEYWORDS.iter().find(|(_, keys)| has_word(&w, keys, &["", "s", "es"])).map(|(id, _)| *id)
}

/// STATE backdrop if it is a known id, else the keyword table on backdrop / position / scene.
pub fn backdrop_for(h: &Hud) -> Option<&'static str> {
    let b = strip_tags(&h.backdrop).to_lowercase();
    if let Some((id, _)) = BACKDROPS.iter().find(|(id, _)| *id == b) {
        return Some(id);
    }
    keyword_backdrop(&b).or_else(|| keyword_backdrop(&h.position)).or_else(|| keyword_backdrop(&h.scene))
}

pub fn weather(h: &Hud) -> Option<&'static str> {
    let w = words(&format!("{} {} {}", h.scene, h.position, h.world_date));
    [("storm", "storm|storms|stormy"), ("rain", "rain|rains|rainy|raining|rainfall|downpour"),
     ("snow", "snow|snows|snowy|snowing|snowfall"), ("embers", "ash|ashes|ember|embers|fire|fires"),
     ("fog", "fog|foggy|mist|mists|misty")]
        .into_iter().find(|(_, k)| has_word(&w, k, &[""])).map(|(n, _)| n)
}

/// world_date -> dawn / day / dusk / night: the first H:MM (+ am/pm) wins, else whole words.
pub fn time_of_day(world_date: &str) -> Option<&'static str> {
    let t = strip_tags(world_date).to_lowercase();
    let b = t.as_bytes();
    let mut i = 0;
    while i < b.len() {
        // \b(\d{1,2}):(\d{2})
        if b[i].is_ascii_digit() && (i == 0 || !(b[i - 1].is_ascii_alphanumeric() || b[i - 1] == b'_')) {
            let n = b[i..].iter().take_while(|c| c.is_ascii_digit()).count();
            let j = i + n;
            if n <= 2 && j + 2 < b.len() + 0 && b[j] == b':' && b.get(j + 1).map_or(false, u8::is_ascii_digit) && b.get(j + 2).map_or(false, u8::is_ascii_digit) {
                let hr: u32 = t[i..j].parse().unwrap_or(99);
                if hr < 24 {
                    let rest = t[j + 3..].trim_start();
                    let ap = ["am", "pm", "a.m.", "p.m."].iter().find(|s| rest.starts_with(*s));
                    let hr = match ap { Some(s) => hr % 12 + if s.starts_with('p') { 12 } else { 0 }, None => hr };
                    return Some(match hr { 5..=6 => "dawn", 7..=16 => "day", 17..=19 => "dusk", _ => "night" });
                }
                // python: an hour >= 24 falls through to the words (first regex match only)
                break;
            }
            i = j;
            continue;
        }
        i += 1;
    }
    let w = words(&t);
    [("night", "night|midnight|nighttime"), ("dusk", "dusk|sunset|twilight|evening|nightfall"),
     ("dawn", "dawn|sunrise|daybreak"), ("day", "day|morning|noon|midday|afternoon")]
        .into_iter().find(|(_, k)| has_word(&w, k, &[""])).map(|(n, _)| n)
}

/// Band rows for terminal height h: auto 28 (h >= 58) / 14 (h >= 36) / 10 (h >= 34) / 0; F2 on below 34 -> 10;
/// off -> 0.
pub fn rows_for(h: u16, force: Option<bool>) -> u16 {
    let auto = if h >= FULL_H { FULL_ROWS } else if h >= TALL_H { TALL_ROWS } else if h >= MIN_H { SHORT_ROWS } else { 0 };
    match force { Some(false) => 0, Some(true) => if auto == 0 { SHORT_ROWS } else { auto }, None => auto }
}

/// Art px per band px for a band of `rows` text rows: whole figures, head to feet (sceneview::zoom).
pub fn zoom(rows: i32) -> i64 { sceneview::zoom(2 * rows as i64, BAND_MARGIN) }

// Rounding is ties-to-even everywhere in this file, like Python round() in stage.py (the reference).
fn lerp(a: Rgb, b: Rgb, t: f64) -> Rgb {
    let m = |x: u8, y: u8| (x as f64 + (y as f64 - x as f64) * t).round_ties_even() as u8;
    (m(a.0, b.0), m(a.1, b.1), m(a.2, b.2))
}

/// A cast figure: `px` = the kit (or imported) figure, 96 rows of 64 px (None = clear), the kit's own outline
/// included — what the half-block band draws; `lpc` = the LPC figure the HD band draws instead (lpc-art.md:
/// half-blocks never show a shrunk LPC frame).
pub struct Fig {
    pub px: Vec<Vec<Px>>,
    pub lpc: Option<Arc<crate::art::lpc_words::Fig>>,
}
impl std::ops::Deref for Fig {
    type Target = Vec<Vec<Px>>;
    fn deref(&self) -> &Vec<Vec<Px>> { &self.px }
}
impl From<Vec<Vec<Px>>> for Fig {
    fn from(px: Vec<Vec<Px>>) -> Self { Fig { px, lpc: None } }
}

/// §4.z: the 8 plan inputs of a place's backdrop (its identity). Words are raw `looks.text` lines.
#[derive(Clone, PartialEq, Debug, Default)]
pub struct PlaceIn {
    pub world_key: String,
    pub pid: String,
    pub kind: Option<String>,
    pub place_words: Vec<String>,
    pub world_words: Vec<String>,
    pub faction_id: Option<String>,
    pub faction_words: Vec<String>,
}

/// One compose per distinct figure input, for the session (shared with the resolver thread).
pub type FigCache = Mutex<HashMap<String, Arc<Fig>>>;

/// What resolve() found: the place (None = unresolved -> §4.x fallbacks), one figure per `present`
/// entry (max 4), and the hero's (from CHARACTER.md's look). `hero` None = nothing resolved.
#[derive(Default, Clone)]
pub struct Resolved {
    pub place: Option<PlaceIn>,
    pub figs: Vec<Arc<Fig>>,
    pub hero: Option<Arc<Fig>>,
}

fn refs(v: &[String]) -> Vec<&str> { v.iter().map(String::as_str).collect() }

/// `looks.text` -> the list of strings the kits read (a phrase never spans two).
fn lines(text: &str) -> Vec<String> {
    if text.is_empty() { vec![] } else { text.split('\n').map(String::from).collect() }
}

/// One compose per distinct input, kept for the session.
/// lens = CAMPAIGN.md `genre_lens` (every figure); equip = the hero's STATE.md `equipped` row (None for NPCs).
#[allow(clippy::too_many_arguments)]
pub fn figure(cache: &FigCache, world_key: &str, id: &str, npc_words: &[String], faction_id: Option<&str>,
              faction_words: &[String], world_words: &[String], lens: Option<&str>, equip: Option<&npckit::Equip>) -> Arc<Fig> {
    let key = format!("{world_key}|{id}|{npc_words:?}{faction_id:?}{faction_words:?}{world_words:?}{lens:?}{equip:?}");
    let mut cache = cache.lock().unwrap_or_else(|e| e.into_inner());
    if let Some(f) = cache.get(&key) { return f.clone(); }
    // ponytail: the cache is dropped whole at 256 figures (python keeps an LRU); same pixels either way
    if cache.len() >= 256 { cache.clear(); }
    let k = npckit::kit();
    let fig = Arc::new(Fig::from(k.compose(&k.npc_spec(world_key, id, &refs(npc_words), faction_id, &refs(faction_words), &refs(world_words), &[], lens, equip))));
    cache.insert(key, fig.clone());
    fig
}

/// lpc-look.md: what layers over a character's words: the hero's equipped gear (lpc_look::gear_of) and the LOOK.md
/// rows of that character (hero / npc:<id>).
#[derive(Default, Debug)]
pub struct LookIn<'a> {
    pub gear: &'a [serde_json::Value],
    pub rows: Option<&'a crate::art::lpc_look::Rows>,
}

/// lpc-look.md: a character's LPC spec, layered player rows (LOOK.md) > equipped gear (the hero) > words >
/// harmonised fill. None when LPC is not installed or cannot draw the species.
#[allow(clippy::too_many_arguments)]
pub fn look_spec(world_key: &str, id: &str, npc_words: &[String], faction_id: Option<&str>, faction_words: &[String],
                 world_words: &[String], lens: Option<&str>, equip: Option<&npckit::Equip>, rating: &str, look: &LookIn) -> Option<serde_json::Value> {
    let sp = crate::art::lpc_words::spec(world_key, id, npc_words, faction_id, faction_words, world_words, lens, equip, rating)
        .filter(|sp| sp["lpc"] == true)?;
    Some(if crate::art::lpc_look::who_key(id) == "hero" { crate::art::lpc_look::dress(&sp, look.gear, look.rows, rating) } else { crate::art::lpc_look::apply(&sp, look.rows) })
}

/// lpc-art.md: the kit figure + an LPC figure (walk frame 0 facing down, or the scene's combat / sit row) when
/// assets/lpc is installed and LPC can draw this species; else just the kit figure. rating = validate::rating_art.
#[allow(clippy::too_many_arguments)]
pub fn cast_figure(cache: &FigCache, world_key: &str, id: &str, npc_words: &[String], faction_id: Option<&str>,
                   faction_words: &[String], world_words: &[String], lens: Option<&str>, equip: Option<&npckit::Equip>,
                   rating: &str, row: &str, look: &LookIn) -> Arc<Fig> {
    let kit = figure(cache, world_key, id, npc_words, faction_id, faction_words, world_words, lens, equip);
    let Some(sp) = look_spec(world_key, id, npc_words, faction_id, faction_words, world_words, lens, equip, rating, look) else { return kit };
    let key = format!("lpc|{rating}|{row}|{world_key}|{id}|{npc_words:?}{faction_id:?}{faction_words:?}{world_words:?}{lens:?}{equip:?}{look:?}");
    let mut c = cache.lock().unwrap_or_else(|e| e.into_inner());
    if let Some(f) = c.get(&key) { return f.clone(); }
    let fig = Arc::new(Fig { px: kit.px.clone(), lpc: Some(crate::art::lpc_words::figure(&sp, row, "down")) });
    c.insert(key, fig.clone());
    fig
}

/// §4.z: a `present` entry's first segment -> an npc id: a looks row, an alias, else lpc_look::npc_key (python stage.npc_id).
pub fn npc_id(seg: &str, look: impl Fn(&str) -> bool, names: &[(String, String)]) -> String {
    if seg.contains(':') && look(seg) { return seg.to_string(); }
    let n = format!("npc:{seg}");
    if !seg.contains(' ') && look(&n) { return n; }
    let low = seg.to_lowercase();
    let ws: Vec<&str> = low.split_whitespace().collect();
    for n in (1..=ws.len()).rev() { // the longest leading run of words that is an alias of an npc
        let key = ws[..n].join(" ");
        if let Some((_, id)) = names.iter().find(|(a, id)| *a == key && id.starts_with("npc:")) { return id.clone(); }
    }
    crate::art::lpc_look::npc_key(seg)
}

/// An entity's looks row; the hero's with the mutations' look words (python stage._ctx "look"; body-mutations.md).
fn look_of(dir: &Path, id: &str) -> Option<crate::memory::ftsindex::looks::Look> {
    let r = ftsindex::look_for(dir, id).ok().flatten();
    if id == "@protagonist" { crate::art::lpc_look::hero_row(dir, r) } else { r }
}

/// §4.z, once per HUD refresh: index.db -> the current place and the cast's figures. No DB = nothing
/// resolved (the caller falls back to STATE `backdrop` / keywords / world, NPCs stay silhouettes).
/// Syncing the index takes seconds on a big save, so the app calls this off the UI thread.
pub fn resolve(dir: &Path, h: &Hud, world: Option<&str>, cache: &FigCache) -> Resolved {
    static ONE: Mutex<()> = Mutex::new(()); // one index sync at a time
    let _one = ONE.lock().unwrap_or_else(|e| e.into_inner());
    let Some(c) = ctx(dir) else { return Resolved::default() };
    let Ctx { world_key, world_words, lens, eq, rating, looks } = c;
    let look = |id: &str| if id.is_empty() { None } else { look_of(dir, id) };
    let text_of = |id: Option<&str>| id.and_then(look).map_or(vec![], |r| lines(&r.text));
    let pid = ftsindex::place_for_position(dir, &h.position_raw).ok().flatten();
    let place = pid.and_then(|pid| {
        let row = look(&pid)?;
        let mut place_words = vec![row.label.clone().unwrap_or_default()];
        place_words.extend(lines(&row.text));
        Some(PlaceIn {
            world_key: world_key.clone(), pid, kind: row.place_kind.filter(|k| k != "other" && !k.is_empty()), place_words,
            world_words: world_words.clone(), faction_words: text_of(row.faction.as_deref()), faction_id: row.faction,
        })
    });
    let row = crate::art::lpc_words::scene_row(&h.scene);
    let names = if h.present_seg.is_empty() { vec![] } else { crate::memory::graph::load_aliases(dir).names };
    let npc_id = |seg: &str| npc_id(seg, |id| look(id).is_some(), &names);
    // lpc-look.md: imported hero / npc pictures are LPC rows now (LOOK.md), never pixels beside LPC figures
    let mut figs = vec![];
    for seg in h.present_seg.iter().take(CAST_MAX - 1) {
        let id = npc_id(seg);
        let lk = LookIn { gear: &[], rows: crate::art::lpc_look::rows_of(&looks, &id) };
        figs.push(match look(&id) {
            Some(r) => cast_figure(cache, &world_key, &id, &lines(&r.text), r.faction.as_deref(), &text_of(r.faction.as_deref()), &world_words, lens.as_deref(), None, rating, row, &lk),
            None => cast_figure(cache, &world_key, &id, &[seg.clone()], None, &[], &world_words, lens.as_deref(), None, rating, row, &lk),
        });
    }
    let _ = world; // the hero is a kit figure in every world (CHARACTER.md's look), the same size as the NPCs
    let gear = crate::art::lpc_look::gear_of(dir);
    let lk = LookIn { gear: &gear, rows: crate::art::lpc_look::rows_of(&looks, "hero") };
    let hero = Some(cast_figure(cache, &world_key, "@protagonist", &text_of(Some("@protagonist")), None, &[], &world_words, lens.as_deref(), eq.as_ref(), rating, row, &lk));
    Resolved { place, figs, hero }
}

/// What every figure of a save reads (index synced): world words, genre lens, art rating, equipped, LOOK.md.
pub struct Ctx {
    pub world_key: String,
    pub world_words: Vec<String>,
    pub lens: Option<String>,
    pub eq: Option<npckit::Equip>,
    pub rating: &'static str,
    pub looks: crate::art::lpc_look::Looks,
}

pub fn ctx(dir: &Path) -> Option<Ctx> {
    ftsindex::ensure_index(dir).ok()?;
    let camp = crate::core::validate::md_fields(&dir.join("CAMPAIGN.md"));
    Some(Ctx {
        world_key: dir.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default(),
        world_words: ftsindex::look_for(dir, "world").ok().flatten().map_or(vec![], |r| lines(&r.text)),
        lens: crate::core::validate::map_get(&camp, "genre_lens").filter(|l| !l.is_empty()).map(String::from),
        eq: crate::items::charsheet::equipped_row(dir),
        rating: crate::core::validate::rating_art(&crate::core::validate::clamp_rating(&camp)),
        looks: crate::art::lpc_look::load(Some(dir)),
    })
}

/// The save's hero from its words alone (no gear, no LOOK rows) + the context: the /look and wardrobe inputs
/// (python lookui.hero_parts). None without LPC.
pub fn hero_words(dir: &Path) -> Option<(serde_json::Value, Ctx)> {
    let c = ctx(dir)?;
    let text = look_of(dir, "@protagonist").map_or(vec![], |r| lines(&r.text));
    let sp = crate::art::lpc_words::spec(&c.world_key, "@protagonist", &text, None, &[], &c.world_words, c.lens.as_deref(), c.eq.as_ref(), c.rating)
        .filter(|sp| sp["lpc"] == true)?;
    Some(((*sp).clone(), c))
}

/// A character's full look (python stage.look_spec): words + gear (hero) + LOOK rows. None without LPC.
pub fn save_look_spec(dir: &Path, nid: &str) -> Option<serde_json::Value> {
    let c = ctx(dir)?;
    let r = look_of(dir, nid);
    let text = r.as_ref().map_or(vec![], |r| lines(&r.text));
    let fac = r.as_ref().and_then(|r| r.faction.clone());
    let ftext = fac.as_deref().and_then(|f| ftsindex::look_for(dir, f).ok().flatten()).map_or(vec![], |r| lines(&r.text));
    let hero = crate::art::lpc_look::who_key(nid) == "hero";
    let gear = if hero { crate::art::lpc_look::gear_of(dir) } else { vec![] };
    let lk = LookIn { gear: &gear, rows: crate::art::lpc_look::rows_of(&c.looks, &crate::art::lpc_look::who_key(nid)) };
    look_spec(&c.world_key, nid, &text, fac.as_deref(), &ftext, &c.world_words, c.lens.as_deref(), if hero { c.eq.as_ref() } else { None }, c.rating, &lk)
}

/// lpc-look.md: the imported background / scene picture of the current place (background first, then scene; the
/// scene title is a scene key too) -> (ASSETS.md entry, asset). Shown as a framed painting in the scene view (p),
/// never as the band behind LPC figures.
pub fn place_picture(dir: &Path, h: &Hud) -> Option<(crate::art::assetlib::Entry, crate::art::pixelate::Asset)> {
    let e = crate::art::assetui::place_entry(dir, h)?;
    let a = crate::art::assetlib::load(dir, &e.id)?;
    Some((e, a))
}

/// Load a backdrop by id: dev dir (backgrounds/stage/) if present, else the embedded copy.
fn load_backdrop(id: &str) -> Option<(Background, i32)> {
    let dev = crate::ui::title::asset_dir("backgrounds").and_then(|d| crate::art::pixel_scene::read_packed(d.join("stage").join(format!("{id}.json"))).ok());
    let src = dev.as_ref().map(|(j, b)| (j.as_str(), b.as_slice())).or_else(|| BACKDROPS.iter().find(|(k, _)| *k == id).map(|(_, v)| *v))?;
    let bg = Background::from_json(src).ok()?;
    let floor = bg.floor_y as i32;
    Some((bg, floor))
}

/// One backdrop + the cast. tick() at 16 fps, render() paints the band: the scene view's camera framed head to
/// feet (feet BAND_MARGIN px above the band's bottom edge). Twin of python stage.Stage.
pub struct Stage {
    #[allow(dead_code)] // read by tests
    pub bid: Option<&'static str>,
    /// one of the 10 worlds (its LPC hero stands in while nothing is resolved)
    world: Option<&'static str>,
    /// the backdrop loop: (ms, full art rows) per frame, composed once
    frames: Vec<(u32, Vec<Vec<Rgb>>)>,
    /// lights() of every frame, for the night shift
    lit: Vec<Vec<Vec<u8>>>,
    indoor: bool,
    index: usize,
    elapsed: u32,
    /// art row the cast's feet stand on: floor_y, EXT_FEET for an exterior kit backdrop (§4.z), a place's stand row
    floor: i32,
    /// §4.z figures: one per present NPC, and the hero's (None = nothing resolved yet)
    figs: Vec<Arc<Fig>>,
    hero_fig: Option<Arc<Fig>>,
    pub f: u64,
}

pub const DT_MS: u32 = 62;

/// A world hero (lpc_words::world_hero) as a cast figure.
fn hero_of(world: &str) -> Option<Arc<Fig>> {
    crate::art::lpc_words::world_hero(Some(world), "walk").map(|l| Arc::new(Fig { px: l.stand.clone(), lpc: Some(l) }))
}

impl Stage {
    /// None when there is nothing to show (no backdrop and the world is not one of the 10).
    /// A shipped LPC place replaces the backdrop when one fits (LPC_PLACE; no backdrop = the world's hero place).
    pub fn new(world: Option<&str>, bid: Option<&'static str>) -> Option<Stage> {
        let w10 = world.and_then(|w| WORLDS.iter().find(|x| **x == w).copied());
        let name = match bid {
            Some(b) => LPC_PLACE.iter().find(|(k, _)| *k == b).map(|(_, v)| *v),
            None => w10.and_then(|w| crate::art::lpc_words::heroes().get(w)?["place"].as_str()),
        };
        if let Some(p) = name.and_then(crate::art::lpc::place) {
            let indoor = LPC_INDOOR.contains(&p.name.as_str());
            return Some(Stage::build(world, bid, vec![(1000, p.px)], p.floor, indoor));
        }
        let (bg, floor) = match (bid, w10) {
            (Some(b), _) => load_backdrop(b)?,
            (None, Some(w)) => { let bg = crate::ui::title::load_background(w); let fl = bg.floor_y as i32; (bg, fl) }
            _ => return None,
        };
        Some(Stage::build(world, bid, bg.frames, floor, bid.is_some_and(|b| INDOOR.contains(&b))))
    }

    /// §4.z: the place's own backdrop, composed by roomkit (4 loop frames, rendered once here).
    pub fn place(world: Option<&str>, p: &PlaceIn) -> Stage {
        let k = roomkit::kit();
        let pl = k.plan(&p.world_key, &p.pid, p.kind.as_deref(), &refs(&p.place_words), &refs(&p.world_words), p.faction_id.as_deref(), &refs(&p.faction_words));
        let ms = k.ms(&pl.recipe);
        let frames = (0..4).map(|t| (ms.get(t).copied().unwrap_or(260).max(1), k.render(&pl, t))).collect();
        let ext = k.exterior(&pl.recipe);
        Stage::build(world, None, frames, if ext { EXT_FEET } else { roomkit::FLOOR_Y }, !ext)
    }

    fn build(world: Option<&str>, bid: Option<&'static str>, frames: Vec<(u32, Vec<Vec<Rgb>>)>, floor: i32, indoor: bool) -> Stage {
        let world = world.and_then(|w| WORLDS.iter().find(|x| **x == w).copied());
        let lit = frames.iter().map(|(_, px)| lights(px)).collect();
        Stage { bid, world, frames, lit, indoor, index: 0, elapsed: 0, floor, figs: vec![], hero_fig: None, f: 0 }
    }

    /// The figures to draw: the resolved ones (hero first), else the world's own LPC hero standing in for the hero
    /// (lpc-everywhere.md; was the pixel_scenes chibi), else nobody. Twin of python Stage.cast_figs.
    pub fn cast_figs(&self) -> Vec<Arc<Fig>> {
        if let Some(h) = &self.hero_fig {
            return std::iter::once(h.clone()).chain(self.figs.iter().cloned()).collect();
        }
        self.world.and_then(hero_of).into_iter().collect()
    }

    /// `kit` of figure_slots: how many figures this stage draws (cast_figs).
    pub fn kit_count(&self) -> usize {
        if self.hero_fig.is_some() { 1 + self.figs.len() } else { self.world.and_then(hero_of).map_or(0, |_| 1) }
    }

    /// The LPC specs of the band's characters (hero first), for the Credits screen.
    pub fn lpc_specs(&self) -> Vec<serde_json::Value> {
        self.cast_figs().iter().filter_map(|f| f.lpc.as_ref().map(|l| l.spec.clone())).collect()
    }

    /// The current backdrop frame (full art) and its floor row, for the scene view (lpc-ui.md §5).
    pub fn backdrop(&self) -> (&Vec<Vec<Rgb>>, i32) { (&self.frames[self.index].1, self.floor) }

    /// The cast's figures from resolve(): NPC i of the cast draws figs[i - 1].
    pub fn set_cast(&mut self, figs: Vec<Arc<Fig>>, hero: Option<Arc<Fig>>) {
        self.figs = figs;
        self.hero_fig = hero;
    }

    pub fn tick(&mut self) {
        self.f += 1;
        self.elapsed += DT_MS;
        while self.elapsed >= self.frames[self.index].0 {
            self.elapsed -= self.frames[self.index].0;
            self.index = (self.index + 1) % self.frames.len();
        }
    }

    /// The band's pixels, k logical px per band px (k=1 = the half-block grid; k > 1 = nearest copies for HD).
    /// Backdrop + figures through sceneview::compose_fit (whole figures, PITCH art px apart, centred), then weather,
    /// curtains and rail. cast[0] = hero, cast[1..] = present.
    /// -> (grid of bw*k x rows*2*k px, name tags).
    pub fn grid(&self, bw: i32, rows: i32, cast: &[String], tod: Option<&str>, wx: Option<&str>, k: i32) -> (Vec<Vec<Rgb>>, Vec<Tag>) {
        let (f, src, ph) = (self.f, &self.frames[self.index].1, rows * 2);
        let flash = wx == Some("storm") && f % 70 < 2;
        let figs = self.cast_figs();
        let z = zoom(rows);
        let n = cast.len().min(figs.len()).min(fit(bw, z));
        let frames: Vec<sceneview::Frames> = figs[..n].iter().map(|fg| sceneview::frames_of(fg)).collect();
        let (mul, tint, amt) = match tod {
            Some("dawn") => (1.0, (255, 190, 170), 0.10),
            Some("dusk") => (0.92, (255, 130, 90), 0.14),
            Some("night") if self.indoor => NIGHT_IN,
            Some("night") => (0.70, (20, 28, 70), 0.15),
            _ => (1.0, (0, 0, 0), 0.0),
        };
        let lit = (tod == Some("night")).then_some(&self.lit[self.index]); // lamps, fires and lit windows stay on
        let look = |ax: usize, ay: usize, mut p: Rgb| {
            let lv = lit.map_or(0, |l| l[ay][ax]);
            if lv == 1 {
                let m = |c: u8| c as f64 * NIGHT_HALO.0;
                p = lerp_f((m(p.0), m(p.1), m(p.2)), NIGHT_HALO.1, NIGHT_HALO.2);
            } else if amt > 0.0 && lv == 0 {
                let m = |c: u8| c as f64 * mul;
                p = lerp_f((m(p.0), m(p.1), m(p.2)), tint, amt);
            }
            if flash { lerp(p, (200, 210, 255), 0.5) } else { p }
        };
        let any = amt > 0.0 || lit.is_some() || flash;
        let (mut grid, _, _) = sceneview::compose_fit(src, self.floor as i64, &frames, bw as i64, ph as i64, f as i64, BAND_MARGIN,
            any.then_some(&look as sceneview::Look));
        weather_px(&mut grid, bw, ph, wx, f, 1);
        for y in 0..ph as usize { // 3-px curtain columns at the band edges
            for x in 0..3.min(bw) {
                grid[y][x as usize] = drape(bw, x, y as i32);
                grid[y][(bw - 1 - x) as usize] = drape(bw, bw - 1 - x, y as i32);
            }
        }
        if let Some(r) = grid.first_mut() { *r = vec![RAIL; bw as usize]; }
        let grid = rescale(grid, 1, k);
        let mut tags = vec![];
        if rows > 0 {
            let names: Vec<&str> = cast[..n].iter().map(String::as_str).collect();
            for (name, (a, tag)) in names.iter().zip(tag_row(&names, &slots(n, bw, z), bw)) {
                tags.push((a, 0, tag, Style::default().fg(name_colour(name)).bg(INK).add_modifier(Modifier::BOLD)));
            }
        }
        (grid, tags)
    }

    /// Paint the band into `r` (W cols x R rows) as half-block cells + name tags.
    pub fn render(&self, buf: &mut Buffer, r: Rect, cast: &[String], tod: Option<&str>, wx: Option<&str>) {
        let (bw, rows) = (r.width as i32, r.height as i32);
        if bw < 8 || rows < 1 { return; }
        let (grid, tags) = self.grid(bw, rows, cast, tod, wx, 1);
        let g: Vec<Vec<Px>> = grid.into_iter().map(|r| r.into_iter().map(Some).collect()).collect();
        render_grid(g, &[], 0, r, buf);
        for (a, tr, tag, st) in tags {
            for (k, ch) in tag.iter().enumerate() {
                let x = a + k as i32;
                if x < bw { buf[(r.x + x as u16, r.y + tr as u16)].set_char(*ch).set_style(st); }
            }
        }
    }

    /// §5 HD band: the same 1x picture with holes where the name tags are; pixel detail (pixelup 2 / 4) runs
    /// Scale2x / Scale4x over it, capped so a logical px is never smaller than a device px (one band px = one cell
    /// wide, half a cell high). -> (grid, x edges, y edges). Twin of python Stage.hd.
    pub fn hd(&self, r: Rect, cast: &[String], tod: Option<&str>, wx: Option<&str>, cell: (u16, u16)) -> (Vec<Vec<Px>>, Vec<usize>, Vec<usize>) {
        let (bw, rows) = (r.width as i32, r.height as i32);
        let d = crate::art::pixelup::detail().min((cell.0 as usize).min(cell.1 as usize / 2).max(1));
        let d = if d >= 4 { 4 } else if d >= 2 { 2 } else { 1 };
        let (grid, tags) = self.grid(bw, rows, cast, tod, wx, 1);
        let g: Vec<Vec<Px>> = grid.into_iter().map(|r| r.into_iter().map(Some).collect()).collect();
        let mut g = crate::art::pixelup::upscale(&g, d);
        let bwu = bw as usize;
        for (a, tr, tag, _) in &tags {
            let (a, tr) = (*a as usize, *tr as usize);
            let x1 = (d * bwu).min(d * (a + tag.len()));
            for y in 2 * d * tr..2 * d * (tr + 1) {
                for x in d * a..x1 { g[y][x] = None; }
            }
        }
        (g, crate::art::sixel::edges(d * bwu, cell.0 as usize, d, None), crate::art::sixel::edges(2 * d * rows as usize, cell.1 as usize, 2 * d, None))
    }
}

/// Velvet folds at band px (x, y): the curtain columns, and the proscenium beyond the art.
fn drape(bw: i32, x: i32, y: i32) -> Rgb {
    let c = (x.min(bw - 1 - x) % 3) as usize;
    if c == 0 || (c == 2 && y % 3 == 0) { CURTAIN[0] } else { CURTAIN[c] }
}

/// (cell x, text row, text, style) of one name tag.
type Tag = (i32, i32, Vec<char>, Style);

/// How many figures a band bw px wide (z art px per band px) shows side by side inside the curtains, max 3.
pub fn fit(bw: i32, z: i64) -> usize {
    sceneview::fits(z * (bw as i64 - 6)).min(CAST_MAX).max(1)
}

/// Band-x centres of n figures: the scene view's row, centred, PITCH art px apart, hero first (left).
pub fn slots(n: usize, bw: i32, z: i64) -> Vec<i32> {
    sceneview::slots(n, bw as i64 * z).into_iter().map(|x| x.div_euclid(z) as i32).collect()
}

/// Name tags of one row -> [(cell x, text)]: ` NAME `, centred on its figure, then pushed apart so that two
/// never touch (1 cell between) and all stay inside the curtains. Only when the row is too short for all of
/// them the longest tag loses a letter at a time (the later one on a tie) and ends in "… ".
pub fn tag_row(names: &[&str], xs: &[i32], bw: i32) -> Vec<(i32, Vec<char>)> {
    let mut tags: Vec<Vec<char>> = names.iter().map(|n| format!(" {} ", n.to_uppercase()).chars().collect()).collect();
    let mut ln: Vec<i32> = tags.iter().map(|t| t.len() as i32).collect();
    let room = bw - 6 - (tags.len() as i32 - 1);
    while ln.iter().sum::<i32>() > room && ln.iter().copied().max().unwrap_or(0) > 3 {
        let i = (0..ln.len()).max_by_key(|&i| (ln[i], i)).unwrap();
        ln[i] -= 1;
    }
    for (t, &m) in tags.iter_mut().zip(&ln) {
        if t.len() as i32 != m { t.truncate((m - 2).max(0) as usize); t.extend(['…', ' ']); }
    }
    let (mut at, mut lim) = (vec![0; tags.len()], bw - 3);
    for i in (0..tags.len()).rev() { // right to left: nobody past the curtain or into its neighbour
        at[i] = (xs[i] - ln[i] / 2).min(lim - ln[i]);
        lim = at[i] - 1;
    }
    let mut lo = 3;
    for i in 0..tags.len() { // left to right: the same from the other side
        at[i] = at[i].max(lo);
        lo = at[i] + ln[i] + 1;
    }
    at.into_iter().zip(tags).collect()
}

/// One figure's cells on the band: x0..x1, y0..y1 (exclusive ends), relative to the band's top-left.
#[derive(Debug, Clone, PartialEq)]
pub struct Slot { pub name: String, pub x0: i32, pub x1: i32, pub y0: i32, pub y1: i32 }

/// Pure layout, for hit-testing: the figures a band of bw cells x rows text rows shows for `cast` (hero first).
/// kit = how many figures there are (Stage::cast_figs). An LPC body is 32 art px wide (32 / z cells); it fills the
/// band below the rail row. data/stage_parity.txt `layout` lines: the Python app gives the same.
pub fn figure_slots(bw: i32, rows: i32, cast: &[String], kit: usize) -> Vec<Slot> {
    let z = zoom(rows);
    let h = 16 / z as i32;
    let n = cast.len().min(fit(bw, z)).min(kit);
    cast.iter().zip(slots(n, bw, z)).map(|(name, c)| Slot { name: name.clone(), x0: c - h, x1: c + h, y0: 1, y1: rows }).collect()
}

/// The place (backdrop) area of the band, same units as figure_slots: (x0, x1, y0, y1), everything inside the
/// curtains. Figures stand in front of it: test them first.
pub fn place_slot(bw: i32, rows: i32) -> (i32, i32, i32, i32) { (3, bw - 3, 0, rows) }

/// Night map of a backdrop frame: 2 = a light, 1 = within HALO px of one, 0 = neither. A light is an
/// 8-connected blob of 2..LIGHT_MAX warm bright px (r >= 215, g >= 110, r - b >= 90): a flame, a lamp, a lit
/// window - never a sunset sky or a dune (too big) nor one dithered px.
pub fn lights(src: &[Vec<Rgb>]) -> Vec<Vec<u8>> {
    let (h, w) = (src.len() as i32, src.first().map_or(0, |r| r.len()) as i32);
    let warm = |x: i32, y: i32| { let p = src[y as usize][x as usize]; p.0 >= 215 && p.1 >= 110 && p.0 as i32 - p.2 as i32 >= 90 };
    let mut out = vec![vec![0u8; w as usize]; h as usize];
    let mut seen = vec![vec![false; w as usize]; h as usize];
    let a = (w / 96).max(1); // art px per band px
    let (lmax, halo) = (LIGHT_MAX * (a * a) as usize, HALO * a);
    for y in 0..h {
        for x in 0..w {
            if !warm(x, y) || seen[y as usize][x as usize] { continue; }
            seen[y as usize][x as usize] = true;
            let (mut blob, mut i) = (vec![(x, y)], 0);
            while i < blob.len() {
                let (bx, by) = blob[i];
                i += 1;
                for v in -1..=1 {
                    for u in -1..=1 {
                        let (qx, qy) = (bx + u, by + v);
                        if (0..w).contains(&qx) && (0..h).contains(&qy) && warm(qx, qy) && !seen[qy as usize][qx as usize] {
                            seen[qy as usize][qx as usize] = true;
                            blob.push((qx, qy));
                        }
                    }
                }
            }
            if (2..=lmax).contains(&blob.len()) { for (bx, by) in blob { out[by as usize][bx as usize] = 2; } }
        }
    }
    // within halo of a light = a (2 halo + 1)^2 box: running counts along x, then along y (same px as the 2-D
    // scan; python stage.lights is the twin)
    let (wu, hu) = (w as usize, h as usize);
    let clip = |v: i32, n: i32| v.clamp(0, n) as usize;
    let mut near = vec![vec![false; wu]; hu];
    for y in 0..hu {
        let mut pre = vec![0u32; wu + 1];
        for x in 0..wu { pre[x + 1] = pre[x] + (out[y][x] == 2) as u32; }
        for x in 0..w { near[y][x as usize] = pre[clip(x + halo + 1, w)] > pre[clip(x - halo, w)]; }
    }
    for x in 0..wu {
        let mut pre = vec![0u32; hu + 1];
        for y in 0..hu { pre[y + 1] = pre[y] + near[y][x] as u32; }
        for y in 0..h {
            if out[y as usize][x] == 0 && pre[clip(y + halo + 1, h)] > pre[clip(y - halo, h)] { out[y as usize][x] = 1; }
        }
    }
    out
}

fn lerp_f(a: (f64, f64, f64), b: Rgb, t: f64) -> Rgb {
    let m = |x: f64, y: u8| (x + (y as f64 - x) * t).round_ties_even() as u8;
    (m(a.0, b.0), m(a.1, b.1), m(a.2, b.2))
}

/// A grid at src logical px per band px -> k per band px: the integer mean of each block (src > k) or nearest
/// copies (src < k). python stage.rescale is the twin (same integer maths).
fn rescale(grid: Vec<Vec<Rgb>>, src: i32, k: i32) -> Vec<Vec<Rgb>> {
    if src == k { return grid; }
    if src < k {
        let m = (k / src) as usize;
        return grid.into_iter().flat_map(|row| {
            let r: Vec<Rgb> = row.iter().flat_map(|p| std::iter::repeat(*p).take(m)).collect();
            std::iter::repeat(r).take(m)
        }).collect();
    }
    let m = (src / k) as usize;
    let n = (m * m) as u32;
    (0..grid.len() / m).map(|y| (0..grid[0].len() / m).map(|x| {
        let mut s = [0u32; 3];
        for v in 0..m { for u in 0..m { let p = grid[y * m + v][x * m + u]; s[0] += p.0 as u32; s[1] += p.1 as u32; s[2] += p.2 as u32; } }
        ((s[0] / n) as u8, (s[1] / n) as u8, (s[2] / n) as u8)
    }).collect()).collect()
}

/// Weather in art px (bw x ph); each art px is a k x k block of the grid.
fn weather_px(grid: &mut [Vec<Rgb>], bw: i32, ph: i32, wx: Option<&str>, f: u64, k: usize) {
    let (fu, f) = (f, f as f64);
    let cell = |x: f64, y: f64| -> Option<(usize, usize)> {
        let (x, y) = ((x.trunc() as i64).rem_euclid(bw as i64) as usize, y.trunc() as i64);
        (0..ph as i64).contains(&y).then_some((x, y as usize))
    };
    let block = |x: f64, y: f64| cell(x, y).into_iter().flat_map(move |(x, y)| (0..k).flat_map(move |v| (0..k).map(move |u| (x * k + u, y * k + v))));
    let mark = |grid: &mut [Vec<Rgb>], x: f64, y: f64| {
        for (x, y) in block(x, y) {
            let p = grid[y][x];
            let lum = (0.2126 * p.0 as f64 + 0.7152 * p.1 as f64 + 0.0722 * p.2 as f64) / 255.0;
            let d = |c: u8| (c as f64 * 0.65).round_ties_even() as u8;
            grid[y][x] = if lum < 0.5 { lerp(p, (255, 255, 255), 0.45) } else { (d(p.0), d(p.1), d(p.2)) };
        }
    };
    let put = |grid: &mut [Vec<Rgb>], x: f64, y: f64, c: Rgb, a: f64| {
        for (x, y) in block(x, y) { grid[y][x] = lerp(grid[y][x], c, a); }
    };
    let seed = |tag: &str, i: u32| fnv1a32(&format!("{tag}{i}")) as f64;
    let (phf, phi, bwi, fi) = (ph as f64, ph as i64, bw as i64, fu as i64);
    match wx {
        Some("rain") | Some("storm") => for i in 0..60 {
            let h = seed("r", i);
            let y = (h % phf + f * 1.2) % (phf + 2.0) - 1.0;
            let x = (h / phf).floor() % (bw as f64 + 8.0) - f * 0.3;
            for k in 0..3 { mark(grid, x, y - k as f64); }
        },
        // snow, embers, fog: integers + the SIN64 table (python stage.py _weather), so the pixels never depend on libm
        Some("snow") => for i in 0..40i64 {
            let h = fnv1a32(&format!("s{i}")) as i64;
            mark(grid, ((h / phi) % bwi - (sin64(fi + 10 * i) < 0) as i64) as f64, ((h % phi + fi / 4) % phi) as f64);
        },
        Some("embers") => for i in 0..30i64 {
            let h = fnv1a32(&format!("e{i}")) as i64;
            put(grid, ((h / phi) % bwi - (sin64(3 * fi / 2 + 10 * i) < 0) as i64) as f64, (phi - 1 - (h % phi + 2 * fi / 5) % phi) as f64,
                if i % 2 == 1 { (242, 165, 65) } else { (255, 210, 122) }, 0.85);
        },
        Some("fog") => for (j, y0) in [ph - 11, ph - 6].into_iter().enumerate() {
            for y in y0..y0 + 3 {
                for x in 0..bwi { // band 0 drifts right 1/2 px a frame, band 1 left 7/20
                    let a = sin64(if j == 0 { 3 * (2 * x + fi) / 4 } else { (3 * (20 * x - 7 * fi)).div_euclid(40) + 20 });
                    put(grid, x as f64, y as f64, (205, 210, 220), (168 + (112 * a).div_euclid(1000)) as f64 / 1000.0);
                }
            }
        },
        _ => {}
    }
}

/// ` ◆ <WORLD NAME> · <position short> · <world_date short>[ · <weather>]` on #1a1426, W cells.
pub fn strip_line(world: Option<&str>, h: Option<&Hud>, wx: Option<&str>, width: usize, accent: Color) -> Line<'static> {
    let short = |s: &str| strip_tags(s).split(';').next().unwrap_or("").trim().trim_end_matches('.').trim().to_string();
    let mut parts: Vec<(String, Style)> = vec![
        (" ◆ ".into(), Style::default().fg(accent).add_modifier(Modifier::BOLD)),
        (world.map_or("BOOKRPG".into(), |w| crate::ui::screens::world_name(w).to_uppercase()), Style::default().add_modifier(Modifier::BOLD)),
    ];
    let mut rest: Vec<String> = h.map_or(vec![], |h| vec![short(&h.position), short(&h.world_date)]);
    rest.extend(wx.map(String::from));
    for r in rest.into_iter().filter(|r| !r.is_empty()) { parts.push((format!(" · {r}"), Style::default())); }
    let mut spans = vec![];
    let mut used = 0;
    let total: usize = parts.iter().map(|(s, _)| s.chars().count()).sum();
    let cap = if total > width { width.saturating_sub(1) } else { width };
    for (s, st) in parts {
        let take: String = s.chars().take(cap - used).collect();
        used += take.chars().count();
        spans.push(Span::styled(take, st));
        if used >= cap { break; }
    }
    if total > width { spans.push(Span::raw("…")); used += 1; }
    spans.push(Span::raw(" ".repeat(width.saturating_sub(used))));
    Line::from(spans).style(Style::default().fg(STRIP_FG).bg(STRIP_BG))
}

#[cfg(test)]
mod tests {
    use super::*;
    fn hud(backdrop: &str, position: &str, scene: &str, date: &str) -> Hud {
        Hud { backdrop: backdrop.into(), position: position.into(), scene: scene.into(), world_date: date.into(), ..Default::default() }
    }
    #[test]
    fn npc_id_without_card() { // a `present` npc with no NPCS.md card / index row: the id LOOK.md rows are saved under
        let names = vec![("jian lian".to_string(), "npc:jian-lian".to_string())];
        assert_eq!(npc_id("npc:ann-vey", |_| false, &[]), "npc:ann-vey");
        assert_eq!(crate::art::assetui::who_for("npc", "npc:ann-vey"), "npc:ann-vey");
        assert_eq!(crate::art::assetui::who_for("npc", "Ann Vey"), "npc:ann-vey");
        assert_eq!(npc_id("Jian Lian with sword", |_| false, &names), "npc:jian-lian");
        assert_eq!(npc_id("nella-saye", |id| id == "npc:nella-saye", &[]), "npc:nella-saye");
        assert_eq!(npc_id("Royal clerks", |_| false, &[]), "npc:royal-clerks");
    }
    #[test]
    fn stage_data() {
        let mut a: Vec<&str> = KEYWORDS.iter().map(|k| k.0).collect();
        a.sort();
        assert_eq!(a, BACKDROPS.iter().map(|k| k.0).collect::<Vec<_>>(), "keyword table covers all 24");
        for (id, _) in BACKDROPS { let (bg, fl) = load_backdrop(id).unwrap(); assert_eq!((bg.width, bg.height, fl), (384, 192, 180), "{id}"); }
        assert_eq!(backdrop_for(&hud("tavern", "the old watchtower", "", "")), Some("tavern"));
        assert_eq!(backdrop_for(&hud("", "the old watchtower", "", "")), Some("watchtower"));
        assert_eq!(backdrop_for(&hud("Pier 9 at night", "", "", "")), Some("docks"));
        assert_eq!(backdrop_for(&hud("", "Tower 007", "", "")), Some("watchtower"));
        assert_eq!(backdrop_for(&hud("", "Asterian royal court, formal hearing chamber", "", "")), Some("castle_hall"));
        assert_eq!(backdrop_for(&hud("", "the inner sanctum", "", "")), Some("temple"));
        assert_eq!(backdrop_for(&hud("", "Central police station", "", "")), Some("police_station"));
        assert_eq!(backdrop_for(&hud("", "a quiet spot", "nothing here", "")), None);
        assert_eq!(backdrop_for(&hud("", "the village square", "", "")), Some("village"));
        assert_eq!(backdrop_for(&hud("", "two inns down", "", "")), Some("tavern"));
        assert_eq!(weather(&hud("", "", "a storm breaks", "")), Some("storm"));
        assert_eq!(weather(&hud("", "train station", "Rainwell office", "")), None);
        assert_eq!(weather(&hud("", "", "heavy rainfall", "")), Some("rain"));
        assert_eq!(weather(&hud("", "", "fog rolls in", "night")), Some("fog"));
        assert_eq!((time_of_day("11 March 2149, 19:25"), time_of_day("11:42 pm")), (Some("dusk"), Some("night")));
        assert_eq!((time_of_day("06:10"), time_of_day("12:00 pm"), time_of_day("12:30 am")), (Some("dawn"), Some("day"), Some("night")));
        assert_eq!((time_of_day("late evening"), time_of_day("After two days of travel")), (Some("dusk"), None));
        assert_eq!((rows_for(60, None), rows_for(40, None), rows_for(35, None), rows_for(30, None), rows_for(30, Some(true)), rows_for(40, Some(false)), rows_for(40, Some(true))), (28, 14, 10, 0, 10, 0, 14));
        assert_eq!((zoom(28), zoom(14), zoom(10)), (1, 2, 3), "whole figures: 56 px of view for 28 / 14 / 10 rows");
        assert_eq!((slots(3, 140, 1), slots(1, 92, 1), slots(0, 92, 1).len(), slots(2, 92, 1)), (vec![30, 70, 110], vec![46], 0, vec![26, 66]), "centred, sceneview PITCH apart");
        assert_eq!((fit(92, 1), fit(72, 1), fit(60, 1), fit(140, 1), fit(30, 1)), (2, 1, 1, 3, 1));
        let tr = |n: &[&str], xs: &[i32], bw: i32| tag_row(n, xs, bw).into_iter().map(|(a, t)| (a, t.into_iter().collect::<String>())).collect::<Vec<_>>();
        let own = |v: &[(i32, &str)]| v.iter().map(|(a, t)| (*a, t.to_string())).collect::<Vec<_>>();
        assert_eq!(tr(&["Hale", "Nella Saye", "A tired medic"], &[13, 64, 79], 92), own(&[(10, " HALE "), (58, " NELLA SAYE "), (72, " A TIRED MEDIC ")]));
        let long = ["Prince Caelan Aurevane", "Lady Seraphine Valcourt", "Grandmaster Ironwood"];
        assert_eq!(tr(&long, &[13, 64, 79], 92), own(&[(3, " PRINCE CAELAN AUREVANE "), (41, " LADY SERAPHINE VALCOURT "), (67, " GRANDMASTER IRONWOOD ")]));
        assert_eq!(tr(&long, &[13, 44, 59], 72), own(&[(3, " PRINCE CAELAN AUREV… "), (26, " LADY SERAPHINE VAL… "), (48, " GRANDMASTER IRONWO… ")]));
        let c4: Vec<String> = ["Hale", "Ann", "Bo", "Cy"].map(String::from).to_vec();
        let sl = |n: &str, x0: i32, y1: i32| Slot { name: n.into(), x0, x1: x0 + 32, y0: 1, y1 };
        assert_eq!(figure_slots(140, 28, &c4, 3), vec![sl("Hale", 14, 28), sl("Ann", 54, 28), sl("Bo", 94, 28)]);
        let s2 = |n: &str, x0: i32| Slot { name: n.into(), x0, x1: x0 + 16, y0: 1, y1: 14 };
        assert_eq!(figure_slots(140, 14, &c4, 3), vec![s2("Hale", 42), s2("Ann", 62), s2("Bo", 82)]);
        assert_eq!((figure_slots(92, 28, &c4[..2], 1), place_slot(92, 13)), (vec![sl("Hale", 30, 28)], (3, 89, 0, 13)));
        let mut lamp = vec![vec![(40u8, 40u8, 60u8); 96]; 48];
        lamp[10][10] = (255, 207, 90); // a 2-px lamp; one stray px; a 10x10 dune
        lamp[10][11] = (255, 207, 90);
        lamp[30][50] = (255, 140, 50);
        for row in lamp.iter_mut().take(30).skip(20) { for p in row.iter_mut().take(80).skip(70) { *p = (240, 200, 120); } }
        let m = lights(&lamp);
        assert_eq!((m[10][10], m[10][13], m[8][9], m[10][15], m[30][50], m[25][75], m[25][68]), (2, 1, 1, 0, 0, 0, 0));
        for (i, v) in SIN64.iter().enumerate() { assert_eq!(*v, (1000.0 * (2.0 * std::f64::consts::PI * i as f64 / 64.0).sin()).round() as i64, "SIN64[{i}]"); }
        assert_eq!(strip_line(Some("detective"), None, None, 30, Color::White).width(), 30);
        assert_eq!(strip_line(Some("detective"), Some(&hud("", "a very long position name that goes on", "", "")), None, 30, Color::White).width(), 30);
    }
    #[test]
    fn band_renders() {
        let _one = DETAIL.lock().unwrap_or_else(|e| e.into_inner());
        // the band = the scene view's camera, whole figures; nothing resolved: the world's LPC hero stands in
        // (python stage.demo twin)
        let st = Stage::new(Some("detective"), Some("docks")).unwrap();
        let lpc = crate::art::lpc::available();
        if lpc {
            let hero = crate::art::lpc_words::world_hero(Some("detective"), "walk").unwrap();
            assert!(st.cast_figs().len() == 1 && Arc::ptr_eq(st.cast_figs()[0].lpc.as_ref().unwrap(), &hero));
        }
        let cast: Vec<String> = ["Hale", "Doyle", "Nella Saye"].map(String::from).to_vec();
        crate::art::pixelup::set_detail(1);
        for (w, rows) in [(92u16, 14u16), (80, 10), (140, 28)] {
            let area = Rect::new(0, 0, w, rows);
            let mut buf = Buffer::empty(area);
            st.render(&mut buf, area, &cast, Some("night"), Some("storm"));
            let line0: String = (0..w).map(|x| buf[(x, 0)].symbol().to_string()).collect();
            assert_eq!(line0.contains("HALE"), lpc, "{w}x{rows}: {line0}");
            assert_eq!(buf[(0, 0)].fg, Color::Rgb(0xc9, 0xa2, 0x27), "gold rail");
            let (g1, tags) = st.grid(w as i32, rows as i32, &cast, Some("night"), Some("storm"), 1);
            assert!(g1.len() == 2 * rows as usize && g1[0].len() == w as usize && tags.iter().all(|t| t.1 == 0));
            let (g2, xb, yb) = st.hd(area, &cast, Some("night"), Some("storm"), (10, 20));
            let hole: std::collections::HashSet<usize> = tags.iter().flat_map(|(a, _, t, _)| *a as usize..*a as usize + t.len()).collect();
            assert!((0..w as usize).all(|x| g2[0][x].is_none() == hole.contains(&x)), "pixel detail 1: the 1x picture");
            assert!(g2[2 * rows as usize - 1].iter().zip(&g1[2 * rows as usize - 1]).all(|(a, b)| *a == Some(*b)));
            assert_eq!((xb[xb.len() - 1], yb[yb.len() - 1]), (w as usize * 10, rows as usize * 20));
        }
        assert!(Stage::new(Some("nope"), None).is_none() && Stage::new(None, Some("cave")).is_some());
        if !crate::art::lpc::places().is_empty() { // an LPC place replaces the hand-made castle hall
            let px = |st: &Stage| st.backdrop().0.len();
            assert_eq!((px(&Stage::new(Some("action_fantasy"), Some("castle_hall")).unwrap()), px(&Stage::new(Some("action_fantasy"), None).unwrap())), (224, 224));
            assert_eq!(px(&Stage::new(Some("crime"), Some("alley")).unwrap()), 192);
        }
    }
    /// §4.z parity: python/rpgtui/data/stage_parity.txt — fixed kit inputs -> the band's pixels, hashed.
    /// `python -m rpgtui.ui.stage` asserts the same hashes. LB_PARITY=<dir> writes the bands as PNG + the hash lines.
    #[test]
    fn stage_parity() {
        use sha2::{Digest, Sha256};
        let src = include_str!("../../../python/rpgtui/data/stage_parity.txt");
        let kv: Vec<(&str, Vec<&str>)> = src.lines().map(str::trim).filter(|l| !l.is_empty() && !l.starts_with('#'))
            .filter_map(|l| l.split_once(" = ")).map(|(k, v)| (k.trim(), v.split(" | ").map(str::trim).collect())).collect();
        let one = |k: &str| kv.iter().find(|(a, _)| *a == k).map_or("", |(_, v)| v[0]);
        let all = |k: &str| -> Vec<String> { kv.iter().filter(|(a, _)| *a == k).map(|(_, v)| v.join(" | ")).collect() };
        let opt = |s: &str| (s != "-").then(|| s.to_string());
        let (wk, world, ww) = (one("world_key"), one("hero_world"), all("world_words"));
        let cache = FigCache::default();
        let lens = opt(if one("genre_lens").is_empty() { "-" } else { one("genre_lens") });
        let eq: Option<npckit::Equip> = (!one("hero_equip").is_empty()).then(|| one("hero_equip").split(';').filter_map(|p| {
            let (k, v) = p.split_once('=').unwrap_or((p, ""));
            (!k.trim().is_empty()).then(|| (k.trim().to_lowercase(), v.trim().to_string()))
        }).collect());
        let mut cast = vec![one("hero").to_string()];
        let hero = figure(&cache, wk, "@protagonist", &all("hero_words"), None, &[], &ww, lens.as_deref(), eq.as_ref());
        let mut figs = vec![];
        for (_, v) in kv.iter().filter(|(k, _)| *k == "npc") {
            cast.push(v[0].to_string());
            let fid = opt(v[2]);
            figs.push(figure(&cache, wk, v[1], &all(&format!("npc_words.{}", v[1])), fid.as_deref(), &fid.as_ref().map_or(vec![], |f| all(&format!("faction_words.{f}"))), &ww, lens.as_deref(), None));
        }
        let (mut out, mut bad) = (String::new(), vec![]);
        let cases: Vec<_> = kv.iter().filter(|(k, _)| *k == "case").collect();
        assert!(cases.len() >= 7);
        for (_, c) in cases {
            let p = kv.iter().find(|(k, v)| *k == "place" && v[0] == c[1]).map(|(_, v)| v).expect("place");
            let fid = opt(p[2]);
            let pin = PlaceIn { world_key: wk.into(), pid: p[0].into(), kind: opt(p[1]), place_words: all(&format!("place_words.{}", p[0])), world_words: ww.clone(),
                faction_words: fid.as_ref().map_or(vec![], |f| all(&format!("faction_words.{f}"))), faction_id: fid };
            let mut st = Stage::place(Some(world), &pin);
            st.set_cast(figs.clone(), Some(hero.clone()));
            for _ in 0..c[5].parse::<u32>().unwrap() { st.tick(); }
            let (w, rows, k): (i32, i32, i32) = (c[2].parse().unwrap(), c[3].parse().unwrap(), c[4].parse().unwrap());
            let (g, tags) = st.grid(w, rows, &cast, opt(c[6]).as_deref(), opt(c[7]).as_deref(), k);
            assert_eq!((g.len() as i32, g[0].len() as i32, tags.len()), (rows * 2 * k, w * k, cast.len().min(fit(w, zoom(rows)))));
            assert!(tags.iter().all(|t| t.1 == 0), "kit figures: tags on the rail row");
            let flat: Vec<u8> = g.iter().flatten().flat_map(|p| [p.0, p.1, p.2]).collect();
            let sha = hex::encode(Sha256::digest(&flat));
            out += &format!("sha256.{} = {sha}\n", c[0]);
            if one(&format!("sha256.{}", c[0])) != sha { bad.push(c[0]); }
            if let Ok(dir) = std::env::var("LB_PARITY") { image::save_buffer(format!("{dir}/rs_parity_{}.png", c[0]), &flat, g[0].len() as u32, g.len() as u32, image::ColorType::Rgb8).unwrap(); }
        }
        // layout = bw | rows | kit figures -> figure slots, tags, place: the same text in both apps
        for (_, v) in kv.iter().filter(|(k, _)| *k == "layout") {
            let (bw, rows, kit): (i32, i32, usize) = (v[0].parse().unwrap(), v[1].parse().unwrap(), v[2].parse().unwrap());
            let got = layout_line(bw, rows, &cast, kit);
            out += &format!("layout = {} | {} | {} | {got}\n", v[0], v[1], v[2]);
            if v[3..].join(" | ") != got { bad.push(v[0]); }
        }
        assert!(kv.iter().filter(|(k, _)| *k == "layout").count() >= 4);
        if let Ok(dir) = std::env::var("LB_PARITY") { std::fs::write(format!("{dir}/rs_parity.txt"), &out).unwrap(); }
        assert!(bad.is_empty(), "band hashes differ from stage_parity.txt for {bad:?}; this build gives:\n{out}");
    }

    /// `layout` lines of stage_parity.txt: "name:x0-x1:y0-y1 ..; tag@x:text ..; place:x0-x1:y0-y1".
    fn layout_line(bw: i32, rows: i32, cast: &[String], kit: usize) -> String {
        let fs = figure_slots(bw, rows, cast, kit);
        let names: Vec<&str> = fs.iter().map(|s| s.name.as_str()).collect();
        let p = place_slot(bw, rows);
        format!("{}; {}; place:{}-{}:{}-{}", fs.iter().map(|s| format!("{}:{}-{}:{}-{}", s.name, s.x0, s.x1, s.y0, s.y1)).collect::<Vec<_>>().join(" "),
            tag_row(&names, &slots(fs.len(), bw, zoom(rows)), bw).into_iter().map(|(a, t)| format!("tag@{a}:{}", t.into_iter().collect::<String>().trim())).collect::<Vec<_>>().join(" "),
            p.0, p.1, p.2, p.3)
    }

    /// §4.z: kit backdrop window (exterior art rows 52..155, interior 88..191), kit figures replace the
    /// silhouettes, one compose per distinct input. LB_PARITY=<dir> also logs the compose cost.
    #[test]
    fn kit_stage() {
        let w = vec!["modern city, electric trams".to_string()];
        let place = |pid: &str, kind: &str, text: &[&str], ww: &[String]| PlaceIn { world_key: "w".into(), pid: pid.into(), kind: Some(kind.into()),
            place_words: text.iter().map(|s| s.to_string()).collect(), world_words: ww.to_vec(), ..Default::default() };
        let inn = Stage::place(Some("detective"), &place("loc:stag", "tavern", &["The Gilded Stag"], &w));
        assert!(inn.frames.len() == 4 && inn.frames.iter().all(|(ms, px)| *ms > 0 && px.len() == 192 && px[0].len() == 384));
        let cache = FigCache::default();
        let a = figure(&cache, "w", "npc:a", &["a red scarf".into()], None, &[], &[], None, None);
        let a2 = figure(&cache, "w", "npc:a", &["a red scarf".into()], None, &[], &[], None, None);
        assert!(Arc::ptr_eq(&a, &a2) && cache.lock().unwrap().len() == 1 && (a.len(), a[0].len()) == (96, 64));
        // python stage.demo twin: a kit backdrop + the cast: exterior floor art row 144 under the feet, whole figures
        let tr = vec!["trams".to_string()];
        let quay = place("loc:quay", "dock", &["Tower Quay", "docks at night"], &tr);
        let h = figure(&cache, "w", "@protagonist", &["a grey coat".into()], None, &[], &[], None, None);
        let b = figure(&cache, "w", "npc:b", &[], None, &[], &[], None, None);
        let mut st = Stage::place(Some("detective"), &quay);
        assert_eq!((st.floor, Stage::place(None, &place("loc:inn", "tavern", &[], &[])).floor), (144, 180));
        st.set_cast(vec![a.clone(), b.clone()], Some(h.clone()));
        st.f = 20;
        let cast: Vec<String> = ["Hale", "Ann", "Bo"].map(String::from).to_vec();
        let (g, tags) = st.grid(140, 28, &cast, None, None, 1);
        let frames: Vec<sceneview::Frames> = [&h, &a, &b].iter().map(|f| sceneview::frames_of(f)).collect();
        let (want, xs, z) = sceneview::compose_fit(&st.frames[0].1, 144, &frames, 140, 56, 20, BAND_MARGIN, None);
        assert!(z == 1 && g[5][40] == want[5][40] && xs.iter().map(|&x| x as i32).collect::<Vec<_>>() == slots(3, 140, 1) && tags.iter().all(|t| t.1 == 0));
        assert_eq!(g[5][3..137], want[5][3..137], "the band is the 1x scene: nothing averaged");
        assert_eq!(st.grid(140, 28, &cast, None, None, 2).0[10][80], g[5][40], "k=2: nearest");
        let g14 = st.grid(140, 14, &cast, None, None, 1).0;
        let (big, _) = sceneview::compose(&st.frames[0].1, 144, &frames, 280, 56, 20, Some(56 - BAND_MARGIN), None);
        assert!((1..28).all(|y| (3..137).all(|x| g14[y][x] == big[2 * y][2 * x])), "14 rows = every 2nd px of the 2x view");
        let six: Vec<String> = "A B C D E F".split(' ').map(String::from).collect();
        assert_eq!((st.grid(92, 28, &six, None, None, 1).1.len(), st.grid(60, 28, &six, None, None, 1).1.len()), (2, 1));
        let mut lone = Stage::place(None, &quay); // no world and nothing resolved: an empty stage
        assert_eq!(lone.grid(96, 13, &["Hero".into(), "Ann".into()], None, None, 1).1.len(), 0);
        lone.set_cast(vec![a.clone()], Some(h.clone()));
        assert_eq!(lone.grid(96, 13, &["Hero".into(), "Ann".into()], None, None, 1).1.len(), 2);
        let mut st = Stage::place(Some("detective"), &place("loc:stag", "tavern", &["The Gilded Stag"], &w));
        st.set_cast(vec![a.clone()], Some(h.clone()));
        // LB_RESOLVE=<game dir copy>;...: the whole chain on a real save -> the band's hash (the Python
        // twin is scratchpad fix/bandpv.py: 92x13, k=1, f=0, no time of day / weather)
        if let (Ok(dirs), Ok(out)) = (std::env::var("LB_RESOLVE"), std::env::var("LB_PARITY")) {
            use sha2::{Digest, Sha256};
            let mut log = String::new();
            for d in dirs.split(';').map(Path::new) {
                let (h, world) = (Hud::load(d), crate::ui::hud::world_for(d));
                let t = std::time::Instant::now();
                let res = resolve(d, &h, Some(world), &cache);
                let ms = t.elapsed().as_millis();
                let mut st = match &res.place { Some(p) => Stage::place(Some(world), p), None => Stage::new(Some(world), backdrop_for(&h)).unwrap() };
                st.set_cast(res.figs.clone(), res.hero.clone());
                let cast: Vec<String> = std::iter::once(h.hero.clone()).chain(h.present.iter().cloned()).collect();
                let (g, _) = st.grid(92, 13, &cast, None, None, 1);
                let sha = hex::encode(Sha256::digest(g.iter().flatten().flat_map(|p| [p.0, p.1, p.2]).collect::<Vec<u8>>()));
                log += &format!("{}: place={:?} cast={:?} sha256={sha} (resolve {ms} ms)\n", d.display(), res.place.as_ref().map(|p| &p.pid), &cast[..cast.len().min(5)]);
            }
            std::fs::write(format!("{out}/rs_resolve.txt"), log).unwrap();
        }
        if let Ok(dir) = std::env::var("LB_PARITY") {
            let t = std::time::Instant::now();
            for i in 0..200 { figure(&FigCache::default(), "w", &format!("npc:{i}"), &["a guard in a red scarf".into()], Some("guild:x"), &["Iron Wolves mercenaries".into()], &w, None, None); }
            let fig_ms = t.elapsed().as_secs_f64() * 1000.0 / 200.0;
            let t = std::time::Instant::now();
            for i in 0..50 { Stage::place(Some("detective"), &place(&format!("loc:{i}"), if i % 2 == 0 { "tavern" } else { "city" }, &["kegs, a fireplace, fog"], &w)); }
            let room_ms = t.elapsed().as_secs_f64() * 1000.0 / 50.0;
            let t = std::time::Instant::now();
            for _ in 0..500 { st.grid(92, 13, &cast, Some("night"), None, 1); }
            let grid_ms = t.elapsed().as_secs_f64() * 1000.0 / 500.0;
            std::fs::write(format!("{dir}/rs_perf_kits.txt"), format!("npc figure (spec + compose): {fig_ms:.3} ms each\nplace backdrop (plan + 4 frames + hero sprite): {room_ms:.3} ms each\nband grid 92x13 k=1 per render: {grid_ms:.3} ms\n")).unwrap();
        }
    }

    /// pixelup's DETAIL is one global: the tests that set it run one at a time.
    static DETAIL: Mutex<()> = Mutex::new(());

    /// §5 HD band with LPC figures (python stage.demo twin): pixel detail 2 = Scale2x of the 1x band, 4 when a band
    /// px is >= 4 device px, 1 = the 1x picture.
    #[test]
    fn lpc_band() {
        if !crate::art::lpc::available() { return; }
        let _one = DETAIL.lock().unwrap_or_else(|e| e.into_inner());
        let cache = FigCache::default();
        let s = |x: &str| vec![x.to_string()];
        let ann = cast_figure(&cache, "empty-save", "npc:ann", &s("Ann"), None, &[], &[], None, None, "teen", "walk", &LookIn::default());
        let sp = crate::art::lpc_words::spec("empty-save", "npc:ann", &s("Ann"), None, &[], &[], None, None, "teen").unwrap();
        assert!(Arc::ptr_eq(ann.lpc.as_ref().unwrap(), &crate::art::lpc_words::figure(&sp, "walk", "down")));
        let hero = cast_figure(&cache, "w", "@protagonist", &s("black braid, scarred cheek, oilskin coat"), None, &[], &[], None, None, "teen", "walk", &LookIn::default());
        let duke = cast_figure(&cache, "w", "npc:duke-aldric", &["iron-grey beard, heavy fur mantle, signet ring".into(),
            "identity: Duke Aldric Varn, 54, lord of Greyhold,".into()], Some("house:varn"), &s("grey long coats, silver crane emblem"), &[], None, None, "teen", "walk", &LookIn::default());
        let mut st = Stage::new(Some("detective"), Some("docks")).unwrap();
        st.set_cast(vec![duke.clone()], Some(hero.clone()));
        let cast = ["Hero", "Duke"].map(String::from).to_vec();
        crate::art::pixelup::set_detail(2);
        let (gh, xb, yb) = st.hd(Rect::new(0, 0, 96, 13), &cast, None, None, (10, 20));
        assert_eq!((gh[0].len(), gh.len(), xb[xb.len() - 1], yb[yb.len() - 1]), (96 * 2, 13 * 4, 960, 260));
        let g1: Vec<Vec<Px>> = st.grid(96, 13, &cast, None, None, 1).0.into_iter().map(|r| r.into_iter().map(Some).collect()).collect();
        assert!(gh[4..] == crate::art::pixelup::nearest(&g1, 2)[4..], "crisp 2x of the 1x band (tags punched on rows 0..4)");
        crate::art::pixelup::set_detail(4); // 10x20 cells show 4x (a band px is 10x10 device px)
        assert_eq!(st.hd(Rect::new(0, 0, 96, 13), &cast, None, None, (10, 20)).0[0].len(), 96 * 4);
        crate::art::pixelup::set_detail(1);
        assert_eq!(st.hd(Rect::new(0, 0, 96, 13), &cast, None, None, (10, 20)).0[0].len(), 96);
    }

    #[test]
    fn hd_band() {
        use crate::art::sixel::{encode, tests::check};
        let _one = DETAIL.lock().unwrap_or_else(|e| e.into_inner());
        crate::art::pixelup::set_detail(1);
        let mut st = Stage::new(Some("detective"), Some("docks")).unwrap();
        for _ in 0..5 { st.tick(); }
        let cast: Vec<String> = ["Hale", "Doyle", "Nella Saye"].map(String::from).to_vec();
        for (w, rows, cell, tod, wx, name) in [(92u16, 12u16, (10u16, 20u16), Some("night"), Some("storm"), "night_storm"), (92, 12, (10, 20), None, None, "day_clear"),
            (92, 12, (10, 20), Some("dusk"), Some("fog"), "dusk_fog"), (60, 9, (9, 18), Some("night"), Some("snow"), "")] {
            let r = Rect::new(0, 0, w, rows);
            let (g1, tags) = st.grid(w as i32, rows as i32, &cast, tod, wx, 1);
            let (g2, xb, yb) = st.hd(r, &cast, tod, wx, cell);
            let a = 1usize; // pixel detail 1: one logical px per band px
            assert_eq!((g2[0].len(), g2.len(), xb[xb.len() - 1], yb[yb.len() - 1]), (w as usize * a, rows as usize * 2 * a, (w * cell.0) as usize, (rows * cell.1) as usize));
            for y in (0..g2.len()).step_by(2 * a) {
                for x in (0..g2[0].len()).step_by(a) {
                    let hole = tags.iter().any(|(t0, tr, tag, _)| *tr as usize == y / (2 * a) && (*t0 as usize..*t0 as usize + tag.len()).contains(&(x / a)));
                    assert_eq!(g2[y][x].is_none(), hole, "hole at {x},{y}");
                }
            }
            let last = g2.len() - 1;
            assert!(g2[last][0] == Some(g1[g1.len() - 1][0]) && g2[last][2 * a] == Some(g1[g1.len() - 1][2]), "curtain px agree");
            let ncol = g2.iter().flatten().flatten().collect::<std::collections::HashSet<_>>().len();
            let img = check(&g2, &xb, &yb, 256, ncol <= 256);
            if let (Ok(dir), false) = (std::env::var("SIXEL_PROOF_DIR"), name.is_empty()) {
                let flat: Vec<u8> = img.iter().flatten().flat_map(|p| { let (r, g, b) = p.unwrap_or((255, 0, 255)); [r, g, b] }).collect();
                image::save_buffer(format!("{dir}/rs_band_hd_{name}.png"), &flat, img[0].len() as u32, img.len() as u32, image::ColorType::Rgb8).unwrap();
                std::fs::write(format!("{dir}/rs_band_hd_{name}.six"), encode(&g2, &xb, &yb, 256)).unwrap();
            }
        }
        // perf (only with SIXEL_PROOF_DIR): 160 ticks = 10 s of play per look, grid + diff + encode
        if let Ok(dir) = std::env::var("SIXEL_PROOF_DIR") {
            let mut log = String::new();
            for (tod, wx) in [(None, None), (Some("night"), None), (Some("night"), Some("storm")), (Some("dusk"), Some("fog")), (None, Some("snow"))] {
                let mut st = Stage::new(Some("detective"), Some("docks")).unwrap();
                let mut pt = crate::art::sixel::Painter::default();
                let (t0, mut bytes, mut sent) = (std::time::Instant::now(), 0usize, 0);
                for _ in 0..160 {
                    st.tick();
                    if st.f % crate::art::sixel::EVERY != 0 { continue; }
                    let (g, xb, yb) = st.hd(Rect::new(0, 0, 92, 12), &cast, tod, wx, (10, 20));
                    let s = pt.paint(0, 1, g, xb, yb, 20, 256);
                    bytes += s.len();
                    sent += !s.is_empty() as usize;
                }
                let ms = t0.elapsed().as_secs_f64() * 1000.0;
                log += &format!("band tod={tod:?} wx={wx:?}: {:.2} ms per HD frame, {:.2}% of a core, {sent}/80 frames sent, {} KB/s\n", ms / 80.0, ms / 100.0, bytes / 10 / 1024);
            }
            std::fs::write(format!("{dir}/rs_perf_band.txt"), log).unwrap();
        }
    }
}
