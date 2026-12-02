//! Art conformance check for docs/ART-STANDARD.md (LOCKED): twin of python/rpgtui/art/conformance.py.
//! Test-only (`#[cfg(test)] mod conformance` in art/mod.rs): never compiled into the app, never run at startup.
//! Reads the shared table python/rpgtui/data/art_standard.json (sizes + the Python parity digests).
//! KNOWN = violations filed in docs/test-issues.md (round 1c "Art standard: ..."): reported, not failed.
use crate::art::{loaderart, lpc_words, pixel_scene, pixelup};
use crate::items::bagart;
use crate::ui::{hallart, hud, sceneview, stage};
use pixel_scene::Px;
use serde_json::Value;
use std::collections::{BTreeMap, HashSet};
use std::sync::Arc;

type Rgb = (u8, u8, u8);
const KNOWN: [&str; 0] = []; // round 1c's 4 (kit-figure-cut, bag-art-mean, wardrobe-head-cut, tall-hero-54px) fixed 2026-12-01
const WORLDS: [&str; 10] = ["action_fantasy", "crime", "cyber_world", "detective", "horror", "mafia", "mystery", "regression", "romance", "wuxia"];

fn std_table() -> Value { serde_json::from_str(include_str!("../../../python/rpgtui/data/art_standard.json")).unwrap() }
fn pairs(v: &Value) -> Vec<(i64, i64)> { v.as_array().unwrap().iter().map(|p| (p[0].as_i64().unwrap(), p[1].as_i64().unwrap())).collect() }

/// python conformance.digest (None = "------").
fn digest(grid: &[Vec<Px>]) -> String {
    use sha2::{Digest, Sha256};
    let s = grid.iter().map(|r| r.iter().map(|p| p.map_or("------".into(), |p| format!("{:02x}{:02x}{:02x}", p.0, p.1, p.2))).collect::<Vec<_>>().join(",")).collect::<Vec<_>>().join("/");
    format!("{:x}", Sha256::digest(s.as_bytes()))[..16].to_string()
}
fn some(g: &[Vec<Rgb>]) -> Vec<Vec<Px>> { g.iter().map(|r| r.iter().map(|&p| Some(p)).collect()).collect() }
fn colours<T: Copy + Into<Px>>(g: &[Vec<T>]) -> HashSet<Rgb> { g.iter().flatten().filter_map(|&p| p.into()).collect() }

/// The sceneview fixture (python sceneview._fixture).
fn fixture() -> (Vec<Vec<Rgb>>, Vec<sceneview::Frames>) {
    let block = |w: i64, h: i64, c: Rgb, shift: i64| -> sceneview::Rows {
        (0..96).map(|y| (0..64i64).map(|x| (x >= 32 - w / 2 + shift && x < 32 + w / 2 + shift && y >= 95 - h).then_some(c)).collect()).collect()
    };
    let src = (0..192).map(|y| (0..384).map(|x| (((x * 7) % 256) as u8, ((y * 5) % 256) as u8, ((x + y) % 256) as u8)).collect()).collect();
    let hero = Arc::new(vec![block(20, 40, (250, 10, 10), 0), block(20, 39, (250, 10, 10), 0)]);
    let npc = Arc::new(vec![block(28, 50, (10, 250, 10), 0), block(28, 49, (10, 250, 10), 0)]);
    let actor = Arc::new([-4, 0, 4].iter().map(|&s| block(16, 44, (10, 10, 250), s)).collect::<Vec<_>>());
    (src, vec![hero, npc, actor])
}

/// python conformance.whole: every px of the figure inside the z-times view compose_fit picks from.
fn whole(src: &[Vec<Rgb>], frame: &sceneview::Rows, vw: i64, vh: i64, margin: i64, top: i64, side: i64) -> bool {
    const M: Rgb = (1, 2, 3);
    let z = sceneview::zoom(vh, margin);
    let m: sceneview::Rows = frame.iter().map(|r| r.iter().map(|p| p.map(|_| M)).collect()).collect();
    let (g, _) = sceneview::compose(src, 150, &[Arc::new(vec![m.clone(), m])], vw * z, vh * z, 0, Some(vh * z - margin), None);
    let got = g.iter().skip((top * z) as usize).map(|r| r[(side * z) as usize..r.len() - (side * z) as usize].iter().filter(|&&p| p == M).count()).sum::<usize>();
    got == frame.iter().flatten().filter(|p| p.is_some()).count()
}

fn body(f: &sceneview::Rows) -> i64 {
    let ys: Vec<usize> = f.iter().enumerate().filter(|(_, r)| r.iter().any(|p| p.is_some())).map(|(y, _)| y).collect();
    ys.last().map_or(0, |b| (b - ys[0]) as i64 + 1)
}

#[test]
fn art_conformance() {
    let t = std_table();
    let mut bad: BTreeMap<&str, Vec<String>> = BTreeMap::new();
    let mut fail = |k: &'static str, m: String| bad.entry(k).or_default().push(m);

    // 1. the size table (same file as python)
    for (h, rows) in pairs(&t["band_rows"]) { if stage::rows_for(h as u16, None) as i64 != rows { fail("size-table", format!("band rows H={h}")); } }
    for (rows, z) in pairs(&t["band_zoom"]) { if stage::zoom(rows as i32) != z { fail("size-table", format!("band zoom {rows}")); } }
    for (kit, key) in [(false, "portrait_lpc"), (true, "portrait_kit")] {
        for (mh, rows) in pairs(&t[key]) { if hud::portrait_rows(mh as u16, kit) as i64 != rows { fail("size-table", format!("{key} {mh}")); } }
    }
    for c in t["band_layout"].as_array().unwrap() {
        if hud::band_layout(c[0].as_u64().unwrap() as u16, c[1].as_bool()) != c[2].as_bool().unwrap() { fail("size-table", format!("band_layout {c}")); }
    }
    let consts: [(&str, Value); 8] = [("fig_h", sceneview::FIG_H.into()), ("band_margin", stage::BAND_MARGIN.into()), ("scene_margin", sceneview::MARGIN.into()),
        ("pitch", sceneview::PITCH.into()), ("portrait_w", hud::PORTRAIT_W.into()), ("band_hyst", hud::BAND_HYST.into()),
        ("world_tile", serde_json::json!([hallart::TILE_W, 2 * hallart::TILE_H])), ("bag", serde_json::json!([bagart::BW, bagart::BH]))];
    for (k, v) in consts { if t[k] != v { fail("size-table", format!("{k} = {v}, table {}", t[k])); } }

    // 2. whole-number scaling; EPX only behind the opt-in (pure functions: the DETAIL global is left alone)
    let g: Vec<Vec<Rgb>> = (0..3).map(|y| (0..5).map(|x| (x, y, 0)).collect()).collect();
    if pixelup::smooth("hd2") || pixelup::smooth("hd4") || pixelup::smooth("") || !pixelup::smooth("smooth2") { fail("scale", "EPX outside the opt-in".into()); }
    if pixelup::nearest(&g, 2).len() != 6 || pixelup::nearest(&g, 2)[1][1] != g[0][0] { fail("scale", "nearest is not a whole-number copy".into()); }

    // 3. no averaged colours: fit / fit_crisp, world thumbnails; the bag art (known open)
    for w in WORLDS {
        let bg = crate::ui::title::load_background(w);
        let art: Vec<Vec<Px>> = some(&bg.frames[0].1);
        let src = colours(&art);
        for (c, r) in pairs(&t["terminals"]) {
            for (name, out) in [("fit", pixel_scene::fit(art.clone(), c as u16, r as u16)), ("fit_crisp", pixel_scene::fit_crisp(art.clone(), c as u16, r as u16))] {
                if !colours(&out).is_subset(&src) { fail("averaged", format!("{name} {w} {c}x{r}")); }
                if out[0].len() > art[0].len() && out[0].len() % art[0].len() != 0 { fail("scale", format!("{name} {w} {c}x{r}")); }
            }
        }
        if !colours(&hallart::world_tile(&bg)).is_subset(&src) { fail("averaged", format!("world thumbnail {w}")); }
    }
    let pal: HashSet<Rgb> = (0..(loaderart::PAL.len() + bagart::XPAL.len()) as i16).map(bagart::rgb).chain([(0, 0, 0)]).collect();
    for (name, c) in [("bag", bagart::bag("leather", 0, 0)), ("icon", bagart::icon("potion")), ("glyph", bagart::slot_glyph("hand"))] {
        if !colours(&loaderart::shrink(&c, 2, bagart::rgb, (0, 0, 0))).is_subset(&pal) { fail("bag-art-mean", format!("{name}: shrink k=2")); }
    }

    // 4a. the npckit fallback figures, as the band / scene view draw them (frames_of picks them to the standard height)
    let (room, _) = fixture();
    let k = crate::art::npckit::kit();
    for (i, (id, words)) in [("@protagonist", "a grey coat"), ("npc:a", "a red scarf")].into_iter().enumerate() {
        let fig = stage::Fig::from(k.compose(&k.npc_spec("w", id, &[words], None, &[], &[], &[], None, None)));
        let fr = &sceneview::frames_of(&fig)[0];
        if body(fr) > sceneview::TALL { fail("kit-figure-cut", format!("kit:{i} is {} px tall", body(fr))); }
        for (rows, _) in pairs(&t["band_zoom"]) {
            if !whole(&room, fr, 96, 2 * rows, stage::BAND_MARGIN, 1, 3) { fail("kit-figure-cut", format!("band {rows} rows: kit:{i}")); }
        }
        for (tw, th) in pairs(&t["terminals"]) {
            if !whole(&room, fr, (tw - if tw >= 100 { 36 } else { 0 }).max(40), 2 * (th - 8), sceneview::MARGIN, 1, 0) { fail("kit-figure-cut", format!("scene view {tw}x{th}: kit:{i}")); }
        }
    }

    // 4. band + scene view: whole LPC figures; nothing averaged
    for w in WORLDS {
        let Some(f) = lpc_words::world_hero(Some(w), "walk") else { continue };
        for (name, fr) in [("stand", &f.stand), ("low", &f.down)] {
            let key = if body(fr) == 54 { "tall-hero-54px" } else { "figure-cut" };
            for (rows, _) in pairs(&t["band_zoom"]) {
                if !whole(&room, fr, 96, 2 * rows, stage::BAND_MARGIN, 1, 3) { fail(key, format!("band {rows} rows: {w} {name}")); }
            }
            for (tw, th) in pairs(&t["terminals"]) {
                if !whole(&room, fr, (tw - if tw >= 100 { 36 } else { 0 }).max(40), 2 * (th - 8), sceneview::MARGIN, 1, 0) { fail(key, format!("scene view {tw}x{th}: {w} {name}")); }
            }
        }
        let figs: Vec<sceneview::Frames> = vec![Arc::new(vec![f.stand.clone(), f.down.clone()])];
        let bg = crate::ui::title::load_background(w);
        let (g, _, _) = sceneview::compose_fit(&bg.frames[0].1, bg.floor_y as i64, &figs, 96, 28, 0, stage::BAND_MARGIN, None);
        let allowed: HashSet<Rgb> = colours(&some(&bg.frames[0].1)).union(&colours(&f.stand)).copied().chain(colours(&f.down)).chain([sceneview::INK]).collect();
        if !colours(&some(&g)).is_subset(&allowed) { fail("averaged", format!("band {w}")); }
    }

    // 5. parity with python (digests written by python -m rpgtui.art.conformance --write)
    let d = &t["digests"];
    let (src, figs) = fixture();
    for (rows, _) in pairs(&t["band_zoom"]) {
        let (g, xs, z) = sceneview::compose_fit(&src, 150, &figs, 96, 2 * rows, 5, stage::BAND_MARGIN, None);
        if d[format!("band 96x{rows}")] != serde_json::json!([digest(&some(&g)), xs, z]) { fail("parity", format!("band 96x{rows}")); }
    }
    for (w, h) in pairs(&t["terminals"]) {
        let (g, xs, z) = sceneview::compose_fit(&src, 150, &figs, w, 2 * (h - 8), 7, sceneview::MARGIN, None);
        if d[format!("scene {w}x{h}")] != serde_json::json!([digest(&some(&g)), xs, z]) { fail("parity", format!("scene {w}x{h}")); }
    }
    let pic: Vec<Vec<Px>> = (0..40usize).map(|y| (0..60usize).map(|x| ((x * y) % 11 != 0).then_some((((x * 5) % 256) as u8, ((y * 9) % 256) as u8, ((x ^ y) % 256) as u8))).collect()).collect();
    for (c, r) in [(30u16, 10u16), (60, 20), (130, 45), (17, 9)] {
        if d[format!("fit {c}x{r}")] != digest(&pixel_scene::fit(pic.clone(), c, r)) { fail("parity", format!("fit {c}x{r}")); }
        if d[format!("fit_crisp {c}x{r}")] != digest(&pixel_scene::fit_crisp(pic.clone(), c, r)) { fail("parity", format!("fit_crisp {c}x{r}")); }
    }
    // 8. shop (python shop_digests): the ware icons + the keeper 1x, pixel for pixel (only with the LPC art)
    if crate::art::lpc::available() && d.get("shop_keeper_160").is_some() {
        let sk = &t["shop_keeper"];
        let n = |k: &str| sk[k].as_u64().unwrap() as usize;
        let keeper = serde_json::json!({"body_type": "male", "parts": [{"item": "body"}, {"item": "heads_human_male"},
            {"item": "torso_aprons_apron"}, {"item": "legs_pantaloons"}]});
        for (name, rows) in [("shop_keeper_160", n("max_rows")), ("shop_keeper_100", n("small_rows"))] {
            let g = crate::art::shopui::keeper_px(&keeper, "walk", 0, n("cols"), 2 * rows);
            if d[name] != digest(&g) || g.len() > 2 * rows || g[0].len() > n("cols") || !g[0].iter().any(|c| c.is_some()) { fail("parity", name.into()); }
        }
        for (_, tsz) in pairs(&t["ware_icon"]) {
            for (ware, kind) in [("lamellar cuirass", "armor"), ("masterwork glaive", "weapon"), ("iron helm", "armor"), ("whetstone", "tool")] {
                let (g, src) = crate::art::lpc_look::ware_icon(&serde_json::json!({"name": ware, "kind": kind}), tsz as usize, "male", None, "teen");
                let k = format!("ware_icon {ware} {tsz}");
                if d[&k] != serde_json::json!([digest(&g), src]) || g.len() != tsz as usize { fail("parity", k); }
            }
        }
    }

    // 6. HERO cast window (ui/charview/skilltree.rs) == python cast_fixtures: wuxia hero, LPC frame 3, fx clip frame 5
    if let Some(hero) = crate::art::lpc::available().then(|| lpc_words::heroes().get("wuxia")).flatten() {
        use crate::ui::charview::skilltree as sk;
        let k = sk::spec_key(&hero["spec"]);
        for (name, atoms, pw, ph) in [("cast_slash_160", &["form:blade", "element:storm"][..], 42, 52), ("cast_spellcast_160", &["element:qi"][..], 42, 52),
                                      ("cast_thrust_160", &["form:lance"][..], 42, 52), ("cast_slash_100", &["form:blade", "element:storm"][..], 38, 38)] {
            let c = crate::power::skillview::cast(&atoms.iter().map(|s| s.to_string()).collect::<Vec<_>>());
            let fx = c["fx"].as_str().filter(|f| !f.is_empty()).and_then(|f| sk::fx_px(f, 5));
            let g = sk::cast_grid(&k, c["row"].as_str().unwrap_or("walk"), c["dir"].as_str().unwrap_or("down"), 3, fx.as_ref(), pw, ph);
            if t["cast_digests_rust"][name] != digest(&g) { fail("parity", format!("cast digest {name}")); }
        }
    }

    for (k, v) in &bad { eprintln!("{} {k}: {} case(s), e.g. {}", if KNOWN.contains(k) { "OPEN (known)" } else { "VIOLATION" }, v.len(), v[0]); }
    let new: Vec<_> = bad.keys().filter(|k| !KNOWN.contains(k)).collect();
    assert!(new.is_empty(), "art standard broken (docs/ART-STANDARD.md): {new:?}");
}
