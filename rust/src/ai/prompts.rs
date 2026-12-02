//! Every text the app sends a model as instructions, sealed like the GM rules (docs/features/sealed-prompts.md).
//! prompts.blob = JSON {id: text} sealed with the ship key by `python python/make_promptpack.py` from
//! python/rpgtui/prompts/<area>/<name>.md, compiled in with include_bytes! (build.rs stops with a clear message
//! when it is missing). The data JSON files hold "@prompt:<id>" where a prompt was; loaders call resolve_tree().
//! Twin: python/rpgtui/ai/prompts.py.
use crate::pack::securepack;
use serde_json::Value;
use std::collections::HashMap;
use std::sync::OnceLock;

const BLOB: &[u8] = include_bytes!("../prompts.blob");
pub const REF: &str = "@prompt:";

fn all() -> &'static HashMap<String, String> {
    static M: OnceLock<HashMap<String, String>> = OnceLock::new();
    M.get_or_init(|| {
        #[cfg(test)] // dev only: test edited prompts before the lead reseals the blob (LOREBOUND_PROMPTS_DIR = the .md folder)
        if let Some(m) = std::env::var_os("LOREBOUND_PROMPTS_DIR").map(|d| folder(std::path::Path::new(&d))) {
            return m;
        }
        securepack::open(BLOB, &securepack::ship_key())
            .and_then(|b| serde_json::from_slice(&b).ok())
            .expect("prompts.blob failed to open: rebuild it with python python/make_promptpack.py")
    })
}

/// {id: text} of a plaintext prompt folder (one trailing LF stripped). Twin: python prompts.folder.
#[cfg(test)]
fn folder(root: &std::path::Path) -> HashMap<String, String> {
    fn walk(d: &std::path::Path, root: &std::path::Path, out: &mut HashMap<String, String>) {
        for e in std::fs::read_dir(d).into_iter().flatten().flatten() {
            let p = e.path();
            if p.is_dir() {
                walk(&p, root, out);
            } else if p.extension().is_some_and(|x| x == "md") {
                let id = p.strip_prefix(root).unwrap().with_extension("").to_string_lossy().replace('\\', "/");
                let t = std::fs::read_to_string(&p).unwrap_or_default();
                out.insert(id, t.strip_suffix('\n').unwrap_or(&t).to_string());
            }
        }
    }
    let mut out = HashMap::new();
    walk(root, root, &mut out);
    out
}

/// The prompt text for an id ("area/name"). Panics on an unknown id: a missing prompt is a build error.
pub fn get(id: &str) -> &'static str {
    all().get(id).map(String::as_str).unwrap_or_else(|| panic!("unknown prompt {id:?}: re-run make_promptpack.py"))
}

/// A "@prompt:<id>" string -> its text; anything else unchanged.
pub fn resolve(v: Value) -> Value {
    match v {
        Value::String(s) if s.starts_with(REF) => Value::String(get(&s[REF.len()..]).to_string()),
        v => v,
    }
}

/// resolve() on every string of a parsed JSON value (the loaders' entry point).
pub fn resolve_tree(v: Value) -> Value {
    match v {
        Value::Array(a) => Value::Array(a.into_iter().map(resolve_tree).collect()),
        Value::Object(o) => Value::Object(o.into_iter().map(|(k, x)| (k, resolve_tree(x))).collect()),
        v => resolve(v),
    }
}

/// Python str.format for a stored template: {{ -> {, }} -> }, {name} -> value, one pass (values are never rescanned).
pub fn format(t: &str, vals: &[(&str, &str)]) -> String {
    let mut out = String::with_capacity(t.len());
    let mut rest = t;
    while let Some(i) = rest.find(['{', '}']) {
        out.push_str(&rest[..i]);
        let r = &rest[i..];
        if r.starts_with("{{") || r.starts_with("}}") {
            out.push_str(&r[..1]);
            rest = &r[2..];
        } else if let Some((k, v)) = r.strip_prefix('{').and_then(|s| s.find('}').map(|j| &s[..j]))
            .and_then(|name| vals.iter().find(|(k, _)| *k == name)) {
            out.push_str(v);
            rest = &r[k.len() + 2..];
        } else {
            out.push_str(&r[..1]);
            rest = &r[1..];
        }
    }
    out.push_str(rest);
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    const DATA: [(&str, &str); 8] = [
        ("crew", include_str!("../../../python/rpgtui/data/crew.json")),
        ("pipeline", include_str!("../../../python/rpgtui/data/pipeline.json")),
        ("app_turn", include_str!("../../../python/rpgtui/data/app_turn.json")),
        ("suggest", include_str!("../../../python/rpgtui/data/suggest_prompts.json")),
        ("eras", include_str!("../../../python/rpgtui/data/eras.json")),
        ("knows", include_str!("../../../python/rpgtui/data/knows.json")),
        ("difficulty", include_str!("../../../python/rpgtui/data/difficulty.json")),
        ("situation", include_str!("../../../python/rpgtui/data/situation.json")),
    ];

    fn refs(v: &Value, out: &mut Vec<String>) {
        match v {
            Value::String(s) if s.starts_with(REF) => out.push(s[REF.len()..].to_string()),
            Value::Array(a) => a.iter().for_each(|x| refs(x, out)),
            Value::Object(o) => o.values().for_each(|x| refs(x, out)),
            _ => {}
        }
    }

    #[test]
    fn prompts_every_reference_resolves() {
        let mut ids = Vec::new();
        for (name, src) in DATA {
            let v: Value = serde_json::from_str(src).expect(name);
            refs(&v, &mut ids);
            let r = resolve_tree(v);
            let mut left = Vec::new();
            refs(&r, &mut left);
            assert!(left.is_empty(), "{name}: {left:?}");
        }
        assert!(ids.len() >= 80, "{}", ids.len());
        for id in ["engine/wrapper-rust", "engine/commit-nudge", "leakguard/confidential", "tools/repeat",
                   "tools/read-limit", "tools/shrink", "tools/header", "memory/assets-head"] {
            assert!(!get(id).is_empty(), "{id}");
        }
        assert_eq!(resolve(Value::from("plain")), Value::from("plain"));
    }

    #[test]
    fn prompts_format_like_python() {
        assert_eq!(format("a {x} {{y}} {{{{z}}}} {nope} }", &[("x", "{x}")]), "a {x} {y} {{z}} {nope} }");
        let conf = get("leakguard/confidential");
        let w = format(get("engine/wrapper-rust"), &[("core", "C{O}RE"), ("fx_list", "fire/x"), ("confidential", conf)]);
        assert!(w.starts_with("You are the Game Master engine") && w.ends_with(conf), "{w}");
        assert!(w.contains("=== core rules ===\nC{O}RE\n") && w.contains("{{fx:affinity/name}}") && w.contains("effects: fire/x\n"));
    }
}
