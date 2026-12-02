//! Save cards for the Load Game screen (Hall of Saves), read straight from the campaign .md
//! files. Twin of python/rpgtui/core/saves.py. Read-only except `trash()`, which MOVES a campaign to
//! <games>/.trash/ (recoverable) — never deletes it.
use crate::ui::hud::{strip_tags, world_for, Hud};
use crate::core::validate::{map_get, md_fields};
use std::path::{Path, PathBuf};
use std::time::SystemTime;

pub struct SaveInfo {
    pub slug: String,
    pub path: PathBuf,
    /// CAMPAIGN title, else the H1 after "—", else the slug humanised
    pub title: String,
    pub hero: String,
    /// HUD info line: CHARACTER role/class/archetype, else life_state
    pub role: String,
    /// last_turn as a number (0 when unknown)
    pub turns: u64,
    pub world_date: String,
    /// life_state has the word dead or deceased -> a gravestone on the shelf
    pub dead: bool,
    /// §1.6 world id (book colour + preview background)
    pub world: &'static str,
    pub played: SystemTime,
    pub excerpt: String,
    /// a .md folder the app has not opened yet (no game.db): imported on load
    #[allow(dead_code)] // python shows it nowhere either; kept for parity + tests
    pub skill_save: bool,
}


/// First `# … — Name` heading's name part.
fn h1_name(path: &Path) -> String {
    crate::core::store::read_to_string(path)
        .ok()
        .and_then(|t| t.lines().find(|l| l.starts_with("# ")).and_then(|l| l.split_once('—').map(|(_, n)| n.trim().to_string())))
        .unwrap_or_default()
}

fn latest_turn(game: &Path) -> Option<PathBuf> {
    let list = |dir: PathBuf| -> Vec<PathBuf> {
        crate::core::store::list_paths(&dir).into_iter().filter(|p| p.extension().map_or(false, |x| x == "md")).collect()
    };
    let mut turns = list(game.join("TURNS"));
    if turns.is_empty() {
        for (name, _) in crate::core::store::list(game) {
            if name.starts_with("book-") {
                turns.extend(list(game.join(name).join("TURNS")));
            }
        }
    }
    turns.sort();
    turns.pop()
}

fn excerpt(turn: Option<PathBuf>, limit: usize) -> String {
    let Some(text) = turn.and_then(|t| crate::core::store::read_to_string(&t).ok()) else { return String::new() };
    // drop fenced code, keep plain prose paragraphs (skip headings/tables/lists/quotes/ops)
    let mut cleaned = String::new();
    let mut fence = false;
    for line in text.lines() {
        if line.trim_start().starts_with("```") {
            fence = !fence;
            continue;
        }
        if !fence {
            cleaned.push_str(line);
            cleaned.push('\n');
        }
    }
    let paras: Vec<String> = cleaned
        .split("\n\n")
        .map(|p| p.trim().to_string())
        .filter(|p| !p.is_empty() && !["#", "|", "-", ">", "<!--", "*[", "`"].iter().any(|s| p.starts_with(s)))
        .collect();
    let prose: String = paras[paras.len().saturating_sub(3)..].join(" ").replace(['*', '_', '`'], "").replace('\n', " ");
    let n = prose.chars().count();
    if n > limit {
        format!("…{}", prose.chars().skip(n - limit).collect::<String>())
    } else {
        prose
    }
}

pub fn scan(games_dir: &str) -> Vec<SaveInfo> {
    let mut out = Vec::new();
    let Ok(rd) = std::fs::read_dir(games_dir) else { return out };
    for e in rd.flatten() {
        let d = e.path();
        // a campaign with a game.db plays from it (the router reads through it), else the skill's .md folder
        if !d.is_dir() || e.file_name().to_string_lossy().starts_with('.') || !crate::core::store::is_file(&d.join("STATE.md")) {
            continue;
        }
        let st = md_fields(&d.join("STATE.md"));
        let g = |m: &[(String, String)], k: &str| strip_tags(map_get(m, k).unwrap_or(""));
        let h = Hud::load(&d); // the same read the play HUD uses (python: hud.read)
        let life = g(&st, "life_state");
        out.push(SaveInfo {
            hero: if h.hero.is_empty() { h1_name(&d.join("CHARACTER.md")) } else { h.hero.clone() },
            title: h.title.clone(),
            role: h.info.clone(),
            turns: h.turn().trim_start_matches('T').parse().unwrap_or(0),
            world_date: h.world_date.split(';').next().unwrap_or("").trim().trim_end_matches('.').trim().to_string(),
            dead: crate::ui::hallart::is_dead(&life) || !crate::pack::legacy::writable(&d).is_empty(), // + a sealed run (legacy-ironman.md)
            world: world_for(&d),
            played: crate::core::store::modified(&d.join("STATE.md")).unwrap_or(SystemTime::UNIX_EPOCH),
            skill_save: !crate::core::store::is_save(&d),
            excerpt: excerpt(latest_turn(&d), 420),
            slug: e.file_name().to_string_lossy().into_owned(),
            path: d,
        });
    }
    out.sort_by(|a, b| b.played.cmp(&a.played));
    out
}

/// Move a campaign to <games>/.trash/<slug>-<unix> (recoverable). Returns the new path.
pub fn trash(s: &SaveInfo) -> std::io::Result<PathBuf> {
    let stamp = SystemTime::now().duration_since(SystemTime::UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0);
    let dir = s.path.parent().unwrap_or(Path::new(".")).join(".trash");
    std::fs::create_dir_all(&dir)?;
    let dst = dir.join(format!("{}-{stamp}", s.slug));
    crate::core::store::close_dir(&s.path); // Windows cannot move a folder with an open game.db
    std::fs::rename(&s.path, &dst)?;
    Ok(dst)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn scan_and_trash() {
        let root = std::env::temp_dir().join(format!("lb-saves-{}", std::process::id()));
        let g = root.join("ember-road");
        std::fs::create_dir_all(g.join("TURNS")).unwrap();
        std::fs::write(g.join("STATE.md"), "# STATE\n| field | value |\n|---|---|\n| last_turn | T0012 |\n| world_date | 3 Frostmonth |\n| scene | The ferry; storm rising |\n| life_state | alive |\n").unwrap();
        std::fs::write(g.join("CHARACTER.md"), "# CHARACTER — Mara Quill\n").unwrap();
        std::fs::write(g.join("CAMPAIGN.md"), "| field | value |\n|---|---|\n| genre | Low fantasy; river trade |\n| content_rating | standard |\n").unwrap();
        let d = root.join("silent");
        std::fs::create_dir_all(&d).unwrap();
        std::fs::write(d.join("STATE.md"), "last_turn: 0128\nlife_state: Deceased at the orchard\n").unwrap();
        std::fs::write(d.join("CAMPAIGN.md"), "title: The Silent Orchard\ngenre: horror\n").unwrap();
        std::fs::write(d.join("CHARACTER.md"), "# CHARACTER — Ada\nname: Ada Thorne\nrole: archivist\n").unwrap();
        let s = scan(root.to_str().unwrap());
        let o = s.iter().find(|x| x.slug == "silent").unwrap();
        assert_eq!((o.title.as_str(), o.hero.as_str(), o.role.as_str(), o.turns, o.dead, o.world), ("The Silent Orchard", "Ada Thorne", "archivist", 128, true, "horror"));
        std::fs::remove_dir_all(&d).unwrap();
        std::fs::write(g.join("TURNS/0012.md"), "# T0012\n| op | x |\n\nRain lashes the deck.\n\nThe ferryman looks away.\n").unwrap();
        std::fs::create_dir_all(root.join("notes")).unwrap();
        let s = scan(root.to_str().unwrap());
        assert_eq!(s.len(), 1);
        assert_eq!((s[0].title.as_str(), s[0].turns, s[0].dead), ("Ember Road", 12, false));
        assert_eq!((s[0].hero.as_str(), s[0].world_date.as_str()), ("Mara Quill", "3 Frostmonth"));
        assert!(s[0].excerpt.contains("ferryman") && !s[0].excerpt.contains("op"));
        let moved = trash(&s[0]).unwrap();
        assert!(moved.is_dir() && !g.exists() && scan(root.to_str().unwrap()).is_empty());
        let _ = std::fs::remove_dir_all(root);
    }
}
