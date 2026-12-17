//! spritegen CLI.
//!   spritegen jobs <jobs.json> <out.bin>   render a JSON list of jobs; out = per job: u32 w, u32 h (LE), RGBA bytes
//!   spritegen png <job.json> <out.png>     render one job to a PNG
use serde_json::Value;
use spritegen::util::Grid;
use spritegen::*;

fn s<'a>(j: &'a Value, k: &str, d: &'a str) -> &'a str {
    j[k].as_str().unwrap_or(d)
}
fn u(j: &Value, k: &str, d: u64) -> usize {
    j[k].as_u64().unwrap_or(d) as usize
}

fn render(j: &Value) -> Grid {
    let body = || serde_json::from_value::<lpc::Spec>(j["body"].clone()).expect("body spec");
    match s(j, "mod", "") {
        "lpc" => Grid::from_frame(u(j, "size", 64), lpc::frame_sized(&body(), s(j, "row", "walk"), s(j, "dir", "down"), u(j, "col", 0), u(j, "size", 64))),
        "weapon" => {
            let (main, off, _) = weapon::loadout(s(j, "text", ""));
            weapon::frame(&body(), main.as_ref(), s(j, "row", "walk"), s(j, "dir", "down"), u(j, "col", 0), u(j, "size", 128), off.as_ref())
        }
        "face" => face::frame(&body(), &face::parse(s(j, "text", "")), s(j, "row", "walk"), s(j, "dir", "down"), u(j, "col", 0)),
        "hair" => {
            let tags: Vec<String> = serde_json::from_value(j["tags"].clone()).unwrap();
            hair::compose(&tags, &body(), s(j, "row", "walk"), s(j, "dir", "down"), u(j, "col", 0))
        }
        "cloth" => {
            let tags: Vec<String> = serde_json::from_value(j["tags"].clone()).unwrap();
            cloth::compose(&tags, &body(), s(j, "row", "walk"), s(j, "dir", "down"), u(j, "col", 0))
        }
        "character" => {
            let tags: Vec<String> = serde_json::from_value(j["tags"].clone()).unwrap();
            character::frame(&character::build(&tags), s(j, "row", "walk"), s(j, "dir", "down"), u(j, "col", 0), u(j, "size", 128))
        }
        "effect" => {
            // tags; on = character tags (absent: the effect alone); bare = pass the weaponless body as body_mask
            let tags: Vec<String> = serde_json::from_value(j["tags"].clone()).unwrap();
            let sp = effect::build(&tags);
            let (t, size, d) = (j["t"].as_i64().unwrap_or(0), u(j, "size", 64), s(j, "dir", "right"));
            let target = j["target"].as_array().map(|a| (a[0].as_f64().unwrap(), a[1].as_f64().unwrap()));
            let ch = |k: &str| j[k].as_array().map(|_| character::build(&serde_json::from_value::<Vec<String>>(j[k].clone()).unwrap()));
            let summon = ch("summon").map(|c| character::frame(&c, "walk", "left", 0, size));
            match ch("on") {
                None => effect::frame(&sp, t, size, d, target, summon.as_ref()),
                Some(c) => {
                    let (row, col) = (s(j, "row", "walk"), u(j, "col", 0));
                    let img = character::frame(&c, row, d, col, size);
                    let bm = j["bare"].as_bool().unwrap_or(false).then(|| {
                        effect::mask_of(&character::frame(&character::Character { weapon: None, off: None, ..c.clone() }, row, d, col, size))
                    });
                    effect::on_character(&sp, &img, t, d, bm.as_ref(), target, summon.as_ref())
                }
            }
        }
        "env" => env::job(j),
        "props" => props::job(j),
        "setorder" => {
            // CPython set iteration order of int tuples: returns the order as a 1-row "image" of (index) bytes
            let items: Vec<Vec<i64>> = serde_json::from_value(j["items"].clone()).unwrap();
            let got = util::py_set_order(&items, |t| util::pyhash_ints(t));
            let idx: Vec<util::Px> = got.iter().map(|t| { let i = items.iter().position(|x| x == t).unwrap(); [(i & 255) as u8, (i >> 8) as u8, 0, 0] }).collect();
            Grid { w: idx.len(), h: 1, px: idx }
        }
        m => panic!("unknown mod {m}"),
    }
}

fn main() {
    let a: Vec<String> = std::env::args().collect();
    match a.get(1).map(|x| x.as_str()) {
        Some("jobs") => {
            let jobs: Vec<Value> = serde_json::from_str(&std::fs::read_to_string(&a[2]).unwrap()).unwrap();
            let mut out = vec![];
            for j in &jobs {
                let g = render(j);
                out.extend((g.w as u32).to_le_bytes());
                out.extend((g.h as u32).to_le_bytes());
                out.extend(g.to_bytes());
            }
            std::fs::write(&a[3], out).unwrap();
        }
        Some("png") => {
            let j: Value = serde_json::from_str(&std::fs::read_to_string(&a[2]).unwrap()).unwrap();
            render(&j).save_png(std::path::Path::new(&a[3])).unwrap();
        }
        _ => eprintln!("usage: spritegen jobs <jobs.json> <out.bin> | png <job.json> <out.png>"),
    }
}
