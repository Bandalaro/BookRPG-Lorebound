"""Low-end phase D: Ollama management, the curated model picker, downloads, robustness (docs/features/low-end-phase-CDE.md
section D). Twin: rust/src/ai/ollamactl.rs. Catalogue + constants: data/models.json (`models`, `manage`); the memory budget
and split tiers are phase C's (hw.py, data/tiers.json).

- find / start Ollama: a server BookRPG installed (marker ~/.rpgtui/ollama_managed.json {"dir", "models_dir"}) is
  started hidden with tuned env (q8_0 KV, NUM_PARALLEL 1, flash attention, MAX_LOADED_MODELS 1 / 2 on split tiers,
  OLLAMA_MODELS on the roomiest drive when the default one is low); a player's own Ollama is never env-tuned.
- picker: OSI models only (non_osi never), quant stepped down to fit hw.budget, est timings (a calibrated hw.json model
  wins), `uncensored` entries only under content_rating mature-18.
- download: /api/pull hf.co/<repo>:<quant> -> direct GGUF (HTTP Range resume, sha256 = HF tree lfs.oid) + ollama create
  -> the catalogue's ollama_fallback tag.
- robust(): wraps every ollama.chat once: start a stopped local Ollama, retry once on a crash / 5xx / reset, then one
  model for every role (others unloaded) + a player notice; a model switch unloads the others unless both fit.
Self-check: `python -m rpgtui.ai.ollamactl` (vectors) · `--regen` · `--smoke` (live: detection + a tiny HF download).
"""
from __future__ import annotations
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

from ..core import config, hw

DATA = Path(__file__).parent.parent / "data"
CAT = json.loads((DATA / "models.json").read_text(encoding="utf-8"))
M = CAT["manage"]
VECTORS = DATA / "models_vectors.json"
DEFAULT_ROOT = "http://127.0.0.1:11434"
HF = "https://huggingface.co"
UA = {"User-Agent": "lorebound"}


# ---------- picker ----------
def machine(h: dict | None = None) -> dict:
    """hw.json (phase C) flattened: tier, ram_gb, vram_gb, gpu_vendor (+ model / est once calibrated)."""
    h = hw.load() if h is None else h
    return {"tier": "", "ram_gb": 0, "vram_gb": 0, "gpu_vendor": "none", **(h.get("hw") or {}),
            **{k: v for k, v in h.items() if k != "hw"}}


def pick_quant(m: dict, h: dict) -> str | None:
    """The tier's quant (else start_quant), stepped down by size until it fits hw.budget; unknown RAM = no cap.
    None = no quant fits."""
    t = str(h.get("tier") or "")
    cap = hw.budget(h, t) if h.get("ram_gb") else math.inf
    r = hw._fit(m, m.get("tiers", {}).get(t) or M["start_quant"], cap)
    return r[0] if r else None


def visible(rating: str, models: list | None = None) -> list:
    """The picker's models: OSI licence only (non_osi is a separate list, never shown); uncensored only for mature-18."""
    adult = str(rating or "").strip().lower() == "mature-18"
    return [m for m in (CAT["models"] if models is None else models)
            if m["licence"].get("osi") and (adult or not m.get("uncensored"))]


def names(m: dict) -> list:
    """Ollama name prefixes this catalogue model runs under (direct download, hf.co pull, library tag)."""
    return [f"lorebound/{m['id']}:", f"hf.co/{m['hf_repo']}:".lower()] + ([m["ollama_fallback"]] if m.get("ollama_fallback") else [])


def measured(m: dict, h: dict) -> list | None:
    """[first, turn] secs calibrated on this machine when hw.json's model is this one."""
    mod, est = str(h.get("model") or "").lower(), h.get("est") or {}
    if mod and est.get("turn") and any(mod == n or (n.endswith(":") and mod.startswith(n)) for n in names(m)):
        return [est.get("first"), est["turn"]]
    return None


def rows(rating: str, h: dict | None = None) -> list:
    """One picker row per visible model for this machine: quant, size, est [first, scene] secs, fit, licence."""
    h = machine(h)
    t = str(h.get("tier") or "")
    out = []
    for m in visible(rating):
        q = pick_quant(m, h)
        fit = "too big" if q is None else "?" if not t else "fits" if t in m.get("tiers", {}) else "stretch"
        out.append({"id": m["id"], "name": m["name"], "quant": q, "size_gb": m["quants"].get(q), "fit": fit,
                    "est": measured(m, h) or m.get("est", {}).get(t), "measured": measured(m, h) is not None,
                    "spdx": m["licence"]["spdx"], "pros": m["pros"], "cons": m["cons"],
                    "default": CAT["defaults"].get(t) == m["id"]})
    return out


def model(mid: str) -> dict:
    return next(m for m in CAT["models"] if m["id"] == mid)


def local_name(m: dict, q: str) -> str:
    """The Ollama name a direct download is created under."""
    return f"lorebound/{m['id']}:{q.lower()}"


# ---------- server ----------
def marker() -> dict | None:
    """~/.rpgtui/ollama_managed.json, written by the installer: {"dir": install dir, "models_dir": path or ""}."""
    try:
        d = json.loads((config.HOME / "ollama_managed.json").read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else None
    except Exception:  # noqa: BLE001
        return None


def find_binary(mk: dict | None = None) -> str | None:
    cands = [str(Path(mk["dir"]) / "ollama.exe"), str(Path(mk["dir"]) / "ollama")] if mk and mk.get("dir") else []
    cands += [shutil.which("ollama") or ""] + [os.path.expandvars(p) for p in M["paths"]]
    return next((c for c in cands if c and Path(c).is_file()), None)


def server_env(base: dict, tier: str, mk: dict, free: dict, default_drive: str) -> dict:
    """The env a managed `ollama serve` gets on top of base (pure). free: drive -> GB free. OLLAMA_MODELS: an existing
    one stays, then the marker's models_dir, then (default drive below low_disk_gb) <roomiest drive>:\\Ollama\\models."""
    env = dict(M["env"], OLLAMA_MAX_LOADED_MODELS="2" if hw.split_ok(tier) else "1")
    if base.get("OLLAMA_MODELS"):
        pass
    elif mk.get("models_dir"):
        env["OLLAMA_MODELS"] = mk["models_dir"]
    elif free and free.get(default_drive, 0) < M["low_disk_gb"]:
        best = max(sorted(free), key=lambda d: free[d])
        if best != default_drive:
            env["OLLAMA_MODELS"] = f"{best}:\\Ollama\\models"
    return env


def version(root: str = DEFAULT_ROOT, timeout: float = 1.5) -> str | None:
    try:
        with urllib.request.urlopen(root + "/api/version", timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8")).get("version")
    except Exception:  # noqa: BLE001
        return None


def _drives() -> dict:
    out = {}
    for d in "CDEFGHIJ":
        try:
            out[d] = shutil.disk_usage(f"{d}:\\").free / 1e9
        except OSError:
            pass
    return out


def ensure(root: str = DEFAULT_ROOT) -> str:
    """Make sure an Ollama answers at root -> 'running' | 'started' | 'not installed' | 'no answer'. Only a managed
    install gets the tuned env (a chosen OLLAMA_MODELS is written back to the marker so it stays put); a player's own
    install is started plain."""
    if version(root):
        return "running"
    mk = marker()
    exe = find_binary(mk)
    if not exe:
        return "not installed"
    env = dict(os.environ)
    if mk is not None:
        add = server_env(env, str(machine().get("tier") or ""), mk, _drives() if os.name == "nt" else {},
                         Path.home().drive[:1].upper() or "C")
        env.update(add)
        if add.get("OLLAMA_MODELS") and not mk.get("models_dir"):
            mk["models_dir"] = add["OLLAMA_MODELS"]
            (config.HOME / "ollama_managed.json").write_text(json.dumps(mk), encoding="utf-8")
    subprocess.Popen([exe, "serve"], env=env, creationflags=0x08000000 if os.name == "nt" else 0,   # CREATE_NO_WINDOW
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
    for _ in range(30):
        time.sleep(0.5)
        if version(root):
            return "started"
    return "no answer"


# ---------- downloads ----------
def hf_file(repo: str, quant: str, tree: list | None = None) -> dict | None:
    """The GGUF of one quant from the HF tree listing -> {path, size, sha256} (sha256 = lfs.oid; the top-level oid is
    git's sha1). Matches '-<quant>.gguf' case-insensitive; mmproj never. ponytail: split GGUFs (-00001-of-) are not
    matched (the library tag covers them)."""
    if tree is None:
        tree = _json(f"{HF}/api/models/{repo}/tree/main")
    for f in tree:
        p = f.get("path", "")
        if p.lower().endswith(f"-{quant.lower()}.gguf") and "mmproj" not in p.lower() and f.get("lfs"):
            return {"path": p, "size": int(f["lfs"].get("size") or f.get("size") or 0), "sha256": f["lfs"]["oid"]}
    return None


def _json(url: str):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def download(url: str, dest: Path, sha256: str, size: int = 0, progress=None) -> None:
    """Resumable GET (Range on <dest>.part; urllib follows the CDN redirect itself), sha256-checked, then renamed."""
    part = dest.with_name(dest.name + ".part")
    h = hashlib.sha256()
    have = part.stat().st_size if part.exists() else 0
    if have:
        with open(part, "rb") as f:
            for b in iter(lambda: f.read(1 << 20), b""):
                h.update(b)
    req = urllib.request.Request(url, headers={**UA, **({"Range": f"bytes={have}-"} if have else {})})
    with urllib.request.urlopen(req, timeout=60) as r:
        if have and r.status != 206:   # the server ignored Range: start over
            have, h = 0, hashlib.sha256()
        total = size or have + int(r.headers.get("Content-Length") or 0)
        with open(part, "ab" if have else "wb") as f:
            while b := r.read(1 << 20):
                f.write(b)
                h.update(b)
                have += len(b)
                if progress:
                    progress(have, total)
    if h.hexdigest() != sha256.lower():
        part.unlink()
        raise RuntimeError(f"sha256 mismatch for {dest.name}")
    part.replace(dest)


def modelfile(gguf: str, m: dict) -> str:
    """FROM + only what Ollama cannot read from the GGUF (it takes tokenizer.chat_template itself): a family TEMPLATE
    when data has one, its stop strings."""
    out = [f"FROM {gguf}"]
    if M["templates"].get(m.get("family")):
        out.append(f'TEMPLATE """{M["templates"][m["family"]]}"""')
    out += [f'PARAMETER stop "{s}"' for s in M["stop"].get(m.get("family"), [])]
    return "\n".join(out) + "\n"


def plan(m: dict, q: str) -> list:
    """The download attempts in order: [kind, ref]."""
    out = [["pull", f"hf.co/{m['hf_repo']}:{q}"], ["direct", m["hf_repo"]]]
    return out + ([["pull", m["ollama_fallback"]]] if m.get("ollama_fallback") else [])


def pull(root: str, ref: str, progress=None) -> None:
    req = urllib.request.Request(root + "/api/pull", data=json.dumps({"model": ref, "stream": True}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=3600) as r:
        for line in r:
            v = json.loads(line or b"{}")
            if v.get("error"):
                raise RuntimeError(v["error"])
            if progress and v.get("total"):
                progress(int(v.get("completed") or 0), int(v["total"]))


def gguf_dir() -> Path:
    """Where a direct GGUF lands before `ollama create` copies it in (then it is deleted): beside the models."""
    return Path(os.environ.get("OLLAMA_MODELS") or (marker() or {}).get("models_dir") or hw.models_dir()) / "lorebound-gguf"


def get_model(mid: str, q: str, root: str = DEFAULT_ROOT, progress=None, log=print) -> str:
    """Download one catalogue model (plan order) -> the Ollama name to put in Settings. Raises when all fail."""
    m, errs = model(mid), []
    folder = gguf_dir()
    folder.mkdir(parents=True, exist_ok=True)
    need = m["quants"][q] * 2 + M["disk_spare_gb"]   # the GGUF + Ollama's blob copy
    if shutil.disk_usage(folder).free / 1e9 < need:
        raise RuntimeError(f"not enough free disk in {folder}: {need:.1f} GB needed")
    if ensure(root) in ("not installed", "no answer"):
        raise RuntimeError("Ollama is not running (install it or start it)")
    for kind, ref in plan(m, q):
        try:
            log(f"{kind} {ref}")
            if kind == "pull":
                pull(root, ref, progress)
                return ref
            f = hf_file(ref, q)
            if not f:
                raise RuntimeError(f"no {q} GGUF in {ref}")
            dest = folder / Path(f["path"]).name
            download(f"{HF}/{ref}/resolve/main/{f['path']}", dest, f["sha256"], f["size"], progress)
            mf = dest.with_suffix(".Modelfile")
            mf.write_text(modelfile(dest.as_posix(), m), encoding="utf-8")
            name = local_name(m, q)
            r = subprocess.run([find_binary(marker()) or "ollama", "create", name, "-f", str(mf)], capture_output=True,
                               text=True, env=dict(os.environ, OLLAMA_HOST=root),
                               creationflags=0x08000000 if os.name == "nt" else 0)
            if r.returncode:
                raise RuntimeError(f"ollama create: {r.stderr.strip()[-300:]}")
            dest.unlink(missing_ok=True)   # Ollama keeps its own blob copy
            mf.unlink(missing_ok=True)
            return name
        except Exception as e:  # noqa: BLE001 - next way
            errs.append(f"{kind} {ref}: {e}")
            log(errs[-1])
    raise RuntimeError("; ".join(errs))


# ---------- robustness (every native Ollama call) ----------
FALLEN: set = set()          # roots that dropped to one model for every role
NOTICES: list = []           # player notices, drained by the engine at the end of a turn
_LAST: dict = {}             # root -> the model of the last call


def transient(msg: str) -> bool:
    """A crash / 5xx / reset / refused worth one retry (not a 4xx or a bad request)."""
    s = msg.lower()
    return any(t in s for t in M["transient"])


def two_fit(tier: str, vram_gb: float, loaded: int, new: int) -> bool:
    """May a second model join the loaded ones (bytes)? Only on split tiers (G8+) and only when both fit the VRAM."""
    return hw.split_ok(tier) and loaded + new <= vram_gb * 2 ** 30


def _ps(root: str) -> list:
    from . import ollama
    try:
        return ollama._get(root + "/api/ps", 2).get("models") or []
    except Exception:  # noqa: BLE001
        return []


def unload_others(root: str, keep: str) -> None:
    for m in _ps(root):
        if keep not in (m.get("name"), m.get("model")):
            try:
                urllib.request.urlopen(urllib.request.Request(root + "/api/generate", data=json.dumps(
                    {"model": m["name"], "keep_alive": 0}).encode(), headers={"Content-Type": "application/json"}),
                    timeout=10).read()
            except Exception:  # noqa: BLE001
                pass


def before(root: str, model: str) -> None:
    """A model switch on this root (a Director / Writer split, a Settings change): unload the others first unless this
    root fell back to one model or the two do not both fit (a 4 GB card crashed with two)."""
    last, _LAST[root] = _LAST.get(root), model
    if last and last != model:
        h = machine()
        loaded = sum(int(m.get("size_vram") or 0) for m in _ps(root) if model not in (m.get("name"), m.get("model")))
        if loaded and (root in FALLEN or not two_fit(str(h["tier"]), float(h["vram_gb"] or 0), loaded, 0)):
            unload_others(root, model)


def _local(root: str) -> bool:
    return (urlparse(root).hostname or "") in ("localhost", "127.0.0.1", "::1")


def robust(once, root: str, req: dict):
    """Run once(root, req) (a generator of chat events) with: the model-switch guard, a stopped local Ollama started,
    one retry on a transient failure, then the single-model fallback (others unloaded, player notice) and a last try.
    Text already shown by a failed try is dropped with ("discard", "")."""
    before(root, req.get("model", ""))
    for attempt in range(3):
        shown = False
        try:
            for ev in once(root, req):
                shown = shown or ev[0] == "delta"
                yield ev
            return
        except Exception as e:  # noqa: BLE001
            if attempt == 2 or not transient(str(e)):
                raise
            if shown:
                yield ("discard", "")
            if attempt == 0 and _local(root):
                ensure(root)   # 'running' at once when it answers; starts a stopped local Ollama
            if attempt == 1:
                FALLEN.add(root)
                unload_others(root, req.get("model", ""))
                NOTICES.append(M["notice_single"])
            time.sleep(1.0)


def take_notices() -> list:
    out = NOTICES[:]
    NOTICES.clear()
    return out


# ---------- vectors ----------
FIX = {"T0_8": {"tier": "T0", "ram_gb": 8}, "T1_16": {"tier": "T1", "ram_gb": 16},
       "T2_32": {"tier": "T2", "ram_gb": 32}, "G4_16": {"tier": "G4", "ram_gb": 16, "vram_gb": 4, "gpu_vendor": "nvidia"},
       "G8_32": {"tier": "G8", "ram_gb": 32, "vram_gb": 8, "gpu_vendor": "nvidia"},
       "G24_64": {"tier": "G24", "ram_gb": 64, "vram_gb": 24, "gpu_vendor": "nvidia"},
       "G12_apple": {"tier": "G12", "ram_gb": 18, "vram_gb": 0, "gpu_vendor": "apple"}, "unknown": {}}


def vectors() -> dict:
    tree = [{"type": "file", "path": "x-Q2_K_L.gguf", "size": 9, "lfs": {"oid": "aa", "size": 9}},
            {"type": "file", "path": "x-Q2_K.gguf", "size": 8, "oid": "sha1", "lfs": {"oid": "bb", "size": 8}},
            {"type": "file", "path": "mmproj-x-Q4_K_M.gguf", "size": 1, "lfs": {"oid": "cc", "size": 1}},
            {"type": "file", "path": "README.md", "size": 3}]
    fake = CAT["models"][:2] + [dict(CAT["models"][2], id="unc", uncensored=True), dict(CAT["non_osi"][0], licence={"osi": False})]
    calib = {"tier": "G4", "ram_gb": 16, "vram_gb": 4, "hw": {"gpu_vendor": "nvidia"},
             "model": "hf.co/unsloth/qwen3-4b-instruct-2507-gguf:q4_k_m", "est": {"first": 4.2, "turn": 16.5}}
    return {
        "quant": {k: {m["id"]: pick_quant(m, machine(h)) for m in CAT["models"]} for k, h in FIX.items()},
        "visible": {r: [m["id"] for m in visible(r, fake)] for r in ("standard", "mature-18", "", "Mature-18 ")},
        "visible_count": len(visible("standard")),
        "rows_calibrated": rows("standard", calib)[4:7],
        "modelfile": {m["id"]: modelfile("D:/m/x.gguf", m) for m in CAT["models"][4:9]},
        "hf_file": {qq: hf_file("r", qq, tree) for qq in ("Q2_K", "Q2_K_L", "Q4_K_M", "q2_k")},
        "plan": {m["id"]: plan(m, "Q4_K_M") for m in CAT["models"][4:7]},
        "transient": {s: transient(s) for s in (
            "API 500: llama runner process has terminated: exit status 0xc0000409", "network error: connection reset",
            "API 400: bad model", "API 404: model not found", "stream read error: eof", "API 503: busy",
            "<urlopen error [WinError 10061] No connection could be made because the target machine actively refused it>")},
        "two_fit": {f"{t}/{v}/{lo}/{n}": two_fit(t, v, int(lo * 2 ** 30), int(n * 2 ** 30))
                    for t, v, lo, n in (("G4", 4, 2.5, 3.1), ("G8", 8, 2.5, 3.1), ("G8", 8, 5, 4),
                                        ("G12", 12, 6, 5), ("T2", 0, 1, 1))},
        "env": {k: server_env(*a) for k, a in {
            "g4_low_c": ({}, "G4", {"dir": "D:\\Ollama"}, {"C": 9.0, "D": 186.7}, "C"),
            "g8_own_models": ({"OLLAMA_MODELS": "E:\\m"}, "G8", {}, {"C": 9.0, "D": 186.7}, "C"),
            "marker_dir": ({}, "T1", {"models_dir": "F:\\x"}, {"C": 9.0}, "C"),
            "roomy_c": ({}, "", {}, {"C": 200.0, "D": 500.0}, "C")}.items()},
    }


def check() -> None:
    got = json.loads(json.dumps(vectors()))
    if "--regen" in sys.argv:
        VECTORS.write_text(json.dumps(got, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print("models vectors regenerated")
    assert got == json.loads(VECTORS.read_text(encoding="utf-8")), "vectors drifted: --regen and review"
    assert got["hf_file"]["Q2_K"]["sha256"] == "bb" and got["hf_file"]["Q4_K_M"] is None
    assert "unc" not in got["visible"]["standard"] and "unc" in got["visible"]["Mature-18 "]
    assert "unc" in got["visible"]["mature-18"] and CAT["non_osi"][0]["id"] not in got["visible"]["mature-18"]
    assert got["visible_count"] == len(CAT["models"])
    assert got["quant"]["G4_16"]["gemma-4-e4b"] is None and got["quant"]["G4_16"]["qwen3-4b-2507"] == "Q4_K_M"
    assert got["rows_calibrated"][1]["est"] == [4.2, 16.5] and got["rows_calibrated"][1]["measured"]
    assert got["env"]["g4_low_c"]["OLLAMA_MODELS"] == "D:\\Ollama\\models" and "OLLAMA_MODELS" not in got["env"]["g8_own_models"]
    assert got["env"]["g8_own_models"]["OLLAMA_MAX_LOADED_MODELS"] == "2" and got["env"]["g4_low_c"]["OLLAMA_MAX_LOADED_MODELS"] == "1"
    assert got["transient"]["API 400: bad model"] is False and got["two_fit"]["G4/4/2.5/3.1"] is False
    assert all(got["transient"][k] for k in got["transient"] if not k.startswith("API 40"))
    # robust(): one retry, then the fallback + notice, then the error
    calls = []

    def flaky(n):
        def once(root, req):
            calls.append(1)
            yield ("delta", "x")
            if len(calls) <= n:
                raise RuntimeError("API 500: llama runner process has terminated")
            yield ("done", {})
        return once
    import unittest.mock as mock
    me = sys.modules[__name__]
    with mock.patch.object(me, "_ps", lambda r: []), mock.patch.object(time, "sleep", lambda s: 0):
        ev = list(robust(flaky(1), "r1", {"model": "m"}))
        assert [k for k, _ in ev] == ["delta", "discard", "delta", "done"] and not take_notices()
        calls.clear()
        ev = list(robust(flaky(2), "r2", {"model": "m"}))
        assert "r2" in FALLEN and take_notices() == [M["notice_single"]] and ev[-1][0] == "done"
        calls.clear()
        try:
            list(robust(flaky(3), "r3", {"model": "m"}))
            raise AssertionError("third failure must raise")
        except RuntimeError:
            pass
        calls.clear()
        try:   # a 4xx is not retried
            list(robust(lambda r, q: (_ for _ in ()).throw(RuntimeError("API 404: no such model")), "r4", {"model": "m"}))
            raise AssertionError("4xx must raise at once")
        except RuntimeError as e:
            assert "404" in str(e)
    print("ollamactl check ok")


def smoke() -> None:
    """Live: detection + a tiny direct download (Range resume + sha256), then deletes what it fetched."""
    print("marker:", marker(), "binary:", find_binary(marker()), "version:", version())
    print("ensure:", ensure(), "ps:", [m.get("name") for m in _ps(DEFAULT_ROOT)])
    print("rows here:", [(r["id"], r["quant"], r["fit"]) for r in rows("standard")][:6])
    repo, q = "bartowski/SmolLM2-135M-Instruct-GGUF", "Q2_K"
    f = hf_file(repo, q)
    print("hf_file:", f)
    d = Path(os.environ.get("TEMP", ".")) / "lb_smoke"
    d.mkdir(exist_ok=True)
    dest = d / Path(f["path"]).name
    url = f"{HF}/{repo}/resolve/main/{f['path']}"
    with urllib.request.urlopen(urllib.request.Request(url, headers={**UA, "Range": "bytes=0-9999999"})) as r:
        (d / (dest.name + ".part")).write_bytes(r.read())   # a cut-off first try: 10 MB
    download(url, dest, f["sha256"], f["size"])
    print("resumed + sha256 ok:", dest.stat().st_size == f["size"])
    if "--create" in sys.argv and version():   # ollama create from the GGUF: does Ollama take its chat template?
        mf = d / "Modelfile"
        mf.write_text(modelfile(dest.as_posix(), {"family": "smollm"}), encoding="utf-8")
        r = subprocess.run([find_binary(marker()) or "ollama", "create", "lorebound/smoke:q2_k", "-f", str(mf)],
                           capture_output=True, text=True)
        print("create:", r.returncode, r.stderr.strip()[-200:])
        t = subprocess.run([find_binary(marker()) or "ollama", "show", "lorebound/smoke:q2_k", "--template"],
                           capture_output=True, text=True).stdout
        print("template from GGUF:", t[:200].replace("\n", "\\n"))
        subprocess.run([find_binary(marker()) or "ollama", "rm", "lorebound/smoke:q2_k"], capture_output=True)
    shutil.rmtree(d)


if __name__ == "__main__":
    smoke() if "--smoke" in sys.argv else check()
