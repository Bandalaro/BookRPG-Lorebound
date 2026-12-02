//! Decodes the embedded, encrypted GM rules pack into memory at startup (never touches disk).
//! Pack = {v:2, sections, stages, reduced}, built by `npm/tools/build-pack.mjs --app` via
//! `make_skillpack.py` — the same pack the Python app ships. Served by tools::Sandbox.
//! v2 cipher (securepack.rs): authenticated, keyed; a tampered blob fails the MAC and yields
//! an empty pack rather than garbage. Single self-contained exe: ship-key sealed, deliberately
//! not machine-bound (user decision 2026-11-11). Ceiling documented in securepack.rs.
use crate::pack::securepack;
use serde::Deserialize;
use std::collections::HashMap;

const BLOB: &[u8] = include_bytes!("../skillpack.blob");

#[derive(Deserialize, Default, Clone)]
pub struct Section {
    pub title: String,
    pub text: String,
}

#[derive(Deserialize, Default)]
pub struct Pack {
    #[serde(default)]
    pub sections: HashMap<String, Section>,
    #[serde(default)]
    pub stages: HashMap<String, Vec<String>>,
    #[serde(default)]
    pub reduced: HashMap<String, Vec<String>>,
}

pub fn load() -> Pack {
    securepack::open(BLOB, &securepack::ship_key())
        .and_then(|b| serde_json::from_slice(&b).ok())
        .unwrap_or_default() // tampered / wrong build — fail closed
}
