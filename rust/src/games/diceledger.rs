//! Fair-dice ledger (docs/features/fair-dice-ledger.md): every app roll in a hash chain anchored on a seed
//! commitment, kept in the save doc LEDGER/DICE.md (export -> import round-trips it verbatim). Twin: python
//! diceledger.py (format, hashes, messages and the book HTML are byte-identical; diceledger_vectors.json).
#![allow(dead_code)] // wired by the integration step (engine / export / commands)

use crate::core::pipeline::{self, Mulberry32};
use serde_json::Value;
use sha2::{Digest, Sha256};
use std::path::Path;

pub const REL: &str = "LEDGER/DICE.md";
const HEAD: &str = "| turn | idx | cursor | roll | dice | total | outcome | hash |\n|---|---|---|---|---|---|---|---|\n";

fn sha(s: &str) -> String {
    hex::encode(Sha256::digest(s.as_bytes()))
}

pub fn commit(seed: u32) -> String {
    sha(&format!("lorebound-dice/1:{seed}"))
}

#[allow(clippy::too_many_arguments)]
pub fn entry(prev: &str, turn: i64, idx: i64, expr: &str, dice: &[i64], total: i64, degree: &str, cursor: i64) -> String {
    let d: Vec<String> = dice.iter().map(|x| x.to_string()).collect();
    sha(&format!("{prev}|{turn}|{idx}|{expr}|{}|{total}|{degree}|{cursor}", d.join(",")))
}

fn cell(s: &str) -> String {
    s.replace('|', "/").replace(['\r', '\n'], " ").trim().to_string()
}

fn signed(n: i64) -> String {
    format!("{n:+}")
}

pub fn expr_of(o: &Value) -> String {
    if let Some(e) = o["expr"].as_str().filter(|e| !e.is_empty()) {
        return cell(e); // a card / Pig step (tavern-games.md) names its own draw
    }
    let i = |k: &str| o[k].as_i64().unwrap_or(0);
    let opp = o["opposed_by"].as_str().unwrap_or("");
    let vs = if opp.is_empty() {
        format!("T{}", i("target"))
    } else {
        format!("{opp} 2d6{}{}", signed(i("opp_capability")), signed(i("opp_situational")))
    };
    cell(&format!("2d6{}{} vs {vs}", signed(i("capability")), signed(i("situational"))))
}

/// The u32 the dice run on (= engine rng_of's seed): seed_from(CAMPAIGN rng_seed), else seed_from(the folder name).
pub fn seed_of(root: &Path) -> u32 {
    let text = crate::core::store::read(&root.join("CAMPAIGN.md")).map(|b| String::from_utf8_lossy(&b).into_owned()).unwrap_or_default();
    let seed = crate::memory::ftsindex::looks::fields_of(&text).into_iter().find(|(k, _)| k == "rng_seed")
        .map(|(_, v)| v.trim().to_string()).unwrap_or_default();
    let slug = root.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default();
    pipeline::seed_from(if seed.is_empty() { &slug } else { &seed })
}

fn read(root: &Path) -> Option<String> {
    crate::core::store::read_to_string(&root.join(REL)).ok()
}

/// (commitment or "", raw rows of stripped cells; a malformed row keeps its cell count so verify flags it).
pub fn parse(text: &str) -> (String, Vec<Vec<String>>) {
    let (mut com, mut rows) = (String::new(), vec![]);
    for line in text.split('\n') {
        let s = line.trim();
        if let Some(c) = s.strip_prefix("commitment:") {
            com = c.trim().to_string();
        } else if s.starts_with('|') && !s.starts_with("| turn |") && !s.starts_with("|---") {
            rows.push(s.trim_matches('|').split('|').map(|c| c.trim().to_string()).collect());
        }
    }
    (com, rows)
}

/// Campaign start: write the commitment (no-op once the ledger exists).
pub fn start(root: &Path, seed: u32) -> std::io::Result<()> {
    if read(root).is_none() {
        crate::core::store::write_atomic(&root.join(REL), format!("# Dice ledger\ncommitment: {}\n\n{HEAD}", commit(seed)))?;
    }
    Ok(())
}

/// Chain this turn's outcomes (pipeline::roll_checks(plan, seed, cursor)) onto the ledger. Returns entries added.
pub fn append(root: &Path, seed: u32, turn: i64, cursor: u32, outs: &[Value]) -> std::io::Result<usize> {
    if outs.is_empty() {
        return Ok(0);
    }
    start(root, seed)?;
    let mut text = read(root).unwrap_or_default();
    let (com, rows) = parse(&text);
    let mut prev = rows.last().filter(|r| r.len() == 8).map_or(com, |r| r[7].clone());
    let mut cur = cursor as i64;
    if !text.ends_with('\n') {
        text.push('\n');
    }
    for (i, o) in outs.iter().enumerate() {
        let dice: Vec<i64> = ["dice", "opp_dice"].iter().flat_map(|k| o[*k].as_array().cloned().unwrap_or_default())
            .filter_map(|d| d.as_i64()).collect();
        let (e, total, deg) = (expr_of(o), o["total"].as_i64().unwrap_or(0), o["degree"].as_str().unwrap_or(""));
        prev = entry(&prev, turn, i as i64, &e, &dice, total, deg, cur);
        let ds: Vec<String> = dice.iter().map(|x| x.to_string()).collect();
        text.push_str(&format!("| {turn} | {i} | {cur} | {e} | {} | {total} | {deg} | {prev} |\n", ds.join(",")));
        cur += dice.len() as i64;
    }
    crate::core::store::write_atomic(&root.join(REL), text)?;
    Ok(outs.len())
}

/// = python _int: optional '-' then ASCII digits only (no '+', no spaces).
fn int(s: &str) -> Option<i64> {
    let d = s.strip_prefix('-').unwrap_or(s);
    (!d.is_empty() && d.bytes().all(|b| b.is_ascii_digit())).then(|| s.parse().ok()).flatten()
}

/// (ok, first bad entry index or -1, message). With the seed: the commitment and every roll's dice too.
pub fn verify(root: &Path, seed: Option<u32>) -> (bool, i64, String) {
    let Some(text) = read(root) else { return (true, -1, "no dice ledger yet (no rolls)".into()) };
    let (com, rows) = parse(&text);
    if com.len() != 64 {
        return (false, 0, "the ledger has no commitment".into());
    }
    if seed.is_some_and(|s| commit(s) != com) {
        return (false, 0, "the seed does not match the commitment".into());
    }
    let (mut prev, mut rng, mut pos, mut top) = (com, None::<Mulberry32>, 0i64, 0i64);
    for (i, r) in rows.iter().enumerate() {
        let n = i as i64 + 1;
        let parsed = (r.len() == 8).then_some(()).and_then(|_| {
            let dice: Option<Vec<i64>> = r[4].split(',').map(int).collect();
            Some((int(&r[0])?, int(&r[1])?, int(&r[2]).filter(|c| (0..=u32::MAX as i64).contains(c))?, int(&r[5])?, dice?))
        });
        let Some((turn, idx, cursor, total, dice)) = parsed else {
            return (false, i as i64, format!("entry {n}: unreadable row"));
        };
        if entry(&prev, turn, idx, &r[3], &dice, total, &r[6], cursor) != r[7] {
            return (false, i as i64, format!("entry {n}: hash chain broken (edited, removed or reordered)"));
        }
        if let Some(s) = seed {
            if rng.is_none() || cursor < pos { // stream positions only move forward; restart only on a rewind
                rng = Some(Mulberry32::new(s, cursor as u32));
                pos = cursor;
            }
            let g = rng.as_mut().unwrap();
            for _ in pos..cursor {
                g.next_u32();
            }
            if dice.iter().any(|d| g.d6() != *d) {
                return (false, i as i64, format!("entry {n}: dice do not match the seeded stream at cursor {cursor}"));
            }
            pos = cursor + dice.len() as i64;
            top = top.max(pos); // before 12-24 a stir could be written ahead of its turn's main roll
        }
        prev = r[7].clone();
    }
    // the newest rolls: STATE rng_cursor = where the last draw ended, so a ledger that stops earlier lost its tail
    let st = crate::core::validate::state_map(root);
    let c = crate::core::validate::map_get(&st, "rng_cursor").unwrap_or("");
    let at: i64 = if c.len() <= 7 && c.bytes().all(|b| b.is_ascii_digit()) { c.parse().unwrap_or(0) } else { 0 };
    if seed.is_some() && !rows.is_empty() && top < at {
        return (false, rows.len() as i64, format!("the newest rolls are missing: the ledger ends at draw {top}, the save is at {at}"));
    }
    let tail = if seed.is_some() { "every roll matches the seed" } else { "seed not checked" };
    (true, -1, format!("{} rolls verified: chain intact, {tail}", rows.len()))
}

/// The story book's ledger page: the seed revealed, the commitment, every roll, the chain check. "" = no ledger.
pub fn book_section(root: &Path, seed: u32) -> String {
    let Some(text) = read(root) else { return String::new() };
    let esc = crate::pack::export::esc;
    let (com, rows) = parse(&text);
    let (ok, _, msg) = verify(root, Some(seed));
    let mut out = format!(
        "<section class=\"dice-ledger\">\n<h2>Dice ledger</h2>\n<p>Seed <code>{seed}</code> &middot; commitment <code>{}</code></p>\n\
         <p class=\"verify {}\">{}</p>\n<table>\n<tr><th>Turn</th><th>Cursor</th><th>Roll</th><th>Dice</th><th>Total</th>\
         <th>Outcome</th><th>Hash</th></tr>\n",
        esc(&com), if ok { "ok" } else { "bad" }, esc(&msg));
    for r in &rows {
        let c = |k: usize| r.get(k).map_or("", String::as_str);
        let turn = if !c(0).is_empty() && c(0).bytes().all(|b| b.is_ascii_digit()) {
            c(0).parse::<u64>().map_or(c(0).to_string(), |t| format!("T{t:04}"))
        } else {
            c(0).to_string()
        };
        out.push_str(&format!("<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td><code>{}</code></td></tr>\n",
            esc(&turn), esc(c(2)), esc(c(3)), esc(c(4)), esc(c(5)), esc(c(6)), esc(c(7))));
    }
    out.push_str("</table>\n<p>Check it yourself: commitment = sha256(<code>lorebound-dice/1:SEED</code>); each hash = \
        sha256(<code>prev|turn|idx|roll|dice|total|outcome|cursor</code>), the first prev being the commitment; dice = \
        Mulberry32(SEED) draws from the cursor, die = 1 + floor(u &times; 6 / 2<sup>32</sup>).</p>\n</section>\n");
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    fn vectors() -> Value {
        serde_json::from_str(include_str!("../../../python/rpgtui/data/diceledger_vectors.json")).unwrap()
    }

    fn tmp(name: &str) -> std::path::PathBuf {
        let d = std::env::temp_dir().join(format!("lb-diceledger-{}-{name}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(&d).unwrap();
        d
    }

    fn vt(v: &(bool, i64, String)) -> Value {
        serde_json::json!([v.0, v.1, v.2])
    }

    #[test]
    fn diceledger_parity_vectors() {
        let v = vectors();
        for c in v["commit"].as_array().unwrap() {
            assert_eq!(commit(c[0].as_u64().unwrap() as u32), c[1].as_str().unwrap());
        }
        let a = &v["entry"]["args"];
        let dice: Vec<i64> = a[4].as_array().unwrap().iter().map(|x| x.as_i64().unwrap()).collect();
        assert_eq!(entry(a[0].as_str().unwrap(), a[1].as_i64().unwrap(), a[2].as_i64().unwrap(), a[3].as_str().unwrap(), &dice,
            a[5].as_i64().unwrap(), a[6].as_str().unwrap(), a[7].as_i64().unwrap()), v["entry"]["hash"].as_str().unwrap());
        for case in v["cases"].as_array().unwrap() {
            let g = tmp(case["name"].as_str().unwrap());
            let seed = case["seed"].as_u64().unwrap() as u32;
            for t in case["turns"].as_array().unwrap() {
                let cur = t["cursor"].as_u64().unwrap() as u32;
                let outs = pipeline::roll_checks(&serde_json::json!({"checks": t["checks"]}), seed, cur);
                append(&g, seed, t["turn"].as_i64().unwrap(), cur, &outs).unwrap();
            }
            let e = &case["expect"];
            let doc = std::fs::read_to_string(g.join(REL)).unwrap();
            assert_eq!(doc, e["doc"].as_str().unwrap());
            assert_eq!(vt(&verify(&g, Some(seed))), e["verify"]);
            assert_eq!(vt(&verify(&g, None)), e["verify_noseed"]);
            assert_eq!(vt(&verify(&g, Some(seed ^ 1))), e["verify_wrongseed"]);
            assert_eq!(book_section(&g, seed), e["book"].as_str().unwrap());
            for (k, tp) in case["tamper"].as_array().unwrap().iter().enumerate() {
                std::fs::write(g.join(REL), doc.replacen(tp[0].as_str().unwrap(), tp[1].as_str().unwrap(), 1)).unwrap();
                assert_eq!(vt(&verify(&g, Some(seed))), e["tamper"][k], "tamper {k}");
            }
            let _ = std::fs::remove_dir_all(&g);
        }
        let empty = tmp("empty");
        assert_eq!(verify(&empty, None), (true, -1, "no dice ledger yet (no rolls)".into()));
        assert_eq!(book_section(&empty, 1), "");
        let g = empty.join("my-camp");
        std::fs::create_dir_all(&g).unwrap();
        assert_eq!(seed_of(&g), pipeline::seed_from("my-camp"));
        std::fs::write(g.join("CAMPAIGN.md"), "| field | value |\n|---|---|\n| rng_seed | 7 |\n").unwrap();
        assert_eq!(seed_of(&g), 839689206);
        let _ = std::fs::remove_dir_all(&empty);
    }

    /// Deleting the newest rolls leaves a valid chain; the saved rng_cursor gives it away.
    #[test]
    fn diceledger_newest_rolls_missing() {
        let g = tmp("tail");
        let checks = serde_json::json!({"checks": vectors()["cases"][0]["turns"][0]["checks"]});
        let mut cur = 0u32;
        for turn in 1..=3 {
            let outs = pipeline::roll_checks(&checks, 7, cur);
            append(&g, 7, turn, cur, &outs).unwrap();
            cur += pipeline::drawn(&outs);
        }
        std::fs::write(g.join("STATE.md"), format!("# STATE\n| field | value |\n|---|---|\n| rng_cursor | {cur} |\n")).unwrap();
        assert!(verify(&g, Some(7)).0, "the full ledger verifies");
        let doc = std::fs::read_to_string(g.join(REL)).unwrap();
        let cut = doc.trim_end().rsplit_once('\n').unwrap().0;
        std::fs::write(g.join(REL), format!("{cut}\n")).unwrap();
        let v = verify(&g, Some(7));
        assert!(!v.0 && v.2.starts_with("the newest rolls are missing"), "{v:?}");
        let _ = std::fs::remove_dir_all(&g);
    }

    /// The export -> import gate: the ledger is a save doc, so it survives game.db export + re-import verbatim.
    #[test]
    fn diceledger_survives_export_import() {
        let v = vectors();
        let case = &v["cases"][0];
        let seed = case["seed"].as_u64().unwrap() as u32;
        let d = tmp("db");
        let src = d.join("src");
        std::fs::create_dir_all(src.join("LEDGER")).unwrap();
        std::fs::write(src.join(REL), case["expect"]["doc"].as_str().unwrap()).unwrap();
        let save = crate::core::store::import_folder(&src, Some(&d.join("g"))).unwrap();
        crate::core::store::export(&save, Some(&d.join("out"))).unwrap();
        let back = crate::core::store::import_folder(&d.join("out"), Some(&d.join("g2"))).unwrap();
        let g2 = d.join("g2");
        assert_eq!(back.get(REL).unwrap(), case["expect"]["doc"].as_str().unwrap().as_bytes());
        assert_eq!(vt(&verify(&g2, Some(seed))), case["expect"]["verify"]);
        // appending through the store chains on what is there
        let t = &case["turns"][0];
        let outs = pipeline::roll_checks(&serde_json::json!({"checks": t["checks"]}), seed, 99);
        assert_eq!(append(&g2, seed, 9, 99, &outs).unwrap(), outs.len());
        assert!(verify(&g2, Some(seed)).0);
        assert_eq!(append(&g2, seed, 9, 99, &[]).unwrap(), 0);
        crate::core::store::close_under(&d);
        let _ = std::fs::remove_dir_all(&d);
    }
}
