//! Low-end mode phase C (docs/features/low-end-phase-CDE.md §C): hardware detection, tier, model + profile pick,
//! first-run calibration through Ollama, live adaptation. Twin: python rpgtui/core/hw.py; constants:
//! python/rpgtui/data/tiers.json (shared); catalogue: data/models.json (read only). Vectors: data/tiers_vectors.json
//! (`python -m rpgtui.core.hw --regen`), checked by `hw::tests::vectors`.
//!
//! detect()                 RAM, cores, AVX2/AVX-512, GPU (nvidia-smi, else DXGI for any vendor), free disk
//! tier / recommend         hardware -> tier + ceiling profile + model/quant + hybrid/skill flags (`--hwcheck`)
//! predict / pick           §3.2 turn-time model -> the richest profile that fits the gate
//! adapt                    EWMA of PP/TG from a metrics turn line -> one profile step (hysteresis)
//! calibrate / run          §3.1 benchmark -> ~/.rpgtui/hw.json (+ apply: auto profile, animations lowered on CPU tiers)
//! live                     the engine's end-of-turn hook (auto profile only)
use crate::core::config::Config;
use serde_json::{json, Map, Value};
use std::path::{Path, PathBuf};
use std::sync::OnceLock;

pub fn t() -> &'static Value {
    static T: OnceLock<Value> = OnceLock::new();
    T.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/tiers.json")).expect("tiers.json"))
}

fn models() -> &'static Value {
    static M: OnceLock<Value> = OnceLock::new();
    M.get_or_init(|| serde_json::from_str(include_str!("../../../python/rpgtui/data/models.json")).expect("models.json"))
}

const CPU_TIERS: [&str; 4] = ["S", "T0", "T1", "T2"];
/// First word of the /calibrate report.
pub const TAG: &str = "[calibrate]";
/// Settings: the profile row (value, label). Twin: python CHOICES.
pub const CHOICES: [(&str, &str); 6] = [("auto", "Auto (calibrated, adapts live)"), ("none", "Off (today's prompts)"),
    ("cpu8", "cpu8: single call, tiny"), ("cpu16", "cpu16: single call, short"), ("g4", "g4: small crew"), ("g8", "g8: full crew")];
const GIB: f64 = 1073741824.0;

fn f(v: &Value) -> f64 {
    v.as_f64().unwrap_or(0.0)
}
fn s(v: &Value) -> &str {
    v.as_str().unwrap_or("")
}
/// python round(x, n): decimal rounding of the exact binary value (format! is exact, like CPython)
fn rnd(x: f64, n: i32) -> f64 {
    format!("{x:.0$}", n as usize).parse().unwrap_or(x)
}

// ---------------------------------------------------------------- detection
#[cfg(windows)]
fn mem() -> (f64, f64) {
    #[repr(C)]
    struct Ms { len: u32, load: u32, total: u64, avail: u64, rest: [u64; 5] }
    #[link(name = "kernel32")]
    extern "system" { fn GlobalMemoryStatusEx(m: *mut Ms) -> i32; }
    let mut m = Ms { len: std::mem::size_of::<Ms>() as u32, load: 0, total: 0, avail: 0, rest: [0; 5] };
    // SAFETY: a plain Win32 call on a struct we own, its size set as the API requires
    if unsafe { GlobalMemoryStatusEx(&mut m) } == 0 { return (0.0, 0.0); }
    (m.total as f64 / GIB, m.avail as f64 / GIB)
}

#[cfg(not(windows))]
fn mem() -> (f64, f64) {
    let txt = std::fs::read_to_string("/proc/meminfo").unwrap_or_default();
    let kb = |k: &str| txt.lines().find(|l| l.starts_with(k)).and_then(|l| l.split_whitespace().nth(1))
        .and_then(|x| x.parse::<f64>().ok()).unwrap_or(0.0) / 1048576.0;
    (kb("MemTotal:"), kb("MemAvailable:"))
}

/// Physical cores: GetLogicalProcessorInformation entries with Relationship == RelationProcessorCore (0).
#[cfg(windows)]
fn phys_cores() -> usize {
    #[repr(C)]
    #[derive(Clone, Copy)]
    struct Slpi { mask: usize, rel: u32, u: [u64; 2] }
    #[link(name = "kernel32")]
    extern "system" { fn GetLogicalProcessorInformation(b: *mut Slpi, len: *mut u32) -> i32; }
    let sz = std::mem::size_of::<Slpi>();
    let mut len = 0u32;
    // SAFETY: first call only asks the buffer size; the second fills a buffer of exactly that many bytes
    unsafe { GetLogicalProcessorInformation(std::ptr::null_mut(), &mut len) };
    let n = len as usize / sz;
    if n == 0 { return 0; }
    let mut buf = vec![Slpi { mask: 0, rel: 0, u: [0; 2] }; n];
    if unsafe { GetLogicalProcessorInformation(buf.as_mut_ptr(), &mut len) } == 0 { return 0; }
    buf[..(len as usize / sz).min(n)].iter().filter(|x| x.rel == 0).count()
}

#[cfg(not(windows))]
fn phys_cores() -> usize {
    0
}

fn sh(cmd: &str, args: &[&str]) -> String {
    let mut c = std::process::Command::new(cmd);
    c.args(args);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        c.creation_flags(0x0800_0000); // CREATE_NO_WINDOW
    }
    // ponytail: no timeout (nvidia-smi answers in ~0.2 s); a wait thread if a hung driver ever shows up
    c.output().map(|o| String::from_utf8_lossy(&o.stdout).into_owned()).unwrap_or_default()
}

/// (name, total GB, free GB) of the first NVIDIA GPU via nvidia-smi; None without it. Twin: python nvidia.
pub fn nvidia() -> Option<(String, f64, f64)> {
    let out = sh("nvidia-smi", &["--query-gpu=name,memory.total,memory.free", "--format=csv,noheader,nounits"]);
    let p: Vec<&str> = out.lines().next()?.split(',').map(str::trim).collect();
    if p.len() < 3 { return None; }
    Some((p[0].to_string(), p[1].parse::<f64>().ok()? / 1024.0, p[2].parse::<f64>().ok()? / 1024.0))
}

/// (vendor, name, dedicated VRAM GB) of the hardware adapter with the most dedicated memory, via DXGI
/// (CreateDXGIFactory1 -> EnumAdapters1 -> GetDesc1; hand-rolled COM, dxgi.dll loaded at run time).
#[cfg(windows)]
pub fn dxgi() -> Option<(String, String, f64)> {
    use std::ffi::c_void;
    #[repr(C)]
    struct Guid(u32, u16, u16, [u8; 8]);
    #[repr(C)]
    struct Desc1 { desc: [u16; 128], vendor: u32, device: u32, subsys: u32, rev: u32, ded_video: usize, ded_sys: usize,
                   shared: usize, luid: [u32; 2], flags: u32 }
    #[link(name = "kernel32")]
    extern "system" {
        fn LoadLibraryA(n: *const u8) -> *mut c_void;
        fn GetProcAddress(m: *mut c_void, n: *const u8) -> *mut c_void;
    }
    type Create = unsafe extern "system" fn(*const Guid, *mut *mut c_void) -> i32;
    type Enum1 = unsafe extern "system" fn(*mut c_void, u32, *mut *mut c_void) -> i32;
    type GetDesc1 = unsafe extern "system" fn(*mut c_void, *mut Desc1) -> i32;
    type Release = unsafe extern "system" fn(*mut c_void) -> u32;
    const IID_FACTORY1: Guid = Guid(0x770aae78, 0xf26f, 0x4dba, [0xa8, 0x29, 0x25, 0x3c, 0x83, 0xd1, 0xb3, 0x87]);
    /// vtable slot i of a COM object
    unsafe fn slot(o: *mut c_void, i: usize) -> usize {
        *(*(o as *const *const usize)).add(i)
    }
    // SAFETY: documented DXGI vtable layout (IDXGIFactory1::EnumAdapters1 = 12, IDXGIAdapter1::GetDesc1 = 10,
    // IUnknown::Release = 2); every object we get is released once; GetDesc1 fills a struct we own.
    unsafe {
        let lib = LoadLibraryA(b"dxgi.dll\0".as_ptr());
        if lib.is_null() { return None; }
        let p = GetProcAddress(lib, b"CreateDXGIFactory1\0".as_ptr());
        if p.is_null() { return None; }
        let create: Create = std::mem::transmute(p);
        let mut fac: *mut c_void = std::ptr::null_mut();
        if create(&IID_FACTORY1, &mut fac) < 0 || fac.is_null() { return None; }
        let mut best: Option<(u32, String, usize)> = None;
        for i in 0..16u32 {
            let mut a: *mut c_void = std::ptr::null_mut();
            let enum1: Enum1 = std::mem::transmute(slot(fac, 12));
            if enum1(fac, i, &mut a) < 0 || a.is_null() { break; }
            let mut d: Desc1 = std::mem::zeroed();
            let get: GetDesc1 = std::mem::transmute(slot(a, 10));
            // flags & 2 = DXGI_ADAPTER_FLAG_SOFTWARE; 0x1414 = Microsoft Basic Render Driver
            if get(a, &mut d) >= 0 && d.flags & 2 == 0 && d.vendor != 0x1414 && best.as_ref().is_none_or(|b| d.ded_video > b.2) {
                let n = d.desc.iter().position(|&c| c == 0).unwrap_or(128);
                best = Some((d.vendor, String::from_utf16_lossy(&d.desc[..n]).trim().to_string(), d.ded_video));
            }
            let rel: Release = std::mem::transmute(slot(a, 2));
            rel(a);
        }
        let rel: Release = std::mem::transmute(slot(fac, 2));
        rel(fac);
        let (v, name, mem) = best?;
        let vendor = match v { 0x10DE => "nvidia", 0x1002 | 0x1022 => "amd", 0x8086 => "intel", 0x106B => "apple", _ => "none" };
        Some((vendor.into(), name, mem as f64 / GIB))
    }
}

#[cfg(not(windows))]
pub fn dxgi() -> Option<(String, String, f64)> {
    None
}

pub fn models_dir() -> PathBuf {
    match std::env::var("OLLAMA_MODELS") {
        Ok(v) if !v.trim().is_empty() => PathBuf::from(v),
        _ => crate::core::config::user_home().unwrap_or_default().join(".ollama").join("models"),
    }
}

/// Free GB (decimal, like the catalogue) on the drive holding `p` (its nearest existing parent).
fn disk_free(p: &Path) -> f64 {
    let mut p = p.to_path_buf();
    while !p.exists() {
        match p.parent() { Some(q) => p = q.to_path_buf(), None => break }
    }
    #[cfg(windows)]
    {
        use std::os::windows::ffi::OsStrExt;
        #[link(name = "kernel32")]
        extern "system" { fn GetDiskFreeSpaceExW(p: *const u16, a: *mut u64, t: *mut u64, f: *mut u64) -> i32; }
        let w: Vec<u16> = p.as_os_str().encode_wide().chain([0]).collect();
        let (mut a, mut tot, mut fr) = (0u64, 0u64, 0u64);
        // SAFETY: a NUL-terminated wide path and three out-params we own
        if unsafe { GetDiskFreeSpaceExW(w.as_ptr(), &mut a, &mut tot, &mut fr) } == 0 { return 0.0; }
        a as f64 / 1e9
    }
    #[cfg(not(windows))]
    {
        // ponytail: off Windows the free-disk probe is skipped (0); statvfs needs libc
        let _ = p;
        0.0
    }
}

/// The machine (GB = GiB for RAM/VRAM, decimal GB for disk). Twin: python detect.
pub fn detect() -> Value {
    let (ram, free) = mem();
    let threads = std::thread::available_parallelism().map_or(1, |n| n.get());
    let cores = match phys_cores() { 0 if threads >= 4 => threads / 2, 0 => threads, c => c };
    let arch = std::env::consts::ARCH;
    #[cfg(target_arch = "x86_64")]
    let (avx2, avx512) = (std::arch::is_x86_feature_detected!("avx2"), std::arch::is_x86_feature_detected!("avx512f"));
    #[cfg(not(target_arch = "x86_64"))]
    let (avx2, avx512) = (false, false);
    let (mut vendor, mut name, mut vram, mut vfree) = ("none".to_string(), String::new(), 0.0, 0.0);
    if let Some((n, tot, fr)) = nvidia() {
        (vendor, name, vram, vfree) = ("nvidia".into(), n, tot, fr);
    } else if cfg!(target_os = "macos") {
        (vendor, name) = ("apple".into(), "Apple GPU".into());
    } else if let Some((v, n, gb)) = dxgi() {
        (vendor, name, vram) = (v, n, gb);
    }
    json!({"ram_gb": rnd(ram, 1), "ram_free_gb": rnd(free, 1), "cores": cores, "threads": threads, "arch": arch,
           "avx2": avx2, "avx512": avx512, "neon": arch == "aarch64", "gpu_vendor": vendor, "gpu_name": name,
           "vram_gb": rnd(vram, 1), "vram_free_gb": rnd(vfree, 1), "disk_free_gb": rnd(disk_free(&models_dir()), 1)})
}

// ---------------------------------------------------------------- tier + model
pub fn tier(h: &Value) -> String {
    let r = &t()["rules"];
    let ram = f(&h["ram_gb"]);
    if ram < f(&r["s_ram_gb"]) { return "S".into(); }
    let vram = if h["gpu_vendor"] == "apple" { ram * f(&r["apple_vram_frac"]) } else { f(&h["vram_gb"]) };
    if vram >= f(&r["gpu_min_vram_gb"]) {
        for g in r["gpu"].as_array().into_iter().flatten() {
            if vram >= f(&g[0]) - f(&r["vram_slack_gb"]) { return s(&g[1]).into(); }
        }
    }
    if h["arch"] == "x86_64" && !h["avx2"].as_bool().unwrap_or(false) { return s(&r["no_avx2"]).into(); }
    (if ram < f(&r["t1_ram_gb"]) { "T0" } else if ram < f(&r["t2_ram_gb"]) { "T1" } else { "T2" }).into()
}

pub fn profile_for(tier: &str) -> &'static str {
    s(&t()["tier_profile"][tier])
}

/// Director / Scene Writer on two different models: G8+ only (two models on a 4 GB card crashed llama-server).
pub fn split_ok(tier: &str) -> bool {
    t()["split_tiers"].as_array().is_some_and(|a| a.iter().any(|x| x == tier))
}

/// GB a model file may take: VRAM minus a reserve on GPU tiers, a RAM share on CPU tiers. Twin: python budget.
pub fn budget(h: &Value, tier: &str) -> f64 {
    let fit = &t()["fit"];
    let ram = f(&h["ram_gb"]);
    if tier.starts_with('G') {
        let v = if h["gpu_vendor"] == "apple" { ram * f(&t()["rules"]["apple_vram_frac"]) } else { f(&h["vram_gb"]) };
        return rnd(v - f(&fit["gpu_reserve_gb"]).max(v * f(&fit["gpu_reserve_frac"])), 2);
    }
    rnd((ram * f(&fit["cpu_frac"])).min(ram - f(&fit["cpu_reserve_gb"])).max(0.0), 2)
}

/// The largest quant of m no bigger than `start` (its tier quant) that fits cap_gb (a step down, never up).
fn fit_q(m: &Value, start: &str, cap: f64) -> Option<(String, f64)> {
    let qs = m["quants"].as_object()?;
    let top = qs.get(start).map_or(f64::INFINITY, f);
    let mut v: Vec<(&String, f64)> = qs.iter().map(|(k, x)| (k, f(x))).collect();
    v.sort_by(|a, b| b.1.total_cmp(&a.1).then(a.0.cmp(b.0)));
    v.into_iter().find(|(_, gb)| *gb <= top && *gb <= cap).map(|(q, gb)| (q.clone(), gb))
}

/// (model id, quant, GB): defaults[tier] at its tier quant, stepped down a quant until it fits, else the next smaller
/// model listed for this tier; ("", "", 0) when nothing fits (never swap). Twin: python pick_model.
pub fn pick_model(tier: &str, cap: f64) -> (String, String, f64) {
    let ms: Vec<&Value> = models()["models"].as_array().into_iter().flatten().collect();
    let did = s(&models()["defaults"][tier]);
    let d = ms.iter().copied().find(|m| m["id"] == did);
    let tq = |m: &Value| f(&m["quants"][s(&m["tiers"][tier])]);
    let mut rest: Vec<&Value> = ms.iter().copied().filter(|m| m["tiers"].get(tier).is_some() && (d.is_none() || m["id"] != did)).collect();
    rest.sort_by(|a, b| tq(b).total_cmp(&tq(a)).then(s(&a["id"]).cmp(s(&b["id"]))));
    for m in d.into_iter().chain(rest) {
        if let Some((q, gb)) = fit_q(m, s(&m["tiers"][tier]), cap) {
            return (s(&m["id"]).into(), q, gb);
        }
    }
    (String::new(), String::new(), 0.0)
}

/// The --hwcheck record, in the installer's key order (`app` = the app to preselect). Twin: python recommend.
pub fn recommend(h: &Value) -> Vec<(&'static str, Value)> {
    let tr = tier(h);
    let (mid, q, gb) = if tr == "S" { (String::new(), String::new(), 0.0) } else { pick_model(&tr, budget(h, &tr)) };
    let none = h["gpu_vendor"] == "none";
    let gpu = if none { "no GPU".to_string() } else { format!("{} {} GB", s(&h["gpu_name"]), f(&h["vram_gb"])) };
    let feat = if h["avx2"].as_bool() == Some(true) { " AVX2" } else if h["neon"].as_bool() == Some(true) { " NEON" } else { "" };
    let what = if mid.is_empty() { "an API model or the skill version".to_string() } else { format!("local {mid} {q} ({gb} GB)") };
    let inlist = |k: &str| t()[k].as_array().is_some_and(|a| a.iter().any(|x| x == tr.as_str())) as u8;
    let summary = format!("{} GB RAM, {} cores{feat}, {gpu}, {} GB free -> tier {tr}: {what}", f(&h["ram_gb"]), h["cores"], f(&h["disk_free_gb"]));
    vec![("ram_gb", h["ram_gb"].clone()), ("cores", h["cores"].clone()), ("threads", h["threads"].clone()),
         ("avx2", json!((h["avx2"] == true) as u8)), ("avx512", json!((h["avx512"] == true) as u8)),
         ("gpu_vendor", h["gpu_vendor"].clone()), ("gpu_name", h["gpu_name"].clone()), ("vram_gb", h["vram_gb"].clone()),
         ("disk_free_gb", h["disk_free_gb"].clone()), ("tier", json!(tr)), ("profile", json!(profile_for(&tr))),
         ("app", t()["app"].clone()), ("model", json!(mid)), ("quant", json!(q)), ("model_gb", json!(gb)),
         ("hybrid", json!(inlist("hybrid_tiers"))), ("skill", json!(inlist("skill_tiers"))), ("summary", json!(summary))]
}

fn rec_value(rec: &[(&str, Value)]) -> Value {
    Value::Object(rec.iter().map(|(k, v)| (k.to_string(), v.clone())).collect())
}

/// key=value lines (strings raw, numbers as JSON) — the installer parses them.
pub fn lines(rec: &[(&str, Value)]) -> String {
    rec.iter().map(|(k, v)| format!("{k}={}", v.as_str().map_or_else(|| v.to_string(), str::to_string))).collect::<Vec<_>>().join("\n")
}

/// The same record as one JSON object, keys in order (python json.dumps layout).
pub fn json_line(rec: &[(&str, Value)]) -> String {
    format!("{{{}}}", rec.iter().map(|(k, v)| format!("\"{k}\": {v}")).collect::<Vec<_>>().join(", "))
}

/// `rpg-tui --hwcheck [--json]`: print the record and return (the caller exits 0).
pub fn hwcheck(as_json: bool) {
    let rec = recommend(&detect());
    println!("{}", if as_json { json_line(&rec) } else { lines(&rec) });
}

// ---------------------------------------------------------------- turn-time model + pick + adapt
/// (T_first, T_turn) seconds for a ladder profile at prompt eval PP / generation TG tok/s (§3.2).
pub fn predict(p: &str, pp: f64, tg: f64) -> (f64, f64) {
    let (c, k) = (&t()["turn"], &t()["profiles"][p]);
    let new = f(&k["shared_delta"]) + f(&k["tail"]) * f(&k["calls_json"]);
    let waves = (f(&k["calls_json"]) / f(&c["parallel"])).ceil();
    let first = new / (pp * f(&c["pp_long_factor"])) + (waves * f(&c["g_json"]) + f(&k["g_plan"]) + f(&c["start"])) / tg + f(&c["overhead"]);
    (first, first + f(&k["g_scene"]) / tg)
}

fn ladder(ceil: &str) -> Vec<&'static str> {
    let lad: Vec<&'static str> = t()["ladder"].as_array().into_iter().flatten().map(s).collect();
    lad.iter().position(|p| *p == ceil).map_or(vec![], |i| lad[i..].to_vec())
}

fn ok(gate: &str, first: f64, turn: f64, tg: f64, frac: f64) -> bool {
    let c = &t()["turn"];
    if gate == "turn" { return turn <= f(&c["target_secs"]) * frac; }
    first <= f(&c["stream_first_secs"]) * frac && tg >= f(&c["stream_tg"])
}

/// The richest ladder profile at or under the tier's ceiling that fits: GPU tiers first try their crew profiles against
/// the full-turn target, then every tier the streaming gate down the whole ladder; else the floor, over=true.
pub fn pick(tier: &str, pp: f64, tg: f64) -> Value {
    let lad = ladder(profile_for(tier));
    if lad.is_empty() || pp <= 0.0 || tg <= 0.0 {
        return json!({"profile": profile_for(tier), "gate": "stream", "over": false, "first": 0.0, "turn": 0.0});
    }
    let mut tries: Vec<(&str, &str)> = if CPU_TIERS.contains(&tier) { vec![] } else { lad.iter().filter(|p| p.starts_with('g')).map(|p| ("turn", *p)).collect() };
    tries.extend(lad.iter().map(|p| ("stream", *p)));
    for (g, p) in tries {
        let (fi, tt) = predict(p, pp, tg);
        if ok(g, fi, tt, tg, 1.0) {
            return json!({"profile": p, "gate": g, "over": false, "first": rnd(fi, 2), "turn": rnd(tt, 2)});
        }
    }
    let p = lad[lad.len() - 1];
    let (fi, tt) = predict(p, pp, tg);
    json!({"profile": p, "gate": "stream", "over": true, "first": rnd(fi, 2), "turn": rnd(tt, 2)})
}

/// One turn line -> (new state, the profile to switch to). state: {pp, tg, over, under, gate}. Twin: python adapt.
pub fn adapt(state: &Value, rec: &Value, ceil: &str, cur: &str) -> (Value, Option<String>) {
    let a = &t()["adapt"];
    let calls: Vec<&Value> = rec["calls"].as_array().into_iter().flatten().collect();
    let pick_k = |k: &str, n: &str, min: f64| -> Vec<f64> {
        calls.iter().filter(|c| f(&c[n]) >= min && f(&c[k]) > 0.0).map(|c| f(&c[k])).collect()
    };
    let (pps, tgs) = (pick_k("pp", "prompt_n", f(&a["min_prompt_n"])), pick_k("tg", "eval_n", f(&a["min_eval_n"])));
    let mut st: Map<String, Value> = state.as_object().cloned().unwrap_or_default();
    for (k, xs) in [("pp", &pps), ("tg", &tgs)] {
        if !xs.is_empty() {
            let x = xs.iter().sum::<f64>() / xs.len() as f64;
            let old = st.get(k).map_or(0.0, f);
            st.insert(k.into(), json!(if old == 0.0 { x } else { f(&a["alpha"]) * x + (1.0 - f(&a["alpha"])) * old }));
        }
    }
    let lad = ladder(ceil);
    let (pp, tg) = (st.get("pp").map_or(0.0, f), st.get("tg").map_or(0.0, f));
    let Some(i) = lad.iter().position(|p| *p == cur) else { return (Value::Object(st), None) };
    if pp == 0.0 || tg == 0.0 || (pps.is_empty() && tgs.is_empty()) { return (Value::Object(st), None); }
    let (fi, tt) = predict(cur, pp, tg);
    let gate = st.get("gate").and_then(Value::as_str).filter(|g| !g.is_empty()).unwrap_or("stream").to_string();
    let (over, under) = (!ok(&gate, fi, tt, tg, 1.0), ok(&gate, fi, tt, tg, f(&a["up_frac"])));
    let bump = |k: &str, yes: bool, st: &Map<String, Value>| json!(if yes { st.get(k).and_then(Value::as_u64).unwrap_or(0) + 1 } else { 0 });
    let (o, u) = (bump("over", over, &st), bump("under", under, &st));
    st.insert("over".into(), o);
    st.insert("under".into(), u);
    let n = |k: &str, st: &Map<String, Value>| st.get(k).and_then(Value::as_u64).unwrap_or(0) as f64;
    if n("over", &st) >= f(&a["down_after"]) && i + 1 < lad.len() {
        st.insert("over".into(), json!(0));
        st.insert("under".into(), json!(0));
        return (Value::Object(st), Some(lad[i + 1].into()));
    }
    if n("under", &st) >= f(&a["up_after"]) && i > 0 {
        st.insert("over".into(), json!(0));
        st.insert("under".into(), json!(0));
        return (Value::Object(st), Some(lad[i - 1].into()));
    }
    (Value::Object(st), None)
}

// ---------------------------------------------------------------- hw.json + config
pub fn hw_path() -> PathBuf {
    crate::core::config::user_home().unwrap_or_else(|| PathBuf::from(".")).join(".rpgtui").join("hw.json")
}

pub fn load_at(p: &Path) -> Value {
    std::fs::read_to_string(p).ok().and_then(|t| serde_json::from_str(&t).ok()).unwrap_or_else(|| json!({}))
}

pub fn load() -> Value {
    load_at(&hw_path())
}

fn save_at(p: &Path, d: &Value) {
    if let Some(dir) = p.parent() { let _ = std::fs::create_dir_all(dir); }
    let _ = std::fs::write(p, serde_json::to_string_pretty(d).unwrap_or_default() + "\n");
}

fn machine(h: &Value) -> String {
    let host = std::env::var("COMPUTERNAME").or_else(|_| std::env::var("HOSTNAME")).unwrap_or_default();
    format!("{host}|{}|{}|{}", h["threads"], f(&h["ram_gb"]), s(&h["gpu_name"]))
}

/// The profile follows calibration + adaptation: local_profile_auto "on", or nothing chosen yet. Twin: python auto.
pub fn auto(cfg: &Config) -> bool {
    let v = cfg.local_profile_auto.trim().to_lowercase();
    v == "on" || (v.is_empty() && cfg.local_profile.trim().is_empty())
}

/// First run: an Ollama provider and no hw.json for this model.
pub fn needed(cfg: &Config) -> bool {
    crate::ai::ollama::detect(cfg).is_some() && load()["model"] != cfg.model.as_str()
}

/// Calibration result -> config: the auto profile, and on the FIRST detection the animation knobs lowered on CPU tiers
/// where the player left them at their defaults. Returns what changed. Twin: python apply.
pub fn apply(cfg: &mut Config, res: &Value, first: bool) -> Vec<String> {
    let mut out = vec![];
    let prof = s(&res["profile"]);
    if auto(cfg) && cfg.local_profile != prof {
        cfg.local_profile = prof.into();
        cfg.local_profile_auto = "on".into();
        out.push(format!("profile -> {}", if prof.is_empty() { "(none)" } else { prof }));
    }
    if first && CPU_TIERS.contains(&s(&res["tier"])) {
        for (k, v) in t()["low_anim"].as_object().into_iter().flatten() {
            let field = match k.as_str() { "pixels" => &mut cfg.pixels, "feedback_fx" => &mut cfg.feedback_fx, _ => continue };
            if matches!(field.as_str(), "" | "auto") && field.as_str() != s(v) {
                *field = s(v).into();
                out.push(format!("{k} -> {}", s(v)));
            }
        }
    }
    if !out.is_empty() && !cfg!(test) { let _ = cfg.save(); }
    out
}

// ---------------------------------------------------------------- calibration (§3.1)
const WORDS: &str = "the old road bends past a quiet mill where river light falls on stone and a tired guard counts the \
carts that roll toward the market under a grey sky while bells ring far away";

/// ~n tokens (one common word each); the nonce in the FIRST line defeats the KV cache.
pub fn filler(nonce: &str, n: usize) -> String {
    let w: Vec<&str> = WORDS.split_whitespace().collect();
    format!("Session {nonce}. Read this and answer OK.\n{}", (0..n).map(|i| w[i % w.len()]).collect::<Vec<_>>().join(" "))
}

fn nonce() -> String {
    use std::sync::atomic::{AtomicU64, Ordering};
    static N: AtomicU64 = AtomicU64::new(0);
    let ns = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |d| d.as_nanos() as u64);
    format!("{:012x}", (ns ^ (N.fetch_add(1, Ordering::Relaxed) << 40) ^ ((std::process::id() as u64) << 20)) & 0xffff_ffff_ffff)
}

fn post_http(cfg: &Config) -> impl FnMut(&str, &Value) -> Result<Value, String> + '_ {
    let http = reqwest::blocking::Client::builder().timeout(std::time::Duration::from_secs(600)).build();
    move |root: &str, body: &Value| {
        let http = http.as_ref().map_err(|e| e.to_string())?;
        let mut req = http.post(format!("{root}/api/chat")).json(body);
        if !cfg.openai_api_key.is_empty() { req = req.header("authorization", format!("Bearer {}", cfg.openai_api_key)); }
        let resp = req.send().map_err(|e| format!("network error: {e}"))?;
        if !resp.status().is_success() {
            return Err(format!("Ollama {}: {}", resp.status(), resp.text().unwrap_or_default().chars().take(300).collect::<String>()));
        }
        resp.json::<Value>().map_err(|e| e.to_string())
    }
}

/// §3.1 through Ollama (~15-25 s) -> hw.json at `path`. Err when no Ollama endpoint is configured. Twin: python
/// calibrate (post / ps / h are injectable for the tests).
pub fn calibrate_with(cfg: &mut Config, post: &mut dyn FnMut(&str, &Value) -> Result<Value, String>,
                      ps: &dyn Fn(&str, &str) -> Option<Value>, h: Value, path: &Path) -> Result<Value, String> {
    let r = crate::ai::ollama::detect(cfg).ok_or("calibration needs a local Ollama provider (Settings: OpenAI-compatible, port 11434)")?;
    let tr = tier(&h);
    let ceil = profile_for(&tr);
    let lp = &crate::ai::lowend::d()["profiles"][ceil];
    let c = &t()["calibrate"];
    let ctx = if cfg.ollama_num_ctx > 0 { cfg.ollama_num_ctx as u64 } else { lp["num_ctx"].as_u64().or_else(|| crate::ai::ollama::o()["num_ctx"].as_u64()).unwrap_or(8192) };
    let mut opts = json!({"num_ctx": ctx, "temperature": 0});
    if lp["num_thread"] == "physical" { opts["num_thread"] = h["cores"].clone(); }
    let keep = lp.get("keep_alive").cloned().unwrap_or(json!("30m"));
    let model = cfg.model.clone();
    let mut call = |text: &str, n: u64| -> Result<Value, String> {
        let mut o = opts.clone();
        o["num_predict"] = json!(n);
        post(&r, &json!({"model": model, "stream": false, "think": false, "keep_alive": keep,
                         "messages": [{"role": "user", "content": text}], "options": o}))
    };
    let t0 = std::time::Instant::now();
    let load_s = f(&call("Say OK.", 1)?["load_duration"]) / 1e9;
    let p = ps(&r, &model).unwrap_or(Value::Null);
    let gpu = if f(&p["size"]) > 0.0 { json!(rnd(f(&p["size_vram"]) / f(&p["size"]), 2)) } else { Value::Null };
    let mut prompt = filler(&nonce(), c["n_short"].as_u64().unwrap_or(256) as usize);
    let mut d = call(&prompt, 1)?;
    if f(&crate::ai::lowend::call_record("pp", &d)["pp"]) > f(&c["long_if_pp"]) {
        prompt = filler(&nonce(), c["n_long"].as_u64().unwrap_or(2048) as usize);
        d = call(&prompt, 1)?;
    }
    let m = crate::ai::lowend::call_record("pp", &d);
    let suffix: Vec<&str> = WORDS.split_whitespace().take(c["suffix"].as_u64().unwrap_or(50) as usize).collect();
    let d2 = call(&format!("{prompt}\n{}", suffix.join(" ")), 1)?;
    let cache_ok = f(&d2["prompt_eval_duration"]) <= f(&c["cache_frac"]) * f(&d["prompt_eval_duration"]);
    let g = crate::ai::lowend::call_record("tg", &call("Write a long, vivid story about a lighthouse keeper and a storm.", c["gen"].as_u64().unwrap_or(128))?);
    let ram_free = mem().1;
    let nv = nvidia();
    let pk = pick(&tr, f(&m["pp"]), f(&g["tg"]));
    let gpu_on = f(&gpu) > 0.0;
    let head = match &nv { Some(n) if gpu_on => n.2, _ => ram_free };
    let tg = f(&g["tg"]);
    let mut res = json!({"machine": machine(&h), "model": model, "ctx": ctx, "load_s": rnd(load_s, 2), "gpu": gpu,
        "pp": m["pp"], "pp_n": m["prompt_n"], "tg": g["tg"], "tg_n": g["eval_n"], "cache_ok": cache_ok,
        "ram_gb": h["ram_gb"], "ram_free_gb": rnd(ram_free, 1), "vram_gb": h["vram_gb"],
        "vram_free_gb": nv.as_ref().map_or(Value::Null, |n| json!(rnd(n.2, 1))), "headroom_ok": head >= f(&c["headroom_gb"]),
        "tier": if tg > 0.0 && tg < f(&t()["rules"]["s_tg"]) { "S".to_string() } else { tr.clone() }, "ceiling": ceil,
        "profile": pk["profile"], "gate": pk["gate"], "over": pk["over"], "est": {"first": pk["first"], "turn": pk["turn"]},
        "secs": rnd(t0.elapsed().as_secs_f64(), 1), "ts": crate::core::metrics::local_iso(), "hw": h, "rec": rec_value(&recommend(&h)),
        "live": {"pp": m["pp"], "tg": g["tg"], "over": 0, "under": 0, "gate": pk["gate"]}});
    let first = !path.exists();
    save_at(path, &res);
    res["changed"] = json!(apply(cfg, &res, first));
    Ok(res)
}

pub fn report(res: &Value) -> String {
    let gpu = if res["gpu"].is_null() { "n/a".to_string() } else { format!("{:.0}% GPU", f(&res["gpu"]) * 100.0) };
    let over = if res["over"] == true { " (over the 30 s gate: streams faster than you read)" } else { "" };
    let ch: Vec<&str> = res["changed"].as_array().into_iter().flatten().map(s).collect();
    let ch = if ch.is_empty() { String::new() } else { format!("; {}", ch.join(", ")) };
    let prof = s(&res["profile"]);
    format!("{TAG} {}: load {} s · {gpu} · prompt {} tok/s ({} tok) · gen {} tok/s · cache {} · tier {} -> profile {}, est first {} s / turn {} s{over}{ch}",
            s(&res["model"]), res["load_s"], res["pp"], res["pp_n"], res["tg"], if res["cache_ok"] == true { "ok" } else { "MISS" },
            s(&res["tier"]), if prof.is_empty() { "(none)" } else { prof }, res["est"]["first"], res["est"]["turn"])
}

/// /calibrate (both apps): the report line, or why it could not run.
pub fn run(cfg: &mut Config) -> String {
    let c2 = cfg.clone();
    let mut post = post_http(&c2);
    match calibrate_with(cfg, &mut post, &crate::ai::ollama::ps, detect(), &hw_path()) {
        Ok(res) => report(&res),
        Err(e) => format!("{TAG} failed: {e}"),
    }
}

/// Title screen: calibrate once in the background when needed(); a failure stays silent and retries next launch.
pub fn first_run(cfg: &Config) {
    let mut cfg = cfg.clone();
    std::thread::spawn(move || { if needed(&cfg) { let _ = run(&mut cfg); } });
}

/// Engine end-of-turn hook: adapt the AUTO profile from this turn's Ollama calls (hw.json keeps the EWMA). Some(new
/// profile) when it stepped. Twin: python live.
pub fn live_at(cfg: &mut Config, rec: &Value, path: &Path) -> Option<String> {
    if rec["calls"].as_array().is_none_or(|a| a.is_empty()) || !auto(cfg) || cfg.local_profile.is_empty() { return None; }
    let mut d = load_at(path);
    if d["model"] != cfg.model.as_str() { return None; }
    let (st, new) = adapt(&d["live"], rec, s(&d["ceiling"]), &cfg.local_profile.clone());
    d["live"] = st;
    if let Some(p) = &new {
        d["profile"] = json!(p);
        cfg.local_profile = p.clone();
        cfg.local_profile_auto = "on".into();
        if !cfg!(test) { let _ = cfg.save(); }
    }
    save_at(path, &d);
    new
}

pub fn live(cfg: &mut Config, rec: &Value) -> Option<String> {
    if cfg!(test) { return None; } // engine tests never touch ~/.rpgtui/hw.json
    live_at(cfg, rec, &hw_path())
}

// ---------------------------------------------------------------- Settings
/// The profile row's value (auto | none | cpu8 | cpu16 | g4 | g8).
pub fn choice(cfg: &Config) -> String {
    if auto(cfg) { return "auto".into(); }
    let p = cfg.local_profile.trim().to_lowercase();
    if p.is_empty() { "none".into() } else { p }
}

/// Settings save: a named profile or none pins it (local_profile_auto off); auto takes the calibrated one.
pub fn set_choice(cfg: &mut Config, v: &str) {
    if v == "auto" {
        let d = load();
        cfg.local_profile_auto = "on".into();
        if d["model"] == cfg.model.as_str() { cfg.local_profile = s(&d["profile"]).into(); }
    } else {
        cfg.local_profile = if v == "none" { String::new() } else { v.into() };
        cfg.local_profile_auto = "off".into();
    }
}

/// What calibration found (tier, profile, model, speeds), or how to get it.
pub fn settings_line() -> String {
    let d = load();
    if d.get("model").is_none() { return "Local model profile  (not calibrated yet: /calibrate with an Ollama model)".into(); }
    let rm = s(&d["rec"]["model"]);
    format!("Local model profile  (tier {}, calibrated {}: {} / {} tok/s -> {}; suggested model {})", s(&d["tier"]), s(&d["model"]),
            d["pp"], d["tg"], if s(&d["profile"]).is_empty() { "none" } else { s(&d["profile"]) }, if rm.is_empty() { "-" } else { rm })
}

#[cfg(test)]
mod tests {
    use super::*;

    /// JSON equality with float tolerance (python round() vs serde ints / last-bit float noise).
    fn same(a: &Value, b: &Value) -> bool {
        match (a, b) {
            (Value::Number(x), Value::Number(y)) => (x.as_f64().unwrap() - y.as_f64().unwrap()).abs() < 1e-9,
            (Value::Array(x), Value::Array(y)) => x.len() == y.len() && x.iter().zip(y).all(|(p, q)| same(p, q)),
            (Value::Object(x), Value::Object(y)) => x.len() == y.len() && x.iter().all(|(k, p)| y.get(k).is_some_and(|q| same(p, q))),
            _ => a == b,
        }
    }

    #[test]
    fn vectors() {
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/tiers_vectors.json")).unwrap();
        let (c, w) = (&v["cases"], &v["want"]);
        for (h, want) in c["hw"].as_array().unwrap().iter().zip(w["hw"].as_array().unwrap()) {
            let tr = tier(h);
            let got = json!({"tier": tr, "rec": rec_value(&recommend(h)), "budget": budget(h, &tr), "split": split_ok(&tr)});
            assert!(same(&got, want), "hw {h}\n got {got}\nwant {want}");
        }
        for (a, want) in c["pick"].as_array().unwrap().iter().zip(w["pick"].as_array().unwrap()) {
            let got = pick(s(&a[0]), f(&a[1]), f(&a[2]));
            assert!(same(&got, want), "pick {a}: got {got} want {want}");
        }
        for (a, want) in c["adapt"].as_array().unwrap().iter().zip(w["adapt"].as_array().unwrap()) {
            let (ceil, mut cur) = (s(&a[0]), s(&a[1]).to_string());
            let mut st = json!({"gate": a[2]});
            let mut seq = vec![];
            for calls in a[3].as_array().unwrap() {
                let (s2, new) = adapt(&st, &json!({"calls": calls}), ceil, &cur);
                st = s2;
                if let Some(n) = new { cur = n; }
                seq.push(cur.clone());
            }
            let got = json!({"seq": seq, "pp": rnd(f(&st["pp"]), 3), "tg": rnd(f(&st["tg"]), 3)});
            assert!(same(&got, want), "adapt {a}: got {got} want {want}");
        }
        let n = c["hw"].as_array().unwrap().len() + c["pick"].as_array().unwrap().len() + c["adapt"].as_array().unwrap().len();
        assert!(n >= 28, "{n}");
    }

    #[test]
    fn hwcheck_keys_and_detect() {
        let rec = recommend(&detect());
        let keys: Vec<&str> = rec.iter().map(|(k, _)| *k).collect();
        assert_eq!(keys, ["ram_gb", "cores", "threads", "avx2", "avx512", "gpu_vendor", "gpu_name", "vram_gb", "disk_free_gb",
                          "tier", "profile", "app", "model", "quant", "model_gb", "hybrid", "skill", "summary"]);
        let l = lines(&rec);
        assert_eq!(l.lines().count(), 18);
        assert!(l.lines().all(|x| x.contains('=')));
        let j: Value = serde_json::from_str(&json_line(&rec)).unwrap();
        assert!(j["avx2"] == 0 || j["avx2"] == 1, "{j}");
        assert!(f(&j["ram_gb"]) > 0.0 && j["cores"].as_u64().unwrap() >= 1, "{j}");
        if let Some((v, n, gb)) = dxgi() { // any hardware adapter found must have a name and a known vendor slot
            println!("dxgi: {v} {n} {gb:.2} GB");
            assert!(!n.is_empty() && gb >= 0.0);
        }
    }

    #[test]
    fn calibrate_fake_ollama() {
        let dir = std::env::temp_dir().join(format!("rpgtui-hw-{}", nonce()));
        let path = dir.join("hw.json");
        let mut cfg = Config { provider: "openai".into(), base_url: "http://localhost:11434/v1".into(), model: "qwen3:4b".into(), ..Config::default() };
        let mut seen: Vec<Value> = vec![];
        let mut post = |_r: &str, body: &Value| -> Result<Value, String> {
            seen.push(body.clone());
            let text = s(&body["messages"][0]["content"]).to_string();
            let n = f(&body["options"]["num_predict"]);
            let pn = text.split_whitespace().count() as f64;
            let cached = seen.len() == 4 && text.starts_with(s(&seen[2]["messages"][0]["content"]));
            Ok(json!({"load_duration": if seen.len() == 1 { 2_000_000_000u64 } else { 0 }, "prompt_eval_count": pn as u64,
                      "prompt_eval_duration": ((if cached { 50.0 } else { pn }) * 1e9 / 1500.0) as u64, "eval_count": n as u64,
                      "eval_duration": (n * 1e9 / 50.0) as u64}))
        };
        let v: Value = serde_json::from_str(include_str!("../../../python/rpgtui/data/tiers_vectors.json")).unwrap();
        let h = v["cases"]["hw"][0].clone();
        let res = calibrate_with(&mut cfg, &mut post, &|_, _| Some(json!({"size": 100, "size_vram": 100})), h, &path).unwrap();
        assert!(f(&res["pp"]) == 1500.0 && f(&res["tg"]) == 50.0 && res["cache_ok"] == true && f(&res["gpu"]) == 1.0, "{res}");
        assert!(f(&res["load_s"]) == 2.0 && res["tier"] == "G4" && res["profile"] == "g4" && cfg.local_profile == "g4", "{res}");
        assert!(load_at(&path)["model"] == "qwen3:4b" && choice(&cfg) == "auto" && report(&res).starts_with(TAG));
        let slow = json!({"calls": [{"prompt_n": 3000, "pp": 100, "eval_n": 300, "tg": 5}]});
        assert_eq!(live_at(&mut cfg, &slow, &path), None);
        assert_eq!(live_at(&mut cfg, &slow, &path).as_deref(), Some("cpu16"));
        assert!(cfg.local_profile == "cpu16" && load_at(&path)["profile"] == "cpu16");
        cfg.local_profile = "g8".into();
        cfg.local_profile_auto = "off".into();
        assert_eq!(choice(&cfg), "g8");
        assert_eq!(live_at(&mut cfg, &slow, &path), None); // pinned
        // first detection on a CPU tier lowers the animation knobs the player left at their defaults
        let mut c2 = Config { feedback_fx: "on".into(), ..Config::default() };
        assert_eq!(apply(&mut c2, &json!({"profile": "cpu8", "tier": "T1"}), true), ["profile -> cpu8", "pixels -> halfblock"]);
        let _ = std::fs::remove_dir_all(&dir);
    }
}
