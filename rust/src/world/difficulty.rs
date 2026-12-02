//! Consequence dial (docs/features/consequence-dial.md): Gentle / Fair / Brutal, picked in New Game only and stored as
//! CAMPAIGN.md `difficulty`. Scales risk, harm, foes and roll targets; never cuts rewards (the fairness floor rides in
//! every prompt). Table + prompt text: python/rpgtui/data/difficulty.json. Twin: python rpgtui/world/difficulty.py.
#![allow(dead_code)] // the orchestrator wires the callers (screens / engine / main)
use serde_json::{json, Value};
use std::path::Path;
use std::sync::OnceLock;

fn d() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| crate::ai::prompts::resolve_tree(serde_json::from_str(include_str!("../../../python/rpgtui/data/difficulty.json")).expect("difficulty.json")))
}

/// New Game order (serde_json maps are sorted, so the order lives here; the test checks the json has these).
pub const LEVELS: [&str; 3] = ["gentle", "fair", "brutal"];

fn row(level: &str) -> &'static Value {
    &d()["levels"][level_of(level)]
}

/// A CAMPAIGN.md value -> a level: first word, case-insensitive ("Brutal (locked)" -> brutal); unknown = fair.
pub fn level_of(value: &str) -> &'static str {
    let w = value.split_whitespace().next().unwrap_or("")
        .trim_matches(|c: char| "*_`.,;:()".contains(c)).to_lowercase();
    d()["levels"].as_object().and_then(|m| m.get_key_value(&w)).map(|(k, _)| k.as_str())
        .unwrap_or_else(|| d()["default"].as_str().unwrap_or("fair"))
}

/// The level's display label ("Gentle") / one-line blurb (the New Game row).
pub fn label(level: &str) -> &'static str {
    row(level)["label"].as_str().unwrap_or("")
}
pub fn blurb(level: &str) -> &'static str {
    row(level)["blurb"].as_str().unwrap_or("")
}

/// The campaign's level from CAMPAIGN.md `difficulty` (missing / unknown = fair).
pub fn read(camp: &Path) -> &'static str {
    let f = crate::core::validate::md_fields(&camp.join("CAMPAIGN.md"));
    level_of(crate::core::validate::map_get(&f, "difficulty").unwrap_or(""))
}

fn fill(s: &str, level: &str) -> String {
    let t = row(level);
    let n = |k: &str| t[k].as_i64().unwrap_or(0);
    s.replace("{level}", level_of(level)).replace("{label}", t["label"].as_str().unwrap_or(""))
        .replace("{risk}", t["risk"].as_str().unwrap_or("")).replace("{target}", &format!("{:+}", n("target")))
        .replace("{enemy}", &format!("{:+}", n("enemy"))).replace("{warn_turns}", &n("warn_turns").to_string())
}

/// The Director / Scene Writer / single-GM fragment: the level + the fairness floor.
pub fn prompt_lines(level: &str) -> String {
    d()["prompt"].as_array().map(|a| a.iter().map(|l| fill(l.as_str().unwrap_or(""), level)).collect::<Vec<_>>().join("\n"))
        .unwrap_or_default()
}

/// The New Game brief line (screens brief text) that tells the GM to write the field into CAMPAIGN.md.
pub fn brief_line(level: &str) -> String {
    fill(d()["brief"].as_str().unwrap_or(""), level)
}

/// An unopposed check's target T for this level (never below 2: 2d6 can always reach it).
pub fn adjust_target(target: i64, level: &str) -> i64 {
    (target + row(level)["target"].as_i64().unwrap_or(0)).max(2)
}

/// Shift the Director's checks in place before pipeline::roll_checks: unopposed T via adjust_target, opposed checks
/// via the foe's capability.
pub fn apply(plan: &mut Value, level: &str) {
    let e = row(level)["enemy"].as_i64().unwrap_or(0);
    let Some(checks) = plan.get_mut("checks").and_then(Value::as_array_mut) else { return };
    for c in checks {
        if c["opposed_by"].as_str().is_some_and(|s| !s.is_empty()) {
            c["opp_capability"] = json!(c["opp_capability"].as_i64().unwrap_or(0) + e);
        } else {
            let t = c["target"].as_i64().unwrap_or(10);
            c["target"] = json!(adjust_target(t, level));
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    const V: &str = include_str!("../../../python/rpgtui/data/difficulty_vectors.json");

    #[test]
    fn difficulty_vectors() {
        let v: Value = serde_json::from_str(V).unwrap();
        for c in v["level_of"].as_array().unwrap() {
            assert_eq!(level_of(c[0].as_str().unwrap_or("")), c[1].as_str().unwrap(), "{c}");
        }
        for c in v["adjust_target"].as_array().unwrap() {
            assert_eq!(adjust_target(c[0].as_i64().unwrap(), c[1].as_str().unwrap()), c[2].as_i64().unwrap(), "{c}");
        }
        for c in v["apply"].as_array().unwrap() {
            let mut p = c["plan"].clone();
            apply(&mut p, c["level"].as_str().unwrap());
            assert_eq!(p, c["want"], "{c}");
        }
        for (lv, want) in v["prompt_lines"].as_object().unwrap() {
            assert_eq!(prompt_lines(lv), want.as_str().unwrap(), "{lv}");
        }
        for (lv, want) in v["brief_line"].as_object().unwrap() {
            assert_eq!(brief_line(lv), want.as_str().unwrap(), "{lv}");
        }
        for lv in LEVELS { assert!(d()["levels"][lv].is_object() && prompt_lines(lv).contains("never cuts rewards"), "{lv}"); }
    }

    #[test]
    fn difficulty_read() {
        let d = std::env::temp_dir().join(format!("lb_diff_{}", std::process::id()));
        let _ = std::fs::create_dir_all(&d);
        let _ = std::fs::remove_file(d.join("CAMPAIGN.md"));
        assert_eq!(read(&d), "fair");
        std::fs::write(d.join("CAMPAIGN.md"), "| field | value |\n|---|---|\n| difficulty | Brutal |\n").unwrap();
        assert_eq!(read(&d), "brutal");
        let _ = std::fs::remove_dir_all(&d);
    }
}
