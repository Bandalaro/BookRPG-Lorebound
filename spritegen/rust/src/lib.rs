//! Lorebound v2 sprite engine: Rust twin of spritegen/*.py (pixel-identical; parity harnesses in parity/).
pub mod character;
pub mod cloth;
pub mod effect;
pub mod env;
pub mod face;
pub mod hair;
pub mod lpc;
pub mod props;
pub mod util;
pub mod weapon;

use std::path::PathBuf;

/// The spritegen/ folder (anchors.json, face_anchors.json, cloth_legs.json): SPRITEGEN_DIR overrides.
pub fn here() -> PathBuf {
    if let Ok(p) = std::env::var("SPRITEGEN_DIR") {
        return PathBuf::from(p);
    }
    let exe = std::env::current_exe().ok().and_then(|p| p.parent().map(|d| d.to_path_buf())).unwrap_or_default();
    let cands = [exe.join("spritegen"), exe.clone(), PathBuf::from(concat!(env!("CARGO_MANIFEST_DIR"), "/.."))];
    cands.iter().find(|c| c.join("anchors.json").is_file()).cloned().unwrap_or_else(|| cands[2].clone())
}
