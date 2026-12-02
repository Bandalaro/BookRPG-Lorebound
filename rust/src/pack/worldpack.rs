//! World packs — mirror of python/rpgtui/pack/worldpack.py (spec: docs/features/world-packs.md).
//! snapshot (.genesis/ at end of setup) · rebuild (old campaigns: T0000 lines + GENESIS-GAP markers)
//! · build/pack (sealed JSON .lbworld) · read/unpack (new folder + PACK.md). Any implementation opens
//! any other's pack; the plaintext JSON is byte-identical across all three.
use crate::{pack::securepack, core::store};
use serde_json::{Map, Value};
use std::fs;
use std::path::{Path, PathBuf};

pub const GENESIS: &str = ".genesis";
/// /pack of a campaign with player-imported pictures (player-assets.md "Safety / rights"); python worldpack.ASSET_RIGHTS.
pub const ASSET_RIGHTS: &str = "Note: this campaign has imported pictures (ASSETS) — images from the internet may be copyrighted; you are responsible for what you share.";
const FORMAT: &str = "lorebound-world-pack";
const VERSION: i64 = 1;
const DROP: [&str; 10] = ["JOURNAL.md", "DICE.md", "AUDIT.md", "RETCON.md", "SCENES.md", "LEGACY.md",
                         "REFEREE.md", "RIPPLE.md", "SKILLLOG.md", "LOOK.md"]; // play logs + the run id, not world; + Phase 5: referee audit log, run ripple log, skill log; lpc-look.md: LOOK.md = that hero's LPC look (a pack's new hero starts fresh)
const PLAY_EXTRA: [&str; 5] = ["STATE.md", "THREADS.md", "CHRONICLE.md", "INDEX.md", "START-HERE.md"];
const MEMORY: [&str; 3] = ["KNOWLEDGE.md", "RELATIONSHIPS.md", "CHARACTER.md"];
pub const GAP: &str = "<!-- GENESIS-GAP: ";
const KEEP: [&str; 2] = ["CAMPAIGN.md", "CHARACTER.md"]; // rebuild keeps these even without T0000 stamps
// Unstamped lines can hide play-era facts, so every rebuild needs one GM review; pack waits on it.
const REVIEW: &str = "<!-- GENESIS-GAP: REVIEW: check every world file here for lines describing events from play and delete them; then delete this line -->";
const WS_A: [u8; 32] = [13, 160, 49, 50, 92, 238, 234, 151, 11, 191, 189, 180, 139, 168, 69, 13, 177, 183, 175, 20, 180, 46, 216, 119, 212, 111, 12, 53, 218, 114, 79, 104];
const WS_B: [u8; 32] = [197, 144, 139, 131, 63, 69, 226, 136, 117, 100, 108, 104, 241, 14, 74, 17, 55, 103, 53, 206, 106, 35, 186, 218, 121, 14, 168, 8, 200, 161, 157, 175];

const PACK_NOTE: &str = "# PACK — world loaded from a pack

| field | value |
|---|---|
| status | unclaimed |
| pack_name | {name} |

This campaign folder was unwrapped from a world pack. It holds another player's world as it was at the
end of setup, with no turns played. Start a NEW hero here (rpg-engine SKILL.md, \"Pack start\"):
run P3-P5 for the new hero, skip P2 and P5b, then the P6 re-init. `FORMER_HERO.md` is the original
player's hero: make them an ordinary NPC of this world. Set `status` to `claimed` when P6 finishes.
The app cleared STATE.md's hero rows (character_id, hero_age, resources, equipped, dp, conditions,
last_event): the former hero's coin, gear and items stay in FORMER_HERO.md, with that NPC. In P5 give the
NEW hero their own starting kit and resources from their own history and role, never the former hero's.
";
/// The former hero's rows in the pack's STATE.md: cleared on unpack so the new hero never inherits their kit.
const HERO_ROWS: [(&str, &str); 7] = [
    ("character_id", "unclaimed"),
    ("hero_age", "unclaimed"),
    ("resources", "none"),
    ("equipped", "main-hand=; off-hand=; body=; armor=; head=; accessory="),
    ("dp", "0"),
    ("conditions", "none"),
    ("last_event", "\"World loaded from a pack; the new hero has not arrived yet.\""),
];

/// STATE.md with the former hero's rows (only those it has) set to HERO_ROWS. Twin of python worldpack.unpack.
fn clear_hero(state: &str) -> String {
    let mut s = state.to_string();
    for (f, v) in HERO_ROWS {
        let has = s.lines().any(|l| l.trim_start().strip_prefix('|').map_or(false, |r| r.split('|').next().map_or(false, |c| c.trim() == f)));
        if has {
            s = crate::core::tools::patch_row(&s, f, v);
        }
    }
    s
}


pub fn pack_key() -> [u8; 32] {
    let a = std::hint::black_box(WS_A);
    let ws: [u8; 32] = std::array::from_fn(|i| a[i] ^ WS_B[i]);
    securepack::hmac_sha256(&ws, b"world-pack")
}

/// "TURNS/0001.md" / "TURNS/book-02/0051.md" -> turn number.
fn turn_no(rel: &str) -> Option<u32> {
    let r = rel.replace('\\', "/");
    let rest = r.strip_prefix("TURNS/")?;
    let rest = match rest.strip_prefix("book-") {
        Some(b) => {
            let (d, f) = b.split_once('/')?;
            if d.is_empty() || !d.bytes().all(|c| c.is_ascii_digit()) { return None; }
            f
        }
        None => rest,
    };
    let stem = rest.strip_suffix(".md")?;
    let stem = stem.strip_prefix('T').unwrap_or(stem); // older saves: TURNS/T0001.md
    if stem.is_empty() || !stem.bytes().all(|c| c.is_ascii_digit()) { return None; }
    stem.parse().ok()
}

/// Turn stamps in a line: 'T' + exactly 4 ASCII digits, not glued to letters/digits before, no 5th digit.
fn stamps(line: &str) -> Vec<u32> {
    let c: Vec<char> = line.chars().collect();
    let mut out = vec![];
    for i in 0..c.len() {
        if c[i] != 'T' || (i > 0 && c[i - 1].is_ascii_alphanumeric()) || i + 5 > c.len() { continue; }
        if c[i + 1..i + 5].iter().all(|d| d.is_ascii_digit()) && c.get(i + 5).map_or(true, |d| !d.is_ascii_digit()) {
            out.push(c[i + 1..i + 5].iter().collect::<String>().parse().unwrap_or(0));
        }
    }
    out
}

fn top_md(dir: &Path) -> Vec<PathBuf> {
    let mut v: Vec<PathBuf> = store::list(dir).into_iter().filter(|(n, d)| !d && n.ends_with(".md"))
        .map(|(n, _)| dir.join(n)).collect();
    v.sort();
    v
}

fn fname(p: &Path) -> String { p.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default() }

fn read_lossy(p: &Path) -> String { String::from_utf8_lossy(&store::read(p).unwrap_or_default()).into_owned() }

pub fn snapshot(game: &Path) -> bool {
    let dst = game.join(GENESIS);
    if store::exists(&dst) || !store::is_file(&game.join("CAMPAIGN.md")) { return false; }
    let tmp = game.join(format!("{GENESIS}.tmp"));
    let _ = store::remove_dir_all(&tmp);
    if store::create_dir_all(&tmp).is_err() { return false; }
    for p in top_md(game) { if let Ok(b) = store::read(&p) { let _ = store::write(&tmp.join(fname(&p)), b); } }
    store::rename(&tmp, &dst).is_ok()
}

/// App hook: the GM is about to write turn >= 1 -> freeze the world first.
pub fn snapshot_before_write(game: &Path, rel: &str) {
    if turn_no(rel).map_or(false, |n| n >= 1) { snapshot(game); }
}

/// Old campaign: write .genesis/ from live files. Returns the gap count.
pub fn rebuild(game: &Path) -> usize {
    if store::exists(&game.join(GENESIS)) { return gaps(game).len(); }
    let tmp = game.join(format!("{GENESIS}.tmp"));
    let _ = store::remove_dir_all(&tmp);
    if store::create_dir_all(&tmp).is_err() { return 0; }
    let mut n = 0;
    for p in top_md(game) {
        let name = fname(&p);
        if DROP.contains(&name.as_str()) || PLAY_EXTRA.contains(&name.as_str()) { continue; }
        let text = read_lossy(&p);
        // world files are written at setup, so they carry T0000 stamps; ops logs/recaps never do
        if !KEEP.contains(&name.as_str()) && !stamps(&text).contains(&0) { continue; }
        let memory = MEMORY.contains(&name.as_str()) || ["LOG", "RECORD", "REQUEST"].iter().any(|k| name.contains(k));
        let mut out: Vec<String> = vec![];
        if name == "CAMPAIGN.md" { out.push(REVIEW.to_string()); n += 1; }
        for line in text.split('\n') {
            if stamps(line).iter().any(|&t| t > 0) {
                if memory { continue; }
                let (body, cr) = match line.strip_suffix('\r') { Some(b) => (b, "\r"), None => (line, "") };
                out.push(format!("{GAP}{} -->{cr}", body.replace("-->", "- ->")));
                n += 1;
            } else {
                out.push(line.to_string());
            }
        }
        let _ = store::write(&tmp.join(&name), out.join("\n"));
    }
    let _ = store::rename(&tmp, &game.join(GENESIS));
    n
}

/// test 1c: /pack is code-only (no GM turn). An old campaign's rebuilt .genesis/ drops every GENESIS-GAP line (a
/// fact play rewrote: its start-of-game version is unknown) and the REVIEW marker. Returns how many lines went.
/// Twin: python worldpack.settle.
pub fn settle(game: &Path) -> usize {
    let g = game.join(GENESIS);
    let mut n = 0;
    if !store::is_dir(&g) { return 0; }
    for p in top_md(&g) {
        let text = read_lossy(&p);
        let lines: Vec<&str> = text.split('\n').collect();
        let keep: Vec<&str> = lines.iter().copied().filter(|l| !l.starts_with(GAP)).collect();
        if keep.len() != lines.len() {
            n += lines.len() - keep.len();
            let _ = store::write(&p, keep.join("\n").into_bytes());
        }
    }
    n
}

pub fn gaps(game: &Path) -> Vec<(String, usize)> {
    let g = game.join(GENESIS);
    let mut out = vec![];
    if !store::is_dir(&g) { return out; }
    for p in top_md(&g) {
        for (i, line) in read_lossy(&p).split('\n').enumerate() {
            if line.starts_with(GAP) { out.push((fname(&p), i + 1)); }
        }
    }
    out
}

fn name_of(files: &Map<String, Value>, fallback: &str) -> String {
    let camp = files.get("CAMPAIGN.md").and_then(|v| v.as_str()).unwrap_or("");
    for line in camp.lines() {
        if let Some(t) = line.strip_prefix("# ") {
            let t = t.trim();
            let t = t.strip_prefix("CAMPAIGN").unwrap_or(t);
            let t = t.trim_start_matches(|c: char| matches!(c, ' ' | '\t' | '—' | '–' | ':' | '-')).trim();
            return if t.is_empty() { fallback.to_string() } else { t.to_string() };
        }
    }
    fallback.to_string()
}

/// Plaintext pack JSON from .genesis/ (keys sorted, compact; byte-identical to Python/JS).
/// + GHOST_STORY.md from the LIVE save (ghost-hero.md; rec = an enshrined legend's hall record).
pub fn build(game: &Path, rec: Option<&Value>) -> Result<Vec<u8>, String> {
    let g = game.join(GENESIS);
    if !store::is_dir(&g) {
        return Err("no world snapshot: this campaign started before world packs existed, or setup hasn't finished yet".into());
    }
    let left = gaps(game).len();
    if left > 0 { return Err(format!("{left} world facts still need their start-of-game version (GENESIS-GAP)")); }
    let mut files = Map::new();
    for p in top_md(&g) {
        let n = fname(&p);
        if DROP.contains(&n.as_str()) { continue; }
        let key = if n == "CHARACTER.md" { "FORMER_HERO.md".to_string() } else { n };
        files.insert(key, Value::String(read_lossy(&p)));
    }
    files.insert(crate::social::ghost::key("story_doc"), Value::String(crate::social::ghost::story_doc(game, rec)));
    for doc in ["LINEAGE.md", "SUMMARIES.md"] {
        // world-lineage.md: the ledger + summaries from the LIVE save (callers append this run's chapter first)
        let text = store::read_to_string(&game.join(doc)).unwrap_or_default();
        if !text.is_empty() { files.insert(doc.to_string(), Value::String(text)); }
    }
    let name = name_of(&files, &fname(game));
    let mut doc = Map::new();
    doc.insert("files".into(), Value::Object(files));
    doc.insert("format".into(), Value::String(FORMAT.into()));
    doc.insert("name".into(), Value::String(name));
    doc.insert("version".into(), Value::from(VERSION));
    serde_json::to_vec(&Value::Object(doc)).map_err(|e| e.to_string())
}

pub fn pack(game: &Path) -> Result<PathBuf, String> {
    let out = game.parent().unwrap_or(game).join("packs").join(format!("{}.lbworld", fname(game)));
    let raw = build(game, None)?;
    fs::create_dir_all(out.parent().unwrap()).map_err(|e| e.to_string())?;
    fs::write(&out, securepack::seal(&raw, &pack_key())).map_err(|e| e.to_string())?;
    Ok(out)
}

fn ok_name(k: &str) -> bool {
    let Some(stem) = k.strip_suffix(".md") else { return false };
    let mut ch = stem.chars();
    ch.next().map_or(false, |c| c.is_ascii_alphanumeric() || c == '_')
        && ch.all(|c| c.is_ascii_alphanumeric() || matches!(c, '_' | '.' | '-'))
}

/// Open + validate. Err on wrong/damaged/unsupported file or unsafe file names.
pub fn read(path: &Path) -> Result<Map<String, Value>, String> {
    let bad = || format!("not a valid world pack: {}", fname(path));
    let raw = securepack::open(&fs::read(path).map_err(|_| bad())?, &pack_key()).ok_or_else(bad)?;
    let doc: Value = serde_json::from_slice(&raw).map_err(|_| bad())?;
    let Value::Object(doc) = doc else { return Err("not a world pack".into()) };
    if doc.get("format").and_then(|v| v.as_str()) != Some(FORMAT) || !doc.get("files").map_or(false, |f| f.is_object()) {
        return Err("not a world pack".into());
    }
    if doc.get("version").and_then(|v| v.as_i64()) != Some(VERSION) {
        return Err(format!("world pack version {} needs a newer app", doc.get("version").cloned().unwrap_or(Value::Null)));
    }
    for (k, v) in doc["files"].as_object().unwrap() {
        if !ok_name(k) || !v.is_string() { return Err(format!("bad file in pack: {k:?}")); }
    }
    Ok(doc)
}

pub fn slug(name: &str) -> String {
    let mut s = String::new();
    for c in name.to_lowercase().chars() {
        if c.is_ascii_lowercase() || c.is_ascii_digit() { s.push(c) } else if !s.ends_with('-') { s.push('-') }
    }
    let s: String = s.trim_matches('-').chars().take(48).collect();
    if s.is_empty() { "world".into() } else { s }
}

/// Unwrap into a NEW folder (never overwrites). Returns the game folder.
pub fn unpack(path: &Path, games_dir: &Path) -> Result<PathBuf, String> {
    let doc = read(path)?;
    let name = doc.get("name").and_then(|v| v.as_str()).unwrap_or("").to_string();
    let base = slug(&name);
    let (mut dst, mut i) = (games_dir.join(&base), 2);
    while dst.exists() { dst = games_dir.join(format!("{base}-{i}")); i += 1; }
    fs::create_dir_all(&dst).map_err(|e| e.to_string())?;
    for (k, v) in doc["files"].as_object().unwrap() {
        let v = v.as_str().unwrap_or("");
        let v = if k == "STATE.md" { clear_hero(v) } else { v.to_string() };
        fs::write(dst.join(k), v).map_err(|e| e.to_string())?;
    }
    let shown = if name.is_empty() { base.clone() } else { name };
    fs::write(dst.join("PACK.md"), PACK_NOTE.replace("{name}", &shown)).map_err(|e| e.to_string())?;
    fs::create_dir_all(dst.join("TURNS")).map_err(|e| e.to_string())?;
    Ok(dst)
}

pub fn list_packs(games_dir: &Path) -> Vec<PathBuf> {
    let mut v: Vec<PathBuf> = fs::read_dir(games_dir.join("packs")).map(|r| r.flatten().map(|e| e.path())
        .filter(|p| p.extension().map_or(false, |e| e == "lbworld")).collect()).unwrap_or_default();
    v.sort();
    v
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn worldpack_roundtrip() {
        let root = std::env::temp_dir().join(format!("lb-wp-{}", std::process::id()));
        let _ = fs::remove_dir_all(&root);
        let g = root.join("a-world");
        fs::create_dir_all(g.join("TURNS")).unwrap();
        fs::write(g.join("CAMPAIGN.md"), "# CAMPAIGN — Ash & Ember\n| rng_seed | 7 |\n").unwrap();
        fs::write(g.join("WORLD.md"), "Genesis world. “quotes” ok\n").unwrap();
        fs::write(g.join("CHARACTER.md"), "Hero A\n").unwrap();
        fs::write(g.join("JOURNAL.md"), "A's diary\n").unwrap();
        fs::write(g.join("STATE.md"), "| field | value |\n|---|---|\n| character_id | hero-a |\n| resources | taels=60 |\n| equipped | main-hand=iron jian |\n| position | location=x |\n").unwrap();
        fs::write(g.join("LOOK.md"), "# LOOK\n| hero | hair | hair_braid | - |\n").unwrap(); // lpc-look.md: the hero's look stays behind
        assert_eq!(turn_no("TURNS/0000.md"), Some(0));
        assert_eq!(turn_no("TURNS/book-02/0051.md"), Some(51));
        assert_eq!(turn_no("TURNS/T0087.md"), Some(87));
        assert_eq!(turn_no("TURNS/book-43/T2114.md"), Some(2114));
        assert_eq!(turn_no("TURNS/_SUMMARY.md"), None);
        assert_eq!(turn_no("WORLD.md"), None);
        snapshot_before_write(&g, "TURNS/0000.md");
        assert!(!g.join(GENESIS).exists());
        snapshot_before_write(&g, "TURNS/0001.md");
        fs::write(g.join("WORLD.md"), "A changed the world at T0001\n").unwrap();
        snapshot_before_write(&g, "TURNS/0002.md");
        assert!(read_lossy(&g.join(GENESIS).join("WORLD.md")).starts_with("Genesis"));
        let p = pack(&g).unwrap();
        let doc = read(&p).unwrap();
        assert_eq!(doc["name"], "Ash & Ember");
        let keys: Vec<&String> = doc["files"].as_object().unwrap().keys().filter(|k| *k != "GHOST_STORY.md").collect();
        assert_eq!(keys, ["CAMPAIGN.md", "FORMER_HERO.md", "STATE.md", "WORLD.md"]);
        let b = unpack(&p, &root).unwrap();
        assert_eq!(fname(&b), "ash-ember");
        let st = read_lossy(&b.join("STATE.md")); // the former hero's kit stays behind (pack start)
        assert!(st.contains("| resources | none |") && st.contains("| character_id | unclaimed |") && !st.contains("jian"), "{st}");
        assert!(st.contains("| position | location=x |") && !st.contains("hero_age"), "{st}");
        assert!(b.join("PACK.md").is_file() && b.join("TURNS").is_dir());
        assert_eq!(fname(&unpack(&p, &root).unwrap()), "ash-ember-2");
        let mut raw = fs::read(&p).unwrap();
        *raw.last_mut().unwrap() ^= 1;
        let bad = root.join("bad.lbworld");
        fs::write(&bad, &raw).unwrap();
        assert!(read(&bad).is_err());
        fs::write(&bad, securepack::seal(br#"{"files":{"../x.md":"boom"},"format":"lorebound-world-pack","name":"x","version":1}"#, &pack_key())).unwrap();
        assert!(read(&bad).is_err());
        // old campaign (CRLF lines like real Windows saves)
        let o = root.join("old-game");
        fs::create_dir_all(&o).unwrap();
        fs::write(o.join("CAMPAIGN.md"), "# CAMPAIGN — Old\n").unwrap();
        fs::write(o.join("NPCS.md"), "## npc:nella [T0000]\r\n| temper | warm [T0000] |\r\n| identity | artifactor; loc:merrow [T0316] |\r\n| @x | y | T0042 |\r\n").unwrap();
        fs::write(o.join("STATE.md"), "| last_turn | T0316 |\n").unwrap();
        fs::write(o.join("SYNC.md"), "| synced | T0042 |\n").unwrap(); // ops log: no T0000 -> dropped
        fs::write(o.join("CHARACTER.md"), "# CHARACTER — Rian\n| goal | climb [T0200] |\n").unwrap();
        assert_eq!(rebuild(&o), 3); // 2 gaps + 1 REVIEW
        assert!(!o.join(GENESIS).join("STATE.md").exists() && !o.join(GENESIS).join("SYNC.md").exists());
        assert_eq!(read_lossy(&o.join(GENESIS).join("CHARACTER.md")), "# CHARACTER — Rian\n");
        assert_eq!(gaps(&o), vec![("CAMPAIGN.md".to_string(), 1), ("NPCS.md".to_string(), 3), ("NPCS.md".to_string(), 4)]);
        assert!(build(&o, None).is_err());
        assert!(settle(&o) == 3 && gaps(&o).is_empty() && settle(&o) == 0); // test 1c: code drops what play rewrote
        assert!(!read_lossy(&o.join(GENESIS).join("NPCS.md")).contains("merrow") && build(&o, None).is_ok());
        assert_eq!(stamps("T0000 xT0001 T00012 [T0316]"), vec![0, 316]);
        let _ = fs::remove_dir_all(&root);
    }

    /// Parity hooks (no-ops unless env set):
    /// LB_WP_GAME + LB_WP_OUT: dump plaintext JSON · LB_WP_OPEN: a foreign pack must open ·
    /// LB_WP_SEAL: write a Rust-sealed pack for the others to open.
    #[test]
    fn worldpack_dump() {
        if let (Ok(g), Ok(o)) = (std::env::var("LB_WP_GAME"), std::env::var("LB_WP_OUT")) {
            fs::write(o, build(Path::new(&g), None).unwrap()).unwrap();
        }
        if let Ok(p) = std::env::var("LB_WP_OPEN") {
            assert!(read(Path::new(&p)).is_ok(), "foreign pack failed to open");
        }
        if let Ok(o) = std::env::var("LB_WP_SEAL") {
            fs::write(o, securepack::seal(br#"{"files":{"WORLD.md":"x"},"format":"lorebound-world-pack","name":"R","version":1}"#, &pack_key())).unwrap();
        }
    }
}
