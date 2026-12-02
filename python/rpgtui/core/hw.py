"""Low-end mode phase C (docs/features/low-end-phase-CDE.md §C): hardware detection, tier, model + profile pick,
first-run calibration through Ollama, live adaptation. Twin: rust/src/core/hw.rs; constants: data/tiers.json (shared);
catalogue: data/models.json (read only). Vectors: data/tiers_vectors.json.

detect()                 RAM, cores, AVX2/AVX-512, GPU (nvidia-smi, else the Rust helper's DXGI), free disk
tier(h) / recommend(h)   hardware -> tier + ceiling profile + model/quant + hybrid/skill flags (--hwcheck lines)
predict / pick           §3.2 turn-time model -> the richest profile that fits the gate
adapt(state, rec, ...)   EWMA of PP/TG from a metrics turn line -> one profile step (hysteresis)
calibrate(cfg)           §3.1 benchmark -> ~/.rpgtui/hw.json (+ apply: auto profile, animations lowered on CPU tiers)
live(cfg, rec)           the engine's end-of-turn hook (auto profile only)

`python -m rpgtui.core.hw` self-check · `--regen` rewrites the vectors · `--hwcheck [--json]` the installer lines.
"""
from __future__ import annotations

import json
import math
import os
import platform
import secrets
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

DATA = Path(__file__).parent.parent / "data"
T = json.loads((DATA / "tiers.json").read_text(encoding="utf-8"))
MODELS = json.loads((DATA / "models.json").read_text(encoding="utf-8"))
VECTORS = DATA / "tiers_vectors.json"
CPU_TIERS = ("S", "T0", "T1", "T2")
TAG = "[calibrate]"   # first word of the /calibrate report (the app reloads the profile when it sees it)


def _hw_path() -> Path:
    from .config import HOME
    return HOME / "hw.json"


# ---------------------------------------------------------------- detection
def _win_mem() -> tuple[float, float]:
    import ctypes

    class MS(ctypes.Structure):
        _fields_ = [("len", ctypes.c_ulong), ("load", ctypes.c_ulong)] + \
                   [(k, ctypes.c_ulonglong) for k in ("total", "avail", "tp", "ap", "tv", "av", "ax")]
    m = MS()
    m.len = ctypes.sizeof(MS)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.total / 2**30, m.avail / 2**30


def _win_cores() -> int:
    """Physical cores: GetLogicalProcessorInformation entries with Relationship == RelationProcessorCore (0)."""
    import ctypes
    k = ctypes.windll.kernel32
    n = ctypes.c_ulong(0)
    k.GetLogicalProcessorInformation(None, ctypes.byref(n))
    buf = ctypes.create_string_buffer(n.value)
    if not n.value or not k.GetLogicalProcessorInformation(buf, ctypes.byref(n)):
        return 0
    p = ctypes.sizeof(ctypes.c_void_p)
    size = p + 8 + 16 if p == 8 else 24
    return sum(1 for i in range(0, n.value, size) if int.from_bytes(buf.raw[i + p:i + p + 4], "little") == 0)


def _mem() -> tuple[float, float]:
    if os.name == "nt":
        return _win_mem()
    try:
        info = dict(line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines() if ":" in line)
        kb = lambda k: int(info[k].split()[0]) / 2**20  # noqa: E731
        return kb("MemTotal"), kb("MemAvailable")
    except Exception:  # noqa: BLE001
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30, 0.0


def _run(args: list[str], timeout: float = 8) -> str:
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except Exception:  # noqa: BLE001 - not installed / hung
        return ""


def nvidia() -> tuple[str, float, float] | None:
    """(name, total GB, free GB) of the first NVIDIA GPU via nvidia-smi; None without it."""
    out = _run(["nvidia-smi", "--query-gpu=name,memory.total,memory.free", "--format=csv,noheader,nounits"])
    try:
        name, tot, free = [x.strip() for x in out.strip().splitlines()[0].split(",")[:3]]
        return name, float(tot) / 1024, float(free) / 1024
    except Exception:  # noqa: BLE001
        return None


def helper() -> dict | None:
    """The Rust app's own probe (`rpg-tui.exe --hwcheck --json`: DXGI for any GPU vendor), when installed."""
    root = Path(__file__).resolve().parents[3]
    for exe in (os.environ.get("RPGTUI_EXE", ""), shutil.which("rpg-tui") or "",
                str(root / "rust" / "target" / "release" / "rpg-tui.exe")):
        if exe and Path(exe).is_file():
            try:
                return json.loads(_run([exe, "--hwcheck", "--json"], 20))
            except Exception:  # noqa: BLE001
                return None
    return None


def models_dir() -> Path:
    return Path(os.environ.get("OLLAMA_MODELS") or Path.home() / ".ollama" / "models")


def disk_free(p: Path) -> float:
    while not p.exists() and p.parent != p:
        p = p.parent
    try:
        return shutil.disk_usage(p).free / 1e9
    except OSError:
        return 0.0


def detect() -> dict:
    """The machine (GB = GiB for RAM/VRAM, decimal GB for disk like the catalogue)."""
    ram, free = _mem()
    threads = os.cpu_count() or 1
    cores = (_win_cores() if os.name == "nt" else 0) or max(1, threads // 2 if threads >= 4 else threads)
    m = platform.machine().lower()
    arch = "aarch64" if m in ("arm64", "aarch64") else "x86_64" if m in ("amd64", "x86_64") else m
    avx2 = avx512 = False
    if os.name == "nt" and arch == "x86_64":
        import ctypes
        f = ctypes.windll.kernel32.IsProcessorFeaturePresent
        avx2, avx512 = bool(f(40)), bool(f(41))   # PF_AVX2 / PF_AVX512F_INSTRUCTIONS_AVAILABLE
    elif arch == "x86_64":
        flags = Path("/proc/cpuinfo").read_text() if Path("/proc/cpuinfo").exists() else ""
        avx2, avx512 = " avx2" in flags, " avx512f" in flags
    vendor, name, vram, vfree = "none", "", 0.0, 0.0
    nv = nvidia()
    if nv:
        vendor, (name, vram, vfree) = "nvidia", nv
    elif sys.platform == "darwin":
        vendor, name = "apple", "Apple GPU"
    else:
        hp = helper()
        if hp and hp.get("gpu_vendor") not in (None, "", "none"):
            vendor, name, vram = hp["gpu_vendor"], hp.get("gpu_name", ""), float(hp.get("vram_gb") or 0)
    return {"ram_gb": round(ram, 1), "ram_free_gb": round(free, 1), "cores": cores, "threads": threads,
            "arch": arch, "avx2": avx2, "avx512": avx512, "neon": arch == "aarch64",
            "gpu_vendor": vendor, "gpu_name": name, "vram_gb": round(vram, 1), "vram_free_gb": round(vfree, 1),
            "disk_free_gb": round(disk_free(models_dir()), 1)}


# ---------------------------------------------------------------- tier + model
def tier(h: dict) -> str:
    r = T["rules"]
    ram = h["ram_gb"]
    if ram < r["s_ram_gb"]:
        return "S"
    vram = ram * r["apple_vram_frac"] if h["gpu_vendor"] == "apple" else h["vram_gb"]
    if vram >= r["gpu_min_vram_gb"]:
        for gb, t in r["gpu"]:
            if vram >= gb - r["vram_slack_gb"]:
                return t
    if h.get("arch") == "x86_64" and not h.get("avx2"):
        return r["no_avx2"]
    return "T0" if ram < r["t1_ram_gb"] else "T1" if ram < r["t2_ram_gb"] else "T2"


def profile_for(t: str) -> str:
    return T["tier_profile"].get(t, "")


def split_ok(t: str) -> bool:
    """Director / Scene Writer on two different models: G8+ only (two models on a 4 GB card crashed llama-server)."""
    return t in T["split_tiers"]


def budget(h: dict, t: str) -> float:
    """GB a model file may take: VRAM minus a reserve (KV cache + compute) on GPU tiers, a RAM share on CPU tiers."""
    f = T["fit"]
    if t.startswith("G"):
        v = h["ram_gb"] * T["rules"]["apple_vram_frac"] if h["gpu_vendor"] == "apple" else h["vram_gb"]
        return round(v - max(f["gpu_reserve_gb"], v * f["gpu_reserve_frac"]), 2)
    return round(max(0.0, min(h["ram_gb"] * f["cpu_frac"], h["ram_gb"] - f["cpu_reserve_gb"])), 2)


def _fit(m: dict, start: str, cap_gb: float):
    """The largest quant of m no bigger than `start` (its tier quant) that fits cap_gb (a step down, never up)."""
    top = m["quants"].get(start, math.inf)
    for q, gb in sorted(m["quants"].items(), key=lambda kv: (-kv[1], kv[0])):
        if gb <= top and gb <= cap_gb:
            return q, gb
    return None


def pick_model(t: str, cap_gb: float) -> tuple[str, str, float]:
    """(model id, quant, GB): defaults[tier] at its tier quant, stepped down a quant until it fits, else the next
    smaller model listed for this tier; ("", "", 0) when nothing fits (never swap)."""
    ms = {m["id"]: m for m in MODELS["models"]}
    d = ms.get(MODELS["defaults"].get(t, ""))
    order = ([d] if d else []) + sorted((m for m in MODELS["models"] if t in m["tiers"] and m is not d),
                                         key=lambda m: (-m["quants"].get(m["tiers"][t], 0), m["id"]))
    for m in order:
        r = _fit(m, m["tiers"].get(t, ""), cap_gb)
        if r:
            return m["id"], r[0], r[1]
    return "", "", 0.0


def recommend(h: dict) -> dict:
    """The --hwcheck record (keys fixed: the installer parses them; `app` = the app to preselect, not the caller)."""
    t = tier(h)
    mid, q, gb = pick_model(t, budget(h, t)) if t != "S" else ("", "", 0.0)
    gpu = f"{h['gpu_name']} {h['vram_gb']:g} GB" if h["gpu_vendor"] != "none" else "no GPU"
    feat = " AVX2" if h["avx2"] else " NEON" if h.get("neon") else ""
    what = f"local {mid} {q} ({gb:g} GB)" if mid else "an API model or the skill version"
    return {"ram_gb": h["ram_gb"], "cores": h["cores"], "threads": h["threads"], "avx2": int(h["avx2"]),
            "avx512": int(h["avx512"]), "gpu_vendor": h["gpu_vendor"], "gpu_name": h["gpu_name"],
            "vram_gb": h["vram_gb"], "disk_free_gb": h["disk_free_gb"], "tier": t, "profile": profile_for(t),
            "app": T["app"], "model": mid, "quant": q, "model_gb": gb,
            "hybrid": int(t in T["hybrid_tiers"]), "skill": int(t in T["skill_tiers"]),
            "summary": f"{h['ram_gb']:g} GB RAM, {h['cores']} cores{feat}, {gpu}, {h['disk_free_gb']:g} GB free"
                       f" -> tier {t}: {what}"}


def lines(rec: dict) -> str:
    return "\n".join(f"{k}={v}" for k, v in rec.items())


# ---------------------------------------------------------------- turn-time model + pick + adapt
def predict(p: str, pp: float, tg: float) -> tuple[float, float]:
    """(T_first, T_turn) seconds for a ladder profile at prompt eval PP / generation TG tok/s (§3.2)."""
    c, k = T["turn"], T["profiles"][p]
    new = k["shared_delta"] + k["tail"] * k["calls_json"]
    waves = math.ceil(k["calls_json"] / c["parallel"])
    first = new / (pp * c["pp_long_factor"]) + (waves * c["g_json"] + k["g_plan"] + c["start"]) / tg + c["overhead"]
    return first, first + k["g_scene"] / tg


def _ladder(ceil: str) -> list[str]:
    lad = T["ladder"]
    return lad[lad.index(ceil):] if ceil in lad else []


def _ok(gate: str, first: float, turn: float, tg: float, frac: float = 1.0) -> bool:
    c = T["turn"]
    if gate == "turn":
        return turn <= c["target_secs"] * frac
    return first <= c["stream_first_secs"] * frac and tg >= c["stream_tg"]


def pick(t: str, pp: float, tg: float) -> dict:
    """The richest ladder profile at or under the tier's ceiling that fits: GPU tiers first try their crew profiles
    (g8, g4: "small crew and up from G4") against the full-turn target, then every tier the streaming gate down the
    whole ladder; else the floor, over=True."""
    lad = _ladder(profile_for(t))
    if not lad or pp <= 0 or tg <= 0:
        return {"profile": profile_for(t), "gate": "stream", "over": False, "first": 0.0, "turn": 0.0}
    tries = ([] if t in CPU_TIERS else [("turn", p) for p in lad if p.startswith("g")]) + [("stream", p) for p in lad]
    for g, p in tries:
        f, tt = predict(p, pp, tg)
        if _ok(g, f, tt, tg):
            return {"profile": p, "gate": g, "over": False, "first": round(f, 2), "turn": round(tt, 2)}
    f, tt = predict(lad[-1], pp, tg)
    return {"profile": lad[-1], "gate": "stream", "over": True, "first": round(f, 2), "turn": round(tt, 2)}


def adapt(state: dict, rec: dict, ceil: str, cur: str) -> tuple[dict, str | None]:
    """One turn line -> (new state, the profile to switch to or None). state: {pp, tg, over, under, gate}."""
    a = T["adapt"]
    calls = rec.get("calls") or []
    pps = [c["pp"] for c in calls if c.get("prompt_n", 0) >= a["min_prompt_n"] and c.get("pp", 0) > 0]
    tgs = [c["tg"] for c in calls if c.get("eval_n", 0) >= a["min_eval_n"] and c.get("tg", 0) > 0]
    s = dict(state)
    for k, xs in (("pp", pps), ("tg", tgs)):
        if xs:
            x = sum(xs) / len(xs)
            s[k] = x if not s.get(k) else a["alpha"] * x + (1 - a["alpha"]) * s[k]
    lad = _ladder(ceil)
    if not s.get("pp") or not s.get("tg") or cur not in lad or not (pps or tgs):
        return s, None
    f, tt = predict(cur, s["pp"], s["tg"])
    g = s.get("gate") or "stream"
    over, under = not _ok(g, f, tt, s["tg"]), _ok(g, f, tt, s["tg"], a["up_frac"])
    s["over"] = s.get("over", 0) + 1 if over else 0
    s["under"] = s.get("under", 0) + 1 if under else 0
    i = lad.index(cur)
    if s["over"] >= a["down_after"] and i + 1 < len(lad):
        s["over"] = s["under"] = 0
        return s, lad[i + 1]
    if s["under"] >= a["up_after"] and i > 0:
        s["over"] = s["under"] = 0
        return s, lad[i - 1]
    return s, None


# ---------------------------------------------------------------- hw.json + config
def load() -> dict:
    try:
        return json.loads(_hw_path().read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - missing / broken = not calibrated
        return {}


def save(d: dict) -> None:
    p = _hw_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def machine(h: dict) -> str:
    return f"{os.environ.get('COMPUTERNAME') or platform.node()}|{h['threads']}|{h['ram_gb']:g}|{h['gpu_name']}"


def auto(cfg) -> bool:
    """The profile follows calibration + adaptation: local_profile_auto 'on', or nothing chosen yet."""
    v = str(getattr(cfg, "local_profile_auto", "") or "").strip().lower()
    return v == "on" or (v == "" and not str(cfg.local_profile or "").strip())


def needed(cfg) -> bool:
    """First run: an Ollama provider and no hw.json for this model."""
    from ..ai import ollama
    return bool(ollama.detect(cfg)) and load().get("model") != cfg.model


def apply(cfg, res: dict, first: bool) -> list[str]:
    """Calibration result -> config: the auto profile, and on the FIRST detection the animation knobs lowered on CPU
    tiers where the player left them at their defaults. Returns what changed (the report lists it)."""
    out = []
    if auto(cfg) and cfg.local_profile != res["profile"]:
        cfg.local_profile, cfg.local_profile_auto = res["profile"], "on"
        out.append(f"profile -> {res['profile'] or '(none)'}")
    if first and res["tier"] in CPU_TIERS:
        for k, v in T["low_anim"].items():
            if str(getattr(cfg, k, "") or "") in ("", "auto") and getattr(cfg, k) != v:
                setattr(cfg, k, v)
                out.append(f"{k} -> {v}")
    if out:
        cfg.save()
    return out


# ---------------------------------------------------------------- calibration (§3.1)
WORDS = ("the old road bends past a quiet mill where river light falls on stone and a tired guard counts the "
         "carts that roll toward the market under a grey sky while bells ring far away").split()


def filler(nonce: str, n: int) -> str:
    """~n tokens (one common word each); the nonce in the FIRST line defeats the KV cache."""
    return f"Session {nonce}. Read this and answer OK.\n" + " ".join(WORDS[i % len(WORDS)] for i in range(n))


def _post(r: str, body: dict) -> dict:
    req = urllib.request.Request(r + "/api/chat", json.dumps(body).encode("utf-8"),
                                 {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as resp:
        return json.loads(resp.read().decode("utf-8"))


def calibrate(cfg, post=_post, ps=None, h: dict | None = None) -> dict:
    """§3.1 through Ollama (~15-25 s) -> hw.json. Raises when no Ollama endpoint is configured."""
    from ..ai import lowend, ollama
    from ..ai.lowend import call_record
    r = ollama.detect(cfg)
    if not r:
        raise RuntimeError("calibration needs a local Ollama provider (Settings: OpenAI-compatible, port 11434)")
    h = h or detect()
    t = tier(h)
    ceil = profile_for(t)
    lp = lowend.D["profiles"].get(ceil) or {}
    opts = {"num_ctx": int(cfg.ollama_num_ctx or 0) or lp.get("num_ctx") or ollama.O["num_ctx"], "temperature": 0}
    if lp.get("num_thread") == "physical":
        opts["num_thread"] = h["cores"]
    c = T["calibrate"]

    def call(text: str, n: int) -> dict:
        return post(r, {"model": cfg.model, "stream": False, "think": False, "keep_alive": lp.get("keep_alive", "30m"),
                        "messages": [{"role": "user", "content": text}], "options": dict(opts, num_predict=n)})
    t0 = time.monotonic()
    load_s = (call("Say OK.", 1).get("load_duration") or 0) / 1e9
    p = (ps or ollama.ps)(r, cfg.model) or {}
    gpu = round(p["size_vram"] / p["size"], 2) if p.get("size") else None
    prompt = filler(secrets.token_hex(6), c["n_short"])
    d = call(prompt, 1)
    if call_record("pp", d)["pp"] > c["long_if_pp"]:
        prompt = filler(secrets.token_hex(6), c["n_long"])
        d = call(prompt, 1)
    m = call_record("pp", d)
    d2 = call(prompt + "\n" + " ".join(WORDS[:c["suffix"]]), 1)
    cache_ok = (d2.get("prompt_eval_duration") or 0) <= c["cache_frac"] * (d.get("prompt_eval_duration") or 0)
    g = call_record("tg", call("Write a long, vivid story about a lighthouse keeper and a storm.", c["gen"]))
    ram_free = _mem()[1]
    nv = nvidia()
    pk = pick(t, m["pp"], g["tg"])
    res = {"machine": machine(h), "model": cfg.model, "ctx": opts["num_ctx"], "load_s": round(load_s, 2), "gpu": gpu,
           "pp": m["pp"], "pp_n": m["prompt_n"], "tg": g["tg"], "tg_n": g["eval_n"], "cache_ok": cache_ok,
           "ram_gb": h["ram_gb"], "ram_free_gb": round(ram_free, 1), "vram_gb": h["vram_gb"],
           "vram_free_gb": round(nv[2], 1) if nv else None,
           "headroom_ok": (nv[2] if nv and gpu else ram_free) >= c["headroom_gb"],
           "tier": "S" if 0 < g["tg"] < T["rules"]["s_tg"] else t, "ceiling": ceil, "profile": pk["profile"],
           "gate": pk["gate"], "over": pk["over"], "est": {"first": pk["first"], "turn": pk["turn"]},
           "secs": round(time.monotonic() - t0, 1), "ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "hw": h,
           "rec": recommend(h),
           "live": {"pp": m["pp"], "tg": g["tg"], "over": 0, "under": 0, "gate": pk["gate"]}}
    first = not _hw_path().exists()
    save(res)
    res["changed"] = apply(cfg, res, first)
    return res


def report(res: dict) -> str:
    gpu = "n/a" if res["gpu"] is None else f"{res['gpu'] * 100:.0f}% GPU"
    over = " (over the 30 s gate: streams faster than you read)" if res["over"] else ""
    ch = ("; " + ", ".join(res["changed"])) if res.get("changed") else ""
    return (f"{TAG} {res['model']}: load {res['load_s']} s · {gpu} · prompt {res['pp']} tok/s ({res['pp_n']} tok) · "
            f"gen {res['tg']} tok/s · cache {'ok' if res['cache_ok'] else 'MISS'} · tier {res['tier']} -> profile "
            f"{res['profile'] or '(none)'}, est first {res['est']['first']} s / turn {res['est']['turn']} s{over}{ch}")


def run(cfg) -> str:
    """/calibrate (both apps): the report line, or why it could not run."""
    try:
        return report(calibrate(cfg))
    except Exception as e:  # noqa: BLE001 - shown to the player
        return f"{TAG} failed: {e}"


CHOICES = [("auto", "Auto (calibrated, adapts live)"), ("none", "Off (today's prompts)"), ("cpu8", "cpu8: single call, tiny"),
           ("cpu16", "cpu16: single call, short"), ("g4", "g4: small crew"), ("g8", "g8: full crew")]


def choice(cfg) -> str:
    """Settings: the profile row's value (auto | none | cpu8 | cpu16 | g4 | g8)."""
    return "auto" if auto(cfg) else (str(cfg.local_profile or "").strip().lower() or "none")


def set_choice(cfg, v: str) -> None:
    """Settings save: a named profile or none pins it (local_profile_auto off); auto takes the calibrated one."""
    if v == "auto":
        d = load()
        cfg.local_profile_auto = "on"
        cfg.local_profile = d.get("profile", "") if d.get("model") == cfg.model else cfg.local_profile
    else:
        cfg.local_profile, cfg.local_profile_auto = ("" if v == "none" else v), "off"


def settings_line(cfg) -> str:
    """Settings: what calibration found (tier, profile, model, speeds), or how to get it."""
    d = load()
    if not d:
        return "Local model profile  (not calibrated yet: /calibrate with an Ollama model)"
    return (f"Local model profile  (tier {d.get('tier')}, calibrated {d.get('model')}: {d.get('pp')} / {d.get('tg')} "
            f"tok/s -> {d.get('profile') or 'none'}; suggested model {d.get('rec', {}).get('model') or '-'})")


def first_run(cfg, done=None) -> None:
    """Title screen: calibrate once in the background when needed() (Ollama provider, no hw.json for this model);
    done(report) after a success. A failure (server down, model not pulled) stays silent and retries next launch."""
    def go():
        try:
            if needed(cfg):
                msg = report(calibrate(cfg))
                if done:
                    done(msg)
        except Exception:  # noqa: BLE001 - first run must never break the title screen
            pass
    import threading
    threading.Thread(target=go, daemon=True).start()


def live(cfg, rec: dict) -> str | None:
    """Engine end-of-turn hook: adapt the AUTO profile from this turn's Ollama calls (hw.json keeps the EWMA)."""
    if not rec.get("calls") or not auto(cfg) or not cfg.local_profile:
        return None
    d = load()
    if d.get("model") != cfg.model:
        return None
    s, new = adapt(d.get("live") or {}, rec, d.get("ceiling", ""), cfg.local_profile)
    d["live"] = s
    if new:
        d["profile"] = new
        cfg.local_profile, cfg.local_profile_auto = new, "on"
        cfg.save()
    save(d)
    return new


# ---------------------------------------------------------------- vectors
def _hwf(ram, vram=0.0, vendor="none", avx2=True, arch="x86_64", cores=4, threads=8, name="") -> dict:
    return {"ram_gb": ram, "ram_free_gb": ram / 2, "cores": cores, "threads": threads, "arch": arch, "avx2": avx2,
            "avx512": False, "neon": arch == "aarch64", "gpu_vendor": vendor, "gpu_name": name, "vram_gb": vram,
            "vram_free_gb": vram, "disk_free_gb": 120.0}


def _cases() -> dict:
    return {
        "hw": [_hwf(15.7, 4.0, "nvidia", name="NVIDIA GeForce RTX 3050 Laptop GPU"), _hwf(7.8), _hwf(15.9),
               _hwf(4.0), _hwf(7.8, avx2=False), _hwf(7.9, arch="aarch64", cores=4, threads=4),
               _hwf(31.9, 8.0, "nvidia"), _hwf(31.9, 12.0, "amd"), _hwf(64.0, 24.0, "nvidia"), _hwf(16.0, 2.0, "nvidia"),
               _hwf(16.0, 0.1, "intel"), _hwf(32.0, 0.0, "apple", arch="aarch64"), _hwf(16.0, 6.0, "nvidia"),
               _hwf(16.0, 16.0, "nvidia"), _hwf(6.5)],
        "pick": [["G4", 298, 26], ["G4", 1500, 50], ["G8", 2500, 80], ["G8", 800, 40], ["T1", 100, 12], ["T2", 150, 14],
                 ["T1", 40, 4], ["S", 100, 10], ["G12", 3000, 55]],
        "adapt": [["g4", "g4", "stream", [[{"prompt_n": 3000, "pp": 200, "eval_n": 300, "tg": 20}]] * 3],
                  ["g8", "g4", "turn", [[{"prompt_n": 4000, "pp": 6000, "eval_n": 900, "tg": 200}]] * 11],
                  ["cpu16", "cpu16", "stream", [[{"prompt_n": 10, "pp": 5, "eval_n": 5, "tg": 1}], []] * 2],
                  ["cpu16", "cpu8", "stream", [[{"prompt_n": 1600, "pp": 2000, "eval_n": 400, "tg": 60}]] * 10]],
    }


def _results(c: dict) -> dict:
    out_hw = []
    for h in c["hw"]:
        t = tier(h)
        out_hw.append({"tier": t, "rec": recommend(h), "budget": budget(h, t), "split": split_ok(t)})
    out_ad = []
    for ceil, cur, gate, recs in c["adapt"]:
        s, seq = {"gate": gate}, []
        for calls in recs:
            s, new = adapt(s, {"calls": calls}, ceil, cur)
            cur = new or cur
            seq.append(cur)
        out_ad.append({"seq": seq, "pp": round(s.get("pp", 0), 3), "tg": round(s.get("tg", 0), 3)})
    return {"hw": out_hw, "pick": [pick(*a) for a in c["pick"]], "adapt": out_ad}


def check(regen: bool = False) -> None:
    c = _cases()
    got = _results(c)
    if regen:
        VECTORS.write_text(json.dumps({"_doc": "hw.py / hw.rs parity (python -m rpgtui.core.hw --regen)", "cases": c,
                                       "want": got}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    v = json.loads(VECTORS.read_text(encoding="utf-8"))
    assert v["cases"] == json.loads(json.dumps(c)), "cases changed: run --regen"
    assert json.loads(json.dumps(got)) == v["want"], "results changed: run --regen after checking"
    hw0 = got["hw"][0]
    assert hw0["tier"] == "G4" and hw0["rec"]["profile"] == "g4" and hw0["rec"]["model"] == "qwen3-4b-2507", hw0
    assert hw0["rec"]["quant"] == "Q4_K_M" and not hw0["split"] and hw0["rec"]["hybrid"] == 1, hw0
    tiers = [x["tier"] for x in got["hw"]]
    assert tiers == ["G4", "T1", "T2", "S", "T0", "T1", "G8", "G12", "G24", "G2", "T2", "G16", "G6", "G16", "T0"], tiers
    assert got["hw"][3]["rec"]["skill"] == 1 and got["hw"][3]["rec"]["model"] == "" and got["hw"][6]["split"]
    assert all(x["rec"]["model_gb"] <= x["budget"] for x in got["hw"] if x["rec"]["model"]), "a pick over budget"
    assert got["pick"][1]["profile"] == "g4" and got["pick"][6]["over"] and got["pick"][4]["gate"] == "stream"
    assert [a["seq"][-1] for a in got["adapt"]] == ["cpu16", "g8", "cpu16", "cpu16"], got["adapt"]
    assert got["adapt"][0]["seq"] == ["g4", "cpu16", "cpu16"], got["adapt"][0]
    # config: auto unless the player chose a profile; apply never touches a pinned profile
    from types import SimpleNamespace as NS
    cfg = NS(local_profile="", local_profile_auto="", pixels="auto", feedback_fx="", save=lambda: None)
    assert apply(cfg, {"profile": "cpu8", "tier": "T1"}, True) == ["profile -> cpu8", "pixels -> halfblock",
                                                                  "feedback_fx -> off"]
    pinned = NS(local_profile="g8", local_profile_auto="", pixels="sixel", feedback_fx="on", save=lambda: None)
    assert apply(pinned, {"profile": "cpu8", "tier": "T1"}, True) == [] and pinned.local_profile == "g8"
    assert "OK" in filler("ab", 5) and len(filler("ab", 256).split()) > 256
    rec = recommend(c["hw"][0])
    assert list(rec) == ["ram_gb", "cores", "threads", "avx2", "avx512", "gpu_vendor", "gpu_name", "vram_gb",
                         "disk_free_gb", "tier", "profile", "app", "model", "quant", "model_gb", "hybrid", "skill",
                         "summary"]
    # calibrate() on a fake Ollama (PP 1500 tok/s, TG 50 tok/s, cache hit) into a temp hw.json
    import tempfile
    global _hw_path
    real, seen = _hw_path, []

    def fake(r, body):
        seen.append(body)
        text, n = body["messages"][0]["content"], body["options"]["num_predict"]
        pn = len(text.split())
        cached = len(seen) == 4 and text.startswith(seen[2]["messages"][0]["content"])
        return {"load_duration": 2_000_000_000 if len(seen) == 1 else 0, "prompt_eval_count": pn,
                "prompt_eval_duration": (50 if cached else pn) * 1e9 / 1500, "eval_count": n, "eval_duration": n * 1e9 / 50}
    with tempfile.TemporaryDirectory() as tmp:
        _hw_path = lambda: Path(tmp) / "hw.json"  # noqa: E731
        try:
            cfg = NS(provider="openai", base_url="http://localhost:11434/v1", model="qwen3:4b", ollama_num_ctx=0,
                     local_profile="", local_profile_auto="", pixels="auto", feedback_fx="", save=lambda: None)
            res = calibrate(cfg, fake, lambda r, m: {"size": 100, "size_vram": 100}, c["hw"][0])
            assert len(seen) == 5 and seen[2]["messages"][0]["content"] != seen[1]["messages"][0]["content"], seen
            assert res["pp"] == 1500 and res["tg"] == 50 and res["cache_ok"] and res["gpu"] == 1.0, res
            assert res["load_s"] == 2.0 and res["tier"] == "G4" and res["profile"] == "g4" and cfg.local_profile == "g4"
            assert load()["model"] == "qwen3:4b" and choice(cfg) == "auto" and report(res).startswith(TAG)
            assert live(cfg, {"calls": [{"prompt_n": 3000, "pp": 100, "eval_n": 300, "tg": 5}]}) is None
            assert live(cfg, {"calls": [{"prompt_n": 3000, "pp": 100, "eval_n": 300, "tg": 5}]}) == "cpu16"
            assert cfg.local_profile == "cpu16" and load()["profile"] == "cpu16"
            set_choice(cfg, "g8")
            assert (cfg.local_profile, cfg.local_profile_auto, choice(cfg)) == ("g8", "off", "g8")
            assert live(cfg, {"calls": [{"prompt_n": 3000, "pp": 100, "eval_n": 300, "tg": 5}]}) is None  # pinned
        finally:
            _hw_path = real
    print(f"hw: {len(got['hw']) + len(got['pick']) + len(got['adapt'])} vectors + calibrate ok")


if __name__ == "__main__":
    if "--hwcheck" in sys.argv:
        r = recommend(detect())
        print(json.dumps(r, ensure_ascii=False) if "--json" in sys.argv else lines(r))
        sys.exit(0)
    check("--regen" in sys.argv)
