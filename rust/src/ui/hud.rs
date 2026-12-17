//! Play-screen HUD (docs/features/game-ui-v2.md stage 1) — twin of python/rpgtui/ui/hud.py.
//! Data: track parser, world resolution, STATE/CAMPAIGN/CHARACTER snapshot. Drawing: sidebar
//! (HERO / VITALS / SCENE), compact HUD row, too-small guard, juice (shake, flashes, ghost bar,
//! sparks, pixel-dissolve wipe).
use crate::art::pixel_scene::{fit, render_grid, Px, Scene};
use crate::ui::theme::Theme;
use crate::core::validate::{map_get, md_fields};
use ratatui::prelude::*;
use ratatui::widgets::Paragraph;
use std::path::Path;
use std::time::Instant;

// ===================================================================== parser (§1.7)
#[derive(Clone, Debug, PartialEq)]
pub struct Track {
    pub name: String,
    pub value: Option<f64>,
    pub max: Option<f64>,
    pub raw: String,
}

/// Cut at the first `;`, strip `{ }`, split on `,` -> (name, rhs) for parts with `=` or `:`.
fn parts(v: &str) -> Vec<(String, String)> {
    let v = v.split(';').next().unwrap_or("").trim();
    let v = v.strip_prefix('{').unwrap_or(v).trim();
    let v = v.strip_suffix('}').unwrap_or(v);
    v.split(',')
        .filter_map(|p| {
            let i = p.find(['=', ':'])?;
            Some((p[..i].trim().to_lowercase(), p[i + 1..].trim().to_string()))
        })
        .collect()
}

fn num(s: &str) -> Option<f64> {
    s.trim().parse::<f64>().ok().filter(|x| x.is_finite())
}

/// `value[/max]` or `max=N` -> (value, max)
fn val_max(rhs: &str) -> (Option<f64>, Option<f64>) {
    if let Some(m) = rhs.strip_prefix("max").map(str::trim_start).and_then(|m| m.strip_prefix(['=', ':'])) {
        return (None, num(m));
    }
    match rhs.split_once('/') {
        Some((a, b)) => (num(a), num(b)),
        None => (num(rhs), None),
    }
}

/// CAMPAIGN tracks -> max per name (its number, its `/max`, or `max=N`).
pub fn campaign_maxes(v: &str) -> Vec<(String, f64)> {
    parts(v).into_iter().filter_map(|(n, r)| { let (a, m) = val_max(&r); Some((n, m.or(a)?)) }).collect()
}

pub fn parse_tracks(state: &str, campaign: &str) -> Vec<Track> {
    let maxes = campaign_maxes(campaign);
    let out: Vec<Track> = parts(state)
        .into_iter()
        .filter_map(|(name, raw)| {
            let (v, m) = val_max(&raw);
            let max = m.or_else(|| maxes.iter().find(|(n, _)| *n == name).map(|(_, x)| *x));
            Some(Track { name, value: Some(v?), max, raw })
        })
        .collect();
    if out.is_empty() && !state.trim().is_empty() {
        return vec![Track { name: String::new(), value: None, max: None, raw: state.trim().to_string() }];
    }
    out
}

/// Resources: same split, keep only fully numeric values.
pub fn parse_kv_numbers(v: &str) -> Vec<(String, f64)> {
    parts(v).into_iter().filter_map(|(n, r)| match val_max(&r) { (Some(x), None) => Some((n, x)), _ => None }).collect()
}

// ===================================================================== world (§1.6)
pub const WORLDS: [&str; 10] = ["action_fantasy", "crime", "cyber_world", "detective", "horror", "mafia", "mystery", "regression", "romance", "wuxia"];
const KEYWORDS: [(&[&str], &str); 10] = [
    (&["fantasy", "sword", "kingdom", "sorcery", "arthur", "camelot", "fairy", "myth", "pantheon", "norse", "viking", "olymp", "asgard", "dark lord", "dark-lord", "demon king", "demon lord", "grimdark", "pirate", "privateer", "military", "intrigue"], "action_fantasy"),
    (&["romance", "love", "villainess", "palace", "idol", "cozy", "cosy", "academy", "kitchen", "culinary", "shopkeep", "crafter", "healer", "medical", "magical girl", "magical-girl"], "romance"),
    (&["wuxia", "cultivation", "xianxia", "murim", "sect", "xuanhuan", "spirit master"], "wuxia"),
    (&["regression", "regress", "reincarn", "rebirth", "reborn", "second life", "tower", "system", "hunter", "litrpg", "isekai", "transmigrat", "dungeon", "tamer", "npc", "time travel", "time-travel"], "regression"),
    (&["horror", "haunt", "gothic", "yokai", "death game", "death-game", "survival", "post-apoc", "post apoc", "wasteland"], "horror"),
    (&["cyber", "neon", "sci-fi", "scifi", "android", "space", "solar system", "dystop", "kaiju", "superhero"], "cyber_world"),
    (&["mafia", "famiglia"], "mafia"),
    (&["detective", "noir", "inspector", "espionage", "spy", "lawyer", "courtroom", "legal drama", "legal-drama", "steampunk", "gaslight"], "detective"),
    (&["crime", "heist", "gang", "western", "outlaw"], "crime"),
    (&["mystery", "archive", "puzzle", "urban", "afterlife", "pulp", "educational"], "mystery"),
];

pub fn fnv1a32(s: &str) -> u32 {
    s.bytes().fold(0x811c9dc5u32, |h, b| (h ^ b as u32).wrapping_mul(0x01000193))
}

const OLD_LOOKS: [&str; 2] = ["action_fantasy", "wuxia"]; // pre-modern looks: never for a modern / future era
const NEW_LOOKS: [&str; 1] = ["cyber_world"]; // future look: never for a pre-modern era

/// " words of text " lower-cased, every run of non [a-z0-9] one space (python re.sub(r"[^a-z0-9]+", " ", ...)).
fn spaced(text: &str) -> String {
    let mut low = String::from(" ");
    for c in text.to_lowercase().chars() {
        if c.is_ascii_lowercase() || c.is_ascii_digit() { low.push(c); } else if !low.ends_with(' ') { low.push(' '); }
    }
    if !low.ends_with(' ') { low.push(' '); }
    low
}

/// The save's era for its look: the world date's year wins (>= 2100 scifi, >= 1900 modern), else world::pick_era on
/// genre_lens + genre + setting (the first era of a blend); "" when nothing names an era. Twin of python hud.world_era.
pub fn world_era(fields: &[(String, String)], year: Option<i64>) -> String {
    match year {
        Some(y) if y >= 2100 => return "scifi".into(),
        Some(y) if y >= 1900 => return "modern".into(),
        _ => {}
    }
    let text = ["genre_lens", "genre", "setting"].map(|f| map_get(fields, f).unwrap_or("")).join(" ");
    let era = crate::world::world::pick_era(&text).split('+').next().unwrap_or("").to_string();
    let low = spaced(&text);
    if crate::world::world::era_lens(&era).iter().any(|w| low.contains(&format!(" {w} "))) { era } else { String::new() }
}

/// lpc-everywhere.md: an explicit `world` field naming a look wins (first keyword group). Else every look scores the
/// distinct keywords it finds in genre_lens + genre + setting + title, looks the era rules out score nothing (a 2149
/// save is never the castle knight), the best score wins (ties: KEYWORDS order); no hit -> a look of that era picked
/// by the slug hash (scifi -> cyber_world). Twin of python hud.world_from_fields.
pub fn world_from_fields(fields: &[(String, String)], slug: &str, year: Option<i64>) -> &'static str {
    let text = map_get(fields, "world").unwrap_or("").to_lowercase();
    if !text.is_empty() {
        if let Some((_, id)) = KEYWORDS.iter().find(|(keys, _)| keys.iter().any(|k| text.contains(k))) { return id; }
    }
    let era = world_era(fields, year);
    let text = ["genre_lens", "genre", "setting", "title"].map(|f| map_get(fields, f).unwrap_or("")).join(" ").to_lowercase();
    let banned: &[&str] = match era.as_str() {
        "modern" | "scifi" | "industrial" => &OLD_LOOKS,
        "tribal" | "ancient" | "medieval" | "wuxia" | "renaissance" => &NEW_LOOKS,
        _ => &[],
    };
    let mut best: (usize, &str) = (0, "");
    for (keys, id) in KEYWORDS { // strictly greater: a tie keeps the earlier look
        let n = if banned.contains(&id) { 0 } else { keys.iter().filter(|k| text.contains(*k)).count() };
        if n > best.0 { best = (n, id); }
    }
    if best.0 > 0 { return best.1; }
    if era == "scifi" { return "cyber_world"; }
    let pool: Vec<&'static str> = WORLDS.iter().copied().filter(|w| !banned.contains(w)).collect();
    pool[fnv1a32(slug) as usize % pool.len()]
}

/// The campaign's look: CAMPAIGN.md fields + the year of STATE.md's world_date (world_from_fields).
pub fn world_for(dir: &Path) -> &'static str {
    let m = md_fields(&dir.join("CAMPAIGN.md"));
    let st = md_fields(&dir.join("STATE.md"));
    let wd = map_get(&st, "world_date").unwrap_or("");
    let b = wd.as_bytes();
    // the first standalone 1xxx / 2xxx (python (1[0-9]{3}|2[0-9]{3}))
    let year = (0..b.len().saturating_sub(3)).find(|&i| {
        let word = |j: usize| b.get(j).is_some_and(|c| c.is_ascii_alphanumeric() || *c == b'_');
        (b[i] == b'1' || b[i] == b'2') && b[i + 1..i + 4].iter().all(u8::is_ascii_digit) && (i == 0 || !word(i - 1)) && !word(i + 4)
    }).and_then(|i| wd[i..i + 4].parse().ok());
    let slug = dir.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default();
    world_from_fields(&m, &slug, year)
}

// ===================================================================== snapshot
/// Remove `[T0123]`-style provenance tags (any `[T<digit>…]` group).
pub fn strip_tags(s: &str) -> String {
    let mut out = String::new();
    let mut rest = s;
    while let Some(i) = rest.find("[T") {
        let after = &rest[i + 2..];
        match (after.chars().next(), rest[i..].find(']')) {
            (Some(c), Some(j)) if c.is_ascii_digit() => { out.push_str(&rest[..i]); rest = &rest[i + j + 1..]; }
            _ => { out.push_str(&rest[..i + 2]); rest = after; }
        }
    }
    out.push_str(rest);
    out.split_whitespace().collect::<Vec<_>>().join(" ")
}

/// slug -> "Title Case"; text with spaces is left as written.
pub fn humanise(s: &str) -> String {
    if s.contains(' ') {
        return s.to_string();
    }
    s.split(['-', '_']).filter(|w| !w.is_empty()).map(|w| { let mut c = w.chars(); c.next().map_or(String::new(), |f| f.to_uppercase().collect::<String>() + c.as_str()) }).collect::<Vec<_>>().join(" ")
}

/// 1706 -> "1,706", 78.5 -> "78.5"
pub fn fmt_num(x: f64) -> String {
    let s = format!("{x}");
    let (sign, s) = s.strip_prefix('-').map_or(("", s.as_str()), |r| ("-", r));
    let (int, frac) = s.split_once('.').map_or((s, None), |(a, b)| (a, Some(b)));
    let mut g = String::new();
    for (i, c) in int.chars().enumerate() {
        if i > 0 && (int.len() - i) % 3 == 0 { g.push(','); }
        g.push(c);
    }
    format!("{sign}{g}{}", frac.map_or(String::new(), |f| format!(".{f}")))
}

/// `location=loc:tower-007, posture=…` -> "Tower 007" (location's value, else the first pair's);
/// prose positions pass through unchanged.
pub fn place(pos: &str) -> String {
    if !pos.contains('=') {
        return pos.to_string();
    }
    let pairs: Vec<(&str, &str)> = pos.split(',').filter_map(|p| p.split_once('=')).map(|(k, v)| (k.trim(), v.trim())).collect();
    let v = pairs.iter().find(|(k, _)| k.eq_ignore_ascii_case("location")).or(pairs.first()).map_or("", |(_, v)| *v);
    let v = v.strip_prefix("loc:").or_else(|| v.strip_prefix("place:")).unwrap_or(v);
    humanise(v)
}

fn slug(s: &str) -> String {
    strip_tags(s).to_lowercase().split(|c: char| !(c.is_ascii_lowercase() || c.is_ascii_digit())).filter(|w| !w.is_empty()).collect::<Vec<_>>().join("-")
}

/// The hero's sub-location as slugs: STATE `scene` + the position's standing / spot / area / room value.
pub fn spot(scene: &str, position: &str) -> Vec<String> {
    let p = strip_tags(position);
    let d: Vec<(String, String)> = p.split(',').filter_map(|kv| kv.split_once('=')).map(|(k, v)| (k.trim().to_lowercase(), v.trim().to_string())).collect();
    let get = |k: &str| d.iter().find(|(a, _)| a == k).map(|(_, v)| v.clone()).unwrap_or_default();
    std::iter::once(scene.to_string()).chain(["standing", "spot", "area", "room"].iter().map(|k| get(k))).map(|x| slug(&x)).filter(|s| !s.is_empty()).collect()
}

/// `present` entries that are with the hero (twin of python hud.with_hero): when some `@sub` tag names the hero's
/// own spot, tagged entries elsewhere are left out; no tag matches = the roster as written.
pub fn with_hero(entries: Vec<String>, scene: &str, position: &str) -> Vec<String> {
    let sp: Vec<String> = spot(scene, position).iter().map(|s| format!("-{s}-")).collect();
    let tags: Vec<String> = entries.iter().map(|e| match e.split_once('@') { Some((a, b)) if !a.trim().is_empty() => slug(b), _ => String::new() }).collect();
    let hit: Vec<bool> = tags.iter().map(|t| !t.is_empty() && sp.iter().any(|s| s.contains(&format!("-{t}-")))).collect();
    if !hit.iter().any(|h| *h) {
        return entries;
    }
    entries.into_iter().zip(tags.iter().zip(hit.iter())).filter(|(_, (t, h))| **h || t.is_empty()).map(|(e, _)| e).collect()
}

/// The HUD place (twin of python hud.where): the world's own name for the STATE location (world::find, fuzzy);
/// a slug scene ("alley-shadow") is the hero's sub-location: another known place -> that place, else ", Alley Shadow".
pub fn where_(dir: &Path, position: &str, scene: &str) -> String {
    let mut shown = place(position);
    let Some(save) = crate::core::store::save_of(dir) else { return shown };
    use crate::world::world as w;
    let pid = if shown.is_empty() { String::new() } else { w::find(&save, &w::here(position)) };
    if let Some(p) = (!pid.is_empty()).then(|| w::place(&save, &pid)).flatten().filter(|p| !p.name.is_empty()) {
        shown = p.name;
    }
    let sub = strip_tags(scene);
    let is_slug = !sub.is_empty()
        && sub.split(['-', '_']).all(|x| !x.is_empty() && x.chars().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit()));
    if is_slug {
        let spid = w::find(&save, &sub);
        if let Some(p) = (!spid.is_empty() && spid != pid).then(|| w::place(&save, &spid)).flatten().filter(|p| !p.name.is_empty()) {
            return p.name;
        }
        let h = humanise(&sub);
        if !shown.to_lowercase().contains(&h.to_lowercase()) {
            return if shown.is_empty() { h } else { format!("{shown}, {h}") };
        }
    }
    shown
}

/// world_date as the code clock renders it (one format); a plain folder / a save with no clock yet: the STATE text
/// without stray quotes. Twin of python hud.date.
pub fn date(dir: &Path, world_date: &str, absolute_day: &str) -> String {
    use crate::core::clock;
    let raw = world_date.trim().trim_matches(['"', '\'']).trim().to_string();
    let day = absolute_day.trim().trim_matches(['"', '\'']);
    match crate::core::store::save_of(dir) {
        Some(s) if s.meta("minute").is_some() || (!day.is_empty() && day.chars().all(|c| c.is_ascii_digit())) => {
            clock::render(clock::now(dir), &clock::calendar(dir))
        }
        _ => raw,
    }
}

#[derive(Clone, Default)]
pub struct Hud {
    pub title: String,
    pub hero: String,
    pub info: String,
    pub tracks: Vec<Track>,
    pub dp: Option<f64>,
    pub resources: Vec<(String, f64)>,
    pub position: String,
    pub scene: String,
    pub present: Vec<String>,
    pub open_decision: String,
    pub world_date: String,
    pub last_turn: String,
    /// STATE `backdrop`: one of the 24 stage backdrop ids (stage 4 §4.x)
    pub backdrop: String,
    /// §4.z: STATE `position` as written (tags stripped), and per `present` entry its first
    /// non-empty `@` segment (the text `present` humanises)
    pub position_raw: String,
    pub present_seg: Vec<String>,
    /// the main-hand (else both-hands) item, "" = empty hands (inventory-and-skill-tree.md "Sidebar")
    pub in_hand: String,
}

impl Hud {
    pub fn load(dir: &Path) -> Hud {
        let st = md_fields(&dir.join("STATE.md"));
        let camp = md_fields(&dir.join("CAMPAIGN.md"));
        let ch = md_fields(&dir.join("CHARACTER.md"));
        let s = |k: &str| strip_tags(map_get(&st, k).unwrap_or(""));
        let heading = crate::core::validate::read(&dir.join("CAMPAIGN.md")).and_then(|t| {
            t.lines().find(|l| l.starts_with("# ")).and_then(|l| l.split_once('—').map(|(_, r)| r.trim().to_string()))
        });
        let title = map_get(&camp, "title").map(strip_tags).or(heading).unwrap_or_else(|| humanise(&dir.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default()));
        let hero = map_get(&ch, "name").map(strip_tags).filter(|n| !n.is_empty()).unwrap_or_else(|| humanise(&s("character_id")));
        let info = ["role", "class", "archetype"].iter().find_map(|k| map_get(&ch, k).map(strip_tags).filter(|v| !v.is_empty())).unwrap_or_else(|| s("life_state"));
        let roster: Vec<String> = s("present").split(',').map(String::from).collect();
        let (present, present_seg) = with_hero(roster, &s("scene"), &s("position"))
            .iter()
            .filter_map(|e| {
                let e = e.trim();
                let q: &[char] = &[' ', '[', ']', '"', '\''];
                let seg = e.split('@').map(|p| p.trim_matches(q)).find(|p| !p.is_empty()).unwrap_or("");
                // an id (npc:grizzled-dun) goes through the name lookup (situation::name_of), a plain name stays
                let named = if seg.contains(':') { crate::social::situation::name_of(seg) } else { seg.to_string() };
                let e = named.trim().trim_end_matches('.');
                let l = e.to_lowercase();
                // the hero is never listed as "present"
                // ... under any part of their name either ("Caelan" for "Prince Caelan Aurevane")
                let (hl, nl) = (hero.to_lowercase(), humanise(e).to_lowercase());
                let part = !e.is_empty() && nl.split_whitespace().all(|w| hl.split_whitespace().any(|x| x == w));
                let me = part || ["protagonist", "hero", "pc"].contains(&l.as_str()) || l == hl || l == s("character_id").to_lowercase();
                (!e.is_empty() && !me).then(|| (humanise(e), seg.to_string()))
            })
            .unzip();
        Hud {
            title,
            hero,
            info,
            tracks: parse_tracks(&s("tracks"), &strip_tags(map_get(&camp, "tracks").unwrap_or(""))),
            dp: num(&s("dp")),
            resources: parse_kv_numbers(&s("resources")).into_iter().take(3).collect(),
            position: where_(dir, &s("position"), &s("scene")),
            scene: s("scene"),
            present,
            present_seg,
            position_raw: s("position"),
            open_decision: s("open_decision"),
            world_date: date(dir, &s("world_date"), &s("absolute_day")),
            last_turn: s("last_turn"),
            backdrop: s("backdrop"),
            in_hand: {
                let eq = crate::items::charsheet::parse(dir).equipped;
                ["main-hand", "both-hands"].iter().find_map(|k| eq.get(*k).filter(|v| !v.is_empty()).cloned()).unwrap_or_default()
            },
        }
    }
    pub fn turn(&self) -> String {
        if self.last_turn.is_empty() || self.last_turn.starts_with('T') { self.last_turn.clone() } else { format!("T{}", self.last_turn) }
    }
}

// ===================================================================== juice (§1.5)
pub const DROP_MS: u128 = 900;
pub const RISE_MS: u128 = 600;
pub const SPARK_MS: u128 = 1500;
pub const WIPE_MS: u128 = 600;
pub const SHAKE_MS: u128 = 4 * 62; // 4 frames at 16 fps

pub struct TrackFx {
    pub name: String,
    pub old: f64,
    pub drop: bool,
    pub start: Instant,
}

#[derive(Default)]
pub struct Juice {
    pub tracks: Vec<TrackFx>,
    pub shake: Option<Instant>,
    pub sparks: Option<Instant>,
    pub wipe: Option<Instant>,
}

#[cfg(test)]
thread_local! {
    /// Tests: every running effect reads this age (ms) instead of the wall clock, so a frame mid-effect is the same
    /// frame however slow the machine is (theatre_play_screen).
    pub static FROZEN_MS: std::cell::Cell<Option<u128>> = const { std::cell::Cell::new(None) };
}

fn age(i: &Option<Instant>, ms: u128) -> Option<f64> {
    #[cfg(test)]
    if let Some(f) = FROZEN_MS.with(|c| c.get()) {
        return i.map(|_| f).filter(|&a| a < ms).map(|a| a as f64 / ms as f64);
    }
    i.map(|s| s.elapsed().as_millis()).filter(|&a| a < ms).map(|a| a as f64 / ms as f64)
}

impl Juice {
    /// Compare two STATE reads and start the matching effects.
    pub fn fire(&mut self, old: &Hud, new: &Hud, now: Instant) {
        for t in &new.tracks {
            let (Some(v), Some(o)) = (t.value, old.tracks.iter().find(|x| x.name == t.name).and_then(|x| x.value)) else { continue };
            if v != o {
                self.tracks.retain(|x| x.name != t.name);
                self.tracks.push(TrackFx { name: t.name.clone(), old: o, drop: v < o, start: now });
                if v < o { self.shake = Some(now); }
            }
        }
        if let (Some(a), Some(b)) = (old.dp, new.dp) {
            if b > a { self.sparks = Some(now); }
        }
        if old.position != new.position || old.scene != new.scene {
            self.wipe = Some(now);
        }
    }
    pub fn active(&self) -> bool {
        self.tracks.iter().any(|t| t.start.elapsed().as_millis() < DROP_MS)
            || [(&self.shake, SHAKE_MS), (&self.sparks, SPARK_MS), (&self.wipe, WIPE_MS)].iter().any(|(i, ms)| age(i, *ms).is_some())
    }
    /// (progress 0..1, is_drop, old value) for a track row
    fn track(&self, name: &str) -> Option<(f64, bool, f64)> {
        let t = self.tracks.iter().find(|t| t.name == name)?;
        let ms = if t.drop { DROP_MS } else { RISE_MS };
        let a = t.start.elapsed().as_millis();
        (a < ms).then(|| (a as f64 / ms as f64, t.drop, t.old))
    }
    /// STORY x offset: ±1 col for 4 frames after a drop
    pub fn shake_offset(&self) -> i32 {
        match self.shake.map(|s| s.elapsed().as_millis()) {
            Some(a) if a < SHAKE_MS => if (a / 62) % 2 == 0 { 1 } else { -1 },
            _ => 0,
        }
    }
}

// ===================================================================== drawing
const fn rgb(h: u32) -> (u8, u8, u8) { ((h >> 16) as u8, (h >> 8) as u8, h as u8) }
fn col((r, g, b): (u8, u8, u8)) -> Color { Color::Rgb(r, g, b) }
fn lerp(a: (u8, u8, u8), b: (u8, u8, u8), t: f64) -> (u8, u8, u8) {
    let m = |x: u8, y: u8| (x as f64 + (y as f64 - x as f64) * t).round() as u8;
    (m(a.0, b.0), m(a.1, b.1), m(a.2, b.2))
}
fn rgb_of(c: Color) -> (u8, u8, u8) { if let Color::Rgb(r, g, b) = c { (r, g, b) } else { (255, 179, 71) } }

/// Stable colour of a speaker / cast member: fnv1a32 of the first word, lower-cased,
/// letters + digits only (`Hale`, `HALE —`, `hale:` agree). Twin of python hud.name_colour.
pub fn name_colour(name: &str) -> Color {
    const C: [u32; 8] = [0x6fb7ff, 0xe7c35a, 0x7fe3b0, 0xff9a6b, 0xc9a0ff, 0xff7a9c, 0x4fc3c9, 0xd9e36f];
    let key: String = name.split_whitespace().next().unwrap_or("").to_lowercase().chars().filter(|c| c.is_alphanumeric()).collect();
    col(rgb(C[fnv1a32(&key) as usize % 8]))
}

pub const ACCENT2: Color = Color::Rgb(0x4f, 0xc3, 0xc9);
const GHOST: (u8, u8, u8) = rgb(0xf7f0e0);
const FLASH_RED: Color = Color::Rgb(0x5c, 0x1f, 0x1f);
const PULSE_GREEN: Color = Color::Rgb(0x1f, 0x4d, 0x36);

fn gradient(name: &str, t: &Theme) -> ((u8, u8, u8), (u8, u8, u8)) {
    let n = name.to_lowercase();
    let has = |ks: &[&str]| ks.iter().any(|k| n.contains(k));
    if has(&["health", "hp", "life", "vitality"]) { (rgb(0xd9534f), rgb(0xff9a6b)) }
    else if has(&["stress", "heat", "corruption", "fear"]) { (rgb(0x8e44ad), rgb(0xc9a0ff)) }
    else if has(&["mana", "focus", "mp", "qi", "spirit"]) { (rgb(0x3a7bd5), rgb(0x6fb7ff)) }
    else if has(&["stamina", "endurance", "morale", "team"]) { (rgb(0x3b9a5a), rgb(0x7fe3b0)) }
    else if has(&["hunger", "fatigue"]) { (rgb(0xc98a2e), rgb(0xe0533d)) } // needs-rest.md: a FULL bar is bad (amber -> red)
    else {
        // power-profiles.md: any genre's pool word (nerve, chakra, sanity...) coloured by its pool role
        match crate::power::power::pool_role(&n, None).as_str() {
            "vital" => (rgb(0xd9534f), rgb(0xff9a6b)),
            "strain" => (rgb(0x8e44ad), rgb(0xc9a0ff)),
            "power" => (rgb(0x3a7bd5), rgb(0x6fb7ff)),
            "stamina" => (rgb(0x3b9a5a), rgb(0x7fe3b0)),
            _ => (rgb_of(t.accent_dim), rgb_of(t.accent)),
        }
    }
}

pub fn trunc(s: &str, w: usize) -> String {
    if s.chars().count() <= w { s.to_string() } else if w == 0 { String::new() } else { s.chars().take(w - 1).collect::<String>() + "…" }
}

fn ratio(t: &Track, v: f64) -> f64 {
    match t.max { Some(m) if m > 0.0 => (v / m).clamp(0.0, 1.0), _ => if v > 0.0 { 1.0 } else { 0.0 } }
}

fn vt(t: &Track) -> String {
    let v = fmt_num(t.value.unwrap_or(0.0));
    t.max.map_or(v.clone(), |m| format!("{v}/{}", fmt_num(m)))
}

/// half-cell gauge `width` cells wide; `ghost` = old ratio drawn in GHOST beyond the fill
fn gauge(width: usize, r: f64, ghost: Option<f64>, (c0, c1): ((u8, u8, u8), (u8, u8, u8)), t: &Theme) -> Vec<Span<'static>> {
    let halves = (r * width as f64 * 2.0).round() as usize;
    let gh = ghost.map_or(0, |g| (g * width as f64 * 2.0).round() as usize);
    (0..width)
        .map(|i| {
            let c = col(lerp(c0, c1, if width > 1 { i as f64 / (width - 1) as f64 } else { 1.0 }));
            let h = halves.saturating_sub(2 * i).min(2);
            match h {
                2 => Span::styled("█", Style::default().fg(c)),
                1 => { let s = Style::default().fg(c); Span::styled("▌", if gh >= 2 * i + 2 { s.bg(col(GHOST)) } else { s }) }
                _ if gh > 2 * i => Span::styled("█", Style::default().fg(col(GHOST))),
                _ => Span::styled("░", Style::default().fg(t.frame)),
            }
        })
        .collect()
}

/// Lay chips (text, style) into rows of `width`, at most `max_rows`.
fn chip_rows(chips: Vec<Vec<Span<'static>>>, width: usize, max_rows: usize) -> Vec<Line<'static>> {
    let mut rows: Vec<Vec<Span>> = vec![];
    let mut used = 0;
    for c in chips {
        let w: usize = c.iter().map(|s| s.content.chars().count()).sum();
        if rows.is_empty() || used + 1 + w > width {
            if rows.len() == max_rows { break; }
            rows.push(vec![]);
            used = 0;
        } else {
            rows.last_mut().unwrap().push(Span::raw(" "));
            used += 1;
        }
        let row = rows.last_mut().unwrap();
        if w > width {
            let mut left = width;
            for s in c { let n = s.content.chars().count().min(left); row.push(Span::styled(trunc(&s.content, n), s.style)); left -= n; }
            used = width;
        } else {
            row.extend(c);
            used += w;
        }
    }
    rows.into_iter().map(Line::from).collect()
}

pub(crate) fn wrap(s: &str, w: usize, max: usize) -> Vec<String> {
    let mut v = crate::wrap_lines(s, w);
    if v.len() > max {
        v.truncate(max);
        let last = v.pop().unwrap_or_default();
        v.push(trunc(&(last + " …"), w));
    }
    v.into_iter().map(|l| trunc(&l, w)).collect()
}

// ---- the portrait panel (lpc-ui.md §3; twin of python hud.py): the speaker's 64x96 figure at 1x, head to waist
pub const SIDEBAR_W: u16 = 36;
pub const SIDEBAR_MIN_W: u16 = 100;
/// New Game / Load Game: cols of buffer around SIDEBAR_MIN_W, and how long a new size must hold before the switch
pub const BAND_HYST: u16 = 3;
pub const BAND_SETTLE: std::time::Duration = std::time::Duration::from_millis(200);

/// Top-band layout (true) or side panel? Hysteresis (test-issues round 1: the forge hero flickered); python hud.band_layout.
pub fn band_layout(w: u16, prev: Option<bool>) -> bool {
    match prev {
        None => w < SIDEBAR_MIN_W,
        Some(true) => w < SIDEBAR_MIN_W + BAND_HYST,
        Some(false) => w < SIDEBAR_MIN_W - BAND_HYST,
    }
}

/// The layout a screen keeps between draws: switches only after band_layout() has asked for the other one at
/// the same width for BAND_SETTLE (a window resizing at launch never flips the hero big / small).
#[derive(Default)]
pub struct BandLatch {
    cur: std::cell::Cell<Option<bool>>,
    pend: std::cell::Cell<Option<(u16, Instant)>>,
}

impl BandLatch {
    pub fn get(&self, w: u16) -> bool {
        let want = band_layout(w, self.cur.get());
        match self.cur.get() {
            Some(c) if c != want => match self.pend.get() {
                Some((pw, t)) if pw == w && t.elapsed() >= BAND_SETTLE => { self.cur.set(Some(want)); self.pend.set(None); want }
                Some((pw, _)) if pw == w => c,
                _ => { self.pend.set(Some((w, Instant::now()))); c }
            },
            _ => { self.cur.set(Some(want)); self.pend.set(None); want }
        }
    }
}
pub const PORTRAIT_W: usize = SIDEBAR_W as usize - 4; // 32 px = 32 cells inside border + padding

/// Half-block rows of portrait art for a main area (terminal minus bar, dock, keys) this tall.
/// A kit figure (npckit / imported art, drawn ~2x an LPC body) gets up to 2x the rows (twin of python).
pub fn portrait_rows(main_h: u16, kit: bool) -> u16 {
    if kit {
        return if main_h >= 44 { 24 } else if main_h >= 36 { 16 } else if main_h >= 32 { 12 } else { 8 };
    }
    if main_h >= 40 { 16 } else if main_h >= 32 { 12 } else { 8 } // 1x always: a shorter terminal shows less body
}

/// h_px rows from the figure's first opaque row, w columns centred on its opaque pixels (None = clear).
pub fn portrait_crop(rows: &[Vec<Px>], h_px: usize, w: usize) -> Option<Vec<Vec<Px>>> {
    let top = rows.iter().position(|r| r.iter().any(|p| p.is_some()))?;
    let body = &rows[top..(top + h_px).min(rows.len())];
    let xs = body.iter().flat_map(|r| r.iter().enumerate().filter(|(_, p)| p.is_some()).map(|(x, _)| x as i64));
    let (lo, hi) = xs.fold((i64::MAX, i64::MIN), |(a, b), x| (a.min(x), b.max(x)));
    let fw = rows[0].len() as i64;
    let x0 = (lo + hi + 1 - w as i64).div_euclid(2).min(fw - w as i64).max(0) as usize;
    let mut out: Vec<Vec<Px>> = body.iter().map(|r| (x0..x0 + w).map(|x| r.get(x).copied().flatten()).collect()).collect();
    out.resize(h_px, vec![None; w]);
    Some(out)
}

/// Start of the last whole-word, case-sensitive `word` in text; -1 = none ("The elder" never hits "Elder").
fn last_word(text: &str, word: &str) -> i64 {
    let mut end = text.len();
    while let Some(p) = text[..end].rfind(word) {
        let a = text[..p].chars().next_back().is_some_and(char::is_alphanumeric);
        let b = text[p + word.len()..].chars().next().is_some_and(char::is_alphanumeric);
        if !a && !b { return p as i64; }
        end = p + word.len() - 1;   // a match starting before p may still end inside this one
        while !text.is_char_boundary(end) { end -= 1; }
    }
    -1
}

/// Index of the present NPC named last in the GM's latest text (any name word of 3+ letters, whole word,
/// case-sensitive; twin of python hud.speaker); -1 = the hero.
pub fn speaker(text: &str, names: &[String]) -> i32 {
    let (mut best, mut at) = (-1i32, -1i64);
    for (i, n) in names.iter().enumerate() {
        let pos = n.split_whitespace().filter(|w| w.chars().count() >= 3).map(|w| last_word(text, w)).max().unwrap_or(-1);
        if pos > at { best = i as i32; at = pos; }
    }
    best
}

/// The hero's portrait: the world sprite's `settings` loop, top half, fitted to 24x6 cells.
pub struct Portrait {
    frames: Vec<(u32, Vec<Vec<Px>>)>,
    start: Instant,
}
impl Portrait {
    pub fn new(world: &str) -> Option<Portrait> {
        let s = Scene::from_json(crate::ui::title::scene_json(world)).ok()?;
        let frames = s.anims.get("settings")?.frames.iter().map(|f| (f.ms.max(1), fit(f.px[..f.px.len() / 2].to_vec(), 24, 6))).collect(); // head + shoulders (top half)
        Some(Portrait { frames, start: Instant::now() })
    }
    fn current(&self) -> &Vec<Vec<Px>> {
        let total: u64 = self.frames.iter().map(|f| f.0 as u64).sum::<u64>().max(1);
        let mut k = self.start.elapsed().as_millis() as u64 % total;
        self.frames.iter().find(|f| if k < f.0 as u64 { true } else { k -= f.0 as u64; false }).map_or(&self.frames[0].1, |f| &f.1)
    }
}

/// HERO (9 rows) / VITALS / SCENE (rest) down the right-hand column.
/// `speaker` = (their 64x96 figure rows, their name, kit figure?) from main's cast; None = no figure resolved yet.
pub fn draw_sidebar(f: &mut Frame, area: Rect, t: &Theme, hud: &Hud, juice: &Juice, portrait: Option<&Portrait>,
                    speaker: Option<(&[Vec<Px>], String, bool)>) {
    let iw = area.width.saturating_sub(4) as usize;
    // VITALS rows
    let mut vit: Vec<Line> = vec![];
    let numeric: Vec<&Track> = hud.tracks.iter().filter(|x| x.value.is_some()).collect();
    let tw = numeric.iter().map(|x| vt(x).chars().count()).max().unwrap_or(0);
    for tr in &numeric {
        let v = tr.value.unwrap();
        let fx = juice.track(&tr.name);
        let ghost = fx.filter(|f| f.1).map(|(p, _, old)| ratio(tr, old + (v - old) * p));
        let gw = iw.saturating_sub(6 + 1 + 2 + 1 + tw);
        let mut spans = vec![Span::styled(format!("{:<6} ▕", tr.name.to_uppercase().chars().take(6).collect::<String>()), t.muted())];
        spans.extend(gauge(gw, ratio(tr, v), ghost, gradient(&tr.name, t), t));
        spans.push(Span::styled("▏ ", t.muted()));
        spans.push(Span::styled(format!("{:>tw$}", vt(tr)), Style::default().fg(t.text)));
        let mut line = Line::from(spans);
        if let Some((_, drop, _)) = fx { line = line.style(Style::default().bg(if drop { FLASH_RED } else { PULSE_GREEN })); }
        vit.push(line);
    }
    if numeric.is_empty() {
        let chips = hud.tracks.iter().flat_map(|x| x.raw.split(';').map(str::trim).filter(|c| !c.is_empty()).map(|c| vec![Span::styled(format!(" {c} "), Style::default().fg(t.muted).bg(t.panel_hi))]).collect::<Vec<_>>()).collect();
        vit.extend(chip_rows(chips, iw, 2));
    }
    if let Some(dp) = hud.dp {
        vit.push(Line::from(vec![Span::styled("◆ ", Style::default().fg(t.accent)), Span::styled(format!("DP {}", fmt_num(dp)), Style::default().fg(t.text).add_modifier(Modifier::BOLD))]));
    }
    for (k, v) in &hud.resources {
        let val = fmt_num(*v);
        let name = trunc(&humanise(k), iw.saturating_sub(val.chars().count() + 1));
        vit.push(Line::from(vec![Span::styled(format!("{name:<w$} ", w = iw.saturating_sub(val.chars().count() + 1)), t.muted()), Span::styled(val, Style::default().fg(t.text))]));
    }
    vit.push(if hud.in_hand.is_empty() {
        Line::styled("◈ empty hands", t.muted())
    } else {
        Line::from(vec![Span::styled("◈ in hand ", t.muted()), Span::styled(trunc(&hud.in_hand, iw.saturating_sub(10)), Style::default().fg(t.text))])
    });
    let prows = portrait_rows(area.height, speaker.as_ref().is_some_and(|s| s.2));
    let rows = Layout::vertical([Constraint::Length(prows + 3), Constraint::Length(vit.len().max(1) as u16 + 2), Constraint::Min(0)]).split(area);

    // HERO = the speaker's portrait (lpc-ui.md §3): their figure at 1x, head to waist, breathing with the band's
    // idle pose; no figure yet -> the old world-sprite portrait
    let crop = speaker.and_then(|(fig, who, _)| portrait_crop(fig, 2 * prows as usize, PORTRAIT_W).map(|g| (g, who)));
    let name = trunc(crop.as_ref().map_or(&hud.hero, |c| &c.1), iw.saturating_sub(2));
    let hero = t.window(&name, false);
    let hi = hero.inner(rows[0]);
    f.render_widget(hero, rows[0]);
    t.bevel(f.buffer_mut(), rows[0], false);
    let prect = Rect { height: hi.height.saturating_sub(1).min(prows), ..hi };
    if let Some((g, _)) = crop {
        let r = Rect { width: (PORTRAIT_W as u16).min(prect.width), ..prect };
        let h = g.len();
        render_grid(g, &[], 0, r, f.buffer_mut());
        if let Some(a) = age(&juice.sparks, SPARK_MS) { sparks(f.buffer_mut(), r, a, PORTRAIT_W, h); }
    } else { match portrait {
        Some(p) => {
            let g = p.current();
            let (w, h) = (g.first().map_or(0, |r| r.len()) as u16, (g.len() / 2) as u16);
            let r = Rect::new(prect.x + prect.width.saturating_sub(w) / 2, prect.y + prect.height.saturating_sub(h) / 2, w.min(prect.width), h.min(prect.height));
            render_grid(g.clone(), &[], 0, r, f.buffer_mut());
            if let Some(a) = age(&juice.sparks, SPARK_MS) { sparks(f.buffer_mut(), r, a, 24, 12); }
        }
        None => f.render_widget(Paragraph::new("◇").alignment(Alignment::Center).style(t.muted()), Rect { y: prect.y + prect.height / 2, height: 1.min(prect.height), ..prect }),
    } }
    if hi.height > 0 {
        let info = Rect { y: hi.y + hi.height - 1, height: 1, ..hi };
        f.render_widget(Paragraph::new(trunc(&hud.info, iw)).alignment(Alignment::Center).style(t.muted()), info);
    }

    // VITALS
    f.render_widget(Paragraph::new(vit).block(t.window("VITALS", false)), rows[1]);
    t.bevel(f.buffer_mut(), rows[1], false);

    // SCENE
    let mut sc: Vec<Line> = wrap(&hud.position, iw, 2).into_iter().map(|l| Line::styled(l, Style::default().fg(t.text))).collect();
    let chips = hud.present.iter().map(|p| vec![Span::styled("●", Style::default().fg(t.accent)), Span::styled(p.clone(), Style::default().fg(t.text))]).collect();
    sc.extend(chip_rows(chips, iw, 4));
    if !hud.open_decision.is_empty() {
        let it = Style::default().fg(t.muted).add_modifier(Modifier::ITALIC);
        for (i, l) in wrap(&hud.open_decision, iw.saturating_sub(2), 3).into_iter().enumerate() {
            sc.push(Line::from(vec![Span::styled(if i == 0 { "? " } else { "  " }, Style::default().fg(t.accent).add_modifier(Modifier::BOLD)), Span::styled(l, it)]));
        }
    }
    f.render_widget(Paragraph::new(sc).block(t.window("SCENE", false)), rows[2]);
    t.bevel(f.buffer_mut(), rows[2], false);
}

/// 12 spark pixels rising over a w x h px portrait (`a` = progress 0..1)
fn sparks(buf: &mut Buffer, r: Rect, a: f64, w: usize, h: usize) {
    // shared formula (twin of app.py): x = (i*7+3) % w, y = round(h + (i*5)%8 - p*(h+8))
    let hf = h as f64;
    for i in 0..12i32 {
        let x = ((i as usize * 7 + 3) % w) as u16;
        let py = (hf + ((i * 5) % 8) as f64 - a * (hf + 8.0)).round();
        if !(0.0..hf).contains(&py) || x >= r.width || (py as u16) / 2 >= r.height { continue; }
        let (cy, top) = ((py as u16) / 2, (py as u16) % 2 == 0);
        let c = if i % 2 == 0 { Color::Rgb(0xf2, 0xa5, 0x41) } else { Color::Rgb(0xff, 0xf1, 0xb0) };
        if let Some(cell) = buf.cell_mut((r.x + x, r.y + cy)) { cell.set_char(if top { '▀' } else { '▄' }).set_fg(c); }
    }
}

/// `HP ▰▰▰▰▱ 4/5 · ST ▰▰▱▱▱ 2/5 · ◆ DP 78` (first 3 numeric tracks)
pub fn compact_line(t: &Theme, hud: &Hud) -> Line<'static> {
    let mut v: Vec<Span> = vec![Span::raw(" ")];
    for tr in hud.tracks.iter().filter(|x| x.value.is_some()).take(3) {
        if v.len() > 1 { v.push(Span::styled(" · ", t.muted())); }
        let n = (ratio(tr, tr.value.unwrap()) * 5.0).round() as usize;
        let (_, c1) = gradient(&tr.name, t);
        let lab = if tr.name == "health" || tr.name == "hp" { "HP".to_string() } else { tr.name.chars().take(2).collect::<String>().to_uppercase() };
        v.push(Span::styled(format!("{lab} "), t.muted()));
        v.push(Span::styled("▰".repeat(n), Style::default().fg(col(c1))));
        v.push(Span::styled("▱".repeat(5 - n), Style::default().fg(t.frame)));
        v.push(Span::styled(format!(" {}", vt(tr)), Style::default().fg(t.text)));
    }
    if let Some(dp) = hud.dp {
        if v.len() > 1 { v.push(Span::styled(" · ", t.muted())); }
        v.push(Span::styled("◆ ", Style::default().fg(t.accent)));
        v.push(Span::styled(format!("DP {}", fmt_num(dp)), Style::default().fg(t.text)));
    }
    Line::from(v)
}

pub const MIN_W: u16 = 60;
pub const MIN_H: u16 = 20;

/// W < 60 or H < 20: draw the centred "ENLARGE THE TERMINAL" notice and return true.
pub fn too_small(f: &mut Frame, t: &Theme) -> bool {
    let a = f.area();
    if a.width >= MIN_W && a.height >= MIN_H { return false; }
    f.render_widget(ratatui::widgets::Block::default().style(t.base()), a);
    let lines = vec![
        Line::styled("ENLARGE THE TERMINAL", Style::default().fg(t.accent).add_modifier(Modifier::BOLD)),
        Line::styled(format!("need {MIN_W}×{MIN_H}, have {}×{}", a.width, a.height), t.muted()),
    ];
    let y = a.y + a.height.saturating_sub(2) / 2;
    f.render_widget(Paragraph::new(lines).alignment(Alignment::Center), Rect { y, height: 2.min(a.height), ..a });
    true
}

/// Shift a pane's cells horizontally by `off` (±1) — the drop shake.
pub fn shift(buf: &mut Buffer, r: Rect, off: i32) {
    if off == 0 || r.width < 2 { return; }
    for y in r.top()..r.bottom() {
        let row: Vec<_> = (r.left()..r.right()).map(|x| buf[(x, y)].clone()).collect();
        for (i, x) in (r.left()..r.right()).enumerate() {
            let src = i as i32 - off;
            if (0..row.len() as i32).contains(&src) { buf[(x, y)] = row[src as usize].clone(); } else { buf[(x, y)].reset(); }
        }
    }
}

/// 16-bit dissolve order of cell (x, y): fnv1a32("x,y") through murmur3 fmix32 (plain FNV of
/// short digit strings comes out in long runs -> streaks). Twin of python hud.dissolve_rank.
pub fn dissolve_rank(x: u16, y: u16) -> u32 {
    let mut h = fnv1a32(&format!("{x},{y}"));
    h ^= h >> 16;
    h = h.wrapping_mul(0x85EBCA6B);
    h ^= h >> 13;
    h = h.wrapping_mul(0xC2B2AE35);
    h ^= h >> 16;
    h & 0xFFFF
}

/// Pixel-dissolve wipe: cells cover in hash order with `panel`, then reveal (`a` = 0..1).
pub fn wipe(buf: &mut Buffer, r: Rect, a: f64, panel: Color) {
    for y in r.top()..r.bottom() {
        for x in r.left()..r.right() {
            // rank over pane-relative coords; cut sweeps 0..65536 in each half
            let k = dissolve_rank(x - r.x, y - r.y);
            let cut = ((if a < 0.5 { a } else { a - 0.5 }) * 2.0 * 65536.0) as u32;
            if if a < 0.5 { k < cut } else { k >= cut } {
                buf[(x, y)].set_char(' ').set_bg(panel);
            }
        }
    }
}

pub fn wipe_progress(j: &Juice) -> Option<f64> { age(&j.wipe, WIPE_MS) }

/// pixelfx burst played on a critical / natural-max roll
pub const CRIT_FX: &str = "sunburst"; // data/fx_tags.json name

/// A dice line that is a critical, or whose total is the natural max of its NdS formula.
pub fn crit_roll(text: &str) -> bool {
    text.lines().any(|l| {
        let Some((total, outcome)) = crate::ui::richtext::dice(l) else { return false };
        if outcome.contains("CRIT") { return true; }
        // first `NdS` token; a +/- modifier right after it means no "natural" total
        let b = l.as_bytes();
        let Some(i) = (1..b.len().saturating_sub(1)).find(|&i| (b[i] | 0x20) == b'd' && b[i - 1].is_ascii_digit() && b[i + 1].is_ascii_digit()) else { return false };
        let n: f64 = l[..i].chars().rev().take_while(|c| c.is_ascii_digit()).collect::<String>().chars().rev().collect::<String>().parse().unwrap_or(1.0);
        let sd: String = l[i + 1..].chars().take_while(|c| c.is_ascii_digit()).collect();
        let mods = l[i + 1 + sd.len()..].trim_start().starts_with(['+', '-']);
        let s: f64 = sd.parse().unwrap_or(0.0);
        !mods && s > 0.0 && num(&total) == Some(n * s)
    })
}

/// Test shots: a buffer as JSON (w, h, cells = [symbol, fg, bg, bold, italic] row-major; colours "#rrggbb" or null),
/// rendered to PNG by the shot script (scratchpad). Written where LB_SHOTS points.
#[cfg(test)]
pub fn cells_json(buf: &ratatui::buffer::Buffer) -> String {
    let hex = |c: Color| match c { Color::Rgb(r, g, b) => serde_json::json!(format!("#{r:02x}{g:02x}{b:02x}")), _ => serde_json::Value::Null };
    let cells: Vec<serde_json::Value> = buf.content().iter().map(|c| serde_json::json!([c.symbol(), hex(c.fg), hex(c.bg),
        c.modifier.contains(Modifier::BOLD), c.modifier.contains(Modifier::ITALIC)])).collect();
    serde_json::json!({"w": buf.area.width, "h": buf.area.height, "cells": cells}).to_string()
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn roster_follows_the_hero() {
        let roster: Vec<String> = ["npc:fat-bao@market", "npc:meek-sun@herb-stall", "npc:hollow-saint@alley-shadow", "npc:li"].map(String::from).to_vec();
        assert_eq!(with_hero(roster.clone(), "alley-shadow", "location=grande-market, standing=in alley shadow"), ["npc:hollow-saint@alley-shadow", "npc:li"]);
        assert_eq!(with_hero(roster.clone(), "the old mill", "location=mill"), roster);
        assert_eq!(where_(Path::new("."), "location=grande-market", "alley-shadow"), "Grande Market");
    }
    #[test]
    fn present_ids_go_through_the_name_lookup() { // test-issues: `["` / "NPC:GRIZZLED DUN" band tags
        let d = std::env::temp_dir().join(format!("lb-hud-names-{}", std::process::id()));
        std::fs::create_dir_all(&d).unwrap();
        std::fs::write(d.join("STATE.md"), "# State

| field | value |
|---|---|
| present | [\"npc:grizzled dun\", \"npc:hollow-saint\"] |
").unwrap();
        let h = Hud::load(&d);
        let _ = std::fs::remove_dir_all(&d);
        assert_eq!(h.present, ["Grizzled Dun", "Hollow Saint"]);
    }
    #[test]
    fn portrait_crop_and_speaker_match_python() {
        let x = Some((1u8, 2u8, 3u8));
        let mut fig = vec![vec![None; 64]; 96];
        for row in fig.iter_mut().take(90).skip(40) { for p in row.iter_mut().take(44).skip(20) { *p = x; } }
        let c = portrait_crop(&fig, 32, 32).unwrap();
        assert!(c.len() == 32 && c.iter().all(|r| r.len() == 32));
        assert_eq!((c[0][4], c[0][3], c[0][27], c[0][28]), (x, None, x, None));
        assert!(portrait_crop(&vec![vec![None; 64]; 96], 32, 32).is_none());
        let edge: Vec<Vec<Px>> = (0..96).map(|y| (0..64).map(|xx| if xx < 6 && y > 80 { x } else { None }).collect()).collect();
        let e = portrait_crop(&edge, 32, 32).unwrap();
        assert_eq!((e[0][0], e[0][6]), (x, None));
        assert!(e[15].iter().all(|p| p.is_none()));
        let n = |v: &[&str]| v.iter().map(|s| s.to_string()).collect::<Vec<_>>();
        assert_eq!(speaker("Nella frowns. Hale laughs.", &n(&["Nella Saye", "Hale"])), 1);
        assert_eq!(speaker("Hale nods to Nella Saye.", &n(&["Nella Saye", "Hale"])), 0);
        assert_eq!((speaker("The wind howls.", &n(&["Nella Saye"])), speaker("", &[])), (-1, -1));
        assert_eq!(speaker("The elder does not look up.", &n(&["Elder Qing"])), -1);
        assert_eq!(speaker("Saye's eyes narrow. Bramble burns.", &n(&["Nella Saye", "Old Bram"])), 0);
        assert_eq!((portrait_rows(40, false), portrait_rows(32, false), portrait_rows(31, false), PORTRAIT_W), (16, 12, 8, 32));
        assert_eq!([44, 36, 32, 31].map(|h| portrait_rows(h, true)), [24, 16, 12, 8]);
    }
    fn tr(n: &str, v: f64, m: f64) -> (String, Option<f64>, Option<f64>) { (n.into(), Some(v), Some(m)) }
    fn tv(ts: Vec<Track>) -> Vec<(String, Option<f64>, Option<f64>)> { ts.into_iter().map(|t| (t.name, t.value, t.max)).collect() }

    #[test]
    fn parser_vectors() {
        assert_eq!(tv(parse_tracks("health=8/8, stamina=10/10, focus=9/9", "")), vec![tr("health", 8., 8.), tr("stamina", 10., 10.), tr("focus", 9., 9.)]);
        assert_eq!(tv(parse_tracks("health=4, stress=2", "health=5, stress=5")), vec![tr("health", 4., 5.), tr("stress", 2., 5.)]);
        assert_eq!(tv(parse_tracks("health=3", "{ health: 5, stress: 5 }")), vec![tr("health", 3., 5.)]);
        let p = parse_tracks("alive; latest exact health unspecified", "health=5");
        assert_eq!(p, vec![Track { name: String::new(), value: None, max: None, raw: "alive; latest exact health unspecified".into() }]);
        assert_eq!(tv(parse_tracks("health=2", "health=6, stamina=6, focus=6; each is remaining capacity…")), vec![tr("health", 2., 6.)]);
        assert_eq!(tv(parse_tracks("team=3", "team: max=5")), vec![tr("team", 3., 5.)]);
        assert_eq!(parse_kv_numbers("cash_credits=1706, bank_credits=5236, rent_prepaid_days=7.6, food_days=1.2"),
            vec![("cash_credits".into(), 1706.), ("bank_credits".into(), 5236.), ("rent_prepaid_days".into(), 7.6), ("food_days".into(), 1.2)]);
        assert!(parse_kv_numbers("Store balance confirmed in billions at T1716").is_empty());
        // STATE /max wins over CAMPAIGN
        assert_eq!(tv(parse_tracks("health=3/9", "health=5")), vec![tr("health", 3., 9.)]);
    }

    #[test]
    fn world_resolution() {
        let root = std::env::temp_dir().join(format!("lb-hud-{}", std::process::id()));
        let mk = |slug: &str, camp: &str| { let d = root.join(slug); std::fs::create_dir_all(&d).unwrap(); std::fs::write(d.join("CAMPAIGN.md"), camp).unwrap(); d };
        assert_eq!(world_for(&mk("a", "| field | value |\n|---|---|\n| genre | Murim sect drama |\n")), "wuxia");
        assert_eq!(world_for(&mk("b", "| field | value |\n|---|---|\n| world | neon city |\n| genre | romance |\n")), "cyber_world");
        assert_eq!(world_for(&mk("c", "| field | value |\n|---|---|\n| genre | reincarnation fantasy |\n")), "action_fantasy"); // map order: fantasy first
        assert_eq!(world_for(&mk("d", "genre: tower climbing\n")), "regression");
        assert_eq!(world_for(&mk("e", "| field | value |\n|---|---|\n| genre | Noir |\n")), "detective");
        // no match -> fnv1a32(slug) % 10 over the sorted ids
        assert_eq!(fnv1a32(""), 0x811c9dc5);
        assert_eq!(fnv1a32("a"), 0xe40c292c);
        let d = mk("ember-road", "| field | value |\n|---|---|\n| genre | slice of life |\n");
        assert_eq!(world_for(&d), "cyber_world", "a modern era (python world_era): the slug picks among the modern looks");
        // lpc-everywhere bug (python hud.demo vectors): the 2149 tower save drew the castle knight
        let f = |kv: &[(&str, &str)]| kv.iter().map(|(k, v)| (k.to_string(), v.to_string())).collect::<Vec<_>>();
        let thw = f(&[("genre", "Modern-world reincarnation; novel transmigration; tower progression fantasy; ensemble action drama")]);
        assert_eq!(world_from_fields(&thw, "the-hundredth-wish", Some(2149)), "regression");
        assert_eq!(world_from_fields(&f(&[("genre", "space opera fantasy")]), "x", Some(2300)), "cyber_world");
        assert_eq!(world_from_fields(&f(&[("genre", "fantasy")]), "x", Some(2149)), "cyber_world");
        assert_eq!(world_from_fields(&f(&[("world", "detective"), ("genre", "fantasy")]), "x", None), "detective");
        assert_eq!(world_from_fields(&f(&[("genre", "reincarnation fantasy / royal succession")]), "x", None), "action_fantasy");
        assert_eq!(world_from_fields(&f(&[("genre_lens", "murim sect"), ("genre", "fantasy")]), "x", None), "wuxia");
        assert_eq!(world_from_fields(&f(&[("world", ""), ("genre", "Cyberpunk noir")]), "x", None), "cyber_world");
        assert_eq!(world_from_fields(&f(&[("title", "The Haunted Manor")]), "x", None), "horror");
        // new genre lenses (2026-11-29) -> nearest look / era
        assert_eq!(world_from_fields(&f(&[("genre_lens", "xuanhuan")]), "x", None), "wuxia");
        assert_eq!(world_from_fields(&f(&[("genre_lens", "urban-fantasy")]), "x", None), "mystery");
        assert_eq!(world_from_fields(&f(&[("genre_lens", "educational"), ("genre", "Educational (kids)")]), "x", None), "mystery");
        assert_eq!(world_from_fields(&f(&[("genre_lens", "gate-hunter")]), "x", None), "regression");
        assert_eq!(world_from_fields(&f(&[("genre_lens", "villainess")]), "x", None), "romance");
        assert_eq!(world_from_fields(&f(&[("genre_lens", "yokai")]), "x", None), "horror");
        assert_eq!(world_from_fields(&f(&[("genre_lens", "arthurian")]), "x", None), "action_fantasy");
        assert_eq!(world_from_fields(&f(&[("genre_lens", "espionage")]), "x", None), "detective");
        assert_eq!(world_from_fields(&f(&[("genre_lens", "western")]), "x", None), "crime");
        assert_eq!(world_from_fields(&f(&[("genre_lens", "dystopian")]), "x", None), "cyber_world");
        assert_eq!(world_from_fields(&f(&[("genre", "military sci-fi")]), "x", None), "cyber_world");
        assert_eq!(world_from_fields(&f(&[("genre_lens", "space-opera"), ("setting", "a solar system war")]), "x", None), "cyber_world");
        assert_eq!(world_era(&f(&[("genre_lens", "gate-hunter")]), None), "modern");
        assert_eq!(world_era(&f(&[("genre_lens", "urban-fantasy")]), None), "modern");
        assert_eq!((world_era(&f(&[("genre", "cyberpunk")]), None).as_str(), world_era(&[], Some(1950)).as_str()), ("scifi", "modern"));
        assert_eq!(world_from_fields(&[], "the-hundredth-wish", None), WORLDS[fnv1a32("the-hundredth-wish") as usize % 10]);
        let s = mk("tower", "| field | value |
|---|---|
| genre | tower progression fantasy |
");
        std::fs::write(s.join("STATE.md"), "| field | value |
|---|---|
| world_date | 11 March 2149, 19:25 |
").unwrap();
        assert_eq!(world_for(&s), "regression", "the STATE year gates the look");
        let _ = std::fs::remove_dir_all(root);
    }

    #[test]
    fn helpers() {
        assert_eq!(strip_tags("Asterian court. [T2668]"), "Asterian court.");
        assert_eq!(strip_tags("alive [T1711,T2157] ok [Tx]"), "alive ok [Tx]");
        assert_eq!(humanise("rian-voss"), "Rian Voss");
        assert_eq!(place("location=loc:tower-007, posture=standing just inside"), "Tower 007");
        assert_eq!(place("posture=standing, area=place:old-mill"), "Standing");
        assert_eq!(place("Asterian royal court."), "Asterian royal court.");
        assert_eq!(humanise("Jade Dominion"), "Jade Dominion");
        assert_eq!((fmt_num(1706.), fmt_num(78.5), fmt_num(1234567.)), ("1,706".into(), "78.5".into(), "1,234,567".into()));
        assert!(crit_roll("[roll 2d6+1 = 11 — critical success]"));
        assert!(crit_roll("Roll: 1d20 = 20 → success"));
        assert!(!crit_roll("Roll: 2d6+1 = 9 → partial success"));
        let mut old = Hud::default();
        old.tracks = parse_tracks("health=4/5, stress=2/5", "");
        old.dp = Some(10.);
        let mut new = old.clone();
        new.tracks = parse_tracks("health=2/5, stress=3/5", "");
        new.dp = Some(12.);
        let mut j = Juice::default();
        j.fire(&old, &new, Instant::now());
        assert!(j.track("health").unwrap().1 && !j.track("stress").unwrap().1);
        assert!(j.shake.is_some() && j.sparks.is_some() && j.wipe.is_none() && j.active());
    }
}

// ===================================================================== VITALS text (python hud.vitals_text)
/// Python round(): halves to even.
fn round_half_even(x: f64) -> i64 {
    let r = x.round();
    if (x - x.trunc()).abs() == 0.5 && (r as i64) % 2 != 0 { (r - x.signum()) as i64 } else { r as i64 }
}

/// Twin of python hud.gauge: █ full, ▌ half, ░ empty (frame colour); ghost = old value in GHOST colour.
fn gauge_py(t: &Track, width: usize, ghost: Option<f64>, th: &Theme) -> Vec<Span<'static>> {
    let frac = |v: f64| match t.max { Some(m) if m != 0.0 => (v / m).clamp(0.0, 1.0), _ => 1.0 };
    let (c0, c1) = gradient(&t.name, th);
    let halves = round_half_even(frac(t.value.unwrap_or(0.0)) * width as f64 * 2.0);
    let ghalves = ghost.map_or(0, |g| round_half_even(frac(g) * width as f64 * 2.0));
    let lerp_py = |t: f64| { let m = |x: u8, y: u8| round_half_even(x as f64 + (y as f64 - x as f64) * t) as u8; (m(c0.0, c1.0), m(c0.1, c1.1), m(c0.2, c1.2)) };
    (0..width as i64).map(|i| {
        let c = col(lerp_py(i as f64 / (width as i64 - 1).max(1) as f64));
        let h = halves - 2 * i;
        let g = ghalves - 2 * i;
        if h >= 2 { Span::styled("█", Style::default().fg(c)) }
        else if h == 1 { Span::styled("▌", if g >= 2 { Style::default().fg(c).bg(col(GHOST)) } else { Style::default().fg(c) }) }
        else if g >= 2 { Span::styled("█", Style::default().fg(col(GHOST))) }
        else if g == 1 { Span::styled("▌", Style::default().fg(col(GHOST))) }
        else { Span::styled("░", Style::default().fg(th.frame)) }
    }).collect()
}

/// Twin of python hud.chips(entries, width, rows, style=...): ` c ` chips wrapped into at most `rows` lines.
fn chips_py(entries: &[String], width: usize, rows: usize, st: Style) -> Vec<Line<'static>> {
    let mut lines: Vec<Vec<String>> = vec![vec![]];
    for e in entries {
        let n = e.chars().count();
        let e = if n + 2 <= width { e.clone() } else { e.chars().take(width.saturating_sub(3)).collect::<String>() + "…" };
        let last = lines.last().unwrap();
        let used: usize = last.iter().map(|c| c.chars().count() + 2).sum::<usize>() + last.len();
        if !last.is_empty() && used + e.chars().count() + 3 > width {
            if lines.len() == rows { break; }
            lines.push(vec![]);
        }
        lines.last_mut().unwrap().push(e);
    }
    lines.into_iter().map(|ln| {
        let mut sp = vec![];
        for (j, c) in ln.into_iter().enumerate() {
            if j > 0 { sp.push(Span::raw(" ")); }
            sp.push(Span::styled(format!(" {c} "), st));
        }
        Line::from(sp)
    }).collect()
}

/// Twin of python hud.vitals_text(h, width, juice): the VITALS block, one Line per row.
/// juice: track name -> (drop?, old value, progress 0..1).
pub fn vitals_text(h: &Hud, width: usize, juice: &[(String, bool, f64, f64)], th: &Theme) -> Vec<Line<'static>> {
    let mut out: Vec<Line<'static>> = vec![];
    let num: Vec<&Track> = h.tracks.iter().filter(|t| t.value.is_some()).collect();
    let vm = |t: &Track| fmt_num(t.value.unwrap()) + &match t.max { Some(m) if m != 0.0 => format!("/{}", fmt_num(m)), _ => String::new() };
    let vw = num.iter().map(|t| vm(t).chars().count()).max().unwrap_or(0);
    let text = Style::default().fg(th.text);
    for t in &num {
        let fx = juice.iter().find(|j| j.0 == t.name);
        let ghost = fx.filter(|j| j.1).map(|j| j.2 + (t.value.unwrap() - j.2) * j.3);
        let name: String = t.name.chars().take(6).collect::<String>().to_uppercase();
        let mut sp = vec![Span::styled(format!("{name:<6} "), text.add_modifier(Modifier::BOLD)), Span::styled("▕", Style::default().fg(th.frame))];
        sp.extend(gauge_py(t, width.saturating_sub(6 + 1 + 2 + 1 + vw).max(1), ghost, th));
        sp.push(Span::styled("▏", Style::default().fg(th.frame)));
        sp.push(Span::styled(format!(" {:>vw$}", vm(t)), text));
        if let Some(j) = fx {
            let bg = if j.1 { FLASH_RED } else { PULSE_GREEN };
            for s in sp.iter_mut() { s.style = s.style.bg(bg); }
        }
        out.push(Line::from(sp));
    }
    if let Some(p) = h.tracks.iter().find(|t| t.value.is_none() && !t.raw.is_empty()) {
        let cs: Vec<String> = p.raw.split(';').map(str::trim).filter(|c| !c.is_empty()).map(String::from).collect();
        out.extend(chips_py(&cs, width, 2, Style::default().fg(th.muted).bg(th.panel_hi)));
    }
    let muted = Style::default().fg(th.muted);
    if let Some(dp) = h.dp {
        out.push(Line::from(vec![Span::styled("◆ DP ", Style::default().fg(th.accent).add_modifier(Modifier::BOLD)), Span::styled(fmt_num(dp), text)]));
    }
    for (k, v) in &h.resources {
        out.push(Line::from(vec![Span::styled(humanise(k) + " ", muted), Span::styled(fmt_num(*v), text)]));
    }
    let item = &h.in_hand;
    out.push(if item.is_empty() {
        Line::from(vec![Span::styled("◈ ", muted), Span::styled("empty hands", muted.add_modifier(Modifier::ITALIC))])
    } else {
        let it = if item.chars().count() > width.saturating_sub(10) { item.chars().take(width.saturating_sub(11)).collect::<String>() + "…" } else { item.clone() };
        Line::from(vec![Span::styled("◈ in hand ", muted), Span::styled(it, Style::default().fg(th.accent).add_modifier(Modifier::BOLD))])
    });
    out
}
