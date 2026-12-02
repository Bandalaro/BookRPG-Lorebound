//! Low-end phase D: Ollama management, the curated model picker, downloads, robustness (docs/features/low-end-phase-CDE.md
//! section D). Twin: python rpgtui/ai/ollamactl.py (vectors: data/models_vectors.json). Catalogue + constants:
//! python/rpgtui/data/models.json (`models`, `manage`); the memory budget + split tiers: data/tiers.json (phase C).
//! - a managed Ollama (marker ~/.rpgtui/ollama_managed.json {"dir", "models_dir"}) starts hidden with tuned env; a
//!   player's own Ollama is never env-tuned.
//! - picker rows: OSI only (non_osi never), quant stepped down to the budget, est (a calibrated hw.json model wins),
//!   `uncensored` only for mature-18.
//! - download: /api/pull hf.co/<repo>:<quant> -> direct GGUF (Range resume, sha256 = HF tree lfs.oid) + ollama create
//!   -> the library tag.
//! - robust(): every native chat: start a stopped local Ollama, retry once, then one model for every role + a notice.
use crate::ai::ollama::Piece;
use serde_json::{json, Value};
use std::collections::{BTreeMap, HashSet};
use std::path::{Path, PathBuf};
use std::sync::{Mutex, OnceLock};

const HF: &str = "https://huggingface.co";
pub const DEFAULT_ROOT: &str = "http://127.0.0.1:11434";
pub const LOCAL_URL: &str = "http://127.0.0.1:11434/v1";

pub fn cat() -> &'static Value {
    static C: OnceLock<Value> = OnceLock::new();
    C.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/models.json")).expect("models.json"))
}
fn mg() -> &'static Value {
    &cat()["manage"]
}
fn home() -> PathBuf {
    crate::core::config::user_home().unwrap_or_else(|| PathBuf::from(".")).join(".rpgtui")
}
fn f(v: &Value) -> f64 {
    v.as_f64().unwrap_or(0.0)
}
fn s(v: &Value) -> &str {
    v.as_str().unwrap_or("")
}

// ---------- picker ----------
/// hw.json (phase C), {} when not calibrated.
pub fn hw_json() -> Value {
    std::fs::read_to_string(home().join("hw.json")).ok().and_then(|t| serde_json::from_str(&t).ok()).unwrap_or(json!({}))
}

/// hw.json flattened: tier, ram_gb, vram_gb, gpu_vendor (+ model / est once calibrated). Twin: python machine.
pub fn machine(h: &Value) -> Value {
    let mut out = json!({"tier": "", "ram_gb": 0, "vram_gb": 0, "gpu_vendor": "none"});
    for src in [&h["hw"], h] {
        for (k, v) in src.as_object().into_iter().flatten() {
            if !(std::ptr::eq(src, h) && k == "hw") { out[k] = v.clone(); }
        }
    }
    out
}

pub use crate::core::hw::{budget, split_ok};

/// The largest quant no bigger than `start` that fits cap (twin of python hw._fit).
fn fit(m: &Value, start: &str, cap: f64) -> Option<String> {
    let qs = m["quants"].as_object()?;
    let top = qs.get(start).map_or(f64::INFINITY, f);
    let mut v: Vec<(&String, f64)> = qs.iter().map(|(q, g)| (q, f(g))).collect();
    v.sort_by(|a, b| b.1.total_cmp(&a.1).then(a.0.cmp(b.0)));
    v.into_iter().find(|(_, g)| *g <= top && *g <= cap).map(|(q, _)| q.clone())
}

/// The tier's quant (else start_quant), stepped down until it fits the budget; unknown RAM = no cap.
pub fn pick_quant(m: &Value, h: &Value) -> Option<String> {
    let t = s(&h["tier"]);
    let cap = if f(&h["ram_gb"]) > 0.0 { budget(h, t) } else { f64::INFINITY };
    fit(m, m["tiers"][t].as_str().unwrap_or(s(&mg()["start_quant"])), cap)
}

/// OSI only (non_osi is a separate list, never shown); uncensored only for mature-18.
pub fn visible<'a>(rating: &str, models: &'a [Value]) -> Vec<&'a Value> {
    let adult = rating.trim().eq_ignore_ascii_case("mature-18");
    models.iter().filter(|m| m["licence"]["osi"] == true && (adult || m["uncensored"] != true)).collect()
}

fn models() -> &'static [Value] {
    cat()["models"].as_array().map_or(&[], |v| v.as_slice())
}

fn names(m: &Value) -> Vec<String> {
    let mut v = vec![format!("lorebound/{}:", s(&m["id"])), format!("hf.co/{}:", s(&m["hf_repo"])).to_lowercase()];
    if let Some(t) = m["ollama_fallback"].as_str() { v.push(t.to_string()); }
    v
}

fn measured(m: &Value, h: &Value) -> Option<Value> {
    let model = s(&h["model"]).to_lowercase();
    let est = &h["est"];
    let hit = names(m).iter().any(|n| model == *n || (n.ends_with(':') && model.starts_with(n.as_str())));
    (!model.is_empty() && est["turn"].as_f64().is_some_and(|t| t != 0.0) && hit).then(|| json!([est["first"], est["turn"]]))
}

/// One picker row per visible model for this machine. Twin: python rows.
pub fn rows(rating: &str, h: &Value) -> Vec<Value> {
    let h = machine(h);
    let t = s(&h["tier"]).to_string();
    visible(rating, models()).into_iter().map(|m| {
        let q = pick_quant(m, &h);
        let fit = if q.is_none() { "too big" } else if t.is_empty() { "?" } else if m["tiers"].get(&t).is_some() { "fits" } else { "stretch" };
        let me = measured(m, &h);
        json!({"id": m["id"], "name": m["name"], "quant": q, "size_gb": q.as_ref().map_or(Value::Null, |q| m["quants"][q].clone()),
               "fit": fit, "est": me.clone().unwrap_or_else(|| m["est"][&t].clone()), "measured": me.is_some(),
               "spdx": m["licence"]["spdx"], "pros": m["pros"], "cons": m["cons"],
               "default": cat()["defaults"][&t] == m["id"]})
    }).collect()
}

/// The picker line for one row (twin of python modelpicker.label).
pub fn label(r: &Value) -> String {
    let g = |v: &Value| { let x = f(v); if x.fract() == 0.0 { format!("{x:.0}") } else { format!("{x}") } };
    let est = if r["est"].is_array() {
        format!("~{}s / {}s{}", g(&r["est"][0]), g(&r["est"][1]), if r["measured"] == true { " measured" } else { "" })
    } else { "no estimate".into() };
    let size = if r["quant"].is_string() { format!("{} {} GB", s(&r["quant"]), g(&r["size_gb"])) } else { "too big".into() };
    format!("{}{} · {size} · {est} · {} · {}", if r["default"] == true { "★ " } else { "" }, s(&r["name"]), s(&r["fit"]), s(&r["spdx"]))
}

/// The open campaign's content_rating (no campaign = standard).
pub fn rating_of(dir: Option<&Path>) -> String {
    dir.map(crate::core::validate::campaign_rating)
        .filter(|v| !v.is_empty()).unwrap_or_else(|| "standard".into())
}

fn model(mid: &str) -> Option<&'static Value> {
    models().iter().find(|m| m["id"] == mid)
}

pub fn local_name(m: &Value, q: &str) -> String {
    format!("lorebound/{}:{}", s(&m["id"]), q.to_lowercase())
}

// ---------- server ----------
/// ~/.rpgtui/ollama_managed.json, written by the installer: {"dir": install dir, "models_dir": path or ""}.
pub fn marker() -> Option<Value> {
    std::fs::read_to_string(home().join("ollama_managed.json")).ok().and_then(|t| serde_json::from_str::<Value>(&t).ok()).filter(Value::is_object)
}

fn which(exe: &str) -> Option<PathBuf> {
    std::env::split_paths(&std::env::var_os("PATH")?).map(|d| d.join(exe)).find(|p| p.is_file())
}

pub fn find_binary(mk: Option<&Value>) -> Option<PathBuf> {
    let mut c: Vec<PathBuf> = vec![];
    if let Some(d) = mk.and_then(|m| m["dir"].as_str()).filter(|d| !d.is_empty()) {
        c.extend([Path::new(d).join("ollama.exe"), Path::new(d).join("ollama")]);
    }
    c.extend(which(if cfg!(windows) { "ollama.exe" } else { "ollama" }));
    for p in mg()["paths"].as_array().into_iter().flatten() {
        let p = s(p).replace("%LOCALAPPDATA%", &std::env::var("LOCALAPPDATA").unwrap_or_default());
        c.push(PathBuf::from(p));
    }
    c.into_iter().find(|p| p.is_file())
}

/// The env a managed `ollama serve` gets (pure). base_models: an OLLAMA_MODELS already set (it stays). Twin: python server_env.
pub fn server_env(base_models: Option<&str>, tier: &str, mk: &Value, free: &BTreeMap<String, f64>, default_drive: &str) -> BTreeMap<String, String> {
    let mut env: BTreeMap<String, String> = mg()["env"].as_object().into_iter().flatten().map(|(k, v)| (k.clone(), s(v).to_string())).collect();
    env.insert("OLLAMA_MAX_LOADED_MODELS".into(), if split_ok(tier) { "2" } else { "1" }.into());
    if base_models.is_some_and(|m| !m.is_empty()) {
    } else if let Some(d) = mk["models_dir"].as_str().filter(|d| !d.is_empty()) {
        env.insert("OLLAMA_MODELS".into(), d.into());
    } else if !free.is_empty() && free.get(default_drive).copied().unwrap_or(0.0) < f(&mg()["low_disk_gb"]) {
        let best = free.iter().fold(None::<(&String, f64)>, |b, (d, g)| if b.is_none_or(|(_, bg)| *g > bg) { Some((d, *g)) } else { b });
        if let Some((d, _)) = best.filter(|(d, _)| *d != default_drive) {
            env.insert("OLLAMA_MODELS".into(), format!("{d}:\\Ollama\\models"));
        }
    }
    env
}

fn quick() -> reqwest::blocking::Client {
    reqwest::blocking::Client::builder().timeout(std::time::Duration::from_secs(2)).build().unwrap_or_default()
}

pub fn version(root: &str) -> Option<String> {
    let v: Value = quick().get(format!("{root}/api/version")).send().ok()?.json().ok()?;
    v["version"].as_str().map(String::from)
}

fn drives() -> BTreeMap<String, f64> {
    let mut out = BTreeMap::new();
    #[cfg(windows)]
    for d in "CDEFGHIJ".chars() {
        if let Some(g) = free_gb(Path::new(&format!("{d}:\\"))) { out.insert(d.to_string(), g); }
    }
    out
}

/// Free GB on the drive holding `p` (Windows GetDiskFreeSpaceExW; elsewhere unknown = None).
#[cfg(windows)]
pub fn free_gb(p: &Path) -> Option<f64> {
    use std::os::windows::ffi::OsStrExt;
    #[link(name = "kernel32")]
    extern "system" {
        fn GetDiskFreeSpaceExW(dir: *const u16, avail: *mut u64, total: *mut u64, free: *mut u64) -> i32;
    }
    let mut p = p.to_path_buf();
    while !p.exists() { p = p.parent()?.to_path_buf(); }
    let w: Vec<u16> = p.as_os_str().encode_wide().chain([0]).collect();
    let (mut a, mut t, mut fr) = (0u64, 0u64, 0u64);
    (unsafe { GetDiskFreeSpaceExW(w.as_ptr(), &mut a, &mut t, &mut fr) } != 0).then(|| a as f64 / 1e9)
}
#[cfg(not(windows))]
pub fn free_gb(_p: &Path) -> Option<f64> {
    None
}

#[cfg(windows)]
fn hidden(c: &mut std::process::Command) -> &mut std::process::Command {
    use std::os::windows::process::CommandExt;
    c.creation_flags(0x0800_0000) // CREATE_NO_WINDOW
}
#[cfg(not(windows))]
fn hidden(c: &mut std::process::Command) -> &mut std::process::Command {
    c
}

/// Make sure an Ollama answers at root -> running | started | not installed | no answer. Twin: python ensure.
pub fn ensure(root: &str) -> &'static str {
    if version(root).is_some() { return "running"; }
    let mk = marker();
    let Some(exe) = find_binary(mk.as_ref()) else { return "not installed" };
    let mut cmd = std::process::Command::new(exe);
    cmd.arg("serve").stdin(std::process::Stdio::null()).stdout(std::process::Stdio::null()).stderr(std::process::Stdio::null());
    if let Some(mut mk) = mk {
        let home_drive = crate::core::config::user_home().and_then(|h| h.to_string_lossy().chars().next()).map_or("C".into(), |c| c.to_ascii_uppercase().to_string());
        let env = server_env(std::env::var("OLLAMA_MODELS").ok().as_deref(), s(&machine(&hw_json())["tier"]), &mk, &drives(), &home_drive);
        if let Some(d) = env.get("OLLAMA_MODELS").filter(|_| mk["models_dir"].as_str().is_none_or(str::is_empty)) {
            mk["models_dir"] = json!(d);
            let _ = std::fs::write(home().join("ollama_managed.json"), mk.to_string());
        }
        cmd.envs(env);
    }
    if hidden(&mut cmd).spawn().is_err() { return "no answer"; }
    for _ in 0..30 {
        std::thread::sleep(std::time::Duration::from_millis(500));
        if version(root).is_some() { return "started"; }
    }
    "no answer"
}

// ---------- downloads ----------
/// The GGUF of one quant in an HF tree listing -> {path, size, sha256} (lfs.oid; the top-level oid is git's sha1).
pub fn hf_file(quant: &str, tree: &Value) -> Option<Value> {
    let want = format!("-{}.gguf", quant.to_lowercase());
    tree.as_array()?.iter().find(|x| {
        let p = s(&x["path"]).to_lowercase();
        p.ends_with(&want) && !p.contains("mmproj") && x["lfs"].is_object()
    }).map(|x| {
        let size = x["lfs"]["size"].as_u64().or(x["size"].as_u64()).unwrap_or(0);
        json!({"path": x["path"], "size": size, "sha256": x["lfs"]["oid"]})
    })
}

fn http() -> reqwest::blocking::Client {
    reqwest::blocking::Client::builder().user_agent("lorebound").connect_timeout(std::time::Duration::from_secs(20))
        .build().unwrap_or_default()
}

/// Resumable GET (Range on <dest>.part; reqwest follows the CDN redirect), sha256-checked, then renamed.
pub fn download(url: &str, dest: &Path, sha256: &str, size: u64, progress: &mut dyn FnMut(u64, u64)) -> Result<(), String> {
    use sha2::{Digest, Sha256};
    use std::io::{Read, Write};
    let part = dest.with_file_name(format!("{}.part", dest.file_name().unwrap_or_default().to_string_lossy()));
    let mut h = Sha256::new();
    let mut have = std::fs::metadata(&part).map_or(0, |m| m.len());
    if have > 0 {
        let mut r = std::fs::File::open(&part).map_err(|e| e.to_string())?;
        std::io::copy(&mut r, &mut h).map_err(|e| e.to_string())?;
    }
    let mut req = http().get(url);
    if have > 0 { req = req.header("range", format!("bytes={have}-")); }
    let mut resp = req.send().map_err(|e| format!("download: {e}"))?;
    if !resp.status().is_success() { return Err(format!("download: HTTP {}", resp.status())); }
    if have > 0 && resp.status().as_u16() != 206 { // the server ignored Range: start over
        (have, h) = (0, Sha256::new());
    }
    let total = if size > 0 { size } else { have + resp.content_length().unwrap_or(0) };
    let mut out = std::fs::OpenOptions::new().create(true).write(true).append(have > 0).truncate(have == 0).open(&part).map_err(|e| e.to_string())?;
    let mut buf = vec![0u8; 1 << 20];
    loop {
        let n = resp.read(&mut buf).map_err(|e| format!("download: {e}"))?;
        if n == 0 { break; }
        out.write_all(&buf[..n]).map_err(|e| e.to_string())?;
        h.update(&buf[..n]);
        have += n as u64;
        progress(have, total);
    }
    drop(out);
    if hex::encode(h.finalize()) != sha256.to_lowercase() {
        let _ = std::fs::remove_file(&part);
        return Err(format!("sha256 mismatch for {}", dest.display()));
    }
    std::fs::rename(&part, dest).map_err(|e| e.to_string())
}

/// FROM + only what Ollama cannot read from the GGUF: a family TEMPLATE when data has one, its stop strings.
pub fn modelfile(gguf: &str, m: &Value) -> String {
    let fam = s(&m["family"]);
    let mut out = vec![format!("FROM {gguf}")];
    if let Some(t) = mg()["templates"][fam].as_str().filter(|t| !t.is_empty()) {
        out.push(format!("TEMPLATE \"\"\"{t}\"\"\""));
    }
    out.extend(mg()["stop"][fam].as_array().into_iter().flatten().map(|x| format!("PARAMETER stop \"{}\"", s(x))));
    out.join("\n") + "\n"
}

/// The download attempts in order: [kind, ref].
pub fn plan(m: &Value, q: &str) -> Vec<(String, String)> {
    let mut v = vec![("pull".into(), format!("hf.co/{}:{q}", s(&m["hf_repo"]))), ("direct".into(), s(&m["hf_repo"]).to_string())];
    if let Some(t) = m["ollama_fallback"].as_str() { v.push(("pull".into(), t.into())); }
    v
}

pub fn pull(root: &str, r: &str, progress: &mut dyn FnMut(u64, u64)) -> Result<(), String> {
    use std::io::BufRead;
    let resp = http().post(format!("{root}/api/pull")).json(&json!({"model": r, "stream": true})).send().map_err(|e| e.to_string())?;
    if !resp.status().is_success() { return Err(format!("API {}", resp.status())); }
    for line in std::io::BufReader::new(resp).lines() {
        let line = line.map_err(|e| e.to_string())?;
        let v: Value = serde_json::from_str(&line).unwrap_or(json!({}));
        if let Some(e) = v["error"].as_str() { return Err(e.into()); }
        if let Some(t) = v["total"].as_u64() { progress(v["completed"].as_u64().unwrap_or(0), t); }
    }
    Ok(())
}

/// Where a direct GGUF lands before `ollama create` copies it in (then it is deleted).
pub fn gguf_dir() -> PathBuf {
    let base = std::env::var("OLLAMA_MODELS").ok().filter(|d| !d.is_empty())
        .or_else(|| marker().and_then(|m| m["models_dir"].as_str().filter(|d| !d.is_empty()).map(String::from)))
        .map(PathBuf::from).unwrap_or_else(|| crate::core::config::user_home().unwrap_or_default().join(".ollama").join("models"));
    base.join("lorebound-gguf")
}

/// Download one catalogue model (plan order) -> the Ollama name for Settings. Twin: python get_model.
pub fn get_model(mid: &str, q: &str, root: &str, progress: &mut dyn FnMut(u64, u64), log: &mut dyn FnMut(String)) -> Result<String, String> {
    let m = model(mid).ok_or("unknown model")?;
    let folder = gguf_dir();
    std::fs::create_dir_all(&folder).map_err(|e| e.to_string())?;
    let need = f(&m["quants"][q]) * 2.0 + f(&mg()["disk_spare_gb"]);
    if free_gb(&folder).is_some_and(|g| g < need) {
        return Err(format!("not enough free disk in {}: {need:.1} GB needed", folder.display()));
    }
    if matches!(ensure(root), "not installed" | "no answer") { return Err("Ollama is not running (install it or start it)".into()); }
    let mut errs = vec![];
    for (kind, r) in plan(m, q) {
        log(format!("{kind} {r}"));
        let res = if kind == "pull" { pull(root, &r, progress).map(|_| r.clone()) } else { direct(m, &r, q, &folder, root, progress) };
        match res {
            Ok(name) => return Ok(name),
            Err(e) => { errs.push(format!("{kind} {r}: {e}")); log(errs.last().cloned().unwrap_or_default()); }
        }
    }
    Err(errs.join("; "))
}

fn direct(m: &Value, repo: &str, q: &str, folder: &Path, root: &str, progress: &mut dyn FnMut(u64, u64)) -> Result<String, String> {
    let tree: Value = http().get(format!("{HF}/api/models/{repo}/tree/main")).send().and_then(|r| r.json()).map_err(|e| e.to_string())?;
    let fl = hf_file(q, &tree).ok_or(format!("no {q} GGUF in {repo}"))?;
    let path = s(&fl["path"]);
    let dest = folder.join(Path::new(path).file_name().unwrap_or_default());
    download(&format!("{HF}/{repo}/resolve/main/{path}"), &dest, s(&fl["sha256"]), fl["size"].as_u64().unwrap_or(0), progress)?;
    let mf = dest.with_extension("Modelfile");
    std::fs::write(&mf, modelfile(&dest.to_string_lossy().replace('\\', "/"), m)).map_err(|e| e.to_string())?;
    let name = local_name(m, q);
    let exe = find_binary(marker().as_ref()).unwrap_or_else(|| PathBuf::from("ollama"));
    let out = hidden(std::process::Command::new(exe).args(["create", &name, "-f"]).arg(&mf).env("OLLAMA_HOST", root))
        .output().map_err(|e| e.to_string())?;
    if !out.status.success() {
        let e = String::from_utf8_lossy(&out.stderr);
        return Err(format!("ollama create: {}", e.trim().chars().rev().take(300).collect::<Vec<_>>().into_iter().rev().collect::<String>()));
    }
    let _ = (std::fs::remove_file(&dest), std::fs::remove_file(&mf)); // Ollama keeps its own blob copy
    Ok(name)
}

// ---------- robustness (every native Ollama call) ----------
fn fallen() -> &'static Mutex<HashSet<String>> {
    static F: OnceLock<Mutex<HashSet<String>>> = OnceLock::new();
    F.get_or_init(Default::default)
}
fn notices() -> &'static Mutex<Vec<String>> {
    static N: OnceLock<Mutex<Vec<String>>> = OnceLock::new();
    N.get_or_init(Default::default)
}
fn last() -> &'static Mutex<BTreeMap<String, String>> {
    static L: OnceLock<Mutex<BTreeMap<String, String>>> = OnceLock::new();
    L.get_or_init(Default::default)
}

/// A crash / 5xx / reset / refused worth one retry (not a 4xx).
pub fn transient(msg: &str) -> bool {
    let m = msg.to_lowercase();
    mg()["transient"].as_array().into_iter().flatten().any(|t| m.contains(s(t)))
}

/// May a second model join the loaded ones (bytes)? Split tiers (G8+) only, and only when both fit the VRAM.
pub fn two_fit(tier: &str, vram_gb: f64, loaded: u64, new: u64) -> bool {
    split_ok(tier) && (loaded + new) as f64 <= vram_gb * (1u64 << 30) as f64
}

fn ps(root: &str) -> Vec<Value> {
    if cfg!(test) { return vec![]; }
    quick().get(format!("{root}/api/ps")).send().ok().and_then(|r| r.json::<Value>().ok())
        .and_then(|v| v["models"].as_array().cloned()).unwrap_or_default()
}

fn unload_others(root: &str, keep: &str) {
    for m in ps(root) {
        if m["name"] != keep && m["model"] != keep {
            let _ = http().post(format!("{root}/api/generate")).json(&json!({"model": m["name"], "keep_alive": 0}))
                .timeout(std::time::Duration::from_secs(10)).send();
        }
    }
}

/// A model switch on this root: unload the others first unless both fit (and the root did not fall back).
fn before(root: &str, model: &str) {
    let prev = last().lock().unwrap().insert(root.into(), model.into());
    if prev.is_some_and(|p| p != model) {
        let h = machine(&hw_json());
        let loaded: u64 = ps(root).iter().filter(|m| m["name"] != model && m["model"] != model).map(|m| m["size_vram"].as_u64().unwrap_or(0)).sum();
        if loaded > 0 && (fallen().lock().unwrap().contains(root) || !two_fit(s(&h["tier"]), f(&h["vram_gb"]), loaded, 0)) {
            unload_others(root, model);
        }
    }
}

fn local(root: &str) -> bool {
    reqwest::Url::parse(root).ok().and_then(|u| u.host_str().map(String::from)).is_some_and(|h| matches!(h.as_str(), "localhost" | "127.0.0.1" | "[::1]"))
}

/// Run `once` (one streamed chat) with the model-switch guard, a stopped local Ollama started, one retry on a
/// transient failure, then the single-model fallback (others unloaded, notice) and a last try. Text a failed try
/// already showed is dropped with Piece::Discard. Twin: python robust.
pub fn robust(root: &str, model: &str, mut once: impl FnMut(&mut dyn FnMut(Piece)) -> Result<(), String>, on: &mut dyn FnMut(Piece)) -> Result<(), String> {
    before(root, model);
    let mut attempt = 0;
    loop {
        let mut shown = false;
        let r = once(&mut |p: Piece| { shown |= matches!(p, Piece::Delta(_)); on(p) });
        match r {
            Ok(()) => return Ok(()),
            Err(e) if attempt == 2 || !transient(&e) => return Err(e),
            Err(_) => {
                if shown { on(Piece::Discard); }
                if attempt == 0 && local(root) { ensure(root); }
                if attempt == 1 {
                    fallen().lock().unwrap().insert(root.into());
                    unload_others(root, model);
                    notices().lock().unwrap().push(s(&mg()["notice_single"]).into());
                }
                if !cfg!(test) { std::thread::sleep(std::time::Duration::from_secs(1)); }
            }
        }
        attempt += 1;
    }
}

/// Player notices (a model fallback), drained by the engine at the end of a turn.
pub fn take_notices() -> Vec<String> {
    std::mem::take(&mut *notices().lock().unwrap())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn vectors() -> Value {
        let fix: Vec<(&str, Value)> = vec![
            ("T0_8", json!({"tier": "T0", "ram_gb": 8})), ("T1_16", json!({"tier": "T1", "ram_gb": 16})),
            ("T2_32", json!({"tier": "T2", "ram_gb": 32})), ("G4_16", json!({"tier": "G4", "ram_gb": 16, "vram_gb": 4, "gpu_vendor": "nvidia"})),
            ("G8_32", json!({"tier": "G8", "ram_gb": 32, "vram_gb": 8, "gpu_vendor": "nvidia"})),
            ("G24_64", json!({"tier": "G24", "ram_gb": 64, "vram_gb": 24, "gpu_vendor": "nvidia"})),
            ("G12_apple", json!({"tier": "G12", "ram_gb": 18, "vram_gb": 0, "gpu_vendor": "apple"})), ("unknown", json!({}))];
        let tree = json!([{"type": "file", "path": "x-Q2_K_L.gguf", "size": 9, "lfs": {"oid": "aa", "size": 9}},
            {"type": "file", "path": "x-Q2_K.gguf", "size": 8, "oid": "sha1", "lfs": {"oid": "bb", "size": 8}},
            {"type": "file", "path": "mmproj-x-Q4_K_M.gguf", "size": 1, "lfs": {"oid": "cc", "size": 1}},
            {"type": "file", "path": "README.md", "size": 3}]);
        let ms = models();
        let mut unc = ms[2].clone();
        (unc["id"], unc["uncensored"]) = (json!("unc"), json!(true));
        let mut nonosi = cat()["non_osi"][0].clone();
        nonosi["licence"] = json!({"osi": false});
        let fake = vec![ms[0].clone(), ms[1].clone(), unc, nonosi];
        let calib = json!({"tier": "G4", "ram_gb": 16, "vram_gb": 4, "hw": {"gpu_vendor": "nvidia"},
                           "model": "hf.co/unsloth/qwen3-4b-instruct-2507-gguf:q4_k_m", "est": {"first": 4.2, "turn": 16.5}});
        let mut quant = json!({});
        for (k, h) in &fix {
            let mut row = serde_json::Map::new();
            for m in ms { row.insert(s(&m["id"]).into(), json!(pick_quant(m, &machine(h)))); }
            quant[*k] = Value::Object(row);
        }
        let mut vis = json!({});
        for r in ["standard", "mature-18", "", "Mature-18 "] {
            vis[r] = json!(visible(r, &fake).iter().map(|m| m["id"].clone()).collect::<Vec<_>>());
        }
        let mut mf = json!({});
        for m in &ms[4..9] { mf[s(&m["id"])] = json!(modelfile("D:/m/x.gguf", m)); }
        let mut hf = json!({});
        for q in ["Q2_K", "Q2_K_L", "Q4_K_M", "q2_k"] { hf[q] = hf_file(q, &tree).unwrap_or(Value::Null); }
        let mut pl = json!({});
        for m in &ms[4..7] { pl[s(&m["id"])] = json!(plan(m, "Q4_K_M").into_iter().map(|(a, b)| json!([a, b])).collect::<Vec<_>>()); }
        let mut tr = json!({});
        for e in ["API 500: llama runner process has terminated: exit status 0xc0000409", "network error: connection reset",
                  "API 400: bad model", "API 404: model not found", "stream read error: eof", "API 503: busy",
                  "<urlopen error [WinError 10061] No connection could be made because the target machine actively refused it>"] {
            tr[e] = json!(transient(e));
        }
        let mut tf = json!({});
        for (t, v, lo, n) in [("G4", 4.0, 2.5, 3.1), ("G8", 8.0, 2.5, 3.1), ("G8", 8.0, 5.0, 4.0), ("G12", 12.0, 6.0, 5.0), ("T2", 0.0, 1.0, 1.0)] {
            let gib = |x: f64| (x * (1u64 << 30) as f64) as u64;
            let g = |x: f64| if x.fract() == 0.0 { format!("{x:.0}") } else { format!("{x}") };
            tf[format!("{t}/{}/{}/{}", g(v), g(lo), g(n))] = json!(two_fit(t, v, gib(lo), gib(n)));
        }
        let fr = |v: &[(&str, f64)]| v.iter().map(|(k, g)| (k.to_string(), *g)).collect::<BTreeMap<_, _>>();
        let env = json!({
            "g4_low_c": server_env(None, "G4", &json!({"dir": "D:\\Ollama"}), &fr(&[("C", 9.0), ("D", 186.7)]), "C"),
            "g8_own_models": server_env(Some("E:\\m"), "G8", &json!({}), &fr(&[("C", 9.0), ("D", 186.7)]), "C"),
            "marker_dir": server_env(None, "T1", &json!({"models_dir": "F:\\x"}), &fr(&[("C", 9.0)]), "C"),
            "roomy_c": server_env(None, "", &json!({}), &fr(&[("C", 200.0), ("D", 500.0)]), "C")});
        json!({"quant": quant, "visible": vis, "visible_count": visible("standard", ms).len(),
               "rows_calibrated": rows("standard", &calib)[4..7].to_vec(), "modelfile": mf, "hf_file": hf, "plan": pl,
               "transient": tr, "two_fit": tf, "env": env})
    }

    #[test]
    fn ollamactl_vectors() {
        let want: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/models_vectors.json")).unwrap();
        let got = vectors();
        for k in want.as_object().unwrap().keys() {
            assert_eq!(got[k], want[k], "vector {k} drifted from python");
        }
        assert_eq!(got.as_object().unwrap().len(), want.as_object().unwrap().len());
        assert!(label(&got["rows_calibrated"][1]).starts_with("★ Qwen3 4B Instruct 2507 · Q4_K_M 2.5 GB · ~4.2s / 16.5s measured"));
    }

    #[test]
    fn ollamactl_robust_retry_then_single_model() {
        let run = |root: &str, fails: usize| {
            let mut n = 0;
            let mut ev = vec![];
            let r = robust(root, "m", |on: &mut dyn FnMut(Piece)| {
                n += 1;
                on(Piece::Delta("x".into()));
                if n <= fails { return Err("API 500: llama runner process has terminated".into()); }
                on(Piece::Done(json!({})));
                Ok(())
            }, &mut |p| ev.push(match p { Piece::Delta(_) => "delta", Piece::Discard => "discard", Piece::Done(_) => "done", Piece::Call(..) => "call" }));
            (r, ev)
        };
        let (r, ev) = run("r1", 1);
        assert!(r.is_ok() && ev == ["delta", "discard", "delta", "done"] && take_notices().is_empty());
        let (r, ev) = run("r2", 2);
        assert!(r.is_ok() && ev.last() == Some(&"done") && fallen().lock().unwrap().contains("r2"));
        assert_eq!(take_notices(), vec![s(&mg()["notice_single"]).to_string()]);
        assert!(run("r3", 3).0.is_err());
        let _ = take_notices();
        let mut tries = 0;
        let r = robust("r4", "m", |_on: &mut dyn FnMut(Piece)| { tries += 1; Err("API 404: no such model".into()) }, &mut |_| {});
        assert!(r.is_err() && tries == 1, "a 4xx is not retried");
    }
}
