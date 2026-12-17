//! art: see ARCHITECTURE.md (repo root) for the group map.
pub mod artbin;
pub mod assetlib;
pub mod assetui;
pub mod engine; // v2 sprite engine (spritegen crate): generated characters
pub mod loaderart;
pub mod lpc;
pub mod lookui;
pub mod lpc_look;
pub mod lpc_words;
pub mod npckit;
pub mod pixel_scene;
pub mod pixelate;
pub mod pixelup;
pub mod roomkit;
pub mod shopui; // the MERCHANT screen (ui-merchant-skilltree-design.md 2.1)
pub mod sixel;
pub mod wordread;
#[cfg(test)]
mod conformance; // docs/ART-STANDARD.md check: tests only, never in the app
