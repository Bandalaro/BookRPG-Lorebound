//! skillview.rs — skill -> cast animation (ui-merchant-skilltree-design.md section 3.3): the LPC row the hero acts
//! out and the fx clip over it. Twin of python/rpgtui/power/skillview.py; both read data/skillview.json and are
//! pinned by data/skillview_vectors.json.
use serde_json::{json, Value};
use std::sync::OnceLock;

pub(crate) fn d() -> &'static Value {
    static D: OnceLock<Value> = OnceLock::new();
    D.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/skillview.json")).expect("skillview.json"))
}

/// "form:blade" / "+swift" / "~stepped" -> "blade" / "swift" / "stepped"
pub fn words(atoms: &[String]) -> Vec<String> {
    atoms.iter().filter(|a| !a.trim().is_empty())
        .map(|a| a.rsplit(':').next().unwrap_or("").trim_matches(|c| c == '+' || c == '~' || c == ' ').to_lowercase()).collect()
}

/// {row, dir, frames, fx}: the first rule with a matching word; fx "" = no clip.
pub fn cast(atoms: &[String]) -> Value {
    let ws = words(atoms);
    let has = |w: &str| ws.iter().any(|x| x == w);
    for r in d()["rules"].as_array().unwrap() {
        if !r["any"].as_array().unwrap().iter().any(|w| has(w.as_str().unwrap_or(""))) { continue; }
        let mut row = r["row"].as_str().unwrap_or("").to_string();
        let mut fx = r["fx"].as_str().unwrap_or("").to_string();
        if let Some(s) = r["swift_row"].as_str() { if has("swift") { row = s.into(); } }
        for key in ["element_fx", "spell_fx"] {
            if r[key].as_bool() == Some(true) {
                if let Some(f) = ws.iter().find_map(|w| d()[key][w.as_str()].as_str()) { fx = f.into(); }
            }
        }
        return json!({"row": row, "dir": r["dir"], "frames": r["frames"], "fx": fx});
    }
    d()["mundane"].clone()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn skillview_vectors() {
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/skillview_vectors.json")).unwrap();
        for c in v.as_array().unwrap() {
            let atoms: Vec<String> = c["atoms"].as_array().unwrap().iter().map(|a| a.as_str().unwrap().to_string()).collect();
            assert_eq!(cast(&atoms), c["want"], "{atoms:?}");
        }
    }
}
