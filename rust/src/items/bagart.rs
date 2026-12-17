//! Inventory view art: the bag (96x64), the 16x16 item icons + equip-slot glyphs and the 32x32 skill-tree
//! medallions. Line-for-line twin of python/rpgtui/items/bagart.py (the reference; API + behaviour documented there),
//! spec docs/features/inventory-and-skill-tree.md ("Views"). INTEGER MATH ONLY, pixel-identical (Canvas::digest).
//! Extra colours are appended after loaderart's palette (same order as python _X): colour these canvases
//! with bagart::rgb, not loaderart::rgb. Half-block view: loaderart::shrink(k = 2).
#![allow(dead_code)]
use crate::art::loaderart::{self, div, isin, Canvas, T};

pub const BW: i32 = 96;
pub const BH: i32 = 64;
pub const IW: i32 = 16;
pub const IH: i32 = 16;
pub const SKW: i32 = 32;
pub const BAG_LOOP: i32 = 48;
pub const OPEN_TICKS: i32 = 10;

pub const XPAL: [(&str, &str); 15] = [
    ("LEH", "#c8743e"),
    ("CV0", "#c9c08a"), ("CV1", "#9a9460"), ("CV2", "#6c6a40"), ("CV3", "#434228"),
    ("SL0", "#eef2f8"), ("SL1", "#b4bccc"), ("SL2", "#7a849a"), ("SL3", "#4a5266"),
    ("PO0", "#a8f4ff"), ("PO1", "#3cc0e0"), ("PO2", "#1f6e9c"),
    ("GM0", "#ffb8f0"), ("GM1", "#c84cc8"), ("GM2", "#6e1e80"),
];

pub const SKILL_KINDS: [&str; 4] = ["skill", "ability", "specialization", "attribute"];
pub const MESSENGER_WORDS: [&str; 13] = ["cyber", "crime", "detective", "mafia", "romance", "mystery", "noir",
    "modern", "spy", "school", "urban", "thriller", "office"];

/// python ALIASES: other kind words -> an icon name
fn alias(kind: &str) -> &str {
    match kind {
        "dress" | "clothes" | "clothing" | "garment" => "outfit",
        "dagger" | "knife" => "blade",
        "pistol" | "rifle" => "gun",
        "polearm" => "spear",
        "wand" => "staff",
        "crossbow" => "bow",
        "helm" => "helmet",
        k => k,
    }
}

/// python SLOT_ICON: the icon an empty slot's silhouette is cut from
fn slot_icon(slot: &str) -> &'static str {
    match slot {
        "main-hand" => "sword",
        "off-hand" => "shield",
        "both-hands" => "bow",
        "body" | "outfit" => "outfit",
        "head" => "helmet",
        "armor" => "armor",
        _ => "trinket",
    }
}

/// Palette index by name over loaderart's palette + XPAL (python bagart.P).
pub fn p(name: &str) -> i16 {
    if let Some(i) = XPAL.iter().position(|(n, _)| *n == name) {
        return (loaderart::PAL.len() + i) as i16;
    }
    loaderart::p(name)
}

/// (r, g, b) of a bagart palette index.
pub fn rgb(i: i16) -> (u8, u8, u8) {
    let n = loaderart::PAL.len();
    if (i as usize) < n {
        return loaderart::rgb(i);
    }
    let h = XPAL[i as usize - n].1;
    let c = |k: usize| u8::from_str_radix(&h[k..k + 2], 16).unwrap();
    (c(1), c(3), c(5))
}

pub fn style_for(text: &str) -> &'static str {
    let low = text.to_lowercase();
    for w in MESSENGER_WORDS {
        if low.contains(w) {
            return "messenger";
        }
    }
    "sling"
}

// ---- drawing helpers ----------------------------------------------------------------------------------

/// Paint col on every pixel transparent in src, 4-adjacent to an opaque src pixel.
fn ring(src: &Canvas, dst: &mut Canvas, col: i16) {
    let mut hit = Vec::new();
    for y in 0..src.h {
        for x in 0..src.w {
            if src.get(x, y) == T
                && (src.get(x - 1, y) != T || src.get(x + 1, y) != T || src.get(x, y - 1) != T || src.get(x, y + 1) != T)
            {
                hit.push((x, y));
            }
        }
    }
    for (x, y) in hit {
        dst.set(x, y, col);
    }
}

fn over(dst: &mut Canvas, src: &Canvas) {
    for y in 0..src.h {
        for x in 0..src.w {
            if src.get(x, y) != T {
                dst.set(x, y, src.get(x, y));
            }
        }
    }
}

/// Shade mask m with ramp [light, mid, dark, darkest]; 1px OUT outline; composite onto dst.
fn part(dst: &mut Canvas, m: &Canvas, ramp: [i16; 4]) {
    let mut s = Canvas::new(m.w, m.h);
    for y in 0..m.h {
        for x in 0..m.w {
            if m.get(x, y) == T {
                continue;
            }
            let col = if m.get(x, y + 1) == T || m.get(x + 1, y) == T {
                ramp[3]
            } else if m.get(x, y + 3) == T || m.get(x + 3, y) == T {
                ramp[2]
            } else if m.get(x, y - 1) == T || m.get(x - 1, y) == T {
                ramp[0]
            } else {
                ramp[1]
            };
            s.set(x, y, col);
        }
    }
    let src = s.clone();
    ring(&src, &mut s, p("OUT"));
    over(dst, &s);
}

/// Quadratic Bezier band wd px wide (horizontal runs), 96 integer steps.
#[allow(clippy::too_many_arguments)]
fn bez(m: &mut Canvas, x0: i32, y0: i32, cx: i32, cy: i32, x1: i32, y1: i32, wd: i32) {
    let n = 96;
    for i in 0..=n {
        let (a, b) = (n - i, i);
        let x = div(a * a * x0 + 2 * a * b * cx + b * b * x1, n * n);
        let y = div(a * a * y0 + 2 * a * b * cy + b * b * y1, n * n);
        m.rect(x, y, wd, 1, 0);
    }
}

/// -1, 0, 1 over one BAG_LOOP (a slow sine).
fn sway(tick: i32) -> i32 {
    let ph = tick.rem_euclid(BAG_LOOP);
    div(2 * isin(div(64 * ph, BAG_LOOP)) + 256, 512)
}

/// A 4-point sparkle: white core, 2px arms (3px + gold tips when big).
fn star(c: &mut Canvas, x: i32, y: i32, big: bool) {
    c.set(x, y, p("FE0"));
    for (dx, dy) in [(1, 0), (-1, 0), (0, 1), (0, -1)] {
        c.set(x + dx, y + dy, p("FE0"));
        c.set(x + 2 * dx, y + 2 * dy, if big { p("GLOW0") } else { p("FE1") });
        if big {
            c.set(x + 3 * dx, y + 3 * dy, p("FE2"));
        }
    }
    if big {
        for (dx, dy) in [(1, 1), (-1, 1), (1, -1), (-1, -1)] {
            c.set(x + dx, y + dy, p("FE1"));
        }
    }
}

fn key(k: &[(char, &str)]) -> Vec<(char, i16)> {
    k.iter().map(|(ch, n)| (*ch, p(n))).collect()
}

const LOOT: [&str; 13] = [
    ".oooooo.......oo....................",
    "oXXxxyyo.....ogho...................",
    "oXxxxyzo.....ohio........oooo.......",
    "oxxxxyzo......omo........oyyo.......",
    "oXxssyzo......omo........ozzo.......",
    "oXxtsyzo......ono.........oo........",
    "oxxxxyzo...ooooooooo.....oepo.......",
    "oXxxxyzo...oghhhhhio....oeqqqo......",
    "oxxxxyzo...ooooaoooo...oepqqqQo.....",
    "oXxxxyzo......oabo.....opqqqqQo.....",
    "oxxxxyzo......oabo....oeqqqqqqQo....",
    "oXxxxyzo......oabo....opqqqqqqQo....",
    "oxxxxyzo......oabo....oqqqqqqqQo....",
];
const DRING: [&str; 8] = [
    "..oooooo..",
    ".oghhhhio.",
    "ogho..ohio",
    "oho....oio",
    "oho....oio",
    "ogho..ohio",
    ".ohhhhiio.",
    "..oooooo..",
];
const PULL: [&str; 8] = [
    ".oooo.",
    "oghhio",
    "oho.io",
    "ohhhio",
    "ogghio",
    "ohhiio",
    ".oiio.",
    "..oo..",
];
const BUCKLE: [&str; 12] = [
    "oooooooooooooooooooo",
    "ogggghhhhhhhhhhhhhio",
    "ogoooooooooooooooiio",
    "ohommmmmmmmmmmmmoiio",
    "ohommmmmmmmmmmmnoiio",
    "ohoaaaaaaaaaabbcoiio",
    "ohocccccccccccccoiio",
    "ohommmmmmmmmmnnnoiio",
    "ohonnnnnnnnnnnnNoiio",
    "ohooooooooooooooiiio",
    "ohhhhhhhhhhhhhhiiiio",
    "oooooooooooooooooooo",
];
const IKEY: [(char, &str); 40] = [('o', "OUT"), ('a', "SL0"), ('b', "SL1"), ('c', "SL2"), ('d', "SL3"), ('g', "AU0"), ('h', "AU1"), ('i', "AU2"), ('l', "LEH"), ('m', "LE0"), ('n', "LE1"), ('N', "LE2"), ('r', "PIPHI"), ('s', "PIP"), ('t', "PIPLO"), ('p', "PO0"), ('q', "PO1"), ('Q', "PO2"), ('u', "GM0"), ('v', "GM1"), ('w', "GM2"), ('X', "PA0"), ('x', "PA1"), ('y', "PA2"), ('z', "PA3"), ('j', "BK0"), ('k', "BK1"), ('f', "BK2"), ('e', "FE0"), ('E', "FE1"), ('F', "FE2"), ('1', "CV0"), ('2', "CV1"), ('3', "CV2"), ('4', "CV3"), ('5', "LF0"), ('6', "LF1"), ('7', "LF2"), ('8', "IV1"), ('9', "INK")];
const LKEY: [(char, &str); 20] = [('o', "OUT"), ('X', "PA0"), ('x', "PA1"), ('y', "PA2"), ('z', "PA3"), ('s', "PIP"), ('t', "PIPLO"), ('g', "AU0"), ('h', "AU1"), ('i', "AU2"), ('m', "LE0"), ('n', "LE1"), ('a', "SL0"), ('b', "SL1"), ('c', "SL2"), ('d', "SL3"), ('e', "PO0"), ('p', "PO1"), ('q', "PO1"), ('Q', "PO2")];
const GKEY: [(char, &str); 10] = [('o', "OUT"), ('g', "AU0"), ('h', "AU1"), ('i', "AU2"), ('a', "SL0"), ('b', "SL1"), ('c', "SL2"), ('m', "LE0"), ('n', "LE1"), ('N', "LE2")];
fn icon_rows(kind: &str) -> [&'static str; 16] {
    match kind {
        "sword" | "weapon" => [
            "............ooo.",
            "...........oeao.",
            "..........oeabo.",
            ".........oeabo..",
            "........oeabo...",
            ".......oeabo....",
            "......oeabo.....",
            "..oo.oeabo......",
            "..ogooabo.......",
            "...ohhbo........",
            "....ohho........",
            "...omnhho.......",
            "..omno.ohio.....",
            ".omno...oo......",
            "ogio............",
            ".oo.............",
        ],
        "blade" => [
            "................",
            "..........oo....",
            ".........oeao...",
            "........oeabo...",
            ".......oeabco...",
            "......oeabco....",
            ".....oeabco.....",
            "....oeabco......",
            "...oeabco.......",
            "..ooabcoo.......",
            ".oghhhhhgo......",
            "..oommoo........",
            "...omno.........",
            "...omno.........",
            "...ohio.........",
            "....oo..........",
        ],
        "spear" => [
            ".............oo.",
            "............oeao",
            "...........oeabo",
            "..........oeabco",
            "...........obco.",
            "..........ohhoo.",
            ".........ohjo...",
            "........ojko....",
            ".......ojko.....",
            "......ojko......",
            ".....ojko.......",
            "....ojko........",
            "...ojko.........",
            "..ojko..........",
            ".ojko...........",
            ".oo.............",
        ],
        "bow" => [
            "......oooo......",
            ".....ojjkko.....",
            "....ojko.oFo....",
            "....oko...oFo...",
            "...ojko....oFo..",
            "...oko......oFo.",
            "...ohho......oF.",
            "...omno.....oF..",
            "...onno....oF...",
            "...ohho...oF....",
            "...oko...oFo....",
            "...ojko.oFo.....",
            "....okooFo......",
            "....ojkkfo......",
            ".....ojjo.......",
            "......oo........",
        ],
        "gun" => [
            "................",
            "................",
            "................",
            "...oooooooooooo.",
            "..oeaaaaaaaabbo.",
            "..oabbbbbbbccdo.",
            "..ocddddddddddo.",
            "..oojjjkkooooo..",
            "...ojjkkfo......",
            "...ojkoofo......",
            "..ojko.oo.......",
            "..ojko..........",
            ".ojkko..........",
            ".okkfo..........",
            ".oooo...........",
            "................",
        ],
        "staff" => [
            "...........ooo..",
            "..........ouuvo.",
            ".........ouevvwo",
            ".........ouvvwo.",
            "........oohwwo..",
            ".......ojhio....",
            "......ojko......",
            ".....ojko.......",
            ".....ojko.......",
            "....ojko........",
            "....ohio........",
            "...ojko.........",
            "..ojko..........",
            "..ojko..........",
            ".okfo...........",
            ".oo.............",
        ],
        "tool" => [
            "................",
            ".oooooooo.......",
            "oeaaabbbco......",
            "oabbbbbbcdo.....",
            "obbbbbbccdo.....",
            "ocdddddddo......",
            ".oooojkoo.......",
            ".....ojko.......",
            "......ojko......",
            ".......ojko.....",
            "........ojko....",
            ".........ojko...",
            "..........ohho..",
            "...........ojko.",
            "............okfo",
            ".............oo.",
        ],
        "armor" => [
            "...oo......oo...",
            "..oaao....obco..",
            ".oabbcoooobccdo.",
            ".oabbbcbbbbccdo.",
            ".oabeabbbbbbcdo.",
            "..obeabbbbbbco..",
            "..obeabbbcbbco..",
            "..obabbbbcbbco..",
            "..obabbbbcbcco..",
            "..oohhhhhhhhoo..",
            "..obabbbbcbcco..",
            "..obabbbbcbcco..",
            "...obabbbccco...",
            "...oobbbbccoo...",
            ".....oooooo.....",
            "................",
        ],
        "shield" => [
            "..oooooooooooo..",
            ".ohggggggggghio.",
            ".ohmmmmhhnnnnio.",
            ".ohmllmhhnnnNio.",
            ".ohmlmmhhnnnNio.",
            ".ohhhhhhhhhhhio.",
            ".ohmmmmhhnnnNio.",
            ".ohmmmmhhnnnNio.",
            "..ohmmmhhnnNio..",
            "..ohmmmhhnnNio..",
            "...ohmmhhnNio...",
            "....ohmhhNio....",
            ".....ohhiio.....",
            "......oiio......",
            ".......oo.......",
            "................",
        ],
        "consumable" => [
            "......oooo......",
            ".....oyxxyo.....",
            ".....ozyyzo.....",
            "......oooo......",
            "......oepo......",
            "......opqo......",
            ".....oepqqo.....",
            "....oeqqqqQo....",
            "...oeprsssstoo..",
            "...oprssssstto..",
            "...orssssssstto.",
            "...osssssssttto.",
            "...osssssstttto.",
            "....otttttttto..",
            ".....oooooooo...",
            "................",
        ],
        "trinket" => [
            "..ohho....ohho..",
            "...ohho..ohho...",
            "....ohhooiho....",
            ".....oohhoo.....",
            "......ohio......",
            ".....oggggo.....",
            "....oghhhhio....",
            "...oghuuvwhio...",
            "...ohuevvvwio...",
            "...ohuvvvwwio...",
            "...ohvvvwwwio...",
            "...ohwvwwwwio...",
            "....ohwwwwio....",
            ".....oiiiio.....",
            "......oooo......",
            "................",
        ],
        "key" => [
            "...oooo.........",
            "..oghhio........",
            ".oghooiio.......",
            ".ohio.oio.......",
            ".ohio.oio.......",
            ".ohhiiiio.......",
            "..ohhiio........",
            "...ohhoo........",
            "....ohhio.......",
            ".....ohhioooo...",
            "......ohhhhhio..",
            ".......oohhoiio.",
            ".........ohio...",
            ".........ohhio..",
            "..........oio...",
            "...........o....",
        ],
        "outfit" => [
            "....oo....oo....",
            "...osso..osso...",
            "...orsoooostto..",
            "..orsssggsssto..",
            "..orssshhsssto..",
            "..orrsssssstto..",
            "...orssgssstto..",
            "...orssssssto...",
            "...orsshhssto...",
            "..orrsssssstto..",
            "..orssssssssto..",
            ".orrssssssssto..",
            ".orsssssssssstto",
            "orssssssssssstto",
            "ooggoggoggoggoo.",
            "................",
        ],
        "gem" => [
            "................",
            "................",
            "................",
            ".....oooooo.....",
            "....ouupvvwo....",
            "...ouupvvvwwo...",
            "..ouuuvvvvvwwo..",
            "..ovvvvvvvvwwo..",
            "...ovvvvvvwwo...",
            "....ovvvvwwo....",
            ".....ovvwwo.....",
            "......ovwo......",
            ".......oo.......",
            "................",
            "................",
            "................",
        ],
        "food" => [
            "................",
            "................",
            "................",
            "................",
            ".....oooooo.....",
            "...oolllllmmo...",
            "..ollllmmmmmno..",
            ".ollmnmmnmmnnno.",
            ".olmmmmmmmmmnno.",
            ".ommmmmmmmmnnNo.",
            "..onnnnnnnnnNo..",
            "...oooooooooo...",
            "................",
            "................",
            "................",
            "................",
        ],
        "helmet" => [
            "......oooo......",
            "....ooeaabo.....",
            "...oeaabbbcoo...",
            "..oeabbbbbbcdo..",
            "..oabbbbbbbcdo..",
            ".oabbbbbbbbbcdo.",
            ".oabbhhhhhhbcdo.",
            ".obhhgggghhhido.",
            ".obooooooooiido.",
            ".obo..oo..oicdo.",
            ".obo..oo..ocdo..",
            ".obbo.oo.ocddo..",
            "..obbo..ocddo...",
            "...oooo.oooo....",
            "................",
            "................",
        ],
        _ => [
            "....oo....oo....",
            ".....o....o.....",
            "......oooo......",
            ".....onnnno.....",
            "....ommmmmno....",
            "...omlmmmmnNo...",
            "..omllmmmmnnNo..",
            "..omlmmmmmnnNo..",
            ".omllmmmmmmnnNo.",
            ".omlmmmmmmmnnNo.",
            ".ommmmmmmmmnNNo.",
            ".onmmmmmmmnnNNo.",
            "..onnnnnnnnNNo..",
            "...oooooooooo...",
            "................",
            "................",
        ],
    }
}
fn emblem_rows(kind: &str) -> [&'static str; 16] {
    match kind {
        "ability" => [
            ".......oo.......",
            "......ogo.......",
            "......ogho......",
            ".....oggho..o...",
            "....oggghio.o...",
            "...ogghhhhiogo..",
            "...oghhhhhhoho..",
            "..oghhggghhhio..",
            "..oghgeeeghhio..",
            "..ohhgeeeghhio..",
            "..ohhggeghhiio..",
            "..ohhhgghhhiio..",
            "...ohhhhhhiio...",
            "....oiiiiiio....",
            ".....oooooo.....",
            "................",
        ],
        "specialization" => [
            ".......oo.......",
            "......oeao......",
            "......oabo......",
            ".....oeabbo.....",
            "oooooeabbbcooooo",
            "oeeaaabbbbbbccdo",
            ".oeaabbbbbbbcdo.",
            "..oeabbbbbbcdo..",
            "...oabbbbbbco...",
            "...oabbbbbbco...",
            "..oabbbooobbco..",
            "..oabbo...obco..",
            ".oabo.......oco.",
            ".ooo.........oo.",
            "................",
            "................",
        ],
        "attribute" => [
            "................",
            "...ooo....ooo...",
            "..orrsoo.oorsso.",
            ".orerssoorrssto.",
            ".oerrsssrssssto.",
            ".orrssssssssto..",
            ".orssssssssstto.",
            "..orsssssssto...",
            "...orssssssto...",
            "....orssssto....",
            ".....orssto.....",
            "......orto......",
            ".......oo.......",
            "................",
            "................",
            "................",
        ],
        _ => [
            "................",
            "................",
            "..ooooo..ooooo..",
            ".oXXXXXooxxxxxo.",
            ".oXzzzXxoxzzzyo.",
            ".oXXXXXxoxxxxyo.",
            ".oXzzzXxoxzzyyo.",
            ".oXXXXXxoxxxxyo.",
            ".oXzzXXxoxzzzyo.",
            ".oXXXXXxoxxxxyo.",
            ".oxxxxxyoyyyyyo.",
            ".onnnnnnNnnnnnno",
            "..oooooooooooo..",
            "................",
            "................",
            "................",
        ],
    }
}

/// Contents peeking out of the bag mouth (x, y = top left), clipped below row ymax (the bag's front).
fn loot(c: &mut Canvas, x: i32, y: i32, ymax: i32) {
    let k = key(&LKEY);
    for (dy, row) in LOOT.iter().enumerate() {
        if y + dy as i32 <= ymax {
            c.stamp(x, y + dy as i32, &[row], &k);
        }
    }
}

/// Corner rounding: inset for column d from the end.
fn rr(d: i32, r: &[i32]) -> i32 {
    if (d as usize) < r.len() { r[d as usize] } else { 0 }
}

/// The sling's bottom bellies 6px at its middle.
fn belly(x: i32) -> i32 { div(6 * (x - 16) * (79 - x) + 496, 992) }

// ---- the sling bag ------------------------------------------------------------------------------------

fn sling(tick: i32, zip_to: i32, peek: i32) -> Canvas {
    let mut c = Canvas::new(BW, BH);
    let sw = sway(tick);
    let le = [p("LEH"), p("LE0"), p("LE1"), p("LE2")];
    // strap: one loop over the shoulder, both ends rising off the top edge
    let mut m = Canvas::new(BW, BH);
    bez(&mut m, 18, 36, 4, 12, 30 + 2 * sw, -4, 6);
    bez(&mut m, 74, 34, 90, 10, 62 + 2 * sw, -4, 6);
    part(&mut c, &m, le);
    for i in (4..92).step_by(6) {
        // stitched strap edges (tan thread)
        let (a, b) = (96 - i, i);
        let x = div(a * a * 18 + 2 * a * b * 4 + b * b * (30 + 2 * sw), 96 * 96);
        let y = div(a * a * 36 + 2 * a * b * 12 + b * b * -4, 96 * 96);
        if c.get(x + 1, y) == p("LE0") {
            c.set(x + 1, y, p("PA3"));
        }
        let x = div(a * a * 74 + 2 * a * b * 90 + b * b * (62 + 2 * sw), 96 * 96);
        let y = div(a * a * 34 + 2 * a * b * 10 + b * b * -4, 96 * 96);
        if c.get(x + 3, y) == p("LE0") {
            c.set(x + 3, y, p("PA3"));
        }
    }
    // body: a soft kidney, flat zip top, the bottom bellied 6px
    let mut m = Canvas::new(BW, BH);
    let rnd = [8, 5, 3, 2, 1, 1];
    for x in 16..80 {
        let d = (x - 16).min(79 - x);
        let top = 28 + rr(d, &rnd);
        let bot = 52 + belly(x) - rr(d, &rnd);
        m.rect(x, top, 1, bot - top + 1, 0);
    }
    part(&mut c, &m, le);
    // a highlight sheen across the upper body, the leather's grain as soft creases
    for x in 22..44 {
        c.set(x, 30 + div(x - 22, 11), p("LEH"));
    }
    for (x0, y0, ln) in [(24, 47, 5), (52, 49, 6), (70, 44, 4), (38, 52, 4)] {
        c.line(x0, y0, x0 + ln, y0 + 1, p("LE1"));
    }
    // stitching 3px inside the body's lower edge
    for x in (20..76).step_by(3) {
        let y = 52 + belly(x) - rr((x - 16).min(79 - x), &rnd) - 3;
        c.set(x, y, p("PA3"));
        c.set(x + 1, y, p("PA3"));
    }
    // zip across the top: two rows of teeth
    for x in 22..74 {
        c.set(x, 32, if x % 2 == 0 { p("OUT") } else { p("SL1") });
        c.set(x, 33, if x % 2 == 0 { p("SL2") } else { p("OUT") });
    }
    if peek > 0 {
        for x in zip_to..66 {
            c.set(x, 30, p("LE2"));
            c.rect(x, 31, 1, 3, p("OUT"));
            c.set(x, 34, p("LE2"));
        }
        loot(&mut c, 26, 33 - peek.min(12), 33);
        for x in 24..66 {
            // the bag's front lip stays in front of the loot
            if x > zip_to {
                c.set(x, 34, p("LE1"));
                c.set(x, 35, p("LE0"));
            }
        }
    }
    // front pocket: a lighter panel with its own zip, stitching and rivets
    let mut m = Canvas::new(BW, BH);
    for x in 28..68 {
        let d = (x - 28).min(67 - x);
        let bot = 50 + belly(x) - rr(d, &[4, 2, 1]);
        let top = 40 + rr(d, &[2, 1]);
        m.rect(x, top, 1, bot - top + 1, 0);
    }
    part(&mut c, &m, le);
    for x in (31..65).step_by(3) {
        let y = 50 + belly(x) - 3;
        c.set(x, y, p("PA3"));
        c.set(x + 1, y, p("PA3"));
    }
    for x in 32..64 {
        c.set(x, 44, if x % 2 == 0 { p("OUT") } else { p("LE2") });
    }
    c.rect(33, 43, 2, 3, p("SL1"));
    c.set(33, 43, p("SL0"));
    for x in [30, 64] {
        // rivets at the pocket corners
        c.set(x, 42, p("AU0"));
        c.set(x + 1, 42, p("AU1"));
        c.set(x, 43, p("AU1"));
        c.set(x + 1, 43, p("AU2"));
    }
    // D-rings where the strap meets the body
    let k = key(&GKEY);
    c.stamp(13, 29, &DRING, &k);
    c.stamp(72, 27, &DRING, &k);
    // zip pull: a brass tab hanging off the slider, swinging with the strap
    let px = zip_to;
    c.rect(px - 1, 31, 3, 3, p("SL1"));
    c.set(px - 1, 31, p("SL0"));
    let sx = px + if peek == 0 { 2 * sw } else { 0 };
    c.stamp(sx - 2, 34, &PULL, &k);
    // a glint runs over the left D-ring once a loop
    let ph = tick.rem_euclid(BAG_LOOP);
    if peek == 0 && (30..34).contains(&ph) {
        star(&mut c, 15 + 2 * (ph - 30), 30, ph == 31 || ph == 32);
    }
    c
}

// ---- the messenger bag --------------------------------------------------------------------------------

fn messenger(tick: i32, lift: i32, peek: i32) -> Canvas {
    let mut c = Canvas::new(BW, BH);
    let ph = tick.rem_euclid(BAG_LOOP);
    let breath = if (12..36).contains(&ph) { 1 } else { 0 };
    let cv = [p("CV0"), p("CV1"), p("CV2"), p("CV3")];
    let le = [p("LEH"), p("LE0"), p("LE1"), p("LE2")];
    // strap: leather, both ends rising off the top, a stitched centre line
    let mut m = Canvas::new(BW, BH);
    bez(&mut m, 12, 26, 8, 8, 24, -4, 8);
    bez(&mut m, 76, 26, 88, 8, 66, -4, 8);
    part(&mut c, &m, le);
    for y in (0..24).step_by(3) {
        c.set(15 - div(y * 5, 24), y + 1, p("PA3"));
        c.set(79 + div(y * 5, 24), y + 1, p("PA3"));
    }
    // the flap, folded back over the top (only while opening)
    if lift > 28 {
        let mut m = Canvas::new(BW, BH);
        m.rect(12, 22 - (lift - 28), 72, lift - 28, 0);
        part(&mut c, &m, [p("CV2"), p("CV2"), p("CV3"), p("CV3")]);
    }
    // body
    let mut m = Canvas::new(BW, BH);
    for x in 12..84 {
        let d = (x - 12).min(83 - x);
        m.rect(x, 22 + rr(d, &[2, 1]), 1, 38 - rr(d, &[4, 2, 1]) - rr(d, &[2, 1]), 0);
    }
    part(&mut c, &m, cv);
    // bottom seam + side gusset folds
    c.line(18, 54, 76, 54, p("CV2"));
    c.line(18, 55, 76, 55, p("CV1"));
    c.line(16, 28, 16, 52, p("CV2"));
    c.line(17, 28, 17, 52, p("CV0"));
    c.line(78, 28, 78, 52, p("CV3"));
    if peek > 0 {
        c.rect(14, 22, 68, 4, p("OUT"));
        c.line(14, 26, 81, 26, p("CV3"));
        loot(&mut c, 28, 25 - peek.min(12), 25);
        c.line(14, 26, 81, 26, p("CV2")); // front lip over the loot
        c.line(14, 27, 81, 27, p("CV1"));
    }
    // flap front
    let fb = 48 + 2 * breath - lift; // flap bottom row
    if fb > 22 {
        let mut m = Canvas::new(BW, BH);
        for x in 10..86 {
            let d = (x - 10).min(85 - x);
            m.rect(x, 20, 1, fb - 20 + 1 - rr(d, &[6, 3, 2, 1, 1]), 0);
        }
        part(&mut c, &m, cv);
        // twill: faint diagonal ribs across the flap
        for y in 23..fb - 3 {
            for x in 13..83 {
                if (x + y) % 8 == 0 && c.get(x, y) == p("CV1") {
                    c.set(x, y, if (x + 2 * y) % 3 != 0 { p("CV2") } else { p("CV1") });
                }
            }
        }
        // stitching 4px inside the flap edge
        for x in (16..80).step_by(3) {
            c.set(x, fb - 4, p("CV3"));
            c.set(x + 1, fb - 4, p("CV3"));
        }
        for y in (24..fb - 4).step_by(3) {
            c.set(14, y, p("CV3"));
            c.set(81, y, p("CV3"));
        }
        c.line(13, 21, 82, 21, p("CV0")); // the flap's lit top fold
    }
    // the buckle strap: a tab sewn to the body + the flap's strap (one piece while closed)
    let mut m = Canvas::new(BW, BH);
    m.rect(42, 42, 12, 12, 0);
    if fb > 22 {
        m.rect(42, fb - 12, 12, 14, 0);
    }
    part(&mut c, &m, le);
    c.line(44, 50, 51, 50, p("LE2")); // the strap tip's keeper
    c.line(44, 51, 51, 51, p("LE0"));
    if fb > 22 {
        // brass buckle on the flap edge
        let by = fb - 6;
        c.stamp(38, by, &BUCKLE, &key(&GKEY));
        if (40..45).contains(&ph) {
            // glint sweeps the buckle once a loop
            star(&mut c, 40 + 4 * (ph - 40), by + 2, ph == 42);
        }
    }
    c
}

// ---- public API ---------------------------------------------------------------------------------------

const OPEN_LIFT: [i32; 10] = [0, 6, 16, 28, 38, 42, 42, 34, 20, 8];
const OPEN_ZIP: [i32; 10] = [62, 54, 40, 28, 26, 26, 26, 36, 48, 58];
const OPEN_PEEK: [i32; 10] = [0, 0, 2, 6, 10, 12, 12, 8, 4, 0];

/// Idle bag (seed reserved for per-save variation; unused).
pub fn bag(style: &str, tick: i32, _seed: i64) -> Canvas {
    let t = tick.rem_euclid(BAG_LOOP);
    if style == "messenger" { messenger(t, 0, 0) } else { sling(t, 62, 0) }
}

pub fn bag_open(style: &str, tick: i32) -> Canvas {
    if !(0..OPEN_TICKS).contains(&tick) {
        return bag(style, 0, 0);
    }
    let i = tick as usize;
    let mut c = if style == "messenger" {
        messenger(0, OPEN_LIFT[i], OPEN_PEEK[i])
    } else {
        sling(0, OPEN_ZIP[i], OPEN_PEEK[i] + if (2..=8).contains(&tick) { 2 } else { 0 })
    };
    if tick == 5 || tick == 6 {
        star(&mut c, 60, 8, tick == 5);
    }
    if tick == 6 || tick == 7 {
        star(&mut c, 30, 12, tick == 7);
    }
    c
}

pub const GEM_WORDS: [&str; 15] = ["stone", "gem", "crystal", "ore", "jade", "ruby", "sapphire", "emerald", "diamond", "pearl",
    "shard", "amethyst", "opal", "topaz", "nugget"];
pub const FOOD_WORDS: [&str; 23] = ["ration", "food", "bread", "cake", "rice", "meat", "jerky", "fruit", "apple", "meal", "soup",
    "bun", "dumpling", "cheese", "biscuit", "stew", "berry", "berries", "loaf", "fish", "egg", "noodle", "pie"];

/// The icon for an item (twin of python bagart.kind_for): its kind, but a consumable / misc / unknown kind whose
/// name says stone or gem -> "gem", food -> "food".
pub fn kind_for(kind: &str, item: &str) -> String {
    let k = alias(kind);
    let known = icon_rows(k) != icon_rows("misc") || k == "misc";
    if known && k != "consumable" && k != "misc" {
        return k.to_string();
    }
    let low = item.to_lowercase();
    let clean: String = low.chars().map(|c| if c.is_ascii_alphabetic() || c == '-' { c } else { ' ' }).collect();
    let listed = |w: &str| GEM_WORDS.contains(&w) || FOOD_WORDS.contains(&w);
    // a hyphen compound is one word: "rice-paper" is no rice (python bagart.kind_for)
    let words: Vec<&str> = clean.split_whitespace().map(|w| w.trim_matches('-')).map(|w| match w.strip_suffix('s') { Some(x) if listed(x) => x, _ => w }).collect();
    if words.iter().any(|w| GEM_WORDS.contains(w)) {
        return "gem".into();
    }
    if words.iter().any(|w| FOOD_WORDS.contains(w)) {
        return "food".into();
    }
    kind.to_string()
}

/// 16x16 item icon (KINDS + WEAPON_KINDS + aliases); unknown kind -> misc.
pub fn icon(kind: &str) -> Canvas {
    let mut c = Canvas::new(IW, IH);
    c.stamp(0, 0, &icon_rows(alias(kind)), &key(&IKEY));
    c
}

/// The slot's icon as a flat dim silhouette: G2 body, G1 on edges lit from the upper left; unknown -> accessory.
pub fn slot_glyph(slot: &str) -> Canvas {
    let src = icon(slot_icon(slot));
    let mut c = Canvas::new(IW, IH);
    for y in 0..IH {
        for x in 0..IW {
            if src.get(x, y) != T {
                let lit = src.get(x - 1, y) == T || src.get(x, y - 1) == T;
                c.set(x, y, if lit { p("G1") } else { p("G2") });
            }
        }
    }
    c
}

/// Palette index -> its grey by luminance (locked medallions).
fn grey(i: i16) -> i16 {
    if i == T || i == p("OUT") {
        return i;
    }
    let (r, g, b) = rgb(i);
    let lum = div(r as i32 * 3 + g as i32 * 6 + b as i32, 10);
    if lum > 170 { p("G0") } else if lum > 100 { p("G1") } else if lum > 45 { p("G2") } else { p("OUT") }
}

/// 32x32 skill-tree medallion: OUT ring, a gold rim lit upper-left, a shaded disc, the kind's emblem; unknown
/// kind -> skill; locked = greyed.
pub fn skill_icon(kind: &str, locked: bool) -> Canvas {
    let kind = if SKILL_KINDS.contains(&kind) { kind } else { "skill" };
    let disc: [i16; 3] = match kind {
        "ability" => [p("GM1"), p("GM2"), p("INK")],
        "specialization" => [p("PO1"), p("PO2"), p("INK")],
        "attribute" => [p("LE0"), p("LE1"), p("LE2")],
        _ => [p("CV1"), p("CV2"), p("CV3")],
    };
    let mut c = Canvas::new(SKW, SKW);
    for y in 0..SKW {
        for x in 0..SKW {
            let (dx, dy) = (2 * x - (SKW - 1), 2 * y - (SKW - 1)); // doubled coords from the centre
            let d2 = dx * dx + dy * dy;
            let v = dx + dy; // < 0: toward the light
            if d2 > 29 * 29 {
                continue;
            }
            let col = if d2 > 23 * 23 {
                // the rim
                if d2 > 27 * 27 && v > 0 { p("AU2") } else if v < -18 { p("AU0") } else if v > 18 { p("AU2") } else { p("AU1") }
            } else if d2 > 21 * 21 {
                // the rim's inner bevel (in shadow up-left)
                if v < 0 { p("AU2") } else { p("AU0") }
            } else {
                // a soft spherical light, upper-left
                let (lx, ly) = (dx + 12, dy + 12);
                let ld = lx * lx + ly * ly;
                if ld < 14 * 14 { disc[0] } else if ld < 30 * 30 { disc[1] } else { disc[2] }
            };
            c.set(x, y, col);
        }
    }
    let src = c.clone();
    ring(&src, &mut c, p("OUT"));
    c.stamp(8, 8, &emblem_rows(kind), &key(&IKEY));
    if locked {
        for y in 0..SKW {
            for x in 0..SKW {
                let g = grey(c.get(x, y));
                c.set(x, y, g);
            }
        }
    }
    c
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn bagart_matches_python() {
        let v: serde_json::Value =
            serde_json::from_str(include_str!("../../../python/rpgtui/data/bagart_vectors.json")).unwrap();
        let cases = v["cases"].as_array().unwrap();
        assert_eq!(cases.len(), 78);
        for cs in cases {
            let f = cs["fn"].as_str().unwrap();
            let tick = cs["tick"].as_i64().unwrap_or(0) as i32;
            let c = match f {
                "bag" => bag(cs["style"].as_str().unwrap(), tick, 0),
                "bag_open" => bag_open(cs["style"].as_str().unwrap(), tick),
                "icon" => icon(&kind_for(cs["kind"].as_str().unwrap(), cs["item"].as_str().unwrap_or(""))),
                "skill_icon" => skill_icon(cs["kind"].as_str().unwrap(), tick == 1),
                _ => slot_glyph(cs["kind"].as_str().unwrap()),
            };
            let size = match f { "bag" | "bag_open" => (BW, BH), "skill_icon" => (SKW, SKW), _ => (IW, IH) };
            assert_eq!((c.w, c.h), size);
            assert_eq!(c.digest(), cs["digest"].as_str().unwrap(), "{cs}");
        }
        for st in ["sling", "messenger"] {
            for t in 0..BAG_LOOP {
                assert_eq!(bag(st, t, 0).digest(), bag(st, t + BAG_LOOP, 0).digest(), "{st} {t}");
            }
            assert_eq!(bag_open(st, OPEN_TICKS).digest(), bag(st, 0, 0).digest());
        }
        assert!(style_for("Neo-Tokyo cyberpunk") == "messenger" && style_for("high fantasy") == "sling");
        assert!(style_for("") == "sling" && style_for("MAFIA") == "messenger");
        assert_eq!(icon("nope").digest(), icon("misc").digest());
        assert_eq!(icon("dress").digest(), icon("outfit").digest());
        assert_eq!((kind_for("consumable", "low-grade spirit stone"), kind_for("consumable", "travel rations")), ("gem".into(), "food".into()));
        assert_eq!(kind_for("trinket", "jade pendant"), "trinket");
        assert_eq!(rgb(p("GM2")), (0x6e, 0x1e, 0x80));
        assert_eq!(rgb(p("OUT")), (0x1a, 0x12, 0x20));
    }
}
