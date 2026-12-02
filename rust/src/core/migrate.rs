//! engine_version 0.10 -> 0.11 save migration (docs/features/migration-0-11.md; skill-side ledger
//! skills/rpg-migrate/references/MIGRATIONS.md). Twin of python/rpgtui/core/migrate.py, pinned by
//! data/migrate_vectors.json. Runs on every Load (store::open_campaign) and on a plain .md folder. Backup first,
//! additive only (creates what is absent, never rewrites or deletes player content); the engine_version stamp last.
use serde_json::Value;
use std::path::{Path, PathBuf};
use std::sync::OnceLock;

fn d() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/migrate.json")).expect("migrate.json"))
}

/// The data files `@file.json:key` heads point at (the modules' own create headers).
fn data(f: &str) -> Value {
    let s = match f {
        "skillfx.json" => include_str!("../../../python/rpgtui/data/skillfx.json"),
        "rewards.json" => include_str!("../../../python/rpgtui/data/rewards.json"),
        "ascend.json" => include_str!("../../../python/rpgtui/data/ascend.json"),
        "trials.json" => include_str!("../../../python/rpgtui/data/trials.json"),
        "karma.json" => include_str!("../../../python/rpgtui/data/karma.json"),
        "learning.json" => include_str!("../../../python/rpgtui/data/learning.json"),
        "mutations.json" => include_str!("../../../python/rpgtui/data/mutations.json"),
        "power_profiles.json" => include_str!("../../../python/rpgtui/data/power_profiles.json"),
        "skillatoms.json" => include_str!("../../../python/rpgtui/data/skillatoms.json"),
        _ => panic!("migrate.json names an unknown data file: {f}"),
    };
    serde_json::from_str(s).expect(f)
}

fn s(v: &Value) -> String {
    v.as_str().unwrap_or("").to_string()
}

fn num(v: &Value) -> String {
    v.as_i64().map(|n| n.to_string()).or_else(|| v.as_f64().map(|f| f.to_string())).unwrap_or_default()
}

fn rf(h: &str) -> String {
    let Some(r) = h.strip_prefix('@') else { return h.to_string() };
    let (f, path) = r.split_once(':').unwrap_or((r, ""));
    let mut v = data(f);
    for k in path.split('.') {
        v = v[k].clone();
    }
    s(&v)
}

fn read(root: &Path, rel: &str) -> Option<String> {
    crate::core::store::read(&root.join(rel)).ok().map(|b| String::from_utf8_lossy(&b).into_owned())
}

fn cells(line: &str) -> Vec<String> {
    line.trim().trim_matches('|').split('|').map(|c| c.trim().to_lowercase()).collect()
}

/// The first `| key | value |` row or `key: value` line; None = no such field, "" = blank.
pub fn field(text: &str, key: &str) -> Option<String> {
    for ln in text.split('\n') {
        let ln = ln.trim();
        if ln.starts_with('|') {
            let c: Vec<&str> = ln.trim_matches('|').split('|').map(str::trim).collect();
            if c[0] == key {
                return Some(c.get(1).copied().unwrap_or("").to_string());
            }
        } else if let Some(rest) = ln.strip_prefix(key) {
            if let Some(v) = rest.trim_start().strip_prefix(':') {
                return Some(v.trim().to_string());
            }
        }
    }
    None
}

fn ver(v: &str) -> Option<Vec<u64>> {
    v.split('.').map(|x| if !x.is_empty() && x.bytes().all(|b| b.is_ascii_digit()) { x.parse().ok() } else { None }).collect()
}

/// The MIGRATIONS.md HALT taxonomy for a STATE engine_version (+ "hop" = the one known hop applies).
pub fn status_of(v: Option<&str>) -> &'static str {
    let cur = crate::core::validate::ENGINE_VERSION;
    match v {
        None => "absent",
        Some("") => "blank",
        Some(x) if x == cur => "current",
        Some(x) if x == d()["from"] => "hop",
        Some(x) => match (ver(x), ver(cur)) {
            (Some(a), Some(b)) if a > b => "newer",
            _ => "unlisted",
        },
    }
}

pub fn status(root: &Path) -> (&'static str, String) {
    let v = read(root, "STATE.md").and_then(|t| field(&t, "engine_version"));
    (status_of(v.as_deref()), v.unwrap_or_default())
}

/// The file already has this table: its '## ' heading, or (a head with no heading) its header row.
fn has(text: &str, head: &str) -> bool {
    let lines: Vec<&str> = text.split('\n').map(str::trim).collect();
    let h: Vec<&str> = head.split('\n').map(str::trim).filter(|l| !l.is_empty()).collect();
    if let Some(sec) = h.iter().find(|l| l.starts_with("## ")) {
        return lines.iter().any(|l| l.to_lowercase() == sec.to_lowercase());
    }
    let row = cells(h.iter().find(|l| l.starts_with('|')).copied().unwrap_or(""));
    lines.iter().any(|l| l.starts_with('|') && cells(l) == row)
}

/// Append in the file's own line ending (CRLF kept).
fn add(text: &str, more: &str) -> String {
    let nl = if text.contains("\r\n") { "\r\n" } else { "\n" };
    let mut t = text.to_string();
    if !t.is_empty() && !t.ends_with('\n') {
        t.push_str(nl);
    }
    t + &more.replace('\n', nl)
}

fn patch(text: &str, key: &str, value: &str) -> String {
    let crlf = text.contains("\r\n");
    let out = crate::core::tools::patch_row(&text.replace("\r\n", "\n"), key, value);
    if crlf { out.replace('\n', "\r\n") } else { out }
}

/// skillfx's GENRE SCALE (skillfx.rs `scale`, private there): profile tier x ladder_mult^realm; derived -> keyword.
fn scale(root: &Path, pr: &Value, rl: i64) -> Value {
    let sa = data("skillatoms.json");
    let sc = &sa["scale"];
    let t = s(&pr["power"]);
    if pr["derived"] == Value::Bool(true) || sc["tiers"].get(t.as_str()).is_none() {
        let c = crate::core::records::state_map_text(&read(root, "CAMPAIGN.md").unwrap_or_default());
        let g = |k: &str| c.iter().find(|(x, _)| x == k).map(|(_, v)| v.clone()).unwrap_or_default();
        return crate::power::skillatoms::scale_for(&format!("{} {}", g("genre_lens"), g("genre")), rl);
    }
    let row = &sc["tiers"][t.as_str()];
    let m = sc["ladder_mult"].as_i64().unwrap_or(1).pow(rl.clamp(0, sc["max_step"].as_i64().unwrap_or(0)) as u32);
    serde_json::json!({"tier": t, "factor": row["factor"].as_i64().unwrap_or(1) * m, "unit": row["unit"]})
}

/// POWER.md: the profile the save runs at from now on (lens, effective scale, realm, role map, pool roles).
pub fn power_doc(root: &Path) -> String {
    let pp = data("power_profiles.json");
    let none = s(&d()["power"]["none"]);
    let (st, camp) = (read(root, "STATE.md").unwrap_or_default(), read(root, "CAMPAIGN.md").unwrap_or_default());
    let pf = crate::power::power::profile_of(root);
    let rl = crate::power::ascend::realm(root);
    let sc = scale(root, &pf, rl);
    let words: Vec<String> = if crate::core::store::is_file(&root.join("CHARACTER.md")) {
        crate::items::charsheet::parse(root).attributes.into_iter().map(|a| a.name).collect()
    } else {
        Vec::new()
    };
    let mut rm: Vec<(String, String)> = Vec::new();
    for w in &words {
        for r in crate::power::power::role_of(w, &words, Some(&pf)) {
            if !rm.iter().any(|(x, _)| *x == r) {
                rm.push((r, w.clone()));
            }
        }
    }
    let canon: Vec<String> = pp["role_canon"].as_array().into_iter().flatten().map(|p| s(&p[0])).collect();
    let rmap: Vec<String> = canon.iter().filter_map(|r| rm.iter().find(|(x, _)| x == r).map(|(_, w)| format!("{r}={w}"))).collect();
    let tracks = crate::ui::hud::parse_tracks(&field(&st, "tracks").unwrap_or_default(), &field(&camp, "tracks").unwrap_or_default());
    let mut pools: Vec<(String, String)> = tracks.iter().filter(|t| t.value.is_some())
        .map(|t| (t.name.clone(), crate::power::power::pool_role(&t.name, Some(&pf)))).filter(|x| !x.1.is_empty()).collect();
    if pools.is_empty() {
        pools = pp["pool_roles"].as_array().into_iter().flatten().map(s)
            .filter_map(|r| pf["pools"][r.as_str()].as_str().map(|w| (w.to_string(), r.clone()))).collect();
    }
    let or_none = |v: String| if v.is_empty() { none.clone() } else { v };
    let rows = [
        ("profile", if s(&pf["lens"]).is_empty() { "derived".to_string() } else { s(&pf["lens"]) }),
        ("tier", s(&sc["tier"])),
        ("scale", format!("x{} {}", num(&sc["factor"]), s(&sc["unit"]))),
        ("realm", rl.to_string()),
        ("role_map", or_none(rmap.join(", "))),
        ("pool_roles", or_none(pools.iter().map(|(w, r)| format!("{w}={r}")).collect::<Vec<_>>().join(", "))),
        ("from", s(&d()["from"])),
        ("turn", or_none(field(&st, "last_turn").unwrap_or_default())),
    ];
    let mut out = s(&d()["power"]["head"]);
    for (k, v) in rows {
        out += &format!("| {k} | {} |\n", v.split_whitespace().collect::<Vec<_>>().join(" ").replace('|', "/"));
    }
    out
}

/// The writes the hop makes (a pure read; STATE.md last).
pub fn plan(root: &Path) -> Vec<(String, String)> {
    let mut out = Vec::new();
    for f in d()["files"].as_array().into_iter().flatten() {
        let rel = s(&f["file"]);
        let heads: Vec<String> = f["heads"].as_array().into_iter().flatten().map(|h| rf(&s(h))).collect();
        let old = read(root, &rel);
        let new = match &old {
            None => {
                let mut n = if f["base"].is_string() { rf(&s(&f["base"])) } else { format!("# {}\n", rel.trim_end_matches(".md").to_uppercase()) };
                for h in &heads {
                    if !has(&n, h) {
                        n += h;
                    }
                }
                n
            }
            Some(o) => heads.iter().fold(o.clone(), |n, h| if has(&n, h) { n } else { add(&n, h) }),
        };
        if old.as_deref() != Some(new.as_str()) {
            out.push((rel, new));
        }
    }
    let pf = s(&d()["power"]["file"]);
    if read(root, &pf).is_none() {
        out.push((pf, power_doc(root)));
    }
    out.push(("STATE.md".into(), patch(&read(root, "STATE.md").unwrap_or_default(), "engine_version", crate::core::validate::ENGINE_VERSION)));
    out
}

fn folder_backup(dir: &Path) -> std::io::Result<PathBuf> {
    let tag = s(&d()["backup_tag"]);
    let base = dir.join(".backup");
    let mut keep = base.join(format!("{tag}-{}", crate::core::store::stamp()));
    let mut n = 1;
    while keep.exists() {
        keep = base.join(format!("{tag}-{}-{n}", crate::core::store::stamp()));
        n += 1;
    }
    for (rel, p) in crate::core::store::folder_files(dir) {
        let dst = keep.join(&rel);
        std::fs::create_dir_all(dst.parent().unwrap_or(&keep))?;
        std::fs::copy(&p, &dst)?;
    }
    Ok(keep)
}

#[derive(Debug, Default)]
pub struct Report {
    pub state: &'static str,
    pub from: String,
    pub to: String,
    pub backup: String,
    pub wrote: Vec<String>,
}

/// The one-line Load notice after a hop (meta `migrated`), shown once per save (meta `migrated_shown`); else, after a
/// failed hop (meta `migrate_error`), the failure notice, shown once per error (meta `migrate_error_shown`). Python
/// migrate.load_notice.
pub fn load_notice(root: &Path) -> Option<String> {
    let save = crate::core::store::save_of(root)?;
    if let Some(m) = save.meta("migrated").filter(|m| !m.is_empty()) {
        if save.meta("migrated_shown").is_some() {
            return None;
        }
        let _ = save.set_meta("migrated_shown", Some("1"));
        return Some(format!("Save migrated to {} (backup: .backup/{}).", m.rsplit("->").next().unwrap_or(&m),
                            save.meta("migrated_backup").unwrap_or_else(|| "?".into())));
    }
    let e = save.meta("migrate_error").filter(|e| !e.is_empty())?;
    if save.meta("migrate_error_shown").as_deref() == Some(e.as_str()) {
        return None;
    }
    let _ = save.set_meta("migrate_error_shown", Some(&e));
    Some(error_notice(&e))
}

/// The failed-hop notice: the error's first line, cut to 120 chars. Python migrate.error_notice.
pub fn error_notice(err: &str) -> String {
    let mut short = err.trim().lines().next().unwrap_or("").trim().to_string();
    if short.chars().count() > 120 {
        short = short.chars().take(119).collect::<String>() + "…";
    }
    format!("Save could not be upgraded to {}; it loaded unchanged (your files are safe). Details: {short}",
            crate::core::validate::ENGINE_VERSION)
}

/// Apply the hop when the save is 0.10; every other state is a backup-free no-op (MIGRATIONS.md HALT rows).
pub fn migrate(root: &Path) -> Result<Report, String> {
    let (st, v) = status(root);
    let cur = crate::core::validate::ENGINE_VERSION;
    let mut rep = Report { state: st, from: v.clone(), to: if st == "hop" { cur.to_string() } else { v.clone() }, ..Default::default() };
    if st != "hop" {
        return Ok(rep);
    }
    let ch = plan(root);
    let keep = if let Some(save) = crate::core::store::save_of(root) {
        let bk = crate::core::store::backup(&save, &s(&d()["backup_tag"]))?;
        // outside the game-*.db rotation (BACKUP_KEEP): never pruned
        let keep = bk.with_file_name(format!("keep-{}", bk.file_name().map(|x| x.to_string_lossy().into_owned()).unwrap_or_default()));
        std::fs::rename(&bk, &keep).map_err(|x| x.to_string())?;
        save.tx(|c| {
            for (rel, txt) in &ch {
                crate::core::store::put_on(c, rel, txt.as_bytes(), None)?;
            }
            for q in [crate::power::institution::SQL, crate::power::smith::SQL] {
                c.execute_batch(q).map_err(|x| x.to_string())?;
            }
            crate::social::fame::ensure_schema(c);
            crate::core::store::set_meta_on(c, "migrated", Some(&format!("{v}->{cur}")))?;
            crate::core::store::set_meta_on(c, "migrated_backup", Some(&keep.file_name().map(|x| x.to_string_lossy().into_owned()).unwrap_or_default()))
        })?;
        keep
    } else {
        let keep = folder_backup(root).map_err(|x| x.to_string())?;
        for (rel, txt) in &ch {
            // STATE.md (the stamp) last
            crate::core::store::write_atomic(&root.join(rel), txt).map_err(|x| x.to_string())?;
        }
        keep
    };
    rep.backup = keep.to_string_lossy().into_owned();
    rep.wrote = ch.into_iter().map(|(r, _)| r).collect();
    Ok(rep)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::fs;

    fn tmp(name: &str) -> PathBuf {
        let p = std::env::temp_dir().join(format!("lb-migrate-{name}-{}", std::process::id()));
        let _ = fs::remove_dir_all(&p);
        fs::create_dir_all(&p).unwrap();
        p
    }

    fn files_of(root: &Path) -> serde_json::Map<String, Value> {
        crate::core::store::folder_files(root).into_iter()
            .map(|(rel, p)| (rel, Value::String(String::from_utf8(fs::read(p).unwrap()).unwrap()))).collect()
    }

    #[test]
    fn migrate_vectors() {
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/migrate_vectors.json")).unwrap();
        for (i, c) in v["cases"].as_array().unwrap().iter().enumerate() {
            let root = tmp(&format!("v{i}"));
            for (rel, t) in c["files"].as_object().unwrap() {
                fs::write(root.join(rel), t.as_str().unwrap()).unwrap();
            }
            let r = migrate(&root).unwrap();
            let w = &c["want"];
            assert_eq!(r.state, w["state"].as_str().unwrap(), "{}", c["name"]);
            assert_eq!(!r.backup.is_empty() && Path::new(&r.backup).is_dir(), w["backup"].as_bool().unwrap(), "{}", c["name"]);
            let got = files_of(&root);
            for (rel, t) in w["files"].as_object().unwrap() {
                assert_eq!(got.get(rel), Some(t), "{} {rel}", c["name"]);
            }
            assert_eq!(got.len(), w["files"].as_object().unwrap().len(), "{} file set", c["name"]);
            assert_eq!(migrate(&root).unwrap().state, if r.state == "hop" { "current" } else { r.state }, "re-run is a no-op");
            let _ = fs::remove_dir_all(&root);
        }
    }

    /// The kept old save (a COPY), db-backed through the Load path: backup kept, player docs untouched, no fame.
    #[test]
    fn migrate_legacy_save_on_load() {
        let fx = Path::new(env!("CARGO_MANIFEST_DIR")).join("../tests/fixtures/legacy-saves/Test_3_Game/games/the-hundredth-wish");
        if !fx.join("STATE.md").is_file() {
            return;
        }
        let t = tmp("legacy");
        let g = t.join("the-hundredth-wish");
        fn copy(a: &Path, b: &Path) {
            fs::create_dir_all(b).unwrap();
            for e in fs::read_dir(a).unwrap().flatten() {
                let p = e.path();
                if p.is_dir() { copy(&p, &b.join(e.file_name())) } else { fs::copy(&p, b.join(e.file_name())).unwrap(); }
            }
        }
        copy(&fx, &g);
        let before = crate::core::store::folder_files(&g);
        let (save, _) = crate::core::store::open_campaign(&g).unwrap();
        assert_eq!(save.meta("migrated").as_deref(), Some("0.10->0.11"), "{:?}", save.meta("migrate_error"));
        let note = load_notice(&g).unwrap_or_default();
        assert!(note.starts_with("Save migrated to 0.11 (backup: .backup/keep-game-") && load_notice(&g).is_none(), "{note}");
        // a failed hop: the failure notice (shared vectors), once per error; a new error shows again
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/migrate_vectors.json")).unwrap();
        let ns = v["notices"].as_array().unwrap();
        for n in ns {
            assert_eq!(error_notice(n["error"].as_str().unwrap()), n["want"].as_str().unwrap());
        }
        save.set_meta("migrated", Some("")).unwrap();
        for n in &ns[..2] {
            save.set_meta("migrate_error", n["error"].as_str()).unwrap();
            assert_eq!(load_notice(&g).as_deref(), n["want"].as_str());
            assert!(load_notice(&g).is_none());
        }
        assert!(fs::read_dir(g.join(".backup")).unwrap().flatten()
            .any(|e| { let n = e.file_name().to_string_lossy().into_owned(); n.starts_with("keep-game-") && n.ends_with("-pre-0.11.db") }));
        for (rel, p) in &before {
            let (old, now) = (fs::read(p).unwrap(), save.get(rel).unwrap());
            let trim = |b: &[u8]| b.iter().rposition(|x| *x != b'\n' && *x != b'\r').map_or(0, |i| i + 1);
            assert!(rel == "STATE.md" || now.starts_with(&old[..trim(&old)]), "{rel}");
        }
        assert_eq!(status(&g).0, "current");
        assert!(save.get("POWER.md").is_some() && save.get("KARMA.md").is_some() && save.get("MUTATIONS.md").is_some());
        let fame: i64 = save.con().query_row("SELECT count(*) FROM fame_deed WHERE sign != 0", [], |r| r.get(0)).unwrap();
        assert_eq!(fame, 0, "old saves start with no fame");
        assert_eq!(migrate(&g).unwrap().state, "current");
        drop(save);
        crate::core::store::close_under(&t);
        let _ = fs::remove_dir_all(&t);
    }
}
