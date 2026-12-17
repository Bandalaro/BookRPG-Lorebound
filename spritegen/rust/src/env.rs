//! Twin of spritegen/env.py: tags -> terrain tiles, autotiled transitions, 3/4 walls and whole scenes (pixel-identical).
//! Ported: tile, transition, build, taxonomy, scene, terrain_map, chunk, place/blit, dais, wall_demo, and every internal
//! (noise, textures, render, post), dress / _building / interior (props placed with props.rs).
use crate::util::*;
use crate::weapon;
use serde_json::{json, Value};
use std::cell::RefCell;
use std::collections::{BTreeMap, HashMap, HashSet};
use std::f64::consts::PI;
use std::hash::Hash;
use std::rc::Rc;

pub const TS: i64 = 32;
pub const NV: i64 = 6;
pub const MP: i64 = 128;
const BAYER: [i64; 16] = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5];
pub type Cell = (i64, i64);
type G = [[i32; 32]; 32];
type RF<'a> = &'a dyn Fn(&[i64]) -> f64;

// ---------------------------------------------------------------- vocabulary

pub const ORDER: [&str; 17] = ["water", "lava", "swamp", "mud", "ice", "rock", "sand", "dirt", "ash", "snow", "grass",
    "field", "stone", "cobble", "planks", "tile", "carpet"];
const PAL_HEX: [&str; 17] = [
    "183468 224e8c 306caa 5696cc c6e6f6 1a3e78 ffffff", "3c0e0a 821c0e d44614 fa9628 ffe678 2a0a08 fff6c8",
    "142220 1e3230 2a4438 4a6450 8aa486 5e9a3a de96be", "281c16 3c2a1e 523a28 6a4c34 887056 1c140e a89070",
    "3c6ea0 609cc8 8cc6e4 b8e4f4 e8faff 2a5480 ffffff", "3a3430 56504a 726a62 8e857a aca294 2a2522 c4baa8",
    "96764a ba9862 d6b87c e8d096 f6e6b4 b48c5c fff4d8", "4a3224 684830 86603e a07a50 bc9868 3a2a20 d8c0a0",
    "2c2a2c 423e3e 5a5654 76706c 96908a fa8c28 c83214", "788aaa a4b6d2 c8d6ea e2ecf6 f8fcff 9aa6c0 ffffff",
    "264a28 3a682e 52863a 70a242 96be58 ecd050 f0f0e8", "3e2a1c 5a3e28 74522f 8e6a3c a8864e 4e8a32 8cc04a",
    "3a3a42 54545e 6e6e76 8a888e aaa8aa 2c2c32 c8c6c6", "36343a 565256 726c6c 8e8882 b0aaa0 2a282c d0c8bc",
    "42281a 623e26 805634 9c6e44 b88a58 2e1c12 d0a470", "464450 7a7476 aaa29c c8c2b8 e2ded4 5a5660 f4f0e8",
    "42121a 6e1c26 962830 b6403e d06656 d6aa48 f6d678"];
const T_WATER: usize = 0;
const T_LAVA: usize = 1;
const T_SWAMP: usize = 2;
const T_GRASS: usize = 10;
const T_FIELD: usize = 11;
const T_PLANKS: usize = 14;
const T_CARPET: usize = 16;
pub fn prio(n: &str) -> Option<usize> {
    ORDER.iter().position(|x| *x == n)
}
fn liquid(t: usize) -> bool {
    t <= 2
}
fn hard(t: usize) -> bool {
    t == 11 || t >= 14
}
fn frames(t: usize) -> i64 {
    if t <= 1 { 4 } else { 1 }
}
/// PATCH: (base, cell, lo, hi)
fn patch(t: usize) -> Option<(i32, i64, f64, f64)> {
    Some(match ORDER[t] {
        "grass" => (2, 32, 0.22, 0.76), "dirt" => (2, 16, 0.25, 0.74), "sand" => (3, 32, 0.32, 0.72),
        "snow" => (3, 32, 0.3, 0.7), "ice" => (3, 32, 0.33, 0.7), "mud" => (2, 16, 0.3, 0.7), "water" => (2, 32, 0.3, 9.0),
        "swamp" => (1, 32, 0.26, 0.8), "ash" => (2, 16, 0.3, 0.7), "lava" => (2, 16, -9.0, 0.6), "rock" => (2, 16, 0.3, 0.7),
        _ => return None,
    })
}
const TER_SYN: &[(&str, &str)] = &[("wood", "planks"), ("boards", "planks"), ("plank", "planks"), ("floorboards", "planks"),
    ("flagstone", "stone"), ("flagstones", "stone"), ("crag", "rock"), ("boulders", "rock"), ("farmland", "field"),
    ("crops", "field"), ("tilled", "field"), ("cobblestone", "cobble"), ("cobbles", "cobble"), ("tiles", "tile"),
    ("marble", "tile"), ("rug", "carpet"), ("earth", "dirt"), ("soil", "dirt"), ("gravel", "dirt"), ("beach", "sand"),
    ("lake", "water"), ("sea", "water"), ("river", "water"), ("magma", "lava"), ("bog", "swamp"), ("marsh", "swamp"),
    ("cinder", "ash"), ("cinders", "ash"), ("frost", "ice"), ("lawn", "grass"), ("meadow", "grass"), ("muck", "mud")];

pub const WALLS: [&str; 7] = ["stone", "brick", "wood", "cave", "hedge", "plaster", "cliff"];
const WPAL_HEX: [&str; 7] = ["28283a 44445a 60606e 7e7c88 a09ea8 1e1e28 b8b6be", "3e1814 6e2c22 964230 b45e44 ce8466 968c80 6e665e",
    "342014 543620 744e2e 92683e b08654 24160e c89c66", "221c1e 3a302e 54463e 706052 8e7e6c 161214 a8987e",
    "16301c 244826 34642e 4e823c 70a050 0e2012 94bc64", "6e6052 a0927e c8bca6 e0d6c2 f0eada 543620 744e2e",
    "2e2622 4a3e36 66584c 84745f a29078 1e1816 b8a68a"];
const EXTRA_HEX: &str = "140f14 2a2026 3c5070 7aa0c4 c8e4f4 2a2a30";
pub fn wall_name(m: &str) -> Option<&'static str> {
    WALLS.iter().find(|x| **x == m).copied()
}
pub fn fh_of(m: &str) -> i64 {
    match m { "cave" | "hedge" | "cliff" => 1, _ => 2 }
}
fn organic(m: &str) -> bool {
    matches!(m, "cave" | "hedge" | "cliff")
}
const WALL_SYN: [(&str, &str); 10] = [("rock", "cave"), ("cavern", "cave"), ("bricks", "brick"), ("timber", "wood"),
    ("log", "wood"), ("logs", "wood"), ("bush", "hedge"), ("hedges", "hedge"), ("stucco", "plaster"), ("whitewash", "plaster")];
const WALL_SYN2: (&str, &str) = ("masonry", "stone");

pub type Amb = (f64, f64, f64);
pub const TIME: [(&str, Amb); 4] = [("day", (1.0, 1.0, 1.0)), ("dawn", (1.0, 0.84, 0.86)), ("dusk", (0.92, 0.68, 0.64)),
    ("night", (0.34, 0.4, 0.62))];
pub const DIM: Amb = (0.56, 0.52, 0.6);
pub const WEATHER: [&str; 3] = ["rain", "snow", "fog"];
pub const MOOD: [(&str, Amb, f64); 8] = [("warm", (1.08, 1.0, 0.86), 0.0), ("cold", (0.86, 0.96, 1.1), 0.2),
    ("gloomy", (0.84, 0.84, 0.9), 0.5), ("eerie", (0.8, 1.02, 0.88), 0.35), ("bloody", (1.12, 0.74, 0.74), 0.2),
    ("holy", (1.1, 1.06, 0.9), 0.0), ("sickly", (0.98, 1.04, 0.7), 0.3), ("dreamy", (1.04, 0.92, 1.1), 0.1)];
pub const LIGHTS: [(&str, i64); 7] = [("torch", 76), ("hearth", 104), ("campfire", 112), ("lamp", 84), ("brazier", 92),
    ("candle", 52), ("vent", 70)];
fn time_amb(t: &str) -> Option<Amb> {
    TIME.iter().find(|x| x.0 == t).map(|x| x.1)
}
fn light_r(n: &str) -> Option<i64> {
    LIGHTS.iter().find(|x| x.0 == n).map(|x| x.1)
}

fn hx(s: &str) -> Vec<Rgb> {
    s.split_whitespace().map(|h| hex_rgb(&format!("#{h}"))).collect()
}
thread_local! {
    static PALS: (Vec<Vec<Rgb>>, Vec<Vec<Rgb>>, Vec<Rgb>) =
        (PAL_HEX.iter().map(|s| hx(s)).collect(), WPAL_HEX.iter().map(|s| hx(s)).collect(), hx(EXTRA_HEX));
}
/// PAL, indexed by terrain id (ORDER).
pub fn pal_all() -> Vec<Vec<Rgb>> {
    PALS.with(|p| p.0.clone())
}
pub fn pal_of(t: usize) -> Vec<Rgb> {
    PALS.with(|p| p.0[t].clone())
}
/// WPAL as {material: 7 tones}.
pub fn wpal_all() -> HashMap<&'static str, Vec<Rgb>> {
    PALS.with(|p| WALLS.iter().zip(p.1.iter()).map(|(m, v)| (*m, v.clone())).collect())
}
fn extra() -> Vec<Rgb> {
    PALS.with(|p| p.2.clone())
}

// ---------------------------------------------------------------- places

#[derive(Clone, Copy, Debug)]
pub struct It {
    pub name: &'static str,
    pub w: i64,
    pub h: i64,
    pub at: &'static str,
    pub n: i64,
    pub block: bool,
}
const fn it(name: &'static str, w: i64, h: i64, at: &'static str, n: i64, block: bool) -> It {
    It { name, w, h, at, n, block }
}
const fn i1(name: &'static str, at: &'static str) -> It {
    it(name, 1, 1, at, 1, true)
}

pub struct Place {
    pub name: &'static str,
    pub kind: &'static str,
    pub floor: &'static str,
    pub wall: Option<&'static str>,
    pub doors: &'static [&'static str],
    pub windows: i64,
    pub items: &'static [It],
    pub tags: &'static [&'static str],
    pub rug: bool,
    pub runner: bool,
    pub bars: bool,
    pub dim: bool,
    pub channel: bool,
    pub patches: &'static [(&'static str, f64, f64)],
    pub exits: &'static [&'static str],
    pub path: Option<&'static str>,
    pub path_w: i64,
    pub band: Option<(&'static str, i64, bool)>,
    pub piers: i64,
    pub pond: Option<(&'static str, f64, &'static str)>,
    pub fields: i64,
    pub ruin_walls: i64,
    pub cliffs: f64,
    pub pal: &'static [(&'static str, &'static str)],
}
const P0: Place = Place { name: "", kind: "out", floor: "grass", wall: None, doors: &[], windows: 0, items: &[], tags: &[],
    rug: false, runner: false, bars: false, dim: false, channel: false, patches: &[], exits: &[], path: None, path_w: 1,
    band: None, piers: 0, pond: None, fields: 0, ruin_walls: 0, cliffs: 0.0, pal: &[] };
const WE: &[&str] = &["west", "east"];
const TORCH: &[&str] = &["light:torch"];

pub const PLACES: &[Place] = &[
    Place { name: "tavern_room", kind: "room", floor: "planks", wall: Some("wood"), doors: &["south", "north"], windows: 2,
        items: &[it("bar", 4, 1, "north", 1, true), it("hearth", 2, 1, "north", 1, true), it("table", 2, 1, "free", 3, true),
            it("barrel", 1, 1, "corner", 2, true), it("torch", 1, 1, "face", 2, false)], tags: TORCH, ..P0 },
    Place { name: "bedroom", kind: "room", floor: "planks", wall: Some("plaster"), doors: &["south"], windows: 1, rug: true,
        items: &[it("bed", 1, 2, "north", 1, true), it("wardrobe", 2, 1, "north", 1, true), i1("chest", "free"),
            i1("table", "corner"), it("painting", 1, 1, "face", 1, false)], ..P0 },
    Place { name: "shop", kind: "room", floor: "planks", wall: Some("brick"), doors: &["south"], windows: 2,
        items: &[it("shelf", 2, 1, "north", 2, true), it("counter", 3, 1, "center", 1, true), it("crate", 1, 1, "corner", 2, true),
            i1("barrel", "side"), it("sign", 1, 1, "face", 1, false)], ..P0 },
    Place { name: "library", kind: "room", floor: "planks", wall: Some("plaster"), doors: &["south"], windows: 2, rug: true,
        items: &[it("bookshelf", 2, 1, "north", 3, true), it("bookshelf", 3, 1, "rows", 4, true), it("desk", 2, 1, "free", 1, true),
            it("candle", 1, 1, "face", 2, false)], ..P0 },
    Place { name: "throne_room", kind: "room", floor: "tile", wall: Some("stone"), doors: &["south"], windows: 2, runner: true,
        items: &[it("throne", 2, 1, "north_center", 1, true), it("pillar", 1, 1, "columns", 6, true),
            it("banner", 1, 1, "face", 2, false), it("brazier", 1, 1, "corner", 2, true)], ..P0 },
    Place { name: "temple", kind: "room", floor: "tile", wall: Some("plaster"), doors: &["south"], windows: 2, runner: true,
        items: &[it("altar", 2, 1, "north_center", 1, true), it("pillar", 1, 1, "columns", 4, true), it("pew", 3, 1, "rows", 4, true),
            it("candle", 1, 1, "face", 2, false)], ..P0 },
    Place { name: "dungeon_cell", kind: "room", floor: "stone", wall: Some("stone"), doors: &["north"], windows: 1, bars: true,
        dim: true, items: &[it("bed", 1, 2, "side", 1, true), i1("bucket", "corner"), it("chains", 1, 1, "face", 1, false),
            it("torch", 1, 1, "face", 1, false)], tags: TORCH, ..P0 },
    Place { name: "alchemist_shop", kind: "room", floor: "planks", wall: Some("stone"), doors: &["south"], windows: 1,
        items: &[it("shelf", 2, 1, "north", 3, true), i1("cauldron", "center"), it("table", 2, 1, "free", 1, true),
            it("crystal", 1, 1, "corner", 2, true), it("candle", 1, 1, "face", 2, false), i1("barrel", "side")], ..P0 },
    Place { name: "inn_bedroom", kind: "room", floor: "planks", wall: Some("plaster"), doors: &["south"], windows: 2, rug: true,
        items: &[it("bed", 1, 2, "north", 1, true), i1("cupboard", "north"), it("table", 2, 1, "free", 1, true),
            i1("chest", "corner"), it("candle", 1, 1, "face", 1, false), it("painting", 1, 1, "face", 1, false)], ..P0 },
    Place { name: "kitchen", kind: "room", floor: "tile", wall: Some("brick"), doors: &["south", "east"], windows: 2,
        items: &[it("hearth", 2, 1, "north", 1, true), it("cupboard", 1, 1, "north", 2, true), i1("herbs", "north"),
            it("table", 2, 1, "free", 1, true), i1("cookpot", "free"), it("barrel", 1, 1, "corner", 2, true),
            it("sacks", 1, 1, "side", 2, true), it("torch", 1, 1, "face", 1, false)], ..P0 },
    Place { name: "mage_tower", kind: "room", floor: "tile", wall: Some("stone"), doors: &["south"], windows: 2, rug: true,
        items: &[it("bookwall", 3, 1, "north", 1, true), it("potion_shelf", 1, 1, "north", 2, true), i1("lectern", "center"),
            i1("alembic", "free"), i1("cauldron", "free"), i1("scroll_rack", "side"), it("crystal", 1, 1, "corner", 2, true),
            it("candle", 1, 1, "face", 2, false)], ..P0 },
    Place { name: "crypt", kind: "room", floor: "stone", wall: Some("stone"), doors: &["south"], windows: 0, dim: true,
        tags: TORCH, items: &[i1("statue", "north_center"), it("sarcophagus", 1, 2, "rows", 6, true),
            it("pillar", 1, 1, "columns", 4, true), it("candle", 1, 1, "face", 3, false)], ..P0 },
    Place { name: "sewer", kind: "room", floor: "stone", wall: Some("brick"), doors: WE, windows: 0, channel: true,
        dim: true, tags: TORCH, items: &[it("torch", 1, 1, "face", 2, false), i1("barrel", "corner"),
            it("pots", 1, 1, "side", 2, true), it("bones", 1, 1, "any", 3, false)], ..P0 },
    Place { name: "arena", kind: "room", floor: "sand", wall: Some("stone"), doors: WE, windows: 0,
        items: &[it("brazier", 1, 1, "corner", 4, true), it("banner", 1, 1, "face", 3, false), it("rack", 2, 1, "side", 2, true),
            it("torch", 1, 1, "face", 2, false)], ..P0 },
    Place { name: "mine", kind: "cave", floor: "rock", wall: Some("cave"), patches: &[("dirt", 0.64, 2.5)], exits: WE,
        path: Some("dirt"), dim: true, tags: TORCH,
        items: &[it("torch", 1, 1, "face", 3, false), it("crystal", 1, 1, "any", 4, true), it("cart", 2, 1, "pathside", 1, true),
            it("crate", 1, 1, "any", 2, true), it("beam", 1, 1, "any", 3, true), it("rock", 1, 1, "any", 3, true)], ..P0 },
    Place { name: "ship_deck", kind: "deck", floor: "planks", items: &[i1("mast", "center"), i1("helm", "top"),
        it("cannon", 2, 1, "shore", 4, true), it("barrel", 1, 1, "any", 3, true), it("rope", 1, 1, "any", 2, true),
        it("crate", 1, 1, "any", 2, true), it("lamp", 1, 1, "any", 2, true)], ..P0 },
    Place { name: "harbour", kind: "out", floor: "cobble", band: Some(("water", 5, true)), piers: 2, exits: WE,
        path: Some("cobble"), items: &[it("building", 4, 3, "back", 2, true), it("crate", 1, 1, "shore", 3, true),
            it("barrel", 1, 1, "shore", 3, true), it("rope", 1, 1, "shore", 2, true), it("boat", 2, 1, "shore", 2, false),
            it("lamp", 1, 1, "pathside", 2, true), it("cannon", 2, 1, "shore", 1, true)], ..P0 },
    Place { name: "market_street", kind: "out", floor: "cobble", patches: &[("dirt", 0.8, 2.0)], exits: WE,
        path: Some("cobble"), path_w: 3,
        items: &[it("building", 4, 3, "back", 3, true), it("stall", 2, 1, "pathside", 5, true), it("produce", 1, 1, "pathside", 4, true),
            it("lamp", 1, 1, "pathside", 3, true), it("cart", 2, 1, "any", 1, true), it("barrel", 1, 1, "any", 2, true),
            it("crate", 1, 1, "any", 2, true)], ..P0 },
    Place { name: "ruins", kind: "out", floor: "grass", wall: Some("stone"), patches: &[("dirt", 0.68, 2.5), ("rock", 0.74, 2.0)],
        ruin_walls: 6, exits: WE, path: Some("dirt"),
        items: &[it("pillar_broken", 1, 1, "any", 4, true), i1("statue", "any"), it("rock", 1, 1, "any", 4, true),
            it("bush", 1, 1, "any", 4, true), it("tree", 1, 1, "edge", 6, true)], ..P0 },
    Place { name: "farm", kind: "out", floor: "grass", patches: &[("dirt", 0.76, 2.0)], fields: 3, exits: WE,
        path: Some("dirt"), items: &[it("building", 4, 3, "back", 1, true), i1("well", "pathside"), it("produce", 1, 1, "any", 4, true),
            it("cart", 2, 1, "pathside", 1, true), it("sacks", 1, 1, "any", 2, true), it("tree", 1, 1, "edge", 6, true),
            it("fence", 1, 1, "pathside", 4, true)], ..P0 },
    Place { name: "oasis", kind: "out", floor: "sand", pond: Some(("water", 3.2, "grass")), exits: WE,
        items: &[it("palm", 1, 1, "shore", 6, true), it("tent", 2, 2, "any", 1, true), it("rock", 1, 1, "any", 3, true),
            it("bush", 1, 1, "any", 2, true)], ..P0 },
    Place { name: "jungle", kind: "out", floor: "grass", patches: &[("mud", 0.64, 2.5), ("swamp", 0.78, 3.0)],
        pal: &[("grass", "#3d8a38")], exits: WE, path: Some("mud"),
        items: &[it("palm", 1, 1, "any", 8, true), it("tree", 1, 1, "edge", 16, true), it("bush", 1, 1, "any", 8, true),
            it("flowers", 1, 1, "any", 4, false), it("mushroom", 1, 1, "any", 3, false)], ..P0 },
    Place { name: "mountain_pass", kind: "out", floor: "grass", patches: &[("rock", 0.6, 2.5)], cliffs: 0.56,
        exits: WE, path: Some("dirt"),
        items: &[it("pine", 1, 1, "edge", 8, true), it("rock", 1, 1, "any", 5, true), it("bush", 1, 1, "any", 3, true)], ..P0 },
    Place { name: "cave", kind: "cave", floor: "dirt", wall: Some("cave"), patches: &[("mud", 0.62, 2.5), ("water", 0.8, 3.0)],
        exits: WE, dim: true, tags: TORCH,
        items: &[it("rock", 1, 1, "any", 4, true), it("crystal", 1, 1, "any", 3, true), it("mushroom", 1, 1, "any", 3, false),
            i1("chest", "any"), it("torch", 1, 1, "face", 2, false)], ..P0 },
    Place { name: "forest_clearing", kind: "out", floor: "grass", patches: &[("dirt", 0.7, 3.0)], exits: WE,
        path: Some("dirt"), items: &[it("tree", 1, 1, "edge", 24, true), i1("campfire", "center"),
            it("bush", 1, 1, "any", 5, true), it("stump", 1, 1, "any", 2, true), it("rock", 1, 1, "any", 2, true)], ..P0 },
    Place { name: "camp", kind: "out", floor: "grass", patches: &[("dirt", 0.72, 3.0)], exits: WE, path: Some("dirt"),
        items: &[i1("campfire", "center"), it("tree", 1, 1, "edge", 18, true), it("bush", 1, 1, "any", 3, true),
            it("cart", 2, 1, "pathside", 1, true), it("rock", 1, 1, "any", 2, true)], ..P0 },
    Place { name: "road", kind: "out", floor: "grass", patches: &[("dirt", 0.76, 2.0)], exits: WE, path: Some("dirt"),
        path_w: 2, items: &[it("tree", 1, 1, "edge", 8, true), i1("signpost", "pathside"),
            it("bush", 1, 1, "any", 4, true), it("rock", 1, 1, "any", 3, true)], ..P0 },
    Place { name: "beach", kind: "out", floor: "sand", band: Some(("water", 4, false)), patches: &[("grass", 0.74, 2.5)],
        exits: WE, items: &[it("palm", 1, 1, "any", 4, true), it("rock", 1, 1, "shore", 3, true),
            it("boat", 2, 1, "shore", 1, false), it("driftwood", 1, 1, "any", 2, true)], ..P0 },
    Place { name: "town_square", kind: "out", floor: "cobble", patches: &[("dirt", 0.78, 2.0)], exits: &["west", "east", "south"],
        path: Some("cobble"), items: &[it("building", 4, 3, "back", 3, true), it("well", 2, 2, "center", 1, true),
            it("stall", 2, 1, "any", 3, true), it("lamp", 1, 1, "pathside", 4, true), it("barrel", 1, 1, "any", 2, true)], ..P0 },
    Place { name: "graveyard", kind: "out", floor: "grass", patches: &[("dirt", 0.72, 2.0)], exits: &["south", "north"],
        path: Some("dirt"), items: &[it("mausoleum", 3, 2, "back", 1, true), it("grave", 1, 1, "grid", 14, true),
            it("tree", 1, 1, "edge", 5, true), i1("lamp", "pathside")], ..P0 },
    Place { name: "swamp", kind: "out", floor: "mud", patches: &[("swamp", 0.52, 3.0), ("grass", 0.72, 2.0)],
        exits: WE, path: Some("mud"), items: &[it("dead_tree", 1, 1, "any", 5, true),
            it("reeds", 1, 1, "shore", 6, false), it("log", 2, 1, "any", 1, true)], ..P0 },
    Place { name: "snowfield", kind: "out", floor: "snow", patches: &[("ice", 0.66, 3.0), ("rock", 0.76, 2.0)], cliffs: 0.64,
        exits: WE, items: &[it("pine", 1, 1, "edge", 14, true), it("rock", 1, 1, "any", 3, true)], ..P0 },
    Place { name: "volcano", kind: "out", floor: "ash", patches: &[("lava", 0.62, 3.0), ("rock", 0.7, 2.0)], cliffs: 0.68,
        exits: WE, items: &[it("rock", 1, 1, "any", 5, true), it("vent", 1, 1, "shore", 3, false)], ..P0 },
];
pub fn place_cfg(n: &str) -> Option<&'static Place> {
    PLACES.iter().find(|p| p.name == n)
}
const PLACE_SYN: &[(&str, &str)] = &[("tavern", "tavern_room"), ("inn", "tavern_room"), ("forest", "forest_clearing"),
    ("clearing", "forest_clearing"), ("dungeon", "dungeon_cell"), ("cell", "dungeon_cell"), ("prison", "dungeon_cell"),
    ("jail", "dungeon_cell"), ("cavern", "cave"), ("path", "road"), ("shore", "beach"), ("coast", "beach"),
    ("square", "town_square"), ("town", "town_square"), ("market", "town_square"), ("throne", "throne_room"),
    ("hall", "throne_room"), ("study", "library"), ("cemetery", "graveyard"), ("bog", "swamp"), ("marsh", "swamp"),
    ("tundra", "snowfield"), ("volcanic", "volcano"), ("alchemist", "alchemist_shop"), ("apothecary", "alchemist_shop"),
    ("lab", "alchemist_shop"), ("campsite", "camp"), ("forest_camp", "camp"), ("inn_room", "inn_bedroom"),
    ("guest_room", "inn_bedroom"), ("galley", "kitchen"), ("tower", "mage_tower"), ("wizard_tower", "mage_tower"),
    ("tomb", "crypt"), ("catacomb", "crypt"), ("sewers", "sewer"), ("colosseum", "arena"), ("pit", "arena"),
    ("mines", "mine"), ("ship", "ship_deck"), ("deck", "ship_deck"), ("docks", "harbour"), ("harbor", "harbour"),
    ("port", "harbour"), ("pier", "harbour"), ("market_street", "market_street"), ("bazaar", "market_street"),
    ("ruin", "ruins"), ("farmstead", "farm"), ("desert", "oasis"), ("rainforest", "jungle"), ("mountains", "mountain_pass"),
    ("pass", "mountain_pass"), ("highlands", "mountain_pass"), ("store", "shop"), ("chapel", "temple"), ("church", "temple"),
    ("bedchamber", "bedroom")];
fn syn(t: &[(&'static str, &'static str)], k: &str) -> Option<&'static str> {
    t.iter().find(|(a, _)| !a.is_empty() && *a == k).map(|(_, b)| *b)
}

// ---------------------------------------------------------------- seeded noise

/// zlib.crc32
pub fn crc32(b: &[u8]) -> u32 {
    let mut c = 0xFFFF_FFFFu32;
    for &x in b {
        c ^= x as u32;
        for _ in 0..8 {
            c = if c & 1 != 0 { (c >> 1) ^ 0xEDB8_8320 } else { c >> 1 };
        }
    }
    !c
}
pub fn crcs(s: &str) -> i64 {
    crc32(s.as_bytes()) as i64
}
#[inline]
fn fnv_on(mut h: u32, k: &[i64]) -> u32 {
    for &x in k {
        h = (h ^ x as u32).wrapping_mul(16777619);
    }
    h
}
#[inline]
fn fin(mut h: u32) -> f64 {
    h = (h ^ (h >> 16)).wrapping_mul(0x85EB_CA6B);
    h = (h ^ (h >> 13)).wrapping_mul(0xC2B2_AE35);
    (h ^ (h >> 16)) as f64 / 4294967296.0
}
/// env._r: seeded 0..1 (strings go in as crc32 via crcs()).
#[inline]
pub fn r(k: &[i64]) -> f64 {
    fin(fnv_on(2166136261, k))
}
#[inline]
fn rp(pre: &[i64], k: &[i64]) -> f64 {
    fin(fnv_on(fnv_on(2166136261, pre), k))
}
#[inline]
fn sm(t: f64) -> f64 {
    t * t * (3.0 - 2.0 * t)
}
#[inline]
fn lerp4(a: f64, b: f64, c: f64, d: f64, tx: f64, ty: f64) -> f64 {
    a + (b - a) * tx + (c - a) * ty + (a - b - c + d) * tx * ty
}
fn noise(x: f64, y: f64, cell: f64, key: i64) -> f64 {
    let (fx, fy) = (x / cell, y / cell);
    let (ix, iy) = (fx.floor(), fy.floor());
    let (i, j) = (ix as i64, iy as i64);
    lerp4(r(&[key, i, j]), r(&[key, i + 1, j]), r(&[key, i, j + 1]), r(&[key, i + 1, j + 1]), sm(fx - ix), sm(fy - iy))
}
fn tnoise(x: i64, y: i64, cell: i64, key: i64, v: i64) -> f64 {
    let n = TS / cell;
    let (fx, fy) = (x as f64 / cell as f64, y as f64 / cell as f64);
    let (ix, iy) = (fx.floor(), fy.floor());
    let lat = |i: i64, j: i64| {
        let (i, j) = (i.rem_euclid(n), j.rem_euclid(n));
        r(&[key, i, j, if i != 0 && j != 0 { v } else { 7777 }])
    };
    let (i, j) = (ix as i64, iy as i64);
    lerp4(lat(i, j), lat(i + 1, j), lat(i, j + 1), lat(i + 1, j + 1), sm(fx - ix), sm(fy - iy))
}
#[inline]
fn keep(x: i64, y: i64, f: f64) -> bool {
    (BAYER[((y & 3) * 4 + (x & 3)) as usize] as f64) < f * 16.0
}
#[inline]
fn dith(x: i64, y: i64) -> f64 {
    (BAYER[((y & 3) * 4 + (x & 3)) as usize] as f64 - 7.5) / 16.0
}

// ---------------------------------------------------------------- caches (Python's lru_cache)

type FbKey = (&'static str, i64, i64, i64, bool, bool, bool, bool, bool, bool, i64, Vec<Rgb>);
#[derive(Default)]
struct Caches {
    ptile: HashMap<(i64, i64), Rc<Vec<f64>>>,
    pdelta: HashMap<(usize, i64), Rc<Vec<i8>>>,
    tex: HashMap<(usize, i64, i64), Rc<G>>,
    block: HashMap<(usize, i64, i64, Vec<Rgb>, i64, i64), Rc<Vec<Rgb>>>,
    cap_row: HashMap<(&'static str, i64, i64, i64), [u8; 32]>,
    face_block: HashMap<FbKey, Rc<(Vec<Rgb>, Vec<(usize, usize)>)>>,
    fogmask: HashMap<i64, Rc<Vec<u8>>>,
    pool: HashMap<(i64, i64, i64), Rc<Vec<Vec<(i64, u8)>>>>,
    edge: HashMap<(), Rc<Vec<f64>>>,
}
thread_local!(static CACHE: RefCell<Caches> = RefCell::new(Caches::default()));
fn cached<K: Eq + Hash, V: Clone>(sel: fn(&mut Caches) -> &mut HashMap<K, V>, k: K, max: usize, f: impl FnOnce() -> V) -> V {
    if let Some(v) = CACHE.with(|c| sel(&mut c.borrow_mut()).get(&k).cloned()) {
        return v;
    }
    let v = f();
    CACHE.with(|c| {
        let mut c = c.borrow_mut();
        let m = sel(&mut c);
        if m.len() >= max {
            m.clear(); // ponytail: whole-cache reset instead of LRU; fine for a render cache
        }
        m.insert(k, v.clone());
    });
    v
}

/// MP x MP periodic value noise (cell divides MP), row-major; index ((y & 127) << 7) | (x & 127).
fn ptile(key: i64, cell: i64) -> Rc<Vec<f64>> {
    cached(|c| &mut c.ptile, (key, cell), usize::MAX, || {
        let n = MP / cell;
        let lat: Vec<Vec<f64>> = (0..n).map(|j| (0..n).map(|i| r(&[key, i, j])).collect()).collect();
        let mut out = Vec::with_capacity((MP * MP) as usize);
        for y in 0..MP {
            let (iy, ty) = (y / cell, sm((y % cell) as f64 / cell as f64));
            let (r0, r1) = (&lat[(iy % n) as usize], &lat[((iy + 1) % n) as usize]);
            for x in 0..MP {
                let (ix, tx) = (x / cell, sm((x % cell) as f64 / cell as f64));
                out.push(lerp4(r0[(ix % n) as usize], r0[((ix + 1) % n) as usize], r1[(ix % n) as usize], r1[((ix + 1) % n) as usize], tx, ty));
            }
        }
        Rc::new(out)
    })
}
fn edge_tab() -> Rc<Vec<f64>> {
    cached(|c| &mut c.edge, (), usize::MAX, || {
        let (a, b) = (ptile(91, 32), ptile(92, 8));
        Rc::new(a.iter().zip(b.iter()).map(|(p, q)| (p - 0.5) * 0.8 + (q - 0.5) * 0.3).collect())
    })
}
fn pdelta(t: usize, f: i64) -> Rc<Vec<i8>> {
    cached(|c| &mut c.pdelta, (t, f), usize::MAX, || {
        let (_, cell, lo, hi) = patch(t).unwrap();
        let (a, b) = (ptile(t as i64 + 900, cell), ptile(t as i64 + 920, 8));
        let mut out = Vec::with_capacity((MP * MP) as usize);
        for i in 0..(MP * MP) as usize {
            let mut n = a[i] * 0.8 + b[i] * 0.2 + dith((i & 127) as i64, (i >> 7) as i64) * 0.16;
            if t == T_LAVA {
                n += 0.06 * (2.0 * PI * f as f64 / 4.0 + b[i] * 6.0).sin();
            }
            out.push((n > hi) as i8 - (n < lo) as i8);
        }
        Rc::new(out)
    })
}
fn block(t: usize, v: i64, f: i64, pal: &[Rgb], bx: i64, by: i64) -> Rc<Vec<Rgb>> {
    cached(|c| &mut c.block, (t, v, f, pal.to_vec(), bx, by), 16384, || {
        let tex = tex(t, v, f);
        let mut out = Vec::with_capacity(1024);
        match patch(t) {
            None => {
                for row in tex.iter() {
                    out.extend(row.iter().map(|&k| pal[k as usize]));
                }
            }
            Some((base, ..)) => {
                let d = pdelta(t, f.rem_euclid(frames(t)));
                for (y, row) in tex.iter().enumerate() {
                    for (x, &k) in row.iter().enumerate() {
                        let k2 = if k == base { k + d[((((by + y as i64) & 127) << 7) | ((bx + x as i64) & 127)) as usize] as i32 } else { k };
                        out.push(pal[k2 as usize]);
                    }
                }
            }
        }
        Rc::new(out)
    })
}

// ---------------------------------------------------------------- terrain textures (tone grids)

#[inline]
fn put(g: &mut G, x: i64, y: i64, t: i32) {
    g[y.rem_euclid(TS) as usize][x.rem_euclid(TS) as usize] = t;
}
#[inline]
fn gat(g: &G, x: i64, y: i64) -> i32 {
    g[y.rem_euclid(TS) as usize][x.rem_euclid(TS) as usize]
}
fn stamp(g: &mut G, x: i64, y: i64, rows: &[&str]) {
    for (j, row) in rows.iter().enumerate() {
        for (i, ch) in row.bytes().enumerate() {
            if ch != b'.' {
                put(g, x + i as i64, y + j as i64, (ch - b'0') as i32);
            }
        }
    }
}
#[inline]
fn ti(x: f64) -> i64 {
    x as i64 // Python int(): truncation
}
fn blob(g: &mut G, cx: f64, cy: f64, rx: f64, ry: f64, b: i32) {
    for y in (cy - ry).floor() as i64 - 1..(cy + ry).ceil() as i64 + 2 {
        for x in (cx - rx).floor() as i64 - 1..(cx + rx).ceil() as i64 + 2 {
            let (dx, dy) = ((x as f64 + 0.5 - cx) / rx, (y as f64 + 0.5 - cy) / ry);
            if dx * dx + dy * dy <= 1.0 {
                let s = dx + dy;
                put(g, x, y, if s < -0.55 { (b + 1).min(4) } else if s > 0.6 { (b - 1).max(0) } else { b });
            } else {
                let (ex, ey) = ((x as f64 - 0.5 - cx) / rx, (y as f64 - 0.5 - cy) / ry);
                if ex * ex + ey * ey <= 1.0 {
                    let v = (gat(g, x, y).min(4) - 1).max(0);
                    put(g, x, y, v);
                }
            }
        }
    }
}
fn flat(b: i32) -> G {
    [[b; 32]; 32]
}
fn crack(g: &mut G, mut x: i64, mut y: i64, n: i64, rf: RF, k: i64, t: i32, lit: Option<i32>) {
    for i in 0..n {
        put(g, x, y, t);
        if let Some(l) = lit {
            put(g, x + 1, y, l);
        }
        let d = rf(&[k, i]);
        x += if d < 0.35 { 1 } else if d < 0.6 { -1 } else { 0 };
        y += if d > 0.25 { 1 } else { 0 };
    }
}
const TUFTS: [&[&str]; 4] = [&["3...3", ".3.3.", ".1.1."], &["4..", "3.4", "1.3", "..1"], &[".4.", "3.3", "1.1"], &["4.4", "3.3"]];

fn tx_grass(v: i64, _t: i64, rf: RF) -> G {
    let mut g = flat(2);
    for i in 0..6 + ti(rf(&[0]) * 6.0) {
        stamp(&mut g, 2 + ti(rf(&[1, i]) * 25.0), 2 + ti(rf(&[2, i]) * 25.0), TUFTS[ti(rf(&[3, i]) * 4.0) as usize]);
    }
    if v % 3 == 2 {
        for i in 0..2 + ti(rf(&[4]) * 3.0) {
            let s: &[&str] = if rf(&[7, i]) < 0.5 { &["5.", "1."] } else { &[".6", "61"] };
            stamp(&mut g, 3 + ti(rf(&[5, i]) * 25.0), 3 + ti(rf(&[6, i]) * 25.0), s);
        }
    }
    g
}
fn tx_dirt(_v: i64, _t: i64, rf: RF) -> G {
    let mut g = flat(2);
    for i in 0..14 {
        put(&mut g, ti(rf(&[1, i]) * 32.0), ti(rf(&[2, i]) * 32.0), if rf(&[3, i]) < 0.6 { 1 } else { 3 });
    }
    for i in 0..1 + ti(rf(&[4]) * 3.0) {
        blob(&mut g, 5.0 + rf(&[5, i]) * 22.0, 5.0 + rf(&[6, i]) * 22.0, 1.3 + rf(&[7, i]) * 1.3, 1.0 + rf(&[8, i]) * 0.8, 3);
    }
    g
}
fn tx_sand(v: i64, _t: i64, rf: RF) -> G {
    let mut g = flat(3);
    for k in 0..4 {
        let (a, b) = ((rf(&[1, k]) - 0.5) * 4.0, (rf(&[2, k]) - 0.5) * 3.0);
        for x in 0..TS {
            if tnoise(x, k * 8, 8, 4, v) < 0.5 {
                continue;
            }
            let y = k * 8 + 4 + pyround(a * (PI * x as f64 / 32.0).sin() + b * (2.0 * PI * x as f64 / 32.0).sin());
            put(&mut g, x, y, 4);
            put(&mut g, x, y + 1, 2);
        }
    }
    for i in 0..8 {
        put(&mut g, ti(rf(&[3, i]) * 32.0), ti(rf(&[4, i]) * 32.0), if i % 3 != 0 { 1 } else { 5 });
    }
    g
}
fn slabs(g: &mut G, y0: i64, y1: i64, xs: &[i64], rf: RF, key: i64, rnd: bool) {
    for a in 0..xs.len() - 1 {
        let (x0, x1) = (xs[a], xs[a + 1]);
        let ai = a as i64;
        let b = 2 + (rf(&[key, ai]) > 0.7) as i32 - (rf(&[key + 1, ai]) < 0.2) as i32;
        for y in y0..y1 {
            for x in x0..x1 {
                let t = if x == x0 || y == y0 || (rnd && (x == x0 + 1 || x == x1 - 1) && (y == y0 + 1 || y == y1 - 1)) {
                    0
                } else if y == y0 + 1 || x == x0 + 1 {
                    b + 1
                } else if y == y1 - 1 || x == x1 - 1 {
                    b - 1
                } else {
                    b - (rf(&[key + 2, x, y]) > 0.92) as i32 + (rf(&[key + 3, x, y]) > 0.96) as i32
                };
                put(g, x, y, t.clamp(0, 4));
            }
        }
    }
}
fn tx_stone(_v: i64, _t: i64, rf: RF) -> G {
    let mut g = flat(2);
    let ys = [0, 12 + ti(rf(&[0]) * 9.0), TS];
    for r_ in 0..2i64 {
        let c1 = 9 + ti(rf(&[1, r_]) * 14.0);
        let mut xs = vec![0, c1, TS];
        if rf(&[2, r_]) > 0.5 && c1 <= 17 {
            xs.insert(2, c1 + 7 + ti(rf(&[3, r_]) * (25 - c1 - 7) as f64));
        }
        slabs(&mut g, ys[r_ as usize], ys[r_ as usize + 1], &xs, rf, 10 * (r_ + 1), false);
    }
    if rf(&[5]) > 0.5 {
        crack(&mut g, 6 + ti(rf(&[6]) * 18.0), 4 + ti(rf(&[7]) * 18.0), 6, rf, 8, 0, None);
    }
    g
}
fn cuts(a: i64, b: i64, rf: RF, k: &[i64]) -> Vec<i64> {
    let mut e = vec![a];
    while b - e[e.len() - 1] > 10 {
        let mut kk = k.to_vec();
        kk.push(e.len() as i64);
        let last = e[e.len() - 1];
        e.push(last + 6 + ti(rf(&kk) * 5.0));
    }
    if b - e[e.len() - 1] < 5 && e.len() > 1 {
        e.pop();
    }
    e.push(b);
    e
}
fn tx_cobble(_v: i64, _t: i64, rf: RF) -> G {
    let mut g = flat(0);
    let cc = crcs("cobble");
    let fixed = move |k: &[i64]| rp(&[cc, 7777], k);
    for r_ in 0..4 {
        let y0 = r_ * 8;
        if r_ % 2 != 0 {
            slabs(&mut g, y0, y0 + 8, &[-4, 4], &fixed, 40 + r_, true);
            slabs(&mut g, y0, y0 + 8, &cuts(4, 28, rf, &[30, r_]), rf, 50 + r_ * 4, true);
        } else {
            slabs(&mut g, y0, y0 + 8, &cuts(0, 32, rf, &[30, r_]), rf, 50 + r_ * 4, true);
        }
    }
    g
}
fn tx_planks(_v: i64, _t: i64, rf: RF) -> G {
    let mut g = flat(2);
    for k in 0..4 {
        let y0 = k * 8;
        for x in 0..32 {
            g[y0 as usize][x] = 3;
            g[y0 as usize + 6][x] = 1;
            g[y0 as usize + 7][x] = 0;
        }
        for i in 0..2 + ti(rf(&[1, k]) * 2.0) {
            let (y, x, n) = (y0 + 2 + ti(rf(&[2, k, i]) * 4.0), ti(rf(&[3, k, i]) * 32.0), 4 + ti(rf(&[4, k, i]) * 9.0));
            for j in 0..n {
                put(&mut g, x + j, y, 1);
            }
        }
        if rf(&[5, k]) < 0.75 {
            let x = 3 + ti(rf(&[6, k]) * 26.0);
            for y in y0..y0 + 7 {
                put(&mut g, x, y, 0);
                put(&mut g, x + 1, y, 3);
            }
            for dx in [-2, 3] {
                put(&mut g, x + dx, y0 + 2, 0);
                put(&mut g, x + dx, y0 + 4, 0);
            }
        }
        if rf(&[7, k]) < 0.2 {
            let x = 4 + ti(rf(&[8, k]) * 24.0);
            stamp(&mut g, x, y0 + 2, &[".1.", "101", ".1."]);
        }
    }
    g
}
fn tx_tile(_v: i64, _t: i64, rf: RF) -> G {
    let mut g = flat(0);
    for y in 0..TS {
        for x in 0..TS {
            let (u, w) = (x % 16, y % 16);
            g[y as usize][x as usize] = if u == 0 || w == 0 { 1 } else if u == 1 || w == 1 { 4 } else if u == 15 || w == 15 { 2 }
                else { 3 - (rf(&[1, x, y]) > 0.95) as i32 };
        }
    }
    if rf(&[2]) < 0.5 {
        let (sx, sy) = (16 * ti(rf(&[3]) * 2.0), 16 * ti(rf(&[4]) * 2.0));
        stamp(&mut g, sx + 1, sy + 1, &["12", "2."]);
    }
    if rf(&[5]) < 0.35 {
        crack(&mut g, 4 + ti(rf(&[6]) * 6.0) + 16 * ti(rf(&[7]) * 2.0), 3 + 16 * ti(rf(&[8]) * 2.0), 7, rf, 9, 2, None);
    }
    g
}
fn tx_carpet(v: i64, _t: i64, _rf: RF) -> G {
    let mut g = flat(0);
    for y in 0..TS {
        for x in 0..TS {
            let d = (x % 16 - 8).abs() + (y % 16 - 8).abs();
            let mut tone = match d { 0 => 6, 3 => 4, 6 => 5, _ => if d >= 14 { 1 } else { 2 } };
            if tone == 2 && tnoise(x, y, 8, 12, v) > 0.7 && keep(x, y, 0.5) {
                tone = 3;
            }
            g[y as usize][x as usize] = tone;
        }
    }
    g
}
fn tx_snow(v: i64, _t: i64, rf: RF) -> G {
    let mut g = flat(3);
    for k in 0..3 {
        let a = (rf(&[1, k]) - 0.5) * 6.0;
        for x in 0..TS {
            if tnoise(x, k * 11, 8, 13, v) < 0.6 {
                continue;
            }
            let y = k * 11 + 5 + pyround(a * (PI * x as f64 / 32.0).sin());
            put(&mut g, x, y, 4);
            put(&mut g, x, y + 1, 2);
        }
    }
    for i in 0..5 {
        put(&mut g, 2 + ti(rf(&[2, i]) * 28.0), 2 + ti(rf(&[3, i]) * 28.0), 6);
    }
    g
}
fn tx_ice(v: i64, _t: i64, rf: RF) -> G {
    let mut g = flat(3);
    for i in 0..1 + v % 2 {
        let (x, y) = (4 + ti(rf(&[8, i]) * 14.0), 12 + ti(rf(&[9, i]) * 14.0));
        for j in 0..5 + ti(rf(&[10, i]) * 6.0) {
            put(&mut g, x + j, y - j, 4);
            if j % 3 != 0 {
                put(&mut g, x + j + 1, y - j, 4);
            }
        }
    }
    for i in 0..1 + ti(rf(&[1]) * 2.0) {
        crack(&mut g, 6 + ti(rf(&[2, i]) * 16.0), 5 + ti(rf(&[3, i]) * 14.0), 7, rf, 4 + i, 1, Some(4));
    }
    g
}
fn tx_mud(_v: i64, _t: i64, rf: RF) -> G {
    let mut g = flat(2);
    for i in 0..1 + ti(rf(&[1]) * 2.0) {
        let (cx, cy, rx, ry) = (8.0 + rf(&[2, i]) * 16.0, 8.0 + rf(&[3, i]) * 16.0, 3.0 + rf(&[4, i]) * 3.0, 2.0 + rf(&[5, i]) * 1.5);
        for y in (cy - ry).floor() as i64..(cy + ry).ceil() as i64 + 1 {
            for x in (cx - rx).floor() as i64..(cx + rx).ceil() as i64 + 1 {
                let (a, b) = ((x as f64 + 0.5 - cx) / rx, (y as f64 + 0.5 - cy) / ry);
                if a * a + b * b <= 1.0 {
                    put(&mut g, x, y, 1);
                }
            }
        }
        for j in 0..(ti(rx) - 1).max(1) {
            put(&mut g, ti(cx - rx / 2.0) + j, ti(cy - ry / 2.0), 4);
        }
    }
    for i in 0..10 {
        put(&mut g, ti(rf(&[6, i]) * 32.0), ti(rf(&[7, i]) * 32.0), if i % 2 != 0 { 0 } else { 3 });
    }
    g
}
fn tx_water(_v: i64, t: i64, rf: RF) -> G {
    let mut g = flat(2);
    for i in 0..5 + ti(rf(&[0]) * 3.0) {
        let (mut x, y, n, ph) = (4 + ti(rf(&[1, i]) * 20.0), 3 + ti(rf(&[2, i]) * 26.0), 3 + ti(rf(&[3, i]) * 4.0), rf(&[4, i]));
        let s = (2.0 * PI * (t as f64 / 4.0 + ph)).sin();
        x += pyround(1.4 * s);
        for j in 0..n {
            put(&mut g, x + j, y, 3);
        }
        for j in 1..n - 1 {
            put(&mut g, x + j, y + 1, 1);
        }
        if s > 0.2 {
            put(&mut g, x + n / 2, y, 4);
        }
    }
    for i in 0..3 {
        if (t + ti(rf(&[5, i]) * 4.0)) % 4 == 0 {
            put(&mut g, 3 + ti(rf(&[6, i]) * 26.0), 3 + ti(rf(&[7, i]) * 26.0), 4);
        }
    }
    g
}
fn tx_lava(_v: i64, t: i64, rf: RF) -> G {
    let mut g = flat(2);
    let mut crust: HashSet<Cell> = HashSet::new();
    for i in 0..3 + ti(rf(&[1]) * 3.0) {
        let (cx, cy, rx, ry) = (6.0 + rf(&[2, i]) * 20.0, 6.0 + rf(&[3, i]) * 20.0, 2.5 + rf(&[4, i]) * 3.0, 2.0 + rf(&[5, i]) * 2.0);
        for y in (cy - ry).floor() as i64..(cy + ry).ceil() as i64 + 1 {
            for x in (cx - rx).floor() as i64..(cx + rx).ceil() as i64 + 1 {
                let (dx, dy) = ((x as f64 + 0.5 - cx) / rx, (y as f64 + 0.5 - cy) / ry);
                if dx * dx + dy * dy <= 1.0 {
                    crust.insert((x.rem_euclid(TS), y.rem_euclid(TS)));
                    put(&mut g, x, y, if dx + dy < -0.5 { 1 } else { 0 });
                }
            }
        }
    }
    for &(x, y) in crust.iter() {
        for (nx, ny) in [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)] {
            if !crust.contains(&(nx.rem_euclid(TS), ny.rem_euclid(TS))) {
                put(&mut g, nx, ny, if (t + nx + ny).rem_euclid(4) == 0 { 4 } else { 3 });
            }
        }
    }
    let (bx, by, bt) = (4 + ti(rf(&[6]) * 24.0), 4 + ti(rf(&[7]) * 24.0), ti(rf(&[8]) * 4.0));
    if !crust.contains(&(bx.rem_euclid(TS), by.rem_euclid(TS))) {
        if t == bt {
            stamp(&mut g, bx - 1, by - 1, &[".4.", "424", ".4."]);
        } else if t == (bt + 1) % 4 {
            put(&mut g, bx, by, 4);
        }
    }
    g
}
const LILY: [&str; 4] = ["55.5", "5555", ".55.", ".00."];
const REED: [&str; 5] = ["5.5.", "5.55", "5.5.", "35.5", "3.3."];
fn tx_swamp(v: i64, _t: i64, rf: RF) -> G {
    let mut g = flat(1);
    for i in 0..3 + ti(rf(&[0]) * 3.0) {
        let (x, y, n) = (2 + ti(rf(&[1, i]) * 22.0), 2 + ti(rf(&[2, i]) * 28.0), 4 + ti(rf(&[3, i]) * 5.0));
        for j in 0..n {
            put(&mut g, x + j, y, if 0 < j && j < n - 1 { 3 } else { 2 });
        }
        put(&mut g, x + n / 2, y, 4);
    }
    for i in 0..2 + ti(rf(&[5]) * 3.0) {
        let (x, y) = (2 + ti(rf(&[6, i]) * 28.0), 2 + ti(rf(&[7, i]) * 28.0));
        let s: &[&str] = if rf(&[8, i]) < 0.5 { &[".2.", "2.2", ".2."] } else { &["2"] };
        stamp(&mut g, x, y, s);
    }
    for i in 0..ti(rf(&[9]) * 3.0) {
        let (x, y) = (3 + ti(rf(&[2, i, 1]) * 24.0), 3 + ti(rf(&[3, i, 1]) * 24.0));
        stamp(&mut g, x, y, &LILY);
        if rf(&[4, i]) < 0.4 {
            put(&mut g, x + 1, y + 1, 6);
        }
    }
    if v % 3 == 1 {
        stamp(&mut g, 4 + ti(rf(&[10]) * 22.0), 4 + ti(rf(&[11]) * 22.0), &REED);
    }
    g
}
fn tx_ash(_v: i64, _t: i64, rf: RF) -> G {
    let mut g = flat(2);
    for i in 0..12 {
        put(&mut g, ti(rf(&[1, i]) * 32.0), ti(rf(&[2, i]) * 32.0), if i % 3 != 0 { 0 } else { 4 });
    }
    for i in 0..ti(rf(&[3]) * 3.0) {
        let (x, y) = (3 + ti(rf(&[4, i]) * 26.0), 3 + ti(rf(&[5, i]) * 26.0));
        put(&mut g, x, y, 5);
        put(&mut g, x, y + 1, 6);
    }
    g
}
fn tx_rock(_v: i64, _t: i64, rf: RF) -> G {
    let mut g = flat(2);
    for i in 0..2 + ti(rf(&[1]) * 2.0) {
        crack(&mut g, 4 + ti(rf(&[2, i]) * 22.0), 3 + ti(rf(&[3, i]) * 20.0), 6 + ti(rf(&[4, i]) * 5.0), rf, 5 + i, 0, Some(3));
    }
    for i in 0..2 + ti(rf(&[6]) * 3.0) {
        blob(&mut g, 5.0 + rf(&[7, i]) * 22.0, 5.0 + rf(&[8, i]) * 22.0, 1.5 + rf(&[9, i]) * 2.0, 1.2 + rf(&[10, i]), 3);
    }
    for i in 0..10 {
        put(&mut g, ti(rf(&[11, i]) * 32.0), ti(rf(&[12, i]) * 32.0), if i % 2 != 0 { 1 } else { 3 });
    }
    g
}
fn tx_field(_v: i64, _t: i64, rf: RF) -> G {
    let mut g = flat(0);
    for y in 0..32 {
        g[y] = [[4, 3, 3, 2, 1, 1, 0, 2][y % 8]; 32];
    }
    for y in (0..TS).step_by(8) {
        for x in (1..TS).step_by(4) {
            if rf(&[1, x, y]) > 0.2 {
                put(&mut g, x, y + 1, 5);
                put(&mut g, x, y, 6);
                put(&mut g, x + 1, y + 1, 5);
            }
        }
    }
    g
}
fn tex(t: usize, v: i64, f: i64) -> Rc<G> {
    cached(|c| &mut c.tex, (t, v, f), usize::MAX, || {
        let kid = crcs(ORDER[t]);
        let rf = move |k: &[i64]| rp(&[kid, v], k);
        let fr = f.rem_euclid(frames(t));
        let fun: fn(i64, i64, RF) -> G = match ORDER[t] {
            "rock" => tx_rock, "field" => tx_field, "grass" => tx_grass, "dirt" => tx_dirt, "sand" => tx_sand,
            "stone" => tx_stone, "cobble" => tx_cobble, "planks" => tx_planks, "tile" => tx_tile, "carpet" => tx_carpet,
            "snow" => tx_snow, "ice" => tx_ice, "mud" => tx_mud, "water" => tx_water, "lava" => tx_lava, "swamp" => tx_swamp,
            _ => tx_ash,
        };
        Rc::new(fun(v, fr, &rf))
    })
}

// ---------------------------------------------------------------- walls

fn face(m: &str, x: i64, ry: i64, fh: i64, s: i64) -> i32 {
    if m == "stone" || m == "brick" {
        let (rh, bw) = if m == "stone" { (8, 16) } else { (6, 12) };
        let r_ = ry.div_euclid(rh);
        let xx = x + (r_ & 1) * (bw / 2);
        let (u, v, b) = (xx.rem_euclid(bw), ry.rem_euclid(rh), xx.div_euclid(bw).rem_euclid(MP / bw));
        if u == 0 || v == rh - 1 {
            return if m == "stone" { 0 } else { 5 };
        }
        let base = 2 + (r(&[s, 11, b, r_]) > 0.75) as i32 - (r(&[s, 12, b, r_]) > 0.8) as i32;
        if v == 0 || u == 1 {
            return (base + 1).min(4);
        }
        if v == rh - 2 || u == bw - 1 {
            return base - 1;
        }
        return base - (r(&[s, 13, x, ry]) > 0.93) as i32;
    }
    if m == "wood" {
        if ry < 4 {
            return if ry == 1 { 3 } else { 1 };
        }
        if ry >= fh - 5 {
            return if ry == fh - 5 { 3 } else { 1 };
        }
        let u = x.rem_euclid(8);
        return match u {
            0 => 0,
            1 => 3,
            7 => 1,
            _ => if (u == 3 || u == 5) && r(&[s, 21, x, ry.div_euclid(3)]) > 0.75 { 1 } else { 2 },
        };
    }
    let i = (((ry & 127) << 7) | ((x + s * 37) & 127)) as usize;
    if m == "cave" || m == "cliff" {
        let mut n = ptile(31, 8)[i] * 0.65 + ptile(32, 4)[i] * 0.35;
        if m == "cliff" {
            n = n * 0.7 + ptile(33, 16)[((x * 5 + s) & 127) as usize] * 0.3;
            if (x + ti(ptile(34, 8)[i] * 6.0)).rem_euclid(11) == 0 {
                return 0;
            }
        }
        let mut tone = (ti(n * 4.4 + dith(x, ry) * 0.6) as i32).clamp(0, 4);
        if ry < 3 {
            tone = (tone + 1).min(4);
        } else if ry as f64 > fh as f64 * 0.65 {
            tone = (tone - 1).max(0);
        }
        return tone;
    }
    if m == "hedge" {
        let mut tone = 1 + ti(ptile(41, 4)[i] * 2.6 + dith(x, ry) * 0.5) as i32;
        if x.rem_euclid(3) == 0 && ry.rem_euclid(3) == 1 && r(&[s, 42, x, ry]) > 0.55 {
            tone = 4;
        }
        if ry > fh - 6 {
            tone = (tone - 1).max(0);
        }
        return tone.clamp(0, 4);
    }
    if ry >= fh - 6 {
        return if ry == fh - 6 { 6 } else { 5 };
    }
    if ry == fh.div_euclid(2) {
        return 1;
    }
    3 - (r(&[s, 51, x, ry]) > 0.9) as i32 + (ry < 2) as i32
}

fn cap_tone(m: &str, x: i64, y: i64, s: i64) -> i32 {
    let i = (((y & 127) << 7) | ((x + s * 37) & 127)) as usize;
    match m {
        "hedge" => 2 + (ptile(43, 4)[i] > 0.55) as i32 - (ptile(44, 4)[i] < 0.3) as i32,
        "cave" | "cliff" => if ptile(35, 4)[i] + dith(x, y) * 0.3 > 0.55 { 1 } else { 0 },
        "wood" => if y.rem_euclid(8) != 0 { 1 } else { 0 },
        "plaster" => 2,
        _ => {
            let (u, v) = ((x + (y.div_euclid(8) & 1) * 8).rem_euclid(16), y.rem_euclid(8));
            if u == 0 || v == 0 { 1 } else { 2 }
        }
    }
}
fn cap_row(m: &'static str, x0: i64, y: i64, s: i64) -> [u8; 32] {
    cached(|c| &mut c.cap_row, (m, x0, y, s), 8192, || {
        let mut o = [0u8; 32];
        for (px, v) in o.iter_mut().enumerate() {
            *v = cap_tone(m, x0 + px as i64, y, s) as u8;
        }
        o
    })
}
fn door_tone(m: &str, px: i64, ry: i64, fh: i64) -> Option<i32> {
    let u = px as f64 - 15.5;
    let top = if fh > 40 { fh - 46 } else { 4 };
    let top_u = if matches!(m, "stone" | "brick" | "plaster") { (top + 10) as f64 - (0.0f64).max(100.0 - u * u).sqrt() } else { top as f64 };
    if u.abs() < 10.0 && ry as f64 >= top_u {
        return Some(if ry >= fh - 4 { 8 } else { 7 });
    }
    if u.abs() < 12.0 && ry as f64 >= top_u - 2.0 {
        return Some(if u < 0.0 { 4 } else { 1 });
    }
    None
}
fn window_tone(px: i64, ry: i64, fh: i64, bars: bool) -> Option<i32> {
    let u = px as f64 - 15.5;
    let (top, bot) = if fh > 40 { (10, 32) } else { (6, 22) };
    let au = u.abs();
    if au < 8.0 && top <= ry && ry <= bot {
        if au > 6.5 || ry == top || ry == bot {
            return Some(0);
        }
        if bars {
            return Some(if px % 4 == 0 { 4 } else { 7 });
        }
        if px == 15 || px == 16 || ry == (top + bot) / 2 {
            return Some(1);
        }
        return Some(if (px + ry) % 12 < 2 { 11 } else if ry < (top + bot) / 2 { 10 } else { 9 });
    }
    if au < 9.0 && ry == bot + 1 {
        return Some(4);
    }
    if au < 9.0 && ry == bot + 2 {
        return Some(0);
    }
    None
}
fn stair_tone(px: i64, ry: i64) -> i32 {
    if px < 4 {
        return if px == 0 { 3 } else if px < 3 { 2 } else { 0 };
    }
    if px > 27 {
        return if px == 28 { 0 } else { 1 };
    }
    let b = ry.rem_euclid(6);
    match b { 0 => 6, 1 => 4, 2 | 3 => 2, 4 => 1, _ => 0 }
}
#[allow(clippy::too_many_arguments)]
fn face_block(m: &'static str, xi: i64, k: i64, fhc: i64, lft: bool, rgt: bool, door: bool, win: bool, bars: bool, stairs: bool,
              seed: i64, pal: &[Rgb]) -> Rc<(Vec<Rgb>, Vec<(usize, usize)>)> {
    cached(|c| &mut c.face_block, (m, xi, k, fhc, lft, rgt, door, win, bars, stairs, seed, pal.to_vec()), 8192, || {
        let fh = fhc * TS;
        let (mut rows, mut holes) = (Vec::with_capacity(1024), vec![]);
        for py in 0..TS {
            let ry = (k - 1) * TS + py;
            for px in 0..TS {
                let x = xi * TS + px;
                let mut tone = if stairs { Some(stair_tone(px, ry)) } else if door { door_tone(m, px, ry, fh) } else { None };
                if tone.is_none() && win {
                    tone = window_tone(px, ry, fh, bars);
                }
                let tn = match tone {
                    None => {
                        let mut tn = face(m, x, ry, fh, seed);
                        let jag = if organic(m) && k == 1 { ti(ptile(96, 8)[(x & 127) as usize] * 6.0) } else { 0 };
                        if ry < jag {
                            tn = if ry == jag - 1 { 0 } else { cap_tone(m, x, ry, seed) };
                        } else if ry == 0 {
                            tn = 0;
                        } else if ry >= fh - 2 && tn < 5 {
                            tn = (tn - 1).max(0);
                        }
                        if px == 0 && !lft && tn < 5 {
                            tn = (tn + 1).min(4);
                        } else if px == TS - 1 && !rgt && tn < 5 {
                            tn = (tn - 1).max(0);
                        }
                        tn
                    }
                    Some(tn) => {
                        if stairs || tn == 7 || tn == 8 {
                            holes.push((px as usize, py as usize));
                        }
                        tn
                    }
                };
                rows.push(pal[tn as usize]);
            }
        }
        Rc::new((rows, holes))
    })
}

pub type Faces = HashMap<Cell, (&'static str, i64, i64)>;
/// {(x, y): (material, k, cap_row)}: the k-th face row under every cap that has no cap below it.
pub fn faces_of(cap: &HashMap<Cell, &'static str>, h: i64) -> Faces {
    let mut out = HashMap::new();
    for (&(x, y0), &m) in cap {
        if cap.contains_key(&(x, y0 + 1)) {
            continue;
        }
        for k in 1..=fh_of(m) {
            if y0 + k >= h || cap.contains_key(&(x, y0 + k)) {
                break;
            }
            out.insert((x, y0 + k), (m, k, y0));
        }
    }
    out
}

// ---------------------------------------------------------------- the renderer

/// env.py's layout dict L. pal / wpal: every terrain (indexed by ORDER) / every wall material.
#[derive(Clone)]
pub struct Layout {
    pub w: i64,
    pub h: i64,
    pub v: Vec<Vec<usize>>,
    pub pal: Vec<Vec<Rgb>>,
    pub seed: i64,
    pub origin: Cell,
    pub cap: HashMap<Cell, &'static str>,
    pub wpal: HashMap<&'static str, Vec<Rgb>>,
    pub door: HashSet<Cell>,
    pub window: HashSet<Cell>,
    pub bars: bool,
    pub side_window: HashSet<Cell>,
    pub bridge: HashMap<Cell, char>,
    pub stairs: HashSet<Cell>,
    pub cliff_top: HashMap<Cell, usize>,
}
impl Layout {
    pub fn new(w: i64, h: i64, v: Vec<Vec<usize>>, seed: i64) -> Self {
        Layout { w, h, v, pal: pal_all(), seed, origin: (0, 0), cap: HashMap::new(), wpal: wpal_all(), door: HashSet::new(),
            window: HashSet::new(), bars: false, side_window: HashSet::new(), bridge: HashMap::new(), stairs: HashSet::new(),
            cliff_top: HashMap::new() }
    }
}

/// Layout -> (flat RGB, flat depth, faces) (env._render).
pub fn render(l: &Layout, t: i64) -> (Vec<Rgb>, Vec<i64>, Faces) {
    let (w, h, seed) = (l.w, l.h, l.seed);
    let (gx, gy) = l.origin;
    let ox = gx * TS + ti(r(&[seed, 3]) * MP as f64);
    let oy = gy * TS + ti(r(&[seed, 4]) * MP as f64);
    let (wp, hp) = ((w * TS) as usize, (h * TS) as usize);
    let mut present = [false; 17];
    for row in &l.v {
        for &n in row {
            present[n] = true;
        }
    }
    let names: Vec<usize> = (0..17).filter(|&n| present[n]).collect();
    let mut tid = [0u8; 17];
    for (i, &n) in names.iter().enumerate() {
        tid[n] = i as u8;
    }
    let pals: Vec<&Vec<Rgb>> = names.iter().map(|&n| &l.pal[n]).collect();
    let liq: Vec<bool> = names.iter().map(|&n| liquid(n)).collect();
    let hrd: Vec<bool> = names.iter().map(|&n| hard(n)).collect();
    let idx = |t: usize| if present[t] { tid[t] as i32 } else { -1 };
    let (lava, water, swamp, carpet) = (idx(T_LAVA), idx(T_WATER), idx(T_SWAMP), idx(T_CARPET));
    let vi: Vec<Vec<u8>> = l.v.iter().map(|row| row.iter().map(|&n| tid[n]).collect()).collect();
    let edge = edge_tab();
    let mut own = vec![0u8; wp * hp];
    let (wu, hu) = (w as usize, h as usize);
    let mut uni = vec![vec![-1i32; wu]; hu];
    let sms: Vec<f64> = (0..TS).map(|p| sm((p as f64 + 0.5) / TS as f64)).collect();
    for cy in 0..hu {
        for cx in 0..wu {
            let (a, b, c, d) = (vi[cy][cx], vi[cy][cx + 1], vi[cy + 1][cx], vi[cy + 1][cx + 1]);
            if a == b && b == c && c == d {
                uni[cy][cx] = a as i32;
                for py in 0..32 {
                    let i = (cy * 32 + py) * wp + cx * 32;
                    own[i..i + 32].fill(a);
                }
                continue;
            }
            let mut ups = vec![a, b, c, d];
            ups.sort();
            ups.dedup();
            let low = ups.remove(0);
            for py in 0..32usize {
                let yy = (cy * 32 + py) as i64;
                let (sy, top) = (sms[py], py < 16);
                let er = (((yy + oy) & 127) << 7) as usize;
                let (i0, xo) = (yy as usize * wp + cx * 32, (cx * 32) as i64 + ox);
                let fs: Vec<(u8, bool, f64, f64, (bool, bool))> = ups.iter().map(|&tt| {
                    let (ia, ib, ic, id) = ((a >= tt) as i32, (b >= tt) as i32, (c >= tt) as i32, (d >= tt) as i32);
                    (tt, hrd[tt as usize], ia as f64 + (ic - ia) as f64 * sy - 0.5, (ib - ia) as f64 + (ia - ib - ic + id) as f64 * sy,
                     ((if top { a } else { c }) >= tt, (if top { b } else { d }) >= tt))
                }).collect();
                for px in 0..32usize {
                    let (mut o, sx, e) = (low, sms[px], edge[er | ((xo + px as i64) & 127) as usize]);
                    for &(tt, hd, aa, bb, q) in &fs {
                        let on = if hd { if px >= 16 { q.1 } else { q.0 } } else { aa + bb * sx + e > 0.0 };
                        if on {
                            o = tt;
                        }
                    }
                    own[i0 + px] = o;
                }
            }
        }
    }
    let w2 = wp + 4;
    let mut own2: Vec<u8> = Vec::with_capacity(w2 * (hp + 4));
    for yy in -2..hp as i64 + 2 {
        let s0 = yy.clamp(0, hp as i64 - 1) as usize * wp;
        let rr_ = &own[s0..s0 + wp];
        own2.extend([rr_[0], rr_[0]]);
        own2.extend_from_slice(rr_);
        own2.extend([rr_[wp - 1], rr_[wp - 1]]);
    }

    let mut img = vec![[0u8; 3]; wp * hp];
    let full: Vec<usize> = (0..32).collect();
    let rim4: Vec<usize> = vec![0, 1, 30, 31];
    type TexE = (Rc<G>, i32, Option<Rc<Vec<i8>>>, Rc<Vec<Rgb>>);
    for cy in 0..hu {
        for cx in 0..wu {
            let tt = uni[cy][cx];
            let mut rim = &full;
            let (gcx, gcy) = (cx as i64 + gx, cy as i64 + gy);
            let (bxo, byo) = (((cx * 32) as i64 + ox) & 127, ((cy * 32) as i64 + oy) & 127);
            if tt >= 0 {
                let n = names[tt as usize];
                let blk = block(n, ti(r(&[seed, 77, gcx, gcy, n as i64]) * NV as f64), t.rem_euclid(frames(n)), pals[tt as usize], bxo, byo);
                for py in 0..32 {
                    let i = (cy * 32 + py) * wp + cx * 32;
                    img[i..i + 32].copy_from_slice(&blk[py * 32..py * 32 + 32]);
                }
                let all = (cy.saturating_sub(1)..(cy + 2).min(hu)).all(|ny| (cx.saturating_sub(1)..(cx + 2).min(wu)).all(|nx| uni[ny][nx] == tt));
                if all {
                    continue;
                }
                rim = &rim4;
            }
            let mut texs: Vec<Option<TexE>> = vec![None; names.len()];
            for py in 0..32usize {
                let yy = cy * 32 + py;
                let pr = ((((yy as i64) + oy) & 127) << 7) as usize;
                let pxs = if py < 2 || py >= 30 { &full } else { rim };
                for &px in pxs.iter() {
                    let xx = cx * 32 + px;
                    let (i, j) = (yy * wp + xx, (yy + 2) * w2 + xx + 2);
                    let o = own2[j];
                    let ou = o as usize;
                    if texs[ou].is_none() {
                        let n = names[ou];
                        let (v_, f_) = (ti(r(&[seed, 77, gcx, gcy, n as i64]) * NV as f64), t.rem_euclid(frames(n)));
                        let p = patch(n);
                        texs[ou] = Some((tex(n, v_, f_), p.map(|x| x.0).unwrap_or(-9), p.map(|_| pdelta(n, f_)),
                                         block(n, v_, f_, pals[ou], bxo, byo)));
                    }
                    let tx = texs[ou].as_ref().unwrap();
                    let (up, lf, rt, dn) = (own2[j - w2], own2[j - 1], own2[j + 1], own2[j + w2]);
                    let oi = o as i32;
                    if up == o && lf == o && rt == o && dn == o && oi != water && oi != carpet {
                        img[i] = tx.3[py * 32 + px];
                        continue;
                    }
                    let mut tone = tx.0[py][px];
                    if tone == tx.1 {
                        tone += tx.2.as_ref().unwrap()[pr | ((xx as i64 + ox) & 127) as usize] as i32;
                    }
                    let mx = up.max(lf).max(rt).max(dn);
                    let mn = up.min(lf).min(rt).min(dn);
                    let (hi, lo) = (mx > o, mn < o);
                    if hi {
                        if liq[ou] {
                            tone = if oi == swamp { 3 } else { 4 };
                        } else if (up > o || lf > o) && tone < 5 {
                            tone = (tone - 1).max(0);
                        }
                    } else if oi == water && own2[j - 2 * w2].max(own2[j - 2]).max(own2[j + 2]).max(own2[j + 2 * w2]) > o {
                        if ((xx + yy) as i64 + t).rem_euclid(3) == 0 {
                            tone = 4;
                        }
                    }
                    if lo && !hi {
                        if [up, lf, rt, dn].iter().any(|&q| q as i32 == lava) {
                            tone = 0;
                        } else if hrd[ou] || dn < o {
                            tone = 0;
                        } else if rt < o {
                            tone = 1;
                        } else if tone < 5 {
                            tone = (tone + 1).min(4);
                        }
                    } else if oi == carpet && own2[j - 2 * w2].min(own2[j - 2]).min(own2[j + 2]).min(own2[j + 2 * w2]) < o {
                        tone = 5;
                    }
                    img[i] = pals[ou][tone as usize];
                }
            }
        }
    }

    let wood = l.wpal.get("wood").cloned().unwrap_or_else(|| wpal_all()["wood"].clone());
    for (&(x, y), &ori) in &l.bridge {
        bridge(&mut img, wp, x, y, ori, &wood);
    }
    let mut depth = vec![-1i64; wp * hp];
    let cap = &l.cap;
    if cap.is_empty() {
        return (img, depth, HashMap::new());
    }
    let faces = faces_of(cap, h);
    let ex = extra();
    let wpal: HashMap<&str, Vec<Rgb>> = cap.values().map(|&m| (m, l.wpal[m].iter().chain(ex.iter()).copied().collect())).collect();
    let jt = ptile(95, 8);
    let jj = |i: i64| jt[i as usize];
    let mut capm = vec![0u8; wp * hp];
    let free = |c: Cell| !cap.contains_key(&c) && !faces.contains_key(&c);
    for (&(x, y), &m) in cap {
        let opn = [0 < x && free((x - 1, y)), x < w - 1 && free((x + 1, y)), 0 < y && free((x, y - 1)), y < h - 1 && free((x, y + 1))];
        let jag = organic(m) && opn.iter().any(|&b| b);
        for py in 0..TS {
            let yy = y * TS + py;
            let i0 = (yy * wp as i64 + x * TS) as usize;
            if !jag {
                capm[i0..i0 + 32].fill(1);
                continue;
            }
            for px in 0..TS {
                let xx = x * TS + px;
                let hit = (opn[0] && px < 1 + ti(jj((((yy + oy) & 127) << 7) | ((x * 7) & 127)) * 4.0))
                    || (opn[1] && TS - 1 - px < 1 + ti(jj((((yy + oy) & 127) << 7) | ((x * 7 + 61) & 127)) * 4.0))
                    || (opn[2] && py < 1 + ti(jj((((y * 7) & 127) << 7) | ((xx + ox) & 127)) * 4.0))
                    || (opn[3] && TS - 1 - py < 1 + ti(jj((((y * 7 + 61) & 127) << 7) | ((xx + ox) & 127)) * 4.0));
                if !hit {
                    capm[i0 + px as usize] = 1;
                }
            }
        }
    }
    let mut c2 = vec![1u8; 2 * w2];
    for y in 0..hp {
        c2.extend([1, 1]);
        c2.extend_from_slice(&capm[y * wp..(y + 1) * wp]);
        c2.extend([1, 1]);
    }
    c2.extend(vec![1u8; 2 * w2]);

    for (&(x, y), &(m, k, y0)) in &faces {
        let fb = face_block(m, (x + gx) & 3, k, fh_of(m), faces.contains_key(&(x - 1, y)), faces.contains_key(&(x + 1, y)),
            l.door.contains(&(x, y0)), l.window.contains(&(x, y0)), l.bars, l.stairs.contains(&(x, y)), seed, &wpal[m]);
        let z = (y0 + fh_of(m) + 1) * TS;
        for py in 0..32usize {
            let i = (y as usize * 32 + py) * wp + x as usize * 32;
            img[i..i + 32].copy_from_slice(&fb.0[py * 32..py * 32 + 32]);
            depth[i..i + 32].fill(z);
        }
        for &(px, py) in &fb.1 {
            depth[(y as usize * 32 + py) * wp + x as usize * 32 + px] = -1;
        }
    }
    for (&(x, y), &(m, k, _)) in &faces {
        if m == "cliff" && k == fh_of(m) && y + 1 < h && free((x, y + 1)) {
            for px in 0..TS {
                let xx = x * TS + px;
                let d = 3 + ti(jt[((xx + ox) & 127) as usize] * 4.0);
                for py in 0..d {
                    let i = (((y + 1) * TS + py) * wp as i64 + xx) as usize;
                    let c = img[i];
                    img[i] = [(c[0] as u32 * 5 / 8) as u8, (c[1] as u32 * 5 / 8) as u8, (c[2] as u32 * 3 / 4) as u8];
                }
            }
        }
    }
    for (&(x, y), &m) in cap {
        let pal = &wpal[m];
        let cliff = m == "cliff";
        let fhm = fh_of(m);
        let z = if cliff { -1 } else { (y + fhm + 1) * TS };
        let lip = y == h - 1 && !cliff;
        let (mut tp, mut tpal, mut blk): (Vec<Rgb>, Vec<Rgb>, Rc<Vec<Rgb>>) = (vec![], vec![], Rc::new(vec![]));
        if cliff {
            let tn = l.cliff_top.get(&(x, y)).copied().unwrap_or(T_GRASS);
            tp = l.pal[tn].clone();
            tpal = vec![tp[1], tp[2], tp[3], tp[4], tp[4]];
            tpal.extend_from_slice(&tp[5..]);
            blk = block(tn, ti(r(&[seed, 77, x + gx, y + gy, tn as i64]) * NV as f64), t.rem_euclid(frames(tn)), &tpal,
                        (x * TS + ox) & 127, (y * TS + oy) & 127);
        }
        let side = l.side_window.contains(&(x, y));
        let inner = !lip && !side && (-1..=1).all(|dx: i64| (-1..=1).all(|dy: i64| {
            cap.contains_key(&(x + dx, y + dy)) || !(0 <= x + dx && x + dx < w && 0 <= y + dy && y + dy < h)
        }));
        for py in 0..TS {
            let yy = y * TS + py;
            let i0 = (yy * wp as i64 + x * TS) as usize;
            let j0 = ((yy + 2) * w2 as i64 + x * TS + 2) as usize;
            let crow = || cap_row(m, (x * TS) & 127, yy & 127, seed & 127);
            let pu = py as usize;
            if inner {
                if cliff {
                    img[i0..i0 + 32].copy_from_slice(&blk[pu * 32..pu * 32 + 32]);
                } else {
                    let cr = crow();
                    for px in 0..32 {
                        img[i0 + px] = pal[cr[px] as usize];
                    }
                }
                depth[i0..i0 + 32].fill(z);
                continue;
            }
            let mut pxs: Vec<usize> = (0..32).collect();
            if (6..24).contains(&py) && !side {
                if cliff {
                    img[i0 + 6..i0 + 26].copy_from_slice(&blk[pu * 32 + 6..pu * 32 + 26]);
                } else {
                    let cr = crow();
                    for px in 6..26 {
                        img[i0 + px] = pal[cr[px] as usize];
                    }
                }
                depth[i0 + 6..i0 + 26].fill(z);
                pxs = vec![0, 1, 2, 3, 4, 5, 26, 27, 28, 29, 30, 31];
            }
            for px in pxs {
                let (i, j) = (i0 + px, j0 + px);
                if capm[i] == 0 {
                    continue;
                }
                let xx = x * TS + px as i64;
                let mut tone: Option<i32> = if lip && py >= 24 {
                    Some(if py == 24 { 0 } else { face(m, xx, fhm * TS - 32 + py, fhm * TS, seed) })
                } else if !(c2[j - 1] != 0 && c2[j + 1] != 0 && c2[j - w2] != 0 && c2[j + w2] != 0 && c2[j - w2 - 1] != 0
                    && c2[j - w2 + 1] != 0 && c2[j + w2 - 1] != 0 && c2[j + w2 + 1] != 0) {
                    Some(0)
                } else if c2[j - 2 * w2] == 0 || c2[j - 2] == 0 {
                    Some(-3)
                } else if c2[j + 2 * w2] == 0 || c2[j + 2] == 0 {
                    Some(-1)
                } else {
                    None
                };
                let u = px as f64 - 15.5;
                if side && u.abs() < 5.0 && (5..=26).contains(&py) {
                    tone = Some(if u.abs() > 3.6 || py == 5 || py == 26 { 0 } else if py == 15 { 1 }
                        else if (px as i64 + py) % 9 < 2 { 11 } else if py < 15 { 10 } else { 9 });
                }
                img[i] = if cliff {
                    match tone { Some(0) => tp[0], Some(-1) => tpal[1], Some(-3) => tpal[4], _ => blk[pu * 32 + px] }
                } else {
                    match tone { None => pal[crow()[px] as usize], Some(tn) => pal[tn.unsigned_abs() as usize] }
                };
                depth[i] = z;
            }
        }
    }
    (img, depth, faces)
}

fn bridge(img: &mut [Rgb], wp: usize, x: i64, y: i64, ori: char, pal: &[Rgb]) {
    for py in 0..TS {
        for px in 0..TS {
            let (along, across) = if ori == 'h' { (x * TS + px, py) } else { (y * TS + py, px) };
            if across == 0 || across == 31 {
                continue;
            }
            let tone = if across == 1 || across == 2 || across == 28 || across == 29 {
                let post = along % 16 == 0 || along % 16 == 1;
                if post { if along % 16 == 0 { 4 } else { 1 } } else if across < 3 { if across == 1 { 4 } else { 3 } } else if across == 28 { 2 } else { 1 }
            } else if across == 30 {
                0
            } else {
                let b = along % 6;
                if b == 0 { 0 } else if b == 1 { 3 } else if (across == 6 || across == 25) && b == 3 { 1 } else { 2 }
            };
            img[((y * TS + py) as usize) * wp + (x * TS + px) as usize] = pal[tone];
        }
    }
}

fn rows_grid(img: &[Rgb], wp: usize, hp: usize) -> Grid {
    Grid { w: wp, h: hp, px: img.iter().map(|c| [c[0], c[1], c[2], 255]).collect() }
}

// ---------------------------------------------------------------- tiles API

pub fn is_col(c: &str) -> bool {
    (c.starts_with('#') && c.chars().count() == 7 && c[1..].chars().all(|ch| "0123456789abcdef".contains(ch))) || weapon::named(c).is_some()
}
pub fn ramp5(c0: &str) -> Vec<Rgb> {
    let c = weapon::named(c0).unwrap_or(c0);
    if !c.starts_with('#') {
        return weapon::ramp(c)[1..6].to_vec();
    }
    let x = hex_rgb(c);
    let (h, s, v) = rgb_to_hsv(x[0] as f64 / 255.0, x[1] as f64 / 255.0, x[2] as f64 / 255.0);
    [(0.45, 1.1, -0.035), (0.68, 1.05, -0.018), (1.0, 1.0, 0.0), (1.2, 0.88, 0.015), (1.4, 0.7, 0.03)].iter().map(|&(vm, smul, dh)| {
        let (r_, g, b) = hsv_to_rgb(pymod(h + dh, 1.0), (s * smul).min(1.0), (v * vm).min(1.0));
        [pyround(255.0 * r_) as u8, pyround(255.0 * g) as u8, pyround(255.0 * b) as u8]
    }).collect()
}
pub fn recol(pal: &[Rgb], col: Option<&str>) -> Vec<Rgb> {
    match col {
        Some(c) if !c.is_empty() => ramp5(c).into_iter().chain(pal[5..].iter().copied()).collect(),
        _ => pal.to_vec(),
    }
}
/// One 32 x 32 RGBA terrain tile.
pub fn tile(terrain: &str, variant: i64, t: i64, color: Option<&str>) -> Grid {
    let n = prio(terrain).expect("terrain");
    let v = variant.rem_euclid(NV);
    let blk = block(n, v, t.rem_euclid(frames(n)), &recol(&pal_of(n), color), (v * 32) & 127, (v * 64) & 127);
    rows_grid(&blk, 32, 32)
}
/// One 32 x 32 autotile: mask bits = corners covered by `upper` (1 TL, 2 TR, 4 BL, 8 BR).
pub fn transition(lower: &str, upper: &str, mask: i64, t: i64, seed: i64) -> Grid {
    let (lo, up) = (prio(lower).expect("terrain"), prio(upper).expect("terrain"));
    let c: Vec<usize> = [1, 2, 4, 8].iter().map(|b| if mask & b != 0 { up } else { lo }).collect();
    let l = Layout::new(1, 1, vec![vec![c[0], c[1]], vec![c[2], c[3]]], seed);
    rows_grid(&render(&l, t).0, 32, 32)
}

// ---------------------------------------------------------------- tags

#[derive(Clone, Debug, Default)]
pub struct Spec {
    pub place: Option<&'static str>,
    pub floor: Option<usize>,
    pub wall: Option<&'static str>,
    pub time: Option<String>,
    pub weather: Option<String>,
    pub mood: Option<String>,
    pub light: Option<String>,
    pub seed: Option<i64>,
    pub recolor: HashMap<String, String>,
    pub wrecolor: HashMap<String, String>,
    pub used: Vec<String>,
    pub ignored: Vec<String>,
}
/// Tags -> scene spec (env.build).
pub fn build(tags: &[String]) -> Spec {
    let mut sp = Spec::default();
    for tag in tags {
        let low = tag.trim().to_lowercase();
        let (mut key, mut val) = match low.find(':') {
            Some(i) => (low[..i].to_string(), low[i + 1..].to_string()),
            None => (String::new(), low.clone()),
        };
        if !low.contains(':') {
            key = String::new();
            val = low.clone();
        }
        let val = val.trim().replace(' ', "_");
        let parts: Vec<&str> = val.split(':').collect();
        let mut ok = false;
        if key.is_empty() {
            if let Some(p) = place_cfg(&val).map(|p| p.name).or_else(|| syn(PLACE_SYN, &val)) {
                sp.place = Some(place_cfg(p).map(|x| x.name).unwrap_or(p));
                ok = true;
            } else if time_amb(&val).is_some() {
                sp.time = Some(val.clone());
                ok = true;
            } else if WEATHER.contains(&val.as_str()) {
                sp.weather = Some(val.clone());
                ok = true;
            } else if MOOD.iter().any(|m| m.0 == val) {
                sp.mood = Some(val.clone());
                ok = true;
            }
        } else if key == "place" {
            let v = syn(PLACE_SYN, &val).unwrap_or(&val);
            if let Some(p) = place_cfg(v) {
                sp.place = Some(p.name);
                ok = true;
            }
        } else if matches!(key.as_str(), "floor" | "ground" | "terrain") && parts.len() <= 2 {
            let mut ter: Option<String> = Some(syn(TER_SYN, parts[0]).unwrap_or(parts[0]).to_string());
            let mut col: Option<String> = parts.get(1).map(|s| s.to_string());
            let t0 = ter.clone().unwrap();
            if key != "terrain" && col.is_none() && is_col(&t0) && prio(&t0).is_none() {
                ter = None;
                col = Some(t0);
            }
            let ter_ok = ter.as_deref().map_or(true, |t| prio(t).is_some());
            let col_ok = col.as_deref().map_or(true, is_col);
            let terrain_bad = key == "terrain" && !(ter.as_deref().is_some_and(|t| !t.is_empty()) && col.as_deref().is_some_and(|c| !c.is_empty()));
            if ter_ok && col_ok && !terrain_bad {
                ok = true;
                if key != "terrain" {
                    if let Some(t) = ter.as_deref().filter(|t| !t.is_empty()) {
                        sp.floor = prio(t);
                    }
                }
                if let Some(c) = col.filter(|c| !c.is_empty()) {
                    sp.recolor.insert(ter.filter(|t| !t.is_empty()).unwrap_or_else(|| "<floor>".into()), c);
                }
            }
        } else if key == "wall" && parts.len() <= 2 {
            let p0 = if parts[0] == WALL_SYN2.0 { WALL_SYN2.1 } else { syn(&WALL_SYN, parts[0]).unwrap_or(parts[0]) };
            let mut m: Option<String> = Some(p0.to_string());
            let mut col: Option<String> = parts.get(1).map(|s| s.to_string());
            if col.is_none() && is_col(p0) && wall_name(p0).is_none() {
                m = None;
                col = Some(p0.to_string());
            }
            if m.as_deref().map_or(true, |x| wall_name(x).is_some()) && col.as_deref().map_or(true, is_col) {
                ok = true;
                if let Some(x) = m.as_deref() {
                    sp.wall = wall_name(x);
                }
                if let Some(c) = col.filter(|c| !c.is_empty()) {
                    sp.wrecolor.insert(m.unwrap_or_else(|| "<wall>".into()), c);
                }
            }
        } else if (key == "time" && time_amb(&val).is_some()) || (key == "weather" && WEATHER.contains(&val.as_str())) {
            if key == "time" { sp.time = Some(val.clone()) } else { sp.weather = Some(val.clone()) }
            ok = true;
        } else if key == "mood" && (MOOD.iter().any(|m| m.0 == val) || is_col(&val)) {
            sp.mood = Some(val.clone());
            ok = true;
        } else if key == "light" && (val == "torch" || val == "none") {
            sp.light = Some(val.clone());
            ok = true;
        } else if key == "seed" && !val.is_empty() && val.chars().all(|c| c.is_ascii_digit()) {
            sp.seed = val.parse().ok();
            ok = true;
        }
        if ok { sp.used.push(tag.clone()) } else { sp.ignored.push(tag.clone()) }
    }
    sp
}
/// The tag list an AI is given.
pub fn taxonomy() -> Value {
    let mut places: Vec<&str> = PLACES.iter().map(|p| p.name).collect();
    places.sort();
    let mut floor: Vec<String> = ORDER.iter().map(|s| s.to_string()).collect();
    floor.push("<terrain>:<colour>".into());
    let mut walls: Vec<&str> = WALLS.to_vec();
    walls.sort();
    let mut walls: Vec<String> = walls.iter().map(|s| s.to_string()).collect();
    walls.push("<material>:<colour>".into());
    let mut mood: Vec<String> = MOOD.iter().map(|m| m.0.to_string()).collect();
    mood.sort();
    mood.push("<colour>".into());
    let mut cols: Vec<&str> = weapon::named_keys().collect();
    cols.sort();
    let mut colour = vec!["#rrggbb".to_string()];
    colour.extend(cols.iter().map(|s| s.to_string()));
    json!({"place": places, "floor": floor, "wall": walls, "terrain": ["<terrain>:<colour> (recolour wherever it appears)"],
           "time": TIME.iter().map(|t| t.0).collect::<Vec<_>>(), "weather": WEATHER, "mood": mood, "light": ["torch", "none"],
           "seed": ["<integer>"], "colour": colour})
}

// ---------------------------------------------------------------- scene layouts

pub fn reach(walk: &[Vec<bool>], start: Cell) -> HashSet<Cell> {
    let (h, w) = (walk.len() as i64, walk[0].len() as i64);
    let mut seen = HashSet::from([start]);
    let mut st = vec![start];
    while let Some((x, y)) = st.pop() {
        for (nx, ny) in [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)] {
            if 0 <= nx && nx < w && 0 <= ny && ny < h && walk[ny as usize][nx as usize] && !seen.contains(&(nx, ny)) {
                seen.insert((nx, ny));
                st.push((nx, ny));
            }
        }
    }
    seen
}
fn curve(a: Cell, b: Cell, rf: RF, k: i64, w: i64, h: i64) -> Vec<Cell> {
    let ((ax, ay), (bx, by)) = (a, b);
    let ln = hypot((bx - ax) as f64, (by - ay) as f64).max(1.0);
    let (nx, ny) = ((-(by - ay)) as f64 / ln, (bx - ax) as f64 / ln);
    let (amp, amp2) = ((rf(&[k, 1]) - 0.5) * ln * 0.3, (rf(&[k, 2]) - 0.5) * 3.0);
    let (mut out, mut prev): (Vec<Cell>, Option<Cell>) = (vec![], None);
    let steps = ti(ln * 4.0) + 1;
    for i in 0..=steps {
        let s = i as f64 / steps as f64;
        let off = (amp * (PI * s).sin() + amp2 * (2.0 * PI * s).sin()) * (PI * s).sin();
        let c = ((pyround(ax as f64 + (bx - ax) as f64 * s + nx * off)).clamp(0, w - 1).min(w - 1),
                 (pyround(ay as f64 + (by - ay) as f64 * s + ny * off)).clamp(0, h - 1).min(h - 1));
        match prev {
            Some(p) if c != p => {
                if c.0 != p.0 && c.1 != p.1 {
                    out.push((c.0, p.1));
                }
                out.push(c);
            }
            None => out.push(c),
            _ => {}
        }
        prev = Some(c);
    }
    out
}
fn steps_range(a: i64, b: i64) -> Vec<i64> {
    // Python range(a, b, 1 if b > a else -1)
    if b > a { (a..b).collect() } else { ((b + 1)..=a).rev().collect() }
}
fn straight_bridges(cells: &[Cell], wet: &dyn Fn(Cell) -> bool, w: i64, h: i64) -> Vec<Cell> {
    let mut out = cells.to_vec();
    let mut i = 0usize;
    while i < out.len() {
        if !wet(out[i]) || i == 0 {
            i += 1;
            continue;
        }
        let mut j = i;
        while j < out.len() && wet(out[j]) {
            j += 1;
        }
        if j >= out.len() {
            break;
        }
        let ((ax, ay), (bx, by)) = (out[i - 1], out[j]);
        let horiz = (bx - ax).abs() >= (by - ay).abs();
        let mut best: Option<Vec<Cell>> = None;
        let (lo, hi) = if horiz { (ay.min(by), ay.max(by)) } else { (ax.min(bx), ax.max(bx)) };
        let mid = (lo + hi) as f64 / 2.0;
        let mut rs: Vec<i64> = (lo - 2..hi + 3).collect();
        rs.sort_by(|p, q| ((*p as f64 - mid).abs(), *p).partial_cmp(&((*q as f64 - mid).abs(), *q)).unwrap());
        for r_ in rs {
            let (j1, run, j2): (Vec<Cell>, Vec<Cell>, Vec<Cell>) = if horiz {
                let mut j1: Vec<Cell> = if r_ != ay { steps_range(ay, r_).into_iter().skip(1).map(|y| (ax, y)).collect() } else { vec![] };
                if r_ != ay { j1.push((ax, r_)); }
                let mut run: Vec<Cell> = steps_range(ax, bx).into_iter().skip(1).map(|x| (x, r_)).collect();
                run.push((bx, r_));
                let j2 = if r_ != by { steps_range(r_, by).into_iter().skip(1).map(|y| (bx, y)).collect() } else { vec![] };
                (j1, run, j2)
            } else {
                let mut j1: Vec<Cell> = if r_ != ax { steps_range(ax, r_).into_iter().skip(1).map(|x| (x, ay)).collect() } else { vec![] };
                if r_ != ax { j1.push((r_, ay)); }
                let mut run: Vec<Cell> = steps_range(ay, by).into_iter().skip(1).map(|y| (r_, y)).collect();
                run.push((r_, by));
                let j2 = if r_ != bx { steps_range(r_, bx).into_iter().skip(1).map(|x| (x, by)).collect() } else { vec![] };
                (j1, run, j2)
            };
            let flags: Vec<bool> = run.iter().map(|&c| wet(c)).collect();
            let span: Vec<usize> = flags.iter().enumerate().filter(|(_, f)| **f).map(|(k, _)| k).collect();
            let all: Vec<Cell> = j1.iter().chain(run.iter()).chain(j2.iter()).copied().collect();
            if all.iter().any(|&(x, y)| !(0 <= x && x < w && 0 <= y && y < h)) {
                continue;
            }
            if j1.iter().chain(j2.iter()).any(|&c| wet(c)) || (!span.is_empty() && flags[span[0]..=span[span.len() - 1]].iter().any(|f| !f)) {
                continue;
            }
            best = Some(all);
            break;
        }
        match best {
            None => {
                i = j;
                continue;
            }
            Some(b) => {
                let oj = out[j];
                let rep: Vec<Cell> = b.iter().copied().filter(|&c| c != oj).collect();
                out.splice(i..j, rep);
                i += b.len();
            }
        }
    }
    let mut seen = HashSet::new();
    out.into_iter().filter(|c| seen.insert(*c)).collect()
}
fn edge_cell(side: &str, w: i64, h: i64, rf: RF, k: i64) -> Cell {
    if side == "west" || side == "east" {
        return (if side == "west" { 0 } else { w - 1 }, h / 2 + ti((rf(&[k, 1]) - 0.5) * h as f64 / 2.0));
    }
    (w / 2 + ti((rf(&[k, 2]) - 0.5) * w as f64 / 2.0), if side == "north" { 0 } else { h - 1 })
}
fn patches(v: &mut [Vec<usize>], cfg: &Place, seed: i64, gx: i64, gy: i64) {
    let (h, w) = (v.len() as i64 - 1, v[0].len() as i64 - 1);
    for &(ter, thr, cell) in cfg.patches {
        let k = crcs(ter) + seed;
        let t = prio(ter).unwrap();
        for vy in 0..=h {
            for vx in 0..=w {
                if noise((vx + gx) as f64, (vy + gy) as f64, cell, k) > thr {
                    v[vy as usize][vx as usize] = t;
                }
            }
        }
    }
}

#[derive(Clone, Debug, PartialEq)]
pub struct Slot {
    pub name: &'static str,
    pub x: i64,
    pub y: i64,
    pub w: i64,
    pub h: i64,
    pub foot: Cell,
    pub z: i64,
    pub block: bool,
    pub on: &'static str,
}
#[derive(Clone, Debug, PartialEq)]
pub struct Light {
    pub x: i64,
    pub y: i64,
    pub r: i64,
    pub col: Option<Rgb>,
}
/// scene()["_ctx"]: what dress() needs later.
#[derive(Clone)]
pub struct Ctx {
    pub base: Vec<Rgb>,
    pub wp: usize,
    pub hp: usize,
    pub amb: Amb,
    pub mood: Option<String>,
    pub weather: Option<String>,
    pub time: Option<String>,
    pub seed: i64,
    pub t: i64,
    pub cap: HashMap<Cell, &'static str>,
    pub faces: Faces,
    pub door: HashSet<Cell>,
    pub window: HashSet<Cell>,
    pub kind: &'static str,
    pub bx: (i64, i64, i64, i64),
    pub path: HashSet<Cell>,
    pub exits: Vec<Cell>,
    pub reserved: HashSet<Cell>,
    pub walk0: Vec<Vec<bool>>,
    pub place: &'static str,
    pub wall: Option<&'static str>,
    pub w: i64,
    pub h: i64,
    pub bridge: HashMap<Cell, char>,
}
pub struct Scene {
    pub place: &'static str,
    pub tiles: Vec<Vec<String>>,
    pub image: Grid,
    pub walkable: Vec<Vec<bool>>,
    pub slots: Vec<Slot>,
    pub depth: Vec<i64>,
    pub lights: Vec<Light>,
    pub used: Vec<String>,
    pub ignored: Vec<String>,
    pub ctx: Ctx,
}

struct St {
    v: Vec<Vec<usize>>,
    floor: usize,
    cap: HashMap<Cell, &'static str>,
    bridge: HashMap<Cell, char>,
    path: HashSet<Cell>,
    slots: Vec<Slot>,
}
impl St {
    fn dom(&self, x: i64, y: i64) -> usize {
        let (x, y) = (x as usize, y as usize);
        let c4 = [self.v[y][x], self.v[y][x + 1], self.v[y + 1][x], self.v[y + 1][x + 1]];
        *c4.iter().max_by_key(|&&n| (c4.iter().filter(|&&m| m == n).count(), n)).unwrap()
    }
    fn setv(&mut self, cells: &[Cell], ter: Option<usize>) {
        for &(x, y) in cells {
            for (vx, vy) in [(x, y), (x + 1, y), (x, y + 1), (x + 1, y + 1)] {
                let p = &mut self.v[vy as usize][vx as usize];
                if ter.is_some() || liquid(*p) {
                    *p = ter.unwrap_or(self.floor);
                }
            }
        }
    }
    #[allow(clippy::too_many_arguments)]
    fn add(&mut self, name: &'static str, x: i64, y: i64, sw: i64, sh: i64, block: bool, on: &'static str) {
        let (foot, z, y, sh) = if on == "wall" {
            let m = self.cap[&(x, y)];
            ((x * TS + sw * TS / 2, (y + fh_of(m) + 1) * TS - 1), (y + fh_of(m) + 1) * TS, y + 1, fh_of(m))
        } else {
            let foot = (x * TS + sw * TS / 2, (y + sh) * TS - 1);
            (foot, foot.1, y, sh)
        };
        self.slots.push(Slot { name, x, y, w: sw, h: sh, foot, z, block, on });
    }
    fn carve(&mut self, cells: &[Cell], ter: Option<usize>, bridges: bool) {
        let cset: HashSet<Cell> = cells.iter().copied().collect();
        let mut wet: HashSet<Cell> = if bridges { cells.iter().copied().filter(|&(x, y)| liquid(self.dom(x, y))).collect() } else { HashSet::new() };
        let snapshot: Vec<Cell> = wet.iter().copied().collect();
        for c in snapshot {
            if wet.contains(&c) {
                let mut comp = HashSet::from([c]);
                let mut st = vec![c];
                while let Some((x, y)) = st.pop() {
                    for q in [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)] {
                        if wet.contains(&q) && !comp.contains(&q) {
                            comp.insert(q);
                            st.push(q);
                        }
                    }
                }
                if comp.len() <= 2 {
                    for q in comp {
                        wet.remove(&q);
                    }
                }
            }
        }
        for &(x, y) in &wet {
            let hz = (cset.contains(&(x - 1, y)) || cset.contains(&(x + 1, y))) && !(cset.contains(&(x, y - 1)) || cset.contains(&(x, y + 1)));
            self.bridge.insert((x, y), if hz { 'h' } else { 'v' });
        }
        let keep: Vec<Cell> = cells.iter().copied().filter(|c| !wet.contains(c)).collect();
        self.setv(&keep, ter);
        self.path.extend(cells.iter().copied());
    }
}

fn first_min<T: Copy, K: PartialOrd>(xs: impl IntoIterator<Item = T>, key: impl Fn(&T) -> K) -> Option<T> {
    let mut best: Option<(T, K)> = None;
    for x in xs {
        let k = key(&x);
        if best.as_ref().map_or(true, |(_, bk)| k < *bk) {
            best = Some((x, k));
        }
    }
    best.map(|b| b.0)
}
fn sort_by_f<T>(v: &mut [T], key: impl Fn(&T) -> (f64, f64)) {
    v.sort_by(|a, b| key(a).partial_cmp(&key(b)).unwrap());
}
fn comps(ctop: &BTreeMap<Cell, usize>, mut f: impl FnMut(&HashSet<Cell>)) {
    let mut seen: HashSet<Cell> = HashSet::new();
    let keys: Vec<Cell> = ctop.keys().copied().collect();
    for c0 in keys {
        if seen.contains(&c0) {
            continue;
        }
        let mut comp = HashSet::from([c0]);
        let mut st = vec![c0];
        while let Some((x, y)) = st.pop() {
            for q in [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)] {
                if ctop.contains_key(&q) && !comp.contains(&q) {
                    comp.insert(q);
                    st.push(q);
                }
            }
        }
        seen.extend(comp.iter().copied());
        f(&comp);
    }
}

/// Tags -> a scene (env.scene): w, h in tiles (min 8), t = animation frame, origin = world tile offset.
pub fn scene(tags: &[String], w: i64, h: i64, seed: i64, t: i64, origin: Cell) -> Scene {
    let (w, h) = (w.max(8), h.max(8));
    let mut sp = build(tags);
    let place_name = sp.place.unwrap_or("forest_clearing");
    let cfg = place_cfg(place_name).unwrap();
    let mut t2: Vec<String> = cfg.tags.iter().map(|s| s.to_string()).collect();
    t2.extend(tags.iter().cloned());
    let sp2 = build(&t2);
    sp.time = sp2.time.clone();
    sp.light = sp2.light.clone();
    let seed = sp.seed.unwrap_or(seed);
    let rf = move |k: &[i64]| rp(&[seed, 501], k);
    let rf: RF = &rf;
    let floor = sp.floor.unwrap_or_else(|| prio(cfg.floor).unwrap());
    let wall: Option<&'static str> = sp.wall.or(cfg.wall);
    let (kind, (gx, gy)) = (cfg.kind, origin);
    let mut s = St { v: vec![vec![floor; (w + 1) as usize]; (h + 1) as usize], floor, cap: HashMap::new(), bridge: HashMap::new(),
        path: HashSet::new(), slots: vec![] };
    let (mut door, mut window, mut side_win, mut reserved, mut exits): (HashSet<Cell>, HashSet<Cell>, HashSet<Cell>, HashSet<Cell>, Vec<Cell>) =
        Default::default();
    let mut stairs: HashSet<Cell> = HashSet::new();
    let mut ctop: BTreeMap<Cell, usize> = BTreeMap::new();
    let bx: (i64, i64, i64, i64);

    if kind == "room" {
        let wl = wall.unwrap();
        let fh = fh_of(wl);
        for x in 0..w {
            s.cap.insert((x, 0), wl);
            s.cap.insert((x, h - 1), wl);
        }
        for y in 0..h {
            s.cap.insert((0, y), wl);
            s.cap.insert((w - 1, y), wl);
        }
        for (i, &side) in cfg.doors.iter().enumerate() {
            let i = i as i64;
            if side == "south" {
                let x = if !cfg.runner { 2 + ti(rf(&[1, i]) * (w - 4) as f64) } else { w / 2 };
                s.cap.remove(&(x, h - 1));
                exits.push((x, h - 1));
                reserved.insert((x, h - 2));
                s.add("door", x, h - 1, 1, 1, false, "edge");
            } else if side == "north" {
                let x = 2 + ti(rf(&[2, i]) * (w - 4) as f64);
                door.insert((x, 0));
                exits.push((x, fh));
                reserved.insert((x, fh + 1));
                s.add("door", x, fh, 1, 1, false, "floor");
            } else {
                let (lo_, hi_) = if side == "west" { (fh + 2, (h + fh) / 2) } else { ((h + fh) / 2 + 1, h - 2) };
                let mut ys: Vec<i64> = (lo_..(lo_ + 1).max(hi_)).filter(|&y| !cfg.channel || !((h + fh) / 2 - 1 <= y && y <= (h + fh) / 2 + 2)).collect();
                if ys.is_empty() {
                    ys = vec![if side == "west" { fh + 2 } else { h - 2 }];
                }
                let y = ys[ti(rf(&[3, i]) * ys.len() as f64) as usize];
                let x = if side == "east" { w - 1 } else { 0 };
                s.cap.remove(&(x, y));
                exits.push((x, y));
                reserved.insert((if x != 0 { x - 1 } else { 1 }, y));
                s.add("door", x, y, 1, 1, false, "edge");
            }
        }
        let mut cols: Vec<i64> = (2..w - 2).filter(|&x| door.iter().all(|d| (x - d.0).abs() > 1)).collect();
        for i in 0..cfg.windows {
            if !cols.is_empty() {
                let x = cols[ti(rf(&[4, i]) * cols.len() as f64) as usize];
                window.insert((x, 0));
                cols.retain(|&c| (c - x).abs() > 1);
            }
        }
        if cfg.windows >= 2 {
            for x in [0, w - 1] {
                let y = fh + 2 + ti(rf(&[6, x]) * (h - fh - 4) as f64);
                if s.cap.contains_key(&(x, y)) && exits.iter().filter(|e| e.0 == x).all(|e| (y - e.1).abs() > 1) {
                    side_win.insert((x, y));
                }
            }
        }
        if cfg.rug {
            for vy in fh + 3..h - 2 {
                for vx in 4..w - 3 {
                    s.v[vy as usize][vx as usize] = T_CARPET;
                }
            }
        }
        if cfg.runner {
            for vy in fh + 2..h {
                for vx in [w / 2, w / 2 + 1] {
                    s.v[vy as usize][vx as usize] = T_CARPET;
                }
            }
        }
        if cfg.channel {
            let m_ = (fh + h) / 2;
            for vy in [m_, m_ + 1, m_ + 2] {
                for vx in 1..w {
                    s.v[vy as usize][vx as usize] = T_WATER;
                }
            }
            for i in 0..1 + (w > 12) as i64 {
                let x = 2 + ti(rf(&[7, i]) * (w - 4) as f64);
                for y in [m_, m_ + 1] {
                    s.bridge.insert((x, y), 'v');
                }
            }
        }
        bx = (1, fh + 1, w - 2, h - 2);
    } else if kind == "deck" {
        s.v = vec![vec![T_WATER; (w + 1) as usize]; (h + 1) as usize];
        let (cxv, cyv, rx, ry) = (w as f64 / 2.0, h as f64 / 2.0 - 0.5, w as f64 * 0.4, h as f64 * 0.4);
        for vy in 0..=h {
            for vx in 0..=w {
                let (nx, ny) = ((vx as f64 - cxv) / rx, (vy as f64 - cyv) / ry);
                if nx * nx + ny * ny <= 1.0 && nx.abs() <= 1.0 - (0.0f64).max(-ny - 0.2) * 0.9 {
                    s.v[vy as usize][vx as usize] = floor;
                }
            }
        }
        let x = w / 2;
        let ys: Vec<i64> = (0..h).filter(|&y| !liquid(s.dom(x, y))).collect();
        let gang: Vec<Cell> = (ys.iter().max().unwrap() + 1..h).map(|y| (x, y)).collect();
        s.carve(&gang, None, true);
        exits.push((x, h - 1));
        s.add("exit", x, h - 1, 1, 1, false, "edge");
        bx = (0, 0, w - 1, h - 1);
    } else {
        patches(&mut s.v, cfg, seed, gx, gy);
        if let Some((ter, depth_, south)) = cfg.band {
            let tt = prio(ter).unwrap();
            for vx in 0..=w {
                let d_ = depth_ + ti(noise((vx + gx) as f64, 0.0, 3.0, seed + 5) * 3.0);
                let ys: Vec<i64> = if !south { (0..h.min(d_)).collect() } else { ((h + 1 - d_).max(0)..h + 1).collect() };
                for vy in ys {
                    s.v[vy as usize][vx as usize] = tt;
                }
            }
        }
        if let Some((ter, rad, ring)) = cfg.pond {
            let (tt, rg) = (prio(ter).unwrap(), prio(ring));
            let (pcx, pcy) = (w as f64 / 2.0 + (rf(&[30]) - 0.5) * w as f64 / 4.0, h as f64 / 2.0 + (rf(&[31]) - 0.5) * h as f64 / 4.0);
            for vy in 0..=h {
                for vx in 0..=w {
                    let d_ = hypot((vx as f64 - pcx) / rad, (vy as f64 - pcy) / (rad * 0.75)) + (noise(vx as f64, vy as f64, 2.0, seed + 7) - 0.5) * 0.5;
                    if d_ < 1.0 {
                        s.v[vy as usize][vx as usize] = tt;
                    } else if d_ < 1.7 {
                        if let Some(rg) = rg {
                            s.v[vy as usize][vx as usize] = rg;
                        }
                    }
                }
            }
        }
        for i in 0..cfg.fields {
            let (fw_, fh_) = (4 + ti(rf(&[32, i]) * 3.0), 3 + ti(rf(&[33, i]) * 2.0));
            let (fx, fy) = (1 + ti(rf(&[34, i]) * (w - fw_ - 2) as f64), 2 + ti(rf(&[35, i]) * (h - fh_ - 3) as f64));
            for vy in fy..fy + fh_ + 1 {
                for vx in fx..fx + fw_ + 1 {
                    s.v[vy as usize][vx as usize] = T_FIELD;
                }
            }
        }
        for i in 0..cfg.piers {
            let x = 2 + ti((i as f64 + 0.5) / cfg.piers as f64 * (w - 4) as f64);
            let wet: Vec<i64> = (0..=h).filter(|&vy| liquid(s.v[vy as usize][x as usize])).collect();
            if !wet.is_empty() {
                for vy in (wet[0] - 1).max(0)..h + 1 {
                    s.v[vy as usize][x as usize] = T_PLANKS;
                    s.v[vy as usize][x as usize + 1] = T_PLANKS;
                }
            }
        }
        let (wu, hu) = (w as usize, h as usize);
        let mut wallc: Vec<Vec<bool>> = vec![];
        if kind == "cave" {
            wallc = (0..h).map(|y| (0..w).map(|x| x == 0 || x == w - 1 || y == 0 || y == h - 1 || rf(&[5, x, y]) < 0.42).collect()).collect();
            for _ in 0..4 {
                wallc = (0..h).map(|y| (0..w).map(|x| {
                    x == 0 || x == w - 1 || y == 0 || y == h - 1 || {
                        let mut n = 0;
                        for yy in [y - 1, y, y + 1] {
                            for xx in [x - 1, x, x + 1] {
                                n += if 0 <= xx && xx < w && 0 <= yy && yy < h { wallc[yy as usize][xx as usize] as i32 } else { 1 };
                            }
                        }
                        n >= 5
                    }
                }).collect()).collect();
            }
        }
        for (i, &side) in cfg.exits.iter().enumerate() {
            let e0 = edge_cell(side, w, h, rf, 10 + i as i64);
            let along: Vec<Cell> = if side == "west" || side == "east" { (0..h).map(|y| (e0.0, y)).collect() } else { (0..w).map(|x| (x, e0.1)).collect() };
            let e = first_min(along.into_iter().filter(|c| !liquid(s.dom(c.0, c.1))), |c| (c.0 - e0.0).abs() + (c.1 - e0.1).abs()).unwrap_or(e0);
            exits.push(e);
            s.add("exit", e.0, e.1, 1, 1, false, "edge");
        }
        let ter_path = cfg.path.map(|p| prio(p).unwrap());
        for i in 0..exits.len().saturating_sub(1) {
            let e = exits[i + 1];
            let mut cells = curve(exits[0], e, rf, 20 + i as i64, w, h);
            {
                let st = &s;
                cells = straight_bridges(&cells, &|c: Cell| liquid(st.dom(c.0, c.1)), w, h);
            }
            if cfg.path_w > 1 {
                let mut more: Vec<Cell> = cells.iter().filter(|c| c.1 + 1 < h).map(|&(x, y)| (x, y + 1)).collect();
                if cfg.path_w > 2 {
                    more.extend(cells.iter().filter(|c| c.0 + 1 < w).map(|&(x, y)| (x + 1, y)));
                }
                cells.extend(more);
            }
            let mut seen = HashSet::new();
            cells.retain(|c| seen.insert(*c));
            s.carve(&cells, ter_path, true);
        }
        if kind == "cave" {
            let wl = wall.unwrap();
            for &(x, y) in s.path.iter() {
                for yy in (y - fh_of(wl)).max(0)..y + 1 {
                    wallc[yy as usize][x as usize] = false;
                }
            }
            s.cap = HashMap::new();
            for y in 0..hu {
                for x in 0..wu {
                    if wallc[y][x] {
                        s.cap.insert((x as i64, y as i64), wl);
                    }
                }
            }
        }
        for i in 0..cfg.ruin_walls {
            let (x, y, n) = (1 + ti(rf(&[40, i]) * (w - 3) as f64), 1 + ti(rf(&[41, i]) * (h - 4) as f64), 2 + ti(rf(&[42, i]) * 4.0));
            let horiz = rf(&[43, i]) < 0.6;
            for j in 0..n {
                let c = if horiz { (x + j, y) } else { (x, y + j) };
                if 0 < c.0 && c.0 < w - 1 && 0 < c.1 && c.1 < h - 3 && rf(&[44, i, j]) > 0.2 && (0..3).all(|k| !s.path.contains(&(c.0, c.1 + k))) {
                    s.cap.insert(c, wall.unwrap_or("stone"));
                }
            }
        }
        if cfg.cliffs != 0.0 {
            for y in 1..h - 2 {
                for x in 0..w {
                    if noise((x + gx) as f64, (y + gy) as f64, 4.0, seed + 66) > cfg.cliffs && exits.iter().all(|e| (x - e.0).abs() + (y - e.1).abs() > 2) {
                        ctop.insert((x, y), s.dom(x, y));
                        s.cap.insert((x, y), "cliff");
                    }
                }
            }
            let mut drop: Vec<Cell> = vec![];
            comps(&ctop, |comp| {
                if comp.len() < 4 {
                    drop.extend(comp.iter().copied());
                }
            });
            for c in drop {
                ctop.remove(&c);
                s.cap.remove(&c);
            }
            let fc = faces_of(&s.cap, h);
            for (&(x, y), &(m, _, _)) in &fc {
                if s.path.contains(&(x, y)) && m == "cliff" {
                    stairs.insert((x, y));
                }
            }
            let mut plats: Vec<HashSet<Cell>> = vec![];
            comps(&ctop, |comp| plats.push(comp.clone()));
            for comp in plats {
                let ters: Vec<usize> = comp.iter().filter(|c| !s.path.contains(c)).map(|c| ctop[c]).collect();
                let top_t = ters.iter().copied().max_by_key(|&n| (ters.iter().filter(|&&m| m == n).count(), n));
                for c in &comp {
                    if !s.path.contains(c) {
                        if let Some(tt) = top_t {
                            ctop.insert(*c, tt);
                        }
                    }
                }
                let ok: Vec<Cell> = comp.iter().filter(|&&(x, y)| fc.contains_key(&(x, y + 1)) && y + 2 < h && !s.cap.contains_key(&(x, y + 2))
                    && !liquid(s.dom(x, y + 2)) && fc.contains_key(&(x - 1, y + 1)) && fc.contains_key(&(x + 1, y + 1)))
                    .map(|&(x, y)| (x, y + 1)).collect();
                if !ok.is_empty() && !comp.iter().any(|&(x, y)| stairs.contains(&(x, y + 1))) {
                    stairs.insert(first_min(ok.iter().copied(), |c| rf(&[67, c.0, c.1])).unwrap());
                }
            }
        }
        reserved.extend(exits.iter().copied());
        bx = (0, 0, w - 1, h - 1);
    }

    let faces = faces_of(&s.cap, h);
    let door_cells: HashSet<Cell> = door.iter().map(|&(x, y0)| (x, y0 + fh_of(s.cap[&(x, y0)]))).collect();
    let mut walk: Vec<Vec<bool>> = (0..h).map(|y| (0..w).map(|x| {
        (!liquid(s.dom(x, y)) || s.bridge.contains_key(&(x, y))) && s.cap.get(&(x, y)).map_or(true, |m| *m == "cliff")
            && (!faces.contains_key(&(x, y)) || door_cells.contains(&(x, y)) || stairs.contains(&(x, y)))
    }).collect()).collect();
    for e in &exits {
        walk[e.1 as usize][e.0 as usize] = true;
    }
    let walk0 = walk.clone();
    let mut taken: HashSet<Cell> = HashSet::new();

    let cands = |s: &St, taken: &HashSet<Cell>, at: &str, sw: i64, sh: i64| -> Vec<Cell> {
        let (x0, y0, x1, y1) = bx;
        let allc: Vec<Cell> = (y0..y1 - sh + 2).flat_map(|y| (x0..x1 - sw + 2).map(move |x| (x, y))).collect();
        let ak = crcs(at);
        let shuf = |mut cs: Vec<Cell>| {
            sort_by_f(&mut cs, |c| (rf(&[ak, sw, c.0, c.1]), 0.0));
            cs
        };
        let near_liq = |c: &Cell| [(1, 0), (-1, 0), (0, 1), (0, -1)].iter().any(|&(dx, dy)| {
            0 <= c.0 + dx && c.0 + dx < w && 0 <= c.1 + dy && c.1 + dy < h && liquid(s.dom(c.0 + dx, c.1 + dy))
        });
        match at {
            "north" => shuf((x0..x1 - sw + 2).map(|x| (x, y0)).collect()),
            "back" => shuf((x0..x1 - sw + 2).map(|x| (x, 3.min(h - sh - 2))).collect()),
            "north_center" => vec![(w / 2 - sw / 2 + (sw % 2 == 0) as i64, y0)],
            "top" => {
                let mut cs = allc;
                sort_by_f(&mut cs, |c| (c.1 as f64, (c.0 as f64 + sw as f64 / 2.0 - w as f64 / 2.0).abs()));
                cs
            }
            "free" => shuf(allc.into_iter().filter(|&(x, y)| x0 < x && x + sw - 1 < x1 && y0 < y && y + sh - 1 < y1).collect()),
            "corner" => vec![(x0, y0), (x1 - sw + 1, y0), (x0, y1 - sh + 1), (x1 - sw + 1, y1 - sh + 1)],
            "side" => shuf(allc.into_iter().filter(|&(x, _)| x == x0 || x == x1 - sw + 1).collect()),
            "columns" => (y0 + 1..y1).step_by(2).flat_map(|y| [(x0 + 1, y), (x1 - 1, y)]).collect(),
            "rows" => if y1 - sh + 1 > y0 + 2 { (y0 + 2..y1 - sh + 1).step_by((sh + 1) as usize).flat_map(|y| [(x0 + 1, y), (x1 - sw, y)]).collect() } else { vec![] },
            "center" => {
                let mut cs = allc;
                sort_by_f(&mut cs, |c| ((c.0 as f64 + sw as f64 / 2.0 - w as f64 / 2.0).abs() + (c.1 as f64 + sh as f64 / 2.0 - h as f64 / 2.0).abs(),
                                        rf(&[9, c.0, c.1])));
                cs
            }
            "edge" => shuf(allc.into_iter().filter(|c| c.0.min(c.1).min(w - 1 - c.0).min(h - 1 - c.1) <= 1).collect()),
            "grid" => shuf(allc.into_iter().filter(|c| c.0 % 2 == 1 && c.1 % 2 == 0 && c.1 > 2).collect()),
            "shore" => shuf(allc.into_iter().filter(near_liq).collect()),
            "pathside" => shuf(allc.into_iter().filter(|c| !s.path.contains(c) && [(1, 0), (-1, 0), (0, 1), (0, -1)].iter()
                .any(|&(dx, dy)| s.path.contains(&(c.0 + dx, c.1 + dy)))).collect()),
            "face" => shuf(faces.iter().filter(|(&(x, y), &(m, k, y0_))| m != "cliff" && k == 1 && !door.contains(&(x, y0_))
                && !window.contains(&(x, y0_)) && !taken.contains(&(x, y))).map(|(&(x, _), &(_, _, y0_))| (x, y0_)).collect()),
            _ => shuf(allc),
        }
    };

    let mut items: Vec<It> = cfg.items.to_vec();
    if sp.light.as_deref() == Some("torch") && !items.iter().any(|i| light_r(i.name).is_some()) {
        let at = if faces.values().any(|f| f.0 != "cliff") { "face" } else { "pathside" };
        items.push(it("torch", 1, 1, at, 2, false));
    }
    for item in &items {
        let (sw, sh) = (item.w, item.h);
        let mut got = 0;
        let cs = cands(&s, &taken, item.at, sw, sh);
        for (x, y) in cs {
            if got >= item.n {
                break;
            }
            if item.at == "face" {
                if taken.contains(&(x, y + 1)) {
                    continue;
                }
                taken.insert((x, y + 1));
                s.add(item.name, x, y, 1, 1, false, "wall");
                got += 1;
                continue;
            }
            let cells: Vec<Cell> = (0..sh).flat_map(|j| (0..sw).map(move |i| (x + i, y + j))).collect();
            if cells.iter().any(|&c| !(0 <= c.0 && c.0 < w && 0 <= c.1 && c.1 < h) || !walk[c.1 as usize][c.0 as usize] || taken.contains(&c)
                || reserved.contains(&c) || s.bridge.contains_key(&c) || (s.path.contains(&c) && item.at != "pathside" && item.block)) {
                continue;
            }
            if item.block {
                let before = reach(&walk, exits[0]);
                for &(cx, cy) in &cells {
                    walk[cy as usize][cx as usize] = false;
                }
                let after = reach(&walk, exits[0]);
                let cset: HashSet<Cell> = cells.iter().copied().collect();
                if after.len() != before.difference(&cset).count() || !exits.iter().all(|e| after.contains(e)) {
                    for &(cx, cy) in &cells {
                        walk[cy as usize][cx as usize] = true;
                    }
                    continue;
                }
            }
            taken.extend(cells.iter().copied());
            s.add(item.name, x, y, sw, sh, item.block, "floor");
            got += 1;
        }
    }

    let pal: Vec<Vec<Rgb>> = (0..17).map(|n| {
        let col = sp.recolor.get(ORDER[n]).cloned()
            .or_else(|| if n == floor { sp.recolor.get("<floor>").cloned() } else { None })
            .or_else(|| cfg.pal.iter().find(|p| p.0 == ORDER[n]).map(|p| p.1.to_string()));
        recol(&pal_of(n), col.as_deref())
    }).collect();
    let wbase = wpal_all();
    let wpal: HashMap<&'static str, Vec<Rgb>> = WALLS.iter().map(|&m| {
        let col = sp.wrecolor.get(m).cloned().or_else(|| if Some(m) == wall { sp.wrecolor.get("<wall>").cloned() } else { None });
        (m, recol(&wbase[m], col.as_deref()))
    }).collect();
    let l = Layout { w, h, v: s.v.clone(), pal, seed, origin, cap: s.cap.clone(), wpal, door: door.clone(), window: window.clone(),
        bars: cfg.bars, side_window: side_win, bridge: s.bridge.clone(), stairs: stairs.clone(), cliff_top: ctop.iter().map(|(k, v)| (*k, *v)).collect() };
    let (mut img, depth, _) = render(&l, t);
    let (wp, hp) = ((w * TS) as usize, (h * TS) as usize);
    let mut lights = vec![];
    if sp.light.as_deref() == Some("torch") {
        for sl in &s.slots {
            if let Some(lr) = light_r(sl.name) {
                let (fx, fy) = sl.foot;
                let ly = if sl.on == "wall" { ti(fy as f64 - sl.h as f64 * TS as f64 * 0.55) } else { fy - 18 };
                lights.push(Light { x: fx, y: ly, r: lr, col: None });
            }
        }
    }
    let amb = sp.time.as_deref().and_then(time_amb).unwrap_or(if cfg.dim { DIM } else { TIME[0].1 });
    let base = img.clone();
    post(&mut img, wp, hp, amb, sp.mood.as_deref(), sp.weather.as_deref(), &lights, seed, t);
    let tiles: Vec<Vec<String>> = (0..h).map(|y| (0..w).map(|x| {
        let c = (x, y);
        match s.cap.get(&c) {
            Some(&m) if m != "cliff" => format!("wall:{m}"),
            Some(_) => format!("cliff:{}", ORDER[ctop.get(&c).copied().unwrap_or_else(|| s.dom(x, y))]),
            None => if door_cells.contains(&c) { "door".into() } else if stairs.contains(&c) { "stairs".into() }
                else if s.bridge.contains_key(&c) { "bridge".into() } else if let Some(f) = faces.get(&c) { format!("face:{}", f.0) }
                else { ORDER[s.dom(x, y)].to_string() },
        }
    }).collect()).collect();
    let ctx = Ctx { base, wp, hp, amb, mood: sp.mood.clone(), weather: sp.weather.clone(), time: sp.time.clone(), seed, t,
        cap: s.cap.clone(), faces: faces.clone(), door, window, kind, bx, path: s.path.clone(), exits: exits.clone(), reserved,
        walk0, place: place_name, wall, w, h, bridge: s.bridge.clone() };
    Scene { place: place_name, tiles, image: rows_grid(&img, wp, hp), walkable: walk, slots: s.slots, depth, lights,
        used: sp.used, ignored: sp.ignored, ctx }
}

/// World terrain only (floor + patches) for tiles x0..x0+w, y0..y0+h, rendered with a 1-tile margin.
pub fn terrain_map(tags: &[String], x0: i64, y0: i64, w: i64, h: i64, seed: i64, t: i64) -> Grid {
    let sp = build(tags);
    let cfg = place_cfg(sp.place.unwrap_or("forest_clearing")).unwrap();
    let floor = sp.floor.unwrap_or_else(|| prio(cfg.floor).unwrap());
    let mut v = vec![vec![floor; (w + 3) as usize]; (h + 3) as usize];
    patches(&mut v, cfg, seed, x0 - 1, y0 - 1);
    let pal: Vec<Vec<Rgb>> = (0..17).map(|n| {
        let col = sp.recolor.get(ORDER[n]).cloned().or_else(|| cfg.pal.iter().find(|p| p.0 == ORDER[n]).map(|p| p.1.to_string()));
        recol(&pal_of(n), col.as_deref())
    }).collect();
    let mut l = Layout::new(w + 2, h + 2, v, seed);
    l.pal = pal;
    l.origin = (x0 - 1, y0 - 1);
    let img = render(&l, t).0;
    let wp = ((w + 2) * TS) as usize;
    let (ow, oh) = ((w * TS) as usize, (h * TS) as usize);
    let mut px = Vec::with_capacity(ow * oh);
    for y in 0..oh {
        for x in 0..ow {
            let c = img[(y + 32) * wp + x + 32];
            px.push([c[0], c[1], c[2], 255]);
        }
    }
    Grid { w: ow, h: oh, px }
}
/// World-map chunk (cx, cy) of size x size tiles.
pub fn chunk(tags: &[String], cx: i64, cy: i64, size: i64, seed: i64, t: i64) -> Grid {
    terrain_map(tags, cx * size, cy * size, size, size, seed, t)
}

// ---------------------------------------------------------------- light, time, mood, weather

/// env._col3 for a colour string: #hex, a NAMED word or an LPC ramp key (its 4th tone).
pub fn col3(c: &str) -> Rgb {
    let c = weapon::named(c).unwrap_or(c);
    if c.starts_with('#') { hex_rgb(c) } else { weapon::ramp(c)[3] }
}
fn pool(r_: i64, mx: i64, my: i64) -> Rc<Vec<Vec<(i64, u8)>>> {
    cached(|c| &mut c.pool, (r_, mx, my), 512, || {
        let mut rows = vec![];
        for dy in -r_..=r_ {
            let mut row = vec![];
            for dx in -r_..=r_ {
                let d = hypot(dx as f64, dy as f64 * 1.15) / r_ as f64;
                if d < 1.0 {
                    let b = ti((1.0 - d) * 3.0 + 0.5 + dith(mx + dx, my + dy) * 0.9).clamp(0, 3);
                    if b != 0 {
                        row.push((dx, b as u8));
                    }
                }
            }
            rows.push(row);
        }
        Rc::new(rows)
    })
}
fn fogmask(fk: i64) -> Rc<Vec<u8>> {
    cached(|c| &mut c.fogmask, fk, 64, || {
        let fogn = ptile(97, 64);
        let mut o = Vec::with_capacity((MP * MP) as usize);
        for y in 0..MP {
            for x in 0..MP {
                o.push(keep(x, y, 0.15 + 0.6 * fogn[((((y + fk) & 127) << 7) | ((x + fk) & 127)) as usize]) as u8);
            }
        }
        Rc::new(o)
    })
}
/// Time / mood / weather / light pools over a flat RGB image, in place (env._post).
#[allow(clippy::too_many_arguments)]
pub fn post(img: &mut [Rgb], wp: usize, hp: usize, amb: Amb, mood: Option<&str>, weather: Option<&str>, lights: &[Light], seed: i64, t: i64) {
    let (mult, desat): (Amb, f64) = match mood {
        Some(m) if m.starts_with('#') || weapon::named(m).is_some() => {
            let c = ramp5(m)[2];
            ((0.8 + 0.3 * c[0] as f64 / 255.0, 0.8 + 0.3 * c[1] as f64 / 255.0, 0.8 + 0.3 * c[2] as f64 / 255.0), 0.15)
        }
        Some(m) => MOOD.iter().find(|x| x.0 == m).map(|x| (x.1, x.2)).unwrap_or(((1.0, 1.0, 1.0), 0.0)),
        None => ((1.0, 1.0, 1.0), 0.0),
    };
    let wet: Amb = match weather { Some("rain") => (0.84, 0.88, 0.98), Some("snow") => (1.0, 1.02, 1.08), Some("fog") => (0.95, 0.96, 1.0), _ => (1.0, 1.0, 1.0) };
    if amb == TIME[0].1 && mult == (1.0, 1.0, 1.0) && desat == 0.0 && wet == (1.0, 1.0, 1.0) && lights.is_empty() && weather.is_none() {
        return;
    }
    let (mut band, mut lid, mut tints) = (vec![0u8; wp * hp], vec![0u8; wp * hp], vec![]);
    let mut lit_mark = vec![false; wp * hp];
    let mut lit: Vec<usize> = vec![];
    for (k_, lt) in lights.iter().take(255).enumerate() {
        tints.push(match lt.col { None => (1.14, 1.0, 0.78), Some(c) => (0.5 + 0.7 * c[0] as f64 / 255.0, 0.5 + 0.7 * c[1] as f64 / 255.0, 0.5 + 0.7 * c[2] as f64 / 255.0) });
        for (dy, row) in pool(lt.r, lt.x & 3, lt.y & 3).iter().enumerate() {
            let y = lt.y - lt.r + dy as i64;
            if 0 <= y && y < hp as i64 {
                for &(dx, b) in row {
                    let x = lt.x + dx;
                    if 0 <= x && x < wp as i64 {
                        let i = y as usize * wp + x as usize;
                        if b > band[i] {
                            band[i] = b;
                            lid[i] = k_ as u8;
                            if !lit_mark[i] {
                                lit_mark[i] = true;
                                lit.push(i);
                            }
                        }
                    }
                }
            }
        }
    }
    let fk = (seed * 31) & 127;
    let ab = [amb.0, amb.1, amb.2];
    let fogc: [f64; 3] = [196.0, 202.0, 212.0];
    let fogc: Vec<f64> = (0..3).map(|i| pyround(fogc[i] * (0.3 + 0.7 * ab[i])) as f64).collect();
    let (mu, we) = ([mult.0, mult.1, mult.2], [wet.0, wet.1, wet.2]);
    let f = |c: Rgb, b: u8, k_: u8| -> Rgb {
        let g = (c[0] as i64 + c[1] as i64 + c[2] as i64) as f64 / 3.0;
        let tk = if b != 0 { let x = tints[k_ as usize]; [x.0, x.1, x.2] } else { [1.0, 1.0, 1.0] };
        let q = b as f64 / 3.0;
        let mut o = [0u8; 3];
        for i in 0..3 {
            let ch = c[i] as f64;
            let cc = (ch + (g - ch) * desat) * mu[i] * we[i];
            let (lo, hi) = (cc * ab[i], cc * tk[i]);
            o[i] = pyround(lo * (1.0 - q) + hi * q).clamp(0, 255) as u8;
        }
        o
    };
    let src = img.to_vec();
    let mut m: HashMap<Rgb, Rgb> = HashMap::new();
    for (i, c) in src.iter().enumerate() {
        img[i] = *m.entry(*c).or_insert_with(|| f(*c, 0, 0));
    }
    let mut ml: HashMap<(Rgb, u8, u8), Rgb> = HashMap::new();
    for &i in &lit {
        let k = (src[i], band[i], lid[i]);
        img[i] = *ml.entry(k).or_insert_with(|| f(k.0, k.1, k.2));
    }
    if weather == Some("fog") {
        let fmask = fogmask(fk);
        let pre: Vec<Rgb> = lit.iter().map(|&i| img[i]).collect();
        let fog = |c: Rgb, kp: u8, b: u8| -> Rgb {
            let k = (if kp != 0 { 0.34 } else { 0.12 }) * (1.0 - b as f64 / 4.0);
            [0, 1, 2].map(|i| pyround(c[i] as f64 + (fogc[i] - c[i] as f64) * k) as u8)
        };
        let mut mix: HashMap<(Rgb, u8), Rgb> = HashMap::new();
        for y in 0..hp {
            let fr = (y & 127) << 7;
            for x in 0..wp {
                let i = y * wp + x;
                let key = (img[i], fmask[fr + (x & 127)]);
                img[i] = *mix.entry(key).or_insert_with(|| fog(key.0, key.1, 0));
            }
        }
        for (n, &i) in lit.iter().enumerate() {
            let (y, x) = (i / wp, i % wp);
            img[i] = fog(pre[n], fmask[((y & 127) << 7) | (x & 127)], band[i]);
        }
    }
    if weather == Some("rain") || weather == Some("snow") {
        let rain = weather == Some("rain");
        let rnd = |k: &[i64]| rp(&[seed, 400 + t], k);
        let total = (wp * hp) as i64 / if rain { 220 } else { 260 };
        for n in 0..total {
            let (x, y) = (ti(rnd(&[1, n]) * wp as f64), ti(rnd(&[2, n]) * hp as f64));
            let mut pts: Vec<(i64, i64, Rgb)> = vec![];
            if rain {
                pts.extend((0..5).map(|j: i64| (x - j.div_euclid(2), y + j, [176, 196, 226])));
                if rnd(&[3, n]) < 0.15 {
                    pts.push((x - 3, y + 6, [150, 170, 200]));
                    pts.push((x - 1, y + 6, [150, 170, 200]));
                }
            } else {
                pts.push((x, y, [250, 250, 255]));
                if rnd(&[3, n]) < 0.25 {
                    pts.extend([(1, 0), (-1, 0), (0, 1), (0, -1)].iter().map(|&(dx, dy)| (x + dx, y + dy, [206, 216, 232])));
                }
            }
            for (px, py, c) in pts {
                if 0 <= px && px < wp as i64 && 0 <= py && py < hp as i64 {
                    img[py as usize * wp + px as usize] = c;
                }
            }
        }
    }
}

// ---------------------------------------------------------------- props: y-sorted placement

/// Draw sprite with its bottom-centre pixel at (x, y) onto image, y-sorted by the scene's depth map (env.place).
pub fn place(image: &mut Grid, sprite: &Grid, x: i64, y: i64, depth: Option<&mut [i64]>, z: Option<i64>) {
    blit(image, depth, sprite, x - (sprite.w / 2) as i64, y - sprite.h as i64 + 1, z.unwrap_or(y), true);
}
/// Sprite's top-left at (x0, y0). Opaque pixels claim the depth; translucent ones only blend (env._blit).
pub fn blit(image: &mut Grid, mut depth: Option<&mut [i64]>, sprite: &Grid, x0: i64, y0: i64, z: i64, claim: bool) {
    let (hh, ww) = (image.h as i64, image.w as i64);
    for j in 0..sprite.h {
        let py = y0 + j as i64;
        if !(0 <= py && py < hh) {
            continue;
        }
        for i in 0..sprite.w {
            let p = sprite.get(i, j);
            let px = x0 + i as i64;
            let di = (py * ww + px) as usize;
            if p[3] == 0 || !(0 <= px && px < ww) || depth.as_ref().is_some_and(|d| d[di] > z) {
                continue;
            }
            if p[3] == 255 {
                image.set(px as usize, py as usize, p);
                if claim {
                    if let Some(d) = depth.as_mut() {
                        d[di] = z;
                    }
                }
            } else {
                let (d, a) = (image.get(px as usize, py as usize), p[3] as u32);
                let mix = |s: u8, q: u8| ((s as u32 * a + q as u32 * (255 - a) + 127) / 255) as u8;
                image.set(px as usize, py as usize, [mix(p[0], d[0]), mix(p[1], d[1]), mix(p[2], d[2]), 255]);
            }
        }
    }
}
/// A raised stone platform under a throne (env._dais).
pub fn dais(rows: &mut Grid, x: i64, y: i64, w: i64, h: i64) {
    let pal = &wpal_all()["stone"];
    let (x0, y0, x1, y1) = (x * TS - 4, y * TS - 6, (x + w) * TS + 4, (y + h) * TS + 10);
    for py in y0.max(0)..y1.min(rows.h as i64) {
        for px in x0.max(0)..x1.min(rows.w as i64) {
            let t = if px == x0 || px == x1 - 1 || py == y0 || py == y1 - 1 { 0 }
                else if py >= y1 - 9 { if py > y1 - 8 { 1 } else { 0 } }
                else if py == y0 + 1 || px == x0 + 1 { 4 }
                else { cap_tone("stone", px, py, 0) + 1 };
            let c = pal[t as usize];
            rows.set(px as usize, py as usize, [c[0], c[1], c[2], 255]);
        }
    }
}
/// The wall-material demo room used by env.py's previews / check (env._wall_demo).
pub fn wall_demo(m: &str, seed: i64) -> Grid {
    let m = wall_name(m).expect("wall material");
    let (w, h) = (8, 4 + fh_of(m) + 1);
    let mut cap: HashMap<Cell, &'static str> = HashMap::new();
    for x in 0..w {
        for y in 0..h {
            if x == 0 || x == w - 1 || y == 0 || y == h - 1 {
                cap.insert((x, y), m);
            }
        }
    }
    cap.remove(&(5, h - 1));
    cap.insert((3, 2 + fh_of(m)), m);
    let fl = match m { "stone" => "stone", "brick" | "wood" => "planks", "cave" => "dirt", "hedge" | "cliff" => "grass", _ => "tile" };
    let mut l = Layout::new(w, h, vec![vec![prio(fl).unwrap(); (w + 1) as usize]; (h + 1) as usize], seed);
    l.cap = cap;
    l.door = HashSet::from([(2, 0)]);
    if m != "cave" && m != "hedge" {
        l.window = HashSet::from([(5, 0)]);
    }
    rows_grid(&render(&l, 0).0, (w * TS) as usize, (h * TS) as usize)
}

// ---------------------------------------------------------------- CLI jobs (parity / previews)

fn meta_bytes(sc: &Scene) -> Grid {
    let mut s = String::new();
    s += &sc.tiles.iter().map(|r| r.join(",")).collect::<Vec<_>>().join(";");
    s += "|";
    s += &sc.walkable.iter().flatten().map(|&b| if b { '1' } else { '0' }).collect::<String>();
    s += "|";
    s += &sc.slots.iter().map(|q| format!("{},{},{},{},{},{},{},{},{},{}", q.name, q.x, q.y, q.w, q.h, q.foot.0, q.foot.1, q.z, q.block as i32, q.on))
        .collect::<Vec<_>>().join(";");
    s += "|";
    s += &sc.lights.iter().map(|l| format!("{},{},{}", l.x, l.y, l.r)).collect::<Vec<_>>().join(";");
    s += &format!("|{}|{}/{}|", sc.place, sc.used.join(","), sc.ignored.join(","));
    let mut path: Vec<Cell> = sc.ctx.path.iter().copied().collect();
    path.sort();
    s += &path.iter().map(|c| format!("{},{}", c.0, c.1)).collect::<Vec<_>>().join(";");
    s += "|";
    s += &sc.ctx.exits.iter().map(|c| format!("{},{}", c.0, c.1)).collect::<Vec<_>>().join(";");
    let mut b = s.into_bytes();
    while b.len() % 4 != 0 {
        b.push(0);
    }
    Grid { w: b.len() / 4, h: 1, px: b.chunks(4).map(|c| [c[0], c[1], c[2], c[3]]).collect() }
}
fn depth_grid(d: &[i64], wp: usize, hp: usize) -> Grid {
    Grid { w: wp, h: hp, px: d.iter().map(|&v| (v as i32).to_le_bytes()).collect() }
}
/// One parity / preview job: {"fn": scene|terrain_map|tile|transition|wall_demo|render|place|dais, ...}.
pub fn job(j: &Value) -> Grid {
    let i = |k: &str, d: i64| j[k].as_i64().unwrap_or(d);
    let tags = || -> Vec<String> { j["tags"].as_array().map(|a| a.iter().map(|x| x.as_str().unwrap().to_string()).collect()).unwrap_or_default() };
    let sc = || {
        let o = j["origin"].as_array().map(|a| (a[0].as_i64().unwrap(), a[1].as_i64().unwrap())).unwrap_or((0, 0));
        scene(&tags(), i("w", 16), i("h", 12), i("seed", 0), i("t", 0), o)
    };
    match j["fn"].as_str().unwrap_or("scene") {
        "scene" => {
            let s = sc();
            match j["out"].as_str().unwrap_or("image") {
                "depth" => depth_grid(&s.depth, s.image.w, s.image.h),
                "meta" => meta_bytes(&s),
                _ => s.image,
            }
        }
        "terrain_map" => terrain_map(&tags(), i("x0", 0), i("y0", 0), i("w", 8), i("h", 4), i("seed", 0), i("t", 0)),
        "tile" => tile(j["terrain"].as_str().unwrap(), i("variant", 0), i("t", 0), j["color"].as_str()),
        "transition" => transition(j["lower"].as_str().unwrap(), j["upper"].as_str().unwrap(), i("mask", 0), i("t", 0), i("seed", 0)),
        "wall_demo" => wall_demo(j["m"].as_str().unwrap(), i("seed", 3)),
        "render" => {
            let v: Vec<Vec<usize>> = j["V"].as_array().unwrap().iter()
                .map(|r| r.as_array().unwrap().iter().map(|x| prio(x.as_str().unwrap()).unwrap()).collect()).collect();
            let (h, w) = (v.len() as i64 - 1, v[0].len() as i64 - 1);
            let l = Layout::new(w, h, v, i("seed", 0));
            rows_grid(&render(&l, i("t", 0)).0, (w * TS) as usize, (h * TS) as usize)
        }
        "place" => {
            let mut s = sc();
            for sp in j["sprites"].as_array().unwrap() {
                let a: Vec<i64> = sp.as_array().unwrap().iter().map(|x| x.as_i64().unwrap()).collect();
                let spr = Grid { w: a[2] as usize, h: a[3] as usize, px: vec![[a[4] as u8, a[5] as u8, a[6] as u8, a[7] as u8]; (a[2] * a[3]) as usize] };
                place(&mut s.image, &spr, a[0], a[1], Some(&mut s.depth), None);
            }
            s.image
        }
        "dais" => {
            let mut s = sc();
            let a: Vec<i64> = j["dais"].as_array().unwrap().iter().map(|x| x.as_i64().unwrap()).collect();
            dais(&mut s.image, a[0], a[1], a[2], a[3]);
            s.image
        }
        "dress" => {
            let d = dress_job(j, &sc());
            match j["out"].as_str().unwrap_or("image") {
                "depth" => depth_grid(&d.scene.depth, d.scene.image.w, d.scene.image.h),
                "meta" => text_grid(dress_meta(&d)),
                "frame" => d.frames[i("frame", 0) as usize].clone(),
                _ => d.scene.image,
            }
        }
        "interior" => {
            let d = dress_job(j, &sc());
            let e = d.placed.iter().filter(|e| e.prop.starts_with("building:")).nth(i("pick", 0) as usize).expect("a building");
            let (s, door, (pl, sd, tile)) = interior(&d, e, i("iw", 12), i("ih", 10));
            if j["out"].as_str() == Some("meta") {
                let mut m = meta_bytes(&s).px.iter().flat_map(|p| p.iter().copied()).filter(|&b| b != 0).map(|b| b as char).collect::<String>();
                m += &format!("|{},{}|{pl},{sd},{},{}", door.0, door.1, tile.0, tile.1);
                text_grid(m)
            } else {
                s.image
            }
        }
        f => panic!("env: unknown fn {f}"),
    }
}

// ---------------------------------------------------------------- dressing: props.rs props placed into a scene (env.dress)

/// scene slot -> (prop tags, fill the slot's width with copies?)
const SLOT_PROPS: &[(&str, &[&str], bool)] = &[("bar", &["table"], true), ("counter", &["table"], true), ("desk", &["table"], false),
    ("table", &["table"], false), ("shelf", &["bookshelf"], true), ("bookshelf", &["bookshelf"], true),
    ("wardrobe", &["cupboard"], true), ("cupboard", &["cupboard"], true), ("bed", &["bed"], false),
    ("chest", &["chest"], false), ("barrel", &["barrel"], false), ("crate", &["crate"], false),
    ("bucket", &["pots"], false), ("throne", &["throne"], false), ("altar", &["altar"], false),
    ("pillar", &["pillar"], false), ("pillar_broken", &["pillar", "broken"], false), ("pew", &["stool"], true),
    ("brazier", &["brazier"], false), ("hearth", &["hearth"], false), ("torch", &["torch"], false),
    ("banner", &["banner"], false), ("candle", &["candle"], false), ("sign", &["banner", "blue"], false),
    ("painting", &["icon"], false), ("chains", &["shackles"], false), ("tree", &["tree"], false),
    ("pine", &["tree", "pine"], false), ("palm", &["tree", "palm"], false), ("dead_tree", &["tree", "dead"], false),
    ("bush", &["bush"], false), ("stump", &["stump"], false), ("rock", &["rock"], false),
    ("campfire", &["campfire"], false), ("signpost", &["signpost"], false), ("lamp", &["lantern"], false),
    ("well", &["well"], false), ("stall", &["stall"], false), ("cart", &["cart"], false),
    ("grave", &["gravestone"], false), ("mausoleum", &["sarcophagus"], false), ("log", &["log"], false),
    ("reeds", &["bush", "small", "moss"], false), ("driftwood", &["log", "deadwood"], false),
    ("vent", &["rock", "burning"], false), ("crystal", &["crystals"], false), ("mushroom", &["mushrooms"], false),
    ("cauldron", &["cauldron"], false), ("herbs", &["herbs"], false), ("cookpot", &["cookpot"], false),
    ("sacks", &["sacks"], false), ("bookwall", &["bookwall"], false), ("potion_shelf", &["potion_shelf"], true),
    ("lectern", &["lectern"], false), ("alembic", &["alembic"], false), ("scroll_rack", &["scroll_rack"], true),
    ("statue", &["statue"], false), ("sarcophagus", &["sarcophagus"], false), ("bones", &["bones"], false),
    ("rack", &["rack"], false), ("beam", &["pillar", "wood"], false), ("mast", &["pillar", "wood", "large"], false),
    ("helm", &["helm"], false), ("cannon", &["cannon"], false), ("rope", &["rope_coil"], false),
    ("produce", &["produce"], false), ("fence", &["fence"], true), ("tent", &["tent"], false),
    ("flowers", &["flowers"], false), ("boat", &["log", "deadwood"], false)];
const SOFT: [&str; 6] = ["flowers", "mushrooms", "bones", "rug", "candle", "bedroll"]; // do not block walking
const WALL_MOUNT: [(&str, i64); 6] = [("torch", 6), ("banner", 2), ("candle", 22), ("lantern", 20), ("icon", 10), ("shackles", 4)];
const MIRROR: [&str; 3] = ["cart", "wagon", "cannon"];
const CLUTTER: &[(&str, &[&str])] = &[("tavern_room", &["barrel", "sacks", "crate", "keg"]), ("shop", &["crate", "sacks", "pots", "barrel"]),
    ("alchemist_shop", &["pots", "crystals", "herbs", "pots"]), ("library", &["pots", "candle"]),
    ("bedroom", &["pots", "chest"]), ("inn_bedroom", &["pots", "chest"]), ("throne_room", &[]),
    ("temple", &["candle", "offering_bowl"]), ("dungeon_cell", &["bones", "pots"]), ("cave", &["bones", "rock", "mushrooms"]),
    ("forest_clearing", &["flowers", "rock", "mushrooms"]), ("camp", &["sacks", "flowers", "rock"]),
    ("road", &["flowers", "rock"]), ("beach", &["rock"]), ("town_square", &["barrel", "crate", "sacks"]),
    ("graveyard", &["flowers", "bones", "rock"]), ("swamp", &["mushrooms"]), ("snowfield", &["rock"]),
    ("volcano", &["rock", "bones"]), ("kitchen", &["sacks", "barrel", "pots", "produce"]),
    ("market_street", &["crate", "barrel", "sacks", "produce"]), ("harbour", &["crate", "barrel", "rope_coil"]),
    ("ship_deck", &["barrel", "rope_coil", "crate"]), ("sewer", &["bones", "pots"]), ("mine", &["rock", "crate", "sacks"]),
    ("ruins", &["rock", "flowers", "bones"]), ("crypt", &["bones", "candle", "pots"]), ("mage_tower", &["pots", "candle"]),
    ("arena", &["bones", "barrel"]), ("farm", &["sacks", "flowers", "produce"]), ("oasis", &["rock", "flowers"]),
    ("jungle", &["bush", "flowers", "mushrooms"]), ("mountain_pass", &["rock"])];
const BUILDS: &[(&str, &[&str])] = &[("farm", &["cottage", "longhouse", "hut"]), ("harbour", &["shop", "tavern", "hut"]),
    ("market_street", &["shop", "tavern", "smithy", "shop"]), ("town_square", &["tavern", "shop", "temple", "cottage"])];
const DEFAULT_AT: &[(&str, &str)] = &[("bed", "north"), ("bookshelf", "north"), ("cupboard", "north"), ("banner", "wall"), ("torch", "wall"),
    ("icon", "wall"), ("shackles", "wall"), ("table", "free"), ("rug", "center"), ("throne", "north_center"),
    ("altar", "north_center"), ("tree", "edge"), ("chest", "edge"), ("tent", "any"), ("statue", "north_center"),
    ("bookwall", "north"), ("hearth", "north"), ("potion_shelf", "north")];
/// building kind -> the place behind its door
pub const INTERIOR: &[(&str, &str)] = &[("cottage", "bedroom"), ("shop", "shop"), ("smithy", "kitchen"), ("tavern", "tavern_room"),
    ("temple", "temple"), ("tower", "mage_tower"), ("hut", "inn_bedroom"), ("longhouse", "tavern_room"), ("ruin", "crypt"),
    ("castle", "throne_room")];
fn lk<V: Copy>(t: &[(&str, V)], k: &str) -> Option<V> {
    t.iter().find(|(a, _)| *a == k).map(|(_, v)| *v)
}
fn interior_of(kind: &str) -> &'static str {
    INTERIOR.iter().find(|(a, _)| *a == kind).map(|(_, v)| *v).unwrap_or("bedroom")
}

/// One placed prop or building (env.dress()["placed"] entry). light = (x, y, radius px, colour, flicker).
#[derive(Clone)]
pub struct Placed {
    pub prop: String,
    pub tags: Vec<String>,
    pub tile: Cell,
    pub footprint: Cell,
    pub on: &'static str,
    pub anchor: Cell,
    pub z: i64,
    pub traits: Vec<String>,
    pub facing: &'static str,
    pub data: Value,
    pub light: Vec<(i64, i64, i64, Option<Rgb>, f64)>,
    pub block: bool,
    pub slot: Option<String>,
    pub imgs: Rc<Vec<Grid>>,
    pub xy: Cell,
}
/// dress() result: the scene (image = frame 0, depth / lights / walkable / used / ignored updated) + all light frames.
pub struct Dressed {
    pub scene: Scene,
    pub frames: Vec<Grid>,
    pub placed: Vec<Placed>,
}

type PKey = (Vec<String>, Option<String>, Option<String>);
thread_local! {
    static PCACHE: RefCell<HashMap<PKey, Rc<crate::props::PropOut>>> = RefCell::new(HashMap::new());
    static BCACHE: RefCell<HashMap<Vec<String>, Rc<crate::props::PropOut>>> = RefCell::new(HashMap::new());
}
/// props.prop, cached; time / weather go in as the props scene (env._prop).
fn prop_c(tags: &[String], time: Option<&str>, weather: Option<&str>) -> Rc<crate::props::PropOut> {
    let key = (tags.to_vec(), time.map(String::from), weather.map(String::from));
    if let Some(v) = PCACHE.with(|c| c.borrow().get(&key).cloned()) {
        return v;
    }
    let sc = crate::props::Scene { time: Some(time.unwrap_or("day").into()), weather: Some(weather.unwrap_or("clear").into()) };
    let v = Rc::new(crate::props::prop(tags, false, &sc));
    PCACHE.with(|c| c.borrow_mut().insert(key, v.clone()));
    v
}
fn pair(v: &Value) -> Cell {
    (v[0].as_i64().unwrap_or(0), v[1].as_i64().unwrap_or(0))
}
fn pname(o: &crate::props::PropOut) -> String {
    o.meta["spec"]["name"].as_str().unwrap_or("").to_string()
}
fn soft(n: &str) -> bool {
    SOFT.contains(&n)
}
fn sv(v: &[&str]) -> Vec<String> {
    v.iter().map(|x| x.to_string()).collect()
}

struct Dr<'a> {
    sc: &'a Scene,
    ctx: &'a Ctx,
    seed: i64,
    walk: Vec<Vec<bool>>,
    taken: HashSet<Cell>,
    rugs: HashSet<Cell>,
    reserved: HashSet<Cell>,
    placed: Vec<Placed>,
    used_faces: HashSet<Cell>,
    tw: (Option<String>, Option<String>),
    room: bool,
}
impl Dr<'_> {
    fn r(&self, k: &[i64]) -> f64 {
        rp(&[self.seed, 777], k)
    }
    fn ok_reach(&mut self, cells: &[Cell]) -> bool {
        let e0 = self.ctx.exits[0];
        let before = reach(&self.walk, e0);
        for &(x, y) in cells {
            self.walk[y as usize][x as usize] = false;
        }
        let after = reach(&self.walk, e0);
        let left = before.iter().filter(|c| !cells.contains(c)).count();
        if after.len() == left && self.ctx.exits.iter().all(|e| after.contains(e)) {
            return true;
        }
        for &(x, y) in cells {
            self.walk[y as usize][x as usize] = true;
        }
        false
    }
    fn pc(&self, tg: &[String]) -> Rc<crate::props::PropOut> {
        prop_c(tg, self.tw.0.as_deref(), self.tw.1.as_deref())
    }
    fn tagged(&self, tags: &[String], traits: &[String], k: i64, x: i64, y: i64) -> Vec<String> {
        let mut tg = tags.to_vec();
        tg.extend(traits.iter().map(|t| format!("trait:{t}")));
        tg.push(format!("seed:{}", (self.r(&[k, x, y]) * 1e6) as i64));
        tg
    }
    /// A floor prop with its footprint's top-left tile at (x, y): the entry's index, or None.
    fn put(&mut self, tags: &[String], x: i64, y: i64, slot: Option<&str>, traits: &[String]) -> Option<usize> {
        let tg = self.tagged(tags, traits, 1, x, y);
        let out = self.pc(&tg);
        let name = pname(&out);
        let (fw, fh) = pair(&out.meta["footprint"]);
        let ground = out.layer == "ground";
        let cells: Vec<Cell> = (0..fh).flat_map(|j| (0..fw).map(move |i| (x + i, y + j))).collect();
        let (w, h) = (self.ctx.w, self.ctx.h);
        if cells.iter().any(|&(cx, cy)| !(0 <= cx && cx < w && 0 <= cy && cy < h) || !self.ctx.walk0[cy as usize][cx as usize]) {
            return None;
        }
        if y * TS - pair(&out.meta["tile_origin"]).1 < 0 {
            return None;
        }
        if ground {
            if cells.iter().any(|c| self.rugs.contains(c)) {
                return None;
            }
            self.rugs.extend(cells.iter().copied());
        } else {
            if cells.iter().any(|c| self.taken.contains(c) || self.reserved.contains(c) || (self.ctx.path.contains(c) && !soft(&name))) {
                return None;
            }
            if !soft(&name) && !self.ok_reach(&cells) {
                return None;
            }
            self.taken.extend(cells.iter().copied());
        }
        Some(self.entry(&out, name, tg, (x, y), if ground { "ground" } else { "floor" }, slot, traits))
    }
    /// Hang a prop on the face column under cap (x, y0).
    fn put_wall(&mut self, tags: &[String], x: i64, y0: i64, slot: Option<&str>, traits: &[String]) -> Option<usize> {
        if (-1..=1).any(|d| self.used_faces.contains(&(x + d, y0))) || matches!(self.ctx.cap.get(&(x, y0)), None | Some(&"cliff"))
            || !self.ctx.faces.contains_key(&(x, y0 + 1)) {
            return None;
        }
        if self.ctx.door.contains(&(x, y0)) || self.ctx.window.contains(&(x, y0)) {
            return None;
        }
        self.used_faces.insert((x, y0));
        let tg = self.tagged(tags, traits, 2, x, y0);
        let out = self.pc(&tg);
        let name = pname(&out);
        Some(self.entry(&out, name, tg, (x, y0 + 1), "wall", slot, traits))
    }
    #[allow(clippy::too_many_arguments)]
    fn entry(&mut self, out: &crate::props::PropOut, name: String, tg: Vec<String>, tile: Cell, on: &'static str, slot: Option<&str>,
             traits: &[String]) -> usize {
        let mut imgs = out.sprite.images.clone();
        let (fw, fh) = pair(&out.meta["footprint"]);
        let (mut ax, ay) = pair(&out.meta["anchor"]);
        let (mut ox, oy) = pair(&out.meta["tile_origin"]);
        let (x0b, y0b, x1b, _) = self.ctx.bx;
        let mut facing = if on == "wall" || tile.1 <= y0b { "south" } else if tile.0 <= x0b { "east" }
            else if tile.0 + fw - 1 >= x1b { "west" } else { "south" };
        let mut flip = 0i64;
        if MIRROR.contains(&name.as_str()) && tile.0 * 2 + fw > self.ctx.w {
            flip = imgs[0].w as i64;
            imgs = imgs.iter().map(|g| {
                let mut m = g.clone();
                for y in 0..g.h {
                    for x in 0..g.w {
                        m.set(x, y, g.get(g.w - 1 - x, y));
                    }
                }
                m
            }).collect();
            ax = flip - 1 - ax;
            ox = flip - fw * TS - ox;
            facing = "west";
        }
        let (x0, y0, z) = if on == "wall" {
            let m = self.ctx.cap[&(tile.0, tile.1 - 1)];
            let foot = (tile.1 + fh_of(m)) * TS - 1 - lk(&WALL_MOUNT, &name).unwrap_or(8);
            (tile.0 * TS + TS / 2 - ax, foot - ay, (tile.1 + fh_of(m)) * TS)
        } else {
            let (x0, y0) = (tile.0 * TS - ox, tile.1 * TS - oy);
            (x0, y0, if on == "ground" { -1 } else { y0 + ay })
        };
        let mut trs: Vec<String> = traits.to_vec();
        for t in out.meta["traits"].as_array().into_iter().flatten() {
            if t["tell"].as_bool().unwrap_or(false) || t["drawn"].as_bool().unwrap_or(false) {
                trs.push(t["name"].as_str().unwrap_or("").to_string());
            }
        }
        let mut seen = HashSet::new();
        trs.retain(|t| seen.insert(t.clone()));
        let light = out.meta["light"].as_array().into_iter().flatten().filter(|l| !l["dark"].as_bool().unwrap_or(false)).map(|l| {
            let (px, py) = pair(&l["pos"]);
            let col = l["colour"].as_array().map(|c| [c[0].as_f64().unwrap() as u8, c[1].as_f64().unwrap() as u8, c[2].as_f64().unwrap() as u8]);
            (x0 + if flip != 0 { flip - 1 - px } else { px }, y0 + py, pyround(l["radius"].as_f64().unwrap() * TS as f64), col,
             l["flicker"].as_f64().unwrap_or(0.3) * 0.3)
        }).collect();
        let data = if out.meta["data"].is_null() { json!({}) } else { out.meta["data"].clone() };
        self.placed.push(Placed { block: on == "floor" && !soft(&name), prop: name, tags: tg.into_iter().filter(|t| !t.starts_with("seed:")).collect(),
            tile, footprint: (fw, fh), on, anchor: (x0 + ax, y0 + ay), z, traits: trs, facing,
            data, light, slot: slot.map(String::from), imgs: Rc::new(imgs), xy: (x0, y0) });
        self.placed.len() - 1
    }
    fn near_cells(&self, x: i64, y: i64, fw: i64, fh: i64) -> Vec<Cell> {
        let mut v: Vec<Cell> = (-1..fh + 1).flat_map(|dy| (-1..fw + 1).map(move |dx| (dx, dy)))
            .filter(|&(dx, dy)| !(0 <= dx && dx < fw && 0 <= dy && dy < fh)).map(|(dx, dy)| (x + dx, y + dy)).collect();
        v.sort_by(|a, b| self.r(&[3, a.0, a.1]).partial_cmp(&self.r(&[3, b.0, b.1])).unwrap());
        v
    }
    fn chairs_around(&mut self, i: usize) {
        let (x, y) = self.placed[i].tile;
        let fw = self.placed[i].footprint.0;
        let stool = matches!(self.ctx.place, "tavern_room" | "shop" | "camp" | "kitchen");
        let seat = sv(&[if stool { "stool" } else { "chair" }]);
        let mut cs = vec![(x - 1, y), (x + fw, y)];
        cs.extend((0..fw).map(|i| (x + i, y - 1)));
        if stool {
            cs.extend((0..fw).map(|i| (x + i, y + 1)));
        }
        for (cx, cy) in cs {
            if self.r(&[4, cx, cy]) < 0.85 {
                self.put(&seat, cx, cy, None, &[]);
            }
        }
    }
    fn spots(&self, wh: &str, fw: i64, fh: i64) -> Option<Vec<Cell>> {
        let (x0, y0, x1, y1) = self.ctx.bx;
        let (w, h) = (self.ctx.w, self.ctx.h);
        let allc: Vec<Cell> = (y0..y1 - fh + 2).flat_map(|y| (x0..x1 - fw + 2).map(move |x| (x, y))).collect();
        let kw = crcs(wh);
        let sh = |mut cs: Vec<Cell>| {
            cs.sort_by(|a, b| self.r(&[5, kw, a.0, a.1]).partial_cmp(&self.r(&[5, kw, b.0, b.1])).unwrap());
            cs
        };
        if let Some((a, b)) = wh.split_once(',') {
            let ok = |s: &str| { let t = s.strip_prefix('-').unwrap_or(s); !t.is_empty() && t.bytes().all(|c| c.is_ascii_digit()) };
            return Some(if ok(a) && ok(b) { vec![(a.parse().unwrap(), b.parse().unwrap())] } else { vec![] });
        }
        let f = |p: &dyn Fn(&Cell) -> bool| allc.iter().copied().filter(|c| p(c)).collect::<Vec<_>>();
        Some(match wh {
            "north" => sh(f(&|c| c.1 == y0)),
            "south" => sh(f(&|c| c.1 == y1 - fh + 1)),
            "west" => sh(f(&|c| c.0 == x0)),
            "east" => sh(f(&|c| c.0 == x1 - fw + 1)),
            "corner" => vec![(x0, y0), (x1 - fw + 1, y0), (x0, y1 - fh + 1), (x1 - fw + 1, y1 - fh + 1)],
            "north_center" => vec![(w.div_euclid(2) - fw.div_euclid(2) + (fw % 2 == 0) as i64, y0)],
            "center" => {
                let key = |c: &Cell| ((c.0 as f64 + fw as f64 / 2.0 - w as f64 / 2.0).abs() + (c.1 as f64 + fh as f64 / 2.0 - h as f64 / 2.0).abs(),
                                      self.r(&[6, c.0, c.1]));
                let mut v = allc.clone();
                v.sort_by(|a, b| key(a).partial_cmp(&key(b)).unwrap());
                v
            }
            "free" => sh(f(&|c| x0 < c.0 && c.0 + fw - 1 < x1 && y0 < c.1 && c.1 + fh - 1 < y1)),
            "edge" => sh(f(&|c| (c.0 - x0).min(c.1 - y0).min(x1 - c.0 - fw + 1).min(y1 - c.1 - fh + 1) <= 0)),
            "any" => sh(allc.clone()),
            _ => return None,
        })
    }
    fn put_at(&mut self, tags: &[String], wh: &str, traits: &[String], n: usize, slot: Option<&str>) -> Option<Vec<usize>> {
        let mut got = vec![];
        if wh.starts_with("wall") {
            let set: HashSet<Cell> = self.ctx.faces.iter().filter(|(_, f)| f.1 == 1).map(|(&(x, _), f)| (x, f.2)).collect();
            let mut cs: Vec<Cell> = set.into_iter().collect();
            cs.sort_by(|a, b| self.r(&[7, a.0, a.1]).partial_cmp(&self.r(&[7, b.0, b.1])).unwrap());
            for (x, y0) in cs {
                if got.len() >= n {
                    break;
                }
                if let Some(e) = self.put_wall(tags, x, y0, slot, traits) {
                    got.push(e);
                }
            }
            return Some(got);
        }
        let mut t1 = tags.to_vec();
        t1.push("seed:1".into());
        let (fw, fh) = pair(&prop_c(&t1, None, None).meta["footprint"]);
        let cs = if let Some(target) = wh.strip_prefix("near:") {
            let mut cs: Vec<Cell> = vec![];
            let near: Vec<(Cell, Cell)> = self.placed.iter().filter(|e| e.prop == target || e.slot.as_deref() == Some(target))
                .map(|e| (e.tile, e.footprint)).collect();
            for (t, fp) in near {
                cs.extend(self.near_cells(t.0, t.1, fp.0, fp.1));
            }
            for sl in self.sc.slots.iter().filter(|sl| sl.name == target) {
                cs.extend(self.near_cells(sl.x, sl.y, sl.w, sl.h));
            }
            cs
        } else {
            self.spots(wh, fw, fh)?
        };
        for (x, y) in cs {
            if got.len() >= n {
                break;
            }
            if let Some(e) = self.put(tags, x, y, slot, traits) {
                got.push(e);
            }
        }
        Some(got)
    }
    /// A props.rs building on a building slot; its door links to an interior scene by seed (env._building).
    fn building(&mut self, sl: &Slot, kind: &str) -> bool {
        let mut tg = vec![kind.to_string()];
        if self.ctx.weather.as_deref() == Some("snow") {
            tg.push("snowy".into());
        }
        tg.push(format!("seed:{}", (self.r(&[11, sl.x]) * 1e6) as i64));
        let b = match BCACHE.with(|c| c.borrow().get(&tg).cloned()) {
            Some(b) => b,
            None => {
                let b = Rc::new(crate::props::building(&tg, false, &crate::props::Scene::default()));
                BCACHE.with(|c| c.borrow_mut().insert(tg.clone(), b.clone()));
                b
            }
        };
        let (fw, fh) = pair(&b.meta["footprint"]);
        let (ex, ey) = if b.meta["entry"].is_array() { pair(&b.meta["entry"]) } else { (0, fh) };
        let (ox, oy) = pair(&b.meta["tile_origin"]);
        let (w, h) = (self.ctx.w, self.ctx.h);
        for y in sl.y..h - fh {
            for x in 0.max(sl.x - 1)..=(w - fw).min(sl.x + 1) {
                let cells: Vec<Cell> = (0..fh).flat_map(|j| (0..fw).map(move |i| (x + i, y + j))).collect();
                let ent = (x + ex, y + ey);
                if y * TS - oy < 0 || cells.iter().any(|&c| !(0 <= c.0 && c.0 < w && 0 <= c.1 && c.1 < h) || !self.walk[c.1 as usize][c.0 as usize]
                    || self.taken.contains(&c) || self.reserved.contains(&c) || self.ctx.path.contains(&c)) {
                    continue;
                }
                if !(0 <= ent.1 && ent.1 < h && 0 <= ent.0 && ent.0 < w && self.walk[ent.1 as usize][ent.0 as usize] && !self.taken.contains(&ent)) {
                    continue;
                }
                if !self.ok_reach(&cells) {
                    continue;
                }
                self.taken.extend(cells.iter().copied());
                self.reserved.insert(ent);
                let (ax, ay) = pair(&b.meta["anchor"]);
                let (x0, y0) = (x * TS - ox, y * TS - oy);
                let data = json!({"door": b.meta["door"], "entry": [ent.0, ent.1], "interior": {
                    "place": interior_of(kind), "seed": (r(&[self.ctx.seed, 404, x, y]) * 1e9) as i64}});
                self.placed.push(Placed { prop: format!("building:{kind}"), tags: vec![kind.to_string()], tile: (x, y), footprint: (fw, fh),
                    on: "floor", anchor: (x0 + ax, y0 + ay), z: y0 + ay, traits: vec![], facing: "south", data, light: vec![], block: true,
                    slot: Some("building".into()), imgs: Rc::new(b.sprite.images.clone()), xy: (x0, y0) });
                return true;
            }
        }
        false
    }
}

/// Scene -> the scene with props placed, lit and y-sorted (env.dress). props_tags None = fill by the place's rules; else
/// AI-given props "<prop tags> [at:<where>] [wall:north] [near:<prop>] [x<N>] [trait:<t>]". density = clutter per free
/// floor cell (None = 0.06). frames > 1 = flickering light frames. auto = also run the rules when props_tags are given.
pub fn dress(sc: &Scene, props_tags: Option<&[String]>, density: Option<f64>, seed: Option<i64>, frames: usize, auto: Option<bool>) -> Dressed {
    let ctx = &sc.ctx;
    let (w, h) = (ctx.w, ctx.h);
    let place_name = ctx.place;
    let seed = seed.unwrap_or(ctx.seed);
    let tw0 = match ctx.time.as_deref() {
        Some(t @ ("day" | "dusk" | "night")) => t.to_string(),
        _ => if ctx.amb == DIM { "night".into() } else { "day".into() },
    };
    let mut d = Dr { sc, ctx, seed, walk: ctx.walk0.clone(), taken: HashSet::new(), rugs: HashSet::new(), reserved: ctx.reserved.clone(),
        placed: vec![], used_faces: HashSet::new(), tw: (Some(tw0), ctx.weather.clone()), room: ctx.kind == "room" };
    let (mut used, mut ignored, mut dais_v): (Vec<String>, Vec<String>, Vec<(i64, i64, i64, i64)>) = (vec![], vec![], vec![]);
    let fp1 = |tags: &[String]| {
        let mut t = tags.to_vec();
        t.push("seed:1".into());
        prop_c(&t, None, None)
    };
    if auto.unwrap_or(props_tags.is_none()) {
        let mut trees: Vec<Cell> = vec![];
        for sl in &sc.slots {
            let name = sl.name;
            if name == "door" || name == "exit" {
                continue;
            }
            if name == "building" {
                let ks: &[&str] = lk(BUILDS, place_name).unwrap_or(&["cottage", "shop", "smithy", "hut"]);
                let i = (d.r(&[8, sl.x]) * ks.len() as f64) as usize;
                let order: Vec<&str> = ks[i..].iter().chain(ks[..i].iter()).copied().chain(["hut"]).collect();
                for kind in order {
                    if d.building(sl, kind) {
                        break;
                    }
                }
                continue;
            }
            let Some((tags, fill)) = SLOT_PROPS.iter().find(|x| x.0 == name).map(|x| (sv(x.1), x.2)) else { continue };
            if sl.on == "wall" {
                if name == "hearth" {
                    if d.put(&tags, sl.x, sl.y + sl.h, Some(name), &[]).is_none() {
                        d.put(&tags, sl.x - 1, sl.y + sl.h, Some(name), &[]);
                    }
                } else {
                    d.put_wall(&tags, sl.x, sl.y - 1, Some(name), &[]);
                }
                continue;
            }
            if matches!(name, "tree" | "pine" | "palm" | "dead_tree") {
                if trees.iter().any(|&(a, b)| (sl.x - a).abs() <= 1 && (sl.y - b).abs() <= 1) {
                    continue;
                }
                if d.put(&tags, sl.x, sl.y, Some(name), &[]).is_some() {
                    trees.push((sl.x, sl.y));
                }
                continue;
            }
            let fw = pair(&fp1(&tags).meta["footprint"]).0;
            if (name == "table" || name == "desk") && d.room {
                let tabs: Vec<Cell> = d.placed.iter().filter(|e| matches!(e.slot.as_deref(), Some("table" | "desk"))).map(|e| e.tile).collect();
                let mut cs = d.spots("free", fw + 2, 3).unwrap_or_default();
                let key = |c: &Cell| {
                    let m = tabs.iter().map(|&(a, b)| (c.0 + 1 - a).abs() as f64 + (c.1 + 1 - b).abs() as f64 * 1.5)
                        .fold(None, |m: Option<f64>, v| Some(m.map_or(v, |m| m.min(v)))).unwrap_or(0.0);
                    (-m, d.r(&[12, c.0, c.1]))
                };
                cs.sort_by(|a, b| key(a).partial_cmp(&key(b)).unwrap());
                for (x, y) in cs {
                    if !(0..3).any(|j| (0..fw + 2).any(|i| d.taken.contains(&(x + i, y + j)))) {
                        if let Some(e) = d.put(&tags, x + 1, y + 1, Some(name), &[]) {
                            d.chairs_around(e);
                            let t = d.placed[e].tile;
                            if matches!(place_name, "bedroom" | "alchemist_shop" | "library") {
                                d.put(&sv(&["rug", "red"]), t.0, t.1, None, &[]);
                            }
                            if place_name == "alchemist_shop" {
                                d.put(&sv(&["candle"]), t.0 - 1, t.1 - 1, None, &[]);
                            }
                            break;
                        }
                    }
                }
                continue;
            }
            let xs: Vec<i64> = if fill { (sl.x..sl.x + sl.w - fw + 1).step_by(fw.max(1) as usize).collect() } else { vec![sl.x + (sl.w - fw).div_euclid(2)] };
            for x in xs {
                let Some(e) = d.put(&tags, x, sl.y, Some(name), &[]) else { continue };
                let t = d.placed[e].tile;
                if name == "throne" {
                    dais_v.push((t.0 - 1, t.1, 3, 1));
                }
                if (name == "table" || name == "desk") && d.room {
                    d.chairs_around(e);
                    if matches!(place_name, "bedroom" | "alchemist_shop" | "library") && name != "bar" {
                        d.put(&sv(&["rug", "red"]), t.0, t.1, None, &[]);
                    }
                }
                if name == "bed" {
                    if d.put(&sv(&["rug", "blue"]), t.0, t.1 + 1, None, &[]).is_none() {
                        d.put(&sv(&["rug", "blue"]), t.0 - 1, t.1 + 1, None, &[]);
                    }
                    d.put(&sv(&["chest"]), t.0 + 1, t.1 + 1, None, &[]);
                }
                if name == "stall" && d.put(&sv(&["produce"]), t.0 + 2, t.1, None, &[]).is_none() {
                    d.put(&sv(&["crate"]), t.0 - 1, t.1, None, &[]);
                }
                if (name == "mausoleum" || name == "sarcophagus") && d.r(&[13, t.0, t.1]) < 0.6 {
                    d.put(&sv(&["candle"]), t.0 + 1, t.1, None, &[]);
                }
                if name == "campfire" {
                    let (x0, y0) = t;
                    d.put(&sv(&["stump"]), x0 - 1, y0, None, &[]);
                    d.put(&sv(&["stump"]), x0 + 1, y0 - 1, None, &[]);
                    d.put(&sv(&["log"]), x0, y0 + 1, None, &[]);
                    if place_name == "camp" {
                        for (dx, dy) in [(-4, -3), (2, -3), (-5, 1), (3, 1), (-1, -4)] {
                            d.put(&sv(&["tent"]), x0 + dx, y0 + dy, None, &[]);
                        }
                    }
                }
                if name == "bush" {
                    for c in d.near_cells(t.0, t.1, 1, 1).into_iter().take(2) {
                        d.put(&sv(&["bush", "small"]), c.0, c.1, None, &[]);
                    }
                }
                if name == "table" && place_name == "alchemist_shop" {
                    d.put(&sv(&["candle"]), t.0 - 1, t.1 - 1, None, &[]);
                }
            }
        }
        let mood_k = if matches!(ctx.mood.as_deref(), Some("gloomy" | "eerie" | "bloody" | "sickly")) { 1.6 } else { 1.0 };
        let dens = density.unwrap_or(0.06);
        let free: Vec<Cell> = (0..h).flat_map(|y| (0..w).map(move |x| (x, y)))
            .filter(|&(x, y)| d.walk[y as usize][x as usize] && !d.taken.contains(&(x, y)) && !d.reserved.contains(&(x, y)) && !ctx.path.contains(&(x, y)))
            .collect();
        let mut n = (free.len() as f64 * dens * mood_k) as i64;
        let (x0b, y0b, x1b, y1b) = ctx.bx;
        let hug = |c: &Cell| if d.room { (c.0 - x0b).min(c.1 - y0b).min(x1b - c.0).min(y1b - c.1) } else {
            -((-1..=1).flat_map(|dx| (-1..=1).map(move |dy| (dx, dy))).filter(|&(dx, dy)| d.taken.contains(&(c.0 + dx, c.1 + dy))).count() as i64)
        };
        let mut order: Vec<(i64, f64, Cell)> = free.iter().map(|c| (hug(c), d.r(&[9, c.0, c.1]), *c)).collect();
        order.sort_by(|a, b| (a.0, a.1).partial_cmp(&(b.0, b.1)).unwrap());
        let pool: &[&str] = lk(CLUTTER, place_name).unwrap_or(&["pots"]);
        for &(_, _, c) in order.iter().take((n.max(0) * 3) as usize) {
            if n <= 0 || pool.is_empty() {
                break;
            }
            let item = pool[(d.r(&[10, c.0, c.1]) * pool.len() as f64) as usize];
            if d.put(&sv(&[item]), c.0, c.1, None, &[]).is_some() {
                n -= 1;
                if item == "flowers" {
                    for c2 in d.near_cells(c.0, c.1, 1, 1).into_iter().take(2) {
                        d.put(&sv(&["flowers"]), c2.0, c2.1, None, &[]);
                    }
                }
            }
        }
    }
    for entry in props_tags.unwrap_or(&[]) {
        let (mut wh, mut n, mut traits, mut tags): (Option<String>, usize, Vec<String>, Vec<String>) = (None, 1, vec![], vec![]);
        for tk in entry.split_whitespace() {
            let low = tk.to_lowercase();
            let (k, sep, v) = match low.split_once(':') { Some((a, b)) => (a.to_string(), true, b.to_string()), None => (low.clone(), false, String::new()) };
            let digits = |s: &str| !s.is_empty() && s.bytes().all(|c| c.is_ascii_digit());
            if (k == "at" || k == "near") && sep {
                wh = Some(if k == "near" { low.clone() } else { v });
            } else if k == "wall" && sep {
                wh = Some("wall".into());
            } else if k == "trait" && sep {
                traits.push(v);
            } else if (k == "count" && digits(&v)) || (k.starts_with('x') && digits(&k[1..]) && !sep) {
                n = if sep { v.parse().unwrap() } else { k[1..].parse().unwrap() };
            } else {
                tags.push(tk.to_string());
            }
        }
        let p1 = fp1(&tags);
        let name = pname(&p1);
        let wh = wh.filter(|x| !x.is_empty()).unwrap_or_else(|| lk(DEFAULT_AT, &name).unwrap_or("any").to_string());
        match d.put_at(&tags, &wh, &traits, n, None) {
            None => ignored.push(format!("{entry} (unknown place)")),
            Some(got) if got.is_empty() => ignored.push(format!("{entry} (no room)")),
            Some(got) => {
                used.push(entry.clone());
                let bad: Vec<String> = p1.meta["report"]["ignored"].as_array().into_iter().flatten().filter_map(|x| x.as_str().map(String::from)).collect();
                if !bad.is_empty() {
                    ignored.push(format!("{entry} (prop ignored: {})", bad.join(" ")));
                }
                for e in got {
                    if d.placed[e].prop == "throne" {
                        let t = d.placed[e].tile;
                        dais_v.push((t.0 - 1, t.1, 3, 1));
                    }
                    if d.placed[e].prop == "table" && d.room {
                        d.chairs_around(e);
                    }
                }
            }
        }
    }
    let rch = reach(&d.walk, ctx.exits[0]);
    assert!(ctx.exits.iter().all(|e| rch.contains(e)), "dress broke the paths between doors");
    let mut occ = HashSet::new();
    for e in d.placed.iter().filter(|e| e.on == "floor") {
        for j in 0..e.footprint.1 {
            for i in 0..e.footprint.0 {
                assert!(occ.insert((e.tile.0 + i, e.tile.1 + j)), "props overlap");
            }
        }
    }
    let mut ord: Vec<usize> = (0..d.placed.len()).collect();
    ord.sort_by_key(|&i| (d.placed[i].on != "ground", d.placed[i].z));
    let nf = frames.max(1);
    let (mut shots, mut depth0, mut lights0) = (vec![], vec![], vec![]);
    for f in 0..nf {
        let mut rows = rows_grid(&ctx.base, ctx.wp, ctx.hp);
        let mut depth = sc.depth.clone();
        for &(dx, dy, dw, dh) in &dais_v {
            dais(&mut rows, dx, dy, dw, dh);
        }
        let mut lights = vec![];
        for &i in &ord {
            let e = &d.placed[i];
            let img = &e.imgs[f % e.imgs.len()];
            blit(&mut rows, Some(&mut depth), img, e.xy.0, e.xy.1, e.z, e.on != "ground");
            for (k, &(lx, ly, rr, c, fl)) in e.light.iter().enumerate() {
                let ph = 2.0 * PI * (f as f64 / nf as f64 + r(&[seed, 31, lx, ly, k as i64]));
                lights.push(Light { x: lx, y: ly, r: 1.max((rr as f64 * (1.0 + fl * ph.sin())) as i64), col: c });
            }
        }
        let mut flat: Vec<Rgb> = rows.px.iter().map(|p| [p[0], p[1], p[2]]).collect();
        post(&mut flat, ctx.wp, ctx.hp, ctx.amb, ctx.mood.as_deref(), ctx.weather.as_deref(), &lights, ctx.seed, ctx.t);
        shots.push(rows_grid(&flat, ctx.wp, ctx.hp));
        if f == 0 {
            depth0 = depth;
            lights0 = lights;
        }
    }
    let scene = Scene { place: sc.place, tiles: sc.tiles.clone(), image: shots[0].clone(), walkable: d.walk.clone(), slots: sc.slots.clone(),
        depth: depth0, lights: lights0, used, ignored, ctx: sc.ctx.clone() };
    Dressed { scene, frames: shots, placed: d.placed }
}

/// The room behind a placed building's door (env.interior): (room scene, its door tile, where that door leads back:
/// (outdoor place, outdoor seed, outdoor entry tile)). Same door -> same room (seed from the outdoor seed + the tile).
pub fn interior(dressed: &Dressed, entry: &Placed, w: i64, h: i64) -> (Scene, Cell, (&'static str, i64, Cell)) {
    let ctx = &dressed.scene.ctx;
    let kind = entry.prop.split_once(':').map(|x| x.1).unwrap_or("");
    let s = entry.data["interior"]["seed"].as_i64().unwrap();
    let mut tags = vec![format!("place:{}", interior_of(kind))];
    if let Some(t) = &ctx.time {
        tags.push(format!("time:{t}"));
    }
    let sc = scene(&tags, w, h, s, 0, (0, 0));
    let door = sc.slots.iter().find(|d| d.name == "door").map(|d| (d.x, d.y)).expect("an interior has a door");
    (sc, door, (ctx.place, ctx.seed, pair(&entry.data["entry"])))
}

/// Parity text of a dressed scene: placed entries, walkable, lights, report (twin: parity_env.dress_meta).
pub fn dress_meta(d: &Dressed) -> String {
    let c3 = |c: &Option<Rgb>| c.map(|c| format!("{}.{}.{}", c[0], c[1], c[2])).unwrap_or("-".into());
    let mut s = d.placed.iter().map(|e| format!("{}/{}/{},{}/{},{}/{}/{},{}/{}/{}/{}/{}/{}/{}/{}", e.prop, e.tags.join(" "), e.tile.0, e.tile.1,
        e.footprint.0, e.footprint.1, e.on, e.anchor.0, e.anchor.1, e.z, e.traits.join(" "), e.facing, e.block as i32,
        e.slot.as_deref().unwrap_or("-"), e.light.iter().map(|l| format!("{},{},{},{}", l.0, l.1, l.2, c3(&l.3))).collect::<Vec<_>>().join(" "),
        if e.prop.starts_with("building:") { format!("{},{}", e.data["interior"]["seed"], e.data["interior"]["place"].as_str().unwrap_or("")) } else { String::new() }))
        .collect::<Vec<_>>().join(";");
    s += "|";
    s += &d.scene.walkable.iter().flatten().map(|&b| if b { '1' } else { '0' }).collect::<String>();
    s += "|";
    s += &d.scene.lights.iter().map(|l| format!("{},{},{},{}", l.x, l.y, l.r, c3(&l.col))).collect::<Vec<_>>().join(";");
    s += &format!("|{}/{}", d.scene.used.join(","), d.scene.ignored.join(","));
    s
}
fn text_grid(s: String) -> Grid {
    let mut b = s.into_bytes();
    while b.len() % 4 != 0 {
        b.push(0);
    }
    Grid { w: b.len() / 4, h: 1, px: b.chunks(4).map(|c| [c[0], c[1], c[2], c[3]]).collect() }
}
fn dress_job(j: &Value, sc: &Scene) -> Dressed {
    let props: Option<Vec<String>> = j["props"].as_array().map(|a| a.iter().map(|x| x.as_str().unwrap().to_string()).collect());
    let dens = match &j["density"] { Value::String(s) => Some(match s.as_str() { "low" => 0.025, "high" => 0.12, _ => 0.06 }), v => v.as_f64() };
    dress(sc, props.as_deref(), dens, j["dseed"].as_i64(), j["frames"].as_u64().unwrap_or(1) as usize, j["auto"].as_bool())
}
