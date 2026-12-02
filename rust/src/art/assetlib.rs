//! Per-campaign library of player-imported pixel art (docs/features/player-assets.md, "Library").
//! Twin of python/rpgtui/art/assetlib.py — same bytes on disk:
//!   <campaign>/ASSETS/<id>.json  (pixelate::dumps)   +   <campaign>/ASSETS.md  | id | tag | target | caption | size | source | added |
//! tag = hero | outfit:<slot> | item | weapon | background | scene | npc | skill ("item:Sword" splits into tag +
//! target). Target matching ignores case/punctuation/entity prefix ("Castle Wolf" == "place:castle-wolf").
#![allow(dead_code)] // Phase 2 (UI) wires these in

use crate::art::pixelate::{self, Asset, Picture};

use std::path::Path;

pub const KINDS: [&str; 8] = ["hero", "outfit", "item", "weapon", "background", "scene", "npc", "skill"];
const PREFIXES: [&str; 12] =
    ["place", "loc", "location", "npc", "item", "weapon", "node", "skill", "faction", "pc", "char", "scene"];
const HEAD: &str = "# ASSETS\n\nPlayer-imported pixel art for this campaign (art in ASSETS/<id>.json; presentation only).\n\n| id | tag | target | caption | size | source | added |\n|---|---|---|---|---|---|---|\n";

#[derive(Clone, Debug, PartialEq, Default)]
pub struct Entry {
    pub id: String,
    pub tag: String,
    pub target: String,
    pub caption: String,
    pub size: String,
    pub source: String,
    pub added: String,
}

impl Entry {
    fn cells(&self) -> [&str; 7] {
        [&self.id, &self.tag, &self.target, &self.caption, &self.size, &self.source, &self.added]
    }
}

pub fn slug(s: &str) -> String {
    let mut out = String::new();
    let mut dash = false;
    for c in s.chars().flat_map(char::to_lowercase) {
        if c.is_ascii_alphanumeric() {
            out.push(c);
            dash = false;
        } else if !out.is_empty() && !dash {
            out.push('-');
            dash = true;
        }
    }
    let t: String = out.trim_matches('-').chars().take(48).collect();
    t.trim_matches('-').to_string()
}

pub fn norm_target(t: &str) -> String {
    let t = t.trim();
    match t.split_once(':') {
        Some((head, rest)) if PREFIXES.contains(&head.trim().to_lowercase().as_str()) => slug(rest),
        _ => slug(t),
    }
}

/// -> (stored tag, target); Err for unknown kinds / missing target or outfit slot.
pub fn parse_tag(tag: &str, target: &str) -> Result<(String, String), String> {
    let (kind, sub) = tag.trim().split_once(':').unwrap_or((tag.trim(), ""));
    let (kind, sub) = (kind.trim().to_lowercase(), sub.trim());
    if !KINDS.contains(&kind.as_str()) {
        return Err(format!("tag must be one of {}", KINDS.join(", ")));
    }
    let mut target = target.trim().to_string();
    if kind == "outfit" {
        if slug(sub).is_empty() {
            return Err("outfit needs a slot, e.g. outfit:head".into());
        }
        return Ok((format!("outfit:{}", slug(sub)), if target.is_empty() { "hero".into() } else { target }));
    }
    if !sub.is_empty() && target.is_empty() {
        target = sub.to_string();
    }
    if kind != "hero" && target.is_empty() {
        return Err(format!("{kind} needs a target (what it belongs to)"));
    }
    Ok((kind, target))
}

/// pixelate target for a stored tag.
pub fn target_of(tag: &str) -> &'static str {
    match tag.split(':').next().unwrap_or("") {
        "hero" => "hero",
        "outfit" | "npc" => "rig",
        "item" | "weapon" | "skill" => "item",
        _ => "background",
    }
}

fn cell(s: &str) -> String {
    s.replace('|', "/").split_whitespace().collect::<Vec<_>>().join(" ")
}

/// UTC date YYYY-MM-DD (civil-from-days).
pub fn today() -> String {
    let secs = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0);
    let z = (secs / 86400) as i64 + 719468;
    let era = z.div_euclid(146097);
    let doe = z - era * 146097;
    let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    let y = yoe + era * 400 + i64::from(m <= 2);
    format!("{y:04}-{m:02}-{d:02}")
}

fn atomic(p: &Path, text: &str) -> Result<(), String> {
    crate::core::store::write_atomic(p, text).map_err(|e| e.to_string()) // disk: temp + rename; game.db: one transaction
}

pub fn entries(game_dir: &Path) -> Vec<Entry> {
    let Ok(text) = crate::core::store::read_to_string(&game_dir.join("ASSETS.md")) else { return vec![] };
    text.lines()
        .map(str::trim)
        .filter(|l| l.starts_with('|'))
        .filter_map(|l| {
            let c: Vec<String> = l.trim_matches('|').split('|').map(|s| s.trim().to_string()).collect();
            if c.len() != 7 || c[0] == "id" || c[0].is_empty() || c[0].starts_with("---") {
                return None;
            }
            let mut it = c.into_iter();
            let mut n = || it.next().unwrap();
            Some(Entry { id: n(), tag: n(), target: n(), caption: n(), size: n(), source: n(), added: n() })
        })
        .collect()
}

fn write_index(game_dir: &Path, rows: &[Entry]) -> Result<(), String> {
    let mut s = HEAD.to_string();
    for r in rows {
        s += &format!("| {} |\n", r.cells().iter().map(|c| cell(c)).collect::<Vec<_>>().join(" | "));
    }
    atomic(&game_dir.join("ASSETS.md"), &s)
}

fn write_art(game_dir: &Path, id: &str, a: &Asset) -> Result<(), String> {
    atomic(&game_dir.join("ASSETS").join(format!("{id}.json")), &(pixelate::dumps(a) + "\n"))
}

/// New library entry -> its id (slug of tag + target, -2/-3.. when taken). added = None -> today (UTC).
pub fn add(game_dir: &Path, a: &Asset, tag: &str, target: &str, caption: &str, source: &str, added: Option<&str>) -> Result<String, String> {
    let (tag, target) = parse_tag(tag, target)?;
    let mut rows = entries(game_dir);
    let base = Some(slug(&format!("{tag} {}", norm_target(&target)))).filter(|s| !s.is_empty()).unwrap_or("asset".into());
    let (mut id, mut n) = (base.clone(), 1);
    while rows.iter().any(|r| r.id == id) {
        n += 1;
        id = format!("{base}-{n}");
    }
    write_art(game_dir, &id, a)?;
    rows.push(Entry {
        id: id.clone(),
        tag,
        target,
        caption: caption.into(),
        size: format!("{}x{}", a.w, a.h),
        source: source.into(),
        added: added.map_or_else(today, str::to_string),
    });
    write_index(game_dir, &rows)?;
    Ok(id)
}

pub fn replace(game_dir: &Path, id: &str, a: &Asset, caption: Option<&str>, source: Option<&str>, added: Option<&str>) -> Result<bool, String> {
    let mut rows = entries(game_dir);
    let Some(r) = rows.iter_mut().find(|r| r.id == id) else { return Ok(false) };
    write_art(game_dir, id, a)?;
    r.size = format!("{}x{}", a.w, a.h);
    r.added = added.map_or_else(today, str::to_string);
    if let Some(c) = caption {
        r.caption = c.into();
    }
    if let Some(s) = source {
        r.source = s.into();
    }
    write_index(game_dir, &rows)?;
    Ok(true)
}

pub fn remove(game_dir: &Path, id: &str) -> Result<bool, String> {
    let rows = entries(game_dir);
    let keep: Vec<Entry> = rows.iter().filter(|r| r.id != id).cloned().collect();
    if keep.len() == rows.len() {
        return Ok(false);
    }
    write_index(game_dir, &keep)?;
    let _ = crate::core::store::remove_file(&game_dir.join("ASSETS").join(format!("{id}.json")));
    Ok(true)
}

/// Newest entry with this tag (and target, if given).
pub fn find(game_dir: &Path, tag: &str, target: &str) -> Option<Entry> {
    let (kind, sub) = tag.trim().split_once(':').unwrap_or((tag.trim(), ""));
    let kind = kind.trim().to_lowercase();
    let (want_tag, want) = if kind == "outfit" {
        (format!("outfit:{}", slug(sub)), if target.trim().is_empty() { String::new() } else { norm_target(target) })
    } else {
        (kind, norm_target(if target.is_empty() { sub } else { target }))
    };
    entries(game_dir).into_iter().rev().find(|r| r.tag == want_tag && (want.is_empty() || norm_target(&r.target) == want))
}

pub fn load(game_dir: &Path, id: &str) -> Option<Asset> {
    serde_json::from_str(&crate::core::store::read_to_string(&game_dir.join("ASSETS").join(format!("{id}.json"))).ok()?).ok()
}

/// Convert for the tag's size and add to the library -> id.
pub fn import_picture(game_dir: &Path, pic: &Picture, tag: &str, target: &str, caption: &str, source: &str) -> Result<String, String> {
    let (t, _) = parse_tag(tag, target)?;
    let a = pixelate::convert(pic, target_of(&t))?;
    add(game_dir, &a, tag, target, caption, source, None)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::fs;

    #[test]
    fn assetlib_names_and_tags() {
        assert_eq!(slug("  Castle  Wolf! "), "castle-wolf");
        assert_eq!(slug("Café"), "caf");
        assert_eq!(slug("!!"), "");
        assert_eq!(norm_target("place:Castle Wolf"), "castle-wolf");
        assert_eq!(norm_target("Castle  Wolf"), "castle-wolf");
        assert_eq!(norm_target("Note: the key"), "note-the-key");
        assert_eq!(parse_tag("Item:Rope", "").unwrap(), ("item".into(), "Rope".into()));
        assert_eq!(parse_tag("hero", "").unwrap(), ("hero".into(), "".into()));
        assert_eq!(parse_tag("outfit:Torso", "Mara").unwrap(), ("outfit:torso".into(), "Mara".into()));
        for (t, g) in [("dragon", "x"), ("item", ""), ("outfit", "hero"), ("npc", " ")] {
            assert!(parse_tag(t, g).is_err(), "{t}");
        }
        assert_eq!((target_of("outfit:head"), target_of("scene"), target_of("skill")), ("rig", "background", "item"));
        let d = today();
        assert!(d.len() == 10 && d.starts_with("20"), "{d}");
    }

    /// Same op sequence as python assetlib.script -> the same ASSETS.md bytes (vectors "library").
    #[test]
    fn assetlib_round_trip_matches_python() {
        let v: serde_json::Value =
            serde_json::from_str(include_str!("../../../python/rpgtui/data/pixelate_vectors.json")).unwrap();
        let c = v["cases"].as_array().unwrap();
        let get = |i: usize| -> Asset { serde_json::from_value(c[i]["asset"].clone()).unwrap() };
        let (item, bg, hero) = (get(3), get(10), get(0));
        let dir = std::env::temp_dir().join(format!("assetlib_test_{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        let g = dir.as_path();
        let d = Some("2026-11-20");
        let a = add(g, &bg, "background", "Castle Wolf", "wolf-head banner | grey walls", "url:example.com", d).unwrap();
        let b = add(g, &hero, "hero", "", "my look", "file", d).unwrap();
        let cc = add(g, &item, "weapon:Moon Blade", "", "", "clipboard", d).unwrap();
        let e = add(g, &bg, "background", "place:castle-wolf", "night", "file", d).unwrap();
        let f = add(g, &hero, "outfit:Head", "", "iron helm", "file", d).unwrap();
        assert_eq!(
            [a.as_str(), &b, &cc, &e, &f],
            ["background-castle-wolf", "hero", "weapon-moon-blade", "background-castle-wolf-2", "outfit-head-hero"]
        );
        assert_eq!(find(g, "background", "CASTLE WOLF").unwrap().id, e);
        assert_eq!(find(g, "background:castle-wolf", "").unwrap().id, e);
        assert_eq!(find(g, "hero", "").unwrap().id, b);
        assert_eq!(find(g, "weapon", "moon blade").unwrap().id, cc);
        assert!(find(g, "item", "moon blade").is_none());
        assert_eq!(find(g, "outfit:head", "").unwrap().id, f);
        assert!(find(g, "outfit:legs", "").is_none());
        assert!(remove(g, &e).unwrap() && !remove(g, &e).unwrap());
        assert_eq!(find(g, "background", "Castle Wolf").unwrap().id, a);
        assert!(replace(g, &cc, &item, Some("moonlit"), None, d).unwrap());
        assert!(!replace(g, "nope", &item, None, None, d).unwrap());
        assert_eq!(load(g, &cc).unwrap(), item);
        assert!(load(g, &e).is_none());
        assert_eq!(fs::read_to_string(g.join("ASSETS").join(format!("{cc}.json"))).unwrap(), pixelate::dumps(&item) + "\n");
        let text = fs::read_to_string(g.join("ASSETS.md")).unwrap();
        assert_eq!(text, v["library"].as_str().unwrap());
        assert_eq!(entries(g).len(), 4);
        let _ = fs::remove_dir_all(&dir);
    }
}
