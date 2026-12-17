//! The Rust app's engine as a library. rust/Cargo.toml (rpg-tui) is binary-only, so a path dependency cannot reach it;
//! this crate compiles the SAME module files (rust/src/<group>/mod.rs) unchanged via #[path]. Nothing here is a copy
//! except the two crate-root items the modules call (crate::wrap_lines, crate::DRAW_MS), twins of rust/src/main.rs.
#![allow(dead_code, unused_imports, unused_variables, unused_mut, unused_assignments, clippy::all)]

#[path = "../../../rust/src/core/mod.rs"]
pub mod core;
#[path = "../../../rust/src/memory/mod.rs"]
pub mod memory;
#[path = "../../../rust/src/power/mod.rs"]
pub mod power;
#[path = "../../../rust/src/world/mod.rs"]
pub mod world;
#[path = "../../../rust/src/social/mod.rs"]
pub mod social;
#[path = "../../../rust/src/items/mod.rs"]
pub mod items;
#[path = "../../../rust/src/games/mod.rs"]
pub mod games;
#[path = "../../../rust/src/ui/mod.rs"]
pub mod ui;
#[path = "../../../rust/src/art/mod.rs"]
pub mod art;
#[path = "../../../rust/src/ai/mod.rs"]
pub mod ai;
#[path = "../../../rust/src/pack/mod.rs"]
pub mod pack;

/// rust/src/main.rs DRAW_MS (render-performance.md)
pub const DRAW_MS: u64 = 125;

/// rust/src/main.rs wrap_lines (hud.rs / hallart.rs call it as crate::wrap_lines)
pub fn wrap_lines(text: &str, width: usize) -> Vec<String> {
    let width = width.max(8);
    let mut out = Vec::new();
    for para in text.split('\n') {
        if para.is_empty() {
            out.push(String::new());
            continue;
        }
        let mut line = String::new();
        for word in para.split_whitespace() {
            if line.is_empty() {
                line = word.to_string();
            } else if line.chars().count() + 1 + word.chars().count() <= width {
                line.push(' ');
                line.push_str(word);
            } else {
                out.push(std::mem::take(&mut line));
                line = word.to_string();
            }
        }
        out.push(line);
    }
    out
}

// ---- GUI access to crate-private helpers (wrappers, not copies): the GUI is outside this crate.
/// validate::md_fields (pub(crate)): a .md file's `| field | value |` rows, as hud.rs reads them.
pub fn md_fields(path: &std::path::Path) -> Vec<(String, String)> { core::validate::md_fields(path) }
/// screens::world_name (pub(crate)): "dark_fantasy" -> "Dark Fantasy".
pub fn world_name(id: &str) -> String { ui::screens::world_name(id) }
/// legacy.json "dir" (legacy::d is pub(crate)): where New Game+ legends keep their world packs.
pub fn legacy_dir() -> String { pack::legacy::d()["dir"].as_str().unwrap_or(".legacy").to_string() }
/// title::load_background (pub(crate)): a world's own 384x192 background (the title's place when it ships none).
pub fn load_background(id: &str) -> art::pixel_scene::Background { ui::title::load_background(id) }
/// ftsindex::looks::fields_of (the looks module is pub(crate)): a markdown text's `| field | value |` rows.
pub fn fields_of(text: &str) -> Vec<(String, String)> { memory::ftsindex::looks::fields_of(text).into_iter().collect() }
/// charview::skilltree::node_state (the skilltree module is pub(crate)): owned | affordable | available | locked.
pub fn node_state(sh: &items::charsheet::Sheet, n: &items::charsheet::Node) -> &'static str { ui::charview::skilltree::node_state(sh, n) }
/// charview::skilltree::find_node: a requirement id (+ tier) -> its tree index.
pub fn find_node(tree: &[items::charsheet::Node], rid: &str, need: Option<i64>) -> Option<usize> { ui::charview::skilltree::find_node(tree, rid, need) }
/// ftsindex::DEFAULT_ALLOWED (pub(crate)): the knowledge classes /recall shows (the TUI's run_recall).
pub fn recall_allowed() -> &'static [&'static str] { memory::ftsindex::DEFAULT_ALLOWED }
/// boardgames.json skills.info (boardgames::d is pub(crate)): the board-reading skill (the TUI's game_view hint).
pub fn board_info_tag() -> String { games::boardgames::d()["skills"]["info"].as_str().unwrap_or("").to_string() }
