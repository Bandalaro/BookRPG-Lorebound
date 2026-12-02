//! core: see ARCHITECTURE.md (repo root) for the group map.
pub mod backstop; // + full-test: untagged deeds / study moves / body marks (the AI narrates, code records)
pub mod bedrock;
pub mod clock;
pub mod config;
pub mod engine;
pub mod hw;
pub mod metrics;
pub mod migrate; // + the engine_version 0.10 -> 0.11 save migration (migration-0-11.md)
pub mod pipeline;
pub mod records;
pub mod saves;
pub mod store;
pub mod tokens;
pub mod tools;
pub mod validate;
